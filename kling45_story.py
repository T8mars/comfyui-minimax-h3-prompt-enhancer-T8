"""Whole-film clocks and authored material. No provider, transport or file access here."""
from __future__ import annotations

import json
import math
import re
from decimal import Decimal as D

from . import kling45_contract as c

_MINUTE = re.compile(rf"(?<![\d.])({c._NUM})\s*(?:分钟|分(?=\s*(?:[0-9零一二两三四五六七八九十]+秒|半))|\s*[- ]?min(?:ute)?s?\b)"
                     rf"(?:\s*({c._NUM})\s*(?:秒|s(?:ec(?:ond)?s?)?\b)|\s*(半))?", re.I)
_HEAD = re.compile(r"(?:^|(?<=[\n。；;]))[ \t　]*(?:第\s*([0-9]{1,3}|[一二两三四五六七八九十百]{1,4})\s*段|"
                   r"(?:part|segment)\s*#?(\d{1,3})\b)\s*[:：、]", re.I)


_PARTS = re.compile(rf"(?:分为|分成|分作|分做|共|拆为|拆成|拆作)\s*({c._NUM})\s*(?:个?段(?:落)?|条(?:提示词|投喂词))|"
                    rf"\b(?:split into |in |make )?(\d+)[ -]+(?:parts|segments|prompts)\b", re.I)
_PER_PART = re.compile(rf"(?:每(?:个)?(?:段|条)(?:提示词)?|each (?:part|prompt|segment))\s*(?:约|为|有|用|:|：|含|分)?\s*"
                       rf"({c._NUM})\s*(?:个?镜头|镜(?!片|面|位)|shots?\b)|"
                       rf"\b(\d+)\s+shots?\s+(?:per|each)\s+(?:part|segment|prompt)\b", re.I)


def _count(text, pattern, limit, name):
    for _, match in c._positive(text, pattern):
        return c.number(c._quantity(match[1] or match[2]), 0, limit, name, integer=True)
    return 0


def duration_hint(plain):
    text = plain.translate(c._NUMERIC_WIDTH)
    for before, match in c._positive(text, _MINUTE):
        prior = text[max(0, match.start()-20):match.start()].strip()
        if re.search(r"(?:第|每段|等|停留|最后|前|后|after|wait|at|for)$", prior, re.I):
            continue
        if re.match(r"\s*(?:后|前|处|时|later\b|into\b)", text[match.end():], re.I):
            continue
        extra = c._quantity(match[2]) if match[2] else (30 if match[3] else 0)
        return c.number(c._quantity(match[1])*60 + extra, 1, 3600, "story duration")
    return c._hint_duration(text)


def _allocate(total, weights, low, high, *, whole=False):
    """Bounded proportional allocation, with exact cumulative rounding and no tiny last remainder."""
    count = len(weights)
    if not count or any(w <= 0 for w in weights):
        raise ValueError("整片各段的时间权重必须大于 0。")
    if not low*count <= total <= high*count:
        raise ValueError(f"整片无法分配：{count} 段，每段需 {low}–{high}。请调整总量或分段数。")
    # Weighted water filling. A cap can make a previously small beat large enough;
    # saturate a bound only on the side forced by the total.
    remaining, result = D(total), [None]*count
    open_ids = list(range(count))
    while open_ids:
        scale = remaining / sum(D(weights[i]) for i in open_ids)
        propose = {i: D(weights[i])*scale for i in open_ids}
        clamp = {i: min(D(high), max(D(low), x)) for i, x in propose.items()}
        if all(low <= x <= high for x in propose.values()):
            for i, x in propose.items():
                result[i] = x
            break
        cap = high if sum(clamp.values()) < remaining else low
        fixed = [i for i in open_ids if clamp[i] == cap]
        if not fixed:
            # Handles exact sums at both limits without depending on Decimal precision.
            fixed = [i for i in open_ids if clamp[i] != propose[i]]
        for i in fixed:
            result[i] = clamp[i]
            remaining -= result[i]
            open_ids.remove(i)
    unit = D(1) if whole or total == int(total) else c.Q
    cursor = D(0)
    edges = [cursor]
    for x in result[:-1]:
        cursor += x
        edges.append(cursor.quantize(unit, rounding=c.ROUND_HALF_UP))
    edges.append(D(total))
    spans = [b-a for a,b in zip(edges, edges[1:])]
    if sum(spans) != total or any(not low <= t <= high for t in spans):
        raise ValueError("Invalid story allocation.")
    return spans


