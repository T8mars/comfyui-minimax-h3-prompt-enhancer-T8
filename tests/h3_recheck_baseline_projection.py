"""Undo only reviewed H3 recovery, language, native-output and Relay validation changes.

Freeze both ends of the LF-normalized delta, then run all preceding source and
AST comparisons as before. No extra Git ref, checkout or runtime dependency.
"""
from hashlib import sha256


# The two language-only call sites and their closure are already reversed below.
_REVIEWED = "2c9d19405cf68bba1ad695ea19973988933ef79aab66a69d6c925fb1ac2b0f0a"
_PREVIOUS = "7999ea78c52390018f7aed51dd17c54412f31f610740e573a39835b868c6e4c2"

# (first reviewed line, number of reviewed lines, exact original text).
# Use bottom-up order when applying so earlier offsets remain unchanged.
_REVERSE_HUNKS = (
    (23, 1, '                             normalize_quality, normalize_creation, creation_instruction, repair_shot_timecodes)\n'),
    (25, 1, ''),
    (28, 1, '                            normalize_quality, normalize_creation, creation_instruction, repair_shot_timecodes)\n'),
    (30, 1, ''),
    (93, 1, '    from .h3_prompt_relay import NORMAL, RELAY, relay_instruction, compile_relay_response, relay_language_sections\n'),
    (95, 1, '    from h3_prompt_relay import NORMAL, RELAY, relay_instruction, compile_relay_response, relay_language_sections\n'),
    (117, 1, ''),
    (155, 1, ''),
    (599, 8, ''),
    (1771, 1, ''),
    (1773, 1, '        field_matches = list(re.finditer(rf"(?m)^{re.escape(field)}:\\s*", text))\n'),
    (1822, 7, '        return needs_local_language_repair(text, language)\n'),
    (1839, 2, ''),
    (1965, 9, ''),
    (1981, 2, (
        '        duration_seconds = float(duration_seconds) if relay_config else int(duration_seconds)\n'
        '    except (TypeError, ValueError) as error:\n'
    )),
    (1985, 2, (
        '        description_word_target = int(description_word_target or 0)\n'
        '    except (TypeError, ValueError) as error:\n'
    )),
    (2132, 0, (
        '            if progress_callback:\n'
        '                progress_callback("media_prepared", asset_count=len(media_plan))\n'
    )),
    (2167, 2, ''),
    (2173, 1, '                response_text = provider.complete(\n'),
    (2177, 1, '                )\n'),
    (2194, 1, '                        response_text = provider.complete(\n'),
    (2196, 1, '                        )\n'),
    (2200, 2, (
        '                elif quality_mode == QUALITY_OFF and (needs_speech_language_repair(response_text, effective_local_language) if speech_reference is not None else needs_local_language_repair(response_text, effective_local_language)):\n'
        '                    response_text = provider.complete(\n'
    )),
    (2209, 1, '                    )\n'),
    (2213, 1, '                    complete=lambda correction: provider.complete(correction, temperature=0.1, seed=int(seed)),\n'),
    (2226, 1, '                        return provider.complete(correction, temperature=0.1, seed=int(seed))\n'),
    (2271, 0, (
        '        if progress_callback:\n'
        '            progress_callback("media_prepared", asset_count=len(media_plan))\n'
    )),
    (2303, 2, ''),
    (2306, 1, '        response_text = _request_completion(\n'),
    (2318, 1, '        )\n'),
    (2335, 1, '                response_text = _request_completion(\n'),
    (2341, 1, '                )\n'),
    (2344, 2, (
        '        elif quality_mode == QUALITY_OFF and (needs_speech_language_repair(response_text, effective_cloud_language) if speech_reference is not None else needs_local_language_repair(response_text, effective_cloud_language)):\n'
        '            response_text = _request_completion(\n'
    )),
    (2362, 1, '            )\n'),
    (2365, 1, '            complete=lambda correction: _request_completion(\n'),
    (2368, 1, '                recovery_component=recovery_component, recovery_slot=recovery_slot, temperature_override=0.1),\n'),
    (2380, 1, '                complete=lambda correction: _request_completion(\n'),
    (2383, 1, '                    recovery_component=recovery_component, recovery_slot=recovery_slot, temperature_override=0.1),\n'),
    (2398, 8, ''),
    (2749, 1, '        if recovery_action == RECOVERY_ACTION_RESTORE:\n'),
    (2759, 1, '        return visual_styles.consumer_fingerprint(color_style_config, creator_style_config, recovery_action)\n'),
    (2842, 1, '        if str(recovery_action or RECOVERY_ACTION_NORMAL) == RECOVERY_ACTION_RESTORE:\n'),
    (2850, 14, (
        '            duration_seconds = float(relay_duration_seconds or duration_seconds)\n'
        '            relay_config = {"event_count": int(relay_event_count), "time_ranges": str(relay_time_ranges or "")}\n'
    )),
    (2958, 18, (
        '        begin_recovery_record("MiniMaxH3PromptEnhancerT8", recovery_slot, api_mode, **({"metadata": metadata} if metadata else {}))\n'
        '        diagnostic = DiagnosticsRun("MiniMaxH3PromptEnhancerT8", api_mode, 4)\n'
    )),
    (3015, 1, '                progress_callback=diagnostic.advance,\n'),
    (3034, 2, '            mark_recovery_failed("MiniMaxH3PromptEnhancerT8", recovery_slot, error)\n'),
    (3038, 2, '        complete_recovery_record("MiniMaxH3PromptEnhancerT8", recovery_slot, outputs if relay_enabled else (result,))\n'),
)


