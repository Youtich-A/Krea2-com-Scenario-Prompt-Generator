import json
import re

from scene_catalog import instructions


CAMERA = {
    "macro": "Frame only the named focal detail in an extreme close-up. The surrounding body and space fall outside the crop.",
    "close": "Use a tight close-up on the named focal detail and its immediate surroundings.",
    "bust": "Frame the protagonist from the upper chest to above the head, with the shoulders in view.",
    "half": "Frame the protagonist from the waist up, with the head and the action in the same shot.",
    "three_quarter_body": "Frame the protagonist from just above the knees to above the head.",
    "full": "Frame the complete protagonist from head to shoes, with a clear margin around the silhouette.",
    "wide": "Use a wide establishing view. Give the setting most of the image and keep the whole figure small and readable.",
    "extreme_wide": "Use an extreme wide view. The setting dominates and the complete figure is a small scale reference.",
    "eye": "Place the camera at the protagonist's eye height with a horizontal optical axis.",
    "chest_level": "Place the camera at the protagonist's chest height with a horizontal optical axis.",
    "waist_level": "Place the camera at the protagonist's waist height with a horizontal optical axis.",
    "seated_eye": "Place the camera at a seated observer's eye height with a horizontal optical axis.",
    "high": "Place the camera above the scene and aim diagonally downward.",
    "overhead": "Place the camera directly above the scene, looking straight down at the supporting plane.",
    "low": "Place the camera below the protagonist's eye height and aim diagonally upward.",
    "floor": "Place the lens in clear air just above the finished floor and look slightly upward along the aisle.",
    "floor_level": "Place the lens just above the finished floor with a level viewing axis.",
    "under": "Place the lens in the confirmed open space underneath the subject and look straight up through that opening.",
    "front": "Face the protagonist from the front.",
    "side": "Use a true side profile with the optical axis perpendicular to the subject's forward direction.",
    "three_quarter": "Use a three-quarter view with a clear distinction between the near and far sides.",
    "back": "View the protagonist from behind.",
    "rear_three_quarter": "View from a rear three-quarter position, with the back and the nearer side visible.",
    "over_shoulder": "Use one cropped shoulder at the side of the foreground as a frame for the action beyond it.",
    "first_person": "Use the observer's own point of view; show only the parts of the observer that naturally enter that view.",
}
FRAMING = ("macro", "close", "bust", "half", "three_quarter_body", "full", "wide", "extreme_wide")
HEIGHTS = ("eye", "chest_level", "waist_level", "seated_eye", "high", "overhead", "low", "floor", "floor_level", "under")
DIRECTIONS = ("front", "side", "three_quarter", "back", "rear_three_quarter", "over_shoulder", "first_person")
FULL_BODY = {"full", "wide", "extreme_wide"}

CARD_CHOICES = {
    "subject_side": {"left": "画面左侧", "center": "画面中央", "right": "画面右侧"},
    "support": {"feet": "双脚或一只脚承重", "seat": "坐在座面", "knees": "膝或手接地", "recline": "躺靠在承托面", "airborne": "腾空", "other": "其他承托（在接触点说明）"},
    "motion": {"still": "无横向移动", "left": "向画面左侧", "right": "向画面右侧"},
    "companion": {"none": "无第二主体", "dog": "一只狗", "cat": "一只猫", "person": "人物", "other": "其他主体（在动作中注明）"},
    "companion_side": {"left": "在主角的画面左侧", "center": "和主角在画面上对齐", "right": "在主角的画面右侧"},
    "companion_depth": {"near": "在主角前面", "same": "与主角同一深度", "behind": "在主角后面"},
    "companion_motion": {"still": "无横向移动", "toward": "朝主角移动", "along": "和主角同向移动"},
    "phase": {"still": "静止或持续动作", "before": "接触前", "contact": "正在接触", "after": "接触后的反应"},
    "cards": {"none": "画面不出现卡牌", "hidden": "桌面遮挡，卡牌看不见", "table": "看得见桌面上的牌面", "hand": "看得见手中向镜头的一面", "edge": "只能看到牌背或侧边"},
}
CARD_TEXT = ("place", "action", "contact", "occlusion")
DETAIL_KEYS = ("place", "action", "contact", "occlusion", "foreground", "background", "materials", "light", "finish")
ROLE_FEATURE = "featuring the protagonist as the focal human character"
CHARACTER_SLOT = "[CHARACTER]"
ROLE_IDENTITY = "Use [CHARACTER] for the protagonist's identity and visible appearance."
ROLE_HAIR = "Integrate the protagonist's canonical hair into the visible silhouette."
ROLE_CLOTHES = "Dress the protagonist in the character's original costume within the visible crop."
ROLE_GUARD = "No duplicate protagonist, keep the approved framing, occlusions and support relationships throughout."


