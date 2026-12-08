"""Local backend discovery, hardware checks and verified on-demand dependencies."""

import ctypes
import hashlib
import http.client
import json
import os
import platform
import re
import secrets
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from ctypes import wintypes
from pathlib import Path


GIB = 1024 ** 3
WIN_X64 = os.name == "nt" and platform.machine().lower() in {"amd64", "x86_64"}
LOOPBACK = {"localhost", "127.0.0.1", "::1"}
MODEL_FILE = "Qwen3.5-4B-Q4_K_M.gguf"
MODEL_SIZE = 2740937888
MODEL_HASH = "00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4"
MODEL_SOURCES = {
    "modelscope": "https://modelscope.cn/models/unsloth/Qwen3.5-4B-GGUF/resolve/master/" + MODEL_FILE,
    "huggingface": "https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/resolve/main/" + MODEL_FILE,
}
RUNTIMES = {
    "cpu": (18559540, "a7f99cc644d51b6c8e1da2bb7436f41e29076afce301f6db6cc44c838814821c"),
    "vulkan": (32127055, "2ee2c0e0bc835ffe8559809d4d665988d008e07a72de5b58ec0b6be171b68b39"),
}
RUNTIME_TAG = "b11135"
SERVER_MODEL = "scenario-qwen"


def storage_path():
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "K2ScenarioStudio"
    if platform.system() == "Darwin":
        return Path.home() / "Library" / "Application Support" / "K2ScenarioStudio"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "k2-scenario-studio"


def atomic_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temp = Path(file.name)
        try:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        except BaseException:
            file.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def local_url(value, *, model=False):
    try:
        parsed = urllib.parse.urlsplit(value.strip())
        port = parsed.port
    except (ValueError, AttributeError):
        raise ValueError("请输入本机 HTTP 地址，例如 http://127.0.0.1:8080。") from None
    allowed_paths = ("", "/", "/v1", "/v1/") if model else ("", "/")
    if (parsed.scheme != "http" or parsed.hostname not in LOOPBACK or parsed.username is not None or
            port is None or not 1 <= port <= 65535 or parsed.query or parsed.fragment or parsed.path not in allowed_paths):
        raise ValueError("只接受带端口的本机 HTTP 地址，模型地址可附带 /v1。")
    host = "[::1]" if parsed.hostname == "::1" else "127.0.0.1"
    return f"http://{host}:{port}"


def json_request(base, path, *, body=None, key="", timeout=5):
    address = urllib.parse.urlsplit(base)
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    conn = http.client.HTTPConnection(address.hostname, address.port, timeout=timeout)
    try:
        conn.request("GET" if body is None else "POST", path,
                     None if body is None else json.dumps(body).encode(), headers)
        res = conn.getresponse()
        if res.status != 200:
            raise ValueError(f"本机服务返回 HTTP {res.status}。")
        return json.loads(res.read(4 * 1024 * 1024))
    finally:
        conn.close()


