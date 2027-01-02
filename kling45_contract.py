"""Kling 4.5 writing contract: routes, materials and one generation/delivery clock.

This module is independent of Comfy, the writing provider, and video submission.
All public times are seconds. Windows are half-open, including for a local edit.
"""
from __future__ import annotations

import json
import math
import re
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP

NODE_ID = "Kling45PromptEnhancerT8"
OFFLINE = "T8 Offline"
CHANNELS = {"comfy": 3, "web": 3, "api": 3, "zzai": 4, "vibex": 3}
TASKS = ("auto", "text", "first", "first_last", "last", "reference", "reconstruct", "revise", "analyze")
RATIOS = ("adaptive", "16:9", "9:16", "1:1", "4:3", "3:4", "21:9")
PROFILES = ("auto", "subtle", "action", "vfx", "mv", "faithful")
TEXT_FIELDS = ("prompt", "system_prompt", "constraints", "locked_text", "reference_context",
               "image_roles", "original_prompt", "edit_range", "edit_excerpt", "chapter",
               "cut_times", "beat_notes")
SENSITIVE = re.compile(
    r"(?i)(?:\b(?:sk-|hf_|ghp_|github_pat_)[a-z0-9_-]{16,}|\bBearer\s+[\w.-]{12,}"
    r"|data:[^;\s]+;base64,|[?&](?:x-amz-signature|x-oss-signature|signature|access_token|api_key)="
    r"|(?:https?://)[^/\s]+:[^/\s]+@|(?:^|\s)[A-Za-z]:[\\/][^\n]+)")
D = Decimal
ZERO = D(0)
Q = D("0.000001")


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def field(v, name, default, allowed):
    raw = v.get(name)
    value = default if raw is None or raw == "" else raw
    if value not in allowed:
        raise ValueError(f"Kling 4.5: invalid {name}.")
    return value


def number(value, lo, hi, name, *, integer=False):
    if isinstance(value, bool):
        raise ValueError(f"{name}: expected a number")
    try:
        x = D(str(value))
    except (ValueError, ArithmeticError) as exc:
        raise ValueError(f"{name}: expected a number") from exc
    if not x.is_finite() or not lo <= x <= hi or (integer and x != int(x)):
        raise ValueError(f"{name}: {lo}–{hi}" + (" (integer)" if integer else ""))
    return int(x) if integer else x.quantize(Q, rounding=ROUND_HALF_UP)


def seconds(value):
    v = D(str(value)).quantize(Q, rounding=ROUND_HALF_UP)
    return int(v) if v == int(v) else float(v)


def validate_text(v):
    for name in TEXT_FIELDS:
        value = v.get(name)
        if value is None:
            continue
        if not isinstance(value, str) or len(value) > 100000 or "\x00" in value or SENSITIVE.search(value):
            raise ValueError(f"{name}: remove credentials, signed links, local paths or overlong content.")
    if not (v.get("prompt") or "").strip() and v.get("task_type") not in ("reconstruct", "analyze"):
        raise ValueError("请输入创意或修改要求 / Enter a creative brief or revision request.")


_QUOTE = {"“": "”", "「": "」", "『": "』", "‘": "’", '"': '"', "'": "'"}


def _quotes(text):
    """Return outer ranges. Keep contractions, possessives and feet marks out of the quote stack."""
    stack = []
    escaped = False
    start = 0
    for i, c in enumerate(text):
        if escaped:
            escaped = False
            continue
        if c == "\\":
            escaped = True
            continue
        if stack and c == stack[-1]:
            if c in "'’" and i+1 < len(text) and text[i+1].isascii() and text[i+1].isalpha():
                continue
            stack.pop()
            if not stack:
                yield start, i+1
        elif c in _QUOTE:
            if c == "'" and i and text[i-1].isascii() and text[i-1].isalnum():
                continue
            if not stack:
                start = i
            stack.append(_QUOTE[c])
    if stack:
        yield start, None


def unquoted(text):
    """Mask speech for planning; offsets in the original string must remain valid."""
    masked = list(text)
    broken = False
    for start, stop in _quotes(text):
        broken = stop is None
        for i in range(start, len(text) if broken else stop):
            if text[i] not in "\r\n":
                masked[i] = " "
    return "".join(masked), broken


_SPEECH = re.compile(
    r"(?:台词|对白|原话|旁白|画外音|念白|[说喊问唱答读念叫](?:道|了声|了句|出|着)?|回答|低语|耳语|嘀咕|开口|"
    r"\b(?:says?|said|asks?|asked|whispers?|shouts?|replies|dialogue|voice[- ]?over|narration))"
    r"\s*[,，:：]?\s*$", re.I)
_SPEAKER = re.compile(
    r"(?:^|[\r\n。；;])\s*(?!(?:场景|旁注|指令|标题|译文|示例|风格|画面|片名|镜头|建议|片段|要求|注释|"
    r"prompt|title|scene|caption|example|style|text|camera|shot)\s*[:：])"
    r"(?:[\u3400-\u9fff]{1,6}|[A-Z][A-Za-z-]{1,22}(?: [A-Z][A-Za-z-]{1,22})?)\s*[:：]\s*$", re.I)
