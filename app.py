import argparse
import http.client
import json
import os
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import character_analysis
import character_writer
import resource_library
import scene_writer
import scene_layout
from scene_diagnostics import PEOPLE_ONLY_TAGS, PROTAGONIST_APPEARANCE, SceneInputError, field_action, source_clauses, validate_brief, validate_camera_tags
from model_gateway import ModelProblem, ModelSettings, PROVIDERS, RemoteProfile, complete
from generation import Cancelled, Generations
from setup_engine import Setup, hardware, storage_path
from scene_catalog import PUBLIC_GROUPS, TAG_CATALOG, TAG_TERMS


ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
MAX_BODY = 512 * 1024
MAX_UPLOAD_BODY = 16 * 1024 * 1024
STATIC_FILES = {
    "/runtime-controls.js": "runtime-controls.js",
    "/appearance.js": "appearance.js",
    "/generation-controls.js": "generation-controls.js",
}
PAGES = {"/studio": "studio.html", "/scenes": "studio.html", "/characters": "characters.html",
         "/model-settings": "model-settings.html", "/resources": "resources.html", "/setup": "setup.html"}
UPLOAD_ROUTES = ("/api/resources", "/api/resources/import", "/api/appearance")
SCENE_ROUTES = ("/api/scenes/plan", "/api/scenes/suggest", "/api/scenes/draft", "/api/scenes")
CHAR_ROUTES = ("/api/characters/draft", "/api/characters/analysis", "/api/characters/generate",
               "/api/characters/preview", "/api/characters/save", "/api/characters/export")
STORAGE_ROUTES = ("/api/scenes", "/api/characters/preview", "/api/characters/save", "/api/characters/export")
STYLE_ROUTES = ("/api/scenes/styles", "/api/scenes/style-inserts")
SETUP_ROUTES = ("detect", "connect", "managed", "download", "comfy", "bridge")