def hardware(directory):
    total = free = 0
    cpu = platform.processor() or platform.machine()
    if os.name == "nt":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                cpu = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip() or cpu
        except OSError:
            pass

        class MemoryStatus(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                (name, ctypes.c_ulonglong) for name in ("total", "free", "page_total", "page_free", "virtual_total", "virtual_free", "extended")
            ]
        status = MemoryStatus()
        status.length = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            total, free = status.total, status.free
    elif Path("/proc/meminfo").exists():
        rows = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
        total = int(rows["MemTotal"].split()[0]) * 1024
        free = int(rows.get("MemAvailable", rows["MemFree"]).split()[0]) * 1024
    gpus = []
    try:
        probe = subprocess.check_output(["nvidia-smi", "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"],
                                        stderr=subprocess.DEVNULL, text=True, errors="replace", timeout=3,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for row in probe.splitlines():
            name, capacity, available = row.rsplit(",", 2)
            gpus.append({"name": name.strip(), "total_mib": int(capacity), "free_mib": int(available)})
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    best_gpu = max((g["free_mib"] for g in gpus), default=0)
    mode = "vulkan" if WIN_X64 and best_gpu >= 6144 else "cpu"
    ctx = 8192 if (mode == "vulkan" and best_gpu >= 8192 and free >= 8 * GIB) else 4096
    warnings = []
    if total and total < 12 * GIB:
        warnings.append("总内存低于 12 GiB。优先使用已经验证的小模型或已有后端。")
    if total and free < 6 * GIB:
        warnings.append("可用内存低于 6 GiB。启动 4B 前先关掉占内存的程序。")
    if mode == "cpu":
        warnings.append("当前建议 CPU 低占用配置。AMD/Intel 显存或 Vulkan 能力需另行实测。")
    if shutil.disk_usage(directory).free < 4 * GIB:
        warnings.append("数据盘可用空间低于 4 GiB。模型下载前请释放空间。")
    return {"cpu": cpu, "ram_gib": round(total / GIB, 1), "ram_free_gib": round(free / GIB, 1),
            "disk_free_gib": round(shutil.disk_usage(directory).free / GIB, 1), "threads": os.cpu_count() or 1,
            "gpus": gpus, "mode": mode, "ctx": ctx, "warnings": warnings, "managed_windows": WIN_X64}


def managed_job(process):
    """Keep the Windows model child tied to the lifetime of the app."""
    class BasicLimits(ctypes.Structure):
        _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64),
                    ("flags", wintypes.DWORD), ("minimum_working_set", ctypes.c_size_t),
                    ("maximum_working_set", ctypes.c_size_t), ("process_count", wintypes.DWORD),
                    ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD), ("scheduling", wintypes.DWORD)]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [("basic", BasicLimits), ("io_counters", ctypes.c_uint64 * 6),
                    ("memory_limits", ctypes.c_size_t * 4)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = (wintypes.LPVOID, wintypes.LPCWSTR)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD)
    kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise ctypes.WinError(ctypes.get_last_error())
    limits = ExtendedLimits()
    limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if (not kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
            or not kernel.AssignProcessToJobObject(job, wintypes.HANDLE(int(process._handle)))):
        error = ctypes.WinError(ctypes.get_last_error())
        kernel.CloseHandle(job)
        raise error
    return lambda: kernel.CloseHandle(job)


