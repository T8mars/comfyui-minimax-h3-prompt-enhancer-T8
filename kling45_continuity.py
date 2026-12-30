"""Conservative screenplay continuity checks, not frame analysis or identity inference.

Only explicit terms in the unquoted action contribute evidence. A possible
discontinuity is for review; never rewrite an intentional reversal or a line.
"""
from __future__ import annotations

import re

from .kling45_contract import unquoted
from .kling45_media import shot_beats

_MARKERS = {
    "screen": (("left", r"向(?:画面)?左|朝左|右向左|leftwards?|to (?:the )?left"),
               ("right", r"向(?:画面)?右|朝右|左向右|rightwards?|to (?:the )?right")),
    "prop_hand": (("left", r"左手(?:手指|指尖)?(?:持|握|拎|端|接|拿|捏|提|托|扶|攥|抓|放|推)|(?:in|with) (?:\w+ )?left hand"),
                  ("right", r"右手(?:手指|指尖)?(?:持|握|拎|端|接|拿|捏|提|托|扶|攥|抓|放|推)|(?:in|with) (?:\w+ )?right hand")),
    "support": (("left", r"左脚(?:支撑|受力|踩稳|落地)|重心.{0,5}左(?:脚|腿)|weight on (?:\w+ )?left"),
                ("right", r"右脚(?:支撑|受力|踩稳|落地)|重心.{0,5}右(?:脚|腿)|weight on (?:\w+ )?right")),
    "light": (("dark", r"熄灯|灯灭|灯光熄灭|blackout|lights? out"),
              ("lit", r"灯亮|灯光亮起|亮灯|lights? (?:on|up)")),
    "visibility": (("hidden", r"背对镜头|脸(?:被|完全被).{0,8}遮|面部不可见|face (?:obscured|hidden)|seen from behind"),
                   ("face", r"正脸特写|正面面部|面部特写|facial close.up|face in close.up")),
}
_PROPS = re.compile(r"钥匙|杯子?|(?:行李|皮)箱|雨伞|信封|手机|包裹|花束|手提包|书本|公文包|\b(?:keys?|cup|suitcase|umbrella|phone|parcel|envelope|bag)\b", re.I)
_TRANSFER = re.compile(r"换手|倒手|交接|递给|递到|转交|交给|接过|移到|转到|接住|双手|另一只手|交换|hands? over|passes? to|other hand|switch|transfers?", re.I)
_TURN = re.compile(r"折返|转身|调头|掉头|回头|转向|换向|倒退|反向|反打|反转|转弯|变向|turn|reverse|backtrack", re.I)
_GIVE = re.compile(r"(?P<who>[甲乙丙丁])[^。；!?甲乙丙丁]{0,30}?(?P<item>钥匙|杯子?|信封|雨伞|手机).{0,6}?(?:交给|交到|递给|递到|转交给)(?P<to>[甲乙丙丁])")
_HOLD = re.compile(r"(?P<who>[甲乙丙丁]).{0,5}?(?:拿着|握着|持有?|握住|攥着|手里(?:还)?有)(?P<item>钥匙|杯子?|信封|雨伞|手机)")
_LOOP = re.compile(r"无缝循环|首尾循环|循环播放|\b(?:seamless )?loop(?:ing)?\b", re.I)


# These checks are about visible outcomes, not style. They are also used
# by the opt-in repair pass, so keep the triggers narrow and quote-aware.
_PALETTE = re.compile(
    r"(?:^|(?<=[。！？；\n]))\s*(?:请)?(?:用|以|根据|按照|参照|使用)"
    r"[^。！？；，,\n]{0,18}?(?:色卡|色板|配色图|颜色样本|样色)(?:分别)?(?:确定|决定|指定|匹配|设定|选定)"
    r"(?P<subject>[^ ，,。！？；：、\n]{1,30}?)的(?:颜色|配色|色彩)(?=[，,。！？；\n]|$)")
_SAMPLE = re.compile(r"色卡|色板|配色图|色样|样色|(?:colou?r )?(?:swatches|swatch|palette|sample card)s?\b", re.I)
_PROP = re.compile(r"(?:手持|举起|摆出|展示|拍摄|拿着|拿起|递给|翻开|展开|拍下|放下|show|hold|raise|pick up|film)"
                   r"[^，。；,.!?\n]{0,18}(?:色卡|色板|色样|swatch|palette|sample card)", re.I)
_ROLES_ONLY = re.compile(r"^(?:仅(?:用来|用于)?|只(?:取|参考|用|采|看|保留)|提取)|"
                         r"\b(?:only|solely|just the colou?r)\b", re.I)