def _text(value, key):
    if not isinstance(value, str) or not value.strip() or c.SENSITIVE.search(value) or "\0" in value:
        raise ValueError(f"事件表 {key} 缺少安全的非空文字。")
    return value.strip()


def _terms(row, key):
    values = row.get(key, [])
    if not isinstance(values, list):
        raise ValueError(f"事件表 {key} 必须是文字列表。")
    values = [_text(x, key) for x in values]
    if len(set(values)) != len(values):
        raise ValueError(f"事件表 {key} 引用重复。")
    return values


def _unique(items):
    if len(dict(items)) != len(items):
        raise ValueError("事件表字段重复 / Duplicate event field.")
    return dict(items)


def turnsheet(raw):
    """Import the Skill's event sheet as data, never as workflow options or media paths."""
    try:
        doc = json.loads(raw, object_pairs_hook=_unique)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("整片事件表 JSON 不完整，或改用普通文字。") from exc
    if not isinstance(doc, dict) or not isinstance(doc.get("events"), list) or not 1 <= len(doc["events"]) <= 600:
        raise ValueError("请粘贴事件表（duration、question、answer、events），不是拍摄订单或 API 参数。")
    total = c.number(doc.get("duration"), 1, 3600, "duration")
    seen, planted, paid = set(), set(), set()
    events, cursor = [], c.ZERO
    for row in doc["events"]:
        if not isinstance(row, dict):
            raise ValueError("事件必须为对象。")
        entry = {k: _text(row.get(k), k) for k in ("id", "action", "result")}
        a, b = [c.number(row.get(k), 0, total, k) for k in ("start", "end")]
        if a != cursor or b <= a or entry["id"] in seen:
            raise ValueError("事件编号须唯一，时间从 0 起连续，不能重叠、留空或倒序。")
        entry.update(start=c.seconds(a), end=c.seconds(b))
        for key in ("after", "plant", "pay"):
            if key in row:
                entry[key] = _terms(row, key)
        give, take = set(entry.get("plant", [])), set(entry.get("pay", []))
        if (not set(entry.get("after", [])) <= seen or give & planted or not take <= planted-paid):
            raise ValueError("事件前因必须在前，伏笔只能埋设一次并在后续事件回收一次。")
        planted.update(give)
        paid.update(take)
        seen.add(entry["id"])
        if row.get("bridge"):
            entry["bridge"] = _text(row["bridge"], "bridge")
        events.append(entry)
        cursor = b
    if cursor != total:
        raise ValueError("事件表末尾必须等于整片时长。")
    meta = {k: _text(doc[k], k) for k in ("title", "continuity", "opening", "inventory") if k in doc}
    if "materials" in doc:
        meta["materials"] = _terms(doc, "materials")[:10]
    if doc.get("part_breaks"):
        breaks = doc["part_breaks"]
        if not isinstance(breaks, list) or len(breaks) > 99:
            raise ValueError("事件表 part_breaks 应为内部切点列表。")
        meta["breaks"] = ",".join(str(c.seconds(c.number(x, 0, total, "part_breaks"))) for x in breaks)
    meta["timed_shots"] = doc.get("source_format") == "timed_shots"
    return dict(**meta, question=_text(doc.get("question"), "question"), answer=_text(doc.get("answer"), "answer"),
                events=events, open_plants=sorted(planted-paid))


def _timeline(brief):
    rows, intro = [], []
    cursor = c.ZERO
    for line in brief.splitlines():
        if not line.strip():
            continue
        mark = c.line_stamp(line)
        if not mark:
            if rows:
                raise ValueError("整片时间稿每行一镜；全局说明写在首镜之前。")
            intro.append(line)
            continue
        a, b = map(c._parse_seconds, mark.groups())
        content = line[mark.end():].lstrip(" \t]】)）:：、,.，")
        if a != cursor or b <= a or b > 3600 or not content or len(rows) >= 600:
            raise ValueError("整片时间稿需从 0 连续递增，每行一镜，最多 600 行。")
        rows.append((a, b, content))
        cursor = b
    return rows, "\n".join(intro) if rows else ""


