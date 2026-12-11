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
from scene_diagnostics import PEOPLE_ONLY_TAGS, SceneInputError, camera_evidence, field_action, validate_brief, validate_camera_tags


ASPECTS = ("16:9", "3:2", "4:3", "1:1", "4:5", "3:4", "2:3", "9:16")
KNOWN_MANIFEST_TAGS = {"interior", "exterior", "nature", "street", "day", "night"}
SHOTS = {key: "人像" for key in ("macro", "close", "bust")}
SHOTS.update({key: "半身" for key in ("half", "three_quarter_body")})
SHOTS.update(dict.fromkeys(scene_layout.FULL_BODY, "全景"))
WRITE_LOCK = threading.Lock()


def clean_tags(values, *, no_people=False):
    if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
        raise ValueError("标签格式有误，请重新选择。")
    result = []
    for _, _, _, single, options in TAG_GROUPS:
        picked = [key for key in options if key in values and (not no_people or key not in PEOPLE_ONLY_TAGS)]
        result.extend(picked[:1] if single else picked)
    return result


def scene_settings(data):
    description = data.get("description", "")
    ratio = data.get("ratio", "16:9")
    if not isinstance(description, str) or not description.strip():
        raise SceneInputError("先填写场景描述。", actions=[field_action("description")])
    if len(description) > 2500:
        raise SceneInputError(f"场景描述有 {len(description)} 字，上限是 2500 字。", actions=[field_action("description")])
    if ratio not in ASPECTS:
        raise SceneInputError("请选择可用的画幅。", actions=[field_action("ratio")])
    return description.strip(), ratio, clean_tags(data.get("tags", []), no_people=data.get("no_people") is True)


def choose_tags(description, selected, proposed, excluded, *, no_people=False):
    evidence = camera_evidence(description)
    validate_camera_tags(selected)
    validate_brief(description, selected, evidence, no_people=no_people)
    picked = list(selected)
    candidates = [*evidence, *proposed, "full", "wide", "eye", "chest_level", "three_quarter", "front"]
    for tag in candidates:
        if tag in excluded or tag in picked or (no_people and tag in PEOPLE_ONLY_TAGS):
            continue
        if any(single and tag in options and any(key in options for key in picked)
               for _, _, _, single, options in TAG_GROUPS):
            continue
        candidate = [*picked, tag]
        try:
            validate_camera_tags(candidate)
            validate_brief(description, candidate, evidence, no_people=no_people)
        except SceneInputError:
            continue
        picked = candidate
    return clean_tags(picked)


def read_scenes(path):
    try:
        with path.open(encoding="utf-8") as source:
            return json.load(source)["scenes"]
    except FileNotFoundError:
        return []


def write_json(path, data):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False) as target:
        temp_path = Path(target.name)
        try:
            json.dump(data, target, ensure_ascii=False, indent=2)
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


def style_entry(data):
    name, text = data.get("name"), data.get("text")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 60 or any(ch in name for ch in "\r\n\t"):
        raise ValueError("请填写 1 到 60 字的风格词名称。")
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 50000:
        raise ValueError("请填写风格词，最多 50000 字。")
    return {"name": name.strip(), "text": text.strip()}


def read_styles(path):
    try:
        with path.open(encoding="utf-8") as source:
            return json.load(source)["styles"]
    except FileNotFoundError:
        return []


def save_style(path, data):
    entry = style_entry(data)
    with WRITE_LOCK:
        styles = [item for item in read_styles(path) if item["name"].casefold() != entry["name"].casefold()]
        styles.insert(0, entry)
        write_json(path, {"styles": styles})
    return styles


def clean_style_inserts(values):
    if not isinstance(values, list) or any(not isinstance(item, dict) for item in values):
        raise ValueError("风格词格式有误，请重新选择。")
    return [style_entry(item) for item in values]


def style_suffix(styles):
    return "" if not styles else "\n\n" + "\n\n".join(item["text"] for item in styles)


