"""Qwen4-exp support and embedded Qwen text templates for both distributions."""
from __future__ import annotations

import inspect
import re
from pathlib import Path
from typing import Any


def is_qwen4(info: Any) -> bool:
    return bool(info and info.architecture.casefold() == "qwen4exp")


def asset_identity(path: Path) -> tuple[Any, ...]:
    resolved = path.resolve()
    if "-of-" in resolved.name.casefold():
        if __package__:
            from .local_gguf_catalog import gguf_parts
        else:
            from local_gguf_catalog import gguf_parts
        parts = gguf_parts(resolved)
        if len(parts) > 1:
            return tuple(_file_identity(part) for part in parts)
    return _file_identity(resolved)


def _file_identity(resolved: Path) -> tuple[Any, ...]:
    try:
        stat = resolved.stat()
        return resolved, stat.st_size, stat.st_mtime_ns, stat.st_dev, stat.st_ino, stat.st_ctime_ns
    except OSError:
        # Preserve the normal runtime's actionable missing-file error.
        return resolved, None, None, None, None, None


def template_arguments(think_mode: bool, effort: str = "medium") -> dict[str, Any]:
    # Qwen4 does not accept the existing UI's `medium` spelling. Keep old saved
    # fields intact, translating only at this model's native template boundary.
    mapped = {"low": "low", "medium": "high", "high": "high", "xhigh": "xhigh"}
    if effort not in mapped:
        raise ValueError(f"Unsupported Qwen4 reasoning effort: {effort}")
    return {"enable_thinking": bool(think_mode), "preserve_thinking": False,
            "reasoning_effort": mapped[effort] if think_mode else "off"}


def validate_python_runtime(llama_class: type, version: str, info: Any) -> None:
    match = re.match(r"^(\d+)\.(\d+)\.(\d+)", version)
    parameters = inspect.signature(llama_class).parameters
    if not match or tuple(map(int, match.groups())) < (0, 4, 10) or "mmproj_path" not in parameters:
        raise ValueError(
            "Qwen4 (qwen4exp) requires a Qwen4-capable llama-cpp-python build "
            "(tested: JamePeng 0.4.10 or newer matching Python/CUDA wheel). "
            "The old Qwen3 handler is not compatible; no automatic installation is performed."
        )
    if not info.has_chat_template:
        raise ValueError("Qwen4 requires its embedded tokenizer.chat_template; no Qwen3 fallback is allowed.")


class _ReasoningBoundaryTokenizer:
    """Preserve only Qwen4's control-token boundary, not all special tokens.

    The native decoder normally hides </think>, concatenating thought and final
    answer. The upstream qwen4_mtmd_chat example preserves this same boundary.
    Other tokenization and context-sensitive detokenization stay delegated.
    """
    def __init__(self, tokenizer: Any):
        self.original = tokenizer
        identifiers = tokenizer.tokenize(b"</think>", add_bos=False, special=True)
        if len(identifiers) != 1:
            raise ValueError("Qwen4 tokenizer has no single </think> control token.")
        self.end_id = identifiers[0]

    def __getattr__(self, name: str) -> Any:
        return getattr(self.original, name)

    def detokenize(self, tokens: Any, prev_tokens: Any = None, special: bool = False) -> bytes:
        if special or self.end_id not in tokens:
            return self.original.detokenize(tokens, prev_tokens=prev_tokens, special=special)
        pieces = bytearray()
        start = 0
        context = list(prev_tokens) if prev_tokens is not None else []
        for index, token in enumerate(tokens):
            if token == self.end_id:
                pieces.extend(self.original.detokenize(tokens[start:index], prev_tokens=context + list(tokens[:start])))
                pieces.extend(b"</think>")
                start = index + 1
        pieces.extend(self.original.detokenize(tokens[start:], prev_tokens=context + list(tokens[:start])))
        return bytes(pieces)


def final_answer(content: str, *, think_mode: bool, separated: bool = False) -> str:
    if not think_mode or separated:
        return content
    _reasoning, boundary, answer = content.partition("</think>")
    if not boundary or not answer.strip():
        raise ValueError("Qwen4 returned no completed final answer. Increase the output budget or disable thinking.")
    return answer.strip()


