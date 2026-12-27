"""HappyWan writing contract. No transport, filesystem, credential or media decoding."""
from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping

MODES = ("auto", "text", "first", "last", "first_last", "reference", "edit",
         "extend_forward", "extend_backward", "extend_both", "bridge", "remix")
RATIOS = ("adaptive", "16:9", "9:16", "4:3", "3:4", "1:1", "21:9")
LIMITS = {"image": 50, "video": 10, "audio": 10}
CN = {"image": "图", "video": "视频", "audio": "音频"}
PLAN_MODES = {"bridge", "extend_both", "remix"}
FRAMES = {"first", "last", "first_last"}
TAG = re.compile(r"@(image|video|audio)(\d*)(?!\w)", re.I | re.ASCII)
CN_TAG = re.compile(r"(?<![视音])(?:图片?|视频|音频)([0-9]+)")
QUOTES = re.compile(r'「([^「」\n]+)」|“([^“”\n]+)”|"([^"\n]+)"')
H3 = re.compile(r"<(?:/?d(?:>|\s)|scenetrans>|cutoff>|Subject\s+\d+>|Picture\s+\d+>)|(?:overall_soundscape|integrated_multimodal_description|non_diegetic_music)\s*[:：]", re.I)
EVIDENCE = {"connected_uninspected", "image_observed", "video_frames_sampled", "audio_observed",
            "video_submitted", "transcript_provided", "user_described", "native_audio", "unread"}


class ContractError(ValueError):
    def __init__(self, *issues):
        self.issues = list(dict.fromkeys(issues))
        super().__init__("; ".join(self.issues))


def _dump(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _text(value, maxlen=100000):
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > maxlen:
        raise ContractError("invalid_or_oversized_text")
    return value.strip()


def _int(value, field):
    if isinstance(value, bool) or not re.fullmatch(r"-?\d{1,9}", str(value).strip()):
        raise ContractError("expected_integer:" + field)
    return int(value)


def _durations(value, prompt_count=0):
    if not 0 <= prompt_count <= 100:
        raise ContractError("prompt_count_out_of_range: 0–100")
    if str(value).strip().lower() in {"auto", "-1"}:
        return [-1] * (prompt_count or 1)
    total = _int(value, "duration_seconds")
    if not 2 <= total <= 4500:
        raise ContractError("duration_out_of_range: single 2–45s/auto; plan 2–4500s")
    if prompt_count:
        if not 2 * prompt_count <= total <= 45 * prompt_count:
            raise ContractError("prompt_count_duration_conflict: 每条需 2–45 秒；请调整总时长或提示词条数。")
        seconds, extra = divmod(total, prompt_count)
        return [seconds + (i < extra) for i in range(prompt_count)]
    count = math.ceil(total / 45)
    result = []
    while count > 1:
        # Balanced scenes, with round five-second boundaries if feasible.
        per = min(45, max(total - 45 * (count - 1), 2, int(total / count / 5) * 5))
        result.append(per)
        total -= per
        count -= 1
    return result + [total]


def _slot_map(data, kind):
    if not isinstance(data, Mapping):
        raise ContractError("invalid_media_group:" + kind)
    rows = []
    for key, value in data.items():  # Downstream Comfy enumerates the connected mapping in insertion order.
        if value is None:
            continue
        slot = str(key)
        if not re.fullmatch(rf"{kind}_?[1-9][0-9]*", slot):
            raise ContractError("invalid_media_slot:" + kind)
        rows.append((slot, value))
    if len(rows) > LIMITS[kind]:
        raise ContractError(f"too_many_{kind}: max {LIMITS[kind]}")
    return rows


def _metadata(obj, kind):
    """Inspect inexpensive metadata, never materialize samples/frames or encode media."""
    data = {}
    if kind == "image" and getattr(obj, "shape", None) is not None:
        shape = tuple(obj.shape)
        if len(shape) != 4 or shape[0] != 1 or shape[-1] not in (1, 3, 4):
            raise ContractError("image_must_be_one_BHWC_image")
        data.update(height=int(shape[1]), width=int(shape[2]))
    elif kind == "video":
        for method, field in (("get_duration", "duration"), ("get_frame_rate", "fps")):
            fn = getattr(obj, method, None)
            if callable(fn):
                data[field] = float(fn())
        fn = getattr(obj, "get_dimensions", None)
        if callable(fn):
            data["width"], data["height"] = map(int, fn())
    elif kind == "audio" and isinstance(obj, Mapping) and "waveform" in obj:
        shape = getattr(obj["waveform"], "shape", ())
        if not shape or not obj.get("sample_rate") or int(obj["sample_rate"]) <= 0:
            raise ContractError("invalid_audio_metadata")
        data["duration"] = int(shape[-1]) / int(obj["sample_rate"])
    if "duration" in data and not 2 <= data["duration"] <= 45:
        raise ContractError("source_duration_out_of_range:" + kind)
    if "fps" in data and not 24 <= data["fps"] <= 60:
        raise ContractError("source_video_fps_out_of_range")
    if "width" in data:
        w, h = data["width"], data["height"]
        if min(w, h) < 240 or max(w, h) > (4096 if kind == "video" else 8000) or max(w, h) > 8 * min(w, h):
            raise ContractError("source_dimensions_out_of_range:" + kind)
    return data


def _strict_json(text):
    def pairs(raw):
        result = {}
        for key, value in raw:
            if key in result:
                raise ValueError("duplicate key")
            result[key] = value
        return result
    return json.loads(text, object_pairs_hook=pairs, parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))


def _roles(raw):
    if raw is None or raw == "" or (isinstance(raw, str) and not raw.strip()):
        return {}
    try:
        value = _strict_json(_text(raw, 64000)) if isinstance(raw, str) else raw
    except (ValueError, RecursionError) as exc:
        raise ContractError("media_roles_invalid_json") from exc
    if not isinstance(value, dict):
        raise ContractError("media_roles_expected_slot_object")
    result = {}
    for slot, entry in value.items():
        entry = {"role": entry} if isinstance(entry, str) else entry
        if not isinstance(entry, dict) or not set(entry) <= {"role", "source_window", "target_window", "part", "actor", "attribute"}:
            raise ContractError("media_roles_expected_role_or_windows")
        item = {}
        for key, v in entry.items():
            if key == "part":
                if type(v) is not int or v < 1:
                    raise ContractError("media_role_part_must_be_positive_integer")
                item[key] = v
            elif key in {"actor","attribute"}:
                if not isinstance(v,str) or not _text(v,300):
                    raise ContractError("media_role_actor_attribute_must_be_nonempty_text")
                item[key] = v.strip()
            elif key == "role" or isinstance(v, str):
                item[key] = _text(v, 1000)
            elif (isinstance(v, list) and len(v) == 2 and all(type(n) in (int, float) and abs(n)<=1e9 and math.isfinite(n)
                    for n in v) and 0 <= v[0] < v[1]):
                item[key] = list(v)
            else:
                raise ContractError("media_roles_invalid_time_window")
        result[slot] = item
    return result


def _protected(prompt, explicit):
    lines = [s.strip() for s in explicit.splitlines() if s.strip()]
    quotes = []
    for match in QUOTES.finditer(prompt):
        prefix = prompt[max(0, match.start()-32):match.start()]
        if match.group(1) or re.search(r"(说|写|字幕|招牌|台词|对白|字样|文字|标语|读作|台本|念|says?|reads?|text|line|sign|dialogue|caption)[^。.!！?？]{0,12}$", prefix, re.I):
            if not re.search(r"(?:不说|禁止说|不要写|不要说|do not say|must not say)\s*[:：]?\s*$", prefix, re.I):
                quotes.append(next(x for x in match.groups() if x is not None))
    return list(dict.fromkeys(lines + quotes))


def _tags(text):
    end = -1
    for m in TAG.finditer(text):
        before = text[m.start()-1:m.start()]
        if before and before.isascii() and (before.isalnum() or before == "_") and end != m.start():
            continue
        yield m.group(1).lower(), int(m.group(2) or 1), m
        end = m.end()


# A source brief is not a caption or a verbatim lock. Keep a small ordered
# ledger of explicitly sequenced events; do not manufacture beats, identities,
# prop names or an ending when the author did not supply them.
_ORDERED = re.compile(r"(?:^|[，,。；;.!?\n]\s*|\s+(?:and\s+)?)"
                      r"(?:首先|先是|先|再接着|接着|然后|随后|最后|最终|first\b|next\b|then\b|finally\b|eventually\b)"
                      r"[,，:：]?\s*",re.I)