_NEGATIVE = re.compile(
    r"(?:不要|不许|禁止|去掉|删除|不再|别|避免|没(?:有)?|不是|不加|不说|do not|don't|never|remove|delete|no )"
    r"[^，。；!?;\n]{0,16}$", re.I)
_CHANGE_LINE = re.compile(
    r"翻译|译为|译成|(?<!不)(?:修改|改写|改|换掉|换|删掉|删除|去掉|重写|调整|替换)(?:人物|角色|他|她|的|原|这句|这段|\s){0,5}"
    r"(?:台词|对白|原话|旁白|画外音|话|口播)|(?:台词|对白|旁白|画外音)(?:要|请|需要)?(?:改|换|替|删|去掉)"
    r"|\b(?:translate|translation|(?:replace|remove|change|edit|modify|rewrite) (?:the )?(?:line|dialogue|words|voiceover))\b", re.I)


def spoken_words(text):
    """Only explicit utterances, not titles, screen directions or arbitrary examples in quotes."""
    result = []
    for start, stop in _quotes(text):
        if stop is None:
            break
        lead = text[max(0, start-42):start]
        words = text[start+1:stop-1]
        if (words.strip() and (_SPEECH.search(lead) or _SPEAKER.search(lead)) and not _NEGATIVE.search(lead)
                and not re.match(r"\s*(?:改[为成]|换[为成]|替换为|instead of\b)", text[stop:stop+20], re.I)):
            result.append(words)
    return result


def _protected(v, brief, plain, revision, warnings):
    manual = [x.strip() for x in (v.get("locked_text") or "").splitlines() if x.strip()]
    change = bool(_CHANGE_LINE.search(plain))
    if revision:
        if change and re.search(r"台词不变|台词原样|不改台词|keep (?:all )?(?:the )?dialogue", plain, re.I):
            warnings.append("dialogue_edit_conflict_review")
            change = False
        # Only an utterance inside a replaced span needs to be regenerated. Neighbours are spliced verbatim.
        if any(unquoted(old)[1] for _, _, old in revision["chunks"]) and "unbalanced_quotes_review" not in warnings:
            warnings.append("unbalanced_quotes_review")
        revision["keep_lines"] = [list(dict.fromkeys(
            ([] if change else spoken_words(old)) + [word for word in manual if word in old]
        )) for _, _, old in revision["chunks"]]
        auto = []
    elif change or v.get("task_type") == "analyze":
        auto = []
    else:
        auto = spoken_words(brief)
        if v.get("sound_mode") == "silent" and auto:
            warnings.append("silent_dialogue_review")
            auto = []
    return list(dict.fromkeys(manual+auto))


def collect_images(v):
    group = v.get("reference_images") or {}
    if not isinstance(group, dict):
        raise ValueError("reference_images must be an ordered set of image sockets.")
    images = {}
    for key, value in [*group.items(), *((k, x) for k, x in v.items() if k.startswith("reference_images."))]:
        if value is None:
            continue
        slot = key.rsplit(".", 1)[-1]
        if not re.fullmatch(r"image[1-9]", slot) or slot in images:
            raise ValueError("参考图限 1–9 路，不能重复 / Invalid or duplicate image socket.")
        images[slot] = value
    return dict(sorted(images.items()))


def _roles(raw, slots):
    """Accept lines in connected order or explicit stable socket keys; never renumber a user key."""
    text = (raw or "").strip()
    if not text:
        return {}
    def pairs(entries):
        if len(dict(entries)) != len(entries):
            raise ValueError("重复的素材编号 / Duplicate image role")
        return dict(entries)
    if text.startswith("{"):
        data = json.loads(text, object_pairs_hook=pairs)
    else:
        entries = []
        for index, line in enumerate(s for s in text.splitlines() if s.strip()):
            match = re.match(r"^\s*(?:image|图)\s*([1-9])\s*[:：=]\s*(.*)$", line, re.I)
            if match:
                entries.append(("image" + match[1], match[2]))
            elif re.match(r"^\s*@?(?:image|图)[_\s]*\d+\s*[:：=]", line, re.I):
                raise ValueError("请用已连接的端口号 image1–image9 标注用途，而非下游引用编号。")
            elif index < len(slots):
                entries.append((slots[index], line.strip()))
            else:
                raise ValueError("图片用途条数超过已连接的参考图数。")
        data = pairs(entries)
    if (not isinstance(data, dict) or set(data) - set(slots)
            or any(not isinstance(x, str) or not x.strip() or len(x) > 300 for x in data.values())):
        raise ValueError("请按已连接端口填写图片用途 / Check image roles and socket numbers.")
    return {k: x.strip() for k, x in data.items()}


