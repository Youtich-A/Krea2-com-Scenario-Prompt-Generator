"""Clause-based character analysis for the local Qwen studio."""

import json
import re

from character_writer import CJK, field


# (section, user label, boundary and extraction cues)
TAGS = {
    "meta_name": ("", "角色名", "原文明确的角色名、姓名或中文名"),
    "meta_name_en": ("", "角色英文名", "原文明确的英文名或拉丁字母拼写"),
    "meta_work": ("", "作品名", "原文明确的作品、出处或所属系列"),
    "meta_author": ("", "作者名", "原文明确的作者、设定者或署名"),
    "face": ("face", "脸廓", "脸的长宽、颊、下颌、下巴"),
    "brow": ("face", "眉", "眉色、浓淡、眉形和眉的位置"),
    "eye": ("eyes", "眼型和眼周", "眼裂、眼睑、眼角、睫毛、眼距"),
    "iris": ("eyes", "虹膜和瞳孔", "瞳色、瞳孔形、光泽、异色左右"),
    "nose": ("face", "鼻和口", "鼻梁、鼻尖、嘴唇、嘴形、牙齿"),
    "mark": ("face", "皮肤标记", "痣、疤、印记、雀斑、纹身的位置和形态"),
    "expression": ("expression", "神态", "目光、表情、神态，不含镜头和动作"),
    "hair_shape": ("hair", "头发轮廓和长度", "整体剪裁、长度、卷直、蓬松"),
    "hair_color": ("hair", "发色和色块", "发根至发梢、挑染、颜色分区"),
    "fringe": ("hair", "刘海和发缝", "眉额前的发束、分缝、刘海遮挡"),
    "sidehair": ("hair", "侧发和脸侧发束", "太阳穴、鬓边、颊边垂发"),
    "backhair": ("hair", "后发和编束", "后脑、扎发、盘发、编束、马尾"),
    "hairwear": ("outfit_tags", "发上配饰", "发夹、绑带、发圈，与头发本体分开"),
    "headwear": ("outfit_tags", "头脸佩戴", "帽、眼镜、眼罩、耳饰、假面，记录佩戴部位"),
    "ears_horns": ("head", "耳角和头部附生物", "耳、角、触须、头部自然结构及起点朝向"),
    "body_extra": ("anchors", "身体附属结构", "尾、背翼、非普通肢体、产生轮廓的机械部件"),
    "body": ("build", "体态和肤色", "可见身形、身材比例、肤色、骨骼轮廓"),
    "upper": ("outfit_tags", "上装和外层", "衣身、领口、上衣、外套、肩、袖、闭合、边缘"),
    "lower": ("outfit_tags", "下装与腿部", "裙裤、下摆、腿部穿戴，长度和层次"),
    "footwear": ("outfit_tags", "鞋靴", "鞋跟、鞋筒、鞋底、绑带与鞋面"),
    "wearable": ("outfit_tags", "随身配件", "手套、项链、腰带、长期携带的标志性物件"),
    "guard": ("guard", "明确排除与画错点", "原文明确的禁止、限制、易错点"),
    "measure": ("measurements", "设定数据", "身高、体重和独立尺码"),
    "context": ("", "场景和镜头", "临时动作、姿势、镜头、环境、灯光或画风"),
    "unclear": ("", "待归类", "原文歧义或当前无法归类"),
}