_BOUNDARY = re.compile(r"[，,。；;.!！?？\n]")
_PICK = r"(?:捡(?:了起来|起来|到|起|回|得)|拾(?:了起来|起来|到|起|回|得|获)|picks? up\b|picked up\b|finds?\b|found\b)"
_RECEIVE = r"(?:接过|接到|收下|收到|receiv(?:es?|ed)\b|accept(?:s|ed)?\b|is handed\b|was handed\b)"
_ACQUISITIONS = {
    "finding":(_PICK,r"捡到|捡起|拾到|拾起|拾得",r"picks? up|picked up|finds?|found"),
    "purchasing":(r"(?:买(?:到|下|来|了|回)|购(?:入|得|买)|买走|buys?\b|bought\b|purchas(?:ed|es)\b)",r"买到|买下|买来|购入|购得",r"buys?|bought|purchases?|purchased"),
    "borrowing":(r"(?:借(?:到|入|来|回)|借了|借用|borrows?\b|borrowed\b|on loan\b)",r"借到|借来|借入|借用",r"borrows?|borrowed"),
    "making":(r"(?:制(?:成|作|出)|做(?:出|成)|编成|造(?:出|好)|made\b|makes?\b|builds?\b|built\b|craft(?:s|ed)\b)",r"制成|制作|做出|造出",r"makes?|made|builds?|built|crafted"),
    "receiving":(_RECEIVE,r"接过|收下|收到",r"receives?|received|accepts?|accepted"),
}
_RETURN = r"(?:交还给?|归还给?|还给|递还给?|送还给?|还到|递给|交给|归于|回到|拿回|领回|取回|收回|接回|接过|(?:递|交|放|送)[入到进回]|returns?\b|returned\b|hands?\s+(?:back\b|over\b)?|handed\b|gives?\b|gave\b|gets?\s+back\b|receiv(?:es?|ed)\b|back\s+(?:to|in)\b)"
_OBJECT_RETURN_SOURCE = re.compile(r"(?:把|将)\s*([^，,。；;！!？?\n]{1,26}?)\s*(?:交还给?|归还给?|还给|递还给?|送还给?|交给|递给)\s*([^，,。；;！!？?\n]{1,22})")
_EN_RETURN_SOURCE = re.compile(r"\b(?:returns?|returned|gives?|gave|hands?|handed)\s+(?:back\s+)?(?:the |a |an )?"
                               r"([a-z][\w'-]*(?: [\w'-]+){0,3}?)\s+(?:back\s+)?to\s+(?:the |a |an )?([\w'-]+(?: [\w'-]+){0,2})", re.I)
_ZH_NOMINAL = re.compile(r"^(?:了|一(?:把|串|枚|只|件|个|封|块|张|本|条)|那(?:把|串|枚|只|件|个|封|块|张|本|条))")
_PART_MARK = re.compile(r"(?:^|[，,。；;.!！?？\n])\s*(?:第\s*([0-9]{1,2}|[一二三四五六七八九十]{1,3})\s*段"
                        r"|(?:in\s+)?part\s+([0-9]{1,2}|one|two|three|four|five)\b)\s*[:：,，]?\s*",re.I)


def _story_beats(brief):
    if len(brief)>16000:
        return []  # long scripts retain their full original prompt; avoid fragmented pseudo-facts
    masked=QUOTES.sub(lambda m:"Ｘ"*len(m.group()),brief)
    named=list(_PART_MARK.finditer(masked))
    if named and len(named)<=32:
        chunks=[(None,brief[:named[0].start()])]
        for i,m in enumerate(named):
            token=(m[1] or m[2]).lower()
            part={"one":1,"two":2,"three":3,"four":4,"five":5}.get(token)
            if part is None:
                part=_shot_num(token)
            if part < 1:
                return []
            chunks.append((part,brief[m.end():named[i+1].start() if i+1<len(named) else len(brief)]))
        events=[]
        for part,text in chunks:
            event=text.strip(" ，,。.;；:\n")
            if event and len(event)<=650:
                events.append({"order":len(events)+1,"event":event,**({"part":part} if part else {})})
        if any("part" in e for e in events):
            return events
    marks=list(_ORDERED.finditer(masked))
    if not marks:
        return []
    offsets=[(0,marks[0].start())]+[(m.end(), marks[i+1].start() if i+1<len(marks) else len(brief)) for i,m in enumerate(marks)]
    parts=[brief[a:b].strip(" ，,。.;；:\n") for a,b in offsets]
    parts=[p for p in parts if p]
    if not 2<=len(parts)<=32 or max(map(len,parts))>650:
        return []
    return [{"order":i,"event":p} for i,p in enumerate(parts,1)]


def _nominal(s):
    return _ZH_NOMINAL.sub("",s).strip().strip("，,。；;.!！?？").casefold()


def _mentions(text, term):
    escaped=re.escape(term)
    return bool(re.search(r"\b"+escaped+r"(?:s)?\b",text,re.I)) if term.isascii() else term in text


# Narrow, positive evidence of a completed object→destination transition.
# Nouns are copied from the user's *own* later beat; absence of matching
# wording is not an error. No object names or story-specific fixtures here.
_MOVE_ZH = re.compile(r"(?:把|将)(?P<obj>[\u3400-\u9fffA-Za-z0-9]{1,20}?)"
                      r"(?P<verb>放(?:置?在|到|上|回|入|进)|搁(?:在|到|上|回)|置于|"
                      r"交(?:还给?|给)|递(?:还给?|给)|还给|移(?:入|到)|搬(?:进|上|到))"
                      r"(?:了)?(?P<dest>[\u3400-\u9fffA-Za-z0-9]{1,18})")
_MOVE_EN = re.compile(r"\b(?P<verb>put(?:s)?|plac(?:e|es|ed)|set(?:s)?|laid|lays?|"
                      r"giv(?:e|es)|gave|hand(?:s|ed)?|return(?:s|ed)?)\s+"
                      r"(?:the |a |an |her |his |their )?(?P<obj>[\w'-]+(?:\s+[\w'-]+){0,3}?)\s+"
                      r"(?:back\s+)?(?:on(?:to)?|in(?:to)?|to|at)\s+(?:the |a |an |her |his |their )?"
                      r"(?P<dest>[\w'-]+)",re.I|re.ASCII)
_NOT_YET = re.compile(r"尚未|还没|没(?:有)?(?:把|将|放|交)|从未|未曾|差一?点|险些|几乎|正要|正待|准备|即将|将要|"
                      r"打算|计划|待完成|待把|待将|想要|(?:想|要|欲)把|(?:想|要|欲)将|犹豫要不要|没有真的|"
                      r"不曾|不想|并未|不要|禁止|避免|未把|未将|拒绝|如果|假如|想象|打消|"
                      r"\b(?:not|never|nearly|almost|about to|before|planning to|plans? to|will|would|intends? to|imagines?|might|consider(?:s|ed)?)\b",re.I)


def _moves(text):
    # Sentences describing a plan, a near miss, an interrupted attempt, or
    # dialogue about a future move are not execution evidence.
    for clause in _BOUNDARY.split(QUOTES.sub(" ",text)):
        if re.search(r"(?:前|之前)(?:停|收|顿)|没(?:有)?(?:完成|放下|松手)|尚未完成|只(?:做了|完成了)一半|stops? short|without letting go",clause,re.I):
            continue
        for pattern in (_MOVE_ZH,_MOVE_EN):
            for m in pattern.finditer(clause):
                if _NOT_YET.search(clause[:m.end()]) or re.search(r"之前|以前",clause[m.start():m.end()+4]):
                    continue
                verb=m["verb"].casefold()
                family="handover" if re.match(r"交|递|还|giv|gave|hand|return",verb) else "place"
                obj=re.sub(r"(?:轻轻|慢慢|缓缓|小心地?|平稳地?|稳稳地?)$","",_nominal(m["obj"]))
                dst=re.split(r"(?:然后|之后|并且|后便|并|再|以便)",_nominal(m["dest"]),maxsplit=1)[0]
                dst=re.sub(r"(?:面上|上面|里面|里边|上|里)$","",dst) or dst
                if obj and dst:
                    yield family,obj,dst


def _early_part_moves(beats,rows):
    warnings=[]
    for beat in beats:
        assigned=beat.get("part",0)
        if assigned<2 or assigned>len(rows):
            continue
        for family,obj,dst in _moves(beat["event"]):
            def found(t):
                return any(f==family and _mentions(o,obj) and _mentions(d,dst) for f,o,d in _moves(t))
            for idx,row in enumerate(rows[:assigned-1],1):
                # Explicitly repeated actions may legitimately occur in both parts.
                if any(earlier.get("part")==idx and found(earlier["event"]) for earlier in beats):
                    continue
                if found(row["prompt"]):
                    warnings.append(f"story_action_completed_before_assigned_part:beat{beat['order']}:expected_part{assigned}_observed_part{idx}")
    return warnings


