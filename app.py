"""Loopback server for the standalone scenario editor and setup wizard."""

import argparse
import http.client
import json
import os
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import scene_layout as layout
import scene_writer as library
from scene_catalog import PUBLIC_GROUPS, TAG_CATALOG, TAG_TERMS
from setup_engine import Setup, hardware, json_request, storage_path


ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
SCENE_ROUTES = ("/api/scenes/plan", "/api/scenes/draft")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        # Request data, prompt text and client info are not logged.
        pass

    def send(self, status, content, kind="application/json; charset=utf-8", **headers):
        body = json.dumps(content, ensure_ascii=False).encode() if not isinstance(content, bytes) else content
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; "
                         "style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        for key, value in headers.items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def check_host(self):
        if self.headers.get("Host") in self.server.host_headers:
            return True
        self.send(403, {"error": "请直接打开本机地址。"})
        return False

    def do_GET(self):
        if not self.check_host():
            return
        setup = self.server.setup
        if self.path == "/":
            self.send(303, {}, Location="/studio" if setup.backend else "/setup")
        elif self.path in ("/studio", "/scenes", "/setup"):
            page = "setup.html" if self.path == "/setup" else "studio.html"
            self.send(200, (ROOT / "web" / page).read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/health":
            self.send(200 if setup.backend else 503, {"ready": setup.backend is not None})
        elif self.path == "/api/setup":
            self.send(200, setup.state())
        elif self.path == "/api/hardware":
            self.send(200, hardware(setup.folder))
        elif self.path == "/api/scenes":
            try:
                scenes = library.read_scenes(self.server.scene_file)
            except (OSError, ValueError, KeyError, TypeError):
                self.send(500, {"error": "本机场景库读取失败，请检查数据文件。"})
                return
            self.send(200, {"scenes": scenes, "groups": PUBLIC_GROUPS, "ratios": library.ASPECTS,
                            "card_choices": layout.CARD_CHOICES, "examples": self.server.examples,
                            "comfy_url": setup.comfy_url, "comfy_export": bool(setup.comfy_root)})
        else:
            self.send(404, {"error": "页面不存在。"})

    def do_POST(self):
        if not self.check_host():
            return
        if self.headers.get("Origin") != f"http://{self.headers['Host']}":
            self.send(403, {"error": "请从本机工作台操作。"})
            return
        if self.headers.get_content_type() != "application/json":
            self.send(415, {"error": "请求必须是 JSON。"})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 512 * 1024:
                raise ValueError("请求大小无效。")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("请求必须是 JSON 对象。")
            self.dispatch(data)
        except FileExistsError as exc:
            self.send(409, {"error": str(exc)})
        except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
            self.send(400, {"error": str(exc)})
        except (OSError, http.client.HTTPException):
            self.send(503, {"error": "本机服务或文件暂时不可用，请检查连接和权限。"})

    def dispatch(self, data):
        setup = self.server.setup
        routes = {
            "/api/setup/detect": (setup.detect, ()),
            "/api/setup/connect": (setup.connect, (data.get("url", ""), data.get("model", ""), data.get("key", ""))),
            "/api/setup/managed": (setup.managed, (data,)),
            "/api/setup/download": (setup.download, (data.get("kind"), data.get("source"))),
            "/api/setup/comfy": (setup.connect_comfy, (data.get("url", ""), data.get("folder", ""))),
            "/api/setup/bridge": (setup.install_bridge, ()),
        }
        if self.path in routes:
            setup.start(routes[self.path][0], *routes[self.path][1])
            self.send(202, setup.state())
        elif self.path == "/api/comfy/export":
            self.send(201, {"file": setup.export(data.get("prompt"))})
        elif self.path == "/api/scenes":
            self.send(201, {"scene": library.save_scene(self.server.scene_file, data)})
        elif self.path in SCENE_ROUTES:
            if not setup.backend:
                self.send(409, {"error": "请先在环境设置里连接本机模型。"})
                return
            self.generate(data, setup.backend)
        else:
            self.send(404, {"error": "接口不存在。"})

    def generate(self, data, backend):
        description, ratio, tags = library.scene_settings(data)
        planning = self.path.endswith("/plan")
        if not planning:
            tags = library.confirmed_tags(tags, [])
            card = layout.validate_plan(data.get("plan"), tags)
        if planning:
            messages = layout.plan_messages(description, ratio, tags, TAG_CATALOG)
            result = model_json(backend, messages, "scene_plan", layout.plan_schema(TAG_TERMS), 1250)
            picked = library.confirmed_tags(tags, library.clean_tags(result.pop("tags")))
            self.send(200, {"tags": picked, "plan": layout.normalize_plan(result, description, picked)})
            return
        issues = []
        for _ in range(2):
            messages = layout.detail_messages(description, ratio, tags, card, issues)
            details = layout.without_redundant_axis(model_json(backend, messages, "scene_detail", layout.DETAIL_SCHEMA, 2200))
            issues = layout.detail_issues(details, tags, card)
            if not issues:
                self.send(200, {"prompt": layout.compile_prompt(ratio, tags, card, details), "tags": tags, "plan": card})
                return
        self.send(422, {"error": "正文未通过构图检查，请核对可见范围和接触点。", "issues": issues})


def model_json(backend, messages, name, schema, count):
    url, model, key = backend
    response = json_request(url, "/v1/chat/completions", key=key, timeout=180, body={
        "model": model, "stream": False, "temperature": 0.22, "max_tokens": count, "messages": messages,
        "response_format": {"type": "json_schema", "json_schema": {"name": name, "strict": True, "schema": schema}},
    })
    pick = response["choices"][0]
    if pick.get("finish_reason") == "length":
        raise ValueError("模型输出超长，请缩短场景描述或使用较大的上下文。")
    return json.loads(pick["message"]["content"])


def serve(args, folder, lock):
    with ThreadingHTTPServer((HOST, args.port), Handler) as server:
        port = server.server_address[1]
        server.host_headers = {f"{HOST}:{port}", f"localhost:{port}"}
        server.examples = json.loads((ROOT / "resources" / "examples.json").read_text(encoding="utf-8"))
        server.setup = Setup(folder, ROOT / "integrations" / "K2ScenarioPrompt" / "__init__.py")
        server.scene_file = folder / "scenes.json"
        url = f"http://{HOST}:{port}/"
        lock.seek(1)
        lock.write(url.encode("ascii"))
        lock.truncate()
        lock.flush()
        print(f"K2 Scenario Studio: {url}", flush=True)
        if not args.no_browser:
            threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.setup.close()


def main():
    parser = argparse.ArgumentParser(description="Krea2-com-Scenario-Prompt-Generator")
    parser.add_argument("--port", type=int, default=0, help="0 = automatically select a free loopback port")
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    folder = (args.data_dir or storage_path()).expanduser().resolve()
    folder.mkdir(parents=True, exist_ok=True)
    lock_path = folder / "studio.lock"
    lock_path.touch()
    with lock_path.open("r+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            lock.seek(1)
            url = lock.read(128).decode("ascii", errors="ignore")
            if url.startswith(f"http://{HOST}:") and url.removeprefix(f"http://{HOST}:").rstrip("/").isdigit():
                print(f"K2 Scenario Studio is already running: {url}", flush=True)
                if not args.no_browser:
                    webbrowser.open(url)
            else:
                print("K2 Scenario Studio is starting. Try again in a few seconds.", flush=True)
            return
        serve(args, folder, lock)


if __name__ == "__main__":
    main()
