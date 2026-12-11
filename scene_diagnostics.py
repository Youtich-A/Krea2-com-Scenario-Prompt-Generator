"""Validate scene choices and identify editable locations in the original brief."""

import re

from scene_catalog import TAG_GROUPS


TAG_LABELS = {key: option[0] for _, _, _, _, options in TAG_GROUPS for key, option in options.items()}
PEOPLE_ONLY_TAGS = frozenset({"bust", "half", "three_quarter_body", "full", "over_shoulder", "first_person",
                             "seated_eye", "contact_focus", "leash"})
CAMERA_GROUPS = tuple(tuple(options) for group, _, _, _, options in TAG_GROUPS
                      if group in {"framing", "height", "orientation"})
VERTICAL = ("overhead", "under")
VERTICAL_CONFLICTS = (
    ("over_shoulder", "垂直观察和过肩取景需要不同的视线。"),
    ("one_point", "这套单点透视要求沿地平线延伸的主消失点。"),
)
CAMERA_PHRASES = {
    "macro": r"极近特写|微距特写|extreme close[- ]up",
    "close": r"近身特写|近距离特写|(?:脸部|面部)特写|(?<!extreme )\bclose[- ]up\b",
    "half": r"(?:腰部?以上|腰上取景|上半身(?:取景|入镜)|半身(?:镜头|取景|入镜|照)|(?:拍|取景)半身|半身$|waist[- ]up)",
    "full": r"全身(?:镜头|取景|入镜|照|可见)|(?:拍|取景)全身|全身$|从头(?:到|至)(?:脚|鞋)(?:都)?(?:入镜|可见)|\bfull[- ]body\b",
    "wide": r"(?<!极)(?:自然|环境)?远景(?:镜头|取景|构图|$)|(?<!extreme )\bwide shot\b",
    "extreme_wide": r"极远景|\bextreme wide shot\b",
    "overhead": r"正上方(?:俯拍|俯视|镜头|机位|视角)|从正上方(?:向下|往下)?拍|垂直俯拍|\boverhead shot\b",
    "high": r"斜俯视|斜俯拍",
    "low": r"斜仰拍|斜仰视",
    "floor": r"贴地仰(?:拍|视)|从(?:不透明的?|实心的?)?桌底(?:下)?(?:往上)?(?:拍|仰视)",
    "floor_level": r"贴地平拍|地面高度平拍",
    "under": r"正下方(?:仰拍|仰视|镜头|机位|视角)|从正下方(?:向上|往上)?拍|垂直仰拍",
    "eye": r"(?:镜头|机位)(?:在|与人)?眼睛同高|(?:视线高度|平视)拍摄",
    "front": r"从(?:人物|主角)?正面拍|正面(?:拍摄|取景|镜头|视角)",
    "side": r"从(?:人物|主角)?侧面(?:拍|取景)|(?<!斜)侧面(?:拍摄|取景|镜头|视角)",
    "three_quarter": r"从斜侧面拍|斜侧(?:面)?(?:拍摄|取景|镜头|视角)",
    "back": r"从(?:人物|主角)?背面拍|背面(?:拍摄|取景|镜头|视角)",
    "over_shoulder": r"过肩(?:拍摄|取景|镜头|视角|拍)|\bover[- ]the[- ]shoulder\b",
}
CAMERA_PHRASES = {tag: re.compile(pattern, re.I) for tag, pattern in CAMERA_PHRASES.items()}
CLAUSES = re.compile(r"[^。！？；，,.!?;\r\n]+")
NEGATED = re.compile(r"不|没|别|避免|禁止|取消|\b(?:no|not|without|avoid)\b", re.I)
VISIBLE_FEET = re.compile(r"(?:拍到|看见|看得见|展示|露出|能看到)(?:人物|主角|她|他|其|的){0,4}(?:双脚|脚尖|脚踝|鞋子|鞋底|腿部)|(?:双脚|脚尖|脚踝|鞋子|鞋底|腿部)(?:都|也|要|必须|完整)?(?:入镜|可见|出现在画面)")
VISIBLE_CARDS = re.compile(r"(?:拍到|看见|看得见|能看到|拍清)(?:桌上(?:的)?|桌面(?:上(?:的)?)?)?(?:卡牌的?牌面|牌面|桌上的?卡牌)|(?:桌上(?:的)?|桌面(?:上(?:的)?)?)(?:卡牌的?)?(?:牌面|卡牌)(?:要|必须|也要|都要)?(?:入镜|可见|看得见|清晰可读)")
PROTAGONIST_APPEARANCE = re.compile(r"(?:主角|主人公|女主|男主)(?:本人|自己)?(?:有着|留着|长着|扎着|戴着|身穿|穿着|的(?:发色|瞳色|服装|头发|眼睛|发型))")


