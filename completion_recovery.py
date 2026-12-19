from __future__ import annotations

from contextvars import ContextVar
from copy import deepcopy
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any

try:
    from .strata_provider import current_strata_run
    from .visual_styles import safe_style_metadata
except ImportError:
    from strata_provider import current_strata_run
    from visual_styles import safe_style_metadata


RECOVERY_ACTION_NORMAL = "normal"
RECOVERY_ACTION_RESTORE = "restore_last"
RECOVERY_TTL_SECONDS = 60 * 60
MAX_RECOVERY_RECORDS = 50
MAX_RECOVERY_TEXT_CHARS = 250_000
_SLOT_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{8,160}$")
_LOCK = threading.RLock()
_H3_OWNER = ContextVar("h3_recovery_owner", default=None)


class CompletionRecoveryError(RuntimeError):
    pass


@dataclass
class RecoveryRecord:
    component: str
    slot: str
    provider: str
    state: str = "started"
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    partial_text: str = ""
    outputs: tuple[str, ...] = ()
    response_id: str = ""
    error_type: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    owner: object | None = field(default=None, repr=False, compare=False)


_RECORDS: OrderedDict[tuple[str, str], RecoveryRecord] = OrderedDict()


def _safe_component(value: Any) -> str:
    component = str(value or "").strip()
    if not component or len(component) > 100 or not re.fullmatch(r"[A-Za-z0-9._-]+", component):
        raise CompletionRecoveryError("Recovery component is invalid.")
    return component


def _safe_slot(value: Any) -> str:
    slot = str(value or "").strip()
    if not slot:
        return ""
    if not _SLOT_PATTERN.fullmatch(slot):
        raise CompletionRecoveryError("Recovery slot is invalid.")
    return slot