class StudioHandler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def editorial_presets(self):
        root = self.server.setup.comfy_root
        if root is not None:
            path = (root / "custom_nodes" / "Comfyui-K2-Editorial" / "presets").resolve()
            if path.is_relative_to(root) and (path / "characters.json").is_file():
                return path
        return None

    def runtime_state(self):
        setup = self.server.setup
        remote = self.server.model_settings.active()
        config = setup.config()
        managed = bool(setup.process and setup.process.poll() is None)
        mode = ("cpu" if config.get("mode") == "cpu" else "gpu") if managed else ""
        return {"mode": mode, "target": None, "ready": bool(remote or setup.backend),
                "busy": self.server.generations.active is not None or setup.last["busy"],
                "error": "", "source": "remote" if remote else "local",
                "switchable": managed, "cpu_threads": max(1, min(8, (os.cpu_count() or 2) // 2)),
                "remote_model": remote.model if remote else ""}

    def send_bytes(self, status, content_type, content):
        if getattr(self, "generation", None):
            self.generation.check()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-K2-Scene-Studio", "1")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; "
            "img-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        )
        self.end_headers()
        self.wfile.write(content)

    def send_json(self, status, value):
        content = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_bytes(status, "application/json; charset=utf-8", content)

    def require_local_host(self):
        if self.headers.get("Host") in self.server.host_headers:
            return True
        self.send_json(403, {"error": "请通过本机地址打开场景台。"})
        return False

    def do_GET(self):
        if not self.require_local_host():
            return
        route = urlsplit(self.path)
        if route.path == "/":
            ready = self.server.setup.backend or self.server.model_settings.active()
            self.send_response(303)
            self.send_header("Location", "/studio" if ready else "/setup?first=1")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
        elif route.path in PAGES:
            page = (ROOT / "web" / PAGES[route.path]).read_bytes()
            self.send_bytes(200, "text/html; charset=utf-8", page)
        elif route.path == "/api/setup":
            self.send_json(200, self.server.setup.state())
        elif route.path == "/api/hardware":
            self.send_json(200, hardware(self.server.setup.folder))
        elif route.path.startswith("/resources/images/"):
            try:
                path = resource_library.image_path(route.path.rsplit("/", 1)[-1])
            except ValueError:
                self.send_json(404, {"error": "找不到这张图片。"})
                return
            except FileNotFoundError:
                self.send_json(404, {"error": "找不到这张图片。"})
                return
            self.send_bytes(200, next(key for key, value in resource_library.IMAGE_TYPES.items()
                                      if value == path.suffix[1:]), path.read_bytes())
        elif route.path == "/assets/user-background":
            path, mime = resource_library.background_file()
            if not path:
                self.send_json(404, {"error": "还没有设置背景图。"})
                return
            self.send_bytes(200, mime, path.read_bytes())
        elif route.path == "/api/resources/export":
            params = parse_qs(route.query)
            wanted = params.get("id", [""])[0]
            try:
                item = next(entry for entry in resource_library.read_library() if entry["id"] == wanted)
            except (StopIteration, ValueError):
                self.send_json(404, {"error": "没有找到这条资源。"})
                return
            self.send_bytes(200, "text/plain; charset=utf-8", resource_library.export_text(item).encode("utf-8"))
        elif route.path == "/api/appearance":
            path, _ = resource_library.background_file()
            self.send_json(200, {"background": "/assets/user-background?v=" + path.name if path else ""})
        elif route.path == "/api/resources":
            try:
                self.send_json(200, {"items": resource_library.read_library(),
                                     "kinds": resource_library.KINDS, "origins": resource_library.ORIGINS})
            except ValueError as error:
                self.send_json(500, {"error": str(error)})
        elif route.path in STATIC_FILES:
            filename = STATIC_FILES[route.path]
            try:
                content = (ROOT / "web" / filename).read_bytes()
            except OSError:
                self.send_json(404, {"error": "找不到这个页面资源。"})
                return
            self.send_bytes(200, "application/javascript; charset=utf-8", content)
        elif route.path == "/api/runtime":
            self.send_json(200, self.runtime_state())
        elif route.path == "/api/model":
            self.send_json(200, {**self.server.model_settings.status(), "providers": PROVIDERS})
        elif route.path in ("/api/characters", "/api/characters/search", "/api/characters/reference"):
            params = parse_qs(route.query)
            try:
                if route.path.endswith("/search"):
                    value = character_writer.search(self.editorial_presets(), params.get("q", [""])[0][:180])
                elif route.path.endswith("/reference"):
                    value = character_writer.reference(self.editorial_presets(), params.get("id", [""])[0][:180])
                else:
                    value = {"cards": character_writer.read_library(self.server.character_file), "fields": character_writer.FIELDS,
                             "tags": character_analysis.PUBLIC_TAGS, "comfy_export": self.editorial_presets() is not None}
                self.send_json(200, value)
            except ValueError as error:
                self.send_json(400, {"error": str(error)})
            except (OSError, KeyError):
                self.send_json(500, {"error": "无法读取本机角色库，请检查文件。"})
        elif self.path == "/api/scenes/styles":
            try:
                self.send_json(200, {"styles": scene_writer.read_styles(self.server.styles_file)})
            except (OSError, ValueError, KeyError):
                self.send_json(500, {"error": "无法读取本机风格预设。"})
        elif self.path == "/api/scenes":
            try:
                scenes = scene_writer.read_scenes(self.server.scene_file)
            except (OSError, ValueError, KeyError):
                self.send_json(500, {"error": "无法读取自定场景库，请检查文件是否可读。"})
                return
            self.send_json(200, {"scenes": scenes, "groups": PUBLIC_GROUPS, "ratios": scene_writer.ASPECTS,
                                 "card_choices": scene_layout.CARD_CHOICES, "people_only_tags": sorted(PEOPLE_ONLY_TAGS),
                                 "comfy_export": bool(self.server.setup.comfy_root), "examples": self.server.examples})
        elif route.path == "/health":
            ready = self.runtime_state()["ready"]
            self.send_json(200 if ready else 503, {"ready": ready})
        else:
            self.send_json(404, {"error": "找不到这个页面。"})

    def do_POST(self):
        if not self.require_local_host():
            return
        setup_route = self.path.removeprefix("/api/setup/") if self.path.startswith("/api/setup/") else ""
        if self.path not in ("/api/runtime", "/api/model", "/api/model/test", "/api/resources",
                             "/api/resources/delete", "/api/resources/import", "/api/appearance",
                             "/api/comfy/export", "/api/generation/cancel",
                             *SCENE_ROUTES, *CHAR_ROUTES, *STYLE_ROUTES) and setup_route not in SETUP_ROUTES:
            self.send_json(404, {"error": "找不到这个接口。"})
            return
        if self.headers.get("Origin") != f"http://{self.headers['Host']}":
            self.send_json(403, {"error": "请从本机网页操作。"})
            return
        if self.headers.get_content_type() != "application/json":
            self.send_json(415, {"error": "消息格式无效。"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= (MAX_UPLOAD_BODY if self.path in UPLOAD_ROUTES else MAX_BODY):
                raise ValueError
            body = self.rfile.read(length)
        except ValueError:
            self.send_json(400, {"error": "请求为空或太长，请检查内容。"})
            return
        try:
            data = json.loads(body)
            if not isinstance(data, dict):
                raise ValueError("请提交有效的 JSON 对象。")
            if setup_route:
                self.handle_setup(setup_route, data)
            elif self.path == "/api/generation/cancel":
                self.send_json(200, {"accepted": self.server.generations.cancel(data.get("id"))})
            elif self.path == "/api/comfy/export":
                self.send_json(201, {"file": self.server.setup.export(data.get("prompt"))})
            elif self.path in ("/api/resources", "/api/resources/delete", "/api/resources/import", "/api/appearance"):
                self.handle_library(body)
            elif self.path in ("/api/model", "/api/model/test"):
                self.handle_model_settings(body)
            elif self.path == "/api/scenes/styles":
                self.send_json(200, {"styles": scene_writer.save_style(self.server.styles_file, data)})
            elif self.path == "/api/scenes/style-inserts":
                self.send_json(200, {"scene": scene_writer.update_scene_styles(self.server.scene_file, data)})
            elif self.path == "/api/runtime":
                self.switch_runtime(data)
            elif self.path in STORAGE_ROUTES:
                self.dispatch_post(body)
            else:
                self.generate(body, data)
        except ModelProblem as problem:
            self.send_json(problem.status, problem.body())
        except ValueError as error:
            self.send_json(400, {"error": str(error)})
        except (OSError, KeyError, TypeError):
            self.send_json(500, {"error": "无法完成本机操作，请检查数据文件、连接与权限。"})

    def handle_setup(self, action, data):
        setup = self.server.setup
        operations = {
            "detect": (setup.detect, ()),
            "connect": (setup.connect, (data.get("url", ""), data.get("model", ""), data.get("key", ""))),
            "managed": (setup.managed, (data,)),
            "download": (setup.download, (data.get("kind"), data.get("source"))),
            "comfy": (setup.connect_comfy, (data.get("url", ""), data.get("folder", ""))),
            "bridge": (setup.install_bridge, ()),
        }
        with self.server.operations:
            if self.server.generations.active and action in ("detect", "connect", "managed"):
                raise ModelProblem("busy", "请等当前生成结束或安全取消。", status=409)
            setup.start(operations[action][0], *operations[action][1])
        self.send_json(202, setup.state())

    def switch_runtime(self, data):
        mode = data.get("mode")
        if mode not in ("cpu", "gpu"):
            raise ValueError("请选择 CPU 或 GPU。")
        setup = self.server.setup
        if not self.runtime_state()["switchable"]:
            raise ValueError("外部模型由原启动程序切换设备，或在环境向导改用托管模型。")
        config = setup.config()
        # A downloaded CPU runtime and a Vulkan runtime use different folders.
        previous = str(config.get("runtime_path") or "")
        if previous and Path(previous).is_relative_to(setup.folder / "runtime"):
            config["runtime_path"] = ""
        with self.server.operations:
            if self.server.generations.active:
                raise ModelProblem("busy", "请先取消当前任务或等待结束。", status=409)
            setup.start(setup.managed, {**config, "mode": "vulkan" if mode == "gpu" else "cpu"})
        self.send_json(202, self.runtime_state())

    def generate(self, body, data):
        setup = self.server.setup
        with self.server.operations:
            remote = self.server.model_settings.active()
            backend = setup.backend
            if not remote and (not backend or setup.last["busy"]):
                raise ModelProblem("local_not_ready", "请先在环境设置连接并验证模型。", status=503)
            if not remote and setup.process and setup.process.poll() is not None:
                raise ModelProblem("local_not_ready", "托管 Qwen 已退出。请在环境设置重新启动。", status=503)
            job = self.server.generations.start(data.get("request_id"), bool(remote))
        if not job:
            raise ModelProblem("busy", "已有生成任务在运行，请等它结束。", status=409)
        self.generation = job
        self.remote_model = remote
        self.local_model = RemoteProfile("chat", backend[0] + "/v1", backend[1], backend[2]) if backend else None
        cancelled = False
        try:
            self.dispatch_post(body)
        except Cancelled:
            cancelled = True
        finally:
            self.generation = None
            self.server.generations.finish(job)
        if cancelled:
            message = ("已断开本次网络请求，服务商可能仍在处理或计费。" if job.remote else
                       "已取消本次生成，保留原有输入和草稿。")
            self.send_json(409, ModelProblem("cancelled", message, status=409).body())

    def handle_library(self, body):
        try:
            data = json.loads(body)
            if not isinstance(data, dict):
                raise ValueError("请填写资源内容。")
            if self.path == "/api/resources":
                self.send_json(200, {"item": resource_library.save_item(data)})
            elif self.path == "/api/resources/delete":
                resource_library.delete_item(str(data.get("id", "")))
                self.send_json(200, {"ok": True})
            elif self.path == "/api/resources/import":
                added, skipped = resource_library.import_files(data.get("files"))
                self.send_json(200, {"added": added, "skipped": skipped})
            elif data.get("clear"):
                resource_library.clear_background()
                self.send_json(200, {"background": ""})
            else:
                saved = resource_library.save_background(data.get("image"))
                self.send_json(200, {"background": "/assets/user-background?v=" + saved if saved else ""})
        except ValueError as error:
            self.send_json(400, {"error": str(error)})
        except OSError:
            self.send_json(500, {"error": "无法写入本机资源库，请检查文件夹权限。"})

    def handle_model_settings(self, body):
        try:
            data = json.loads(body)
            if not isinstance(data, dict):
                raise ValueError("请填写模型设置。")
            if self.path.endswith("/test"):
                profile = self.server.model_settings.candidate(data)
                schema = {"type": "object", "properties": {"ok": {"type": "boolean"}},
                          "required": ["ok"], "additionalProperties": False}
                reply = complete(profile, [{"role": "user", "content": 'Return exactly {"ok":true}.'}],
                                 "model_test", schema, 384)
                if reply != {"ok": True}:
                    raise ModelProblem("test_answer", "接口连通，但测试内容不是预期结果。",
                                       stage="测试网络连接", hint="使用支持结构化输出的文本模型。")
                self.send_json(200, {"ok": True, "message": "连接与结构化输出测试通过。"})
            else:
                self.send_json(200, self.server.model_settings.configure(data))
        except ModelProblem as problem:
            self.send_json(problem.status, problem.body())
        except ValueError as error:
            self.send_json(400, {"error": str(error)})

    def dispatch_post(self, body):
        try:
            if self.path in CHAR_ROUTES:
                self.handle_character_request(body)
            else:
                self.handle_scene_request(body)
        except ModelProblem as problem:
            self.send_json(problem.status, problem.body())

    def handle_character_request(self, body):
        try:
            data = json.loads(body)
            if not isinstance(data, dict):
                raise ValueError("请检查人物卡内容。")
            if self.path.endswith("/analysis"):
                try:
                    self.send_json(200, character_analysis.propose(self.scene_json, data))
                except (OSError, http.client.HTTPException):
                    self.send_json(503, {"error": "暂时无法连接本地 Qwen。原文可保留并重试。"})
                return
            if self.path.endswith("/draft"):
                messages, sources = character_writer.extract_messages(data, self.editorial_presets())
                try:
                    raw = self.scene_json(messages, "character_proposal", character_writer.REVIEW_SCHEMA, 1900)
                    proposal = character_writer.proposals(raw, sources)
                except (OSError, http.client.HTTPException):
                    self.send_json(503, {"error": "暂时无法连接本地 Qwen。"})
                    return
                except (ValueError, TypeError, KeyError, IndexError, AttributeError):
                    self.send_json(502, {"error": "Qwen 返回的中文特征卡不完整，请缩短说明再试。"})
                    return
                self.send_json(200, proposal)
                return
            if self.path.endswith("/generate"):
                if data.get("confirmed") is not True:
                    raise ValueError("请先核对并确认中文特征。")
                if "analysis" in data:
                    analysis = character_analysis.validate_analysis(data["analysis"])
                    try:
                        card = character_analysis.english_card(self.scene_json, analysis, data, character_writer.FIELDS)
                    except (OSError, http.client.HTTPException):
                        self.send_json(503, {"error": "暂时无法连接本地 Qwen。中文确认结果可保留并重试。"})
                        return
                    profile = character_writer.preview({**data, "card": card}, self.editorial_presets())
                    self.send_json(200, {"card": card, "stamp": character_writer.generation_stamp(data, card),
                                         "prompt": profile["prompt"], "outfit": profile["outfit"],
                                         "measurements": profile["measurements"]})
                    return
                units = character_writer.detail_units(character_writer.confirmed_facts(data, self.editorial_presets()))
                card = dict.fromkeys(character_writer.FIELDS, "")
                if any(units.values()):
                    try:
                        for attempt in range(2):
                            raw = self.scene_json(character_writer.translation_messages(units, retry=attempt == 1),
                                                  "character_detail_translation", character_writer.SCHEMA,
                                                  character_analysis.ENGLISH_OUTPUT_TOKENS)
                            try:
                                card = character_writer.clean_translation(raw, units)
                                break
                            except ValueError:
                                if attempt:
                                    raise
                    except (OSError, http.client.HTTPException):
                        self.send_json(503, {"error": "暂时无法连接本地 Qwen。"})
                        return
                    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
                        self.send_json(502, {"error": "Qwen 没有完整译出确认的特征，请缩短单栏或重试。"})
                        return
                profile = character_writer.preview({**data, "card": card}, self.editorial_presets())
                self.send_json(200, {"card": card, "stamp": character_writer.generation_stamp(data, card),
                                     "prompt": profile["prompt"], "outfit": profile["outfit"],
                                     "measurements": profile["measurements"]})
                return
            if ("review" in data or "analysis" in data) and not character_writer.current_generation(data):
                raise ValueError("人物特征已改动，请重新确认并生成英文。")
            profile = character_writer.preview(data, self.editorial_presets())
            if self.path.endswith("/save"):
                self.send_json(201, character_writer.save(self.server.character_file, data, profile))
            elif self.path.endswith("/export"):
                self.send_json(201, character_writer.export(profile, self.editorial_presets(), self.server.setup.folder / "export-backups"))
            else:
                self.send_json(200, {"prompt": profile["prompt"], "outfit": profile["outfit"],
                                     "measurements": profile["measurements"]})
        except FileExistsError as error:
            self.send_json(409, {"error": str(error)})
        except ValueError as error:
            self.send_json(400, {"error": str(error)})
        except (OSError, KeyError, IndexError, TypeError):
            self.send_json(500, {"error": "无法保存或读取本机人物数据，请检查插件和标准档。"})

    def handle_scene_request(self, body):
        saving = self.path == "/api/scenes"
        planning = self.path.endswith(("/plan", "/suggest"))
        input_stage = "保存场景" if saving else "检查场景输入" if planning else "核对构图卡"
        try:
            data = json.loads(body)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            problem = ModelProblem("scene_input", "未收到有效的场景输入。", stage=input_stage, status=400)
            self.send_json(problem.status, problem.body())
            return
        no_people = data.get("no_people") is True
        try:
            if saving:
                scene = scene_writer.save_scene(self.server.scene_file, data)
                self.send_json(201, {"scene": scene})
                return
            description, ratio, tags = scene_writer.scene_settings(data)
            excluded = scene_writer.clean_tags(data.get("excluded_tags", []))
            if planning:
                validate_camera_tags(tags)
                validate_brief(description, tags, no_people=no_people)
            else:
                tags = scene_writer.choose_tags(description, tags, [], excluded, no_people=no_people)
                card = scene_layout.validate_plan(data.get("plan"), tags, no_people=no_people)
        except FileExistsError as error:
            problem = ModelProblem("scene_name_conflict", str(error), stage=input_stage, status=409, actions=[field_action("name")])
            self.send_json(problem.status, problem.body())
            return
        except SceneInputError as error:
            problem = ModelProblem("scene_input", str(error), stage=input_stage,
                                   details=error.details, actions=error.actions, status=400)
            self.send_json(problem.status, problem.body())
            return
        except ValueError as error:
            problem = ModelProblem("scene_input", str(error), stage=input_stage, status=400)
            self.send_json(problem.status, problem.body())
            return
        except (OSError, KeyError):
            problem = ModelProblem("scene_storage", "无法写入本机场景库。", stage=input_stage,
                                   hint="检查数据目录的文件权限，或先复制当前提示词。", status=500)
            self.send_json(problem.status, problem.body())
            return

        try:
            if planning:
                catalog = ({group: {key: label for key, label in labels.items() if key not in PEOPLE_ONLY_TAGS}
                            for group, labels in TAG_CATALOG.items()} if no_people else TAG_CATALOG)
                terms = [key for key in TAG_TERMS if key not in PEOPLE_ONLY_TAGS] if no_people else TAG_TERMS
                messages = scene_layout.plan_messages(description, ratio, tags, catalog, no_people=no_people)
                proposed = self.scene_json(messages, "scene_plan", scene_layout.plan_schema(terms, no_people=no_people), 4000)
                suggested = scene_writer.clean_tags(proposed.pop("tags"), no_people=no_people)
                picked = scene_writer.choose_tags(description, tags, suggested, excluded, no_people=no_people)
                plan = scene_layout.normalize_plan(proposed, description, picked)
                self.send_json(200, {"tags": picked, "plan": plan})
                return

            issues = []
            for _ in range(2):
                messages = scene_layout.detail_messages(description, ratio, tags, card, issues, no_people=no_people)
                details = scene_layout.without_redundant_axis(
                    self.scene_json(messages, "scene_detail", scene_layout.DETAIL_SCHEMA, 2200))
                issues = scene_layout.detail_issues(details, tags, card, no_people=no_people)
                if not issues:
                    prompt = scene_layout.compile_prompt(ratio, tags, card, details, no_people=no_people)
                    self.send_json(200, {"prompt": prompt, "tags": tags, "plan": card})
                    return
            source = []
            if any("Remove character appearance" in issue for issue in issues):
                source = [clause for clause in source_clauses(description) if PROTAGONIST_APPEARANCE.search(clause["text"])]
            hint = ("原文包含主角外观或服装。可将标出的外观要求移到人物台，再生成场景。" if source else
                    "下列内容来自这次模型生成的英文稿。可以保留当前原文和标签重试。")
            problem = ModelProblem("scene_consistency", "模型重写后仍未通过英文场景检查。", stage="检查英文场景正文",
                                   details=scene_layout.explain_detail_issues(details, issues), hint=hint,
                                   actions=[*source, {"kind": "retry"}], status=422)
            self.send_json(problem.status, problem.body())
        except (ValueError, KeyError, IndexError, AttributeError, TypeError):
            problem = ModelProblem("scene_compilation", "模型结果未能装入场景模板。",
                                   stage="装配场景卡" if planning else "装配英文场景", actions=[{"kind": "retry"}],
                                   hint="暂未发现可定位的原文或标签问题，可以用当前设定重试。")
            self.send_json(problem.status, problem.body())

    def scene_json(self, messages, name, schema, max_tokens):
        remote = getattr(self, "remote_model", None)
        self.generation.check()
        return complete(remote or self.local_model, messages, name, schema, max_tokens,
                        local=not remote, sender=self.generation.sender)

def serve(args, folder, lock):
    with ThreadingHTTPServer((HOST, args.port), StudioHandler) as server:
        port = server.server_address[1]
        server.host_headers = {f"{HOST}:{port}", f"localhost:{port}"}
        server.examples = json.loads((ROOT / "resources" / "examples.json").read_text(encoding="utf-8"))
        server.setup = Setup(folder, ROOT / "integrations" / "K2ScenarioPrompt" / "__init__.py")
        server.scene_file = folder / "scenes.json"
        server.styles_file = folder / "scene-styles.json"
        server.character_file = folder / "characters.json"
        server.model_settings = ModelSettings()
        server.generations = Generations()
        server.operations = threading.Lock()
        resource_library.configure(folder, ROOT / "resources")
        if not server.setup.config().get("backend") and not server.setup.last["busy"]:
            server.setup.start(server.setup.detect)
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
