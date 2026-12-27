"""Text boundaries for the Creative and Music candidate labs (no I/O)."""
from __future__ import annotations

import json
import re
from typing import Mapping


CANDIDATE_HINTS = {
    "lyrics": (
        "Write the lyrics of EACH candidate as a list of sections in performance order. "
        "For every requested section give the English section label only (e.g. Verse, Chorus) in section, "
        "and the full lyrics sung in that section, with line breaks, in lines. "
        "Use exactly the requested sections. Do not omit a requested chorus or place lyrics in soft_qa."
    ),
    "caption": (
        "Write the three required caption sections as separate English text values in global_metadata, "
        "vocal_details and arrangement. The renderer supplies the three ### headings. Do not repeat the headings."
    ),
}


def candidate_format(count: int, field: str) -> dict | None:
    """Constrain local decoding only. Cloud adapters retain their own request options."""
    if not 2 <= count <= 4:
        return None
    text = {"type": "string"}

    def obj(fields):
        return {"type": "object", "properties": fields, "required": list(fields),
                "additionalProperties": False}

    notes = {"type": "array", "items": text, "minItems": 1, "maxItems": 2}
    fields = {"name": text}
    if field == "prompt":
        fields.update(creative_axis=text, prompt=text, strengths=notes, risks=notes)
    elif field == "lyrics":
        section = obj({"section": text, "lines": text})
        lyrics = {"type": "array", "items": section, "minItems": 1, "maxItems": 12}
        fields.update(title=text, lyrics=lyrics, creative_axis=text, soft_qa=text)
    else:
        caption = obj({"global_metadata": text, "vocal_details": text, "arrangement": text})
        fields.update(title=text, caption=caption, creative_axis=text, soft_qa=text)
    choices = {"type": "array", "items": obj(fields), "minItems": count, "maxItems": count}
    return {"type": "json_object", "schema": obj({"candidates": choices, "comparison": notes})}


# Some writers omit exactly one bracket of a strengths/risks array.
# Parse only JSON strings in these two fields, never replace content in a prompt.
_JSON_STRING = r'"(?:[^"\\]|\\.)*"'
_NOTE_LIST = re.compile(
    r'([,{]\s*"(?:strengths|risks)"\s*:\s*)(\[?)\s*'
    rf'({_JSON_STRING}(?:\s*,\s*{_JSON_STRING})*)\s*(\]?)(?=\s*[,}}])'
)


def repair_candidate_notes(text: str) -> dict | None:
    def balance(match):
        key, left, values, right = match.groups()
        return key + "[" + values + "]" if bool(left) != bool(right) else match.group()

    if not text.startswith("{") or '"candidates"' not in text:
        return None
    fixed = _NOTE_LIST.sub(balance, text)
    if fixed == text:
        return None
    try:
        value = json.loads(fixed)
    except (ValueError, RecursionError):
        return None
    if isinstance(value, dict) and isinstance(value.get("candidates"), list):
        return value
    return None


def candidate_payload(text: str, extract_json) -> tuple[dict, bool]:
    """Do not salvage nested fragments from a truncated wrapper, or lyrics as JSON."""
    text = text.strip().lstrip("\ufeff").strip()
    if text.startswith("{") or re.match(r'^\[\s*[\[\]"{]', text):
        try:
            value, _ = json.JSONDecoder().raw_decode(text)
        except (ValueError, RecursionError):
            value = repair_candidate_notes(text)
        if isinstance(value, list):
            value = {"candidates": value}
        return (value if isinstance(value, dict) else {}), True
    # Keep compatibility with a prefixed candidates object, but a normal
    # [Verse] followed by a literal JSON sign is still plain song text.
    value = extract_json(text)
    if isinstance(value, dict) and isinstance(value.get("candidates"), list):
        return value, True
    return {}, False


def prompt_text(item) -> str:
    if isinstance(item, Mapping):
        for key in ("prompt", "concept", "output"):
            value = item.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        for key in ("lyrics", "caption"):
            if key in item:
                rendered = music_text(item[key], key)
                if rendered:
                    return rendered
        return ""
    return item.strip() if isinstance(item, str) else ""


def music_text(value, field: str) -> str:
    """Preserve plain song text. Render section maps as text, not Python repr."""
    def lines(body):
        if isinstance(body, str):
            return body.strip()
        if isinstance(body, list) and all(isinstance(row, str) for row in body):
            return "\n".join(body).strip()
        return ""

    if isinstance(value, Mapping):
        sections = value.items()
    elif field == "lyrics" and isinstance(value, list) and all(isinstance(row, Mapping) for row in value):
        # Do not key by section: a later reprise can also be named Chorus.
        sections = ((row.get("section"), row.get("lines")) for row in value)
    else:
        return lines(value)
    blocks = []
    for key, body in sections:
        label = key.strip() if isinstance(key, str) else ""
        content = lines(body)
        if not label or "\n" in label or "\r" in label or not content:
            continue
        if field == "caption":
            heading = "### " + label.lstrip("# ").replace("_", " ").title()
        else:
            heading = label if label.startswith("[") and label.endswith("]") else f"[{label}]"
        if content.startswith(heading + "\n"):
            content = content[len(heading):].lstrip()
        blocks.append(f"{heading}\n{content}")
    return "\n\n".join(blocks)