def plan_schema(tag_terms):
    fields = {key: {"enum": list(values)} for key, values in CARD_CHOICES.items()}
    fields.update({key: {"type": "string"} for key in CARD_TEXT})
    fields["open_below"] = {"type": "boolean"}
    return object_schema({"tags": {"type": "array", "items": {"enum": list(tag_terms)}}, **fields})


def object_schema(fields):
    return {"type": "object", "additionalProperties": False, "properties": fields, "required": list(fields)}


def plan_messages(description, ratio, tags, catalog):
    return [
        {"role": "system", "content": (
            "Design a single still image from a Chinese brief. Return the specified JSON object. Write place, action, contact and occlusion in concise Chinese. "
            "Place describes the setting. Action states one instant only. Contact states support or interacting surfaces. Occlusion describes what covers what, "
            "and is an empty string if unneeded. Keep the brief's cast and props. Never invent chairs, people, pets or extra held objects. Do not name or redesign the protagonist. "
            "Keep the supplied tags. Fill any unset camera group. Prefer a full body or wide view for visible footwork, collision or support when the brief has no crop. "
            "Suggest a small set of relevant tags. Leave unrequested effects, props, time and lens choices unset. "
            "Use a three-quarter view for a rear interaction if orientation is unspecified and the action would be hidden from a direct front view. "
            "Use a close or half crop for a face, cup or hand priority only when plausible. In a half crop do not show shoes, chair feet or floor contacts. "
            "For an action involving two subjects, name both and state the exact contact or near-contact point in the action. "
            "Position a secondary subject relative to the protagonist on screen; use toward if it moves toward the protagonist. Select a single phase for contact, "
            "approach or recovery. If the brief has no card game, cards is none. Cards are hidden when the shot is below an opaque table. "
            "'open_below' is only true if the brief provides a gap underneath for a camera. "
            f"Tag catalog: {json.dumps(catalog, ensure_ascii=False)}"
        )},
        {"role": "user", "content": f"场景需求 {description}\n画幅 {ratio}\n已选标签 {', '.join(tags)}"},
    ]


def camera_key(tags, group, default):
    return next((key for key in tags if key in group), default)


def validate_plan(card, tags):
    if not isinstance(card, dict):
        raise ValueError("先生成并确认一张构图卡。")
    result = {}
    for key, choices in CARD_CHOICES.items():
        value = card.get(key)
        if not isinstance(value, str) or value not in choices:
            raise ValueError("构图卡有未选定的选项，请检查后重试。")
        result[key] = value
    for key in CARD_TEXT:
        value = card.get(key)
        if not isinstance(value, str) or len(value.strip()) > 300 or (key in ("place", "action") and not value.strip()):
            raise ValueError("请填写地点和动作。每项最多 300 字。")
        result[key] = value.strip()
    result["open_below"] = card.get("open_below") is True
    height = camera_key(tags, HEIGHTS, "eye")
    scene_cards = result["cards"]
    if height == "under" and not result["open_below"]:
        raise ValueError("正下方镜头需要一个可以放相机的开口。请确认开口，或把机位改成贴地仰视。")
    if height in ("overhead", "under") and "over_shoulder" in tags:
        raise ValueError("垂直机位和过肩取景需要不同的视线。请选择其中一个。")
    if height in ("overhead", "under") and "one_point" in tags:
        raise ValueError("正上方或正下方没有沿地平线后退的单消失点。请改用斜机位，或取消单点透视。")
    if height in ("floor", "floor_level", "under") and scene_cards == "table":
        raise ValueError("贴地或正下方机位看不到桌上的牌面。请选择桌面遮挡，或改用俯视。")
    if result["companion"] != "none" and result["companion_motion"] == "along" and result["motion"] == "still":
        raise ValueError("第二主体选择了同向移动。请给主角选一个移动方向，或修改第二主体的运动。")
    return result


