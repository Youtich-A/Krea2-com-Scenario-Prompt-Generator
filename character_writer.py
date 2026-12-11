"""Local character cards and export to the installed K2 Editorial workflow."""

import hashlib
import json
import os
import re
import tempfile
import threading
import uuid
from pathlib import Path
from urllib.parse import urlsplit



LOCK = threading.Lock()
MAX_COMPILED_FIELD = 128 * 1024
FIELDS = {
    "face": "脸型、脸部比例与轮廓", "eyes": "眼型、瞳色与瞳孔图案",
    "hair": "发根到发梢颜色、刘海、发缝、发型与后侧",
    "head": "角、耳、面部印记；写清起点、折向、末端与材质",
    "build": "身形、肤色与轮廓", "anchors": "其余能辨认此角色的身体特征",
    "expression": "表情与神态",
    "guard": "只写已知且容易画错的外貌约束",
    "outfit_tags": "服装条目，每行一件，保留颜色、材质和配件位置",
    "measurements": "设定数据（只记录，不写进绘图提示词）",
    "unknown": "中文列出还需确认的关键外貌或服装信息",
}
FACT_FIELDS = tuple(key for key in FIELDS if key not in ("measurements", "unknown"))
REVIEW_FACT_FIELDS = (*FACT_FIELDS, "measurements")
SCHEMA = {"type": "object",
          "properties": {key: {"type": "array", "items": {"type": "string"}} for key in FACT_FIELDS},
          "required": list(FACT_FIELDS), "additionalProperties": False}
FACT_SCHEMA = {"type": "object", "properties": {"value": {"type": "string"}, "quote": {"type": "string"}},
               "required": ["value", "quote"], "additionalProperties": False}
REVIEW_SCHEMA = {"type": "object",
                 "properties": {**dict.fromkeys(REVIEW_FACT_FIELDS, FACT_SCHEMA), "unknown": {"type": "string"}},
                 "required": list(FIELDS), "additionalProperties": False}
REVIEW_KEYS = ("reference_id", "mode")
MODES = {"none", "preset", "custom", "official_reference"}
CJK = re.compile(r"[\u3400-\u9fff]")
UNCERTAIN = re.compile(
    r"不(?:太)?确定|未确认|尚未确定|不清楚|不知(?:道)?|没看清|看不清|记不清|可能|或许|也许|似乎|好像|疑似|说不准"
    r"|\b(?:maybe|possibly|uncertain|not sure|unconfirmed)\b", re.I)
CLAUSE_BREAK = re.compile(r"[，,。；;！？!?\n]")
DETAIL_BREAK = re.compile(r"[。；;\n]+|(?<=\.)\s+(?=[A-Z])")
MEASURE_PART = re.compile(
    r"(?:身高\s*[:：]?\s*|高约\s*|height\s*(?:is|of|[:：])?\s*)?"
    r"\d+(?:\.\d+)?\s*(?:cm|centimeters?|厘米|公分|m|米)(?:\s+tall)?"
    r"|(?:体重\s*[:：]?\s*|重约\s*|weight\s*(?:is|of|[:：])?\s*)?"
    r"\d+(?:\.\d+)?\s*(?:kg|kilograms?|公斤|千克|斤|lbs?)"
    r"|(?:鞋码\s*[:：]?\s*|(?:EU\s*)?shoe size\s*[:：]?\s*|size\s*)?\d{1,3}(?:\.\d+)?\s*(?:码|号)"
    r"|(?:shoe size|size|鞋码)\s*[:：]?\s*(?:EU\s*)?\d{1,3}(?:\.\d+)?",
    re.I,
)