def attach_styles(entry, prompt, styles):
    if entry.get("no_people") is True:
        parts = [("提示词正文", prompt)]
        parts.extend((f"风格词「{item['name']}」", item["text"]) for item in styles)
        for label, value in parts:
            if term := scene_layout.people_term(value):
                raise ValueError(f"无人物场景的{label}包含「{term}」，请删除人物、外貌或服饰描写后再保存。")
        if not prompt.startswith(scene_layout.EMPTY_HEAD.format(ratio=entry["ratio"])):
            prompt = scene_layout.EMPTY_HEAD.format(ratio=entry["ratio"]) + "\n\n" + prompt
    raw = prompt + style_suffix(styles)
    if len(raw) > 50000:
        raise ValueError("正文与风格词合计超过 50000 字，请删减部分内容。")
    entry.update(raw=raw, words=len(raw.split()), paras=len(re.split(r"\n\s*\n", raw)))
    if styles:
        entry["style_inserts"] = styles
    else:
        entry.pop("style_inserts", None)


def update_scene_styles(path, data):
    styles = clean_style_inserts(data.get("style_inserts"))
    with WRITE_LOCK:
        scenes = read_scenes(path)
        scene = next((item for item in scenes if item["id"] == data.get("id")), None)
        if scene is None:
            raise ValueError("这条场景已找不到，请重新载入场景库。")
        raw = scene["raw"]
        old_suffix = style_suffix(scene.get("style_inserts", []))
        if old_suffix and not raw.endswith(old_suffix):
            raise ValueError("库内正文与保存的风格词结构不匹配，请载入后另存。")
        attach_styles(scene, raw.removesuffix(old_suffix) if old_suffix else raw, styles)
        write_json(path, {"scenes": scenes})
    return scene


def save_scene(path, data):
    name, prompt, ratio = data.get("name"), data.get("prompt"), data.get("ratio")
    if not isinstance(name, str) or not (1 <= len(name.strip()) <= 60) or any(ch in name for ch in "\r\n\t"):
        raise ValueError("请输入一个 1 到 60 字的场景名。")
    if not isinstance(prompt, str) or not (1 <= len(prompt.strip()) <= 50000):
        raise ValueError("请输入场景提示词，最多 50000 个字。")
    if ratio not in ASPECTS:
        raise ValueError("请选择可用的画幅。")
    no_people = data.get("no_people") is True
    selected = clean_tags(data.get("tags", []), no_people=no_people)
    tags = [key for key in selected if key in KNOWN_MANIFEST_TAGS]
    shot = next((SHOTS[key] for key in selected if key in SHOTS and (not no_people or SHOTS[key] == "全景")), "")
    name, prompt = name.strip(), prompt.strip()
    styles = clean_style_inserts(data.get("style_inserts", []))
    entry = {
        "id": f"scene_{uuid.uuid4().hex}", "zh": name, "title": "",
        "ratio": ratio, "branch": "scene", "source": "authored", "lock_palette": True,
        "tags": tags, "shot": shot, "added": date.today().isoformat(), "selected_tags": selected,
    }
    if no_people:
        entry["no_people"] = True
    if data.get("plan") is not None:
        description, _, selected = scene_settings(data)
        validate_brief(description, selected, no_people=no_people)
        plan = scene_layout.validate_plan(data["plan"], selected, no_people=no_people)
        scene_layout.validate_saved_prompt(prompt, ratio, selected, plan, no_people=no_people)
        entry.update(scene_plan=plan, description=description)
    attach_styles(entry, prompt, styles)
    with WRITE_LOCK:
        scenes = read_scenes(path)
        if any(name.casefold() == str(scene.get("zh", "")).strip().casefold() for scene in scenes):
            raise FileExistsError("已有同名场景，请换一个名字。")
        write_json(path, {"scenes": [*scenes, entry]})
    return entry
