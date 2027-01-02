"""Shape checks, native reference rendering, non-destructive edits and segment selection."""
from __future__ import annotations

import json
import re

from .kling45_contract import (SENSITIVE, _SPEECH, _parse_seconds, _quotes, analysis_fields, encode, line_stamp, number,
                               spoken_words, unquoted)
from .provider_transport import strip_inline_reasoning
from .kling45_continuity import audit, brief_conflicts

_TAG = re.compile(r"(?i)@(?:image|video|audio|图片?|视频|音频|picture)[_ -]*\d*|(?<!\w)<(?:image|audio|video)\d+>")
_FOREIGN = re.compile(r"(?i)(?:^|\n)\s*(?:global_prompt|local_prompts?|overall_soundscape|"
                      r"integrated_multimodal_description|non_diegetic_music|reasoning_content|"
                      r"提示词(?:如下)?|思考过程|analysis|assistant|最终答案)\s*[:：]|<\|(?:im_|channel|assistant)|</?think\b")
_CUT = re.compile(r"(?i)硬切|跳切|切换[至到]|切[到至]|反打镜头|切入特写|\b(?:cut to|jump cut|hard cut|cutaway to)\b")
_NO_CUT = re.compile(
    r"(?:(?:焦点|对焦点|视线|注意力)(?:平滑|缓慢|逐渐|迅速|从[^，,。；;!?\n]{1,18})?|"
    r"(?:不|无|未|没有|避免|杜绝|禁止|不要|不能|无需|不可|不许|别)(?:使用|出现|任何|再|做){0,2})\s*$"
    r"|\b(?:no|not|never|without|avoid|don't)(?: using| any| a| an){0,2}\s*$", re.I)
_POSITION = re.compile(r"(?i)^\s*(?:(?:shot|镜头?)\s*#?\s*\d+|第\s*\d+\s*镜头?)\s*[:：.、]?\s*")
_GROUP = re.compile(r"(?i)(?:(?:第|镜头|shots?)\s*\d+\s*(?:[-～~–—]|到|至)\s*\d+\s*(?:镜|shots?)?|(?:\d+个(?:镜头|快切)))")


class InvalidDraft(ValueError):
    """A repairable response problem. Transport and sensitive-content failures never use this type."""


def safe_text(text):
    if not isinstance(text, str) or len(text) > 160000 or SENSITIVE.search(text):
        raise ValueError("输出包含疑似凭据、媒体编码或异常数据，未保存、未重发。")
    return text


def _unique(items):
    if len(dict(items)) != len(items):
        raise InvalidDraft("Duplicate JSON field")
    return dict(items)


def _restore_speech(task, text):
    """Restore the user's quote marks after an explicit reporting verb, never infer dialogue."""
    if not text or not task["locked"] or task["revision"]:
        return text
    brief = task["brief"]
    spoken = set(spoken_words(brief)).intersection(task["locked"])
    if not spoken:
        return text
    for a, b in _quotes(brief):
        if b is None:
            break
        word = brief[a+1:b-1]
        if word not in spoken or text.count(word) != 1 or brief.count(word) != 1:
            continue
        pos = text.index(word)
        end = pos + len(word)
        if (pos and end < len(text) and text[pos-1] != brief[a]
                and any(i == pos-1 and j == end+1 for i, j in _quotes(text))):
            text = text[:pos-1] + brief[a:b] + text[end+1:]
            continue
        if not _SPEECH.search(text[max(0, pos-40):pos]) or not re.match(r"[\s，,。；;？！.!?…]|$", text[end:]):
            continue
        masked, broken = unquoted(text)
        if not broken and masked[pos:end] == word:
            text = text[:pos] + brief[a:b] + text[end:]
    return text


_SINGLE_LINE = re.compile(
    r"(?P<who>[\u3400-\u9fff]{1,6}?|[A-Z][a-z]{1,20})\s*"
    r"(?P<verb>(?:轻声|低声|小声|大声|微笑着|轻轻|缓缓)?(?:说(?:道)?|问(?:道)?|低语|喊(?:道)?|回答)|"
    r"says|asks|whispers|replies|shouts)\s*[:：,，]?\s*")


# A name at the beginning of a sentence is not enough: an intervening
# clause can introduce a different speaker. Only bridge a simple solo pose,
# optional wind movement and a visible speech cue, never arbitrary prose.
_SPEECH_BRIDGE = re.compile(
    r"(?:独自|一人)?(?:低头|抬头|转身|[站立坐靠蹲](?:着|立)?(?:[在于]"
    r"(?:空荡荡?的|空旷的|安静的)?(?:站台|月台|车站|街道|路口|窗|门|房间|海|桥|走廊|"
    r"舞台|镜头|桌|椅子|长椅|沙发|台阶|阳台|屋顶|岸|树|雨|风|雪|灯光)(?:前|边|上|下|中|里)?)?)"
    r"[，,；;]\s*(?:(?:微|轻|晚|寒|冷|海)?风(?:轻轻)?(?:吹起|掀起|吹动|拂过)"
    r"(?:[她他]的?)?(?:衣角|发丝|头发|长发)(?:[和与、](?:衣角|发丝|头发|长发))?[，,；;]\s*)?"
    r"(?:[她他]的?)?(?:嘴唇|双唇|嘴角|唇瓣|唇部)"
    r"(?:微微|轻轻|微|轻|缓缓)?(?:动|张|启|颤动|开合)[，,]?")