def _group(rows, count, cuts, *, max_rows=120, exact=False):
    """Jointly choose legal segment boundaries without splitting an authored shot or event."""
    edges = [c.ZERO] + [r[1] for r in rows]
    n, total = len(rows), edges[-1]
    if cuts:
        if any(x not in edges for x in cuts):
            raise ValueError("整片分段点不可切断已定时的镜头或事件。")
        return [edges.index(x) for x in cuts[1:]]
    if any(b-a > 45 for a,b in zip(edges, edges[1:])):
        raise ValueError("单个已定时事件或连续镜头超过 45 秒，请先给出可接续的动作边界。")
    # Minimise duration dispersion for each possible number of deliveries.
    # The first feasible layer wins in auto; there is no padded tail.
    if not 1 <= max_rows <= 120 or (exact and n % max_rows):
        raise ValueError("原稿每行一镜，各段镜数不符。请将每段镜数设为 0。")
    costs = {0: (c.ZERO, [])}
    for depth in range(1, (count or min(100, n))+1):
        nxt = {}
        for i, (cost, path) in costs.items():
            for j in range(i+(max_rows if exact else 1), min(i+max_rows, n)+1):
                length = edges[j]-edges[i]
                if length > 45:
                    break
                if length < 1 or (count and (not count-depth <= n-j <= max_rows*(count-depth)
                                             or not count-depth <= total-edges[j] <= 45*(count-depth))):
                    continue
                score = cost + length*length
                if j not in nxt or score < nxt[j][0]:
                    nxt[j] = score, path+[j]
        if n in nxt and (not count or depth == count):
            return nxt[n][1]
        costs = nxt
        if not costs:
            break
    raise ValueError("现有事件边界无法按时长和镜数分段。请检查每段镜数、条数和时间稿，每段 1–45 秒、最多 120 镜。")


def _part_cuts(raw, total):
    if not raw:
        return []
    marks = c._cut_marks(raw)
    if marks[0] != 0:
        marks.insert(0, c.ZERO)
    if marks[-1] != total:
        marks.append(total)
    if len(marks) > 101 or any(not 1 <= b-a <= 45 for a,b in zip(marks, marks[1:])):
        raise ValueError("story 使用全片分段点，须递增且每段 1–45 秒，最多 100 段。")
    return marks


def _end(text):
    plain = c.unquoted(text)[0]
    stops = list(re.finditer(r"[。！？；\n]|[.!?;](?=\s)", plain.rstrip("。！？；\n")))
    tail = text[stops[-1].end():].strip() if stops else text
    return tail[-200:] or text[-200:]


_SUBSTANCE = re.compile(r"(?P<color>[红橙黄绿青蓝紫黑灰白棕粉]色?)"
                        r"(?P<body>纸|布|纱|绸|绳|线|塑料|橡胶|皮革|玻璃|陶瓷|木板|铁片|钢板|胶带)")
_ITEMS = re.compile(r"(?:道具(?:清单)?[：:]|物件[：:]|材料[：:]|(?:上|里|内|边|中)(?:只有|仅有|有|放着|摆着|放有|摆有))"
                    r"\s*([^。？！；;！\n，,]{3,88})(?=[，,。；！;？\n]|$)")


def fixed_props(plain):
    """Short, explicitly enumerated objects. Never infer a cast list from dialogue."""
    result = []
    for hit in _ITEMS.finditer(plain):
        items = [w.strip() for w in re.split(r"、|以及|[和与及]", hit[1])]
        if 2 <= len(items) <= 10 and all(re.fullmatch(r"[\u3400-\u9fff]{2,10}", w) for w in items):
            result.extend(items)
    return list(dict.fromkeys(result))[:16]


def changed_material(task, text):
    """Narrow *review* signal, not an automatic substitution of a similar word."""
    film = task.get("film")
    if not film or task["quality"] == "off" or not film.get("fixed_props"):
        return False
    permitted = {m[0].replace("色","") for item in film["fixed_props"] for m in _SUBSTANCE.finditer(item)}
    if not permitted:
        return False
    known = {m[0].replace("色","") for m in _SUBSTANCE.finditer(film.get("original_materials", ""))}
    return any(m[0].replace("色","") not in known and any(x[0]==m[0][0] for x in permitted)
               for m in _SUBSTANCE.finditer(c.unquoted(text)[0]))


