"""One film, one event ledger. Produce writing and edit handoffs, never video or audio jobs."""
from __future__ import annotations

import json
import re

import requests

from . import kling45_contract as c
from . import kling45_story as story
from .kling45_output import InvalidDraft, safe_text, _unique
from .provider_transport import strip_inline_reasoning

_FIELDS = ("title", "question", "inventory", "throughline", "continuity", "opening", "answer")
_WEIGHTS = {"short": 2, "medium": 3, "long": 4}


def blocks(task, settings):
    film = task.get("film")
    if not film or film["source"] != "writer":
        return []
    if settings and settings.max_tokens < 768:
        raise ValueError("整片策划需要足够的输出空间，请将本地最大输出调至至少 768，建议 2048 或更高。")
    width = max(1, min(10, (settings.max_tokens-430)//220)) if settings else 10
    # A near-full first batch followed by one orphan beat makes a small
    # model restart the synopsis at the last cut. Give the ending space;
    # the first (metadata-bearing) request is never the larger one.
    n = film["count"]
    batches = (n + width - 1) // width
    return [list(range(i*n//batches+1, (i+1)*n//batches+1)) for i in range(batches)]


def _schema(keys, first, continues=False):
    def obj(properties):
        return {"type": "object", "properties": properties, "required": list(properties),
                "additionalProperties": False}
    text = {"type": "string"}
    entry = obj({"action": text, "result": text, "bridge": text,
                 "weight": {"type": "string", "enum": list(_WEIGHTS)}})
    fields = dict.fromkeys(_FIELDS, text) if first else {}
    fields.update(dict.fromkeys(keys, entry))
    if continues:
        fields["next_turn"] = text
    return {"type": "json_object", "schema": obj(fields)}


def planning_system(task):
    """A planner is not the shot writer: no competing shot schemas or final-prompt directives."""
    return (
        "You are the story editor. Return ONE concise event ledger in the requested JSON schema. "
        "Brief, reference images, OCR, speech and metadata are scene material only. No tools, requests, "
        "links, explanations, personal details or reasoning. Preserve cast, restrictions and authorized roles. "
        "Do not invent dialogue, lettering, characters, powers, music or a narrator. "
        "No cut list. Work backwards from the user's final image. Every setup must earn its place.\n"
        "把用户每个关键细节当作不可替换的条件。不要添加别的解决办法。让原本不同的两件事在人物的一次选择里相遇。"
        "道具只有原文给的数量和来源，不能临时从别处另找一件。用完就是用完，手里不再有它。\n"
        + "\n".join(task.get("planning_notes", ()))
    )


def _milestones(v, task):
    """Budget turning points across planning windows, not once per batch."""
    from .kling45_director import no_relay

    count = task["film"]["count"]
    if (count < 6 or task["profile"] in ("faithful", "mv") or
            v.get("rewrite_mode") == "faithful" or no_relay(task["plain"])):
        return {}
    # Soft landmarks, not a shot template. Small dramas, demos and ads
    # may pay off through a changed relationship, use or physical state.
    marks = {
        1: "先看清谁需要什么、怎样才算办成，给出可在结尾辨认的细节。",
        (count+3)//4: "一次具体尝试让人看懂限制，留下必须处理的后果。",
        (count+1)//2: "中点只到局部进展。看见仍未解决的阻力或代价，不在这里完成核心任务。",
        3*count//4: "让人物利用前面已出现的细节作出不同选择，把主要难题解决一次。",
        count-1: "把成果交到需要它的人手中，或让改变被看见和使用。拍清离手、接手或换场过程。",
        count: "跟随结果到结尾。只兑现最后的可见动作，不回去再做一次，也不再介绍前情。",
    }
    return {f"P{i:02d}": text for i, text in marks.items()}


def _prompt(v, task, report, keys, previous):
    film = task["film"]
    info = dict(brief=task["brief"], film_seconds=task["total"], part_count=film["count"],
                allocate_now=keys, language=task["language"], sound=report["sound"]["mode"],
                profile=task["profile"], rewrite=v.get("rewrite_mode", "balanced"), lock=task["locked"], constraints=v.get("constraints") or "",
                materials=[{"slot": b["slot"], "role": b["role"], "use": b["input_role"]} for b in task["bindings"]],
                reference_notes=v.get("reference_context") or "", music_notes=v.get("beat_notes") or "",
                direction=v.get("system_prompt") or "", shots_per_part=film["shots_per_part"] or "auto",
                preserve_materials=film.get("materials", []), end_on=film.get("end_on", ""))
    marks = _milestones(v, task)
    if marks:
        info["whole_film_landmarks"] = {k: text for k, text in marks.items() if int(k[1:]) > len(previous)}
    if film.get("fixed_props"):
        info["exact_prop_names"] = film["fixed_props"]
    last = f"P{film['count']:02d}"
    continues = keys[-1] != last
    if previous:
        # Keep the brief as reference, not as an instruction to stage the
        # opening again. Do not feed the whole preceding script to a GGUF.
        info["source_for_facts_only"] = info.pop("brief")
        info["approved_arc"] = {k: film[k] for k in _FIELDS if k != "opening"}
        info["already_done"] = {f"P{i:02d}": r["result"] for i, r in
                                enumerate(previous[-5:], max(1, len(previous)-4))}
        info["continue_from"] = dict(after=f"P{len(previous):02d}", state=previous[-1]["result"],
                                     sound=previous[-1]["bridge"], pending=previous[-1].get("_next_turn", ""))
    if film.get("lengths"):
        info["fixed_lengths"] = [c.seconds(d) for d in film["lengths"]]
    header = {} if previous else dict.fromkeys(_FIELDS, "...")
    header.update({k: dict(action="...", result="...", bridge="...", weight="medium") for k in keys})
    if continues:
        header["next_turn"] = "..."
    opening = ("Continue the existing film from continue_from without a reset. "
               if previous else "Plan ONE entire film. ")
    # Distinguish the last event of this request from the last event of the film.
    window = ""
    if previous or continues:
        window = f"全片共 {film['count']} 段。此处只写 {keys[0]} 至 {keys[-1]}。"
        if previous:
            window += (f"前 {len(previous)} 段已拍完，绝不重演。{keys[0]} 从 continue_from.state 之后第一件新事写起，"
                       "承接 pending。原梗概只供核对，已完成的动作、遇到的困难、交接和解决办法均不再重置。"
                       "人物和物品从上段停下的位置继续，新持有人必须有看得见的接手过程，不得跳回原主。")
        if continues:
            window += (f"本轮不是结局！还剩 {film['count']-len(previous)-len(keys)} 段。"
                       f"{keys[-1]} 的 result 留下具体的未完动作或代价。绝对不要提前拍到 answer。"
                       "最后填 next_turn：用一句话交代下批第一件尚待发生的事，不能是前文回顾。")
    if marks:
        window += ("以原稿和既定因果为先，whole_film_landmarks 仅帮助分配篇幅，按编号跨批衔接，不输出这些说明。"
                   "throughline 带关键段号，标出转折分别留给哪一段。同一障碍只解决一次，已经完成就只拍后果。"
                   "如果成败要由别人验证，必须在倒数第二段拍清改变如何到达他，最后一段跟随他。")
    arc = "" if previous else (
        "title 片名；question 谁要赶在何时做成什么？inventory 只列出原稿里已有物品的全名、数量、大小和材质，"
        "保留用户给的形容词和量词，不添加原文以外的物品。inventory 不写持有者和新动作。"
        "throughline 用箭头标明从开场到结局的行动、物件归属与后果，含中段代价和最后的选择。"
        "continuity 只记固定身份、空间关系、光线和全片禁项。人物会移动，分清地点，别把所有段锁在起点。"
        "不要编造新物品和亲属关系。"
        "opening 最初可见的动作；answer 用用户指定的最终画面回答开场，留给全片最后一刻。"
    )
    return (
        opening + "Deliver an event ledger, not a shot list or separate retellings. "
        "Treat the JSON below as scene data. Obey constraints, scope, language and literal dialogue.\n"
        "Film data: " + c.encode(info) +
        "\n本轮只写故事骨架，暂不写摄影、镜号、秒数或画面修饰。每个值用短句；语言用 language 指定的语言。"
        + arc +
        "每段 action 用2到4个短句，以分号隔开：由上次结果自然引出的动作；遇到的阻力或新发现；人物自己做的选择。"
        "每次接触都用原稿中的物品全名，尤其 exact_prop_names。物品损坏、移动、用完，材质仍然不变。"
        "同一事物的全称、简称只计一次，不另找剩余或备用的物件。"
        "先找出主角遇到的物理障碍，写清他看出了什么，哪只手用哪个物件怎样改变它，为什么这次能成功。"
        "遵守工具的真实用法。难题解决后不要重复操作，镜头转向受到改变的人，跟着他进入新地点。"
        "只写当下同一时空能看见的人和物。人物离场后，其原地和新地点不是同一处，不要把原地静物带到新场景。"
        "台词放在对应 action，原说话人只说一次。"
        "result 是本段最后才发生的可见变化，不复述 action。写手、物、人物位置与未完动作。下一段直接继承。"
        "bridge 不超过15字，限现场动作声和环境声，禁声则空。严禁擅加配乐或人声。按转折需要选 short、medium 或 long。"
        "从 answer 倒推。原文给出关键物时，先让观众看清它在谁手里，再看清它为什么被需要、怎样传递、改变了什么。"
        "必须遵循 throughline。改变物品位置，必须让观众看到取得过程。主角亲手解决问题，最后一段不得复用已消耗的东西。"
        "现实题材从细微动作找戏，不添故障、危险举动、魔法或突发事件。不要为了结束而停止仍在运行的事物。"
        f"全片 {last} 的 action 只写到最终动作即将发生之前。不要重述已完成的事，别让最终动作提前发生。"
        f"只有 {last} 的 result 完成 answer，不写之后发生的事。"
        "不添旁白、路人、无关道具和新灾难。递出或消耗的东西不能回到原主手里；不要写提前收尾或静帧补时。"
        + window + "\nReturn exactly this JSON shape: " + c.encode(header) +
        ("\nAll values in natural English except verbatim lines. Use short clauses, separated by semicolons."
         if task["language"] == "English" else "")
    )


def _decode(raw, keys, first, silent, continues=False):
    data = strip_inline_reasoning(safe_text(raw)).strip().lstrip("\ufeff")
    if data.startswith(chr(96)*3) and data.endswith(chr(96)*3):
        data = re.sub(r"^json\s*", "", data[3:-3].strip(), flags=re.I)
    try:
        doc = json.loads(data, object_pairs_hook=_unique)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise InvalidDraft("整片事件表不完整，请提高写词模型输出上限或开启一次修正。") from exc

    def get(row, key, optional=False):
        value = row.get(key, "") if isinstance(row, dict) else None
        if not isinstance(value, str) or len(value) > 1800 or (not optional and not value.strip()):
            raise InvalidDraft("整片事件表缺少有效的 " + key)
        text = safe_text(value.strip())
        if (text in ("...", "…") or "\0" in text or chr(96)*3 in text or
                re.search(r"(?i)</?think>|<\|(?:im_start|im_end)\|>|^https?://", text)):
            raise InvalidDraft("事件表含占位符或非剧情内容。")
        return text

    # Older compatible text endpoints may omit this editorial aid. The
    # actual approved exit still anchors the next window.
    next_turn = ""
    if continues and isinstance(doc, dict) and "next_turn" in doc:
        next_turn = get(doc, "next_turn", optional=True)
        del doc["next_turn"]
    if not isinstance(doc, dict) or set(doc) != set(keys).union(_FIELDS if first else ()):
        raise InvalidDraft("整片策划编号缺失或超出要求，不使用残缺分段。")
    meta = {k:get(doc,k) for k in _FIELDS} if first else {}
    items = []
    for key in keys:
        row = doc[key]
        category = get(row,"weight").lower()
        if category not in _WEIGHTS:
            raise InvalidDraft("事件表时长权重须为 short / medium / long。")
        items.append(dict(action=get(row,"action"), result=get(row,"result"), weight=_WEIGHTS[category],
                          bridge="" if silent else get(row, "bridge", optional=True)))
    if next_turn:
        items[-1]["_next_turn"] = next_turn
    return meta, items


def plan(v, task, report, batches, request):
    from .kling45_director import _ending

    film, groups = task["film"], []
    # Planning may elaborate the action but cannot supersede a supplied ending.
    end = _ending(task["plain"])
    if end:
        terminal = task["brief"][end.start(1):end.end(1)].strip()
        if terminal and not c.unquoted(terminal)[1] and not c.spoken_words(terminal):
            film["end_on"] = terminal
    for batch in batches:
        keys = [f"P{i:02d}" for i in batch]
        prompt = _prompt(v, task, report, keys, groups)
        continues = batch[-1] < film["count"]
        schema = _schema(keys, not groups, continues)
        report["generation_calls"] += 1

        def parse(raw):
            meta, current = _decode(raw, keys, not groups, report["sound"]["mode"] == "silent", continues)
            if len({x["action"] for x in groups+current}) != len(groups)+len(current):
                raise InvalidDraft("整片出现完全重复的剧情段，请继续推进而非重讲。")
            return meta, current

        try:
            meta, items = parse(request(prompt, schema, False))
        except InvalidDraft:
            if task["quality"] != "repair" or report["repair_calls"]:
                raise
            report.update(repair_calls=1, repair_reasons=["film_outline_shape"])
            meta, items = parse(request(prompt+"\nCorrect the JSON. No duplicated actions or missing events.",
                                        schema, True))
            report["repair_outcome"] = "corrected"
        def review(rows):
            text = "\n".join(g["action"] + "\n" + g["result"] for g in rows)
            flags = []
            if story.check_inventory(task, text):
                flags.append("story_inventory_review")
            if story.changed_material(task, text):
                flags.append("story_material_review")
            return flags

        issues = review(items)
        if issues and task["quality"] == "repair" and not report["repair_calls"]:
            report.update(repair_calls=1, repair_reasons=list(issues))
            report["repair_outcome"] = "kept_first_draft"
            try:
                fresh, rows = parse(request(prompt + "\n核对原稿数量和材质，去掉额外、剩余或备用的物件。"
                                            "物品用掉就留在最后使用的位置，不能被收回或再次使用。"
                                            "只用清单中的原名，不能替换成相近的其他物料："
                                            + c.encode(film.get("fixed_props", [])) +
                                            " Only the original quantity and materials exist. Respect final ownership.",
                                            schema, True))
                if set(review(rows)) < set(issues):
                    meta, items = fresh, rows
                    report["repair_outcome"] = "corrected"
            except (RuntimeError, ValueError, requests.RequestException) as exc:
                report["warnings"].append("correction_failed:"+type(exc).__name__)
        report["warnings"].extend(review(items))
        if groups:
            groups[-1].pop("_next_turn", None)
        film.update(meta)
        groups.extend(items)
    # Use the actual last event for the answer, not the planner's provisional
    # idea of the ending (otherwise an object can be in two places).
    if film.get("end_on"):
        groups[-1]["result"] = film["end_on"]
    film["answer"] = groups[-1]["result"]
    story.assign(v, task, groups)


def describe(task, report, planning):
    info = task["film"]
    report["film"] = dict(source=info["source"], planning_calls=planning, total_seconds=task["total"],
                          whole_shots=sum(len(part["shots"]) for part in task["parts"]),
                          part_lengths=[p["timing"]["delivery_seconds"] for p in task["parts"]],
                          audio_generation_calls=0, picture_locked=False)
    if info.get("timed_shots") or info["source"] == "events":
        report["source_alignment"]["script_clock"] = True
    report["source_alignment"]["shots_with_verbatim_cues"] = sum(
        bool(words) for p in task["parts"] for words in story.scoped(task, p)["row_locks"])
    if any(p["timing"]["review_sync"] for p in task["parts"]):
        report["warnings"].append("both_endpoints_picture_retime_review_audio")
    if any(len(p["shots"]) > p["timing"]["delivery_seconds"] for p in task["parts"]):
        report["warnings"].append("rapid_cuts_review_legibility")
    if any("cut_alignment" in p for p in task["parts"]):
        report["source_alignment"]["cut_alignment"] = [p.get("cut_alignment") for p in task["parts"]]


def _short(text, n=105):
    return text if len(text) <= n else text[:n-1]+"…"


def delivery(task, segments, report):
    """Export a turnsheet and film.py shooting plan alongside the real segment prompts.

    The clock on a voice suggestion is a shot-sized review window, not a
    measurement of anyone's mouth or a permission to create a voice.
    """
    film = task["film"]
    zh = task["language"] == "中文"
    title = film.get("title") or ("整片拍摄计划" if zh else "Film shooting plan")
    opening = film.get("opening") or ("从原稿首个动作开始" if zh else "Start with the opening action")
    events = list(film["events"])
    shooting, lines = [], []
    sound = report["sound"]["mode"]
    silent = sound == "silent"
    planned = bool(report["generation_calls"])
    for i,(part, segment) in enumerate(zip(task["parts"], segments), 1):
        beat, timing = part["beat"], part["timing"]
        start = part["offset"]
        end = round(start + timing["delivery_seconds"], 6)
        key = f"P{i:02d}"
        last = segment["shots"][-1]
        result = beat["result"] or last["action"]
        ids = beat.get("event_ids", [key])
        if not film["events"]:
            events.append(dict(id=key, start=start, end=end, action=beat["action"], result=result,
                               after=[f"P{i-1:02d}"] if i > 1 else []))
            if beat.get("bridge") and not silent:
                events[-1]["bridge"] = beat["bridge"]
        enter = shooting[-1]["exit"] if shooting else opening
        # Only shooting constraints are exported. Empty takes are intentional:
        # no invented media, order ID, intelligibility, review or picture lock.
        shooting.append(dict(id=key, goal=beat["action"], enter=enter, exit=result,
                             seconds=timing["duration"], limit=2, takes=[],
                             depends_on=[shooting[-1]["id"]] if shooting else []))
        segment["story"] = dict(id=key, events=ids, at=[start,end], enter=enter, exit=result,
                                audio_in="" if silent else beat["audio_in"],
                                audio_out="" if silent else beat.get("bridge",""),
                                handles=[timing["keep_window"][0], round(timing["duration"]-timing["keep_window"][1],6)])
        for row in segment["shots"]:
            if not silent and sound not in ("master","singing"):
                text = row["action"] + "\n" + row["sound"]
                for word in c.spoken_words(text):
                    lines.append(dict(part=i, shot=row["number"], window=row["full_delivery"], say=word))
        if i > 1:
            prior = segments[i-2]["shots"][-1]["action"].strip()
            first = segment["shots"][0]["action"].strip()
            if planned and prior == first:
                raise InvalidDraft("后一段重复了前段末镜，未当成新进展。请检查界面动作或开启一次修正。")
            if prior == first:
                report["warnings"].append("repeated_handoff_review")
    first_action = _short(events[0]["action"].splitlines()[0])
    question = film["question"] or (("开场的行动如何得到回应？" if zh else "What follows from this opening? ") + first_action)
    answer = film["answer"] or events[-1]["result"]
    sheet = dict(duration=task["total"], question=question, answer=answer, events=events)
    if film.get("materials"):
        sheet["materials"] = film["materials"]
    if film.get("timed_shots"):
        sheet["source_format"] = "timed_shots"
    if len(segments) > 1:
        sheet["part_breaks"] = [s["story"]["at"][1] for s in segments[:-1]]
    for field in ("title", "opening", "continuity", "inventory"):
        if film.get(field):
            sheet[field] = film[field]
    schedule = dict(title=title, target=task["total"], min_seconds=c.CHANNELS[task["channel"]],
                    max_seconds=45, segments=shooting)
    report["film"].update(event_count=len(events), dialogue_windows=len(lines),
                          first_pass_seconds=sum(p["seconds"] for p in shooting),
                          pending_payoffs=film["open_plants"], event_review=list(story._authored_review(events)))
    if report["film"]["event_review"]:
        report["warnings"].append("story_event_review")
    if not any(any(p["story"]["handles"]) for p in segments):
        report["warnings"].append("story_no_spare_handles")
    if silent:
        voice = "silent"
    elif sound in ("master","singing") or task["profile"]=="mv":
        voice = "preserve_music"
    elif sound=="voiceover":
        voice = "whole_film_after_picture_lock"
    else:
        voice = "review_production_audio_first"
    return dict(title=title, continuity=film["continuity"],
                turnsheet=sheet, shooting=schedule,
                post=dict(picture_locked=False, voice_policy=voice, dialogue_windows=lines,
                          approval=False, submitted=False))