def complete_empty_dialogue(task, rows):
    """Fill an empty speech slot from the same complete timed script only.

    A generated action ending at a reporting verb is not permission to
    invent a line, move one, replace different words or pick a new speaker.
    """
    if (not task["script"] or len(task["script"]) != len(rows) or task["revision"]
            or task.get("sound_mode") == "silent" or not any(task["row_locks"])):
        return []
    existing = "\n".join(_join(r, True) for r in rows)
    completed = []
    for index, (source, locks, row) in enumerate(zip(task["script"], task["row_locks"], rows), 1):
        if len(locks) != 1 or locks[0] in existing or task["brief"].count(locks[0]) != 1:
            continue
        quotes = list(_quotes(source))
        if len(quotes) != 1:
            continue
        start, stop = quotes[0]
        if stop is None or source[start+1:stop-1] != locks[0] or source[stop:].strip() not in ("","。",".","!","！","?","？"):
            continue
        actor = _SINGLE_LINE.fullmatch(source[:start])
        action = row["action"].rstrip("，,：:。 .")
        if not actor or list(_quotes(_join(row, True))) or row["sound"].strip():
            continue
        who, verb = actor["who"], actor["verb"]
        if not action.endswith(verb):
            continue
        lead = action[:-len(verb)].rstrip()
        named = re.search(r"(?:^|[，。；,;.!?！？\s])" + re.escape(who) + r"$", lead)
        if not named:
            mark = re.match(r"(?:(?:[大小]?[远全中近]景|特写|半身镜头)[，,]\s*)?" + re.escape(who), lead)
            if not mark or lead.count(who) != 1 or not _SPEECH_BRIDGE.fullmatch(lead[mark.end():]):
                continue
        row["action"] = action + source[actor.end("verb"):]
        completed.append(index)
    return completed


def _dedup_spoken_sound(task, action, sound):
    """Omit only a second standalone rendering of a line already in the same action."""
    if (not sound or not task["locked"] or task["revision"]
            or re.search(r"重复|两次|两遍|多次|再说|回声|repeat|twice|echo", task["plain"], re.I)):
        return sound
    words = spoken_words(task["brief"])
    if not words:
        return sound
    # A single audio field can contain several distinct cues. Split only
    # outside quotes; preserve all adjacent non-duplicated ambience.
    masked, broken = unquoted(sound)
    if not broken:
        clauses = []
        start = 0
        for match in re.finditer(r"[。！？；;，,!?]|\.(?=\s|$)|\Z", masked):
            fragment = sound[start:match.start()].strip()
            start = match.end()
            if fragment:
                clauses.append((fragment, match[0]))
        if len(clauses) > 1:
            kept = []
            for fragment, suffix in clauses:
                if _is_voice_echo(words, task, action, fragment):
                    continue
                kept.append((fragment, suffix))
            if len(kept) != len(clauses):
                sep = " " if task["language"] == "English" else ""
                return sep.join(t+p for t, p in kept).rstrip(",，;；")
    return "" if _is_voice_echo(words, task, action, sound) else sound


def _is_voice_echo(words, task, action, sound):
    for word in words:
        if (word not in task["locked"] or word not in action or word not in sound
                or task["brief"].count(word) != 1 or sound.count(word) != 1):
            continue
        a, b = sound.split(word)
        # Do not strip words embedded in a longer line, timing cues, another
        # speaker's reply, or separate sound design. Keep ambiguous cases.
        if (len(a) <= 35 and re.fullmatch(r"[\s。.!！?？…’'”」』]*", b)
                and (not a.strip() or re.fullmatch(r"[\s‘'“「『]*", a)
                     or re.fullmatch(r"[^，。！？、；,;.!?\n]{0,30}(?:说|喊|问|道|声|音|话|词|says?|asks?|shouts?)"
                                     r"[\s‘'“「『:：]*", a, re.I))
                and not re.search(r"伴|同时|音乐|响起|脚步|音效|(?:with|music|footsteps)\b", a, re.I)):
            return True
    return False


def _strip_writer_heading(value):
    """The host owns shot labels and timestamps. Don't turn multiple shots into one."""
    if not value:
        return value
    marks = [line_stamp(line) for line in value.splitlines()]
    if any(marks[1:]):
        raise InvalidDraft("一个镜头里包含多段时间码。请让写词模型逐镜返回正文。")
    stamp = marks[0]
    if stamp:
        value = value[stamp.end():].lstrip(" \t]】)）:：、,.，")
    return _POSITION.sub("", value).strip()