def load(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        if default is not None:
            return default
        raise


def pack(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
            file.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def anima_file(presets, name):
    bundled = presets / "anima" / name
    local_nodes = presets.parent.parent
    live = local_nodes / "Comfyui-Anima-Wardrobe-V6" / "presets" / name
    mode = os.getenv("K2ED_ANIMA_SOURCE", "").strip().lower()
    choices = (live,) if mode == "live" else (bundled,) if mode == "bundle" else (live, bundled)
    return next((file for file in choices if file.is_file()), choices[-1])


def catalog(presets):
    if presets is None:
        return {}, {}
    local = load(presets / "characters.json", {}).get("characters", {})
    records = load(anima_file(presets, "anima_v4_characters.json"), {}).get("characters", [])
    indexed = {item["tag"]: item for item in records if item.get("tag")}
    return local, indexed


def search(presets, query):
    local, indexed = catalog(presets)
    results = []
    for key, row in (*local.items(), *indexed.items()):
        label = row.get("zh") or row.get("name") or key
        work = row.get("work", "")
        searchable = f"{key} {label} {work} {row.get('name', '')}".lower()
        if query.lower() in searchable:
            results.append({"id": key, "name": label, "work": work, "curated": key in local})
        if len(results) == 35:
            break
    return results


def reference(presets, key):
    local, indexed = catalog(presets)
    row = local.get(key) or indexed.get(key)
    if row is None:
        raise ValueError("角色库里没有这条记录，请重新选择。")
    alias = {"miku": "hatsune_miku", "furina": "furina_(genshin_impact)"}.get(key, key)
    outfits = load(anima_file(presets, "character_outfits.json"), {}).get("outfits", {})
    source = outfits.get(key) or outfits.get(alias) or {}
    supplied = []
    for item in source.get("list", []):
        tags = item.get("tags", [])
        if item.get("id") and tags:
            supplied.append({"id": item["id"], "name": item.get("zh") or item["id"],
                             "tags": tags, "official": item.get("official") is True,
                             "verified": item.get("verified") is True})
    body = row.get("identity_plain") or row.get("identity") or ""
    hair = row.get("hair_desc", "")
    guard = row.get("guard_plain") or row.get("guard") or ""
    if key not in local:
        # Wardrobe tags can include clothes, pose and body-emphasis tags.
        # Use only explicit head, hair and eye terms as identity inputs.
        terms = [tag for tag in row.get("tags", []) if re.search(
            r"\b(?:eyes|pupils|bangs|hair|twintails|ponytail|braid|horns?|ears?|facial mark|halo|forehead)\b", tag, re.I)]
        body = ", ".join(dict.fromkeys(terms))
        hair = ", ".join(dict.fromkeys(t for t in terms if re.search(r"hair|bangs|twintails|ponytail|braid", t)))
        if not hair and row.get("hair"):
            hair = f"{row['hair']} hair"
    return {"id": key, "name": row.get("zh") or row.get("name") or key,
            "name_en": row.get("name") or key, "work": row.get("work", ""), "author": row.get("author", ""), "identity": body,
            "hair": hair, "head": row.get("head_desc", ""), "guard": guard, "outfits": supplied,
            "source": "本机白垩光角色库" if key in local else "本机 Anima 角色库",
            "colors": {field: row[field] for field in ("accent", "block", "ink", "stain", "metal", "minor", "palette") if field in row}}


def field(data, key, limit):
    value = data.get(key, "")
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{FIELDS.get(key, key)} 格式无效或超出字数限制。")
    return value.strip()


def extract_messages(data, presets=None):
    notes = field(data, "notes", 3000)
    outfit_notes = field(data, "outfit_notes", 2000)
    key = field(data, "reference_id", 180)
    locked = reference(presets, key) if key else None
    if not notes and not outfit_notes:
        raise ValueError("请先写一段人物描述。已有角色也可直接确认参考。")
    system = (
        "你是人物资料摘录员。回复结构化 JSON，把输入拆成供用户审核的中文特征。"
        "每个特征 value 保留该栏明示的细节和限定词，避免简写成通用标签；quote 逐字复制原文中的一段连续文字，须覆盖 value 的全部信息。"
        "不要翻成英文。没提到的各给空 value 和空 quote，不猜年龄、性别、颜色、比例、材质和角度。"
        "犹豫、二选一、矛盾、左右不明或比喻不确定时写进 unknown，先留空对应栏。"
        "例如：‘像狐狸，但没有耳朵特写’不能推出狐狸耳；‘两侧下垂的耳’不能写成翅膀、尖角或头顶的耳。"
        "face 写脸和五官比例；eyes 写眼型、瞳色及瞳孔；hair 写颜色、挑染、分缝、刘海和后部；"
        "head 写角、耳、头脸印记的连接点、方向、形状；build 写已述体态与肤色；anchors 写其他固有辨识点；"
        "expression 单列用户明确写到的表情或神态。measurements 单列身高、体重和尺码，原样保留单位，不从数字推测体型。"
        "标了具体部件的相对尺寸和角度是外貌细节，保留在对应外貌栏。"
        "guard 只摘录用户明确要求避免的画错项，不生成万能负面词。"
        "outfit_tags 收录服装和可拆配饰，一行一件。完整保留相邻的配色、材质和部件细节。"
        "例：‘她穿暗蓝色羊毛短外套，袖口有银扣。’应填‘暗蓝色羊毛短外套，袖口有银扣’，引文也包含两段。"
        "衣服可以来自自然语言描述或单独服装说明。"
        "衣服的颜色不要放进发色，角耳不放入服装；场景、姿势、镜头、光线、画风和临时道具不进入身份栏。"
        "若 reference_keys 有 hair 或 head，这两栏应留空，避免覆盖。"
    )
    payload = {"identity_notes": notes, "outfit_notes": outfit_notes,
               "reference_keys": [k for k in ("hair", "head") if locked and locked[k]]}
    return [{"role": "system", "content": system}, {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}], (notes, outfit_notes)


def proposals(raw, sources):
    if not isinstance(raw, dict) or set(raw) != set(FIELDS) or not isinstance(raw["unknown"], str):
        raise ValueError("Invalid review JSON")
    review, evidence, rejected, uncertain = {}, {}, [], []
    for key in REVIEW_FACT_FIELDS:
        fact = raw[key]
        if not isinstance(fact, dict):
            raise ValueError("Invalid review fact")
        value, quote = field(fact, "value", 6500 if key == "outfit_tags" else 700), field(fact, "quote", 5000)
        contexts = []
        if value and quote:
            for source in sources:
                for match in re.finditer(re.escape(quote), source):
                    before = CLAUSE_BREAK.split(source[:match.start()])[-1]
                    after = CLAUSE_BREAK.split(source[match.end():], maxsplit=1)[0]
                    contexts.append(before + quote + after)
        supported = contexts and any(not UNCERTAIN.search(context) for context in contexts)
        if supported and not UNCERTAIN.search(value):
            review[key], evidence[key] = value, quote
        else:
            review[key], evidence[key] = "", ""
            if contexts and value:
                uncertain.append(value)
            elif value:
                rejected.append(FIELDS[key])
    unknown = raw["unknown"].strip()
    if uncertain:
        unknown = "\n".join(filter(None, (unknown, "原文未确定：" + "；".join(uncertain))))
    if rejected:
        unknown = "\n".join(filter(None, (unknown, "这些栏未在原文找到确切引文，已留空：" + "、".join(rejected))))
    review["unknown"] = unknown[:1200]
    remaining = []
    for source in sources:
        chars = list(source)
        for quote in filter(None, evidence.values()):
            for match in re.finditer(re.escape(quote), source):
                chars[match.start():match.end()] = "。" * (match.end() - match.start())
        remaining.extend(part.strip() for part in re.split(r"[，。、！？；,.!?;\n]+", "".join(chars))
                         if len(part.strip()) >= 5)
    return {"review": review, "evidence": evidence, "remaining": list(dict.fromkeys(remaining))[:16]}


def reviewed_fields(data):
    raw = data.get("review")
    if not isinstance(raw, dict):
        raise ValueError("请先核对中文特征卡。")
    return {key: field(raw, key, 6500 if key == "outfit_tags" else 1200 if key == "unknown" else 700) for key in FIELDS}


def split_measurements(text):
    fragments = [part.strip(" .。") for part in re.split(r"[，,。；;\n]+", text) if part.strip(" .。")]
    visual, notes = [], []
    for value in fragments:
        (notes if MEASURE_PART.fullmatch(value) else visual).append(value)
    return ("；".join(visual) if notes else text), notes


def confirmed_facts(data, presets=None):
    review = reviewed_fields(data)
    facts = {key: review[key] for key in FACT_FIELDS}
    ref_id = field(data, "reference_id", 180)
    if ref_id:
        ref = reference(presets, ref_id)
        for key in ("hair", "head"):
            if ref[key]:
                facts[key] = ""
    if field(data, "mode", 32) not in {"custom", "official_reference"}:
        facts["outfit_tags"] = ""
    for key in ("build", "anchors"):
        facts[key], _ = split_measurements(facts[key])
    for key, value in facts.items():
        if UNCERTAIN.search(value):
            raise ValueError(f"「{FIELDS[key]}」还有不确定措辞，请核实后填写或移到「待确认」。")
    if not any(facts[key] for key in FACT_FIELDS if key not in ("guard", "outfit_tags")) and not ref_id:
        raise ValueError("请确认至少一项人物外貌。")
    return facts


def generation_stamp(data, card, legacy=False):
    if "analysis" in data:
        return hashlib.sha256(pack([data["analysis"], {key: data.get(key) for key in REVIEW_KEYS}, card])).hexdigest()
    fields = reviewed_fields(data)
    if legacy:
        fields = {k: v for k, v in fields.items() if k not in ("expression", "measurements")}
    return hashlib.sha256(pack([fields, {key: data.get(key) for key in REVIEW_KEYS}, card])).hexdigest()


def current_generation(data):
    card = data.get("card")
    if not isinstance(card, dict):
        return False
    stamp = data.get("stamp")
    if stamp == generation_stamp(data, card):
        return True
    if "analysis" in data:
        return False
    fields = reviewed_fields(data)
    return (not any(key in card or fields[key] for key in ("expression", "measurements"))
            and stamp == generation_stamp(data, card, legacy=True))


def requires_translation(card):
    return any(CJK.search(text) for key, text in card.items() if key != "unknown")


def detail_units(facts):
    return {key: [part.strip(" .。") for part in (facts[key].splitlines() if key == "outfit_tags"
                                                 else DETAIL_BREAK.split(facts[key])) if part.strip(" .。")]
            for key in FACT_FIELDS}


def translation_messages(units, retry=False):
    rules = (
        "Write detailed English character description for image prompting using only the approved Chinese visual facts. "
        "Return an array for each given field, with exactly the same count and order as its input array. "
        "Translate each visual entry as one or more complete descriptive sentences. Preserve every concrete feature, "
        "including details after commas. Do not summarize the entry into tags. For an entry that describes two "
        "different parts, describe both explicitly. Preserve stated count, left/right, orientation, colors, attachment, "
        "transitions, eye shape and iris features, fringe, hair length and material. Keep anatomical ears and "
        "horns distinct from accessories or wings. Do not substitute design elements or add age, style, lighting, "
        "proportions, material, measurements, extra features or canonical identifiers. Do not prepend names or "
        "rewrite the character as a different species. Keep clothing in garment phrases, one item for each input item. "
        "Keep a guard entry as an instruction only if explicitly supplied. Empty arrays must remain empty. "
        "Examples: 眼睛细长，金棕色虹膜较大 = The eyes are elongated, with large golden-brown irises. "
        "深紫及肩短发，刘海中央留缝 = The dark purple hair falls to the shoulders, with a gap at the center of the fringe. "
        "从太阳穴下方贴着脸颊向下垂，末端张开 = The ears start below the temples, hang down against the cheeks, and flare at their ends."
    )
    if retry:
        rules += " English only for every output field. Translate the actual meaning. Do not repeat Chinese script."
    return [
        {"role": "system", "content": rules},
        {"role": "user", "content": json.dumps(units, ensure_ascii=False)},
    ]


def clean_translation(raw, units):
    if not isinstance(raw, dict) or set(raw) != set(FACT_FIELDS) or any(not isinstance(v, list) for v in raw.values()):
        raise ValueError("Invalid character translation")
    result = dict.fromkeys(FIELDS, "")
    for key, sources in units.items():
        if not sources:
            continue
        if len(raw[key]) != len(sources) or any(not isinstance(value, str) or not value.strip() for value in raw[key]):
            raise ValueError("Missing translated character detail")
        text = [value.strip() for value in raw[key]]
        result[key] = "\n".join(text)
    if requires_translation(result) or any(UNCERTAIN.search(value) for value in result.values()):
        raise ValueError("Incomplete English translation")
    return result


def english_tags(value):
    tags = [part.strip(" \t-") for part in value.splitlines() if part.strip(" \t-")]
    if any(CJK.search(tag) for tag in tags):
        raise ValueError("服装条目请填写英文，可先让 Qwen 转换。")
    return list(dict.fromkeys(tags))


def source_url(value):
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("请填写可核对的 HTTPS 官图链接。")
    return value


def visual_section(text, label):
    sentences = []
    for line in text.splitlines():
        line = line.strip(" .")
        if not line:
            continue
        if not sentences and not re.match(r"^(?:The |Their |Her |His |They |She |He |Keep |Maintain )", line, re.I):
            line = f"{label}: {line}"
        sentences.append(line + ("." if not line.endswith(("!", "?")) else ""))
    return " ".join(sentences)


def hair_phrase(text):
    if not text:
        return ""
    phrase = DETAIL_BREAK.split(text)[0].strip(" .")
    phrase = re.sub(r"^(?:The|Their|Her|His)\s+hair\s+is\s+", "", phrase, flags=re.I)
    return re.sub(r"^(?:The|Their|Her|His)\s+hair\s+(?=\w)", "hair that ", phrase, flags=re.I)


def preview(data, presets=None):
    name = field(data, "name", 60)
    if not name or re.search(r"[\r\n\t]", name):
        raise ValueError("请填写显示名，最多 60 字。")
    key = field(data, "reference_id", 180)
    ref = reference(presets, key) if key else None
    name_en = field(data, "name_en", 120) or (ref["name_en"] if ref else "the described character")
    work = field(data, "work", 120) or (ref["work"] if ref else "")
    author = field(data, "author", 120) or (ref.get("author", "") if ref else "")
    raw = data.get("card")
    if not isinstance(raw, dict):
        raise ValueError("请填写人物卡。")
    card = {key: field(raw, key, MAX_COMPILED_FIELD) for key in FIELDS}
    labels = {"face": "Facial structure", "eyes": "Eyes", "hair": "Hair",
              "head": "Head features", "build": "Build", "anchors": "Distinctive details", "expression": "Expression"}
    metadata = []
    review = reviewed_fields(data) if "review" in data else {}
    metadata.extend(filter(None, (review.get("measurements"), card["measurements"])))
    for field_key in ("build", "anchors"):
        if review:
            _, source_notes = split_measurements(review[field_key])
            metadata.extend(source_notes)
        card[field_key], old_notes = split_measurements(card[field_key])
        metadata.extend(old_notes)
    locked_fields = {key for key in ("hair", "head") if ref and ref[key]}
    known = {k: card[k] for k in labels if card[k] and k not in locked_fields}
    if not known and not (ref and (ref["identity"] or ref["hair"] or ref["head"])):
        raise ValueError("人物卡至少需要一条已确认的身体特征。")
    if any(CJK.search(line) for line in (*known.values(), card["guard"])):
        raise ValueError("人物外貌和约束请填写英文，可先让 Qwen 转换。")
    sections = []
    if ref:
        baseline = " ".join(dict.fromkeys(ref[k].strip(" .") + "." for k in ("identity", "head") if ref[k]))
        sections.append(f"Preserve {name_en}'s defining appearance. {baseline}".strip())
    for group in (("face", "expression"), ("eyes",), ("hair", "head"), ("build", "anchors")):
        paragraph = " ".join(visual_section(known[k], labels[k]) for k in group if k in known)
        if paragraph:
            sections.append(paragraph)
    identity = " ".join(sections)
    hair = (ref or {}).get("hair") or hair_phrase(card["hair"])
    guard = ", ".join(filter(None, ((ref or {}).get("guard", ""), *card["guard"].splitlines())))
    mode = field(data, "mode", 32) or "none"
    if mode not in MODES:
        raise ValueError("请选择有效的服装来源。")
    outfit = None
    if mode == "preset":
        selected = field(data, "outfit_id", 120)
        preset = next((item for item in (ref or {}).get("outfits", []) if item["id"] == selected), None)
        if not preset:
            raise ValueError("请先选择库内服装套装。")
        outfit = {**preset, "status": "库内标注为官方服装" if preset["official"] else "库内服装，官方来源待核对"}
    elif mode in {"custom", "official_reference"}:
        label = field(data, "outfit_name", 90)
        tags = english_tags(card["outfit_tags"])
        if not label or not tags:
            raise ValueError("请填写服装名称和英文服装条目。")
        official = mode == "official_reference"
        url = ""
        if official:
            if data.get("confirmed_official") is not True:
                raise ValueError("核对官图后，请手动勾选确认。")
            url = source_url(field(data, "official_url", 1200))
        outfit = {"name": label, "tags": tags, "official": official, "verified": False,
                  "status": "用户按官方图核对" if official else "自定义服装", "url": url}
    prompt = "\n\n".join(filter(None, (*sections, "Keep: " + guard if guard else "",
                                      "Exact outfit pieces: " + ", ".join(outfit["tags"]) + "." if outfit else "")))
    profile = {"name": name, "name_en": name_en, "work": work, "author": author, "ref": ref, "card": card, "outfit": outfit,
               "prompt": prompt, "identity": identity, "hair": hair, "guard": guard, "mode": mode,
               "measurements": list(dict.fromkeys(metadata))}
    return profile


def read_library(path):
    return load(path, {"characters": []})["characters"]


def save(path, data, profile):
    key = field(data, "saved_id", 40)
    with LOCK:
        rows = read_library(path)
        if key and not any(row["id"] == key for row in rows):
            raise ValueError("原卡片已不存在，请重新保存。")
        inputs = {k: data.get(k) for k in ("name", "name_en", "work", "author", "notes", "outfit_notes", "reference_id", "mode",
                                          "outfit_id", "outfit_name", "official_url", "confirmed_official", "card")}
        if "review" in data:
            inputs.update(review=reviewed_fields(data), stamp=data["stamp"])
        if "analysis" in data:
            inputs.update(analysis=data["analysis"], stamp=data["stamp"])
        entry = {"id": key or uuid.uuid4().hex, "name": profile["name"], "work": profile["work"],
                 "outfit_status": (profile["outfit"] or {}).get("status", "未锁定服装"), "inputs": inputs}
        atomic(path, pack({"characters": [entry, *(row for row in rows if row["id"] != key)]}))
        return entry


def plugin_record(profile):
    name = profile["name_en"]
    work = profile["work"]
    colors = {"accent": "ivory", "block": "graphite", "ink": "graphite", "stain": "ivory",
              "metal": "silver", "minor": "ivory",
              "palette": [["ivory and pale grey", 70], ["graphite and charcoal", 20], ["muted silver", 10]],
              **(profile["ref"] or {}).get("colors", {})}
    return {"name": name, "short": name, "zh": profile["name"], "work": work, "author": profile.get("author", ""), "curated": True,
            "feature_clause": f"featuring {name} as the primary character",
            "identity": profile["identity"], "identity_plain": profile["identity"],
            "hair_desc": profile["hair"] or "the character's confirmed hairstyle",
            "guard": profile["guard"], "guard_plain": profile["guard"],
            "design_language": "the character's documented design", **colors}


def export(profile, presets, backup_dir):
    if presets is None:
        raise ValueError("请先在环境设置连接已安装白垩光节点的 ComfyUI，或复制英文提示词。")
    outfit = profile["outfit"]
    record = plugin_record(profile)
    fingerprint = hashlib.sha256(pack([record, outfit])).hexdigest()[:16]
    char_id = "studio_" + fingerprint
    char_file = presets / "characters.json"
    outfit_file = anima_file(presets, "character_outfits.json")
    outfit_locks = presets / "user_char_outfit.json"
    result = {"character_id": char_id, "name": profile["name"],
              "outfit_status": (outfit or {}).get("status", "随现有白垩光设置"),
              "outfit_name": (outfit or {}).get("name", "")}
    with LOCK:
        paths = [char_file, *([outfit_file] if outfit else []), *([outfit_locks] if outfit and outfit_locks.is_file() else [])]
        originals = {path: path.read_bytes() for path in paths}
        chars = json.loads(originals[char_file].decode("utf-8-sig"))
        existing = chars["characters"].get(char_id)
        if existing is not None and existing != record:
            raise FileExistsError("角色键已被其他记录使用，请先核对角色库。")
        chars["characters"][char_id] = record
        changes = {char_file: pack(chars)} if existing is None else {}
        if outfit:
            costumes = json.loads(originals[outfit_file].decode("utf-8-sig"))
            item = {"id": "studio_outfit", "zh": outfit["name"], "tags": outfit["tags"], "level": 0,
                    "official": outfit["official"], "verified": outfit["verified"],
                    "note": outfit["status"] + (" | " + outfit["url"] if outfit.get("url") else "")}
            wanted = {"enabled": "", "list": [item]}
            if costumes["outfits"].get(char_id) != wanted:
                costumes["outfits"][char_id] = wanted
                changes[outfit_file] = pack(costumes)
            previous_lock = originals.get(outfit_locks)
            locks = json.loads(previous_lock.decode("utf-8-sig")) if previous_lock else {}
            if locks.get(char_id) != "studio_outfit":
                locks[char_id] = "studio_outfit"
                changes[outfit_locks] = pack(locks)
        if not changes:
            return result
        backup = backup_dir / (fingerprint + "-" + uuid.uuid4().hex[:8])
        for path in changes:
            if path in originals:
                atomic(backup / path.name, originals[path])
        changed = []
        try:
            for path, updated in changes.items():
                if (path.read_bytes() if path.exists() else None) != originals.get(path):
                    raise ValueError("白垩光库同时被其他程序修改，请重试。")
                atomic(path, updated)
                changed.append(path)
        except BaseException:
            for path in reversed(changed):
                if path.read_bytes() == changes[path]:
                    if path in originals:
                        atomic(path, originals[path])
                    else:
                        path.unlink()
            raise
    return result
