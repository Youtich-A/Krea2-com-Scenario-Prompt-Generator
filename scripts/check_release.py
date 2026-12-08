"""Check the explicit release manifest and inspect Windows bundle metadata."""

import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "Krea2-com-Scenario-Prompt-Generator"
SOURCE_FILES = (
    ".gitignore", "AGENTS.md", "README.md", "LICENSE", "THIRD_PARTY_NOTICES.md", "Start.cmd",
    "requirements-build.txt", "app.py", "setup_engine.py", "scene_catalog.py", "scene_layout.py",
    "scene_writer.py", "docs/USER_GUIDE.md", "docs/ARCHITECTURE.md", "web/setup.html", "web/studio.html",
    "resources/examples.json", "integrations/K2ScenarioPrompt/__init__.py",
    "scripts/build_windows.py", "scripts/check_release.py", "tests/test_local.py",
)
WINDOWS_DOCS = ("README.md", "LICENSE", "THIRD_PARTY_NOTICES.md", "docs/USER_GUIDE.md", "docs/ARCHITECTURE.md")
DEPENDENCY_LICENSES = ("licenses/CPython.txt", "licenses/PyInstaller.txt")
WINDOWS_FILES = (*WINDOWS_DOCS, *DEPENDENCY_LICENSES, "Start.cmd", NAME + ".exe")
PRIVATE_MARKERS = re.compile(
    r"(?i)(?:[a-z]:[/\\](?:users|not|comfyui|k2-scene-writer|123)[/\\]|[/]home/[^/\s]+/"
    r"|codex-clipboard-[a-f0-9]|(?:vd_source|access_token)=[a-z0-9]+|sk-[a-z0-9_-]{20,}"
    r"|(?:localhost|127\.0\.0\.1):1808[01](?!\d)|\b192\.168\.\d{1,3}\.\d{1,3}\b)"
)


def audit_content(name, text):
    if PRIVATE_MARKERS.search(text):
        raise ValueError(f"Potential private value in {name}.")


def check_source():
    for name in SOURCE_FILES:
        item = ROOT / name
        if item.is_symlink() or not item.resolve().is_relative_to(ROOT):
            raise ValueError(f"Unexpected release path {name}.")
        audit_content(name, item.read_text(encoding="utf-8"))
    if not (ROOT / ".git").exists():
        return
    command = ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"]
    tracked = subprocess.run(command, cwd=ROOT, check=True, stdout=subprocess.PIPE).stdout
    names = set(tracked.decode().split("\0")) - {""}
    if names != set(SOURCE_FILES):
        raise ValueError(f"Git and release manifest differ: {sorted(names ^ set(SOURCE_FILES))}")


def check_zip(path, allowed):
    with zipfile.ZipFile(path) as bundle:
        names = bundle.namelist()
        expected = {f"{NAME}/{name}" for name in allowed}
        if len(names) != len(expected) or set(names) != expected or bundle.testzip():
            raise ValueError(f"Unexpected files or CRC error in {path.name}.")
        for name in names:
            info = bundle.getinfo(name)
            if info.date_time != (1980, 1, 1, 0, 0, 0) or info.extra:
                raise ValueError(f"Unexpected archive metadata in {name}.")


if __name__ == "__main__":
    check_source()
    if len(sys.argv) == 2:
        folder = Path(sys.argv[1])
        check_zip(folder / (NAME + "-source.zip"), SOURCE_FILES)
        check_zip(folder / (NAME + "-win-x64.zip"), WINDOWS_FILES)
    print("Release manifest and privacy checks passed.")