# Some small writers copy a batch handoff as an editing note. Strip only a
# generic trailing production cue after a real action, never a named move.
_HANDOFF_NOTE = re.compile(r"[，,；;](?:(?:做|做好|作好)准备|准备|蓄力|以便|惯性|顺势)?"
                           r"(?:进入|衔接|带向|延续至|接上|过渡到|引出|迎接)"
                           r"下一(?:组|段|个)(?:的)?(?:高难度)?(?:组合)?动作[。！.!]?$")


def parse_draft(raw, task, expected, *, keyed=None):
    """Accept JSON, a list, or a plain one-shot answer from a non-schema writer."""
    text = strip_inline_reasoning(safe_text(raw)).strip().lstrip("\ufeff")
    if text.startswith(chr(96)*3) and text.endswith(chr(96)*3):
        text = re.sub(r"^(?:json|text|markdown)\s*\n", "", text[3:-3].strip(), flags=re.I)
    if not text or _FOREIGN.search(text):
        raise InvalidDraft("请只输出最终正文，不带思考或其他模型的字段。")
    analyst = task["operation"] == "analyze"
    try:
        obj = json.loads(text, object_pairs_hook=_unique)
    except (json.JSONDecodeError, RecursionError) as exc:
        if (expected == 1 and not analyst and chr(96)*3 not in text
                and (not text.startswith(("{", "[")) or line_stamp(text))):
            obj = [{"text": text}]
        else:
            raise InvalidDraft("写词模型未返回完整 JSON。请检查输出 Token 或启用一次修正。") from exc
    if analyst:
        keys = analysis_fields(task)
        if not isinstance(obj, dict) or not all(isinstance(obj.get(k), str) and obj[k].strip() for k in keys):
            raise InvalidDraft("Analysis requires: "+", ".join(keys))
        result = {k: safe_text(obj[k].strip()) for k in keys}
        result.setdefault("suggestions", "")  # Preserve the established analysis report schema.
        return [result]
    if keyed and isinstance(obj, dict) and "shots" not in obj:
        if set(obj) != set(keyed):
            raise InvalidDraft("长分镜镜号缺失或重复，请检查本批次镜号。")
        obj = [obj[key] for key in keyed]
    if isinstance(obj, dict):
        obj = obj.get("shots", [obj] if expected == 1 else None)
    if not isinstance(obj, list) or len(obj) != expected:
        actual = len(obj) if isinstance(obj, list) else 0
        raise InvalidDraft(f"镜头不完整：需要 {expected} 个独立镜头，实际 {actual}。不能用一行代替多个镜头。")
    rows = []
    for shot in obj:
        if isinstance(shot, str):
            shot = {"text": shot}
        if not isinstance(shot, dict):
            raise InvalidDraft("Each shot must be an object.")
        camera = shot.get("camera", "")
        action = shot.get("action") or shot.get("text") or shot.get("prompt")
        sound = shot.get("sound", "")
        if not all(isinstance(x, str) for x in (camera, action, sound)) or not action.strip():
            raise InvalidDraft("Each shot requires an independent action.")
        values = []
        for value in (camera, action, sound):
            value = safe_text(value.strip())
            if _FOREIGN.search(value) or chr(96)*3 in value or _GROUP.search(unquoted(value)[0]):
                raise InvalidDraft("Shot summary, markup or reasoning found in a shot.")
            # Revisions verify each echoed time against the actual source before splicing.
            values.append(value if task["revision"] and line_stamp(value) else _strip_writer_heading(value))
        camera, action, sound = values
        if not action or action in ("...", "…", "同上", "略", "N/A"):
            raise InvalidDraft("Missing action. Do not use a placeholder.")
        if task["revision"] and (camera or sound):
            raise InvalidDraft("Return only the replacement text for each selected excerpt.")
        if (keyed and not task["script"] and not task["locked"] and not task["row_locks"]
                and "下一" not in task["plain"] and not task["revision"]):
            marker = _HANDOFF_NOTE.search(action)
            if marker and marker.start() >= 6 and not unquoted(action)[1]:
                action = action[:marker.start()].rstrip() + "。"
        action = _restore_speech(task, action)
        sound = _restore_speech(task, sound)
        rows.append(dict(camera=camera, action=action, sound=_dedup_spoken_sound(task, action, sound)))
    return rows


def _roles_header(task):
    zh = task["language"] == "中文"
    labels = []
    for b in task["bindings"]:
        if not b["downstream"] or not b["ref"]:
            continue
        ref, role = b["ref"], b["role"]
        if b["input_role"] == "first_frame":
            labels.append((f"从 {ref} 的构图与动势开始" if zh else f"Continue from the framing and motion in {ref}"))
        elif b["input_role"] == "last_frame":
            labels.append((f"自然抵达 {ref} 的末态" if zh else f"Arrive naturally at the end state of {ref}"))
        else:
            role = role or ("仅供外观参考，不指定时间端点" if zh else "visual reference only, not a timed frame")
            labels.append(f"{ref} {role}")
    if not labels:
        return ""
    return ("；" if zh else "; ").join(labels).rstrip("。.;；") + ("。" if zh else ".")