def _story_observations(task,rows):
    beats=task.get("story_beats",[])
    if not beats:
        return [],[]
    # Use only episode bodies, never handoff summaries, covers or model claims
    # that a user condition was satisfied. Prefer abstention over lexical policing.
    body="\n".join(r["prompt"] for r in rows)
    clauses=[c for c in _BOUNDARY.split(QUOTES.sub(" ",body)) if c.strip()]
    hard,soft=[],_early_part_moves(beats,rows)
    source_actors=set()
    for b in beats:
        i,source=b["order"],b["event"]
        for clause in _BOUNDARY.split(source):
            for family,(native,zh,en) in _ACQUISITIONS.items():
                m=re.fullmatch(r"([\u3400-\u9fff]{1,8})(?:"+zh+r")([^，。；！？ ]{1,12})",clause.strip())
                if not m:
                    m=re.fullmatch(r"(?:the |a |an )?([a-z][a-z -]{0,22}?)\s+(?:"+en+r")\s+(?:the |a |an )?([a-z][a-z '-]{0,22})",clause.strip(),re.I)
                if not m:
                    continue
                actor,obj=map(_nominal,m.groups())
                if not actor or not obj:
                    continue
                source_actors.add(actor)
                expected=lambda c: _mentions(c,obj) and re.search(native,c,re.I)
                denial = re.compile(r"(?:the\s+|a\s+|an\s+)?"+re.escape(actor)+
                                    r"\s*(?:从未|自始至终(?:都)?没有|never\s+(?:once\s+)?)\s*"+native+
                                    r"\s*(?:the\s+|a\s+|an\s+|(?:一|那|这)(?:把|串|枚|只|件|个|封|块|张|本|条))?"+
                                    re.escape(obj),re.I)
                strong_no=any(denial.fullmatch(c.strip()) for c in clauses)
                # A negated event inside a line of dialogue is not world truth.
                if strong_no and not any(expected(c) and not re.search("从未|自始至终|never",c,re.I) for c in clauses):
                    hard.append(f"explicit_absolute_denial_of_source_acquisition:beat{i}")
                elif not any(expected(c) for c in clauses):
                    for replacement,(other,_,_) in _ACQUISITIONS.items():
                        if replacement!=family and any(_mentions(c,actor) and _mentions(c,obj) and re.search(other,c,re.I) for c in clauses):
                            soft.append(f"story_acquisition_method_changed:beat{i}:expected_{family}_observed_{replacement}")
                            break
        if i!=len(beats):
            continue
        target=_OBJECT_RETURN_SOURCE.search(source) or _EN_RETURN_SOURCE.search(source)
        if target:
            obj,recipient=map(_nominal,target.groups())
            ending=_BOUNDARY.split(QUOTES.sub(" ",rows[-1]["prompt"]))
            handovers=[(j,c) for j,c in enumerate(ending) if re.search(_RETURN,c,re.I)]
            # Chinese commonly omits the object in the delivery clause if it
            # was picked up/named immediately beforehand; accept that phrasing.
            fulfilled=any(_mentions(c,obj) or (j and _mentions(ending[j-1],obj) and _mentions(c,recipient)) for j,c in handovers)
            if handovers and not fulfilled:
                soft.append(f"story_final_handoff_object_not_supported:beat{i}:check_which_item_is_returned_and_who_receives_it")
            elif fulfilled and not any(_mentions(c,recipient) and _mentions(c,obj) for _,c in handovers):
                for _,c in handovers:
                    relation=_OBJECT_RETURN_SOURCE.search(c) or _EN_RETURN_SOURCE.search(c)
                    if relation and _mentions(relation.group(1),obj) and _nominal(relation.group(2)) in source_actors-{recipient}:
                        soft.append(f"story_final_recipient_changed:beat{i}:handoff_names_a_different_source_actor")
                        break
    present=[]
    for b in beats:
        event=b["event"]
        if len(event)>=5 and body.count(event)==1:
            present.append((b["order"],body.index(event)))
    if any(pos>next_pos for (_,pos),(_,next_pos) in zip(present,present[1:])):
        soft.append("story_explicit_event_order_reversed:check_event_order_across_parts")
    return hard,soft


def _shot_plan(values, prompt, mode, durations):
    count = _int(values.get("fixed_shot_count", values.get("shot_count", 0)) or 0, "fixed_shot_count")
    # Do not interpret quoted dialogue, focal lengths, shot numbers or ranges as counts.
    if not count and mode != "edit":
        brief = QUOTES.sub("", prompt)
        matches = re.findall(r"(?<![\d.第\-至到–])(\d{1,4})\s*(?:个?\s*镜头|个?\s*分镜|镜(?!头)|shots?\b)", brief, re.I)
        if len(set(matches)) == 1:
            count = int(matches[0])
    if not 0 <= count <= 99:
        raise ContractError("shot_count_out_of_range: 0–99")
    if mode != "edit" and count > 1 and any(t != -1 and t*10 < count for t in durations):
        raise ContractError("shot_duration_too_short: 每镜至少需要 0.1 秒。")
    return count


def _dance_phrases(prompt, count):
    # Group a long choreography into named phrases in the writer's JSON only.
    # The exported video prompt remains a single continuous list of shots.
    if count < 12 or not re.search(r"跳舞|跳\s*(?:k[- ]?pop|街舞|爵士)|舞蹈|编舞|群舞|独舞|\b(?:dance|dancing|choreography)\b",prompt,re.I):
        return {}
    phases = ("groove", "travelling_steps", "hook", "footwork", "build", "final_chorus")
    return {f"{phase}_{i*count//6+1:02d}_{(i+1)*count//6:02d}":(i+1)*count//6-i*count//6
            for i,phase in enumerate(phases)}