def material_locks(plain):
    """Explicit one-piece specifications, never guessed identities or ownership."""
    pins = []
    for m in re.finditer(r"(?:唯一的?|仅有的?)?(?:一|1)(?:小|短|薄|长|大|整)?"
                         r"(?:枚|张|颗|截|段|片|卷|封|条|支|把|盏|块|根|瓶|束|朵|粒|只|双|套)"
                         r"([\u3400-\u9fff]{2,10})(?=[，、。；;！!\n]|$)", plain):
        if not re.search(r"镜头|视频|旁白|故事|动作|段落|提示词|对白|短片|时间|镜到底|镜不切", m[1]):
            pins.append(m[0])
    # A long and a short name for the same explicitly sized object are one
    # constraint, not instructions to add two props.
    pins = list(dict.fromkeys(pins))[:10]
    return [s for s in pins if not any(
        len(x)>len(s) and x.startswith(s[:2]) and x.endswith(s[-2:]) for x in pins)]


def check_inventory(task, text):
    """Check only explicit quantities in prose, not metaphor, speech or unnamed props.

    An apparent extra unit is a review signal, never a reason to discard a draft.
    """
    film = task.get("film")
    if (not film or film["source"] != "writer" or not film.get("materials")
            or task["quality"] == "off" or film.get("allow_surplus")):
        return False
    plain = c.unquoted(text)[0]
    for item in film["materials"]:
        match = re.search(r"(?:一|1)(?:小|短|薄|长|大|整)?([枚张颗截段片卷封条支把盏块根瓶束朵粒只双套])(.+)", item)
        if not match:
            continue
        # The modifier and noun must be in the same phrase. Arbitrary gaps
        # turn e.g. "剩余的细线穿过红皮鞋" into another pair of shoes.
        unit, label = match[1], match[2]
        suffixes = [re.escape(label[i:]) for i in range(len(label)-1)]
        name = "(?:" + "|".join(suffixes) + ")"
        measure = "(?:一|1)?(?:小|短|薄|长|大|整)?" + unit
        measure = "(?:" + measure + ")?"
        if re.search(r"(?:剩余|备用|多余|另外一|第二|又一|另一)的?" + measure + name, plain):
            return True
        # A strip does not imply an additional roll, one sheet is not a stack.
        if unit in "枚张颗截段片封支朵粒" and re.search(
                r"(?:一|1|整)(?:大|整)?(?:摞|卷|叠|堆|盒|批)(?:的)?" + name, plain):
            return True
    return False


def _visible_event(item):
    action, result = item["action"], item["result"]
    return action if result in action else action + " " + result


def _authored_review(events):
    for i, event in enumerate(events[1:], 1):
        if not event.get("after"):
            yield {"event": event["id"], "check": "no_cause"}
        if event["result"] == events[i-1]["result"]:
            yield {"event": event["id"], "check": "same_result"}