def check_refs(prompt, task, *, require_all=True):
    if task["operation"] == "analyze":
        return
    allowed = {b["ref"] for b in task["bindings"] if b["ref"]}
    masked, broken = unquoted(prompt)
    scan = prompt if broken else masked
    tags = list(_TAG.finditer(scan))
    for tag in tags:
        if (tag[0] not in allowed or (tag.start() and re.match(r"[a-z0-9_]", scan[tag.start()-1], re.I | re.ASCII))
                or (tag.end() < len(scan) and re.match(r"[a-z0-9_]", scan[tag.end()], re.I | re.ASCII))):
            raise InvalidDraft("检测到未绑定、跨入口或格式错误的媒体编号，请核对已连接的参考图。")
    if task["channel"] == "comfy" and re.search(r"(?i)@(?:image|video)\d*", prompt) and (
            len(re.findall(r"(?i)@(?:image|video)\d*", prompt)) != len(tags)):
        raise InvalidDraft("原生下游可能把台词内的 @Image 当成素材，请检查原句。")
    if task["channel"] == "zzai":
        nums = re.findall(r"(?i)(?<![A-Za-z0-9_@])(?:图|Image )(\d+)", scan)
        aliases = {int(b["index"]) for b in task["bindings"] if b["ref"]}
        if any(n.startswith("0") or int(n) not in aliases for n in nums):
            raise InvalidDraft("真真图号越界或含前导零。")
        present = {int(n) for n in nums}
        missing = present != aliases
    else:
        if task["mode"] == "reference" and re.search(r"(?<![@\w])(?:图|Image )\d+", scan, re.I):
            raise InvalidDraft("该入口需要 @image_1 格式，不要混用真真图号。")
        missing = {t[0] for t in tags} != allowed
    if require_all and task["mode"] == "reference" and missing:
        raise InvalidDraft("多参正文需要逐张明确图片用途。")


def _join(row, zh):
    if not row["camera"] and not row["sound"]:
        return row["action"]
    s = ""
    for key in ("camera", "action", "sound"):
        value = row[key].strip()
        if not value:
            continue
        if s:
            if s[-1] not in "，。！？：；,.?!:;」”’":
                s += ("，" if key == "action" else "。") if zh else "."
            if not zh:
                s += " "
        s += value
    if s and s[-1] not in "。！？.?!」”’":
        s += "。" if zh else "."
    return s


def _stamp(shot, zh):
    a, b = shot["generation"]
    n = shot["number"]
    return f"镜头{n:02d}（{a}–{b}秒）：" if zh else f"Shot {n:02d} ({a}–{b}s): "


def _continuity_pins(task, text):
    """Conservative lexical review, not a claim about the images or actor identity."""
    if task["language"] != "中文" or task["revision"] or len(task["plain"]) > 2400:
        return []
    result = []
    cleaned = unquoted(text)[0]
    for clause in re.split(r"[，,。；;\n]", task["plain"]):
        if re.search(r"不(?:用|要|需|必|许|再)|避免|禁止|别|删|去掉|而非|改为|改成", clause):
            continue
        for match in re.finditer(
                r"[左右][手脚]|(?:门|窗|桌|台|墙|床|椅|车|桥|屋|树|柜|水|屏幕|山|路|镜头)[内外前后上下旁边]|向[左右]", clause):
            word = match[0]
            # In 出桥后 / 上车前 the noun is part of a verb phrase. Do not
            # ask a repair pass to invent a position or rewrite a camera move.
            if word.endswith(("前", "后")):
                tail = clause[match.end():]
                if (re.search(r"(?:[出进上下过]桥|[上下乘坐]车|[开关推拉进出]门|[开关]窗)[前后]$",
                              clause[max(0, match.start()-1):match.end()])
                        and not re.match(r"[方面侧边排座轮盖]", tail)):
                    continue
                if word.startswith("镜头") and re.match(r"[推拉移退进]", tail):
                    continue
            # A paraphrase can be correct. Only flag for review or an expressly enabled repair.
            if word not in cleaned and word not in result:
                result.append(word)
    return result[:8]


def _restore_spoken_edge(edit, index, value):
    """Splice a standalone, locked utterance at its original edge only.

    A model returning just the new visual action is usable when the old line
    starts or ends in an unambiguous dialogue clause. A conflicting new line,
    mid-action quotation or a moved speech cue needs review instead.
    """
    old = edit["chunks"][index][2]
    words = spoken_words(old)
    if len(words) != 1 or words[0] not in edit["keep_lines"][index] or words[0] in value:
        return value
    if (not value.strip() or "\n" in value or "\r" in value or line_stamp(value) or list(_quotes(value))
            or re.search(r"说|喊|问道|回答|台词|旁白|开口|念道|对白|对话|\b(?:says?|asks?|replies|tells?|speaks?|shouts?)\b",
                         value, re.I)):
        return value
    spans = list(_quotes(old))
    if len(spans) != 1 or spans[0][1] is None:
        return value
    start, stop = spans[0]
    left, right = old[:start], old[stop:]
    punct = "，,。.!！?？;；"
    boundary = max((left.rfind(c) for c in punct), default=-1)
    speaker = left[boundary+1:].strip()
    if not speaker or len(speaker) > 24:
        return value
    # Never restore an action disguised as a speaker prefix.
    if re.search(r"同时|一边|转身|伸手|拿起|接过|抬起|\bwhile\b", speaker, re.I):
        return value
    if boundary == -1 and right and right[0] in punct:
        body = right.lstrip(punct+" \t")
        if body:
            return old[:len(old)-len(body)]+value.lstrip("，, ")
    if boundary > 0 and not right.strip(punct+" \t") and left[:boundary].strip():
        return value.rstrip(punct+" \t")+old[boundary:]
    return value


