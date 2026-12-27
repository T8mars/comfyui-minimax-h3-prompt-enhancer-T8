"""Apply only the reviewed global text and candidate fixes to frozen planner sources.

Never read the live module here: both historical comparisons must still
detect any unreviewed change, including whitespace and widget order.
"""


def allow_global_text_fixes(source):
    text = source.decode("utf-8").replace("\r\n", "\n")
    replacements = (
        ('if not str(data.get("global_continuity_brief") or "").strip():',
         'if not isinstance(data.get("global_continuity_brief"), str) or not data["global_continuity_brief"].strip():'),
        ('if not str(data.get("global_prompt") or "").strip():',
         'if not isinstance(data.get("global_prompt"), str) or not data["global_prompt"].strip():'),
        ('    required_anchors: Sequence[str] = (),\n'
         ') -> tuple[str, str, str, str]:',
         '    required_anchors: Sequence[str] = (),\n'
         '    concept: str = "",\n'
         ') -> tuple[str, str, str, str]:'),
        ('    global_brief = str(data.get("global_continuity_brief") or (text if not data else "")).strip()',
         '    global_brief = data.get("global_continuity_brief", text if parsed is None else "")\n'
         '    if not isinstance(global_brief, str) or not global_brief.strip():\n'
         '        global_brief = concept\n'
         '        report["global_continuity_brief_source"] = "input_concept"\n'
         '    global_brief = global_brief.strip()'),
        ('Return exactly one JSON object. These top-level keys cannot be renamed:',
         'Write global_continuity_brief as a nonempty string of shared visual and sound constraints, not an object.\n'
         'Return exactly one JSON object. These top-level keys cannot be renamed:'),
        ('            _required_literal_anchors(project_state, anchors),\n'
         '        )\n'
         '        report = json.loads(outputs[3])',
         '            _required_literal_anchors(project_state, anchors),\n'
         '            concept=concept,\n'
         '        )\n'
         '        report = json.loads(outputs[3])'),
        ('Return exactly one JSON object with global_prompt and shots only.',
         'Write global_prompt as a nonempty standalone string describing the shared subject, setting, motion and sound across the shots. Do not copy the empty schema placeholder.\n'
         'Return exactly one JSON object with global_prompt and shots only.'),
        ('        global_prompt = str(data.get("global_prompt") or (result.text if not data else "")).strip()',
         '        global_prompt = data.get("global_prompt", result.text if parsed is None else "")'),
        ('                "known_invalidated_stages": project_state.get("invalidated_stages", [])}\n'
         '        block_message = _contract_block_message(meta, contract_failure_policy)',
         '                "known_invalidated_stages": project_state.get("invalidated_stages", [])}\n'
         "        # Preserve the user's concept on the warning path; validation and\n"
         '        # optional blocking still reflect the original, incomplete response.\n'
         '        if not isinstance(global_prompt, str) or not global_prompt.strip():\n'
         '            global_prompt = concept\n'
         '            meta["global_prompt_source"] = "input_concept"\n'
         '        global_prompt = global_prompt.strip()\n'
         '        block_message = _contract_block_message(meta, contract_failure_policy)'),
        # Typed candidate text and optional local-only decoding constraints.
        ('from .strata_media import build_strata_media_parts',
         'from .strata_media import build_strata_media_parts\n'
          'from .creative_candidates import CANDIDATE_HINTS, candidate_format, candidate_payload, music_text, prompt_text'),
        ('    max_output_tokens: int = 3072,',
         '    max_output_tokens: int = 3072,\n'
          '    local_candidates: tuple[int, str] | None = None,'),
        ('            text_messages = _messages(system, user)',
         '            local_format = None\n'
          '            if local_candidates:\n'
          '                local_format = candidate_format(*local_candidates)\n'
          '                hint = CANDIDATE_HINTS.get(local_candidates[1])\n'
          '                if local_format and hint:\n'
          '                    system += "\\n" + hint\n'
          '            text_messages = _messages(system, user)'),
        ('                    seed=int(seed),\n'
          '                )\n'
          '            return CompletionResult(text=text, provider="Local llama.cpp GGUF")',
         '                    seed=int(seed),\n'
          '                    **({"response_format": local_format} if local_format is not None else {}),\n'
          '                )\n'
          '            return CompletionResult(text=text, provider="Local llama.cpp GGUF")'),
        ('def _normalize_candidates(text: str, count: int, provider: str)',
         'def _normalize_candidates(text: str, count: int, provider: str, concept: str = "")'),
        ('    parsed = _extract_json(text)\n'
         '    data = dict(parsed) if isinstance(parsed, Mapping) else {}\n'
         '    candidates = data.get("candidates") if isinstance(data.get("candidates"), list) else []\n'
         '    normalized = []',
         '    data, wrapped = candidate_payload(FENCE_RE.sub("", text.strip()), _extract_json)\n'
         '    candidates = data.get("candidates") if isinstance(data.get("candidates"), list) else []\n'
         '    normalized = []'),
        ('    for index, item in enumerate(candidates[:count], 1):\n'
         '        if isinstance(item, Mapping):\n'
         '            prompt = str(item.get("prompt") or item.get("concept") or item.get("output") or "").strip()',
         '    for item in candidates:\n'
         '        if len(normalized) >= count:\n'
         '            break\n'
         '        prompt = prompt_text(item)\n'
         '        if not prompt:\n'
         '            continue\n'
         '        index = len(normalized) + 1\n'
         '        if isinstance(item, Mapping):'),
        ('        elif str(item).strip():\n'
         '            normalized.append({',
         '        else:\n'
         '            normalized.append({'),
        ('    if not normalized:\n'
          '        normalized = [{\n'
          '            "candidate_index": 1,\n'
          '            "name": "上游原始方案",\n'
          '            "creative_axis": "unparsed",\n'
          '            "prompt": text.strip(),\n'
          '            "strengths": [], "risks": ["上游未返回结构化候选，已保留非空原文。"],\n'
          '            "soft_scores": _local_candidate_scores(text.strip()),',
         '    if not normalized:\n'
          '        data = {}\n'
          '        fallback = concept if wrapped else text.strip()\n'
          '        warning = "候选结构不完整，已保留原始创意。" if wrapped else "上游未返回结构化候选，已保留非空原文。"\n'
          '        normalized = [{\n'
          '            "candidate_index": 1,\n'
          '            "name": "上游原始方案",\n'
          '            "creative_axis": "unparsed",\n'
          '            "prompt": fallback,\n'
          '            "strengths": [], "risks": [warning],\n'
          '            "soft_scores": _local_candidate_scores(fallback),'),
        ('            max_output_tokens=1536,\n'
          '        )\n'
          '        payload, prompts = _normalize_candidates(result.text, count, result.provider)',
         '            max_output_tokens=1536,\n'
          '            local_candidates=(count, "prompt"),\n'
          '        )\n'
          '        payload, prompts = _normalize_candidates(result.text, count, result.provider, concept)'),
        ('        output = str(item.get("prompt") if isinstance(item, Mapping) else item).strip()',
         '        output = prompt_text(item)'),
        ('            max_output_tokens=(1536 if operation in MUSIC_LAB_MODES[:3] else 1024),',
         '            max_output_tokens=(1536 if operation in MUSIC_LAB_MODES[:3] else 1024),\n'
          '            local_candidates=((count, "caption" if operation == MUSIC_LAB_MODES[1] else "lyrics")\n'
          '                              if operation in MUSIC_LAB_MODES[:2] else None),'),
        ('        parsed = _extract_json(result.text)\n'
         '        data = dict(parsed) if isinstance(parsed, Mapping) else {}\n'
         '        raw_candidates = data.get("candidates") if isinstance(data.get("candidates"), list) else []',
         '        data, wrapped = candidate_payload(FENCE_RE.sub("", result.text.strip()), _extract_json)\n'
         '        raw_candidates = data.get("candidates") if isinstance(data.get("candidates"), list) else []'),
        ('        for index, item in enumerate(raw_candidates[:count], 1):\n'
         '            if not isinstance(item, Mapping):\n'
         '                continue\n'
         '            output = str(item.get(field) or item.get("output") or "").strip()\n'
         '            if output:\n'
         '                candidates.append({',
         '        if not raw_candidates and field in data:\n'
         '            raw_candidates = [data]\n'
         '        for item in raw_candidates:\n'
         '            if len(candidates) >= count:\n'
         '                break\n'
         '            if not isinstance(item, Mapping):\n'
         '                continue\n'
         '            output = music_text(item.get(field), field) or music_text(item.get("output"), field)\n'
         '            if output:\n'
         '                index = len(candidates) + 1\n'
         '                candidates.append({'),
        ('        if operation == MUSIC_LAB_MODES[3]:\n'
         '            selected = lyrics\n'
         '        elif candidates:\n'
         '            selected = str(candidates[0][field])\n'
         '        else:\n'
         '            selected = result.text.strip()',
         '        fallback = ""\n'
         '        if operation == MUSIC_LAB_MODES[3]:\n'
         '            selected = lyrics\n'
         '        elif candidates:\n'
         '            selected = candidates[0][field]\n'
         '        else:\n'
         '            selected = result.text.strip()\n'
         '            if not selected or wrapped:\n'
         '                # A failed edit must not turn the whole response object into lyrics.\n'
         '                selected = caption if field == "caption" else lyrics\n'
         '                if not selected:\n'
         '                    raise CreativeSuiteError(f"音乐候选没有可用的 {field} 内容，未将 JSON 作为正文输出。")\n'
         '                fallback = "source_" + field'),
        ('            "local_text_qa": local_qa,\n'
         '        }\n'
         '        payload = {',
         '            "local_text_qa": local_qa,\n'
         '        }\n'
         '        if fallback:\n'
         '            qa_report["fallback"] = fallback\n'
         '        payload = {'),
    )
    for before, after in replacements:
        if text.count(before) != 1:
            raise AssertionError(f"Historical planner clause changed: {before}")
        text = text.replace(before, after, 1)
    return text.encode("utf-8")