# A landmark in "在门前停住" is a spatial endpoint, not an abandoned
# action. Only give interruption advice for an explicit intended action.
_ABORT = re.compile(r"(?:在((?:关(?:闭|掉|上)?|熄|打开|推开|拉开|扣动|触碰|按下|拨动|合上|拔出|"
                    r"接触|碰到|落笔|敲响|按响|发出|投出|转动|伸手|签字|递出|说出|迈出|踏入|"
                    r"开口|开灯|开门)[^，。；、！？\s]{0,12}?)之?前|"
                    r"(?:将要|即将|正要|刚要|准备|眼看要|打算)([^，。；、！？\s]{1,14}?)(?:之际|时)?)"
                    r"[，,]?\s*(?:却|又|突然|就|犹豫后|随即)?(?:收回|撤回|缩回|收住|停住|停下|放弃|打住|悬停)")
_HOLD_LIGHT = re.compile(r"(?:关(?:掉|上|闭)?(?:了|这盏|那盏)?(?:台|电|顶)?灯|熄灯|熄灭灯光)")
_CHANGED_LIGHT = re.compile(r"(?:按下|拨动|按动|松开)(?:了|墙上的|灯的)?(?:电灯|灯光|灯)?开关|"
                            r"开关(?:被|已|已经|已被|被人)?(?:按下|拨动|闭合)|"
                            r"灯(?:光|泡)?(?:随即|瞬间|逐渐|突然|慢慢|一下子)?(?:熄灭|灭了|暗下|重新亮起|由暗转亮)|"
                            r"关(?:掉|闭)?(?:了|这盏|那盏)?(?:台|电|顶)?灯|turns? (?:off the light|the light off)", re.I)
_DENIAL = re.compile(r"(?:没有|并未|未曾|并不|尚未|从未|无需|不曾|不要|未|不|没|还没|never|not)"
                     r"(?:真的|真正|实际|去|让|把手|再|\s)*$", re.I)


def palette_only(task, plain):
    """Only formatting references; a swatch the subject is holding is a real prop."""
    if task["revision"] or task["script"] or task["operation"] == "analyze" or not task["bindings"] or _PROP.search(plain):
        return False
    images = [b for b in task["bindings"] if b["slot"].startswith("image")]
    return bool(images and (_PALETTE.search(plain)
                            or (all(_ROLES_ONLY.search(b["role"]) for b in images)
                                and not any(_PROP.search(b["role"]) for b in images))))


def visual_brief(task, brief):
    """Translate an unambiguous palette instruction into a subject in the writer copy only."""
    plain, broken = unquoted(brief)
    if broken or not palette_only(task, plain):
        return brief
    match = _PALETTE.search(plain)
    if not match or any(word in match[0] for word in task["locked"]):
        return brief
    roles = [b["role"] for b in task["bindings"] if b["slot"].startswith("image")]
    if not all(_ROLES_ONLY.search(role) for role in roles):
        return brief
    return brief[:match.start()] + match["subject"] + "，各按指定配色" + brief[match.end():]


def held_action(plain):
    match = _ABORT.search(plain)
    if not match:
        return "", False
    gesture = match[1] or match[2]
    # If an explicit later change is also present the hold is local, not permanent.
    hold = bool(_HOLD_LIGHT.fullmatch(gesture) and not _positive_event(_CHANGED_LIGHT, plain[match.end():]))
    return gesture, hold


def action_brief(task, text):
    """Stage a held gesture as a visible action, not a request to perform the abandoned act."""
    plain, broken = unquoted(text)
    if broken or task["script"] or task["revision"] or not held_action(plain)[1]:
        return text
    match = _ABORT.search(plain)
    rest = plain[match.end():]
    tail = re.match(r"(?:了)?(?:自己的)?(?:左|右)?手(?:指)?", rest)
    if not tail or match[0][-2:] not in ("收回", "缩回", "撤回") or not match[1]:
        return text
    end = match.end()+tail.end()
    if any(w in text[match.start():end] for w in task["locked"]):
        return text
    # Keep the actor and hand side. Do not change the original brief used by
    # diagnostics, verbatim checks, offline formatting or local revisions.
    hand = tail[0].lstrip("了").removeprefix("自己的")
    prefix = text[:match.start()]
    if prefix and not re.search(r"[，。；、！？：,\s的]$", prefix):
        prefix += "的"
    return (prefix + hand + "隔着空隙悬停在开关前，随后" + hand +
            "离开开关退回身侧，灯光全程稳定明亮" + text[end:])


def _positive_event(pattern, text):
    return any(not _DENIAL.search(text[max(0, m.start()-16):m.start()]) and not re.search(
        r"(?:尚未|没有|并未|未|不)(?:被|曾)?", m[0]) for m in pattern.finditer(text))


def brief_conflicts(task, text):
    plain = task["plain"]
    body = unquoted(text)[0]
    issues = []
    if palette_only(task, plain) and _SAMPLE.search(body):
        issues.append("reference_as_prop_review")
    if (not task["script"] and not task["revision"] and held_action(plain)[1]
            and _positive_event(_CHANGED_LIGHT, body)):
        issues.append("interrupted_action_review")
    return issues


