import concurrent.futures
import http.client
import json
import tempfile
import threading
import time
import unittest
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import resource_library
import scene_layout
from app import ROOT, StudioHandler
from generation import Generations
from model_gateway import ModelSettings


class GenerationTests(unittest.TestCase):
    def test_cancel_disconnects_only_matching_request_and_releases_worker(self):
        started, disconnected = threading.Event(), threading.Event()

        class Upstream(BaseHTTPRequestHandler):
            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if "slow" in data["messages"][-1]["content"]:
                    self.connection.settimeout(3)
                    started.set()
                    if self.connection.recv(1) == b"":
                        disconnected.set()
                    return
                fixture = dict.fromkeys(scene_layout.CARD_TEXT, "台灯照亮空桌")
                fixture.update(cards="none", open_below=False, tags=["wide"])
                body = json.dumps({"choices": [{"message": {"content": json.dumps(fixture)}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), Upstream) as model, \
             ThreadingHTTPServer(("127.0.0.1", 0), StudioHandler) as studio, \
             concurrent.futures.ThreadPoolExecutor() as tasks:
            host = f"127.0.0.1:{studio.server_port}"
            studio.host_headers = {host}
            studio.model_settings = ModelSettings()
            studio.setup = SimpleNamespace(backend=(f"http://127.0.0.1:{model.server_port}", "qwen-test", ""),
                                           process=None, last={"busy": False})
            studio.generations = Generations()
            studio.operations = threading.Lock()
            for server in (model, studio):
                threading.Thread(target=server.serve_forever, daemon=True).start()

            def post(path, body):
                conn = http.client.HTTPConnection(host, timeout=5)
                try:
                    conn.request("POST", path, json.dumps(body), {
                        "Origin": "http://" + host, "Content-Type": "application/json",
                    })
                    response = conn.getresponse()
                    return response.status, json.loads(response.read())
                finally:
                    conn.close()

            try:
                identifier = str(uuid.uuid4())
                other = str(uuid.uuid4())
                request = {"request_id": identifier, "description": "slow 空房间的台灯", "no_people": True}
                generation = tasks.submit(post, "/api/scenes/plan", request)
                self.assertTrue(started.wait(3))
                self.assertEqual(post("/api/generation/cancel", {"id": other}), (200, {"accepted": False}))
                self.assertEqual(post("/api/scenes/plan", {**request, "request_id": other})[0], 409)
                start = time.monotonic()
                self.assertEqual(post("/api/generation/cancel", {"id": identifier}), (200, {"accepted": True}))
                status, body = generation.result(2)
                self.assertEqual((status, body["diagnostic"]["code"]), (409, "cancelled"))
                self.assertLess(time.monotonic() - start, 2)
                self.assertTrue(disconnected.wait(2))
                self.assertEqual(post("/api/generation/cancel", {"id": identifier}), (200, {"accepted": False}))
                status, body = post("/api/scenes/plan", {**request, "request_id": other, "description": "空房间的台灯"})
                self.assertEqual(status, 200, body)
                self.assertIn("wide", body["tags"])
                self.assertNotIn("subject_side", body["plan"])
            finally:
                studio.shutdown()
                model.shutdown()

    def test_bundled_resources_install_once_and_remain_user_editable(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            resource_library.configure(root, ROOT / "resources")
            entries = resource_library.read_library()
            self.assertEqual(sum(item["kind"] == "scene" for item in entries), 23)
            self.assertEqual(sum(item["kind"] == "character" for item in entries), 2)
            for entry in entries:
                self.assertFalse(entry["added"])
                self.assertTrue(resource_library.image_path(entry["image"]).is_file())
            resource_library.delete_item(entries[0]["id"])
            resource_library.configure(root, ROOT / "resources")
            self.assertEqual(len(resource_library.read_library()), 24)


if __name__ == "__main__":
    unittest.main()