def _motion_echo(task, prior, first):
    """A dense MV handoff is a state to continue, not a line to perform twice."""
    if not prior or task["profile"] != "mv" or re.search(
            r"重复|反复|循环|重放|回放|再做|再跳|\b(?:repeat\w*|loop\w*|replay\w*)\b", task["plain"], re.I):
        return False
    tail = unquoted(prior.rstrip().rsplit("\n", 1)[-1])[0].strip(" \t，,。；;.!！?？")
    if not tail:
        return False
    split = r"[，,。；;.!！?？]"
    phrase = re.split(split, tail)[-1].strip()
    if len(phrase) < 12 or phrase in task["brief"] or any(s in phrase for s in task["locked"]):
        return False
    if not re.search(r"摆动|甩动|转身|旋转|弹起|踢出|迈出|跃起|挥动|蹬地|踏出|滑行|冲刺|腾空|"
                     r"\b(?:swings?|spins?|leaps?|kicks?|springs?|slides?|jumps?|strides?)\b", phrase, re.I):
        return False
    return any(s.strip() == phrase for s in re.split(split, unquoted(first)[0]))


def issues_for(task, part, rows, *, final=False, prior="", start=0):
    if task["operation"] == "analyze":
        return []
    issues = []
    text = "\n".join(_join(x, task["language"] == "中文") for x in rows)
    check_refs(text, task, require_all=False)
    if len(part["shots"]) == 1 and not task["revision"]:
        plain = unquoted(text)[0]
        if any(not _NO_CUT.search(plain[max(0, m.start()-32):m.start()]) for m in _CUT.finditer(plain)):
            issues.append("one_take_contains_cuts")
    if not task["revision"] and len(part["shots"]) >= 12:
        seen = set(prior.splitlines())
        for row in rows:
            shot = _join(row, task["language"] == "中文")
            if shot in seen:
                issues.append("duplicate_shot")
                break
            seen.add(shot)
    if prior and not task["revision"] and len(part["shots"]) < 12:
        last_line = prior.rstrip().splitlines()[-1]
        if _join(rows[0], task["language"] == "中文") == last_line:
            issues.append("repeated_handoff_review")
    if len({x["action"].strip() for x in rows}) < len(rows) and not task["revision"]:
        issues.append("repeated_action")
    if task["quality"] != "off" and not task["revision"]:
        issues.extend(brief_conflicts(task, text))
        if len(part["shots"]) >= 12 and not task["script"]:
            # A camera change cannot hide a verbatim replay of an earlier action.
            if (any(len(row["action"]) >= 16 and row["action"] in prior for row in rows)
                    or _motion_echo(task, prior, rows[0]["action"])):
                issues.append("replayed_action_review")
            if len(task["brief"]) >= 36 and task["brief"] in text:
                issues.append("brief_echo_review")
        # Quoted dialogue and protected signage may intentionally use a different language.
        body = unquoted(text)[0]
        for word in task["locked"]:
            body = body.replace(word, " ")
        cjk = len(re.findall(r"[\u3400-\u9fff]", body))
        latin = len(re.findall(r"[A-Za-z]", body))
        if ((task["language"] == "中文" and cjk < 3 and latin >= 18)
                or (task["language"] == "English" and cjk >= 4 and cjk*3 > latin)):
            issues.append("wrong_output_language")
    if task["row_locks"]:
        for n, row in enumerate(rows, start):
            content = _join(row, task["language"] == "中文")
            if task["revision"]:
                content = _restore_spoken_edge(task["revision"], n, content)
            if any(word not in content for word in task["row_locks"][n]):
                issues.append("missing_locked_text")
                break
    if (final and not task["revision"] and "missing_locked_text" not in issues
            and any(word not in prior+text for word in task["locked"])):
        issues.append("missing_locked_text")
    if final and not prior and not task["revision"] and task["quality"] != "off":
        joined = prior+text
        if _continuity_pins(task, joined):
            issues.append("spatial_cue_review")
        if not re.search(r"重复|两次|两遍|多次|再说|回声|repeat|twice|echo", task["plain"], re.I) and any(
                word in task["locked"] and len(word.strip()) >= 2 and joined.count(word) > task["brief"].count(word)
                for word in spoken_words(task["brief"])):
            issues.append("repeated_dialogue_review")
    if task["revision"] and not start and len(rows) == len(task["revision"]["chunks"]) and not issues:
        # Validate the actual post-splice edit before consuming the one opt-in repair.
        trial = {"warnings": []}
        _render_revision({}, task, [x["action"] for x in rows], trial)
        if "revision_unchanged" in trial["warnings"]:
            issues.append("revision_unchanged")
    return issues