def _markers(text):
    results = {}
    for key, choices in _MARKERS.items():
        matches = sorted((m.start(), value) for value, rule in choices for m in re.finditer(rule, text, re.I))
        if matches:
            results[key] = [value for _, value in matches]
    props = sorted({p.casefold() for p in _PROPS.findall(text)})
    if props:
        results["props"] = props
    return results


def _conflicts(task, text, sound):
    issues = []
    if re.search(r"固定(?:机位|镜头)(?:保持不动)?[，、 ]?(?:镜头|机位)?(?:同时|却|继续)?"
                 r"(?:缓慢|平稳|迅速|快速|匀速)?(?:推向|拉回|移动|平移|跟拍|跟随|向[前后左右]移)|"
                 r"\b(?:locked[- ]off|static|fixed) (?:camera|shot) (?:slowly )?(?:tracks|dollies)\b", text, re.I):
        issues.append("camera_motion_review")
    if re.search(r"不露脸|不出现正脸|不拍正脸|no faces?", task["plain"], re.I):
        if re.search(r"(?<!不)正脸特写|面部特写|正面大特写|脸部近景|close.up of .{0,14}face", text, re.I):
            issues.append("face_visibility_review")
    if re.search(r"无旁白|不要旁白|没有旁白|no (?:voice.?over|narration)", task["plain"], re.I):
        if re.search(r"旁白[:：说]|voice.?over[:：]", text+sound, re.I):
            issues.append("unrequested_voiceover")
    if re.search(r"字幕(?:显示|浮现|出现)|屏幕(?:打出|显示)(?:文字|字幕)|subtitles? (?:appear|read)", text, re.I):
        if not re.search(r"(?<!无)(?<!不加)(?<!不要)字幕|(?<!no )subtitle", task["plain"], re.I):
            issues.append("unrequested_caption")
    if re.search(r"脸被遮|背对镜头|face hidden", text, re.I) and re.search(r"对口型|嘴唇清晰|lip.?sync", text, re.I):
        issues.append("hidden_mouth_lip_sync_review")
    return issues


def audit(task, segments, report):
    """Populate per-shot text evidence, part handoffs and a short list of gaps."""
    report["continuity"] = {"basis": "explicit_prompt_text_only", "findings": []}
    notes = report["continuity"]["findings"]
    if task["operation"] == "analyze":
        return
    prior = head = None
    owners = {}
    first_frame = last_frame = ""
    for part, segment in zip(task["parts"], segments):
        view = segment["shots"]
        segment["cut_count"] = None if task["revision"] else max(0, len(view)-1)
        segment["time_basis"] = "seconds; ranges are half-open; delivery relative to part"
        segment["scope"] = "revised_shots_only" if task["revision"] else "all_shots"
        segment["handoff_in"] = last_frame
        for shot in view:
            raw = shot["action"]
            body = unquoted(raw)[0]
            now = _markers(body)
            shot["evidence"] = now
            shot["beat_grid"] = shot_beats(report["sound"], part, [shot])
            shot["full_delivery"] = [round(t+part["offset"], 6) for t in shot["delivery"]]
            context = unquoted(shot["camera"]+" "+raw)[0]
            alerts = _conflicts(task, context, shot["sound"])
            if head is None:
                head, first_frame = now, body
            if prior:
                prev, old = prior
                if (set(prev.get("props", ())).intersection(now.get("props", ())) and prev.get("prop_hand")
                        and now.get("prop_hand") and prev["prop_hand"][-1] != now["prop_hand"][0]
                        and not _TRANSFER.search(old+" "+body)):
                    alerts.append("prop_hand_change_without_transfer")
                if (prev.get("screen") and now.get("screen") and prev["screen"][-1] != now["screen"][0]
                        and not _TURN.search(old+" "+body)):
                    alerts.append("screen_direction_reversal_review")
            for event in sorted([*_HOLD.finditer(body), *_GIVE.finditer(body)], key=lambda m: m.start()):
                item, actor = event["item"], event["who"]
                if item in owners and owners[item] != actor and not _TRANSFER.search(body):
                    alerts.append("prop_owner_reappears")
                owners[item] = event.groupdict().get("to", actor)
            if owners:
                now["named_holders"] = dict(owners)
            if alerts:
                notes.append(dict(part=part["part"], shot=shot["number"], check=list(dict.fromkeys(alerts))))
            prior = now, body
            last_frame = raw[-220:]
        segment["handoff_out"] = last_frame
    if _LOOP.search(task["plain"]) and prior:
        if head.get("screen") and prior[0].get("screen") and head["screen"][0] != prior[0]["screen"][-1]:
            notes.append(dict(part=1, shot=1, check=["loop_direction_mismatch"]))
        elif not (first_frame and prior[1]):
            notes.append(dict(part=1, shot=1, check=["loop_boundaries_unobserved"]))
    if notes:
        report["warnings"].append("continuity_review")