_RELAY_REVIEWED = "edd70b99dd42412c65b59bc0f04c5ed6e82bf0d5b1de5d0d48525a04ade88cab"
_RELAY_PREVIOUS = "247dfe4440669d143f0d6be363513a06b2197f99213b6df63d82a90c79140bc6"
_RELAY_HUNKS = (
    (17, 4, ''),
    (23, 4, ''),
    (34, 0, (
        '_BASIC_FIELDS = (\n'
        '    "integrated_multimodal_description", "overall_soundscape", "non_diegetic_music",\n'
        ')\n'
        '_REFERENCE_FIELDS = (\n'
        '    "subject_definitions", "summary", "retention_analysis", "detailed_description",\n'
        '    "overall_soundscape", "non_diegetic_music",\n'
        ')\n'
    )),
    (37, 1, ''),
    (48, 3, ''),
    (145, 1, 'Task: {task}. Requested duration: {duration:g} seconds; delivery: {delivery} frames\n'),
    (189, 28, ''),
    (218, 1, '    raw = _nonempty(text, "response").strip()\n'),
    (220, 1, (
        '        fence = re.fullmatch(r"```(?:json)?[ \\t]*\\r?\\n([\\s\\S]*?)\\r?\\n```", raw, re.IGNORECASE)\n'
        '        if fence is None:\n'
        '            raise _error("Malformed JSON code fence; return exactly one JSON object.")\n'
        '        raw = fence.group(1)\n'
    )),
    (222, 1, '        result = json.loads(raw, object_pairs_hook=_pairs, parse_constant=_invalid_constant)\n'),
    (249, 1, 'def _native(value: Any, task: str) -> str:\n'),
    (254, 4, (
        '    recognized = tuple(dict.fromkeys((*_BASIC_FIELDS, *_REFERENCE_FIELDS))) if task == HYBRID else fields\n'
        '    pattern = re.compile(r"^[ \\t]*(" + "|".join(recognized) + r")[ \\t]*:", re.MULTILINE)\n'
        '    matches = list(pattern.finditer(native))\n'
    )),
    (264, 43, ''),
    (342, 2, '    native = _native(data["native_prompt"], task)\n'),
    (351, 0, '    authoring_warnings = []\n'),
)


def _project(source, reviewed, previous, hunks, name):
    source = source.replace("\r\n", "\n")
    if sha256(source.encode("utf-8")).hexdigest() != reviewed:
        raise AssertionError(f"Unreviewed {name} change before H3 recheck projection")
    lines = source.splitlines(keepends=True)
    for first, count, original in reversed(hunks):
        start = first - 1
        lines[start:start + count] = original.splitlines(keepends=True)
    restored = "".join(lines)
    if sha256(restored.encode("utf-8")).hexdigest() != previous:
        raise AssertionError(f"H3 recheck projection no longer restores the exact previous {name}")
    return restored


def project_h3_recheck(source):
    return _project(source, _REVIEWED, _PREVIOUS, _REVERSE_HUNKS, "nodes.py")


def project_relay_validation(data):
    return _project(data.decode("utf-8"), _RELAY_REVIEWED, _RELAY_PREVIOUS,
                    _RELAY_HUNKS, "h3_prompt_relay.py").encode("utf-8")
