import json
import os
import re
import tempfile
import threading
import uuid
from datetime import date
from pathlib import Path

import scene_layout
from scene_catalog import TAG_GROUPS


ASPECTS = ("16:9", "3:2", "4:3", "1:1", "4:5", "3:4", "2:3", "9:16")
KNOWN_MANIFEST_TAGS = {"interior", "exterior", "nature", "street", "day", "night"}
SHOTS = {key: "人像" for key in ("macro", "close", "bust")}
SHOTS.update({key: "半身" for key in ("half", "three_quarter_body")})
SHOTS.update(dict.fromkeys(scene_layout.FULL_BODY, "全景"))
WRITE_LOCK = threading.Lock()


def clean_tags(values):
    if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
        raise ValueError("标签格式有误，请重新选择。")
    result = []
    for _, _, _, single, options in TAG_GROUPS:
        picked = [key for key in options if key in values]
        result.extend(picked[:1] if single else picked)
    return result


def scene_settings(data):
    description = data.get("description", "")
    ratio = data.get("ratio", "16:9")
    if not isinstance(description, str) or not description.strip() or len(description) > 2500:
        raise ValueError("请用不超过 2500 个字说明你想画什么。")
    if ratio not in ASPECTS:
        raise ValueError("请选择可用的画幅。")
    return description.strip(), ratio, clean_tags(data.get("tags", []))


def confirmed_tags(selected, proposed):
    locked = set(selected)
    for _, _, _, single, options in TAG_GROUPS:
        if single and locked.intersection(options):
            proposed = [tag for tag in proposed if tag not in options]
    tags = clean_tags(selected + proposed)
    for group, default in ((scene_layout.FRAMING, "full"), (scene_layout.HEIGHTS, "eye"),
                           (scene_layout.DIRECTIONS, "three_quarter")):
        if not set(tags).intersection(group):
            tags.append(default)
    return clean_tags(tags)


def read_scenes(path: Path):
    try:
        with path.open(encoding="utf-8") as source:
            return json.load(source)["scenes"]
    except FileNotFoundError:
        return []


def save_scene(path: Path, data):
    name, prompt, ratio = data.get("name"), data.get("prompt"), data.get("ratio")
    if not isinstance(name, str) or not (1 <= len(name.strip()) <= 60) or any(ch in name for ch in "\r\n\t"):
        raise ValueError("请输入一个 1 到 60 字的场景名。")
    if not isinstance(prompt, str) or not (1 <= len(prompt.strip()) <= 50000):
        raise ValueError("请输入场景提示词，最多 50000 个字。")
    if ratio not in ASPECTS:
        raise ValueError("请选择可用的画幅。")
    selected = clean_tags(data.get("tags", []))
    tags = [key for key in selected if key in KNOWN_MANIFEST_TAGS]
    shot = next((SHOTS[key] for key in selected if key in SHOTS), "")
    name, prompt = name.strip(), prompt.strip()
    entry = {
        "id": f"scene_{uuid.uuid4().hex}", "zh": name,
        "raw": prompt, "ratio": ratio,
        "words": len(prompt.split()), "paras": len(re.split(r"\n\s*\n", prompt)),
        "tags": tags, "shot": shot, "added": date.today().isoformat(), "selected_tags": selected,
    }
    if data.get("plan") is not None:
        description, _, selected = scene_settings(data)
        plan = scene_layout.validate_plan(data["plan"], selected)
        scene_layout.validate_saved_prompt(prompt, ratio, selected, plan)
        entry.update(scene_plan=plan, description=description)
    with WRITE_LOCK:
        scenes = read_scenes(path)
        if any(name.casefold() == scene["zh"].casefold() for scene in scenes):
            raise FileExistsError("已有同名场景，请换一个名字。")
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False) as target:
            temp_path = Path(target.name)
            try:
                json.dump({"scenes": [*scenes, entry]}, target, ensure_ascii=False, indent=2)
                target.flush()
                os.fsync(target.fileno())
            except BaseException:
                target.close()
                temp_path.unlink(missing_ok=True)
                raise
        try:
            os.replace(temp_path, path)
        finally:
            temp_path.unlink(missing_ok=True)
    return entry
