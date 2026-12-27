from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Callable

import requests
from urllib3.exceptions import MaxRetryError, NewConnectionError, ProxyError as PoolProxyError


def seedance_prefers_environment_proxy(url: str) -> bool:
    """Honor explicit proxy env for this URL, including Requests' NO_PROXY rules.

    System-only proxy discovery keeps the legacy direct-first behavior. Do not
    read/log credentials or URLs outside Requests' existing proxy utilities.
    """
    explicit = requests.utils.select_proxy(url, requests.utils.getproxies_environment())
    return bool(explicit and requests.utils.select_proxy(url, requests.utils.get_environ_proxies(url)))


def seedance_preconnect_failure(error: requests.RequestException) -> bool:
    """Recognize only typed urllib3 connection-creation failures, never read errors.

    A generic ConnectionError/ProxyError may follow an accepted paid POST. Walk
    only the documented exception wrappers, not arbitrary context/message text.
    """
    if not isinstance(error, requests.exceptions.ConnectionError):
        return False
    pending = [error]
    visited = set()
    while pending and len(visited) < 16:
        item = pending.pop()
        if id(item) in visited:
            continue
        visited.add(id(item))
        if isinstance(item, NewConnectionError):
            return True
        if isinstance(item, requests.exceptions.ConnectionError):
            pending.extend(value for value in item.args if isinstance(value, BaseException))
        elif isinstance(item, MaxRetryError):
            pending.append(item.reason)
        elif isinstance(item, PoolProxyError):
            pending.append(item.original_error)
    return False


_INTERRUPTED_REASONS = ("length", "max_tokens", "content_filter")
_THINK_BLOCK_PATTERN = re.compile(
    r"<think(?:\s[^>]*)?>.*?</think\s*>",
    re.IGNORECASE | re.DOTALL,
)
_LEADING_THINK_END_PATTERN = re.compile(r"^\s*</think\s*>\s*", re.IGNORECASE)
_UNCLOSED_THINK_PATTERN = re.compile(r"<think(?:\s[^>]*)?>", re.IGNORECASE)
_JSON_FENCE_PATTERN = re.compile(
    r"```(?:json)?(.*)```", re.IGNORECASE | re.DOTALL
)


@dataclass(frozen=True)
class ChatTransportResult:
    text: str
    attempts: int
    response_id: str = ""


class ChatCompletionTruncatedError(RuntimeError):
    """An opt-in caller requires a final answer, not a token-limited fragment."""


@dataclass
class _StreamAccumulator:
    text: str = ""
    response_id: str = ""
    complete: bool = False
    finish_reason: str = ""


def _complete_json_content(text: str) -> bool:
    """Recognize a complete JSON artifact without altering its string values.

    This is a preservation gate, not a schema validator. Callers still reject
    duplicate fields, nonstandard constants and invalid task contracts.
    """
    candidate = text.strip().lstrip("\ufeff").strip()
    fence = _JSON_FENCE_PATTERN.fullmatch(candidate)
    if fence:
        candidate = fence.group(1).strip().lstrip("\ufeff")
    try:
        json.loads(candidate)
        return True
    except (ValueError, TypeError, RecursionError):
        return False


_H3_HEADER = re.compile(r"(?im)^[ \t\ufeff]*(?:integrated_multimodal_description|subject_definitions|detailed_description)\s*:")


def _clean_quoted_text(text: str, *, prefilled: bool = False) -> str:
    # Dialogue and displayed lettering can contain literal tag names.
    # Use the mask only for finding offsets, never for the returned text.
    if __package__:
        from .h3_native_output import mask_response_literals
    else:
        from h3_native_output import mask_response_literals
    masked = mask_response_literals(text)
    chunks = []
    pos = 0
    if prefilled:
        # Some local templates put the first opening tag in the prompt.
        # Only a closing tag BEFORE any real opening tag can end that prefix.
        closing = re.search(r"</think\s*>", masked, re.I)
        opening = _UNCLOSED_THINK_PATTERN.search(masked)
        if closing and (not opening or closing.start() < opening.start()):
            pos = closing.end()
    for match in _THINK_BLOCK_PATTERN.finditer(masked, pos):
        chunks.append(text[pos:match.start()])
        pos = match.end()
    unclosed = _UNCLOSED_THINK_PATTERN.search(masked, pos)
    chunks.append(text[pos:unclosed.start() if unclosed else len(text)])
    return "".join(chunks).strip() if pos or unclosed else text


