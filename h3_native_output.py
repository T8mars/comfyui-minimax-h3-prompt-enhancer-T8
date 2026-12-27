"""Normalize H3 video responses only. Relay has a different JSON contract."""
import json
import re

if __package__:
    from .h3_quality import BASE_FIELDS, REF_FIELDS, SHOT_RE, alignment_sentence, mask_literals, sections
    from .h3_hybrid import is_reference_task
else:
    from h3_quality import BASE_FIELDS, REF_FIELDS, SHOT_RE, alignment_sentence, mask_literals, sections
    from h3_hybrid import is_reference_task


_FENCE = re.compile(r"```(?:json)?(.*)```", re.I | re.S)
_H3_KEYS = frozenset((*BASE_FIELDS, *REF_FIELDS, "enhanced_prompt", "native_prompt"))
_JSON_MEMBER = re.compile(r'\s*("(?:\\.|[^"\\])*")\s*:')
_END = re.compile(r"</think\s*>", re.I)
_START = re.compile(r"<think(?:\s[^>]*)?>", re.I)


def mask_response_literals(text):
    """Use identical marker positions in cloud transport and final H3 parsing."""
    return mask_literals(text)


def _contains_h3_object(text, visible):
    # Check all keys, not just the first. Only unquoted delimiters count:
    # a JSON example on a sign or spoken aloud is part of the user's prompt.
    depth = 0
    for token in re.finditer(r"[{},]", visible):
        if token[0] == "}":
            depth = max(0, depth - 1)
            continue
        if token[0] == "{":
            depth += 1
        if depth:
            key = _JSON_MEMBER.match(text, token.end())
            if key:
                try:
                    name = json.loads(key[1])
                except ValueError:
                    continue
                if name.lower() in _H3_KEYS:
                    return True
    return False


def _unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("H3 returned duplicate JSON fields.")
        result[key] = value
    return result


def _verify_unicode(value):
    # json.loads accepts isolated UTF-16 surrogates. They fail after a paid
    # response, when ComfyUI serializes the result or sends it over a socket.
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("H3 returned invalid Unicode in the final prompt.") from None


def _check_other_envelopes(payload, visible):
    if re.search(r"```(?:json\b|\s*\{)", visible, re.I):
        raise ValueError("H3 returned an ambiguous fenced JSON block.")
    # Do not misclassify [Shot 1], time ranges or ordinary quoted dialogue.
    if not payload.startswith(("[", '"')):
        return
    try:
        raw = json.loads(payload)
        if isinstance(raw, str) and re.match(r"^\s*(?:\{|\[\s*\{)", raw):
            raw = json.loads(raw)
    except (ValueError, RecursionError):
        return
    if isinstance(raw, (list, dict)):
        raise ValueError("H3 expected a single field object, not an array or nested JSON string.")


_TRANSLATED_SHOT = re.compile(r"\[\s*镜头\s*(\d+)\s*\]")
_TRANSLATED_FIRST = re.compile(
    r"(?:对于|对)?目标视频[，,]\s*在\s*0(?:\.0+)?\s*秒处[，,]\s*<Picture 1>\s*"
    r"[（(]来自\s*\[(?:镜头|Shot)\s*1\][）)]\s*被完整引用[。.]\s*"
)