def bind(v, channel, operation, warnings):
    images = collect_images(v)
    frames = {k: v[k] for k in ("first_frame", "last_frame") if v.get(k) is not None}
    loaded = {**frames, **images}
    for k in ("reference_video", "reference_audio"):
        if v.get(k) is not None:
            loaded[k] = v[k]
    if not images and (v.get("image_roles") or "").strip():
        warnings.append("unused_image_roles_no_reference_connected")
    roles = _roles(v.get("image_roles"), list(images)) if images else {}
    analysis = bool(v.get("analysis_only_images", False)) or operation == "analyze"
    temporal = "first_last" if len(frames) == 2 else ("first" if "first_frame" in frames else "last" if frames else None)
    if operation == "analyze" and not loaded and not (v.get("original_prompt") or "").strip():
        raise ValueError("拆解分析需要素材或原稿 / Analysis requires media or a script.")
    if operation == "reconstruct" and not (images or frames or "reference_video" in loaded):
        raise ValueError("拆片写词请接入视频或参考画面 / Provide reference footage or frames.")
    if frames and images and not analysis:
        raise ValueError("首尾帧与多参不能混用；如仅辅助写词，请启用「参考图仅分析」。")
    mode = temporal or ("reference" if images and not analysis else "text")
    if operation in {"first", "first_last", "last", "reference", "text"} and mode != operation:
        raise ValueError("任务与素材端口不一致：请检查首尾帧和参考图用途，或选择自动。")
    if mode == "last" and channel != "comfy" and operation != "analyze":
        raise ValueError("所选入口不支持只给尾帧；请补首帧。")
    if mode == "last" and channel == "comfy":
        warnings.append("last_only_supported_by_local_host_not_confirmed_by_service")
    if mode == "reference" and channel not in ("api", "vibex", "zzai"):
        raise ValueError("此入口不支持独立多参，请切换 API / 真真 / Vibex，或明确选「参考图仅分析」。")
    if mode == "reference" and operation == "auto" and len(images) > 1 and len(roles) != len(images):
        raise ValueError("请给每张图标明用途，或选择「多参」确认它们并非首尾帧。")
    if mode == "reference" and len(roles) != len(images):
        warnings.append("unassigned_image_roles_no_identity_inference")
    if channel == "vibex":
        warnings.append("verify_current_vibex_workspace_and_image_bindings")
    if mode == "reference" and channel == "api":
        warnings.append("check_opening_for_reference_grid")
    bindings, seq = [], 0
    for slot, value in loaded.items():
        kind = "video" if slot == "reference_video" else "audio" if slot == "reference_audio" else "image"
        if kind == "image":
            shape = getattr(value, "shape", ())
            if len(shape) != 4 or shape[0] != 1 or min(shape[1:3]) < 1 or shape[3] not in (3, 4):
                raise ValueError("每路接一张 IMAGE（BHWC）；请将多图批次拆到独立端口。")
            if slot in frames and channel == "comfy":
                h, w = shape[1:3]
                if min(h, w) < 300 or not 0.4 <= w/h <= 2.5:
                    warnings.append("comfy_frame_dimensions_need_resize")
        use = operation != "analyze" and (slot in frames or (slot in images and mode == "reference"))
        ref, identifier = "", ""
        if use:
            seq += 1
            identifier = f"image_{seq}"
            if mode == "reference":
                ref = (("Image " if v.get("output_language") == "English" else "图") + str(seq)
                       if channel == "zzai" else "@" + identifier)
            elif channel == "comfy":
                ref = f"@Image{seq}"
        role = roles.get(slot) or (slot if slot in frames or kind != "image" else "")
        bindings.append(dict(slot=slot, kind=kind, role=role, index=seq if use else None,
                             id=identifier, ref=ref, downstream=use,
                             input_role=(slot if slot in frames else "refer_image") if use else "analysis"))
    return mode, bindings, loaded


def clock(delivery, channel, keep, start_override=-1):
    """The single authority for downstream seconds, shot windows and sound/edit mapping."""
    duration = number(delivery, 1, 45, "delivery")
    if keep not in ("free", "first", "last", "both") or channel not in CHANNELS:
        raise ValueError("Invalid timing profile")
    gen = max(CHANNELS[channel], int(duration.to_integral_value(rounding=ROUND_CEILING)))
    gap = D(gen) - duration
    start = {"free": min(D("0.5"), gap/2), "first": ZERO, "last": gap, "both": ZERO}[keep]
    if start_override != -1:
        if keep != "free":
            raise ValueError("自定义裁取起点仅适用于自由留窗，请恢复为 -1 或选择 free。")
        start = number(start_override, 0, gap, "trim_start")
    end = D(gen) if keep == "both" else start + duration
    return dict(delivery_seconds=seconds(duration), duration=gen, keep=keep,
                keep_window=[seconds(start), seconds(end)], picture_speed=seconds((end-start)/duration),
                audio_retime=False, review_sync=(keep == "both" and gap > 0))


# One-to-one conversion keeps offsets into original scripts and dialogue intact.
_NUMERIC_WIDTH = str.maketrans("０１２３４５６７８９．：", "0123456789.:")


def _parse_seconds(value):
    parts = re.sub(r"(?:秒钟?|s(?:ec(?:ond)?s?)?)$", "", value.strip().lower()).strip().split(":")
    if len(parts) > 2 or not re.fullmatch(r"\d+(?:\.\d+)?", parts[-1]):
        raise ValueError("使用秒或 mm:ss.s / Expected seconds or mm:ss.s")
    last = number(parts[-1], 0, 3600, "seconds")
    if len(parts) == 1:
        return last
    if not parts[0].isdigit() or last >= 60:
        raise ValueError("Invalid mm:ss.s")
    return D(int(parts[0])*60) + last


_STAMP = r"(?:\d{1,2}:)?\d+(?:\.\d+)?(?:[ \t]*(?:秒钟?|s(?:ec(?:ond)?s?)?(?![a-z])))?"
_INTERVAL = re.compile(rf"({_STAMP})\s*(?:到|至|~|～|–|—|-|→|->)\s*({_STAMP})", re.I)