def strip_inline_reasoning(content: str, *, local_text: bool = False) -> str:
    """Remove reasoning traces embedded in OpenAI-compatible message content.

    Some reasoning providers do not use ``reasoning_content`` and instead put
    private reasoning in ``content``. Preserve byte-for-byte compatibility when
    no think marker is present; when one is present, return only the final text.
    """
    text = str(content)
    if not re.search(r"</?think\b", text, re.I):
        return text
    # JSON string literals may themselves be exact visible copy, including
    # paired or unclosed <think> tags. Never silently delete such user data.
    if _complete_json_content(text):
        return text
    leading = text.lstrip()
    while True:
        block = _THINK_BLOCK_PATTERN.match(leading)
        if block is None:
            break
        leading = leading[block.end():].lstrip()
    leading = _LEADING_THINK_END_PATTERN.sub("", leading)
    if leading != text and _complete_json_content(leading):
        return leading.strip()
    # Some gateways omit the opening think tag. Preserve quoted lettering
    # inside a complete final object before removing any more tag pairs.
    end = re.search(r"</think\s*>", leading, re.I)
    if end:
        tail = leading[end.end():].strip().lstrip("\ufeff").strip()
        if tail.startswith(("{", "[", "```")) and _complete_json_content(tail):
            return tail
    if _H3_HEADER.search(leading):
        answer = _clean_quoted_text(leading)
        if leading == text.lstrip() and answer == leading:
            return text
        return answer.strip()
    if local_text:
        # Native H3 above validates an orphan closing tag against its full
        # field set. Free-text local answers do not have that parser.
        return _clean_quoted_text(leading, prefilled=True)
    cleaned = _THINK_BLOCK_PATTERN.sub("", text)
    cleaned = _LEADING_THINK_END_PATTERN.sub("", cleaned)
    unclosed = _UNCLOSED_THINK_PATTERN.search(cleaned)
    if unclosed is not None:
        cleaned = cleaned[: unclosed.start()]
    return cleaned.strip() if cleaned != text else text


