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