_PREFIX = re.compile(r"^[ \t]*(?:[-•*]\s*)?(?:\d{1,3}(?:\.\s+|[、)）]\s*))?(?:(?:(?:镜头?|shot)\s*#?\s*[0-9一二三四五六七八九十百]+|第[0-9一二三四五六七八九十百]+镜头?)[ \t:：、,.]*)?[ \t\[【(（]*$", re.I)


def line_stamp(line):
    """A time range must lead a shot. Scores, dialogue and numbers within actions are not timestamps."""
    region = line[:80].translate(_NUMERIC_WIDTH)
    stamp = _INTERVAL.search(region)
    if not stamp or not _PREFIX.fullmatch(region[:stamp.start()]):
        return None
    # Bare ranges without time units require a label, brackets or colon ("2-4 apples" is not a shot).
    if not re.search(r"[:秒s]", stamp[0], re.I) and not (
            re.search(r"镜|shot|\[|【|\(|（", region[:stamp.start()], re.I)
            or re.match(r"\s*[:：\]】)）]", line[stamp.end():])):
        return None
    return stamp


def _script_table(brief):
    """Only an unambiguous, ordered clock starting at zero can supply missing cuts."""
    table = []
    for line in brief.splitlines():
        stamp = line_stamp(line)
        if stamp is None:
            if table and line.strip():
                return []
            continue
        try:
            a, b = map(_parse_seconds, stamp.groups())
        except (ValueError, ArithmeticError):
            return []
        content = line[stamp.end():].lstrip(" \t]】)）:：、,.，")
        if a != (table[-1][1] if table else 0) or b <= a or not content or len(table) == 120:
            return []
        table.append((a, b, content))
    return table if table and table[-1][1] >= 1 else []


def _source_rows(original):
    """Locate the body of each marked line without normalizing any neighbouring bytes."""
    rows, cursor = [], 0
    for line in original.splitlines(keepends=True):
        stamp = line_stamp(line)
        if stamp:
            start, end = map(_parse_seconds, stamp.groups())
            label = re.match(r"[\s\]】)）:：、,.，]*(?:(?:镜头|镜|shot)\s*[\d一二三四五六七八九十]+[：:,，、. ]*)?",
                             line[stamp.end():], re.I)
            a = cursor + stamp.end() + label.end()
            b = cursor + len(line.rstrip())
            if a >= b or end <= start or (rows and start < rows[-1][1]):
                raise ValueError("原稿时间行须递增且每行含正文；也可改用原句定位。")
            rows.append((start, end, a, b, original[a:b], cursor))
        cursor += len(line)
    return rows


def _edit_interval(brief):
    # A pair of numbers in a request can also describe quantities, ages or shot IDs.
    # Only infer a window from an unmistakable time expression.
    plain = unquoted(brief)[0].strip()
    candidates = []
    for match in _INTERVAL.finditer(plain):
        before = plain[max(0, match.start()-20):match.start()]
        if _REJECTED.search(before):
            continue
        if (re.search(r"[:秒s]", match[0], re.I)
                or re.search(r"(?:时间段|时段|区间|time range)\s*[:：]?\s*$", before, re.I)
                or match[0] == plain):
            candidates.append(match)
    return candidates[0] if len(candidates) == 1 else None


def _revision(v):
    original = v.get("original_prompt") or ""
    if not original.strip():
        raise ValueError("局部返修需要原稿 / Revision requires the original prompt.")
    excerpt = (v.get("edit_excerpt") or "").strip()
    requested = (v.get("edit_range") or "").strip()
    if excerpt and requested:
        raise ValueError("请只选修订时段或原句之一。")
    if excerpt:
        a = original.find(excerpt)
        if not excerpt.strip() or a < 0 or original.find(excerpt, a+1) >= 0:
            raise ValueError("请提供原稿中唯一匹配的待改原句。")
        b = a+len(excerpt)
        try:
            rows = _source_rows(original)
        except (ValueError, ArithmeticError):
            rows = []  # Literal replacement still works for an unstructured draft.
        chosen = [i for i, row in enumerate(rows) if row[5] <= a and b <= row[3]]
        if not chosen:
            if any(a < row[2] and b > row[5] for row in rows):
                raise ValueError("原句不能跨越时间标签；多镜返修请改用时间区间。")
            return {"source": original, "chunks": [(a, b, excerpt)], "by_excerpt": True,
                    "intervals": [], "total": None, "all_count": None}
        row = rows[chosen[0]]
        if a < row[2]:
            if a != row[5] or b != row[3]:
                raise ValueError("请定位镜头正文，不要修改时间标签。")
            a = row[2]  # Pasting the full line locks its shot label and timecode too.
        chunks = [(a, b, original[a:b])]
        window = None
    else:
        match = _INTERVAL.fullmatch(requested) if requested else _edit_interval(v["prompt"])
        if not match:
            raise ValueError("请明确填写一个返修区间（例 4–6 秒），或提供唯一的待改原句。")
        lo, hi = map(_parse_seconds, match.groups())
        if hi <= lo:
            raise ValueError("结束时间必须晚于开始。")
        rows = _source_rows(original)
        chosen = [i for i, (start, end, *_) in enumerate(rows) if start < hi and end > lo]
        if not chosen or hi > rows[-1][1] or lo < rows[0][0]:
            raise ValueError("无法按时段定位原稿。请逐镜标时间，或粘贴需要修改的原句。")
        chunks = [rows[i][2:5] for i in chosen]
        window = [seconds(lo), seconds(hi)]
    if v.get("include_next_beat") and chosen[-1]+1 < len(rows):
        chosen.append(chosen[-1]+1)
        chunks.append(rows[chosen[-1]][2:5])
    return {"source": original, "chunks": chunks, "by_excerpt": bool(excerpt),
            "intervals": [[seconds(x) for x in rows[i][:2]] for i in chosen],
            "original_numbers": [i+1 for i in chosen], "total": rows[-1][1],
            "all_count": len(rows), "requested": window}


