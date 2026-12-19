"""OpenAI-compatible H3: wire boundaries, choice selection and output wrappers."""
from io import BytesIO
import json
import unittest
from unittest.mock import patch

import requests
from test_nodes import FakeSession, PromptEnhancerTests as _Enhancer, basic_output, nodes


class H3WireBoundary(unittest.TestCase):
    run_enhancer = _Enhancer.run_enhancer

    def response(self, data):
        response = requests.Response()
        response.status_code = 200
        response.raw = BytesIO(data)
        response.headers["Content-Type"] = "text/event-stream"
        with patch.object(FakeSession, "post", return_value=response) as post:
            try:
                return self.run_enhancer(FakeSession(""))
            finally:
                self.assertEqual(post.call_count, 1)

    def test_crlf_split_inside_multiline_event_is_one_line_break(self):
        # A real requests.Response may split CR/LF between two network chunks.
        head = b'data: {"choices":'
        data = head.ljust(511) + b'\r\ndata: [{"delta":{"content":"hello"}}]}\r\n\r\ndata: [DONE]\r\n\r\n'
        self.assertEqual(self.response(data), "hello")

    def test_split_utf8_and_line_ending_variants_preserve_answer(self):
        for nl in (b"\n", b"\r", b"\r\n"):
            with self.subTest(nl=nl):
                prefix = b'data: {"choices":[{"delta":{"content":"'
                raw = prefix + b"A" * (511 - len(prefix)) + '🚲'.encode() + b'"}}]}'
                self.assertEqual(self.response(nl.join((raw, b"", b"data: [DONE]", b""))),
                                 "A" * (511 - len(prefix)) + '🚲')

    def test_compatible_empty_delta_does_not_hide_full_message(self):
        for empty in ({}, {"content": None}, {"role": "assistant"}):
            with self.subTest(empty=empty):
                event = {"choices": [{"delta": empty, "message": {"content": basic_output()}, "finish_reason": "stop"}]}
                self.assertEqual(self.response(b"data: " + json.dumps(event).encode() + b"\n\ndata: [DONE]\n\n"), basic_output())

    def test_full_message_does_not_duplicate_real_delta(self):
        event = {"choices": [{"delta": {"content": "hello"}, "message": {"content": "hello"}}]}
        self.assertEqual(self.response(b"data: " + json.dumps(event).encode() + b"\n\ndata: [DONE]\n"), "hello")

    def test_explicit_stream_failure_after_text_does_not_publish_partial(self):
        data = b'data: {"choices":[{"delta":{"content":"partial"}}]}\n\ndata: Error: private detail\n\ndata: [DONE]\n'
        with self.assertRaises(nodes.PromptEnhancerError) as caught:
            self.response(data)
        self.assertNotIn("private detail", str(caught.exception))

    def test_non_stream_choices_follow_index_not_arrival_order(self):
        choices = [{"index": 1, "message": {"content": "alternative"}},
                   {"index": 0, "message": {"content": basic_output()}}]
        session = FakeSession("", chat_payload={"choices": choices})
        self.assertEqual(self.run_enhancer(session), basic_output())
        self.assertEqual(len(session.chat_requests), 1)

    def test_alternative_only_is_not_a_default_answer(self):
        choices = [{"index": 1, "message": {"content": "alternative"}}]
        session = FakeSession("", chat_payload={"choices": choices})
        with self.assertRaises(nodes.PromptEnhancerError):
            self.run_enhancer(session)
        self.assertEqual(len(session.chat_requests), 1)


class H3EnvelopeBoundary(unittest.TestCase):
    run_enhancer = _Enhancer.run_enhancer

    def reject(self, text):
        session = FakeSession(text)
        with self.assertRaises(nodes.PromptEnhancerError) as caught:
            self.run_enhancer(session)
        self.assertNotIn("private detail", str(caught.exception))
        self.assertEqual(len(session.chat_requests), 1)

    def test_unfenced_json_mixed_with_prose_cannot_be_used_as_native(self):
        obj = dict(part.split(": ", 1) for part in basic_output().split("\n\n"))
        for text in ("Here is the result:\n" + json.dumps(obj), "JSON: " + json.dumps(obj, indent=2),
                     "private detail\n" + json.dumps({"enhanced_prompt": basic_output()}),
                     basic_output() + "\n" + json.dumps(obj)):
            with self.subTest(text=text[:20]):
                self.reject(text)

    def test_exact_signage_that_looks_like_json_is_not_an_envelope(self):
        for literal in ('“{"enhanced_prompt":"sample"}”', r'"{\"integrated_multimodal_description\":\"art\"}"'):
            text = basic_output().replace('daylight.', f'daylight. A label reads {literal}.')
            self.assertEqual(self.run_enhancer(FakeSession(text)), text)

    def test_double_encoded_array_is_not_a_video_prompt(self):
        self.reject(json.dumps(json.dumps([{"enhanced_prompt": "private detail"}])))

    def test_non_json_text_fence_retains_original_native_contract(self):
        fence = chr(96) * 3
        for language in ("", "text", "plaintext", "markdown"):
            with self.subTest(language=language):
                raw = f"{fence}{language}\n{basic_output()}\n{fence}"
                self.assertEqual(self.run_enhancer(FakeSession(raw)), raw)


del _Enhancer