def _shot_prompt(task, segment, part):
    count = task["fixed_shot_count"]
    shots = segment.get("shots") if isinstance(segment, dict) else None
    phrases = task.get("dance_phrases")
    if phrases and isinstance(shots, dict):
        if set(shots) != set(phrases) or any(
            not isinstance(shots[k], list) or len(shots[k]) != size for k,size in phrases.items()
        ):
            raise ContractError(f"shot_count_mismatch: part {part}, expected {count} shots across six phrases")
        shots = [shot for name in phrases for shot in shots[name]]
    if not isinstance(shots, list) or len(shots) != count:
        raise ContractError(f"shot_count_mismatch: part {part}, expected {count} individual shots")
    english = task["output_language"].casefold() in {"en", "english"}
    labels = (["Overview", "Reference bindings", "Overall setting", "Shot design"] if english
              else ["概要", "参考素材绑定", "整体设定", "分镜设计"])
    lines = []
    for key, title in zip(("summary", "binding", "setting"), labels):
        text = _text(segment.get(key, ""))
        if key == "binding":
            refs = [b["ref"] for b in task["bindings"] if b.get("part", part) == part
                    and b["slot"] not in {"first_frame", "last_frame"}]
            if not refs:
                continue
            text = _native_refs(text, task)
            if not text or any(not re.search(re.escape(ref)+r"(?!\d)", text, re.I) for ref in refs):
                raise ContractError(f"missing_shot_binding:{part}")
        if not text:
            raise ContractError(f"missing_shot_{key}:{part}")
        lines.append(f"【{title}】{text}")
    lines.append(f"【{labels[-1]}】")
    duration = task["durations"][part-1]
    def stamp(boundary):
        ticks = (boundary * duration * 10 + count // 2) // count
        return f"{ticks//600:02d}:{ticks//10%60:02d}.{ticks%10}"
    seen = set()
    for i, shot in enumerate(shots, 1):
        if not isinstance(shot, dict):
            raise ContractError(f"expected_camera_and_action:{part}:{i}")
        camera = _text(shot.get("camera")).rstrip(" ,，。:：;；")
        action = _text(shot.get("action"))
        if len(camera) < 2 or len(action) < 4:
            raise ContractError(f"expected_camera_and_action:{part}:{i}")
        text = camera + (": " if english else "，") + action
        if "\n" in text or text in seen or _SHOT.search(text) or _TIMELINE.search(text):
            raise ContractError(f"invalid_or_duplicate_shot:{part}:{i}")
        seen.add(text)
        span = "" if duration == -1 else f"{stamp(i-1)}–{stamp(i)} "
        label = f"Shot {i:02d}: " if english else f"镜头{i:02d}："
        lines.append(label+span+text)
    return "\n".join(lines)


def prepare_task(values, images, videos, audios, first_frame=None, last_frame=None, source_video=None):
    """Validate one user's task before inference. Result contains no source media or connection credentials."""
    mode = values.get("task_type", "auto")
    if mode not in MODES:
        raise ContractError("unknown_task_type")
    groups = {k: _slot_map(v, k) for k, v in (("image", images), ("video", videos), ("audio", audios))}
    refs = any(groups.values())
    frames = (first_frame is not None, last_frame is not None)
    frame_mode = {(True, False): "first", (False, True): "last", (True, True): "first_last"}.get(frames)
    if mode == "auto":
        if source_video is not None:
            raise ContractError("choose_edit_or_extension_for_source_video")
        mode = frame_mode or ("reference" if refs else "text")
    if frame_mode and (refs or source_video is not None):
        raise ContractError("keyframes_and_reference_inputs_are_mutually_exclusive")
    if (mode in FRAMES or frame_mode) and mode != frame_mode:
        raise ContractError("keyframe_inputs_do_not_match_mode")
    if mode in {"text", "reference"} and source_video is not None:
        raise ContractError("source_video_requires_explicit_edit_or_extension")
    if mode == "text" and refs:
        raise ContractError("text_mode_does_not_consume_reference_inputs")
    if mode == "reference" and not refs:
        raise ContractError("reference_mode_requires_media")
    if mode in {"edit", "extend_forward", "extend_backward", "extend_both", "bridge"} and source_video is None:
        raise ContractError("source_video_required:" + mode)
    if mode.startswith("extend_") and refs:
        raise ContractError("extend_accepts_single_source_video_only")
    if mode == "bridge" and not groups["video"]:
        raise ContractError("bridge_requires_second_video")
    if mode == "remix" and not (refs or source_video is not None):
        raise ContractError("remix_requires_source_media")
    prompt = _text(values.get("prompt", values.get("user_prompt", "")))
    if not prompt and mode not in FRAMES:
        # Ambiguous media by itself isn't an instruction to edit, extend or remix.
        if mode != "reference" or not (_roles(values.get("media_roles_json")) or _text(values.get("reference_context", ""))):
            raise ContractError("user_prompt_or_explicit_reference_purpose_required")
    channel = values.get("target_channel", "comfy")
    model = values.get("target_model", "happywan")
    ratio = values.get("ratio", "adaptive")
    resolution = str(values.get("resolution", "720P")).upper()
    if channel not in {"comfy", "bailian", "runninghub"} or model not in {"happywan", "happywan-prime"}:
        raise ContractError("unsupported_channel_or_model")
    if ratio not in RATIOS or resolution not in {"480P", "720P", "1080P"}:
        raise ContractError("unsupported_ratio_or_resolution")
    prompt_count = _int(values.get("prompt_count", 0), "prompt_count")
    if mode == "edit" and prompt_count > 1:
        raise ContractError("edit_single_prompt_only: 视频编辑只支持一条提示词。")
    durations = _durations(values.get("duration_seconds", "auto"), 0 if mode == "edit" and prompt_count == 1 else prompt_count)
    warnings = []
    if mode == "edit" or mode.startswith("extend_"):
        if ratio != "adaptive":
            warnings.append("effective_ratio_for_edit_or_extension_is_adaptive")
        ratio = "adaptive"
    if mode == "edit":
        if durations != [-1]:
            warnings.append("edit_uses_source_duration_auto")
        durations = [-1]
    selected = _int(values.get("active_part", 1), "active_part")
    if not 1 <= selected <= len(durations):
        raise ContractError(
            f"active_part_out_of_range: 当前共 {len(durations)} 段，不能输出第 {selected} 段。"
            f"输出段号请填 1–{len(durations)}；镜头数量请填「每段镜数」。"
            f" Select part 1–{len(durations)}; use Shots per part for the shot count."
        )
    if len(durations) > 1:
        warnings.append("multiple_independent_parts_select_one_for_downstream")
    roles = _roles(values.get("media_roles_json"))
    bindings = []
    totals = {"video": 0., "audio": 0.}
    counts = dict.fromkeys(LIMITS, 0)
    def bind(slot, obj, kind, default):
        idx = counts[kind] + 1
        counts[kind] = idx
        if idx > LIMITS[kind]:
            raise ContractError(f"too_many_{kind}: max {LIMITS[kind]} including source")
        ref = ("@" + kind.title() + str(idx)) if channel == "comfy" else (CN[kind] + str(idx))
        options = roles.get(slot, {})
        info = _metadata(obj, kind)
        if "duration" in info:
            totals[kind] += info["duration"]
            window = options.get("source_window")
            if isinstance(window, list) and window[1] > info["duration"] + .0001:
                raise ContractError("source_window_exceeds_known_duration:" + slot)
        bindings.append({"slot": slot, "kind": kind, "index": idx, "ref": slot if slot.endswith("_frame") else ref,
                         "role": default, **options, "input_role": default, "evidence":"connected_uninspected", **info})
    for slot, obj in (("first_frame", first_frame), ("last_frame", last_frame)):
        if obj is not None:
            bind(slot, obj, "image", slot)
    if source_video is not None:
        bind("source_video", source_video, "video", "source_edit" if mode == "edit" else "source_extend" if mode.startswith("extend_") else "source")
    for kind, pairs in groups.items():
        for slot, obj in pairs:
            bind(slot, obj, kind, "reference")
    if set(roles) - {b["slot"] for b in bindings}:
        raise ContractError("media_role_references_disconnected_slot")
    if any(t > 45.0001 for t in totals.values()):
        raise ContractError("total_duration_of_source_video_or_audio_exceeds_45s")
    # The output selector does not change binding ownership. A global numeric
    # target window is relative to each part, not the whole stitched program.
    source_length = next((b.get("duration") for b in bindings if b["slot"]=="source_video"),None)
    auto_bound = source_length if mode=="edit" and source_length is not None else 45
    for binding in bindings:
        part=binding.get("part")
        if part is not None and part>len(durations):
            raise ContractError("media_role_part_out_of_range:"+binding["slot"])
        win=binding.get("target_window")
        if win is not None:
            binding["target_window_scope"]="all_parts_local" if part is None else "specified_part_local"
        if isinstance(win,list):
            bounds=durations if part is None else [durations[part-1]]
            if any(win[1] > (duration if duration != -1 else auto_bound)+.0001 for duration in bounds):
                raise ContractError("target_window_exceeds_part_duration:"+binding["slot"])
            if -1 in bounds:
                warnings.append("target_window_within_maximum_only: actual_edit_or_auto_duration_not_known")
    if any(re.search(r"\d+$", b["slot"]) and int(re.search(r"\d+$", b["slot"]).group()) != b["index"] for b in bindings):
        warnings.append("slot_and_connected_reference_number_differ: consult bindings")
    if bindings:
        warnings.append("uploaded_size_codec_and_unavailable_metadata_not_verified_by_enhancer")
    if mode in PLAN_MODES or channel == "runninghub":
        warnings.append("creative_plan_only: not a verified executable request")
    locks = _protected(prompt, _text(values.get("locked_text", "")))
    if channel == "comfy" and any(list(_tags(q)) for q in locks) and mode not in FRAMES:
        warnings.append("quoted_reference_token_may_be_reinterpreted_by_official_downstream")
    task_type = "auto" if mode in FRAMES | {"text"} else "edit" if mode == "edit" else "extend" if mode.startswith("extend_") else "reference"
    settings = {"schema_version":"happywan-settings/v1", "channel": channel, "model": model,
                "reference_task_type": None if mode in PLAN_MODES else task_type,
                "ratio":ratio,"resolution":resolution,"duration":durations[selected-1],
                "audio": values.get("audio", True), "watermark":values.get("watermark",False),
                "plan_only":mode in PLAN_MODES or channel == "runninghub",
                "manual_downstream_configuration":True, "mode":mode}
    if type(settings["audio"]) is not bool or type(settings["watermark"]) is not bool:
        raise ContractError("audio_and_watermark_must_be_boolean")
    if channel == "comfy" and "video_seed" in values:
        seed = values["video_seed"]
        if isinstance(seed, bool) or not re.fullmatch(r"\d{1,10}", str(seed)) or int(seed) > 2147483647:
            raise ContractError("video_seed_out_of_range")
        settings["video_seed"] = int(seed)
    last = values.get("return_last_frame", False)
    if type(last) is not bool:
        raise ContractError("return_last_frame_must_be_boolean")
    settings["return_last_frame_requested"] = last
    if mode.startswith("extend_"):
        settings["duration_scope"] = "source_plus_new_parts" if mode == "extend_both" else "new_part_only"
        settings["extension_direction"] = {"extend_forward":"after_source","extend_backward":"before_source",
                                           "extend_both":"both_ends"}[mode]
    quality = values.get("quality_mode","check")
    if quality not in {"off","check","repair"}:
        raise ContractError("unknown_quality_mode")
    count = _shot_plan(values, prompt, mode, durations)
    total_chars = _int(values.get("total_chars", 0) or 0, "total_chars")
    legacy_chars = _int(values.get("target_chars", 0) or 0, "target_chars")
    if not 0 <= total_chars <= 25000:
        raise ContractError("total_chars_out_of_range: 0–25000")
    if total_chars:
        each, extra = divmod(total_chars, len(durations))
        if not each:
            raise ContractError("total_chars_too_small: 总字数至少应达到提示词条数，或设 0 自动。")
        targets = [each + (i < extra) for i in range(len(durations))]
    else:
        targets = [legacy_chars] * len(durations)
    return {"schema_version":"happywan-task/v1", "mode":mode, "prompt":prompt, "bindings":bindings, "quality_mode":quality,
            "settings":settings,"durations":durations,"selected_segment":selected,"warnings":warnings,
            "locked_text":locks, "story_beats":_story_beats(prompt), "constraints":_text(values.get("constraints","")), "output_language":_text(values.get("output_language","")),
            "provided_gloss_terms":_provided_gloss_terms(values,locks),
            "fixed_shot_count":count, "shot_list":count >= 2 and mode != "edit",
            "dance_phrases":_dance_phrases(prompt, count) if mode != "edit" else {},
            "edit_scope":_text(values.get("edit_scope","")), "target_chars":0 if total_chars else legacy_chars,
            "total_chars":total_chars, "part_char_targets":targets,
            "postproduction":bool(values.get("include_delivery_plan", values.get("postproduction",False)))}


def output_instruction(task, *, phrase=None):
    """Immutable format rules; serialize user text, asset roles and locks only as user data."""
    n = len(task["durations"])
    rules = [
        'Return only JSON {"segments":[{"prompt":"ready-to-use native prompt","handoff":"end state; empty if not needed"}]}.',
        f"Exactly {n} segment(s), in order. Per-part seconds: {_dump(task['durations'])}; -1 means unknown: do not invent an exact total.",
        "Each prompt stands alone, not a commentary or a caption of the user's brief. Put total duration and aspect ratio in settings only. Describe shot times when helpful. For later parts establish starting people, positions, props, emotion and scene state from local zero. An unavailable previous last frame is pending, not attached.",
        "Copy locked dialogue and visible words verbatim, preserving speaker, order and language. No new dialogue for editing unless specifically requested. Do not print H3 tags. Do not replace or translate literals that resemble reference tags.",
        "Use exact asset ref labels supplied in the user's task, never invent media. Distinguish source and target time windows. First/last frames are actual endpoints, not identity refs.",
        "The user's explicit events are facts, not a story to replace. Before writing, track who acts, how the key object first comes into that person's possession, what happens in order, and the final item, giver, recipient and outcome. Show each event in the actual prompt body, in source order across parts; do not substitute another person, another object's delivery, a new origin or an offscreen implication for the ending. Extra atmosphere must not transfer ownership or change causality. Rephrase naturally; do not paste the brief as dialogue, captions, headings or a checklist. When detail is missing, leave it open rather than invent a new role to perform someone else's event.",
        "Preserve both the explicitly named speaker and the explicitly named addressee of each line. An offscreen addressee remains the intended listener without requiring a reverse shot, a visible face or a reply. For story_beats with a part number, stage that event in its assigned part, not as an already completed earlier action. Before the boundary show only the authorized starting condition; retain the relevant held objects, actor state and outstanding actions until their assigned part.",
    ]
    if any(set(b) & {"part","actor","attribute","source_window","target_window"} for b in task["bindings"]):
        rules.append("Each binding's actor/attribute limits its use to that character/property. A part number is 1-based and applies only to that part. With no part, the binding applies across parts; target windows are local to each part, source windows are always local to the original asset. Event locators are words, not permission to invent measured timestamps.")
    if task["mode"] == "edit":
        rules.append("Name source video, authorized edit location/event, changed property and unchanged picture/sound. Do not merely describe the source; no changes outside the edit.")
    elif task["mode"].startswith("extend_"):
        relation = {"after_source":"Start after the source clip's last frame.",
                    "before_source":"Describe only what precedes and leads into the source clip's first frame.",
                    "both_ends":"Plan separate events before and after the source; two-sided output is a creative plan here."}[task["settings"]["extension_direction"]]
        rules.append(relation+" State that temporal relationship in the exported prompt itself. One-way extension describes only the new part. Do not replay the original.")
    if task["fixed_shot_count"] > 0:
        rules.append(f"Respect the user's fixed shot count {task['fixed_shot_count']} in EACH segment; no added cuts.")
    if task.get("shot_list"):
        count = task["fixed_shot_count"]
        example = {"camera":"...", "action":"..."}
        phrases = task.get("dance_phrases")
        shots = {k:[example] for k in phrases} if phrases else [example]
        rules[0] = "Return only JSON " + _dump({"segments":[{"summary":"...", "binding":"...", "setting":"...",
                                                          "shots":shots, "handoff":""}]})
        if phrase:
            # A local partial response is not a new video segment. The timeline
            # and whole-task shot count remain unchanged until final assembly.
            part = {"shots":{phrase:[example]}}
            if phrase == next(iter(phrases)):
                part = {"summary":"...", "binding":"...", "setting":"...", **part}
            if phrase == next(reversed(phrases)):
                part["handoff"] = ""
            rules[0] = "Return only JSON " + _dump({"segments":[part]})
            quota = (f"This is one phrase of a single {count}-cut video. Write ONLY {phrase}, "
                     f"exactly {phrases[phrase]} distinct shots. Other phrases are written separately. "
                     "Only include fields shown for this phrase. The first phrase supplies the overall setting. ")
        else:
            quota = f"Each segment MUST contain exactly {count} distinct shots in its shots field. "
        rules.append(quota +
                     "One cut per object. Both camera and action are mandatory for every cut. "
                     "camera: a short specific framing and angle or camera motion, matched to the visible detail. "
                     "action: one immediately visible movement with its endpoint and relevant sound cue. "
                     "Never group shots, use ranges, repeat filler, or number the shots yourself. "
                     "The renderer adds shot labels and exact timecodes. Use summary for a short premise, binding for each applicable exact reference tag and its specific use (empty if none), "
                     "setting for location, initial blocking, consistent look, music, ambient sound and action sounds where relevant. "
                     "Preserve silence if requested. No duration, shot totals, aspect ratio or section headings in the fields. "
                     "For each shot give precise framing or camera movement and a distinct visible action with a clear endpoint. "
                     "Carry body position and screen direction through cuts. For dance, build actual linked choreography: weight shifts, footwork, hand paths, eye lines, beat accents, pauses, and a final pose. "
                     "Use one succinct sentence per shot in the requested language, no numbered prefixes or timestamps.")
        if task["durations"][0] != -1:
            # Match the renderer's decisecond quantization, not the part's total.
            budgets = []
            for duration in task["durations"]:
                ticks, remainder = divmod(duration * 10, count)
                budgets.append(f"{ticks/10:.1f}" + (f"–{(ticks+1)/10:.1f}" if remainder else ""))
            rules.append("Seconds available per shot in each part, in order: " + ", ".join(budgets)
                         + ". Only design actions that fit. Split longer movements across adjacent cuts, "
                         "matching exit and entry positions. Do not write time lengths inside the action text.")
            if min(task["durations"]) < count:
                rules.append("For cuts shorter than one second, show one readable instant per cut: "
                             "one foot landing, one weight transfer or a glance. No multiple spins or flips in one cut. "
                             "Keep lighting, costume and screen direction consistent. Choose a definite action, not alternatives.")
        if task["output_language"] == "中文":
            rules.append("除素材标签、专名和锁定原文外，全程用自然中文。只写可见动作和可听声音，不夹杂英文解释或备选方案。")
        if phrases:
            rules.append("For this continuous dance use a shots OBJECT. Keys and REQUIRED lengths of their arrays: "
                         + _dump({phrase:phrases[phrase]} if phrase else phrases) + ". Keep matching the requested choreography and its music through the entire final chorus. "
                         "用户明确编排优先。没有另行要求时，每一镜都必须拍到舞者正在做的舞步或动作细节。六个乐句依次是："
                         "落拍律动、交叉移步、标志性手势副歌、脚步变奏、加速蓄力、末段副歌。"
                         "每句沿用上句的落脚点或手势，关键动作可跨切，动作和切点要对拍，不机械轮换机位。"
                         "整体设定先交代站位、固定服装、配乐、环境底声和脚步音效。副歌设计可辨认的标志手势，末段重复并变奏。"
                         "短镜只写一个动作瞬间，不要多重动作、杂技、搏击或大范围移位。重点写落脚与重心转移，停顿用节拍表示，不写秒数。"
                         "末段继续跳完整副歌，只有最后一镜收势。禁止提前收尾、走出演播室、休息擦汗、谢幕、空镜、黑屏、幻影。"
                         "每镜至少交代具体身体部位、方向和重心或节拍变化；表情随动作变化。只写清楚的画面内容，不解释寓意。")
    if task.get("total_chars"):
        rules.append(f"Aim for {task['total_chars']} characters TOTAL across the rendered prompts, not per shot. "
                     f"Per-part character budgets in order: {_dump(task['part_char_targets'])}. "
                     "Count headings and timecodes, not JSON or handoff metadata. Keep all shots and locked words.")
    elif task["target_chars"] > 0:
        rules.append(f"Aim for {task['target_chars']} characters per part without truncating locked words.")
    if task["postproduction"] and (not phrase or phrase == next(reversed(task["dance_phrases"]))):
        rules.append('Also supply top-level "postproduction" with suggested joins, audio continuity and spoiler-free 16:9/4:3 cover briefs. Plans only; do not claim assets were generated.')
    return "\n".join(rules)


def _parse_response(raw, n, task=None):
    if not isinstance(raw, str) or not raw.strip():
        raise ContractError("empty_model_response")
    if len(raw) > n * 35000 + 32000:
        raise ContractError("oversized_model_response")
    text = raw.strip()
    fence = re.fullmatch(r"\x60{3}(?:json)?\s*\n(.*?)\n?\x60{3}", text, re.I | re.S)
    if fence:
        text = fence.group(1).strip()
    structured = bool(task and task.get("shot_list"))
    # Older two-shot writers returned plain prompts. Continue to accept them
    # without claiming we rendered timecodes, but never ignore a broken shots list.
    allow_prose = structured and task["fixed_shot_count"] == 2
    if not text.startswith(("{", "[", "\x60\x60\x60")) and n == 1 and not fence:
        if structured and not allow_prose:
            raise ContractError("shot_count_mismatch: expected individual shots, not a summary")
        return [{"prompt":text, "handoff":""}], {}, False
    try:
        data = _strict_json(text)
    except (ValueError, RecursionError) as exc:
        raise ContractError("malformed_segments_json") from exc
    if not isinstance(data, dict) or not isinstance(data.get("segments"), list):
        raise ContractError("expected_segments_array")
    if len(data["segments"]) != n:
        raise ContractError(f"segment_count_mismatch: expected {n}, received {len(data['segments'])}")
    rows = []
    if allow_prose and all(isinstance(seg, dict) and "prompt" in seg and "shots" not in seg
                           for seg in data["segments"]):
        structured = False
    for i, seg in enumerate(data["segments"], 1):
        if structured:
            text = _shot_prompt(task, seg, i)
            seg = {"prompt":text, "handoff":seg.get("handoff","")}
        if not isinstance(seg, dict) or not isinstance(seg.get("prompt"), str) or not seg["prompt"].strip():
            raise ContractError(f"missing_segment_prompt:{i}")
        if not isinstance(seg.get("handoff", ""), str):
            raise ContractError(f"invalid_handoff:{i}")
        rows.append({"prompt":seg["prompt"].strip(), "handoff":_text(seg.get("handoff",""), 3500)})
    return rows, data.get("postproduction", {}), structured


def _protected_view(text, words):
    # Locked literal content is not instruction syntax. Avoid replacing short
    # arbitrary substrings inside unrelated native reference tokens.
    for word in sorted(words, key=len, reverse=True):
        for left, right in (('"','"'), ("「","」"), ("“","”")):
            text = text.replace(left+word+right, left+"…"+right)
        if len(word) > 1 and ("@" in word or H3.search(word)):
            text = text.replace(word, "…")
    return text


def _native_refs(text, task):
    """Translate writing aliases, never dialogue, display copy or an explicit lock."""
    labels = {(b["kind"], b["index"]): b["ref"] for b in task["bindings"]
              if b["input_role"] not in {"first_frame","last_frame"}}
    def translate(chunk):
        if task["settings"]["channel"] == "comfy":
            def cn(m):
                k = next(k for k,v in CN.items() if m.group().startswith(v))
                return labels.get((k, int(m.group(1))), m.group())
            return CN_TAG.sub(cn, chunk)
        result, pos = [], 0
        for k, idx, m in _tags(chunk):
            result.extend((chunk[pos:m.start()], labels.get((k, idx), m.group())))
            pos = m.end()
        return "".join(result) + chunk[pos:]
    # Linear scan; do not build a large regex from user-supplied locks.
    spans = [(m.start(),m.end()) for m in QUOTES.finditer(text)]
    for word in task["locked_text"]:
        if not (CN_TAG.search(word) or TAG.search(word)):
            continue
        cursor = 0
        while True:
            idx = text.find(word, cursor)
            if idx < 0:
                break
            spans.append((idx,idx+len(word)))
            cursor = idx+len(word)
    out, pos = [], 0
    for a,b in sorted(spans):
        if b <= pos:
            continue
        if a >= pos:
            out.append(translate(text[pos:a]))
        out.append(text[max(a,pos):b])
        pos = b
    return "".join(out) + translate(text[pos:])


_EDIT = re.compile(r"改|换|替|修|调|移|删|加|增|添|去|钉|涂|抹|静音|消音|擦|保留|保持|只让|只对|仅将|仅使|仅让|复原|恢复|重配|remove|mute|replac|chang|swap|fix|turn|paint|add|adjust|edit|recolou?r|correct|keep|only|brighten|darken|delete|retain", re.I)
_CHANGE = re.compile(r"改|换|替|修|调|移|删|加|增|添|去|钉|涂|抹|静音|消音|擦|只让|只对|仅将|仅使|仅让|复原|恢复|重配|remove|mute|replac|chang|swap|fix|turn|paint|add|adjust|edit|recolou?r|correct|brighten|darken|delete|make", re.I)
_UNREQUESTED_VOCAL = re.compile(r"(?:说(?:道|出)?|喊(?:道|出)?|对白|台词|旁白|says?|shouts?|narration|speaks?)\s*[:：]?\s*[「“\"]([^」”\"\n]+)[」”\"]", re.I)
_SPOKEN_QUOTE = re.compile(r"(?:说道?|喊道|问道|答道|回答|低语道?|开口道|\b(?:says?|said|whispers?|whispered|asks?|asked|replies|replied))"
                           r"(?:\s+to\s+[A-Z][A-Za-z'-]{0,20})?\s*[,，:：]?\s*[「“\"]([^」”\"\n]+)[」”\"]",re.I)
_STAGE_IDS = set("甲乙丙丁戊己庚辛壬癸")
_DELIVERY = re.compile(r"(?:异口同声地?|齐声|同时|一起|轻声|小声|低声|高声|大声|悄声|缓缓|轻轻|低低|慢慢|笑着|含笑|哽咽着?|平静地?|温柔地?|"
                       r"轻柔地?|轻快地?|不紧不慢地?|轻叹着|压低声音|提高声音|低下声音|开口|quietly|softly|gently|slowly|calmly)\s*$",re.I)
_BODY_OR_METHOD = re.compile(r"^(?:用|以|带着|只是|轻声|柔声|声音|语气|声线|唇|双唇|嘴|目光|眼神|眼睛|下颌|呼吸|眉|"
                             r"喉|肩|双手|动作|脸上|镜头|镜中|画面|with |in a |softly|quietly|her lips|his lips)",re.I)
_GENERIC_SPEAKER = {"他","她","它","对方","男子","女子","男生","女生","那人","他俩","她们","他们","男主","女主","旁人",
                    "i","we","you","he","she","they","someone","actor","speaker","character"}


def _subject(prefix):
    """Positive shallow grammar only: speaker [delivery] [to addressee]. Never use the addressee."""
    value=re.sub(r"^[\s—–:：-]+|[\s—–:：-]+$","",prefix)
    value=re.sub(r"^(?:只用|仅用|只有|仅由|由)(?=旁白|画外音|解说)","",value)
    value=re.split(r"面(?:对|向|朝)|转向|朝向|对(?:着)?|向(?:着)?|\s+to\s+",value,maxsplit=1,flags=re.I)[0].strip()
    while value:
        clipped=_DELIVERY.sub("",value).strip()
        if value==clipped:
            break
        value=clipped
    if not value or _BODY_OR_METHOD.search(value) or value.endswith(("地","着","语气","嗓音","口吻")):
        return ()
    if value.casefold() in _GENERIC_SPEAKER:
        return ()
    if re.fullmatch(r"[\u3400-\u9fff、]{1,6}|[A-Z][A-Za-z'-]{0,22}",value):
        people=re.split(r"[和与、]",value)
        if len(people)>1 and not all(w in _STAGE_IDS for w in people):
            return ()
        return tuple(w.casefold() for w in people)
    return ()


def _line_speakers(text):
    """A quote can occur more than once; unknown and collective assignments are not contradictions."""
    result=[]
    for m in _SPOKEN_QUOTE.finditer(text):
        # Never propagate an actor across sentences, turn boundaries or an earlier quote.
        before=re.split(r"[。！？.!?；;\n」”\"]",text[max(0,m.start()-130):m.start()])[-1]
        pieces=[p.strip() for p in re.split(r"[，,]",before)]
        names=_subject(pieces[-1])
        if not names and len(pieces)>1 and (_BODY_OR_METHOD.search(pieces[-1]) or _DELIVERY.fullmatch(pieces[-1]) or not pieces[-1]):
            for prev in reversed(pieces[:-1]):
                oriented=re.fullmatch(r"(.{1,24}?)(?:面(?:向|朝|对)|转向|看向|望向|\s+(?:faces?|turns to)\s+).+",prev,re.I)
                if oriented:
                    names=_subject(oriented[1])
                    break
                if not _BODY_OR_METHOD.search(prev):
                    break
        result.append((m[1],names))
    return result


def _confidently_distinct(source,observed,brief):
    if source==observed or observed in source or source in observed:
        return False
    if source in _STAGE_IDS and observed in _STAGE_IDS:
        return True
    if source.isascii() and observed.isascii():
        return True  # _subject accepts full, capitalized names, not free-form English phrases
    if source.startswith(("小","阿","老")) and observed.startswith(("小","阿","老")):
        return source[1:]!=observed[1:]
    # Plain Chinese action snippets are not a name recognizer. A plausible
    # source name vs an unbound output label is reviewable, not proof of a swap.
    return source in brief and observed in brief and len(source)<5 and len(observed)<5
_SHOT = re.compile(r"(?im)(?:^|[\n；;。！？!?【\[]|(?<=\.)[ \t])\s*(?:#{1,4}\s*)?(?:shot\s*|镜头\s*|第\s*)([0-9]{1,2}|[一二三四五六七八九十]{1,3})(?:\s*镜(?:头)?)?\s*(?:[:：|｜】\]（(\-–]|$)")
_CLOCK = r"\d{1,3}:\d{2}(?:\.\d{1,3})?"
_SEC = r"\d{1,4}(?:\.\d{1,3})?"
_DASH = r"(?:[-–—~～至到]|\bto\b)"
_INTERVAL = rf"(?P<start>{_CLOCK}|{_SEC})\s*(?:s(?:ec)?|秒)?\s*{_DASH}\s*(?P<stop>{_CLOCK}|{_SEC})"
# Only a labeled time-line header is a shot interval. A time in prose (e.g.
# an edit locator in source seconds) is not necessarily target timeline time.
_TIMELINE = re.compile(rf"(?im)^\s*(?:[-*•]\s*)?(?:(?:\[?shot\s*\d+|镜头\s*[一二三四五六七八九十\d]+)\s*[:：|｜]\s*)?[\[【(（]?\s*{_INTERVAL}\s*(?:s(?:ec)?|秒)?\s*(?:[]】)）:：|｜（(]|$|\s)")
_SOURCE_INTERVAL = re.compile(rf"(?:源片|原片|源素材|@?Video\s*1\b|视频1|source\s+(?:clip|video|window))[\s的第:：=]*(?:from\s+)?{_INTERVAL}", re.I|re.ASCII)
_AUDIBLE = re.compile(r"(?:加入|添加|响起|播放|铺上)(?:一段)?(?:音乐|配乐|音效|人声|旁白|脚步声)|(?:add|play|introduce)\s+(?:a\s+|some\s+)?(?:music|sound effects|voiceover|footsteps)", re.I)
_LIPS = re.compile(r"(?:人物|角色|画中人|演员|主角)(?:开口|对口型|张嘴说)|(?:actor|character)\s+lip[- ]?sync", re.I)
_CUT = re.compile(r"(?:硬切|切至|切到|插入)(?:一个|另一|新的)?(?:镜头|特写|远景|近景|俯拍|反打)|(?:hard\s+cut|cut\s+to (?:a |the )?(?:close.up|wide shot|reverse shot))", re.I)
_VISUAL_CHANGE = re.compile(r"(?:改为|改成|切到|切至|切换为)(?:镜头|特写|远景|近景|俯拍)|(?:更改|改变|替换)(?:场景|构图|衣服|服装)|(?:cut to (?:a )?(?:close.?up|wide shot)|replace the backdrop)", re.I)


def _affirmative(pattern, text):
    for m in pattern.finditer(text):
        before = text[max(0,m.start()-35):m.start()]
        if not re.search(r"(?:不|不可|不许|不得|切勿|不要|禁止|没有|避免|never|must not|do not|no|without)\s*$", before, re.I):
            return True
    return False


def _second(token):
    left, sep, right = token.partition(":")
    return int(left)*60+float(right) if sep else float(left)


def _windows(pattern, body):
    return [(_second(m["start"]), _second(m["stop"])) for m in pattern.finditer(body)]


def _shot_num(token):
    if token.isascii():
        return int(token)
    digits = "零一二三四五六七八九"
    if "十" in token:
        a,_,b = token.partition("十")
        if len(a) <= 1 and len(b) <= 1 and (not a or a in digits) and (not b or b in digits):
            return (digits.index(a) if a else 1)*10 + (digits.index(b) if b else 0)
    return digits.index(token) if len(token)==1 and token in digits else -1


# Narrow bilingual glosses, not a dictionary-based language classifier. A term
# alone, a camera command, a proper name or an unknown loanword proves nothing.
_GLOSSES = {"elderly":"老人|老者|老年", "young":"年轻|青年", "nervous":"紧张",
            "quietly":"安静|轻声|悄悄", "slowly":"慢慢|缓缓|缓慢", "suddenly":"突然|忽然",
            "hesitant":"犹豫|迟疑", "anxious":"焦急|焦虑", "gently":"轻轻|轻柔"}
_GLOSS_TOKEN=re.compile(r"(?<![a-zA-Z0-9_@./-])(?:"+"|".join(_GLOSSES)+r")(?![a-zA-Z0-9_./-])")


def _provided_gloss_terms(values,locks):
    # Only retain relevant ordinary lexical terms, never the provider config.
    fields=("prompt","user_prompt","constraints","system_prompt","locked_text","reference_context",
            "reference_template","edit_scope","media_roles_json","beat_sheet_json")
    text=" ".join([v for k in fields if isinstance((v:=values.get(k)),str)]+locks).casefold()
    return sorted(set(re.findall(r"[a-z]+",text)) & _GLOSSES.keys())


def _language_advice(task,body,part):
    if task.get("output_language","").strip().casefold() not in {"中文","简体中文","繁體中文","chinese","zh","zh-cn","zh-tw","zh-hans","zh-hant"}:
        return []
    protected=set(task.get("provided_gloss_terms",()))
    body=QUOTES.sub(" ",body)
    advice=[]
    for m in _GLOSS_TOKEN.finditer(body):
        word=m.group()
        if word in protected or re.search(r"(?:名叫|名为|名為|代号|昵称|型号|品牌|标识|标签|写着|印有|名字是)\s*$",body[:m.start()]):
            continue
        if re.match(r"[ \t]*(?:"+_GLOSSES[word]+")",body[m.end():]):
            advice.append(f"target_language_check_unrequested_english_gloss:part{part}:{word}")
    return list(dict.fromkeys(advice))


def _issues(task, rows):
    issues,story_warnings = _story_observations(task,rows)
    warnings = list(task["warnings"]) + story_warnings
    joined = "\n".join(r["prompt"] for r in rows)
    locks = task["locked_text"]
    if any(word not in joined for word in locks):
        issues.append("missing_or_changed_locked_text")
    counts = {k: sum(b["kind"] == k and b["slot"] not in {"first_frame","last_frame"} for b in task["bindings"]) for k in LIMITS}
    scoped_refs = {(b["kind"],b["index"]):b["part"] for b in task["bindings"]
                   if "part" in b and b["slot"] not in {"first_frame","last_frame"}}
    source_vocals = set(_UNREQUESTED_VOCAL.findall(task["prompt"])) | set(locks)
    explicit_silence = re.search(r"无对白|不要旁白|无人说话|保持沉默|no (?:speech|dialogue|narration)|silent scene", task["prompt"]+" "+task["constraints"], re.I)
    scope = " ".join((task["edit_scope"], task["constraints"], task["prompt"]))
    no_sound = not task["settings"]["audio"] or re.search(r"全片静音|全程无声|完全静音|(?:completely|fully) silent|no audio",scope,re.I)
    no_cuts = task["fixed_shot_count"] == 1 or re.search(r"一镜到底|全程不切镜|no cuts|single continuous take", scope, re.I)
    offscreen = re.search(r"(?:仅|只用|只有)(?:画外音|旁白)|画中人不开口|voice[- ]?over only", scope, re.I)
    edit_windows = _windows(_SOURCE_INTERVAL,scope) if task["mode"] == "edit" else []
    if task["mode"] == "edit":
        by_slot = next(b for b in task["bindings"] if b["slot"]=="source_video")
        if isinstance(by_slot.get("source_window"),list):
            edit_windows = [tuple(by_slot["source_window"])]
    if task["mode"] == "edit" or explicit_silence or not task["settings"]["audio"]:
        if set(_UNREQUESTED_VOCAL.findall(joined)) - source_vocals:
            issues.append("unrequested_spoken_line")
    original={}
    for line,names in _line_speakers(task["prompt"]):
        original.setdefault(line,[]).append(names)
    for line,names in _line_speakers(joined):
        if line not in original:
            continue
        prior=original[line]
        allowed={person for group in prior for person in group}
        if names and set(names)<=allowed:
            continue
        if (names and all(prior) and any(all(_confidently_distinct(a,b,task["prompt"])
                for a in allowed) for b in names if b not in allowed)):
            issues.append("explicit_speaker_changed")
        else:
            warnings.append("check_speaker_alignment")
    for i, row in enumerate(rows, 1):
        body = row["prompt"]
        warnings.extend(_language_advice(task,body,i))
        syntax = _protected_view(body, locks)
        if len(body) > 25000:
            issues.append(f"segment_prompt_exceeds_25000:{i}")
        if H3.search(syntax):
            issues.append(f"foreign_h3_protocol:{i}")
        if no_sound and _affirmative(_AUDIBLE,syntax):
            issues.append(f"audible_addition_violates_explicit_silence:{i}")
        if offscreen and _affirmative(_LIPS,syntax):
            issues.append(f"visible_lip_sync_conflicts_with_offscreen_voice:{i}")
        if no_cuts and _affirmative(_CUT,syntax):
            issues.append(f"cut_violates_single_take:{i}")
        declared = [_shot_num(s) for s in _SHOT.findall(syntax)]
        count = task["fixed_shot_count"]
        if count and declared:
            if len(declared) != count or sorted(declared) != list(range(1,count+1)):
                issues.append(f"numbered_shots_conflict_with_fixed_count:{i}")
        elif count > 1:
            warnings.append(f"numbered_shot_boundaries_not_explicit:{i}")
        seconds = task["durations"][i-1]
        windows = _windows(_TIMELINE,syntax)
        if any(a >= b or (seconds != -1 and b > seconds + .0001) for a,b in windows):
            issues.append(f"target_timeline_out_of_bounds:{i}")
        if len(windows) > 1 and any(windows[j][0] < windows[j-1][0] for j in range(1,len(windows))):
            warnings.append(f"review_nonmonotonic_target_timeline:{i}")
        if windows and windows[0][0] > .001 and len(rows)>1:
            warnings.append(f"start_independent_part_at_zero:{i}")
        if len(rows)>1 and i<len(rows) and not row["handoff"]:
            warnings.append(f"missing_handoff_for_next_part:{i}")
        target = task["part_char_targets"][i-1] if task.get("part_char_targets") else task.get("target_chars",0)
        if target and (len(body)<target*.45 or len(body)>target*2):
            warnings.append(f"soft_target_length_mismatch:{i}")
        for k,num,_ in _tags(syntax):
            if not (1 <= num <= counts[k]):
                issues.append(f"unbound_reference:{k}{num}:part{i}")
            elif scoped_refs.get((k,num),i) != i:
                issues.append(f"reference_outside_assigned_part:{k}{num}:part{i}")
            elif task["settings"]["channel"] != "comfy":
                issues.append(f"use_target_reference_dialect:{k}{num}:part{i}")
        for m in CN_TAG.finditer(syntax):
            k = next((k for k,v in CN.items() if m.group().startswith(v)), None)
            if k:
                num = int(m.group(1))
                if not 1 <= num <= counts[k]:
                    issues.append(f"unbound_reference:{k}{num}:part{i}")
                elif scoped_refs.get((k,num),i) != i:
                    issues.append(f"reference_outside_assigned_part:{k}{num}:part{i}")
                elif task["settings"]["channel"] == "comfy":
                    issues.append(f"use_comfy_reference_dialect:{k}{num}:part{i}")
        if task["mode"] == "edit":
            source_ref = next(b["ref"] for b in task["bindings"] if b["slot"] == "source_video")
            if source_ref.lower() not in syntax.lower() or not _EDIT.search(syntax) or not _CHANGE.search(syntax):
                issues.append(f"edit_missing_source_or_requested_change:{i}")
            if re.search(r"audio.only|sound.only|只(?:换|改|替换|修改)(?:声音|音色|音轨|配音|对白)|仅(?:换|改|调整)(?:声音|音色|音轨)", scope, re.I):
                if _affirmative(_VISUAL_CHANGE,syntax):
                    issues.append(f"visual_change_outside_audio_edit:{i}")
            actual = _windows(_SOURCE_INTERVAL, syntax)
            if edit_windows and actual and any(not any(lo<=a<b<=hi for lo,hi in edit_windows) for a,b in actual):
                issues.append(f"explicit_source_edit_time_outside_authorized_window:{i}")
            elif edit_windows and not actual:
                warnings.append(f"source_edit_locator_missing:{i}")
        if task["mode"] in {"extend_forward","extend_backward"}:
            if not re.search(r"接|续|延|前|后|端|开头|结尾|末帧|起始|结[束局]|continue|extend|before|after|begin|end|preced", syntax, re.I):
                warnings.append(f"check_extension_direction:{i}")
        if re.search(r"承接上集|同上集|同上段|as (?:in|seen in) (?:the )?previous (?:part|episode)", syntax, re.I):
            warnings.append(f"non_independent_segment:{i}")
        if re.search(r"(?:成片|全片|总时长).{0,4}\d+\s*秒|(?:画幅|宽高比|aspect ratio)\s*[:：]?\s*\d+\s*[:：]\s*\d+", syntax, re.I):
            warnings.append(f"move_global_specs_outside_prompt:{i}")
        spoken = _UNREQUESTED_VOCAL.findall(body)
        d = task["durations"][i-1]
        if d > 0 and spoken:
            approx = sum(len(re.findall(r"[\u3400-\u9fff]", line))/4.5 + len(re.findall(r"[a-zA-Z]+",line))/2.5 for line in spoken)
            if approx > d:
                warnings.append(f"dialogue_may_not_fit_estimate_without_pauses:{i}")
    return list(dict.fromkeys(issues)), list(dict.fromkeys(warnings))


_SECRET_KEY = re.compile(r"api[_-]?key|password|credential|secret|token$|authorization|cookie|(?:^|_)path$|base64|signed_url|raw_response|endpoint|base_url", re.I)
_PRIVATE_VALUE = re.compile(r"(?:[a-zA-Z]:[/\\]|\\\\[^\\]+\\|/(?:home|Users|mnt|tmp)/|(?:https?|oss)://\S+\?\S+|data:[^;]+;base64,|\b(?:sk-|hf_|ghp_)[A-Za-z0-9_-]{12,}|\bBearer\s+\S+)", re.I)


def _public(value, depth=0):
    if depth > 7:
        return None
    if isinstance(value, str):
        if value in ("https://www.happywan.cn/.well-known/agent-skills/happywan-pe/SKILL.md",
                     "https://www.happywan.cn/.well-known/agent-skills/happywan-clay-render/SKILL.md"):
            return value  # exact published source IDs, not arbitrary endpoints or signed links
        return "[redacted]" if _PRIVATE_VALUE.search(value) else value[:2048]
    if value is None or type(value) in (int, bool):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Mapping):
        return {k: _public(v, depth+1) for k,v in list(value.items())[:256] if isinstance(k,str)
                and not _SECRET_KEY.search(k) and not _PRIVATE_VALUE.search(k)}
    if isinstance(value, (tuple,list)):
        return [_public(x,depth+1) for x in value[:256]]
    return None