def _corrected_fields(obj, repair, field_names, task_type, duration):
    """Handle the *language repair* editor echoing its own request envelope."""
    if not repair or not isinstance(obj, dict) or set(obj) != {"target_descriptive_language", "draft_to_correct"}:
        return obj
    original, language = repair
    target = {"中文": "简体中文", "English": "English"}.get(language)
    edited = obj["draft_to_correct"]
    if not target or obj["target_descriptive_language"] != target or not isinstance(edited, str):
        return obj
    before, after = sections(original), sections(edited)
    if any(tuple(s.name for s in parts) != tuple(field_names) for parts in (before, after)):
        return obj

    # Never use a translated preamble as input to the downstream alignment
    # parser, and never silently drop unrelated leading text or reasoning.
    prefix = edited[:after[0].start].strip()
    body_field = "detailed_description" if "detailed_description" in field_names else field_names[0]
    original_body = next(s.value for s in before if s.name == body_field)
    original_shots = SHOT_RE.findall(mask_response_literals(original_body))
    aligned = alignment_sentence(task_type, float(duration), len(original_shots))
    if prefix and prefix != aligned and not (task_type == "I2VA" and _TRANSLATED_FIRST.fullmatch(prefix)):
        return obj

    values = {part.name: part.value for part in after}
    body = values[body_field]
    # Translate control tokens only, not a [镜头 2] printed on a sign.
    pieces, offset = [], 0
    for match in _TRANSLATED_SHOT.finditer(mask_response_literals(body)):
        pieces.extend((body[offset:match.start()], f"[Shot {match[1]}]"))
        offset = match.end()
    values[body_field] = "".join(pieces) + body[offset:]
    if SHOT_RE.findall(mask_response_literals(values[body_field])) != original_shots:
        return obj
    # Run the same Unicode, marker and embedded-field checks as native JSON.
    return values


def native_h3_response(text, task_type, duration, *, language_repair=None):
    """Keep ordinary native text intact. Never guess which JSON value is the answer."""
    fields = REF_FIELDS if is_reference_task(task_type) else BASE_FIELDS
    _verify_unicode(text)
    candidate = text.strip().lstrip("\ufeff").strip()
    if not candidate:
        raise ValueError("H3 returned an empty prompt.")
    visible = mask_response_literals(candidate)
    # Some models omit the opening tag, even with reasoning switched off.
    # Ignore markers inside exact dialogue, lettering and JSON values.
    close = _END.search(visible)
    if close:
        candidate = candidate[close.end():].strip().lstrip("\ufeff").strip()
        visible = mask_response_literals(candidate)
    if _START.search(visible) or _END.search(visible) or (close and not candidate):
        raise ValueError("H3 returned reasoning without an unambiguous final answer.")
    fence = _FENCE.fullmatch(candidate)
    payload = fence.group(1).strip().lstrip("\ufeff").strip() if fence else candidate
    if not payload.startswith(("{", "[{")) and not re.match(r"^\[\s*[\]\{\"]", payload):
        # A preamble plus an unfenced H3 object must not pass as native
        # prose. Braces in quoted signage or spoken dialogue are data.
        if _contains_h3_object(candidate, visible):
            raise ValueError("H3 returned prompt JSON mixed with other text.")
        _check_other_envelopes(payload, visible)
        if not close:
            return text
        found = sections(candidate)
        if (sorted(s.name for s in found) != sorted(fields)
                or not all(s.value.strip() for s in found)):
            raise ValueError("H3 returned reasoning without a complete final prompt.")
        return candidate

    try:
        obj = json.loads(payload, object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError) as error:
        raise ValueError("H3 returned malformed or duplicate JSON fields.") from error
    obj = _corrected_fields(obj, language_repair, fields, task_type, duration)
    if (not isinstance(obj, dict) or set(obj) != set(fields)
            or any(not isinstance(value, str) or not value.strip() for value in obj.values())):
        raise ValueError("H3 expected one complete object with only the required prompt fields.")
    values = [obj[key].strip() for key in fields]
    for value in values:
        _verify_unicode(value)
        prose = mask_response_literals(value)
        if (_START.search(prose) or _END.search(prose) or sections(value)
                or _contains_h3_object(value, prose)):
            raise ValueError("H3 JSON contains embedded reasoning or conflicting prompt fields.")
    # Rebuild the prescribed alignment from the actual shots, not quoted labels.
    shots = SHOT_RE.findall(mask_response_literals(values[0]))
    if task_type in ("FL2VA", "L2VA") and (not shots or shots != [str(i+1) for i in range(len(shots))]):
        raise ValueError("H3 needs consecutive shot numbers for final-frame alignment.")
    alignment = alignment_sentence(task_type, float(duration), len(shots))
    parts = [alignment] if alignment else []
    parts.extend(f"{name}: {value}" for name, value in zip(fields, values))
    return "\n\n".join(parts)