def _trim_neighbour_echo(original, a, b, value):
    """Discard an echoed neighbour, not an arbitrary repeated word in the selected excerpt."""
    left, right, old = original[:a], original[b:], original[a:b]
    ends = "。！？.!?；;"
    punct = ends + "，,"
    if left and value.startswith(left):
        value = value[len(left):]
    elif left.rstrip().endswith(tuple(ends)):
        sentence = re.split(r"[。！？.!?；;\n]", left.rstrip().rstrip(ends))[-1].strip()
        if (len(sentence) >= 4 and not old.startswith(sentence) and value.startswith(sentence)
                and value[len(sentence):len(sentence)+1] in punct):
            value = value[len(sentence)+1:].lstrip()
    if right and value.endswith(right):
        value = value[:-len(right)]
    elif right and old.rstrip().endswith(tuple(ends)):
        sentence = re.split(r"[。！？.!?；;\n]", right.strip())[0].strip()
        bare = value.rstrip().rstrip(punct)
        if (len(sentence) >= 4 and bare.endswith(sentence) and len(bare) > len(sentence)
                and bare[-len(sentence)-1] in punct):
            value = bare[:-len(sentence)]
    if old.rstrip().endswith(tuple(ends)) and value.rstrip().endswith(("，", ",")):
        value = value.rstrip()[:-1]+old.rstrip()[-1]
    return value


def _render_revision(v, task, strings, report):
    edit = task["revision"]
    original = edit["source"]
    chunks = edit["chunks"]
    if len(strings) != len(chunks):
        raise InvalidDraft("Incomplete edit")
    # Smaller models sometimes return the entire timeline inside a replacement.
    # Recover exactly one matching line, or decline rather than duplicate neighbours.
    for i, ((a, b, _), value) in enumerate(zip(chunks, strings)):
        if edit["intervals"]:
            intervals = []
            for line in value.splitlines():
                m = line_stamp(line)
                if m:
                    win = [float(_parse_seconds(x)) for x in m.groups()]
                    body = re.sub(r"^[\s\]】)）:：、,.，]*(?:(?:镜头|镜|shot)\s*[\d一二三四五六七八九十]+[：:,，、. ]*)?",
                                  "", line[m.end():], flags=re.I)
                    intervals.append((win, body))
            if intervals:
                matches = [body for win, body in intervals if win == edit["intervals"][i] and body.strip()]
                if len(matches) != 1:
                    raise InvalidDraft("返修正文包含不匹配的时间轴，未改动原稿。")
                value = matches[0].strip()
                report["warnings"].append("extracted_target_only_from_edit")
            if "\n" in value.strip() or "\r" in value.strip():
                raise InvalidDraft("返修仅应返回所选镜的替换内容。")
        if not edit["intervals"] or edit.get("by_excerpt") and not i:
            trimmed = _trim_neighbour_echo(original, a, b, value)
            if value != trimmed:
                report["warnings"].append("extracted_target_only_from_edit")
                value = trimmed
        if not value.strip():
            raise InvalidDraft("返修没有可用的替换内容。")
        restored = _restore_spoken_edge(edit, i, value)
        if restored != value:
            value = restored
            report["warnings"].append("restored_original_dialogue_at_same_edge")
        if any(word not in value for word in edit["keep_lines"][i]):
            raise InvalidDraft("返修丢失原台词或锁定文字。若要改台词，请在要求中明确说明。")
        strings[i] = value
    result = original
    for (a, b, _), text in reversed(list(zip(chunks, strings))):
        result = result[:a]+text+result[b:]
    report["revision"] = {"requested": edit.get("requested"), "scope": edit["intervals"],
                          "original_shots": edit.get("original_numbers", []),
                          "changed_spans": [{"start": a, "end": b, "replacement_chars": len(new)}
                                            for (a, b, old), new in zip(chunks, strings) if old != new],
                          "protected_text": "preserved_by_splice"}
    if not report["revision"]["changed_spans"]:
        report["warnings"].append("revision_unchanged")
    if any(word not in result for word in task["locked"]):
        raise InvalidDraft("返修未保留全部锁定原文。")
    return "\n".join(strings) if v.get("revision_output") == "changes" else result


def _limits(prompt, task):
    if task["channel"] not in ("zzai", "api"):
        return
    ascii_count = sum(x.isascii() for x in prompt)
    if ascii_count*22000+(len(prompt)-ascii_count)*52000 > 52000*22000:
        raise ValueError("该入口正文预估超过长度限制；请降低总目标字数或分段，不会截断正文。")