def _checked(task, raw):
    rows, post, structured = _parse_response(raw, len(task["durations"]), task)
    for row in rows:
        if re.search(r"\b(?:sk-|hf_|ghp_)[A-Za-z0-9_-]{16,}|\bBearer\s+[A-Za-z0-9_.-]{12,}|data:[^;\s]+;base64,|[?&](?:x-amz-signature|x-oss-signature|signature|access_token)=[^\s&]{8,}",row["prompt"]+"\n"+row["handoff"],re.I):
            raise ContractError("model_output_contains_credential_or_encoded_media")
    for row in rows:
        row["prompt"] = _native_refs(row["prompt"], task)
    issues, warnings = _issues(task, rows)
    if issues:
        raise ContractError(*issues)
    return rows,post,warnings,structured


def quality_feedback(task, raw):
    """Reject hard-invalid text; return *only* deterministic, actionable text advisories.

    Controls do not disable hard checks. Channel warnings, privacy/missing
    metadata and reference slot renumbering cannot be repaired by the LLM.
    """
    _, post, warnings, _ = _checked(task, raw)
    if task["quality_mode"] == "off":
        return ()
    recommendations = [w for w in warnings if w not in task["warnings"]]
    if task["postproduction"] and (not isinstance(post, (str,dict,list)) or not post):
        recommendations.append("requested_postproduction_not_returned")
    return tuple(recommendations)