def _safe_provider(value: Any) -> str:
    # Provider labels are diagnostic metadata only. Never store URLs or secrets.
    label = str(value or "unknown")
    label = re.sub(r"https?://\S+", "[redacted-url]", label, flags=re.IGNORECASE)
    label = re.sub(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{16,}", "[redacted-key]", label)
    return re.sub(r"[^A-Za-z0-9 ._()/\-\u4e00-\u9fff]", "?", label)[:80]


def _prune_locked(now: float | None = None) -> None:
    current = time.time() if now is None else float(now)
    expired = [key for key, record in _RECORDS.items() if current - record.updated_at > RECOVERY_TTL_SECONDS]
    for key in expired:
        _RECORDS.pop(key, None)
    while len(_RECORDS) > MAX_RECOVERY_RECORDS:
        _RECORDS.popitem(last=False)


def safe_director_metadata(values: Any) -> dict[str, Any]:
    if not isinstance(values, dict):
        return {}
    allowed = {
        "director_skill": {"continuous_combat", "high_density_combat", "cinematic_gunfight", "ning_wenwu", "drama_scene", "situational_drama", "zhenzhen_pov", "wushu_combat", "rabbit_dance"},
        "director_revision": {"1.0.0"},
        "authoring_revision": {"1.0.0"},
        "output_language": {"中文", "English"},
        "output_mode": {"普通增强 / Normal", "Prompt Relay 编排", "Seedance 2.0"},
    }
    result = {key: values[key] for key, options in allowed.items()
              if isinstance(values.get(key), str) and values[key] in options}
    if result.get("director_skill") not in {"drama_scene", "situational_drama", "zhenzhen_pov"}:
        result.pop("authoring_revision", None)
    count = values.get("effective_shot_count")
    if isinstance(count, int) and not isinstance(count, bool) and 0 <= count <= 20:
        result["effective_shot_count"] = count
    if "director_skill" not in result:
        result = {}
    # Camera selection is independent of the scene Skill. All four fields must
    # be valid; a partial block must not admit unrelated diagnostic strings.
    camera_allowed = {
        "combat_camera_mode": {"auto", "strong"},
        "combat_camera_continuity": {"follow", "prefer_continuous"},
        "combat_camera_impact": {"natural", "stylized"},
        "combat_camera_revision": {"1.0.0"},
    }
    if all(isinstance(values.get(key), str) and values[key] in options
           for key, options in camera_allowed.items()):
        result.update({key: values[key] for key in camera_allowed})
    # An emotion strategy is independent of a scene Skill. Never admit a
    # partial/arbitrary payload or a source path from the connected config.
    if values.get("emotion_strategy") == "tudou_emotion" and values.get("emotion_revision") == "1.0.0":
        result.update({"emotion_strategy": "tudou_emotion", "emotion_revision": "1.0.0"})
    if values.get("storyboard_strategy") == "v20_storyboard" and values.get("storyboard_revision") == "1.0.0":
        result.update({"storyboard_strategy": "v20_storyboard", "storyboard_revision": "1.0.0"})
    marker = values.get("h3_visual_marker")
    marker_codes = {"hand_drawn_unobserved", "hand_drawn_declared", "overlap", "shared_actor_color",
                    "shared_role", "shared_target", "small_marker", "marker_also_keyframe"}
    if (type(marker) is dict and marker.get("revision") == "1.0.0"
            and marker.get("status") == "enhancer_reference_matched"
            and type(marker.get("picture")) is int and 1 <= marker["picture"] <= 11
            and type(marker.get("marker_count")) is int and 2 <= marker["marker_count"] <= 64
            and type(marker.get("relation_count")) is int and 1 <= marker["relation_count"] <= 128
            and marker.get("downstream_verified") is False and marker.get("semantic_verified") is False
            and type(marker.get("warning_codes")) is list and len(marker["warning_codes"]) <= len(marker_codes)
            and all(type(code) is str and code in marker_codes for code in marker["warning_codes"])):
        result["h3_visual_marker"] = {key: marker[key] for key in ("revision", "status", "picture",
            "marker_count", "relation_count", "downstream_verified", "semantic_verified")}
        result["h3_visual_marker"]["warning_codes"] = sorted(set(marker["warning_codes"]))
    hybrid_keys = ("h3_task", "h3_family", "hybrid_revision", "hybrid_picture_count", "hybrid_video_count")
    pictures, videos = values.get("hybrid_picture_count"), values.get("hybrid_video_count")
    if (values.get("h3_task") == "Hybrid" and values.get("h3_family") == "reference_six"
            and values.get("hybrid_revision") == "1.0.0"
            and type(pictures) is int and 1 <= pictures <= 11
            and type(videos) is int and 0 <= videos <= 3):
        result.update({key: values[key] for key in hybrid_keys})
    speech = values.get("speech_reference")
    if (isinstance(speech, dict) and all(isinstance(speech.get(key), str) for key in ("schema_version", "purpose", "source", "status"))
            and speech.get("schema_version") == "t8-speech-reference/v1"
            and speech.get("purpose") in {"reference", "keep_dialogue"}
            and speech.get("source") in {"provided_plain", "provided_subtitle", "provided_json", "provided_confucius", "strata_audio", "strata_video"}
            and speech.get("status") in {"complete", "partial", "no_track", "silence", "no_speech", "unavailable"}
            and type(speech.get("cue_count")) is int and 0 <= speech["cue_count"] <= 10000
            and type(speech.get("timed")) is bool and type(speech.get("requires_review")) is bool):
        # Never persist subtitle text, role names, model paths, arbitrary errors
        # or raw provenance in recovery/diagnostics.
        result["speech_reference"] = {key: speech[key] for key in (
            "schema_version", "purpose", "source", "status", "cue_count", "timed", "requires_review")}
    result.update(safe_style_metadata(values))
    return result


def safe_quality_metadata(values: Any) -> dict[str, Any]:
    """Strict finite diagnostic vocabulary. No arbitrary prompt/error strings."""
    if not isinstance(values, dict):
        return {}
    results = {"checked", "corrected", "candidate_rejected", "correction_failed_draft_kept",
               "budget_exhausted_draft_kept", "protocol_repair_failed_draft_kept",
               "check_failed_draft_kept", "cleanup_failed_draft_kept"}
    modes = {"保持原样 / Off", "质量检查 / Check", "质量纠正（最多追加1次） / Repair"}
    codes = {"empty_prompt", "h3_missing_core_fields", "h3_field_order", "h3_missing_first_shot", "shot_sequence",
             "shot_count_mismatch", "h3_shot_timecode", "non_monotonic_timecodes", "duration_budget", "h3_alignment",
             "h3_unexpected_prefix", "h3_unavailable_asset", "h3_undefined_reference", "h3_retention_marker",
             "h3_duplicate_definition", "h3_retention_missing", "h3_vocal_language", "h3_missing_speaker",
             "h3_speaker_identity", "semantic_exact_text_missing", "h3_extra_dialogue", "h3_visible_text_changed",
             "h3_dialogue_source_changed", "h3_vocal_wrong_layer", "h3_diegetic_music_layer", "h3_descriptive_language",
             "relay_invalid_authoring", "seedance_h3_protocol_leak", "h3_hybrid_inputs",
             "h3_hybrid_anchor_roles", "h3_hybrid_anchor_tracking", "h3_hybrid_summary",
             "speech_missing_words", "speech_wrong_order", "speech_word_count", "speech_reference_copied",
             "speech_description_language", "speech_invalid_output", "speech_relay_invalid", "speech_role_mismatch",
             "speech_extra_words", "speech_vocal_language_changed", "speech_native_dialogue", "h3_marker_literal_missing"}
    unchecked = {"physical_plausibility", "rendered_video_quality", "semantic_ownership_wait_and_ending",
                 "descriptive_language", "alignment_duration", "shot_count", "relay_compilation",
                 "relay_semantic_equivalence", "contract_check", "vocal_language",
                 "hybrid_pixel_and_transition_semantics", "hybrid_resolved_asset_roles"}
    result = {}
    for key, vocabulary in (("result", results), ("quality_mode", modes)):
        if isinstance(values.get(key), str) and values[key] in vocabulary:
            result[key] = values[key]
    for key, limit in (("correction_calls", 1), ("protocol_edits", 3)):
        value = values.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= limit:
            result[key] = value
    for key, vocabulary in (("issue_codes", codes), ("unchecked", unchecked)):
        if isinstance(values.get(key), list):
            result[key] = list(dict.fromkeys(v for v in values[key] if isinstance(v, str) and v in vocabulary))[:40]
    return result if "result" in result or "quality_mode" in result else {}


def _superseded(component, slot, record):
    # The H3 writer is synchronous per execution context. Keep only its
    # opaque token, never a reference to the text after cache eviction.
    active = _H3_OWNER.get()
    return (active is not None and active[:2] == (component, slot)
            and (record is None or record.owner is not active[2]))


def begin_recovery_record(component: Any, slot: Any, provider: Any, *, metadata: Any = None) -> bool:
    component_name = _safe_component(component)
    slot_name = _safe_slot(slot)
    if not slot_name:
        return False
    run = current_strata_run()
    owner = None
    if component_name == "MiniMaxH3PromptEnhancerT8":
        # Strata may commit the deferred begin on its HTTP thread. Pass
        # the same token in a private copy, outside persisted metadata.
        owner = metadata.get(_H3_OWNER) if isinstance(metadata, dict) else None
        if owner is None:
            owner = object()
        _H3_OWNER.set((component_name, slot_name, owner))
        if run is not None and not run.committing_recovery:
            metadata = dict(metadata) if isinstance(metadata, dict) else {}
            metadata[_H3_OWNER] = owner
    if run is not None and not run.committing_recovery:
        run.defer_recovery(component_name, slot_name, provider, metadata)
        return True
    record = RecoveryRecord(component=component_name, slot=slot_name, provider=_safe_provider(provider),
                            metadata=safe_director_metadata(metadata), owner=owner)
    with _LOCK:
        _prune_locked()
        key = (component_name, slot_name)
        _RECORDS[key] = record
        _RECORDS.move_to_end(key)
        _prune_locked()
    return True


def checkpoint_recovery_text(
    component: Any,
    slot: Any,
    text: Any,
    *,
    complete: bool = False,
    response_id: Any = "",
) -> None:
    component_name = _safe_component(component)
    slot_name = _safe_slot(slot)
    if not slot_name:
        return
    value = str(text or "")
    if len(value) > MAX_RECOVERY_TEXT_CHARS:
        value = value[-MAX_RECOVERY_TEXT_CHARS:]
    with _LOCK:
        record = _RECORDS.get((component_name, slot_name))
        if record is None or _superseded(component_name, slot_name, record):
            return
        record.partial_text = value
        record.response_id = str(response_id or "")[:160]
        record.state = "stream_complete" if complete else "streaming"
        record.updated_at = time.time()


def complete_recovery_record(component: Any, slot: Any, outputs: Any) -> bool:
    component_name = _safe_component(component)
    slot_name = _safe_slot(slot)
    if not slot_name:
        return False
    values = tuple(str(value) for value in outputs)
    if not values:
        return False
    run = current_strata_run()
    if run is not None:
        run.commit_recovery()
    with _LOCK:
        record = _RECORDS.get((component_name, slot_name))
        if _superseded(component_name, slot_name, record):
            return False
        if record is None:
            record = RecoveryRecord(component=component_name, slot=slot_name, provider="unknown")
            _RECORDS[(component_name, slot_name)] = record
        if sum(len(value) for value in values) > MAX_RECOVERY_TEXT_CHARS:
            # Recovery is optional and must never turn a successfully generated
            # provider result into a node failure merely because it is unusually
            # large. Keep only redacted status metadata in this case.
            record.outputs = ()
            record.partial_text = ""
            record.state = "unavailable_oversize"
            record.error_type = ""
            record.updated_at = time.time()
            _RECORDS.move_to_end((component_name, slot_name))
            _prune_locked()
            return False
        record.outputs = values
        record.partial_text = ""
        record.state = "completed"
        record.error_type = ""
        record.updated_at = time.time()
        _RECORDS.move_to_end((component_name, slot_name))
        _prune_locked()
    return True


def mark_recovery_ambiguous(component: Any, slot: Any, error: BaseException) -> None:
    component_name = _safe_component(component)
    slot_name = _safe_slot(slot)
    if not slot_name:
        return
    with _LOCK:
        record = _RECORDS.get((component_name, slot_name))
        if record is None or _superseded(component_name, slot_name, record):
            return
        record.state = "ambiguous_partial" if record.partial_text else "ambiguous_no_checkpoint"
        record.error_type = type(error).__name__[:80]
        record.updated_at = time.time()


def mark_recovery_failed(component: Any, slot: Any, error: BaseException) -> None:
    component_name = _safe_component(component)
    slot_name = _safe_slot(slot)
    if not slot_name:
        return
    run = current_strata_run()
    if run is not None and (component_name, slot_name) not in run.started_recovery:
        return
    with _LOCK:
        record = _RECORDS.get((component_name, slot_name))
        if record is None or record.state.startswith("ambiguous") or _superseded(component_name, slot_name, record):
            return
        record.state = "failed"
        record.error_type = type(error).__name__[:80]
        record.updated_at = time.time()


def _h3_output_mode(record: RecoveryRecord) -> str | None:
    # Normal stores just the prompt. Relay stores six values including the
    # frame count. Director metadata is optional and cannot identify the shape.
    if record.component == "MiniMaxH3PromptEnhancerT8" and record.state == "completed":
        return {1: "normal", 6: "relay"}.get(len(record.outputs))
    return None


def recover_outputs(component: Any, slot: Any, expected_count: int) -> tuple[str, ...]:
    component_name = _safe_component(component)
    slot_name = _safe_slot(slot)
    if not slot_name:
        raise CompletionRecoveryError("No recovery slot is configured for this node.")
    with _LOCK:
        _prune_locked()
        record = _RECORDS.get((component_name, slot_name))
        if record is None:
            raise CompletionRecoveryError("No in-memory result exists for this node. Run it once before using recovery.")
        if record.state != "completed" or len(record.outputs) != int(expected_count):
            mode = _h3_output_mode(record)
            if mode and expected_count in (1, 6):
                label = "Prompt Relay 编排" if mode == "relay" else "普通增强 / Normal"
                raise CompletionRecoveryError(
                    f"上次结果仍在，请将输出模式切回「{label}」再恢复。 / Switch output mode to {label} to restore the saved result."
                )
            if record.state == "ambiguous_partial":
                raise CompletionRecoveryError(
                    "Only an incomplete stream checkpoint is available. It was not returned as a final result to avoid silently using truncated output."
                )
            if record.state == "ambiguous_no_checkpoint":
                raise CompletionRecoveryError(
                    "The upstream result is unknown and no response bytes reached ComfyUI. Recovery cannot resubmit because the provider has no idempotent lookup API."
                )
            raise CompletionRecoveryError("The most recent run has no complete recoverable result.")
        return tuple(record.outputs)


def recovery_status(component: Any, slot: Any) -> dict[str, Any]:
    component_name = _safe_component(component)
    slot_name = _safe_slot(slot)
    if not slot_name:
        return {"state": "unconfigured", "recoverable": False, "partial_chars": 0}
    with _LOCK:
        _prune_locked()
        record = _RECORDS.get((component_name, slot_name))
        if record is None:
            return {"state": "missing", "recoverable": False, "partial_chars": 0}
        mode = _h3_output_mode(record)
        return {
            "state": record.state,
            **({"h3_output_mode": mode} if mode else {}),
            "recoverable": record.state == "completed" and bool(record.outputs),
            "partial_chars": len(record.partial_text),
            "response_id_present": bool(record.response_id),
            "age_seconds": max(0, round(time.time() - record.updated_at)),
            "memory_only": True,
            "error_type": record.error_type,
            **({"creation_metadata": deepcopy(record.metadata)} if record.metadata else {}),
        }


def clear_recovery_records() -> None:
    with _LOCK:
        _RECORDS.clear()
        _H3_OWNER.set(None)


__all__ = [
    "CompletionRecoveryError",
    "RECOVERY_ACTION_NORMAL",
    "RECOVERY_ACTION_RESTORE",
    "begin_recovery_record",
    "checkpoint_recovery_text",
    "clear_recovery_records",
    "complete_recovery_record",
    "mark_recovery_ambiguous",
    "mark_recovery_failed",
    "recover_outputs",
    "recovery_status",
]
