"""Build the standalone Windows EXE and archive only approved release inputs."""

import hashlib
import io
import marshal
import platform
import re
import subprocess
import sys
import tempfile
import types
import zipfile
from importlib.metadata import distribution
from pathlib import Path

from check_release import (DEPENDENCY_LICENSES, NAME, ROOT, SOURCE_FILES, WINDOWS_DOCS, WINDOWS_FILES,
                           audit_content, check_source, check_zip)

PAYLOADS = ("web/setup.html", "web/studio.html", "resources/examples.json",
            "integrations/K2ScenarioPrompt/__init__.py")


def archive(path, entries):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=7) as bundle:
        for name, data in entries:
            info = zipfile.ZipInfo(f"{NAME}/{name}")
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            bundle.writestr(info, data)


def check_module(name, code):
    if isinstance(code, types.CodeType):
        if re.match(r"^(?:[a-zA-Z]:[\\/]|/)", code.co_filename):
            raise ValueError(f"Absolute build path in bundled module {name}.")
        for item in code.co_consts:
            check_module(name, item)


def check_exe(path):
    from PyInstaller.archive.readers import CArchiveReader

    container = CArchiveReader(str(path))
    for name, (_, _, _, _, kind) in container.toc.items():
        audit_content(name, name)
        if kind == "s":
            check_module(name, marshal.loads(container.extract(name)))
        if name == "base_library.zip":
            with zipfile.ZipFile(io.BytesIO(container.extract(name))) as library:
                for filename in library.namelist():
                    if filename.endswith(".pyc"):
                        check_module(filename, marshal.loads(library.read(filename)[16:]))
    payloads = {name.replace("\\", "/") for name in container.toc}
    if not set(PAYLOADS).issubset(payloads):
        raise ValueError("A required UI, example, or node is missing from the EXE.")
    for name in container.toc:
        if name.endswith(".pyz"):
            modules = container.open_embedded_archive(name)
            for entry in modules.toc:
                check_module(entry, modules.extract(entry))


def main():
    if sys.platform != "win32" or platform.machine().lower() not in {"amd64", "x86_64"} or sys.maxsize <= 2**32:
        raise SystemExit("Build using 64-bit Python on Windows x64.")
    check_source()
    out = ROOT / "dist"
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="k2-build-", dir=out) as folder:
        parent = Path(folder)
        paths = ["--distpath", str(parent / "dist"), "--workpath", str(parent / "work"), "--specpath", folder]
        command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--console",
                   "--noupx", "--name", NAME, *paths]
        for path in PAYLOADS:
            command += ["--add-data", f"{ROOT / path}:{Path(path).parent.as_posix()}"]
        subprocess.run([*command, "app.py"], cwd=ROOT, check=True)
        exe = parent / "dist" / (NAME + ".exe")
        check_exe(exe)
        python_notice = (Path(sys.base_prefix) / "LICENSE.txt").read_bytes()
        wheel = distribution("PyInstaller")
        copying = next(item for item in wheel.files if item.name == "COPYING.txt")
        tool_notice = wheel.locate_file(copying).read_bytes()
        source = out / (NAME + "-source.zip")
        windows = out / (NAME + "-win-x64.zip")
        archive(source, ((name, (ROOT / name).read_bytes()) for name in SOURCE_FILES))
        archive(windows, [
            *((name, (ROOT / name).read_bytes()) for name in (*WINDOWS_DOCS, "Start.cmd")),
            *zip(DEPENDENCY_LICENSES, (python_notice, tool_notice)),
            (exe.name, exe.read_bytes()),
        ])
        check_zip(source, SOURCE_FILES)
        check_zip(windows, WINDOWS_FILES)
    checksums = "".join(f"{hashlib.sha256(item.read_bytes()).hexdigest()}  {item.name}\n" for item in (source, windows))
    (out / "SHA256SUMS.txt").write_text(checksums, encoding="ascii")
    print(checksums, end="")


if __name__ == "__main__":
    main()