def build_outputs(task, raw: str, diagnostics=None):
    """Five stable STRING outputs. Semantic uncertainties are warnings, never fabricated measurements."""
    rows,post,warnings,structured = _checked(task,raw)
    if task["quality_mode"] == "off":
        warnings = list(task["warnings"])
    diag = _public(diagnostics or {})
    if not isinstance(diag, dict):
        raise ContractError("diagnostics_must_be_object")
    bindings = []
    evidence = diag.get("media_evidence", {})
    for b in task["bindings"]:
        copy = _public(b)
        state = evidence.get(b["slot"]) if isinstance(evidence, dict) else None
        if isinstance(state, str) and state in EVIDENCE:
            copy["evidence"] = state
        bindings.append(copy)
    selected = task["selected_segment"]
    for i, row in enumerate(rows, 1):
        row.update(index=i, duration=task["durations"][i-1], starts_at=0)
    segment_data = {"schema_version":"happywan-segments/v1","active_part":selected,"segments":rows}
    if task["postproduction"]:
        if not isinstance(post, (dict, list, str)) or not post:
            if task["quality_mode"] != "off":
                warnings.append("requested_postproduction_not_returned")
        else:
            segment_data["postproduction"] = _public(post)
    report = {**diag, "schema_version":"happywan-enhancement-report/v1", "mode":task["mode"],"quality_mode":task["quality_mode"],
              "active_part":selected, "segment_count":len(rows), "errors":[], "warnings":list(dict.fromkeys(warnings+(
                  [x for x in diag["warnings"] if isinstance(x,str)] if isinstance(diag.get("warnings"),list) else []))),
              "downstream_video_submitted":False}
    if task.get("total_chars"):
        report["total_chars_target"] = task["total_chars"]
        report["part_char_targets"] = task["part_char_targets"]
        report["actual_prompt_chars"] = sum(len(row["prompt"]) for row in rows)
    if structured:
        report["shots_per_part"] = task["fixed_shot_count"]
        report["timing_policy"] = "equal_decisecond_boundaries" if task["durations"][0] != -1 else "no_fixed_times"
    return (rows[selected-1]["prompt"], _dump(task["settings"]),
            _dump({"schema_version":"happywan-media-bindings/v1", "bindings":bindings}),
            _dump(segment_data), _dump(report))