_CUT_TO_BEAT = re.compile(
    r"(?:踩拍|卡点|拍点|按拍|鼓点|音乐节拍|按节奏|按节拍)(?:进行|处)?(?:剪辑|剪切|切镜|换镜|切换|转场|剪|切)|"
    r"(?:镜头切换|剪辑|切点|转场)(?:要|需|必须|严格)?(?:踩|卡|跟随|跟着|跟|对齐|贴合|落在|落到|随)"
    r"(?:每个|音乐的?|每个重)?(?:乐句|拍点|节拍|节奏|鼓点|重拍|拍)|"
    r"\b(?:cut|edit|switch|snap)(?:s)?(?: shots?)? (?:in time with|to|on) (?:the |each )?(?:beat|downbeat|music)s?\b", re.I)


def _beat_cuts(v, plain, points, elapsed):
    """Only align explicitly requested edits. Performing *to* music alone is not a cut request."""
    intent = plain + "\n" + unquoted(v.get("beat_notes") or "")[0]
    if len(points) < 3 or not any(_positive(intent, _CUT_TO_BEAT)):
        return points, None
    tempo = number(v.get("bpm", 0), 0, 360, "bpm")
    if not tempo:
        return points, {"status": "needs_explicit_bpm"}
    origin = number(v.get("beat_offset", 0), 0, 3600, "beat_offset")
    # Work in the entire track's delivery clock. Avoid collapsed or tiny shots,
    # including at the gap between two parts or before the first beat.
    minimum = min(b-a for a, b in zip(points, points[1:]))
    for subdivision in (1, 2, 4):
        step = D(60) / (tempo*subdivision)
        if step > minimum*2:
            continue
        grid = []
        for t in points[1:-1]:
            tick = ((elapsed+t-origin)/step).to_integral_value(rounding=ROUND_HALF_UP)
            grid.append((origin+tick*step-elapsed).quantize(Q, rounding=ROUND_HALF_UP)
                        if tick >= 0 else t)
        aligned = [ZERO, *grid, points[-1]]
        if all(b-a >= minimum/2 for a, b in zip(aligned, aligned[1:])):
            snapped = sum(elapsed+t >= origin for t in grid)
            if snapped:
                return aligned, {"status": "beat_grid", "cuts": snapped, "subdivision": subdivision}
    return points, {"status": "kept_original_timing"}


def _cut_marks(custom):
    # A space before a unit belongs to that time; a space between numbers
    # still separates cuts. Use the same parser for automatic and fixed counts.
    text = re.sub(r"(?<=\d)[ \t　]+(?=秒|s)", "", custom.translate(_NUMERIC_WIDTH), flags=re.I)
    marks = [_parse_seconds(x) for x in re.split(r"[,，;；\s]+", text) if x]
    if not marks:
        raise ValueError("请提供有效切点。")
    return marks


def _schedule(timing, count, custom, *, controls=None, plain="", elapsed=ZERO):
    duration = D(str(timing["delivery_seconds"]))
    left, right = map(lambda x: D(str(x)), timing["keep_window"])
    if custom:
        points = _cut_marks(custom)
        if points[0] != 0:
            points.insert(0, ZERO)
        if points[-1] != duration:
            points.append(duration)
        if len(points) != count+1 or any(a >= b for a, b in zip(points, points[1:])):
            raise ValueError("切点须按交付秒数递增，个数须与镜头数匹配。")
    else:
        # Slightly longer orienting and landing beats rather than a rigid slideshow.
        weights = [12 if i in (0, count-1) else (9 if i % 2 else 10) for i in range(count)]
        grid = D("0.01") if duration/count >= D("0.02") else D("0.0001")
        points = [ZERO] + [(duration*sum(weights[:i])/sum(weights)).quantize(grid, rounding=ROUND_HALF_UP)
                           for i in range(1, count)] + [duration]
    alignment = None
    if controls is not None and not custom:
        points, alignment = _beat_cuts(controls, plain, points, elapsed)
    visible = [left+(right-left)*p/duration for p in points]
    generated = [ZERO, *visible[1:-1], D(timing["duration"])]
    shots = [{"number": i+1,
              "generation": list(map(seconds, generated[i:i+2])),
              "visible": list(map(seconds, visible[i:i+2])),
              "delivery": list(map(seconds, points[i:i+2]))} for i in range(count)]
    return shots, alignment