def normalize_plan(card, description, tags):
    mentions_cards = re.search(r"卡牌|手牌|打牌|牌面|牌垫|trading.cards?|playing.cards?|\bTCG\b", description, re.I)
    if "cards" not in tags and not mentions_cards:
        card["cards"] = "none"
    return card


PALETTE_SCHEMA = {"type": "array", "items": object_schema({
    "area": {"type": "string"}, "percent": {"type": "integer", "minimum": 1, "maximum": 100},
})}
DETAIL_SCHEMA = object_schema({**{key: {"type": "string"} for key in DETAIL_KEYS}, "palette": PALETTE_SCHEMA})


def detail_messages(description, ratio, tags, card, issues=None):
    if set(tags) & {"interior", "store", "supermarket", "card_shop", "office"}:
        style = "Use shelving, a counter or existing room edges only where appropriate. Give practical lights a real emitting surface."
    elif set(tags) & {"nature", "park", "exterior", "street"}:
        style = "Use a readable terrain or street plane. Arrange foliage or buildings in groups and localize reflected light to real surfaces."
    else:
        style = "Build the setting around one recognizable structure and sequence smaller details along a credible spatial axis."
    if {"floor", "floor_level"} & set(tags):
        style += " Give priority to the unobstructed opening, the underside of existing objects and the direction of ground seams."
    style_hints = instructions(tags, stage="style")
    guide_hints = instructions(tags, stage="guide")
    return [
        {"role": "system", "content": (
            "Write short English scene sections for a editorial illustration. Return JSON only. The application writes the camera, crop, "
            "screen positions, support statement and character profile itself. Never repeat or change them. Do not use directional screen-left or screen-right "
            "in the action fields. Never describe a hairstyle, identity, clothing design, eye color or body type. Use 'the protagonist' if needed. "
            "Translate place and action faithfully without adding a second instant. Contact and occlusion translate only the approved visible contacts and blockers; "
            "use an empty string if not visible. Describe physical contact as two distinct surfaces touching. Stone, tile and pavement do not deform under a foot. "
            "Keep the silhouettes distinct at a contact point. For waist-up and closer views do not describe feet, knees or shoe shadows. Do not add chairs, signage, pets, "
            "tables, or held objects beyond the approved scene. Cards marked none or hidden must not be described. Add quiet texture and atmosphere to the "
            "existing setting through foreground, background, materials, light and finish; describe reflections and shadows on named surfaces. Each field is "
            "one paragraph, up to about 75 English words, and addresses only its named topic. The palette has 3 to 5 surface/colour areas, positive "
            "integer percentages totaling 100, and applies to the environment and props. Favor chalk white, pearl and neutral mineral tones for daylight "
            "unless the brief specifies a different dominant colour. At night, use pale or reflective edges and keep the rest of the lighting local. "
            "Do not put the protagonist or any identity colors into the palette. "
            "Confirmed style cues set the visible materials, light and palette where applicable. The approved scene card governs the action and visibility. "
            + style
        )},
        {"role": "user", "content": (
            f"Original brief: {description}\nRatio: {ratio}\nSelected tags: {', '.join(tags)}\n"
            f"Confirmed scene card: {json.dumps(card, ensure_ascii=False)}"
            + ("\nSetting and props named in the selected tags: " + " ".join(guide_hints) if guide_hints else "")
            + ("\nSelected visual instructions: " + " ".join(style_hints) if style_hints else "")
            + ("\nCorrect these issues from the previous answer: " + " / ".join(issues) if issues else "")
        )},
    ]


