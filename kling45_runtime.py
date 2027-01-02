"""Local/cloud writing for Kling. No Kling credential or generation client here."""
from __future__ import annotations

from contextlib import ExitStack
import hashlib
import json
import math
import re
import secrets

import requests

from . import nodes as host
from . import kling45_contract as contract
from . import kling45_output as output
from . import kling45_media as media
from . import kling45_film as film
from . import kling45_story as story
from .kling45_rules import resolve
from . import kling45_director as director
from .completion_recovery import (
    CompletionRecoveryError, MAX_RECOVERY_TEXT_CHARS, begin_recovery_record, complete_recovery_record, recover_outputs,
    recovery_status,
)
from .happywan_runtime import LOCAL_FIELDS, MODES, _cloud_completion, validate_cloud_media_budget
from .local_qwen_provider import (
    LOCAL_QWEN_API_MODE, LocalQwenProvider, settings_from_values, is_local_qwen_api_mode,
    build_local_multimodal_parts, local_visual_part_budget, local_output_token_budget,
)
from .local_qwen_runtime import AUTO_MMPROJ
from .provider_config import merge_provider_config
from .strata_media import build_strata_media_parts
from .strata_provider import is_strata_mode, require_strata_run

_CACHE_SECRET = secrets.token_bytes(32)


def _fingerprint(v, task, system):
    """Only comparable text plans are eligible for moving the selected part on a normal queue."""
    if not v.get("recovery_slot") or len(task["parts"]) < 2 or task["bindings"]:
        return None
    try:
        comparable = {k: x for k, x in v.items() if k not in ("active_part", "recovery_action", "recovery_slot")}
        data = json.dumps([comparable, system], sort_keys=True, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, RecursionError):
        return None
    return hashlib.blake2s(data.encode("utf-8"), key=_CACHE_SECRET, digest_size=16).hexdigest()


def _group_size(part, v, settings):
    count = len(part["shots"])
    if not settings:
        return min(24, count)
    # Bound both the grammar and the output budget. Never silently shorten a requested list.
    target = part["target_chars"] / count if part["target_chars"] else 0
    item = max(137, (target * (1.45 if v.get("output_language") != "English" else .55) + 62))
    return max(1, min(count, 6 if count >= 12 else 10, int((settings.max_tokens-120)/item)))


