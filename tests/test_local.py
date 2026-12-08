import hashlib
import importlib.util
import io
import json
import socket
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scene_writer import read_scenes, save_scene
from setup_engine import WIN_X64, Setup, hardware, local_url, managed_job


class DownloadResponse(io.BytesIO):
    def __init__(self, data, status=200, content_range=""):
        super().__init__(data)
        self.status = status
        self.headers = {"Content-Range": content_range}


class LocalTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)
        with socket.socket() as port:
            port.bind(("127.0.0.1", 0))
            self.url = f"http://127.0.0.1:{port.getsockname()[1]}"
        self.setup = Setup(self.root / "data", ROOT / "integrations/K2ScenarioPrompt/__init__.py")
        self.addCleanup(self.setup.close)

    def test_local_only(self):
        self.assertEqual(local_url(self.url + "/v1", model=True), self.url)
        for bad in ("https://example.invalid", "http://example.invalid:8080", self.url + "?x=1"):
            with self.assertRaises(ValueError):
                local_url(bad)

    def test_scene_storage_and_duplicate_names(self):
        target = self.root / "data/scenes.json"
        entry = {"name": "A park", "prompt": "Follow [CHARACTER].", "ratio": "16:9"}
        self.assertEqual(read_scenes(target), [])
        self.assertEqual(save_scene(target, entry)["raw"], entry["prompt"])
        with self.assertRaises(FileExistsError):
            save_scene(target, {**entry, "name": "a PARK"})
        self.assertEqual(len(read_scenes(target)), 1)

    def test_auth_key_stays_in_memory(self):
        response = {"choices": [{"message": {"content": json.dumps({"ok": True})}}]}
        with patch("setup_engine.json_request", return_value=response) as probe:
            self.setup.connect(self.url, "qwen-test", "memory-only")
        self.assertEqual(probe.call_args.kwargs["key"], "memory-only")
        self.assertEqual(self.setup.config()["backend"], "manual")
        self.assertNotIn("memory-only", self.setup.settings.read_text(encoding="utf-8"))

    def test_checksum_preserves_current_file_on_failure(self):
        file = self.root / "model"
        file.write_bytes(b"original")
        with patch("setup_engine.urllib.request.urlopen", return_value=DownloadResponse(b"tampered")):
            with self.assertRaises(ValueError):
                self.setup.transfer("https://example.invalid", file, hashlib.sha256(b"correct").hexdigest(), 8)
        self.assertEqual(file.read_bytes(), b"original")
        self.assertEqual(list(self.root.glob("*.part")), [])

    def test_download_resumes_from_written_bytes(self):
        target = self.root / "model"
        chunks = [DownloadResponse(b"abc"), DownloadResponse(b"def", 206, "bytes 3-5/6")]
        with patch("setup_engine.urllib.request.urlopen", side_effect=chunks) as fetch, patch("setup_engine.time.sleep"):
            self.setup.transfer("https://example.invalid", target, hashlib.sha256(b"abcdef").hexdigest(), 6)
        self.assertEqual(fetch.call_args.args[0].get_header("Range"), "bytes=3-")
        self.assertEqual(target.read_bytes(), b"abcdef")

    def test_comfy_export_and_character_placeholder(self):
        comfy = self.root / "comfy"
        comfy.mkdir()
        (comfy / "main.py").touch()
        (comfy / "custom_nodes").mkdir()
        with patch("setup_engine.json_request", return_value={"system": {}}):
            self.setup.connect_comfy(self.url, str(comfy))
        self.setup.install_bridge()
        name = self.setup.export("[CHARACTER] walks in the park.")
        node_file = comfy / "custom_nodes/K2ScenarioPrompt/__init__.py"
        spec = importlib.util.spec_from_file_location("test_scenario_node", node_file)
        module = importlib.util.module_from_spec(spec)
        folder_paths = types.SimpleNamespace(get_input_directory=lambda: str(comfy / "input"))
        with patch.dict(sys.modules, {"folder_paths": folder_paths}):
            spec.loader.exec_module(module)
        node = module.K2ScenarioPrompt()
        self.assertIn(name, node.INPUT_TYPES()["required"]["scenario"][0])
        self.assertEqual(node.load_text(name, "A cyclist"), ("A cyclist walks in the park.",))
        with self.assertRaises(ValueError):
            node.load_text("../settings.json", "A cyclist")

    def test_hardware_fields(self):
        data = hardware(self.root)
        self.assertGreaterEqual(data["threads"], 1)
        self.assertIn(data["mode"], ("cpu", "vulkan"))
        self.assertIn(data["ctx"], (4096, 8192))
        self.assertIsInstance(data["warnings"], list)

    @unittest.skipUnless(WIN_X64, "Windows process lifecycle")
    def test_closing_windows_job_stops_child(self):
        with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"]) as child:
            try:
                close = managed_job(child)
                close()
                child.wait(timeout=5)
            finally:
                if child.poll() is None:
                    child.kill()


if __name__ == "__main__":
    unittest.main()