_NUM = r"(?:[0-9]+(?:\.[0-9]+)?|[零一二两三四五六七八九十百]{1,6})"


def _quantity(raw):
    if raw[0].isdigit():
        return D(raw)
    digits = "零一二三四五六七八九"
    raw = raw.replace("两", "二")
    result = value = 0
    for c in raw:
        if c in "十百":
            result += (value or 1)*(10 if c == "十" else 100)
            value = 0
        else:
            value = digits.index(c)
    return D(result+value)


_ONE_TAKE = re.compile(
    r"一镜到底|(?<![a-z0-9_])(?:single (?:continuous )?(?:take|shot)|one[- ]take)(?![a-z0-9_])", re.I)
_MUSIC_VIDEO = re.compile(
    r"音乐录像|音乐视频|编舞|随(?:着)?节拍|舞蹈卡点|卡点|舞曲|"
    r"(?<![a-z0-9_])(?:MV|music video|choreograph[a-z]*|K[- ]?pop)(?![a-z0-9_])", re.I)
_REJECTED = re.compile(
    r"(?:不要|不是|不(?:要)?(?:做|拍|用|需|是|要|采用|使用|加入|选择)|取消|而非|避免|禁止|无需|"
    r"\b(?:not|no|never|avoid|without|don't|do not)(?: (?:a|an|the|use|make|shoot)){0,2})\s*$", re.I)


def _positive(text, pattern):
    for match in pattern.finditer(text):
        before = text[max(0, match.start()-32):match.start()]
        if not _REJECTED.search(before):
            yield before, match


# Explicit form-like labels need a complete value, not a range or a
# substring of a shot number. Time units must be explicit in the label.
_LABELED_SHOTS = re.compile(
    r"(?:镜头(?:总数|数(?:量)?)|总镜数|\b(?:shot count|shots))\s*[:：=为]\s*"
    r"([0-9]+|[零一二两三四五六七八九十百]{1,6})\s*(?=[，,。；;！!\n]|\.(?:\s|$)|$)", re.I)
_LABELED_SECONDS = re.compile(
    r"(?:总秒数|(?:总?时长|片长|全长|\bduration)\s*[(（]\s*(?:秒|s|seconds?)\s*[)）])\s*[:：=为]\s*"
    rf"({_NUM})\s*(?=[，,。；;！!\n]|\.(?:\s|$)|$)", re.I)


def _count_brief(text):
    for before, _ in _positive(text, _ONE_TAKE):
        # “六个镜头，每镜一镜到底” describes each shot, not the entire film.
        if not re.search(r"(?:每(?:个)?(?:镜头?|段)|each (?:shot|segment))[^，,。;；\n]{0,10}$", before, re.I):
            return 1
    for _, match in _positive(text, _LABELED_SHOTS):
        if _quantity(match[1]) > 0:
            return int(_quantity(match[1]))
    for match in re.finditer(
            rf"(?<![\d.第\-–至到零一二两三四五六七八九十百])({_NUM})\s*"
            r"(?:个?镜头|镜(?!头|到|片|子|面|像|位)|-?\s*(?:shots?|cuts?)(?![a-z0-9_]))", text, re.I):
        before = text[max(0, match.start()-32):match.start()]
        if (_REJECTED.search(before) or re.search(
                r"(?:第|最后|倒数|前|后|下|上|每|另|开始|开头|镜头|\b(?:first|last|next|previous|shots?))\s*$",
                before, re.I)):
            continue
        value = _quantity(match[1])
        cuts = "cut" in match[0].lower()
        if value == int(value) and (value or cuts):
            return int(value)+int(cuts)
    return 0


# A cutaway has its own clock, not the runtime of the film. Match a bounded
# shot description and a return cut, never a quoted line or a time range.
_CUTAWAY = re.compile(
    r"(?:切(?:换)?[到至向]|\bcuts? (?:away )?to\b)[^，,。;；!！?？\n]{1,64}?"
    rf"(?<![\d.第至到\-–—~～])({_NUM})\s*(?:秒钟?|s(?:ec(?:ond)?s?)?\b)"
    r"(?:后)?\s*[,，。;；.]?\s*(?:再?切回|(?:then )?cuts? back\b)", re.I)


def _cutaway_times(text, total):
    matches = list(_positive(text, _CUTAWAY))
    if len(matches) != 1 or len(re.findall(r"切(?:换)?[到至向回]|\bcuts? (?:away )?(?:to|back)\b", text, re.I)) != 2:
        return ""
    middle = _quantity(matches[0][1][1])
    if middle < Q or total-middle < 2*Q:
        return ""
    start = ((total-middle)/2).quantize(Q, rounding=ROUND_HALF_UP)
    return f"{start:f},{start+middle:f}"