def _jobs(v, task, settings):
    if task["operation"] == "analyze":
        return [(task["parts"][0], task["parts"][0]["shots"])]
    result = []
    for part in task["parts"]:
        size = _group_size(part, v, settings)
        groups = math.ceil(len(part["shots"])/size)
        for i in range(groups):
            n = len(part["shots"])
            result.append((part, part["shots"][i*n//groups:(i+1)*n//groups]))
    return result


def _request(stack, v, report, settings, assets, capacity):
    """Open one writing session for all blocks. Media is prepared only once per run."""
    mode = v["api_mode"]
    seed = contract.number(v.get("seed", 0), 0, 2147483647, "seed", integer=True)
    temperature = {"faithful": .2, "balanced": .52, "creative": .78}[
        contract.field(v, "rewrite_mode", "balanced", ("faithful", "balanced", "creative"))]
    parts = []
    if settings:
        if assets:
            parts, details = build_local_multimodal_parts(assets, settings, max_visual_parts=capacity)
            report["visual_parts"] = details["visual_part_count"]
        report["writing_model"] = str(settings.model_filename).replace("\\", "/").split("/")[-1]
        report["output_token_limit"] = settings.max_tokens
        # Enter after the initial text/media preflight, not when merely restoring a result.
        provider = None

        def send(messages, fmt, repair):
            nonlocal provider
            limit = local_output_token_budget(messages, settings, None)
            report["effective_output_limits"].append(limit)
            if provider is None:
                provider = stack.enter_context(LocalQwenProvider(settings, vision=bool(assets)))
            return provider.complete(messages, temperature=.1 if repair else temperature, seed=seed,
                                     max_tokens=limit, require_complete=True, response_format=fmt)
    elif is_strata_mode(mode):
        if assets:
            parts = build_strata_media_parts(assets)
        report["writing_model"] = "Strata"
        def send(messages, fmt, repair):
            return require_strata_run().complete(messages, temperature=.1 if repair else temperature, seed=seed)
    else:
        key, url, upload, name = host._provider_config(mode, v.get("api_key") or "", v.get("openai_base_url") or "")
        model = host._resolve_llm_model(mode, v.get("ai_workshop_model", host.AI_WORKSHOP_DEFAULT_MODEL),
                                        v.get("custom_model") or "")
        if contract.SENSITIVE.search(model) or "://" in model:
            raise ValueError("Invalid writing-model identifier.")
        report["writing_model"] = model
        session = stack.enter_context(requests.Session())
        if assets:
            normalized = [{**x, "value": host._image_at(x["value"], 0)} if x["kind"] == "image" else x for x in assets]
            validate_cloud_media_budget(normalized, any(a["kind"] == "video" for a in normalized))
            if mode == host.OPENAI_API_MODE:
                parts = host._openai_media_plan(normalized, "")
            elif mode == host.AI_WORKSHOP_API_MODE:
                parts = host._inline_media_plan(normalized)
            else:
                parts = host._upload_media_plan(session, key, normalized, upload, name)
        def send(messages, fmt, repair):
            return _cloud_completion(session, key, url, name, model, messages, .1 if repair else temperature,
                                     v.get("provider_request_options"))
    return send, parts


def _offline(task, v, report):
    """No-LLM formatting path for an already authored brief or one line per shot.

    Never stand in for a failed writer or pretend to describe photographs.
    """
    if task["revision"] or task["operation"] in ("analyze", "reconstruct"):
        raise ValueError("T8 Offline 仅排版原稿，拆片和返修请使用写词模型。")
    if "film" in task:
        report["writing_model"] = contract.OFFLINE
        report["warnings"].append("format_only_no_llm_or_visual_analysis")
        return [[dict(camera="", action=line, sound="") for line in p["beat"]["script"]] for p in task["parts"]]
    count = sum(len(p["shots"]) for p in task["parts"])
    source = [task["brief"]] if count == 1 else [x.strip() for x in task["brief"].splitlines() if x.strip()]
    if task["script"]:
        source = task["script"]
    if len(source) != count:
        raise ValueError(f"离线排版需要每镜一行，共 {count} 行。自动创作请使用本地 GGUF 或云端写词。")
    report["writing_model"] = contract.OFFLINE
    report["warnings"].append("format_only_no_llm_or_visual_analysis")
    rows = iter(source)
    return [[dict(camera="", action=next(rows), sound="") for _ in p["shots"]] for p in task["parts"]]


def _messages(system, user, parts):
    content = [{"type": "text", "text": user}, *parts] if parts else user
    return [{"role": "system", "content": system}, {"role": "user", "content": content}]


def _write(v, task, system, report, parts, send, jobs):
    all_rows = [[] for _ in task["parts"]]
    previous, completed = "", ""
    root, base = task, system
    for i, (part, shots) in enumerate(jobs):
        if "film" in root and shots[0]["number"] == 1:
            completed = ""
            task = story.scoped(root, part)
            system = base
            if not (v.get("chapter") or "").strip():
                tips, selection = resolve(task["plain"], "", v.get("skill_mode", "auto"),
                                          local=is_local_qwen_api_mode(v["api_mode"]),
                                          uncertain=contract.unquoted(task["brief"])[1])
                report["director"].setdefault("part_methods", []).append(
                    dict(part=part["part"], source=selection["source"], used=selection["used"]))
                if tips:
                    system += "\nTechnique for this part only, never copy the example:\n" + "\n".join(tips)
        draft = all_rows[part["part"]-1]
        spent = sum(sum(len(s) for s in x.values()) for x in draft)
        keyed = [director.shot_key(s) for s in shots] if director._dense(task, part) else None
        overhead = sum(len(output._stamp(s, task["language"] == "中文"))+1 for s in part["shots"]) if len(part["shots"]) > 1 else 0
        budget = max(1, part["target_chars"]-spent-overhead) if part["target_chars"] else 0
        final = i == len(jobs)-1
        user = director.message(v, task, part, shots, report, previous, remaining_chars=budget, last=final)
        msgs = _messages(system, user, parts)
        fmt = director.format_for(task, len(shots), keyed=keyed)
        report["generation_calls"] += 1
        raw = send(msgs, fmt, False)

        finish = shots[-1]["number"] == len(part["shots"]) if "film" in task else final
        ending = story.final_action(task) if final else ""

        def decode(text):
            result = output.parse_draft(text, task, len(shots), keyed=keyed)
            if report["sound"]["mode"] == "silent":
                for row in result:
                    if "sound" in row:
                        row["sound"] = ""
            restored = output.complete_empty_dialogue(task, result) if finish and not completed else []
            issues = output.issues_for(task, part, result, final=finish, prior=completed, start=shots[0]["number"]-1)
            if "film" in task:
                actions = "\n".join(r["action"] for r in result)
                if story.check_inventory(task, actions):
                    issues.append("story_inventory_review")
                if story.changed_material(task, actions):
                    issues.append("story_material_review")
                if ending and not story.matches_ending(ending, result[-1]["action"]):
                    issues.append("story_ending_review")
            if "film" in task and previous and not completed and result[0]["action"] == previous:
                issues.append("repeated_handoff_review")
            return result, issues, restored

        rows, restored = None, []
        try:
            rows, issues, restored = decode(raw)
        except output.InvalidDraft as exc:
            if task["quality"] != "repair" or report["repair_calls"]:
                raise
            issues = [str(exc)]
        if issues and task["quality"] == "repair" and not report["repair_calls"]:
            report["repair_calls"] = 1
            report["repair_reasons"] = issues
            # Never send raw reasoning or malformed assistant text back to another endpoint.
            retry = user + "\nRevise only these faults. Preserve all valid details. " + contract.encode(issues)
            if "revision_unchanged" in issues:
                retry += ("\n替换内容没有变化。请只写修改后的新动作，体现用户要求的改变，不复述旧动作或时间码。"
                          " Rewrite the target so that the requested physical change is visible.")
            if "story_ending_review" in issues:
                retry += "\nThe last visible action MUST finish on: " + ending
            if "story_material_review" in issues:
                retry += "\n逐字保留原稿列出的物料，不要替换它们的材质：" + contract.encode(task["film"]["fixed_props"])
            if "story_inventory_review" in issues:
                retry += "\n保持原稿的物件数量与单位，去掉多余、备用或消耗后复现的物件。"
            if "repeated_handoff_review" in issues:
                retry += ("\n上一段末镜已经完成。推进到下一个动作，不能重复上一段的最后一镜。 "
                          "Continue with the NEXT action. No repeated transition shot.")
            if "spatial_cue_review" in issues and rows:
                full_text = completed + "\n".join(output._join(row, True) for row in rows)
                retry += ("\n原稿的上下、里外、左右和持物手是硬条件。先确保下列位置词逐字写入对应的 action，不能换成相反位置，不要重复前镜："
                          + contract.encode(output._continuity_pins(task, full_text)))
            if "repeated_dialogue_review" in issues:
                retry += "\nKeep the line once. Remove the repeated utterance from action or sound without altering its words."
            if "replayed_action_review" in issues or "brief_echo_review" in issues:
                if keyed and previous:
                    # A draft copying the handoff must not receive that same
                    # text again. Keep the same shot IDs, prompt and time grid.
                    retry = director.message(v, task, part, shots, report, "", remaining_chars=budget, last=final)
                retry += "\n不要照抄原稿或前面的动作。每个镜头只写这一刻的新动作，整条片的结局只留在真正的末镜。"
            if "reference_as_prop_review" in issues:
                retry += "\n只拍指定主体，不出现参考卡、样板或比对过程。 No physical swatches or comparing samples."
            if "interrupted_action_review" in issues:
                retry += "\n撤回发生在接触之前，灯始终亮着，不出现开关动作或声音。 Keep the light on; no switch movement."
            if rows and not keyed and not any(x in issues for x in (
                    "replayed_action_review", "brief_echo_review", "reference_as_prop_review",
                    "story_material_review", "story_ending_review",
                    "interrupted_action_review", "spatial_cue_review", "repeated_dialogue_review", "revision_unchanged", "repeated_handoff_review", "story_inventory_review")):
                retry += "\nPrior scene data: " + contract.encode(rows)
            if keyed:
                retry += "\nEach action must visibly advance. Give every shot a new visual event; do not replay a phrase."
            try:
                fixed, left, repaired_lines = decode(send(_messages(system, retry, parts), fmt, True))
                if rows is None or set(left) < set(issues):
                    rows, issues, restored = fixed, left, repaired_lines
                    report["repair_outcome"] = "corrected"
                else:
                    report["repair_outcome"] = "kept_first_draft"
            except (RuntimeError, ValueError, requests.RequestException) as exc:
                if rows is None:
                    raise
                report["repair_outcome"] = "kept_first_draft"
                report["warnings"].append("correction_failed:"+type(exc).__name__)
        if "duplicate_shot" in issues:
            raise output.InvalidDraft(f"第 {part['part']} 条第 {shots[0]['number']}–{shots[-1]['number']} 镜发现完整重复镜头，"
                                      "未以重复填满所需镜数。请补充分段动作，或更换写词模型。")
        if "one_take_contains_cuts" in issues:
            raise output.InvalidDraft("要求一镜到底，但写词模型返回了切镜。请简化机位要求，或开启一次修正。")
        if "missing_locked_text" in issues:
            raise output.InvalidDraft("写词模型漏写了指定原句或放错镜头。请检查逐字保留内容，或开启一次修正。")
        # Repair has a single shared request budget. If a writer still
        # substitutes a different ending, return the author's actual beat,
        # not contradictory new camera or sound directions. Never erase
        # speech, protected text, a one-shot scene or a translation.
        if (ending and "story_ending_review" in issues and task["quality"] == "repair"
                and len(part["shots"]) > 1 and not task["locked"]
                and not contract.spoken_words(output._join(rows[-1], task["language"] == "中文"))
                and not any(story.matches_ending(ending, r["action"]) for r in rows[:-1]+draft)):
            rows[-1] = dict(action=ending, camera="", sound="")
            issues = [x for x in issues if x != "story_ending_review"]
            report["warnings"].append("story_author_ending_restored")
        report["warnings"].extend(issues)
        if restored:
            report["restored_script_dialogue_shots"] = restored
            report["warnings"].append("restored_empty_script_dialogue")
        draft.extend(rows)
        if task["operation"] != "analyze":
            previous = rows[-1]["action"][-240:] if keyed else rows[-1]["action"][-550:]
            completed += "\n".join(output._join(row, task["language"] == "中文") for row in rows)+"\n"
    return all_rows


def generate(inputs):
    v = dict(inputs)
    v.setdefault("api_mode", LOCAL_QWEN_API_MODE)
    v.setdefault("local_mmproj", AUTO_MMPROJ)
    v = merge_provider_config(v, v.get("provider_config"), api_mode_map=MODES)
    task, loaded = contract.prepare(v)
    mode = v["api_mode"]
    if mode not in (*host.API_MODES, contract.OFFLINE):
        raise ValueError("Unknown Kling writing provider")
    offline = mode == contract.OFFLINE
    local = is_local_qwen_api_mode(mode)
    strata = is_strata_mode(mode)
    slot = v.get("recovery_slot", "")
    if slot:
        recovery_status(contract.NODE_ID, slot)  # validate slot before doing any work
    settings = settings_from_values(**{k: v[k] for k in LOCAL_FIELDS if k in v}) if local else None
    jobs = _jobs(v, task, settings)
    batches = film.blocks(task, settings)
    planner = film.planning_system(task) if batches else ""
    if not (offline or local) and len(jobs)+len(batches) > 1 and v.get("allow_multiple_calls") is not True:
        if batches:
            raise ValueError(f"整片需 {len(batches)} 次策划和至少 {len(task['parts'])} 次分镜写词。"
                             "请开启「允许多次云端写词」，或选择本地 GGUF。")
        raise ValueError(f"本次需 {len(jobs)} 次写词调用。请开启「允许多次云端写词」，或选择本地 GGUF。")
    report = dict(writing_provider=mode, quality_mode=task["quality"], director_profile=task["profile"],
                  video_generation_calls=0, generation_calls=0, repair_calls=0, effective_output_limits=[],
                  media_evidence={}, warnings=list(task["warnings"]), sound=media.sound(v, task, loaded))
    report["audio_analyzed"] = bool(report["sound"]["measured"])
    report["source_alignment"] = {"script_clock": bool(task["script"]), "locked_phrases": len(task["locked"]),
                                  "shots_with_verbatim_cues": sum(bool(group) for group in task["row_locks"])}
    if any("cut_alignment" in p for p in task["parts"]):
        report["source_alignment"]["cut_alignment"] = [p.get("cut_alignment") for p in task["parts"]]
    system = director.instructions(v, task, report, local)
    fingerprint = _fingerprint(v, task, system)
    if fingerprint:
        try:
            prior = recover_outputs(contract.NODE_ID, slot, 5)
        except CompletionRecoveryError:
            prior = None
        if prior and json.loads(prior[4]).get("plan_key") == fingerprint:
            return output.select_saved(prior, task["active"])
        report["plan_key"] = fingerprint
    capacity = 16
    if settings and loaded and v.get("media_policy") != "description_only":
        required = sum(b["kind"] != "audio" for b in task["bindings"])
        if required:
            part, shots = jobs[0]
            if batches:
                preflight = film._prompt(v, task, report, [f"P{i:02d}" for i in batches[0]], [])
            else:
                scope = story.scoped(task, part) if "film" in task else task
                preflight = director.message(v, scope, part, shots, report, "")
            capacity = local_visual_part_budget(_messages(system, preflight, []), settings,
                                                required_visual_parts=required)
    assets = media.assets_for(v, task, loaded, report, local=local, strata=strata, offline=offline, capacity=capacity)
    if offline:
        drafts = _offline(task, v, report)
    else:
        with ExitStack() as stack:
            send, parts = _request(stack, v, report, settings, assets, capacity)
            if batches:
                def outline(prompt, fmt, repair):
                    return send(_messages(planner, prompt, parts), fmt, repair)
                film.plan(v, task, report, batches, outline)
                jobs = _jobs(v, task, settings)
            drafts = _write(v, task, system, report, parts, send, jobs)
    if "film" in task:
        film.describe(task, report, len(batches))
    result = output.outputs(v, task, drafts, report)
    # Begin/commit only after a complete plan passed all checks. A failed request
    # or a timeout must not displace the previous recoverable result.
    if slot:
        if sum(map(len, result)) <= MAX_RECOVERY_TEXT_CHARS:
            begin_recovery_record(contract.NODE_ID, slot, mode)
            complete_recovery_record(contract.NODE_ID, slot, result)
        else:
            report["warnings"].append("oversized_plan_not_cached")
            result = (*result[:4], contract.encode(report))
    return result