PUBLIC_TAGS = {key: values[1] for key, values in TAGS.items()}
METADATA = {"meta_name": "name", "meta_name_en": "name_en", "meta_work": "work", "meta_author": "author"}
METADATA_PREFIX = {
    "meta_name": r"(?:角色中文名|中文名字?|角色名字?|人物名字?|姓名|名字|角色(?=\s*[:：])|角色叫|(?:这个角色|这位角色|她|他|它)叫)",
    "meta_name_en": r"(?:角色英文名字?|英文名字?|英语名|英译名|英文(?=\s*[:：为是]))",
    "meta_work": r"(?:作品名称|作品名|作品(?=\s*[:：])|所属作品|原作(?=\s*[:：《])|出处|出自|(?:角色)?来自)",
    "meta_author": r"(?:设定作者|人物作者|作者名|作者|设定者|画师|插画师|创作者|由(?=\s*\S.+(?:创作|绘制)))",
}
EXPLICIT_METADATA = {
    key: re.compile(r"(?:^|\s)" + prefix + r"\s*(?:(?:为|是|叫)\s*|[:：]\s*)?(?P<value>.+)$")
    for key, prefix in METADATA_PREFIX.items()
}
METADATA_LIMITS = {"name": 60, "name_en": 120, "work": 120, "author": 120}
UNNAMED_METADATA = re.compile(r"^(?:不明|未知|不详|待定|暂无|没有|未定|未提供|unknown|tbd|unnamed)$", re.I)
VISIBLE = set(TAGS) - {"context", "unclear", "measure", *METADATA}
CONTEXT_SPLIT = re.compile(r"[^。！？!?\n；;]+")
CLAUSE_SPLIT = re.compile(r"[^，,、]+")
STRONG_DOUBT = re.compile(r"不确定|没看清|说不准|不清楚|不知道|未确定|未确认|待确认|或许|也许|\b(?:uncertain|not sure)\b", re.I)
BATCH = 10
ENGLISH_OUTPUT_TOKENS = 4000

ROUTE_ROW = {"id": {"type": "integer"}, "tags": {"type": "array", "items": {"type": "string"}},
             "uncertain": {"type": "boolean"}}
SPLIT_ROW = {"id": {"type": "string"}, "quote": {"type": "string"}, "detail": {"type": "string"},
             "suggestion": {"type": "string"}}
ENGLISH_ROW = {"id": {"type": "string"}, "english": {"type": "string"}}