def _hint_duration(text):
    """Prefer explicit totals. Timecodes, cue positions and held beats are not a running time."""
    for _, match in _positive(text, _LABELED_SECONDS):
        if _quantity(match[1]) >= 1:
            return number(_quantity(match[1]), 1, 3600, "duration")
    alternatives = []
    inserts = {m.start(1) for m in _CUTAWAY.finditer(text)}
    for m in re.finditer(rf"(?<![\d.])({_NUM})\s*(?:秒|-?\s*s(?:ec(?:ond)?s?)?(?![a-z]))", text, re.I):
        prev, after = text[max(0, m.start()-26):m.start()].strip(), text[m.end():m.end()+10].strip()
        value = _quantity(m[1])
        if _REJECTED.search(prev):
            continue
        if re.search(r"(?:总长|片长|[总全]时长|全片|共计?|时长|duration|runtime|total)\s*(?:为|是|约|[:：=])?$", prev, re.I):
            return number(value, 1, 3600, "duration")
        if m.start() in inserts:
            continue
        if re.search(r"(?:[第前后每到至:：\-–—~～]|最后|先等|等|停|停留|停顿|等待|延迟|持续|只剩|倒计时|保留|静止|定格|每镜|倒数|保持|(?:\bat|\bafter|\bfor|\blast|\bfirst|\bhold|\buntil|\bper))$", prev, re.I):
            continue
        if re.match(r"(?i)(?:后|前|时|内|处|再|至|到|钟?[的地]?停|钟?[的地]?静止|[-~–—～]|later\b|into\b|remaining\b|each\b)", after):
            continue
        if value >= 1:
            alternatives.append(value)
    if len(set(alternatives)) == 1:
        return number(alternatives[0], 1, 3600, "duration")
    return ZERO


def _part_lengths(total, n):
    # For whole seconds give any remainder to the first parts; never create a one-frame tail.
    if total == int(total):
        q, r = divmod(int(total), n)
        return [D(q + int(i < r)) for i in range(n)]
    boundaries = [(total*i/n).quantize(Q, rounding=ROUND_HALF_UP) for i in range(n+1)]
    return [b-a for a, b in zip(boundaries, boundaries[1:])]


def analysis_fields(task):
    """Do not turn an explicit observations-only request into creative advice."""
    plain = task.get("plain", "")
    fields = ("observations", "limits")
    no_advice = re.search(r"(?:不要|不需要|无需|不必|别|不)(?:给出?|提[出供]?|添加|附加)?(?:任何)?(?:创意|创作|修改|改进|优化|拍摄|运镜)?建议|"
                          r"\b(?:no|without|do not (?:give|offer)) (?:any )?(?:creative |editing )?(?:suggestions?|advice|recommendations?)\b",
                          plain, re.I)
    only = re.search(r"(?<!不要)(?<!不)(?:只|仅)(?:做|需|要)?(?:分析|观察|描述)|"
                     r"\b(?:only analy[sz]e|only describe|observations? only|analysis only)\b", plain, re.I)
    advice = re.search(r"建议|改进方案|改写|优化方案|\b(?:suggest\w*|advice|recommend\w*|rewrite)\b", plain, re.I)
    return fields if no_advice or (only and not advice) else fields + ("suggestions",)