class Setup:
    def __init__(self, folder, bridge_source):
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)
        self.bridge_source = bridge_source
        self.settings = folder / "settings.json"
        self.lock = threading.Lock()
        self.process = None
        self.process_files = None
        self.close_job = None
        self.backend = None
        self.comfy_url = ""
        self.comfy_root = None
        self.last = {"busy": False, "message": "请先检查环境并连接模型。"}
        self.resume()

    def state(self):
        return {**self.last, "ready": self.backend is not None,
                "model": self.backend[1] if self.backend else "", "comfy_url": self.comfy_url,
                "comfy_export": bool(self.comfy_root), "model_installed": (self.folder / "models" / MODEL_FILE).is_file()}

    def start(self, worker, *args):
        if not self.lock.acquire(blocking=False):
            raise ValueError("已有设置操作正在进行。")
        self.last = {"busy": True, "message": "正在检查本机环境…"}

        def run():
            try:
                self.last = {"busy": False, "message": worker(*args)}
            except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, zipfile.BadZipFile,
                    subprocess.SubprocessError, http.client.HTTPException) as err:
                self.last = {"busy": False, "error": True, "message": str(err) or "设置失败，请检查路径和服务。"}
            finally:
                self.lock.release()

        threading.Thread(target=run, daemon=True).start()

    def config(self):
        try:
            settings = json.loads(self.settings.read_text(encoding="utf-8"))
            return settings if isinstance(settings, dict) else {}
        except (OSError, ValueError):
            return {}

    def remember(self, **items):
        config = self.config()
        config.update(items)
        atomic_text(self.settings, json.dumps(config, ensure_ascii=False, indent=2))

    def resume(self):
        data = self.config()
        self.comfy_url = data.get("comfy_url", "")
        folder = data.get("comfy_root")
        if folder and (Path(folder) / "main.py").is_file():
            self.comfy_root = Path(folder)
        if data.get("backend") == "managed":
            self.start(self.managed, data)
        elif data.get("backend") == "external":
            self.start(self.connect, data.get("url", ""), data.get("model", ""), "", False)

    def smoke(self, base, model, key):
        schema = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"], "additionalProperties": False}
        model_name = model.strip()
        if not model_name:
            names = [item["id"] for item in json_request(base, "/v1/models", key=key)["data"]]
            model_name = next((name for name in names if "qwen" in name.lower()), "")
        if not model_name:
            raise ValueError("这个服务未列出 Qwen。请填写已加载的模型 ID 后测试。")
        data = json_request(base, "/v1/chat/completions", key=key, timeout=60, body={
            "model": model_name, "messages": [{"role": "user", "content": "Return the JSON object {\"ok\": true}."}],
            "temperature": 0, "max_tokens": 96, "stream": False,
            "response_format": {"type": "json_schema", "json_schema": {"name": "connection_test", "strict": True, "schema": schema}},
        })
        if json.loads(data["choices"][0]["message"]["content"].strip()) != {"ok": True}:
            raise ValueError("模型未通过结构化 JSON 试跑。请确认模型及后端支持 JSON Schema。")
        return model_name

    def connect(self, value, model="", key="", remember=True):
        base = local_url(value, model=True)
        if not isinstance(model, str) or not isinstance(key, str) or len(key) > 8192 or "\n" in key or "\r" in key:
            raise ValueError("模型名或令牌格式无效。")
        name = self.smoke(base, model, key)
        if self.process and self.backend and self.backend[0] == base:
            return "当前启动的本机模型已连接。"
        if remember:
            self.remember(backend="external" if not key else "manual", url=base, model=name)
        self.close()
        self.backend = (base, name, key)
        return "本机模型连接成功，已通过 JSON 试跑。"

    def detect(self):
        for port in (8080, 11434, 1234, 8000):
            base = f"http://127.0.0.1:{port}"
            try:
                listing = json_request(base, "/v1/models", timeout=1)
                qwen = next((obj["id"] for obj in listing["data"] if "qwen" in obj.get("id", "").lower()), "")
                if qwen:
                    return self.connect(base, qwen)
            except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, http.client.HTTPException):
                continue
        raise ValueError("常用本机端口没有找到可直接连接的 Qwen。可填写模型地址，或指定 GGUF 文件。")

    def managed(self, data):
        if not WIN_X64:
            raise ValueError("当前平台请先启动本机模型服务，再连接其 API。")
        mode = data.get("mode", "cpu")
        if mode not in RUNTIMES:
            raise ValueError("请选择 CPU 或 Vulkan。")
        ctx = int(data.get("ctx", 4096))
        if ctx not in (4096, 8192):
            raise ValueError("请选择 4096 或 8192 上下文。")
        model = Path(data.get("model_path") or self.folder / "models" / MODEL_FILE).expanduser().resolve()
        with model.open("rb") as source:
            if model.suffix.lower() != ".gguf" or source.read(4) != b"GGUF":
                raise ValueError("请选择完整的 GGUF 模型文件。")
        own = self.folder / "runtime" / mode / "llama-server.exe"
        exe = Path(data.get("runtime_path") or own).expanduser().resolve()
        if exe.name.lower() != "llama-server.exe" or not exe.is_file():
            raise ValueError("请先安装所选运行时，或指定 llama-server.exe。")
        spec = hardware(self.folder)
        acknowledged = data.get("low_ack") is True
        if spec["ram_gib"] and spec["ram_free_gib"] < 6 and not acknowledged:
            raise ValueError("可用内存不足 6 GiB。若仍要继续，请确认低内存提示。")
        if mode == "vulkan" and spec["mode"] == "cpu" and not acknowledged:
            raise ValueError("未检测到至少 6 GiB 空闲 NVIDIA 显存。请选择 CPU，或在核实显存及驱动后确认继续。")
        device = "none"
        if mode == "vulkan":
            listing = subprocess.check_output([str(exe), "--list-devices"], cwd=exe.parent, stderr=subprocess.STDOUT,
                                              timeout=10, text=True, errors="replace",
                                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            entries = re.findall(r"^\s*(Vulkan\d+): (.*?) \((\d+) MiB, (\d+) MiB free\)\s*$", listing, re.M)
            compatible = [(int(free), label) for label, name, _, free in entries
                          if any(brand in name.upper() for brand in ("NVIDIA", "AMD", "RADEON", "ARC"))]
            if not compatible:
                raise ValueError("运行时没有检出可选的 Vulkan 独立显卡。请使用 CPU 或更新显卡驱动。")
            free_mib, device = max(compatible)
            if free_mib < 6144 and not acknowledged:
                raise ValueError("所选 Vulkan 设备空闲显存不足 6 GiB。请选择 CPU 或先关闭占显存的应用。")
        self.close()
        self.backend = None
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        key = secrets.token_urlsafe(32)
        self.process_files = tempfile.TemporaryDirectory(prefix="k2-scenario-")
        key_file = Path(self.process_files.name) / "server.key"
        logs = self.folder / "runtime-start.log"
        args = [str(exe), "--model", str(model), "--alias", SERVER_MODEL, "--host", "127.0.0.1", "--port", str(port),
                "--api-key-file", str(key_file), "--offline", "--no-webui", "--cors-origins", base,
                "--parallel", "1", "--reasoning", "off", "--ctx-size", str(ctx),
                "--n-gpu-layers", "0" if mode == "cpu" else "99", "--threads", str(max(1, min(8, (os.cpu_count() or 2) // 2))),
                "--sleep-idle-seconds", "45", "--device", device]
        try:
            key_file.write_text(key + "\n", encoding="ascii")
            with logs.open("w", encoding="utf-8") as output:
                self.process = subprocess.Popen(args, cwd=exe.parent, stdout=output, stderr=subprocess.STDOUT,
                                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                self.close_job = managed_job(self.process)
            for _ in range(90):
                if self.process.poll() is not None:
                    raise ValueError("模型未启动。请检查本地 runtime-start.log，或换用 CPU 运行时。")
                try:
                    if json_request(base, "/health", timeout=1).get("status") == "ok":
                        break
                except (OSError, ValueError, http.client.HTTPException):
                    pass
                time.sleep(1)
            else:
                raise ValueError("模型启动超时。请检查内存、驱动或 GGUF。")
            self.smoke(base, SERVER_MODEL, key)
            self.remember(backend="managed", mode=mode, ctx=ctx, model_path=str(model), runtime_path=str(exe))
            self.backend = (base, SERVER_MODEL, key)
        except BaseException:
            self.close()
            raise
        return "已启动本机 GGUF，并通过结构化输出试跑。"

    def download(self, kind, source):
        if kind == "model" and source in MODEL_SOURCES:
            if shutil.disk_usage(self.folder).free < MODEL_SIZE + 256 * 1024 ** 2:
                raise ValueError("磁盘空间不足。")
            self.transfer(MODEL_SOURCES[source], self.folder / "models" / MODEL_FILE, MODEL_HASH, MODEL_SIZE)
            return "Qwen 已下载并通过 SHA-256 校验，可以启动本机 GGUF。"
        if kind != "runtime" or source not in RUNTIMES or not WIN_X64:
            raise ValueError("下载选项无效或当前平台不支持。")
        name = f"llama-{RUNTIME_TAG}-bin-win-{source}-x64.zip"
        address = f"https://github.com/ggml-org/llama.cpp/releases/download/{RUNTIME_TAG}/{name}"
        root = self.folder / "runtime"
        root.mkdir(exist_ok=True)
        target = root / source
        if target.exists():
            raise ValueError("运行时目录已经存在。可直接启动，或选择其他运行时。")
        with tempfile.TemporaryDirectory(dir=root) as work:
            staging = Path(work)
            archive = staging / name
            size, digest = RUNTIMES[source]
            self.transfer(address, archive, digest, size)
            unpacked = staging / "unpacked"
            unpacked.mkdir()
            with zipfile.ZipFile(archive) as bundle:
                for info in bundle.infolist():
                    destination = (unpacked / info.filename).resolve()
                    if not destination.is_relative_to(unpacked.resolve()):
                        raise ValueError("运行时归档内含路径越界。")
                bundle.extractall(unpacked)
            executables = list(unpacked.rglob("llama-server.exe"))
            if len(executables) != 1:
                raise ValueError("运行时归档缺少 llama-server.exe。")
            executables[0].parent.rename(target)
        return "运行时已校验和安装。"

    def transfer(self, address, target, expected, expected_size):
        target.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".part", delete=False) as output:
            temp = Path(output.name)
            try:
                count = 0
                for _ in range(8):
                    headers = {"Accept-Encoding": "identity", "Cache-Control": "no-cache"}
                    if count:
                        headers["Range"] = f"bytes={count}-"
                    request = urllib.request.Request(address, headers=headers)
                    try:
                        with urllib.request.urlopen(request, timeout=35) as stream:
                            if stream.status == 206:
                                part = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", stream.headers.get("Content-Range", ""))
                                if not part or int(part[1]) != count or int(part[3]) != expected_size:
                                    raise ValueError("下载来源返回的续传位置或文件大小有误，请换来源重试。")
                            elif count or stream.status != 200:
                                raise ValueError("下载来源未接受续传请求，请换来源或手动下载。")
                            while chunk := stream.read1(1024 ** 2):
                                if count + len(chunk) > expected_size:
                                    raise ValueError("下载超过预期大小，已停止。")
                                output.write(chunk)
                                digest.update(chunk)
                                count += len(chunk)
                                self.last = {"busy": True, "message": f"已下载 {100 * count / expected_size:.1f}%，完成后校验 SHA-256。"}
                    except urllib.error.HTTPError:
                        raise
                    except (TimeoutError, ConnectionError, http.client.IncompleteRead):
                        pass
                    if count == expected_size:
                        break
                    self.last = {"busy": True, "message": "下载连接中断，正在尝试续传。"}
                    time.sleep(1)
                else:
                    raise ValueError("多次尝试后仍未收到完整文件，请换来源或手动下载。")
                if digest.hexdigest() != expected:
                    raise ValueError("下载文件 SHA-256 与发布记录不符。保留原文件，请换来源重试。")
                output.close()
                os.replace(temp, target)
            finally:
                output.close()
                temp.unlink(missing_ok=True)

    def connect_comfy(self, value, folder=""):
        base = local_url(value)
        if "system" not in json_request(base, "/system_stats"):
            raise ValueError("这个地址没有响应 ComfyUI 的系统信息。")
        root = Path(folder).expanduser().resolve() if folder else None
        if root and (not (root / "main.py").is_file() or not (root / "custom_nodes").is_dir()):
            raise ValueError("请选择同时包含 main.py 和 custom_nodes 的 ComfyUI 程序目录。")
        self.comfy_url, self.comfy_root = base, root
        self.remember(comfy_url=base, comfy_root=str(root) if root else "")
        return "ComfyUI 已连接。" + ("可以从场景台导出文本。" if root else "可以打开 ComfyUI 并粘贴提示词。")

    def install_bridge(self):
        if not self.comfy_root:
            raise ValueError("请先连接并填写 ComfyUI 程序目录。")
        folder = (self.comfy_root / "custom_nodes" / "K2ScenarioPrompt").resolve()
        if not folder.is_relative_to(self.comfy_root):
            raise ValueError("节点目录位于 ComfyUI 程序目录之外。")
        target = folder / "__init__.py"
        source = self.bridge_source.read_text(encoding="utf-8")
        if target.is_file() and target.read_text(encoding="utf-8") != source:
            raise ValueError("已有不同版本的节点文件，请在本机手动检查后再安装。")
        atomic_text(target, source)
        return "节点已安装。重启 ComfyUI 后搜索 K2 Scenario Prompt。"

    def export(self, prompt):
        if not self.comfy_root:
            raise ValueError("请先连接并填写 ComfyUI 程序目录。")
        if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 50000:
            raise ValueError("请输入不超过 50000 字的提示词。")
        folder = (self.comfy_root / "input" / "k2-scenarios").resolve()
        if not folder.is_relative_to(self.comfy_root):
            raise ValueError("输入目录位于 ComfyUI 程序目录之外。")
        name = "scenario-" + hashlib.sha256(prompt.encode()).hexdigest()[:12] + ".txt"
        atomic_text(folder / name, prompt.strip())
        return name

    def close(self):
        if self.close_job:
            self.close_job()
            self.close_job = None
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.process = None
        if self.process_files:
            self.process_files.cleanup()
            self.process_files = None
