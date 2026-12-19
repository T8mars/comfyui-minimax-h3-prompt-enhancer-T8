"""Rejected H3 responses must not return previous text or trigger a second call."""
import json
import unittest
from unittest.mock import patch

from test_json_reasoning_preservation import StreamResponse, request, transport
from test_nodes import FakeSession, PromptEnhancerTests as _Base, basic_output, nodes


class _Stream(StreamResponse):
    def iter_lines(self, decode_unicode=False):
        for choices in self.chunks:
            yield b"data: " + json.dumps({"choices": choices}).encode()
        yield b"data: [DONE]"


class H3RejectionTests(unittest.TestCase):
    run_enhancer = _Base.run_enhancer

    def receive(self, choices, stream, prior=False):
        if stream:
            events = [[{"index": 0, "delta": {"content": basic_output()}}]] if prior else []
            response = _Stream(events + [choices])
            with patch.object(FakeSession, "post", return_value=response) as post:
                try:
                    return self.run_enhancer(FakeSession(""))
                finally:
                    post.assert_called_once()
                    self.assertTrue(response.closed)
        session = FakeSession("", chat_payload={"choices": choices})
        try:
            return self.run_enhancer(session)
        finally:
            self.assertEqual(len(session.chat_requests), 1)

    def test_rejection_with_text_is_not_a_valid_result(self):
        for stream in (False, True):
            for signal in (
                {"message": {"content": basic_output(), "refusal": "private refusal"}},
                {"message": {"content": [{"type": "text", "text": basic_output()},
                                         {"type": "refusal", "text": "private refusal"}]}},
                {"message": {"content": basic_output()}, "finish_reason": " REFUSAL "},
                {"message": {"content": basic_output()}, "finish_reason": " Content_Filter "},
            ):
                with self.subTest(stream=stream, signal=signal):
                    with self.assertRaises(nodes.PromptEnhancerError) as caught:
                        self.receive([signal], stream)
                    self.assertNotIn("private refusal", str(caught.exception))

    def test_late_rejection_overrides_complete_looking_deltas(self):
        for footer in ({"delta": {"refusal": "private refusal"}},
                       {"message": {"refusal": "private refusal", "content": None}},
                       {"finish_reason": "content_filter"}):
            with self.subTest(footer=footer), self.assertRaises(nodes.PromptEnhancerError):
                self.receive([{"index": 0, **footer}], True, prior=True)

    def test_empty_refusal_and_rejected_alternative_do_not_hide_text(self):
        secondary = {"index": 1, "finish_reason": "content_filter", "message": {"refusal": "private refusal"}}
        for stream in (False, True):
            for empty in (None, "", "  ", False):
                main = {"index": 0, "message": {"content": basic_output(), "refusal": empty}, "finish_reason": "length"}
                with self.subTest(stream=stream, empty=empty):
                    self.assertEqual(self.receive([secondary, main], stream), basic_output())

    def test_refusal_words_in_prompt_text_are_not_protocol_fields(self):
        text = basic_output().replace("daylight.", 'daylight. A sign reads "refusal content_filter".')
        choice = {"message": {"content": text}, "finish_reason": "stop"}
        self.assertEqual(self.receive([choice], False), text)
        self.assertEqual(self.receive([choice], True), text)
        for empty in (None, "", " "):
            footer = {"delta": {"refusal": empty}, "finish_reason": "stop"}
            self.assertEqual(self.receive([footer], True, prior=True), basic_output())

    def test_strict_filter_retains_truncation_contract(self):
        with self.assertRaises(transport.ChatCompletionTruncatedError):
            request(StreamResponse(["partial"], finish="content_filter"))


del _Base