CAMERA_WORDS = re.compile(r"\b(?:camera|lens|focal length|close[- ]up|eye[- ]level|waist[- ]up|wide[- ]angle|worm.s[- ]eye|bird.s[- ]eye|camera roll|dutch angle)\b", re.I)
ROLE_WORDS = re.compile(r"\b(?:hair(?:style|do)?|twintails?|ponytails?|bangs|hairstreaks|eye colou?r|costumes?|outfits?|headwear|maid headdress)\b", re.I)
LOWER_BODY = re.compile(r"\b(?:heels?|shoes?|boots?|ankles?|knees?|shins?|calves|soles|her feet|his feet|their feet|feet (?:are |remain |rest |stay )?(?:on|flat|planted|grounded))\b", re.I)
PLAYING_CARDS = re.compile(r"\b(?:cards?|playmats?)\b(?![- ](?:shop|store))", re.I)
SCREEN_SIDE = re.compile(r"\b(?:screen[- ](?:left|right)|toward the (?:left|right)|leftward|rightward)\b", re.I)
BROKEN_CONTACT = re.compile(
    r"\b(?:feet|foot|heel|shoe|boot|paw)s?\b[^.!?]{0,65}\b(?:press(?:es|ing)?(?: \w+){0,2} into|sinks? into|penetrat\w*|intersect\w*)"
    r"\b[^.!?]{0,30}\b(?:stone|pavement|tiles?|concrete|asphalt)\b|\bvisual fusion\b", re.I,
)
SCREEN_AXIS_ADVERB = re.compile(
    r"\s+(?:and\s+)?(?:(?:towards?|to|from)\s+(?:the\s+)?(?:screen[- ](?:left|right)|(?:left|right)(?:\s+side)?)"
    r"(?=\s*(?:[,.;]|\b(?:to|as|and|while|for|with|of the (?:image|frame))\b)|$)"
    r"|(?:screen[- ](?:left|right)|leftward|rightward)\b)", re.I,
)


def without_redundant_axis(details):
    if isinstance(details, dict):
        for key in ("action", "contact", "occlusion"):
            if isinstance(details.get(key), str):
                details[key] = SCREEN_AXIS_ADVERB.sub("", details[key])
                details[key] = re.sub(r"\bthe only visible contact point\b", "the main interaction point",
                                      details[key], flags=re.I)
    return details


def detail_issues(details, tags, card):
    framing = camera_key(tags, FRAMING, "full")
    if not isinstance(details, dict):
        return ["Return the requested JSON object."]
    issues = []
    for key in DETAIL_KEYS:
        value = details.get(key)
        if not isinstance(value, str) or len(value) > 950 or (key in ("place", "action") and not value.strip()):
            issues.append(f"Write a valid short {key} paragraph.")
            continue
        for reason in paragraph_issues(value, framing, card["cards"], key in ("action", "contact", "occlusion")):
            issues.append(f"{key}: {reason}")
    palette = details.get("palette")
    if (not isinstance(palette, list) or not 3 <= len(palette) <= 5 or
        any(not isinstance(x, dict) or not isinstance(x.get("area"), str) or not x["area"].strip() or
            len(x["area"]) > 115 or ROLE_WORDS.search(x["area"]) or CAMERA_WORDS.search(x["area"]) or
            (card["cards"] in ("none", "hidden") and PLAYING_CARDS.search(x["area"])) or
            type(x.get("percent")) is not int or not 1 <= x["percent"] <= 100 for x in palette) or
        sum(x["percent"] for x in palette) != 100):
        issues.append("Write three to five environment-only palette entries totaling exactly 100 percent.")
    return issues


def paragraph_issues(text, framing, cards, check_direction=True):
    issues = []
    if CAMERA_WORDS.search(text) or (check_direction and SCREEN_SIDE.search(text)):
        issues.append("Remove new camera, screen direction or crop instructions.")
    if ROLE_WORDS.search(text):
        issues.append("Remove character appearance and wardrobe.")
    if framing not in FULL_BODY and LOWER_BODY.search(text):
        issues.append("Remove visible lower-body details outside the approved crop.")
    if cards in ("none", "hidden") and PLAYING_CARDS.search(text):
        issues.append("Remove depictions of playing cards that cannot be seen.")
    if BROKEN_CONTACT.search(text):
        issues.append("Keep hard surfaces and silhouettes separate at contact. Replace sinking or fusion with a contact shadow or visible seam.")
    return issues


