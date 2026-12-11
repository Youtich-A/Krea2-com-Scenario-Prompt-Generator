"""资源库：场景与人物记录（含对应生成图）的读写、导出与导入。

导出格式是纯文本 .l2c.txt：文件头是「键: 值」清单，正文按 [提示词] / [说明] / [图片] 分段，
图片以 data URL 附在最后。用记事本打开就能读懂，也可以直接手改后再导入。
"""
import base64
import datetime
import json
import re
import uuid
import shutil

from setup_engine import atomic_text

LIBRARY_DIR = LIBRARY_FILE = IMAGE_DIR = BACKGROUND_DIR = None
BACKGROUND_STEM = "user-background"

KINDS = {"scene": "场景", "character": "人物"}
ORIGINS = {"embedded": "本机预留", "studio": "场景台", "characters": "人物台", "import": "导入"}
IMAGE_TYPES = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}
SECTION_KEYS = {"提示词": "prompt", "说明": "notes", "图片": "image"}
HEADER_KEYS = {"类型": "kind", "名称": "name", "画幅": "ratio", "标签": "tags", "来源": "origin", "加入": "added"}
MAX_TEXT = 40000
MAX_IMAGE = 8 * 1024 * 1024
ID_PATTERN = re.compile(r"[a-z0-9_]{4,40}")
IMAGE_NAME = re.compile(r"[a-z0-9_]{4,40}\.(?:png|jpg|webp)")


def today():
    return datetime.date.today().isoformat()


def clean_text(value, limit=MAX_TEXT):
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError("文本字段格式不对。")
    text = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(text) > limit:
        raise ValueError("文本太长，请精简后再存。")
    return text


def configure(folder, bundled):
    global LIBRARY_DIR, LIBRARY_FILE, IMAGE_DIR, BACKGROUND_DIR
    LIBRARY_DIR = folder / "resources"
    LIBRARY_FILE = LIBRARY_DIR / "library.json"
    IMAGE_DIR = LIBRARY_DIR / "images"
    BACKGROUND_DIR = folder / "appearance"
    if not LIBRARY_FILE.exists() and (bundled / "catalog.json").is_file():
        IMAGE_DIR.mkdir(parents=True, exist_ok=True)
        for image in (bundled / "images").glob("*.jpg"):
            shutil.copyfile(image, IMAGE_DIR / image.name)
        atomic_text(LIBRARY_FILE, (bundled / "catalog.json").read_text(encoding="utf-8"))