_TIME_CLAIM = re.compile(r"(?i)(?:\d+(?:\.\d+)?\s*(?:秒|秒钟|s(?:ec(?:ond)?s?)?(?![a-z])|毫秒)|(?<!\d)\d{1,2}:\d{2}(?!\d))")


_UNVERIFIED_SPEED = re.compile(
    r"(?:瞬间|瞬时|立即|即刻|骤然|突然|逐渐|缓慢|快速)(?:地)?(?=切换|转变|转为|变为|变成|变化|转换|变[暗亮])|"
    r"\b(?:instantly|instantaneously|immediately|suddenly|abruptly|gradually|quickly|slowly)\s+"
    r"(?=(?:change|switch|turn|shift|become|transition)(?:s|d|es|ed)?\b)", re.I)
_TRANSITION_CLAIM = re.compile(
    r"(?:固定|相同|均匀|规律)的?(?:时间)?间隔|等间隔(?:切换|变换|变化)|硬切|跳切|交叉淡化|(?:瞬间|瞬时|突然|骤然)跳变|"
    r"(?:没有|无|未使用|采用|通过|呈现|发生)(?:任何|明显的?)?(?:渐变|淡入|淡出|叠化|过渡)|"
    r"\b(?:hard cuts?|jump cuts?|cross[- ]?fades?|(?:fixed|regular|equal) (?:time )?intervals?|"
    r"no (?:fade|transition)|fades? (?:in|out))\b", re.I)
_UNCERTAIN = re.compile(r"无法|不能|未确认|不确定|看不出|不足以|可能|未必|"
                        r"\b(?:cannot|can.t|unclear|not (?:known|verified)|might|could|possibly)\b", re.I)


def _sampled_analysis(row, report, zh):
    """Keep speculative model timing apart from measured, sparse clip evidence."""
    result = dict(row)
    unverified = {}
    for key in ("observations", "limits"):
        if key == "limits" and re.fullmatch(
            r"(?:(?:无|没有|未发现|不存在)(?:明显的?)?(?:局限性?|盲区|限制)?|"
            r"none|n/?a|no (?:known )?(?:limitations?|blind spots?))[。.!！\s]*", row[key].strip(), re.I
        ):
            unverified[key] = row[key]
            result[key] = "采样间隔内的变化未确认。" if zh else "Changes between samples are not verified."
            continue
        sentences = re.split(r"(?<=[。？！!?；;\n])|(?<=\.)\s+", row[key])
        verified = []
        for sentence in sentences:
            if _TIME_CLAIM.search(sentence):
                continue
            if key == "observations" and not _UNCERTAIN.search(sentence):
                if _TRANSITION_CLAIM.search(sentence):
                    continue
                # The order may be directly visible, but the speed of a
                # change between two sampled views is not.
                sentence = _UNVERIFIED_SPEED.sub("", sentence)
            verified.append(sentence)
        if verified == sentences:
            continue
        unverified[key] = row[key]
        clean = ("" if zh else " ").join(s.strip() for s in verified).strip()
        if not clean:
            if key == "observations":
                clean = "见上方抽帧记录。" if zh else "See the measured samples above."
            else:
                clean = "采样间隔内的变化未确认。" if zh else "Changes between samples are not verified."
        result[key] = clean
    if unverified:
        report["unverified_model_timing"] = unverified
        report["warnings"].append("model_timing_separated_from_measurements")
    return result


def _observation_header(sample, zh):
    times = sample["samples"]
    source = sample["time_source"]
    pairs = sample["possible_cut_intervals"]
    gap = sample["largest_gap"]
    head = (f"抽帧依据（片段内 {source}）：{len(times)} 帧，首尾采样 {times[0]}–{times[-1]} 秒，最大采样间隔 {gap} 秒。"
            if zh else f"Sample evidence (clip-relative {source}): {len(times)} frames, sampled {times[0]}–{times[-1]}s, "
            f"largest gap {gap}s.")
    if pairs:
        marks = ", ".join(f"({a}, {b}]" for a, b in pairs)
        head += (" 画面差异较大的相邻采样区间（秒）：" if zh else " Larger changes between samples (s): ") + marks
    anchors = sample.get("sample_time_mean_rgb")
    if anchors:
        head += ("\n抽帧平均 RGB（不是物体颜色）：" if zh else "\nSample mean RGB (not object colors): ")
        head += "; ".join(f"{t}s ({r}, {g}, {b})" for t, r, g, b in anchors)
    return head + ("\n未逐帧核对，不据此确认剪点、过渡方式或原声。" if zh else
                   "\nNot continuous coverage: no verified cut times, transitions or original sound.")