def fixed_sections(ratio, tags, card):
    framing = camera_key(tags, FRAMING, "full")
    height = camera_key(tags, HEIGHTS, "eye")
    direction = camera_key(tags, DIRECTIONS, "three_quarter")
    roll = "Use a slight consistent roll in the whole composition." if "dutch" in tags else "Keep the camera free of roll."
    orientation = CAMERA[direction]
    if height in ("overhead", "under"):
        orientation = {
            "front": "Orient the protagonist toward the lower edge of the picture.",
            "side": "Rotate the subject's forward direction across the width of the picture.",
            "three_quarter": "Run the subject's main axis diagonally across the picture.",
            "back": "Orient the protagonist toward the upper edge of the picture.",
            "rear_three_quarter": "Run the subject's forward direction diagonally toward the far edge of the picture.",
            "first_person": "Use the observer's direct vertical line of sight; omit any part of the observer outside that line of sight.",
        }[direction]
    optics = instructions(tags, groups={"lens", "perspective", "focus"})
    camera = " ".join((CAMERA[framing], CAMERA[height], orientation, *optics, roll))
    subject = f"Place the protagonist toward the {card['subject_side']} of the image."
    if card["motion"] != "still":
        subject += f" The protagonist moves toward screen-{card['motion']}."
    if card["companion"] != "none":
        second = {"dog": "one dog", "cat": "one cat", "person": "the other figure", "other": "the second subject"}[card["companion"]]
        side = "aligned with the protagonist" if card["companion_side"] == "center" else f"to the protagonist's screen-{card['companion_side']}"
        depth = {"near": "nearer to the camera", "same": "on the same depth plane", "behind": "farther from the camera"}[card["companion_depth"]]
        subject += f" Place {second} {side}, {depth}."
        motion = card["companion_motion"]
        if motion == "toward":
            subject += " Its movement goes from that position toward the protagonist."
        elif motion == "along":
            subject += " Both subjects move in the same screen direction."
    phase = {
        "still": "Hold one instant of the continuous action.", "before": "Freeze the instant just before contact.",
        "contact": "Freeze the instant of contact.", "after": "Freeze the immediate reaction after contact.",
    }[card["phase"]]
    support = ""
    if framing in FULL_BODY and height != "under":
        support = {
            "feet": "Show each weight-bearing sole above the continuous supporting plane, with a distinct shadow at its point of contact.",
            "seat": "Let the seat support the hips. Keep the seat above its supports with a clear structural connection.",
            "knees": "Show each weight-bearing knee or hand touching the same continuous supporting surface.",
            "recline": "Show the torso and hips resting on the supporting surface with no intersection.",
            "airborne": "Keep clear space between the airborne figure and the nearest solid surface.",
            "other": "Keep the visible point of support clearly separate from the space behind it.",
        }[card["support"]]
    cards = {
        "none": "", "hidden": "The opaque foreground edge covers the playing surface completely.",
        "table": "Show only the upward-facing sides of the game pieces on the visible tabletop.",
        "hand": "Show just the outward-facing surface of pieces angled toward the viewer by the hand.",
        "edge": "Only the backs or thin edges are visible at this angle.",
    }[card["cards"]]
    style = " ".join(instructions(tags, stage="style"))
    return (f"Create a {ratio} polished anime editorial key visual {ROLE_FEATURE}. {ROLE_IDENTITY}",
            camera, f"{subject} {phase}", support, cards, ROLE_HAIR, ROLE_CLOTHES, style, ROLE_GUARD)


def compile_prompt(ratio, tags, card, details):
    head, camera, subjects, support, cards, hair, clothes, style, guard = fixed_sections(ratio, tags, card)
    blocks = [head, camera, subjects]
    blocks.extend(" ".join(details[key].split()) for key in ("place", "action", "contact", "occlusion"))
    blocks.extend((support, cards, hair, clothes))
    blocks.extend(" ".join(details[key].split()) for key in DETAIL_KEYS[4:])
    palette = "; ".join(f"{x['percent']} percent for {x['area'].strip()}" for x in details["palette"])
    blocks.extend(("Hold the palette to the setting and its props: " + palette + ".", style, guard))
    return "\n\n".join(block for block in blocks if block)


def validate_saved_prompt(prompt, ratio, tags, card):
    blocks = re.split(r"\n\s*\n", prompt.strip())
    fixed = fixed_sections(ratio, tags, card)
    if blocks[:3] != list(fixed[:3]) or any(block and block not in blocks for block in fixed[3:]):
        raise ValueError("英文稿里的构图或角色段已改动。请在构图卡调整后重新生成，或以手动文本另存。")
    framing = camera_key(tags, FRAMING, "full")
    if any(paragraph_issues(block, framing, card["cards"], check_direction=False) for block in blocks if block not in fixed):
        raise ValueError("英文编辑中加入了新的镜头、外观或不可见细节，请检查正文后再保存。")
    palette_blocks = [block for block in blocks if block.startswith("Hold the palette to the setting and its props: ")]
    if len(palette_blocks) != 1 or sum(map(int, re.findall(r"\b(\d+) percent\b", palette_blocks[0]))) != 100:
        raise ValueError("请保留环境色盘段，比例合计应为 100%。")