def read_library():
    try:
        data = json.loads(LIBRARY_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as error:
        raise ValueError("资源库文件读不出来，请检查 resources/library.json。") from error
    items = data.get("items") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise ValueError("资源库文件格式不对。")
    return [item for item in items if isinstance(item, dict) and ID_PATTERN.fullmatch(str(item.get("id", "")))]


def write_library(items):
    LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
    atomic_text(LIBRARY_FILE, json.dumps({"items": items}, ensure_ascii=False, indent=2))


def decode_image(value):
    if not value:
        return None
    if not isinstance(value, str) or not value.startswith("data:"):
        raise ValueError("图片格式不对。")
    head, separator, payload = value.partition(",")
    if not separator:
        raise ValueError("图片格式不对。")
    extension = IMAGE_TYPES.get(head[5:].split(";")[0].strip().lower())
    if not extension:
        raise ValueError("图片只支持 PNG、JPG 或 WebP。")
    try:
        raw = base64.b64decode(payload, validate=True)
    except (ValueError, TypeError) as error:
        raise ValueError("图片内容无法解码。") from error
    if not raw or len(raw) > MAX_IMAGE:
        raise ValueError("图片为空或超过 8 MB。")
    return raw, extension


def image_path(name):
    if not IMAGE_NAME.fullmatch(name or ""):
        raise ValueError("图片名无效。")
    path = IMAGE_DIR / name
    if not path.is_file():
        raise FileNotFoundError(name)
    return path


def normalize(data):
    if not isinstance(data, dict):
        raise ValueError("请填写资源内容。")
    kind = data.get("kind")
    if kind not in KINDS:
        raise ValueError("资源类型只能是场景或人物。")
    name = clean_text(data.get("name"), 80)
    if not name or re.search(r"[\r\n\t]", name):
        raise ValueError("请填写资源名（不能换行）。")
    tags = data.get("tags") or []
    if isinstance(tags, str):
        tags = re.split(r"[,，]", tags)
    if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
        raise ValueError("标签格式不对。")
    tags = [tag for tag in (clean_text(tag, 40) for tag in tags) if tag][:24]
    prompt = clean_text(data.get("prompt"))
    notes = clean_text(data.get("notes"))
    ratio = clean_text(data.get("ratio"), 16)
    origin = data.get("origin") if data.get("origin") in ORIGINS else "import"
    identifier = str(data.get("id", ""))
    return {
        "id": identifier if ID_PATTERN.fullmatch(identifier) else "res_" + uuid.uuid4().hex[:12],
        "kind": kind,
        "name": name,
        "ratio": ratio,
        "tags": tags,
        "prompt": prompt,
        "notes": notes,
        "image": "",
        "origin": origin,
        "added": clean_text(data.get("added"), 10) or today(),
    }


def save_item(data):
    item = normalize(data)
    items = read_library()
    index = next((position for position, old in enumerate(items) if old["id"] == item["id"]), None)
    if index is not None:
        item["added"] = items[index].get("added", item["added"])
        item["image"] = items[index].get("image", "")
    if "image" in data:
        picture = decode_image(data.get("image"))
        if index is not None and items[index].get("image"):
            _drop_image(items[index]["image"])
        item["image"] = ""
        if picture:
            IMAGE_DIR.mkdir(parents=True, exist_ok=True)
            filename = f"{item['id']}.{picture[1]}"
            (IMAGE_DIR / filename).write_bytes(picture[0])
            item["image"] = filename
    if index is None:
        items.insert(0, item)
    else:
        items[index] = item
    write_library(items)
    return item


def delete_item(identifier):
    items = read_library()
    remaining = [item for item in items if item["id"] != identifier]
    if len(remaining) == len(items):
        raise ValueError("没有找到这条资源。")
    for item in items:
        if item["id"] == identifier and item.get("image"):
            _drop_image(item["image"])
    write_library(remaining)


def _drop_image(name):
    if IMAGE_NAME.fullmatch(name or ""):
        (IMAGE_DIR / name).unlink(missing_ok=True)


def export_text(item):
    header = [
        "L2C-RESOURCE 1",
        f"类型: {KINDS[item['kind']]}",
        f"名称: {item['name']}",
    ]
    if item.get("ratio"):
        header.append(f"画幅: {item['ratio']}")
    if item.get("tags"):
        header.append(f"标签: {', '.join(item['tags'])}")
    header.append(f"来源: {ORIGINS.get(item.get('origin'), '导入')}")
    header.append(f"加入: {item.get('added', '')}")
    body = ["---"]
    for label, key in (("提示词", "prompt"), ("说明", "notes")):
        body.append(f"[{label}]")
        body.append(item.get(key, ""))
        body.append("")
    if item.get("image"):
        try:
            raw = image_path(item["image"]).read_bytes()
        except (OSError, ValueError):
            raw = b""
        if raw:
            extension = item["image"].rsplit(".", 1)[-1]
            mime = next(key for key, value in IMAGE_TYPES.items() if value == extension)
            body.append("[图片]")
            body.append(f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}")
            body.append("")
    body.append("[结束]")
    return "\n".join(header + body) + "\n"


def parse_export(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("文件是空的。")
    lines = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not lines[0].strip().startswith("L2C-RESOURCE"):
        raise ValueError("不是资源库导出文件（首行应为 L2C-RESOURCE）。")
    header = {}
    position = 1
    while position < len(lines) and lines[position].strip() != "---":
        line = lines[position]
        if line.strip():
            key, separator, value = line.partition(":")
            if not separator:
                key, separator, value = line.partition("：")
            if not separator or key.strip() not in HEADER_KEYS:
                raise ValueError(f"文件头第 {position + 1} 行看不懂：{line[:24]}")
            header[HEADER_KEYS[key.strip()]] = value.strip()
        position += 1
    if position >= len(lines):
        raise ValueError("文件头后面缺少分隔线 ---。")
    sections = {}
    current = None
    for line in lines[position + 1:]:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            label = stripped[1:-1]
            if label == "结束":
                break
            if label not in SECTION_KEYS:
                raise ValueError(f"看不懂的段落：{stripped}")
            current = SECTION_KEYS[label]
            sections.setdefault(current, [])
            continue
        if current:
            sections[current].append(line)
    kind = header.get("kind", "")
    kind = next((key for key, label in KINDS.items() if label == kind or key == kind), "")
    if not kind:
        raise ValueError("文件头缺少「类型: 场景」或「类型: 人物」。")
    return {
        "kind": kind,
        "name": header.get("name", ""),
        "ratio": header.get("ratio", ""),
        "tags": [tag.strip() for tag in re.split(r"[,，]", header.get("tags", "")) if tag.strip()],
        "prompt": "\n".join(sections.get("prompt", [])).strip(),
        "notes": "\n".join(sections.get("notes", [])).strip(),
        "image": "\n".join(sections.get("image", [])).strip(),
        "origin": "import",
    }


def import_files(files):
    added, skipped = [], []
    for entry in files if isinstance(files, list) else []:
        label = clean_text(entry.get("name"), 120) if isinstance(entry, dict) else ""
        label = label or "未命名文件"
        try:
            record = parse_export(entry.get("text") if isinstance(entry, dict) else None)
            if not record["name"]:
                raise ValueError("文件头缺少「名称」。")
            existing = next((item for item in read_library()
                             if item["kind"] == record["kind"] and item["name"] == record["name"]), None)
            if existing:
                record["id"] = existing["id"]
            added.append(save_item(record))
        except ValueError as error:
            skipped.append({"name": label, "reason": str(error)})
    return added, skipped


def save_background(value):
    picture = decode_image(value)
    BACKGROUND_DIR.mkdir(parents=True, exist_ok=True)
    clear_background()
    if not picture:
        return ""
    filename = f"{BACKGROUND_STEM}.{picture[1]}"
    (BACKGROUND_DIR / filename).write_bytes(picture[0])
    return filename


def clear_background():
    for extension in IMAGE_TYPES.values():
        (BACKGROUND_DIR / f"{BACKGROUND_STEM}.{extension}").unlink(missing_ok=True)


def background_file():
    for extension in IMAGE_TYPES.values():
        path = BACKGROUND_DIR / f"{BACKGROUND_STEM}.{extension}"
        if path.is_file():
            return path, next(key for key, value in IMAGE_TYPES.items() if value == extension)
    return None, ""