def prepare(v):
    validate_text(v)
    channel = field(v, "target_channel", "comfy", CHANNELS)
    op = field(v, "task_type", "auto", TASKS)
    lang = field(v, "output_language", "中文", ("中文", "English"))
    profile = field(v, "director_profile", "auto", PROFILES)
    ratio = field(v, "ratio", "adaptive", RATIOS)
    resolution = field(v, "resolution", "480p", ("480p", "1080p"))
    quality = field(v, "quality_mode", "check", ("check", "repair", "off"))
    split = field(v, "split_mode", "single", ("single", "segments", "story"))
    keep = field(v, "keep", "auto", ("auto", "first", "last", "both", "free"))
    brief = (v.get("prompt") or "").strip()
    plain, broken = unquoted(brief)
    warnings = ["unbalanced_quotes_review"] if broken else []
    mode, bindings, loaded = bind(v, channel, op, warnings)
    if keep == "auto":
        keep = {"first": "first", "first_last": "both", "last": "last"}.get(mode, "free")
    revision = _revision(v) if op == "revise" and split != "story" else None
    explicit = number(v.get("duration_seconds", 0), 0, 3600, "duration_seconds")
    locked = _protected(v, brief, plain, revision, warnings)
    if mode in ("first", "last", "first_last"):
        ratio = None
    elif ratio == "adaptive" and channel not in ("vibex", "web"):
        ratio = "16:9"
    if profile == "auto" and op != "analyze" and any(_positive(plain, _MUSIC_VIDEO)):
        profile = "mv"
    if split == "story":
        from .kling45_story import prepare as prepare_story
        task = dict(channel=channel, operation=op, mode=mode, language=lang, profile=profile,
                    brief=brief, plain=plain, bindings=bindings, revision=None, ratio=ratio,
                    total_chars=number(v.get("total_chars", 0), 0, 100000, "total_chars", integer=True),
                    sound_mode=v.get("sound_mode"), resolution=resolution, quality=quality, warnings=warnings,
                    locked=locked, script=[], row_locks=[], keep=keep)
        return prepare_story(v, task), loaded
    # Analysis questions describe the source, not a new video's length or shot budget.
    infer = not revision and op != "analyze"
    hints = plain.translate(_NUMERIC_WIDTH) if infer else ""
    script = _script_table(brief) if infer and not broken else []
    inferred = script[-1][1] if script else _hint_duration(hints)
    if revision and revision["total"]:
        if explicit and explicit != revision["total"]:
            raise ValueError("局改不能改变原稿总长 / Keep the script duration.")
        explicit = revision["total"]
    if explicit and inferred and explicit != inferred:
        warnings.append("duration_control_overrides_brief")
    if not explicit and not inferred and op != "analyze":
        warnings.append("assumed_10_seconds")
    total = explicit or inferred or D(10)
    if not 1 <= total <= 3600:
        raise ValueError("交付时长为 1–3600 秒。")
    count = number(v.get("prompt_count", 0), 0, 100, "prompt_count", integer=True) if split == "segments" else 1
    count = count or math.ceil(total/45)
    if total > 45*count or total < count:
        raise ValueError("单条交付为 1–45 秒；请明确选择分段并调整提示词条数（0 自动）。")
    if count > 1 and (revision or op == "analyze" or mode in {"first", "last", "first_last"}):
        raise ValueError("端点、返修与分析按单条处理；分段时请分别指定每段端点。")
    if count > 1 and (v.get("cut_times") or "").strip():
        raise ValueError("精确切点仅作用于单条，请按段分别提供。")
    shots = number(v.get("shot_count", 0), 0, 120, "shot_count", integer=True)
    inferred_shots = len(script) or _count_brief(hints)
    if inferred_shots > 120 and not shots:
        raise ValueError("单段最多 120 镜；请明确分段。")
    if shots and inferred_shots and shots != inferred_shots:
        warnings.append("shot_control_overrides_brief")
    if count > 1 and inferred_shots and not shots:
        raise ValueError("多条计划请在每段镜数中明确分配镜头，避免把全片镜数重复到每段。")
    custom = (v.get("cut_times") or "").strip()
    if script and (count != 1 or total != inferred or shots and shots != len(script) or custom):
        warnings.append("controls_override_script_timeline")
        script = []
        if custom:
            inferred_shots = 0
    if script:
        custom = ",".join(str(seconds(row[1])) for row in script[:-1])
    shots = shots or inferred_shots
    if custom and not shots:
        marks = _cut_marks(custom)
        shots = len(marks)+1-int(marks[0] == 0)-int(marks[-1] == total)
        if not 1 <= shots <= 120:
            raise ValueError("Invalid cut count.")
    # Only a single, explicitly sized three-shot plan can assign this window.
    # An authored timeline, beat grid, or editing task always takes precedence.
    if (not custom and count == 1 and shots == 3 and (explicit or inferred) and not broken
            and not revision and op not in {"analyze", "reconstruct"}
            and not any(_positive(plain+"\n"+unquoted(v.get("beat_notes") or "")[0], _CUT_TO_BEAT))):
        custom = _cutaway_times(hints, total)
    if revision and shots and revision["all_count"] is None:
        warnings.append("excerpt_preserves_unknown_shot_count")
    if revision and (custom or (shots and revision["all_count"] is not None and shots != revision["all_count"])):
        raise ValueError("局部返修保留原镜数和切点，请将镜头数设为自动。")
    if keep == "free" and mode in {"first", "last", "first_last"}:
        warnings.append("free_crop_may_discard_keyframes")
    active = number(v.get("active_part", 1) if count > 1 else 1, 1, count, "active_part", integer=True)
    chars = number(v.get("total_chars", 0), 0, 100000, "total_chars", integer=True)
    parts, elapsed = [], ZERO
    for i, length in enumerate(_part_lengths(total, count)):
        timing = clock(length, channel, keep, v.get("trim_start", -1))
        if timing["review_sync"]:
            warnings.append("both_endpoints_picture_retime_review_audio")
        n = shots or (1 if length <= 8 else min(12, max(2, round(float(length)/(4 if profile == "mv" else 6)))))
        if revision:
            n = len(revision["chunks"])
            if n > 120:
                raise ValueError("请缩小返修范围。")
        if length/n < 1:
            warnings.append("rapid_cuts_review_legibility")
        controls = None if revision or script or op == "analyze" else v
        schedule, alignment = _schedule(timing, n, custom, controls=controls, plain=plain, elapsed=elapsed)
        if alignment and alignment["status"] != "beat_grid":
            warnings.append("rhythm_"+alignment["status"])
        if revision and revision["intervals"]:
            for row, span, original_number in zip(schedule, revision["intervals"], revision["original_numbers"]):
                row["original_number"] = original_number
                row["delivery"] = span
                a, b = timing["keep_window"]
                row["visible"] = row["generation"] = [round(a+(b-a)*x/float(length), 6) for x in span]
        parts.append({"part": i+1, "offset": seconds(elapsed), "timing": timing, "shots": schedule,
                      "target_chars": chars//count+int(i < chars % count)})
        if alignment:
            parts[-1]["cut_alignment"] = alignment
        elapsed += length
    script_lines = [line for _, _, line in script]
    if script_lines and op != "analyze":
        row_locks = [[word for word in spoken_words(line) if word in locked] for line in script_lines]
    else:
        row_locks = revision["keep_lines"] if revision else []
    return dict(channel=channel, operation=op, mode=mode, language=lang, profile=profile,
                brief=brief, plain=plain, bindings=bindings, parts=parts, revision=revision,
                total=seconds(total), active=active, total_chars=chars, ratio=ratio, sound_mode=v.get("sound_mode"),
                resolution=resolution, quality=quality, warnings=list(dict.fromkeys(warnings)),
                locked=locked, script=script_lines, row_locks=row_locks), loaded
