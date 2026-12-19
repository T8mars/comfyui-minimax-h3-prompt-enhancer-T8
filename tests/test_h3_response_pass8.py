"""Gateway edge cases using the actual H3 call path and local fake responses."""
import json
import unittest
from unittest.mock import patch

import requests

from test_nodes import FakeSession, PromptEnhancerTests as _Base, basic_output, nodes
from test_json_reasoning_preservation import StreamResponse, request, transport


def choice(token, reason=None):
    return {"index": 0, "delta": {"content": token}, "finish_reason": reason}


class GatewayStream(StreamResponse):
    def iter_lines(self, decode_unicode=False):
        for group in self.chunks:
            if group == "[DONE]":
                yield b"data: [DONE]"
                return
            yield b"data: " + json.dumps({"choices": group}).encode()
        if self.disconnect:
            raise requests.ConnectionError("gateway disconnected")


class H3ResponsePass8(unittest.TestCase):
    run_enhancer = _Base.run_enhancer

    def stream(self, groups, disconnect=False):
        response = GatewayStream(groups, disconnect=disconnect)
        with patch.object(FakeSession, "post", return_value=response) as post:
            try:
                return self.run_enhancer(FakeSession(""))
            finally:
                self.assertEqual(post.call_count, 1)
                self.assertTrue(response.closed)

    def test_explicit_primary_overrides_unindexed_positional_fallback(self):
        expected = basic_output()
        for index in (0, "0"):
            choices = [{"message": {"content": "other"}},
                       {"index": index, "message": {"content": expected}, "finish_reason": "stop"}]
            with self.subTest(index=index):
                session = FakeSession("", chat_payload={"choices": choices})
                self.assertEqual(self.run_enhancer(session), expected)
                self.assertEqual(self.stream([choices, "[DONE]"]), expected)

    def test_replayed_final_delta_does_not_duplicate_native_prompt(self):
        expected = basic_output()
        final = [choice(expected[-3:], "stop")]
        for disconnect in (True, False):
            with self.subTest(disconnect=disconnect):
                self.assertEqual(self.stream([[choice(expected[:-3])], final, final], disconnect), expected)

    def test_identical_words_before_the_finish_marker_are_not_deduplicated(self):
        self.assertEqual(self.stream([[choice("Wait!")], [choice("Wait!", "stop")]]), "Wait!Wait!")

    def test_empty_finish_marker_cannot_publish_a_partial_answer(self):
        for reason in ("", "  "):
            for disconnect in (False, True):
                with self.subTest(reason=reason, disconnect=disconnect), self.assertRaises(nodes.PromptEnhancerError):
                    self.stream([[choice("partial", reason)]], disconnect)
        self.assertEqual(self.stream([[choice("full", "")], "[DONE]"]), "full")

    def test_strict_provider_does_not_miss_normalized_truncation_reasons(self):
        for reason in (" length ", "MAX_TOKENS", "Content_Filter"):
            with self.subTest(reason=reason), self.assertRaises(transport.ChatCompletionTruncatedError):
                request(StreamResponse(["partial"], finish=reason))

    def test_strict_nonstream_primary_not_masked_by_unindexed_message(self):
        class Response:
            status_code = 200
            headers = {"Content-Type": "application/json"}

            def json(self):
                return {"choices": [
                    {"message": {"content": "other"}},
                    {"index": 0, "message": {"content": "partial"}, "finish_reason": " Length "},
                ]}

        with self.assertRaises(transport.ChatCompletionTruncatedError):
            request(Response())

    def test_normal_h3_preserves_existing_length_compatibility(self):
        self.assertEqual(self.stream([[choice("partial", "length")]]), "partial")


del _Base