def configure_chat(llm: Any, think_mode: bool, effort: str = "medium") -> None:
    """Honor thinking for native MTMD and text-only without loading an mmproj."""
    arguments = template_arguments(think_mode, effort)
    tokenizer = getattr(llm, "tokenizer_", None)
    if tokenizer is not None and not isinstance(tokenizer, _ReasoningBoundaryTokenizer):
        llm.tokenizer_ = _ReasoningBoundaryTokenizer(tokenizer)
    handler = getattr(llm, "chat_handler", None)
    if hasattr(handler, "extra_template_arguments"):
        handler.extra_template_arguments.update(arguments)
        return
    template = llm.metadata.get("tokenizer.chat_template")
    if not isinstance(template, str) or not template.strip():
        raise ValueError("Qwen4 embedded chat template is missing.")
    _set_text_handler(llm, template, arguments)


def configure_qwen3_text(llm: Any) -> dict[str, Any]:
    """Disable text reasoning on wheels without native chat_template_kwargs."""
    metadata = getattr(llm, "metadata", None) or {}
    if not str(metadata.get("general.architecture", "")).casefold().startswith("qwen3"):
        return {}
    template = metadata.get("tokenizer.chat_template")
    if not isinstance(template, str):
        return {}

    # Qwen3.8 also injects an xhigh system instruction unless the switch is
    # false. Close the block in the model's own template before sampling.
    active = re.sub(r"{#.*?#}", "", template, flags=re.S)
    if re.search(r"\benable_thinking\b", active):
        try:
            _set_text_handler(llm, template, {"enable_thinking": False, "preserve_thinking": False},
                              include_eot=True)
        except ImportError:
            pass  # Some builds expose only the sampler controls.
        else:
            return {}

    # Only an open assistant prefill needs a forced closing token. Some
    # qwen35 templates hard-code a complete, empty block without a switch.
    suffix = active.rsplit("add_generation_prompt", 1)[-1]
    if suffix.rfind("<think>") <= suffix.rfind("</think>"):
        return {}
    try:
        params = inspect.signature(llm.create_chat_completion).parameters
    except (TypeError, ValueError):
        return {}
    keyword_kinds = (inspect.Parameter.KEYWORD_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    controls = ("reasoning_budget", "reasoning_start_in_prompt")
    if all(k in params and params[k].kind in keyword_kinds for k in controls):
        return {"reasoning_budget": 0, "reasoning_start_in_prompt": True}
    return {}


def _set_text_handler(
    llm: Any, template: str, arguments: dict[str, Any], *, include_eot: bool = False,
) -> None:
    from llama_cpp.llama_chat_format import Jinja2ChatFormatter

    prefix = "".join(
        "{% set " + key + " = " + (str(value).lower() if isinstance(value, bool) else repr(value)) + " %}"
        for key, value in arguments.items()
    )
    eos, bos = llm.token_eos(), llm.token_bos()
    stops = [eos] if eos >= 0 else []
    if include_eot and hasattr(llm, "token_eot"):
        eot = llm.token_eot()
        if eot >= 0 and eot not in stops:
            stops.append(eot)

    def token_text(token: int) -> str:
        return llm.detokenize([token], special=True).decode("utf-8", errors="replace") if token >= 0 else ""

    # Keep the wheel's native token substitutions when replacing just the
    # thinking controls. Older formatters do not expose special_tokens_map.
    extra = {}
    names = ("eot", "sep", "nl", "pad", "mask")
    if any(f"{name}_token" in template for name in names):
        try:
            supported = "special_tokens_map" in inspect.signature(Jinja2ChatFormatter).parameters
        except (TypeError, ValueError):
            supported = False
        if supported:
            tokens = {}
            for name in names:
                getter = getattr(llm, f"token_{name}", None)
                if f"{name}_token" in template and callable(getter):
                    value = token_text(getter())
                    if value:
                        tokens[f"{name}_token"] = value
            extra["special_tokens_map"] = tokens
    llm.chat_handler = Jinja2ChatFormatter(
        template=prefix + template, eos_token=token_text(eos), bos_token=token_text(bos),
        stop_token_ids=stops, **extra,
    ).to_chat_handler()