def prepare(v, task):
    """Return the complete clock for authored stories, or the footprint of an opt-in writer plan."""
    brief, plain = task["brief"], task["plain"]
    if task["operation"] in ("analyze", "revise", "reconstruct"):
        raise ValueError("story 是整片写词。拆片、分析或局改请选 single，避免重新规划已完成的内容。")
    if not brief:
        raise ValueError("请先填写长故事、时间稿或整片事件表。")
    split = c.number(v.get("prompt_count", 0), 0, 100, "prompt_count", integer=True)
    shots = c.number(v.get("shot_count", 0), 0, 120, "shot_count", integer=True)
    explicit = c.number(v.get("duration_seconds", 0), 0, 3600, "duration_seconds")
    requested = (v.get("cut_times") or "").strip()
    story = task["film"] = dict(source="writer", question="", answer="", continuity="", events=[], open_plants=[])
    story["shots_per_part"] = shots
    rows, groups = [], []
    preamble = ""
    if brief.startswith("{"):
        story.update(turnsheet(brief), source="events")
        if not requested and not split:
            requested = story.get("breaks", "")
        rows = [(D(str(x["start"])), D(str(x["end"])), _visible_event(x)) for x in story["events"]]
        task["brief"] = "\n".join(r[2] for r in rows)
        task["plain"], _ = c.unquoted(task["brief"])
        task["locked"] = c._protected(v, task["brief"], task["plain"], None, task["warnings"])
        if story["open_plants"]:
            task["warnings"].append("story_open_setup_review")
    else:
        rows, preamble = _timeline(brief)
        if rows:
            story.update(source="timeline", continuity=preamble, timed_shots=True)
            for i, (a, b, body) in enumerate(rows, 1):
                story["events"].append(dict(id=f"E{i:03d}", start=c.seconds(a), end=c.seconds(b),
                                            action=body, result=_end(body), after=[f"E{i-1:03d}"] if i>1 else []))
        else:
            heads = list(_HEAD.finditer(plain.translate(c._NUMERIC_WIDTH)))
            if heads:
                if len(heads) > 100 or any(c._quantity(m[1] or m[2]) != i for i,m in enumerate(heads, 1)):
                    raise ValueError("请从第 1 段开始顺序编号，一段一条。")
                story.update(source="headings", continuity=brief[:heads[0].start()].strip())
                for i, m in enumerate(heads):
                    body = brief[m.end():heads[i+1].start() if i+1 < len(heads) else None].strip()
                    if not body:
                        raise ValueError("每段需有正文。")
                    groups.append(dict(action=body, result=_end(body), weight=len(body)))
    if not rows:
        text = plain.translate(c._NUMERIC_WIDTH)
        if not groups and not requested and not split:
            split = _count(text, _PARTS, 100, "prompt_count")
        if not shots:
            shots = story["shots_per_part"] = _count(text, _PER_PART, 120, "shot_count")
    inferred = rows[-1][1] if rows else duration_hint(plain)
    if explicit and inferred and explicit != inferred:
        if rows:
            raise ValueError("整片时长和时间稿不一致。交付秒数设为 0 可沿用原稿。")
        task["warnings"].append("duration_control_overrides_brief")
    total = explicit or inferred or D(90)
    if not explicit and not inferred:
        task["warnings"].append("story_assumed_90_seconds")
    if not 1 <= total <= 3600:
        raise ValueError("整片时长须在 1–3600 秒。")
    cuts = _part_cuts(requested, total)
    if cuts:
        if split and split != len(cuts)-1:
            raise ValueError("整片分段点与提示词条数不符，请核对或将条数设为 0。")
        split = len(cuts)-1
    if rows:
        start = 0
        fixed = story.get("timed_shots") or v.get("api_mode") == c.OFFLINE
        for end in _group(rows, split, cuts, max_rows=shots or 120, exact=bool(fixed and shots)):
            block = rows[start:end]
            if len(block)>120:
                raise ValueError("每段最多 120 个时间条目，请增加分段。")
            a, b = block[0][0], block[-1][1]
            if story.get("timed_shots"):
                if shots and shots != len(block):
                    raise ValueError("保留时间稿镜数与切点，请将每段镜数设为 0。")
                groups.append(dict(action="\n".join(r[2] for r in block), result=_end(block[-1][2]),
                                   script=[r[2] for r in block], length=b-a,
                                   cuts=",".join(str(c.seconds(x[1]-a)) for x in block[:-1])))
            else:
                events = story["events"][start:end]
                if shots and len(block) > shots:
                    raise ValueError("分段内的镜数少于定时事件数，请增加镜数或使用自动镜数。")
                groups.append(dict(action="\n".join(x[2] for x in block), result=events[-1]["result"],
                                   length=b-a))
            if story["events"]:
                groups[-1]["event_ids"] = [e["id"] for e in story["events"][start:end]]
                groups[-1]["bridge"] = story["events"][end-1].get("bridge", "")
            start = end
    if groups and split and len(groups) != split:
        raise ValueError("标题段数与分段设置不同，条数设为 0 并清空分段点可按标题拆段。")
    count = len(groups) or split or min(100, math.ceil(total/30))
    if not count <= total <= count*45 or count > 100:
        raise ValueError("整片每条 1–45 秒，最多 100 条，请调整总时长或条数。")
    if count > 1 and task["mode"] in ("first", "last", "first_last"):
        raise ValueError("不同段不可复用同一首尾帧。请使用多参或按段分别提供端点。")
    if not rows and not shots:
        inferred_shots = c._count_brief((story["continuity"] if groups else plain).translate(c._NUMERIC_WIDTH))
        if inferred_shots:
            if inferred_shots < count or inferred_shots > 120*count:
                raise ValueError("全片镜数须能分配至每段（1–120 镜/条）。一镜到底请选单条或明确每条镜数。")
            story["total_shots"] = inferred_shots
    if not groups:
        # Preserve explicit negative and whole-film constraints even if a planner omits one.
        # Do not pass another scene's speech, actions or final image to the current writer.
        story["materials"] = material_locks(plain)
        story["fixed_props"] = fixed_props(plain)
        story["original_materials"] = "、".join(m[0] for m in _SUBSTANCE.finditer(plain))
        story["allow_surplus"] = bool(re.search(r"剩余|备用|多余|另外一|第二|又一|另一|剩下|还剩", plain))
        story["conditions"] = [
            cue.strip() for cue in re.split(
                r"[。；;！!\n]|(?<!\d)\.(?=\s|$)|[，,]\s*(?=只听|无对白|无旁白|不加|不要|禁止|全程|no |without )", plain)
            if len(cue.strip()) <= 180 and
            re.match(r"^\s*(?:不要|禁止|全程|始终|只听|不加|无(?:旁白|对白|文字|字幕|配乐)|"
                     r"no |do not |avoid |without |never |throughout )", cue, re.I)
            and not re.search(r"结尾|最后|第.{1,4}段|only in|in part|at the end", cue, re.I)
        ][:8]
    if not groups and v.get("api_mode") == c.OFFLINE:
        authored = [line.strip() for line in brief.splitlines() if line.strip()]
        needed = shots*count or story.get("total_shots", len(authored))
        if len(authored) != needed or not count <= needed <= count*120:
            raise ValueError("整片离线排版需每镜一行，且每段至少一镜。创作剧情请选择本地 GGUF 或云写词。")
        for i in range(count):
            lines = authored[i*needed//count:(i+1)*needed//count]
            groups.append(dict(action="\n".join(lines), result=_end(lines[-1]), weight=sum(map(len,lines)), script=lines))
        story["source"] = "offline"
    if cuts:
        story["lengths"] = [b-a for a,b in zip(cuts, cuts[1:])]
    elif rows:
        story["lengths"] = [g["length"] for g in groups]
    task.update(total=c.seconds(total), active=c.number(v.get("active_part",1) if count > 1 else 1,
                                                     1, count, "active_part", integer=True))
    story["count"] = count
    if not groups:
        groups = [dict(action="", result="", weight=1) for _ in range(count)]
    assign(v, task, groups)
    return task


def _anchor_events(events, n, offset):
    """A cut may subdivide an event but never move an authored boundary."""
    lengths = [D(str(e["end"])) - D(str(e["start"])) for e in events]
    counts = _allocate(n, lengths, 1, 120, whole=True)
    edges, cues = [], []
    for event, size, length in zip(events, counts, lengths):
        start = D(str(event["start"])) - offset
        count = int(size)
        for i in range(1, count+1):
            edge = (start + length*i/count).quantize(c.Q, rounding=c.ROUND_HALF_UP)
            if edge <= (edges[-1] if edges else 0):
                raise ValueError("事件太短，无法按指定镜数细分。")
            edges.append(edge)
            cue = dict(event_id=event["id"], step=i, steps=count, action=event["action"])
            if i == count:
                cue["end_on"] = event["result"]
            cues.append(cue)
    return ",".join(format(x, "f") for x in edges[:-1]), cues


def assign(v, task, groups):
    """Compile local generation and whole-film delivery time from the *same* boundaries."""
    story = task["film"]
    count = story["count"]
    if len(groups) != count:
        raise ValueError("未取得完整的剧情分段，未发起分镜写作。")
    lengths = story.get("lengths") or _allocate(D(str(task["total"])), [g["weight"] for g in groups], 1, 45)
    target = task["total_chars"]
    budgets = _allocate(target, lengths, 1 if target >= count else 0, max(target, 1),
                        whole=True) if target else [0]*count
    if "total_shots" in story:
        counts = _allocate(story["total_shots"], lengths, 1, 120, whole=True)
    else:
        counts = [story["shots_per_part"]]*count
    parts, offset = [], c.ZERO
    by_id = {event["id"]: event for event in story["events"]}
    for i, (length, group) in enumerate(zip(lengths, groups)):
        script = group.get("script") or []
        n = int(counts[i]) or len(script) or (1 if length <= 8 else min(12, max(2, round(float(length)/6))))
        events = [by_id[k] for k in group.get("event_ids", [])]
        if events and not counts[i]:
            n = max(n, len(events))
        if v.get("api_mode") == c.OFFLINE and not script:
            lines = group["action"].splitlines()
            if events:
                lines = [_visible_event(e) for e in events]
            if counts[i] and len(lines) != n:
                raise ValueError("离线排版沿用原稿，请确保每镜一行或将镜数设为 0。")
            n = len(lines)
            script = group["script"] = lines
        if not 1 <= n <= 120:
            raise ValueError("每条最多 120 镜。")
        if events and not story.get("timed_shots"):
            group["cuts"], group["event_cues"] = _anchor_events(events, n, offset)
        timing = c.clock(length, task["channel"], task["keep"], v.get("trim_start", -1))
        schedule, alignment = c._schedule(timing, n, group.get("cuts",""), controls=None if script else v,
                                          plain=task["plain"], elapsed=offset)
        group["enter"] = groups[i-1]["result"] if i else story.get("opening", "")
        group["audio_in"] = groups[i-1].get("bridge","") if i else ""
        group["locked"] = [word for word in task["locked"] if word in group["action"] or word in group["result"]]
        parts.append(dict(part=i+1, offset=c.seconds(offset), timing=timing, shots=schedule,
                          beat=group, target_chars=int(budgets[i])))
        if alignment:
            parts[-1]["cut_alignment"] = alignment
        offset += length
    # A standalone literal not located in the script still has one owner, never all parts.
    for word in task["locked"]:
        if not any(word in p["beat"]["locked"] for p in parts):
            pos = task["brief"].find(word)
            at = min(count-1, int(max(0,pos)*count/max(1,len(task["brief"])))) if pos >= 0 else count-1
            parts[at]["beat"]["locked"].append(word)
    task["parts"] = parts


def final_action(task):
    """Only an explicit visual endpoint in the output language, never a translation or an instruction."""
    film = task.get("film")
    if not film or film["source"] != "writer" or task["quality"] == "off":
        return ""
    target = film.get("end_on", "")
    if (not target or len(target) < 4 or not c.unquoted(target)[0].strip()
            or re.search(r"(?i)[“”‘’「」\"〈〉《》]|不要|禁止|不许|避免|镜头数|分镜|秒钟?|"
                         r"字幕|旁白|对白|保持原样|提示词|\b(?:do not|avoid|prompt|seconds?|subtitles?)\b", target)):
        return ""
    chinese = bool(re.search(r"[\u3400-\u9fff]", target))
    return target if chinese == (task["language"] == "中文") else ""


def matches_ending(expected, actual):
    # A broad check for the requested visible endpoint, not a semantic verdict.
    concise = lambda s: re.sub(r"[\W_]", "", s.casefold())
    wanted, written = concise(expected), concise(actual)
    if not wanted or wanted in written:
        return True
    if re.search(r"[\u3400-\u9fff]", wanted):
        return wanted[-2:] in written and any(wanted[i:i+2] in written for i in range(len(wanted)-2))
    words = re.findall("[a-z0-9]+", expected.lower())
    return bool(words and words[-1] in written and any(w in written for w in words[:-1] if len(w)>2))


def scoped(task, part):
    """A writer may see this beat, its opening state and invariant design, not future dialogue."""
    beat = part["beat"]
    body = beat["action"]
    if beat["result"] and beat["result"] not in body:
        body += "\n" + beat["result"]
    script = beat.get("script", [])
    locks = [[s for s in beat["locked"] if s in line] for line in script]
    if not script and beat.get("event_cues"):
        locks = []
        for cue in beat["event_cues"]:
            text = (cue["action"] if cue["step"] == 1 else "") + cue.get("end_on", "")
            locks.append([s for s in beat["locked"] if s in text and not any(s in row for row in locks)])
    return dict(task, brief=body, plain=c.unquoted(body)[0], locked=beat["locked"], script=script, row_locks=locks)