def outputs(v, task, drafts, report):
    zh = task["language"] == "中文"
    segments = []
    for part, rows in zip(task["parts"], drafts):
        settings = {"target_channel": task["channel"], "mode": task["mode"], **part["timing"],
                    "resolution": task["resolution"], "part": part["part"], "offset": part["offset"],
                    "audio_policy": report["sound"]["mode"]}
        if task["ratio"]:
            settings["aspect_ratio"] = task["ratio"]
        if task["channel"] == "api":
            settings["prompt_mode"] = "director"
        if task["channel"] == "zzai":
            if task["mode"] != "text":
                settings["generation_type"] = "reference" if task["mode"] == "reference" else "frame"
            settings["seconds"] = str(settings["duration"])
        if task["operation"] == "analyze":
            labels = ("观察", "盲区", "建议") if zh else ("Observed", "Limits", "Suggestions")
            view = _sampled_analysis(rows[0], report, zh) if report.get("video_samples") else rows[0]
            prompt = "\n".join(f"{k}: {x}" for k, x in zip(labels, view.values()) if x)
            data = []
            settings["mode"] = "analysis_only"
            report["analysis"] = view
            if report.get("video_samples"):
                prompt = _observation_header(report["video_samples"], zh) + "\n" + prompt
                report["warnings"].append("sampled_intervals_not_exact_cut_times")
        else:
            if len(rows) != len(part["shots"]):
                raise InvalidDraft("Missing shots, no incomplete plan returned.")
            data = [{**shot, **row} for shot, row in zip(part["shots"], rows)]
            strings = [_join(row, zh) for row in rows]
            if task["revision"]:
                prompt = _render_revision(v, task, strings, report)
                for entry, corrected in zip(data, strings):
                    entry["action"] = corrected
                settings["shot_count"] = task["revision"]["all_count"]
            else:
                header = _roles_header(task)
                sections = [header] if header else []
                if len(rows) == 1:
                    start, end = settings["keep_window"]
                    if (start, end) != (0, settings["duration"]):
                        anchor = (f"一镜到底，主要动作发生在第{start}至{end}秒，前后动作自然衔接。"
                                  if zh else f"Continuous shot. The main action occurs at {start}–{end}s with continuous motion around it.")
                        sections.append(anchor)
                    sections.append(strings[0])
                else:
                    sections.extend(_stamp(s, zh)+value for s, value in zip(part["shots"], strings))
                prompt = "\n".join(sections)
                settings["shot_count"] = len(rows)
                if len(set(strings)) < len(rows):
                    if len(rows) >= 12 and report["generation_calls"]:
                        raise InvalidDraft("长分镜存在重复镜头，未作为完整稿输出。请补充分段动作。")
                    report["warnings"].append("repeated_shot_review")
            check_refs(prompt, task, require_all=not (task["revision"] and v.get("revision_output") == "changes"))
            _limits(prompt, task)
        settings["output_kind"] = ("analysis" if task["operation"] == "analyze" else "excerpt"
                                   if task["revision"] and v.get("revision_output") == "changes" else "prompt")
        settings["prompt_only"] = True
        segments.append({"part": part["part"], "settings": settings, "shots": data, "prompt": prompt,
                         "target_chars": part["target_chars"], "actual_chars": len(prompt)})
    if len(segments) != len(task["parts"]):
        raise InvalidDraft("Incomplete segment plan")
    audit(task, segments, report)
    joined = "\n".join(s["prompt"] for s in segments)
    if not task["revision"] and task["operation"] != "analyze" and any(x not in joined for x in task["locked"]):
        raise InvalidDraft("仍有逐字锁定内容缺失；未输出不完整正文。")
    if _FOREIGN.search(joined) or SENSITIVE.search(joined) or chr(96)*3 in joined:
        raise InvalidDraft("Unexpected private or non-prompt content.")
    actual = sum(p["actual_chars"] for p in segments)
    if task["total_chars"] and abs(actual-task["total_chars"]) > max(10, task["total_chars"]*.25):
        report["warnings"].append("soft_character_target_missed_no_truncation")
    active = task["active"]
    report.update(active_part=active, prompt_count=len(segments), total_chars=actual,
                  target_chars=task["total_chars"], warnings=list(dict.fromkeys(report["warnings"])))
    current = segments[active-1]
    plan = {"version": 1, "active_part": active, "total_seconds": task["total"], "segments": segments}
    if "film" in task:
        from .kling45_film import delivery
        plan["film"] = delivery(task, segments, report)
        report["warnings"] = list(dict.fromkeys(report["warnings"]))
    bindings = {"target_channel": task["channel"], "bindings": [
        {**b, "writer_evidence": report["media_evidence"][b["slot"]]} for b in task["bindings"]]}
    return current["prompt"], encode(current["settings"]), encode(bindings), encode(plan), encode(report)


def select_saved(saved, part=None):
    _, _, media, plan_json, report_json = saved
    plan, report = json.loads(plan_json), json.loads(report_json)
    n = number(part if part is not None else plan["active_part"], 1, len(plan["segments"]), "active_part", integer=True)
    plan["active_part"] = report["active_part"] = n
    chosen = plan["segments"][n-1]
    report.update(selection_source="last_completed_plan", selection_llm_calls=0,
                  recovered=True, current_inputs_rechecked=False)
    return chosen["prompt"], encode(chosen["settings"]), media, encode(plan), encode(report)