class SceneInputError(ValueError):
    def __init__(self, message, *, details=(), actions=()):
        super().__init__(message)
        self.details = list(details)
        self.actions = list(actions)


def remove_tag(tag):
    return {"kind": "remove_tag", "tag": tag}


def field_action(field, value=None):
    if value is not None:
        return {"kind": "set_card", "field": field, "value": value}
    return {"kind": "focus_field", "field": field}


def source_clauses(description):
    for part in CLAUSES.finditer(description):
        text = part.group().strip()
        if text:
            start = part.start() + len(part.group()) - len(part.group().lstrip())
            yield {"kind": "edit_source", "start": start, "end": start + len(text), "text": text}


def camera_evidence(description):
    return {tag: clause for clause in source_clauses(description)
            for tag, phrase in CAMERA_PHRASES.items()
            if phrase.search(clause["text"]) and not NEGATED.search(clause["text"].replace("不透明", ""))}


def validate_camera_tags(tags):
    for vertical in VERTICAL:
        if vertical not in tags:
            continue
        for other, reason in VERTICAL_CONFLICTS:
            if other in tags:
                raise SceneInputError("两项镜头标签冲突。",
                                      details=[f"「{TAG_LABELS[vertical]}」和「{TAG_LABELS[other]}」。{reason}"],
                                      actions=[remove_tag(other), remove_tag(vertical)])


def validate_brief(description, tags, evidence=None, *, no_people=False):
    camera = camera_evidence(description) if evidence is None else evidence
    if no_people:
        camera = {tag: clause for tag, clause in camera.items() if tag not in PEOPLE_ONLY_TAGS}
    for vertical in VERTICAL:
        for other, reason in VERTICAL_CONFLICTS:
            if vertical in camera and other in camera:
                raise SceneInputError("原文同时要求垂直机位和过肩视角。", details=[reason],
                                      actions=[camera[vertical], camera[other]])
            for stated, selected in ((vertical, other), (other, vertical)):
                if stated in camera and selected in tags:
                    raise SceneInputError("原文与选中的镜头标签冲突。",
                                          details=[f"原文要求「{TAG_LABELS[stated]}」，已选「{TAG_LABELS[selected]}」。{reason}"],
                                          actions=[remove_tag(selected), camera[stated]])
    for group in CAMERA_GROUPS:
        written = [tag for tag in group if tag in camera]
        if len(written) > 1:
            first, second = written[:2]
            raise SceneInputError("原文要求了两种同类镜头。",
                                  details=[f"同一画面中请保留「{TAG_LABELS[first]}」或「{TAG_LABELS[second]}」其中一个。"],
                                  actions=[camera[first], camera[second]])
        selected = next((tag for tag in group if tag in tags), None)
        if written and selected and selected != written[0]:
            stated = written[0]
            raise SceneInputError("原文与选中的镜头标签冲突。",
                                  details=[f"原文明确要求「{TAG_LABELS[stated]}」，已选「{TAG_LABELS[selected]}」。"],
                                  actions=[remove_tag(selected), camera[stated]])
    # These visibility rules require an affirmative request, not just a mention of the object.
    clauses = [clause for clause in source_clauses(description)
               if not NEGATED.search(clause["text"].replace("不透明", ""))]
    for restricted, pattern, reason in (
        (("macro", "close", "half", "bust"), VISIBLE_FEET,
         "当前景别看不到鞋或脚。若需要双脚入镜，请改成能拍到全身的景别。"),
        (("floor", "floor_level", "under"), VISIBLE_CARDS,
         "从桌面下方看不到桌上的牌面。若需要拍到牌面，请改用俯视。"),
    ):
        if no_people and pattern is VISIBLE_FEET:
            continue
        found = next((clause for clause in clauses if pattern.search(clause["text"])), None)
        if not found:
            continue
        written = next((tag for tag in restricted if tag in camera), None)
        selected = next((tag for tag in restricted if tag in tags), None)
        if written or selected:
            actions = [found]
            if written and camera[written] != found:
                actions.append(camera[written])
            elif not written and selected:
                actions.insert(0, remove_tag(selected))
            raise SceneInputError("当前镜头无法拍到原文要求的细节。", details=[reason], actions=actions)