def _text_content(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "".join(
            part["text"]
            for part in value
            if isinstance(part, dict) and part.get("type") in (None, "text", "output_text")
            and isinstance(part.get("text"), str)
        )
    return ""


class _InvalidStreamData(ValueError):
    """A damaged stream must not be published as a successful answer."""


def _provider_error(event: dict) -> bool:
    error = event.get("error")
    refusal = event.get("refusal")
    return (
        event.get("type") in ("error", "refusal")
        or (error is not None and error is not False)
        or (isinstance(refusal, str) and bool(refusal.strip()))
    )


def _stream_lines(response: Any):
    # Requests.iter_lines may turn a CRLF split across network chunks into
    # two line breaks. In SSE the extra blank line terminates a whole event.
    # Keep UTF-8 as bytes until a complete line is available.
    if not isinstance(response, requests.Response):
        yield from response.iter_lines(decode_unicode=False)
        return
    line = bytearray()
    after_cr = False
    for chunk in response.iter_content(chunk_size=512):
        if not chunk:
            continue
        if after_cr:
            chunk = chunk.removeprefix(b"\n")
        after_cr = chunk.endswith(b"\r")
        for piece in chunk.splitlines(keepends=True):
            line.extend(piece)
            if piece.endswith((b"\r", b"\n")):
                yield bytes(line)
                line.clear()
    if line:
        yield bytes(line)


def _primary_choice(choices: list):
    # An explicit index wins even when a gateway omitted the first item's
    # index. Keep the positional fallback for legacy unindexed responses.
    for choice in choices:
        # JSON false compares equal to 0 in Python, but is not a choice index.
        index = choice.get("index") if isinstance(choice, dict) else None
        if index == "0" or (type(index) is int and index == 0):
            return choice
    if choices and isinstance(choices[0], dict) and "index" not in choices[0]:
        return choices[0]
    return None


def _finish_reason(choice: dict) -> str:
    value = choice.get("finish_reason")
    return value.strip().lower() if isinstance(value, str) else ""


def _choice_failed(choice: dict, *, require_complete: bool = False) -> bool:
    # Some gateways report a failure only on the selected choice, even
    # after they have streamed text. Do not surface or retry those fragments.
    reason = _finish_reason(choice)
    # Strict callers already translate a filter into ChatCompletionTruncatedError.
    # Lenient H3 accepts length-limited drafts but not a rejected response.
    if reason == "content_filter" and not require_complete:
        return True
    if reason in ("error", "refusal") or _provider_error(choice):
        return True
    for part in (choice.get("delta"), choice.get("message")):
        if not isinstance(part, dict):
            continue
        if _provider_error(part):
            return True
        # An explicit error alongside text is not an ignorable media part.
        content = part.get("content")
        if isinstance(content, list) and any(
            isinstance(item, dict) and _provider_error(item) for item in content
        ):
            return True
    return False


def local_chat_response(result: Any) -> tuple[dict, dict]:
    """Apply the same choice/error rules to llama-server and the Python wheel."""
    if not isinstance(result, dict) or _provider_error(result):
        raise ValueError("Local GGUF reported an unsuccessful completion.")
    choices = result.get("choices")
    choice = _primary_choice(choices) if isinstance(choices, list) else None
    if choice is None or not isinstance(choice.get("message"), dict):
        raise ValueError("Local GGUF response is missing the primary choice message.")
    if _choice_failed(choice):
        raise ValueError("Local GGUF returned an error instead of a final answer.")
    usage = result.get("usage")
    return choice["message"], {
        **(usage if isinstance(usage, dict) else {}),
        "finish_reason": _finish_reason(choice) or None,
    }


def finalize_local_content(content: Any, *, think_mode: bool) -> str:
    """Read only text parts; explicit thinking mode keeps its existing contract."""
    text = _text_content(content).strip()
    return text if think_mode else strip_inline_reasoning(text, local_text=True).strip()


def _stream_events(response: Any):
    """Read UTF-8 SSE, including gateways sending complete JSON lines without blank separators."""
    pending = []
    try:
        for raw in _stream_lines(response):
            line = raw.decode("utf-8") if isinstance(raw, bytes) else str(raw or "")
            line = line.lstrip("\ufeff").strip()
            if line.startswith("event:") and line[6:].strip() == "error":
                raise _InvalidStreamData
            if line and not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if pending:
                if line and data != "[DONE]":
                    pending.append(data)
                    continue
                # A blank line terminates the entire SSE event. Never splice
                # an incomplete JSON object into the next event.
                yield json.loads("\n".join(pending))
                pending.clear()
            if data == "[DONE]":
                yield data
                return
            if data.lower().startswith("error:"):
                raise _InvalidStreamData
            if not data.startswith(("{", "[")):
                continue  # comment, blank separator or non-JSON heartbeat
            try:
                event = json.loads(data)
            except json.JSONDecodeError:
                pending.append(data)
            else:
                yield event
        if pending:
            yield json.loads("\n".join(pending))
    except requests.RequestException:
        if not pending:
            raise
        raise _InvalidStreamData from None
    except (ValueError, RecursionError):
        raise _InvalidStreamData from None


def _consume_openai_stream(
    response: Any,
    accumulator: _StreamAccumulator,
    on_checkpoint: Callable[[str, bool, str], None] | None,
    *, require_complete: bool = False,
) -> None:
    last_terminal_delta = None
    for event in _stream_events(response):
        if event == "[DONE]":
            accumulator.complete = bool(accumulator.text.strip())
            if accumulator.complete and on_checkpoint is not None:
                on_checkpoint(strip_inline_reasoning(accumulator.text), True, accumulator.response_id)
            return
        if not isinstance(event, dict) or _provider_error(event):
            raise _InvalidStreamData
        if not accumulator.response_id:
            accumulator.response_id = str(event.get("id") or "")[:160]
        choices = event.get("choices") or []
        if not isinstance(choices, list):
            raise _InvalidStreamData
        choice = _primary_choice(choices)
        if choice is not None:
            if _choice_failed(choice, require_complete=require_complete):
                raise _InvalidStreamData
            delta = choice.get("delta")
            message = choice.get("message")
            token = _text_content(delta.get("content")) if isinstance(delta, dict) else ""
            reason = _finish_reason(choice)
            if token:
                # Ignore only a replay of a primary delta that already carried
                # a finish reason. Repeated words in normal deltas are content.
                if not reason or last_terminal_delta != (reason, token):
                    accumulator.text += token
                last_terminal_delta = (reason, token) if reason else None
            elif isinstance(message, dict):
                # Some compatible gateways answer stream=true with a single
                # OpenAI message event rather than token deltas.
                # A final metadata-only message must not clear prior deltas.
                answer = _text_content(message.get("content"))
                if answer.strip():
                    accumulator.text = answer
                    last_terminal_delta = None
            if reason:
                # Some gateways append a generic stop footer. Never erase an
                # explicit interruption already reported for the primary choice.
                if accumulator.finish_reason not in _INTERRUPTED_REASONS:
                    accumulator.finish_reason = reason
                accumulator.complete = bool(accumulator.text.strip())
        if on_checkpoint is not None and accumulator.text:
            on_checkpoint(
                strip_inline_reasoning(accumulator.text),
                accumulator.complete,
                accumulator.response_id,
            )


def request_chat_completion(
    *,
    session: requests.Session,
    url: str,
    api_key: str,
    payload: dict[str, Any],
    timeout: tuple[int, int] | int,
    retry_delays: tuple[float, ...],
    retryable_status_codes: frozenset[int],
    route_kwargs: Callable[[int, bool], dict[str, Any]],
    is_retryable_network_error: Callable[[requests.RequestException], bool],
    sleep: Callable[[float], None],
    network_error: Callable[[requests.RequestException, int, tuple[float, ...]], Exception],
    http_error: Callable[[Any, int], None],
    invalid_json_error: Callable[[], Exception],
    missing_content_error: Callable[[], Exception],
    empty_content_error: Callable[[], Exception],
    strip_result: bool = False,
    on_attempt: Callable[[int, str], None] | None = None,
    extra_headers: dict[str, str] | None = None,
    on_checkpoint: Callable[[str, bool, str], None] | None = None,
    require_complete: bool = False,
    stream_acceptor: Callable[[str], bool] | None = None,
) -> ChatTransportResult:
    """Run one OpenAI-compatible chat request with a caller-owned paid retry policy.

    The transport never logs payloads, API keys, URLs, response bodies, lyrics, or
    prompt/template text. Provider-specific wording and HTTP classification remain
    caller callbacks so existing public error contracts stay compatible.
    """
    attempt = 0
    streaming = payload.get("stream") is True
    while True:
        attempt += 1
        on_attempt and on_attempt(attempt, "start")
        try:
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            }
            if extra_headers:
                headers.update({str(key): str(value) for key, value in extra_headers.items()})
            response = session.post(
                url,
                headers=headers,
                json=payload,
                timeout=timeout,
                stream=streaming,
                **route_kwargs(attempt, bool(retry_delays)),
            )
        except requests.RequestException as error:
            can_retry = is_retryable_network_error(error)
            if can_retry and attempt <= len(retry_delays):
                on_attempt and on_attempt(attempt, "retry_network")
                sleep(retry_delays[attempt - 1])
                continue
            raise network_error(error, attempt, retry_delays) from error
        if response.status_code in retryable_status_codes and attempt <= len(retry_delays):
            on_attempt and on_attempt(attempt, f"retry_http_{response.status_code}")
            close = getattr(response, "close", None)
            if callable(close):
                close()
            sleep(retry_delays[attempt - 1])
            continue
        break

    if response.status_code != 200:
        try:
            http_error(response, attempt)
        finally:
            close = getattr(response, "close", None)
            if callable(close):
                close()
    content_type = str(getattr(response, "headers", {}).get("Content-Type", "")).lower()
    if streaming and callable(getattr(response, "iter_lines", None)) and "json" not in content_type:
        accumulator = _StreamAccumulator()

        def accepts_complete_stream(text: str) -> bool:
            if stream_acceptor is None:
                return False
            try:
                return bool(stream_acceptor(text))
            except Exception:
                # A caller-owned validator is a safety gate, never a reason to
                # turn a transport error into a new node error.
                return False

        try:
            _consume_openai_stream(response, accumulator, on_checkpoint, require_complete=require_complete)
        except _InvalidStreamData:
            # The request was already accepted. No automatic retry and no
            # upstream error body in the exception shown to the user.
            raise invalid_json_error() from None
        except requests.RequestException as error:
            # Once HTTP 200 or any stream bytes arrived, the paid request was
            # accepted. Never resubmit it blindly. A finish marker is enough to
            # return the fully checkpointed answer even if the proxy drops the
            # final connection close.
            if accumulator.text.strip():
                content = strip_inline_reasoning(accumulator.text)
                if accumulator.complete and require_complete and accumulator.finish_reason in _INTERRUPTED_REASONS:
                    raise ChatCompletionTruncatedError("LLM output was interrupted: " + accumulator.finish_reason) from error
                if (
                    content.strip()
                    and accepts_complete_stream(content)
                ):
                    # Some reverse proxies terminate a valid SSE body without
                    # forwarding the final finish marker.  Let the caller
                    # accept only content it can validate as a complete,
                    # provider-specific result; never retry the paid request.
                    if on_checkpoint is not None:
                        on_checkpoint(content, True, accumulator.response_id)
                    on_attempt and on_attempt(attempt, "success_after_valid_stream_disconnect")
                    return ChatTransportResult(content.strip() if strip_result else content, attempt, accumulator.response_id)
                if accumulator.complete:
                    # Match clean EOF: a reasoning-only stream is not an answer.
                    if not content.strip():
                        raise empty_content_error() from None
                    on_attempt and on_attempt(attempt, "success_after_stream_disconnect")
                    return ChatTransportResult(content.strip() if strip_result else content, attempt, accumulator.response_id)
            raise network_error(error, attempt, ()) from error
        finally:
            close = getattr(response, "close", None)
            if callable(close):
                close()
        content = strip_inline_reasoning(accumulator.text)
        if (
            not accumulator.complete
            and content.strip()
            and accepts_complete_stream(content)
        ):
            # A clean EOF without [DONE] is handled under the same strict
            # caller-owned validation rule as a proxy disconnect.
            accumulator.complete = True
            if on_checkpoint is not None:
                on_checkpoint(content, True, accumulator.response_id)
        if require_complete and accumulator.finish_reason in _INTERRUPTED_REASONS:
            raise ChatCompletionTruncatedError("LLM output was interrupted: " + accumulator.finish_reason)
        if not accumulator.complete:
            raise missing_content_error()
        if not content.strip():
            raise empty_content_error()
        on_attempt and on_attempt(attempt, "success")
        return ChatTransportResult(content.strip() if strip_result else content, attempt, accumulator.response_id)
    try:
        try:
            # Without a charset Requests may assume Latin-1 for text/json
            # or guess an encoding for +json. Decode JSON as strict UTF-8
            # unless the gateway explicitly selected a legacy charset.
            json_default = (
                content_type.partition(";")[0].strip().endswith(("/json", "+json"))
                and not re.search(r";\s*charset\s*=", content_type)
            )
            if isinstance(response, requests.Response) and (
                json_default or str(response.encoding).lower() in ("utf-8", "utf8", "utf-8-sig")
            ):
                data = json.loads(response.content.decode("utf-8-sig"))
            else:
                data = response.json()
        except (ValueError, RecursionError):
            raise invalid_json_error() from None
        if isinstance(data, dict) and _provider_error(data):
            raise invalid_json_error()
        try:
            choices = data["choices"]
            choice = _primary_choice(choices) if isinstance(choices, list) else None
            if choice is not None and _choice_failed(choice, require_complete=require_complete):
                raise invalid_json_error()
            content = choice["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise missing_content_error() from error
        reason = _finish_reason(choice)
        if require_complete and reason in _INTERRUPTED_REASONS:
            raise ChatCompletionTruncatedError("LLM output was interrupted: " + reason)
        content = _text_content(content)
        if isinstance(content, str):
            content = strip_inline_reasoning(content)
        if not isinstance(content, str) or not content.strip():
            raise empty_content_error()
        response_id = str(data.get("id") or "")[:160] if isinstance(data, dict) else ""
        if on_checkpoint is not None:
            on_checkpoint(content, True, response_id)
        on_attempt and on_attempt(attempt, "success")
        return ChatTransportResult(content.strip() if strip_result else content, attempt, response_id)
    finally:
        close = getattr(response, "close", None)
        if callable(close):
            close()