def response_schema(fields):
    return {"type": "object", "required": ["rows"], "additionalProperties": False,
            "properties": {"rows": {"type": "array", "items": {
                "type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}}}}


def source_clauses(notes, outfit):
    clauses = []
    for key, source in (("description", notes), ("outfit", outfit)):
        for sentence in CONTEXT_SPLIT.finditer(source):
            # Keep numeric separators inside measurements, including clock and color names as typed.
            marked = re.sub(r"(?<=\d)[,:：，](?=\d)", lambda m: chr(0xE000 + ord(m[0])), sentence[0])
            for part in CLAUSE_SPLIT.finditer(marked):
                text = sentence[0][part.start():part.end()].strip()
                if text:
                    index = sentence.start() + part.start()
                    start = index + len(source[index:index + len(part[0])]) - len(source[index:index + len(part[0])].lstrip())
                    context = sentence[0][max(0, part.start() - 110):part.end() + 110].strip()
                    clauses.append({"id": len(clauses) + 1, "text": text, "context": context,
                                    "source": key, "start": start, "end": start + len(text),
                                    "tags": [], "level": 0})
    if not clauses:
        raise ValueError("请先填写人物自然语言或服装描述。")
    if len(clauses) > 110:
        raise ValueError("本次分句超过 110 条，请保留原文并分段拟选。")
    return clauses


def snapshots(call, route, schema, prompt, packet, tokens):
    messages = [{"role": "system", "content": prompt},
                {"role": "user", "content": json.dumps(packet, ensure_ascii=False)}]
    try:
        raw = call(messages, route, schema, tokens)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        return {}
    if not isinstance(raw, dict) or not isinstance(raw.get("rows"), list):
        return {}
    return {row["id"]: row for row in raw["rows"]
            if isinstance(row, dict) and isinstance(row.get("id"), (int, str))}


def tag_guide():
    return "；".join(f"{key}:{label}({boundary})" for key, (_, label, boundary) in TAGS.items())


def metadata_text(key, text):
    match = EXPLICIT_METADATA[key].match(text.strip())
    value = match["value"] if match else text
    value = value.strip(" \t:：-—“”\"‘’《》『』【】")
    if key == "meta_author":
        value = re.sub(r"\s*(?:制作|创作|绘制)$", "", value)
    limit = METADATA_LIMITS[METADATA[key]]
    if (not value or len(value) > limit or UNNAMED_METADATA.fullmatch(value)
            or re.search(r"[:：\r\n\t]", value) or (key == "meta_name_en" and CJK.search(value))):
        return ""
    return value


def collected_metadata(entries):
    values = {field: set() for field in METADATA.values()}
    for entry in entries:
        key = entry["tag"]
        if key in METADATA:
            value = metadata_text(key, entry["text"])
            if value:
                values[METADATA[key]].add(value)
    return {key: next(iter(options)) for key, options in values.items() if len(options) == 1}


def route_clauses(call, clauses):
    prompt = (
        "为目标分句做中文阅读理解归类，逐行返回 id, tags, uncertain。每行只归类 text 在 context 中涉及的事实。"
        "相邻 context 只解释指代。保留一行的多个标签，不要只取第一类。关系涉及两个有名对象就同时打标签。"
        "如‘淡眉被刘海遮住’同时 brow 和 fringe，‘红宝石般的眼睛’是 iris，"
        "‘右眼被侧发盖住’是 eye 和 sidehair，‘从太阳穴下方长出尖耳’是 ears_horns，不能归为头饰。"
        "角色中文姓名用 meta_name，明确提供的英文拼写用 meta_name_en，作品名用 meta_work，作者署名用 meta_author。"
        "只给原文明确的登记资料分类，不猜作者、出处或英文名。"
        "生长结构与佩戴分开；镜头或临时动作归 context；体重和尺码归 measure。"
        "分得出对象但有不确定属性，uncertain=true；找不到可信类别则 tags=[]。"
        "输出所有 id、只用这些键：" + tag_guide()
    )
    for level in range(3):
        pending = [row for row in clauses if not row["tags"]]
        if not pending:
            break
        for start in range(0, len(pending), BATCH):
            batch = pending[start:start + BATCH]
            packet = [{"id": row["id"], "text": row["text"], "context": row["context"],
                       **({"near": [neighbor["text"] for neighbor in clauses
                                    if 0 < abs(neighbor["id"] - row["id"]) <= 1]} if level else {})}
                      for row in batch]
            steps = (
                "",
                "这是第二层。优先解决指代、遮挡方向和形容词归属，用同句及相邻分句定位具体受修饰物。",
                "这是第三层。先判断属于身形、头脸、眼睛、头发、佩戴、场景还是资料，再回填能肯定的最窄标签；实在无法看懂就留空。",
            )
            results = snapshots(call, "character_routing", response_schema(ROUTE_ROW), prompt + steps[level], packet, 1150)
            for row in batch:
                result = results.get(row["id"], {})
                raw_tags = result.get("tags", [])
                tags = [tag for tag in dict.fromkeys(raw_tags) if tag in TAGS and tag != "unclear"] if (
                    isinstance(raw_tags, list) and all(isinstance(tag, str) for tag in raw_tags)) else []
                explicit = [tag for tag, pattern in EXPLICIT_METADATA.items()
                            if pattern.match(row["text"]) and metadata_text(tag, row["text"])]
                row["level"] = level
                if explicit and not STRONG_DOUBT.search(row["text"]):
                    row["tags"] = list(dict.fromkeys([*explicit, *tags]))
                elif tags and not result.get("uncertain") and not STRONG_DOUBT.search(row["text"]):
                    row["tags"] = tags
                else:
                    row["candidates"] = list(dict.fromkeys([*row.get("candidates", ()), *tags]))
    for row in clauses:
        if not row["tags"]:
            row["tags"] = ["unclear"]
            row["level"] = 3


def split_entries(call, clauses, enhance):
    entries = []
    pending = []
    for row in clauses:
        for tag in row["tags"]:
            entry = {"id": f"{row['id']}:{tag}", "source_id": row["id"], "tag": tag,
                     "text": row["text"], "quote": row["text"], "suggestion": "",
                     "use_suggestion": False, "include": tag in VISIBLE}
            entries.append(entry)
            if tag in METADATA or (tag in VISIBLE and (enhance or len(row["tags"]) > 1)):
                pending.append((entry, row))
    goal = (
        "逐条整理指定的中文人物事实。quote 从 text 原样连续摘取与 tag 直接相关的短片段。"
        "detail 保留原义和跨部件关系，写成适合该标签的短中文，保留 text 已有的位置、方向、形状、颜色。"
        "context 只用于指代，不得把相邻分句的事实提前搬进本条。quote 保留修饰语，例如摘‘正中的刘海’，不要只摘‘刘海’。"
        "如果是淡眉被刘海盖住，brow detail 写颜色淡的眉毛被刘海遮住，fringe detail 写刘海遮住眉毛。"
        "不要把眉色归给刘海。角色名、英文名、作品名、作者名的 quote 只摘原词，不要摘前面的字段名称，"
        "保留原文拼写。登记资料严禁猜测，suggestion 留空。所有行必须返回原 id。"
    )
    if enhance:
        goal += ("suggestion 是从整句出发的可选合理视觉补充，与 detail 分开。"
                 "例如红宝石般的眼睛可建议红色、澄澈、有宝石光泽，不能擅自添加星形瞳孔、义眼或具体角度；"
                 "不是所有明确事实都有补充，补充会重复或缺少依据时留下空字符串。")
    else:
        goal += "只整理原文明示的关系；suggestion 全部留空。"
    for start in range(0, len(pending), BATCH):
        batch = pending[start:start + BATCH]
        packet = [{"id": entry["id"], "tag": PUBLIC_TAGS[entry["tag"]], "text": row["text"], "context": row["context"]}
                  for entry, row in batch]
        results = snapshots(call, "character_split", response_schema(SPLIT_ROW), goal, packet, 2100)
        for entry, row in batch:
            result = results.get(entry["id"], {})
            quote, detail, suggestion = (result.get(key, "") for key in ("quote", "detail", "suggestion"))
            valid_quote = isinstance(quote, str) and quote and quote in row["text"]
            if entry["tag"] in METADATA:
                if valid_quote:
                    entry["quote"] = quote
                key = entry["tag"]
                exact = EXPLICIT_METADATA[key].match(row["text"])
                candidate = row["text"] if exact else (quote if valid_quote else "")
                entry["text"] = metadata_text(key, candidate)
                continue
            if (len(row["tags"]) > 1 and valid_quote
                    and isinstance(detail, str) and detail.strip()):
                entry["quote"], entry["text"] = quote, detail.strip()
            if enhance and isinstance(suggestion, str) and suggestion.strip():
                entry["suggestion"] = suggestion.strip()
    return entries


def propose(call, data):
    notes = field(data, "notes", 3000)
    outfit = field(data, "outfit_notes", 2000)
    enhance = data.get("enhance") is True
    clauses = source_clauses(notes, outfit)
    route_clauses(call, clauses)
    entries = split_entries(call, clauses, enhance)
    return {"clauses": clauses, "entries": entries, "enhance": enhance, "metadata": collected_metadata(entries)}


def validate_analysis(value):
    if not isinstance(value, dict) or not isinstance(value.get("clauses"), list) or not isinstance(value.get("entries"), list):
        raise ValueError("请先逐句拟选或载入人物分析。")
    clauses, entries = value["clauses"], value["entries"]
    if not clauses or len(clauses) > 110 or len(entries) > 550:
        raise ValueError("待确认人物资料为空或过长。")
    if any(not isinstance(row, dict) or not isinstance(row.get("id"), int) or not isinstance(row.get("text"), str)
           or not row["text"].strip() for row in clauses):
        raise ValueError("原文分句格式无效。")
    source_ids = {row["id"] for row in clauses}
    if len(source_ids) != len(clauses):
        raise ValueError("原文分句有重复编号。")
    ids = set()
    for row in entries:
        if (not isinstance(row, dict) or not isinstance(row.get("id"), str) or row["id"] in ids
                or not isinstance(row.get("source_id"), int) or row["source_id"] not in source_ids
                or not isinstance(row.get("tag"), str) or row["tag"] not in TAGS):
            raise ValueError("特征项格式无效。")
        ids.add(row["id"])
        field(row, "text", 1800)
        field(row, "suggestion", 1200)
    return value


def approved_entries(analysis, data):
    entries = []
    seen = set()
    for item in analysis["entries"]:
        key = item["tag"]
        if key not in VISIBLE or item.get("include") is not True:
            continue
        if not item.get("text", "").strip() and not item.get("use_suggestion"):
            continue
        section = TAGS[key][0]
        if section == "outfit_tags" and data.get("mode") not in ("custom", "official_reference"):
            continue
        text = item["text"].strip()
        additions = (item.get("suggestion", "").strip()
                     if analysis.get("enhance") is True and item.get("use_suggestion") is True else "")
        signature = (section, text, additions)
        if signature in seen:
            continue
        seen.add(signature)
        entries.append({"id": item["id"], "tag": key, "fact": text, "accepted_addition": additions})
    return entries


def english_card(call, analysis, data, card_fields):
    entries = approved_entries(analysis, data)
    if not entries and not data.get("reference_id"):
        raise ValueError("请至少采纳一条人物外貌特征。")
    prompt = (
        "Translate all approved facts into modeling-ready English for a character appearance prompt. "
        "Return every id exactly once in rows. Write complete descriptive sentences with the attachment point, "
        "relative position, side, layering, shape, tone and direction when given. Translate every detail of the given "
        "Chinese, not just the tag. Only use the fact and accepted_addition; do not add unstated facts, names, style, "
        "scene or body size. Eyes are eyes: do not assign a color to the pupils or iris independently if the Chinese "
        "only says the eyes look like a gemstone. Avoid repeated framing. English only. For a garment use an item "
        "noun phrase with its modifiers and no full stop, e.g. dark blue wool short coat, silver buttons at the cuffs. "
        "For an explicit negative guard command preserve its meaning."
    )
    results = {}
    for start in range(0, len(entries), BATCH):
        batch = entries[start:start + BATCH]
        pending = batch
        for attempt in range(2):
            converted = snapshots(call, "character_confirmed_english", response_schema(ENGLISH_ROW),
                                  prompt + (" Every value must be English." if attempt else ""), pending,
                                  ENGLISH_OUTPUT_TOKENS)
            for item in pending:
                english = converted.get(item["id"], {}).get("english")
                if isinstance(english, str) and english.strip() and not CJK.search(english):
                    results[item["id"]] = english.strip()
            pending = [item for item in pending if item["id"] not in results]
            if not pending:
                break
        if pending:
            raise ValueError("Qwen 漏译了已确认的条目，请重试。编号：" + "、".join(item["id"] for item in pending[:8]))
    grouped = {key: [] for key in card_fields}
    order = {tag: position for position, tag in enumerate(TAGS)}
    for item in sorted(entries, key=lambda item: order[item["tag"]]):
        section = TAGS[item["tag"]][0]
        translation = results[item["id"]]
        if section == "outfit_tags":
            translation = translation.rstrip(" .;")
        if translation not in grouped[section]:
            grouped[section].append(translation)
    grouped["measurements"] = [item["text"] for item in analysis["entries"]
                               if item["tag"] == "measure" and item["text"].strip()]
    return {key: "\n".join(values) for key, values in grouped.items()}
