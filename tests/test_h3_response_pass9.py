"""Primary-choice error handling through the real H3 enhancer, without networking."""
import json
import unittest
from unittest.mock import patch

from test_json_reasoning_preservation import StreamResponse
from test_nodes import FakeSession, PromptEnhancerTests as _Base, basic_output, nodes


class ChoiceStream(StreamResponse):
    def iter_lines(self, decode_unicode=False):
        for group in self.chunks:
            yield b"data: " + json.dumps({"choices": group}).encode()
        yield b"data: [DONE]"


class H3ChoicePass9(unittest.TestCase):
    run_enhancer = _Base.run_enhancer

    def run_stream(self, *groups):
        response = ChoiceStream(groups)
        with patch.object(FakeSession, "post", return_value=response) as post:
            try:
                return self.run_enhancer(FakeSession(""))
            finally:
                self.assertEqual(post.call_count, 1)
                self.assertTrue(response.closed)

    def nonstream(self, *choices):
        session = FakeSession("", chat_payload={"choices": list(choices)})
        try:
            return self.run_enhancer(session)
        finally:
            self.assertEqual(len(session.chat_requests), 1)

    def test_failed_primary_footer_does_not_publish_prior_deltas(self):
        for signal in ({"finish_reason": " Error "}, {"error": {"message": "private detail"}},
                       {"delta": {"error": {"message": "private detail"}}}):
            with self.subTest(signal=signal):
                content = {"index": 0, "delta": {"content": "incomplete"}}
                with self.assertRaises(nodes.PromptEnhancerError) as caught:
                    self.run_stream([content], [{"index": 0, **signal}])
                self.assertNotIn("private detail", str(caught.exception))

    def test_failed_json_primary_overrides_stale_content(self):
        for signal in ({"finish_reason": "error"}, {"error": {"message": "private detail"}},
                       {"message": {"content": "incomplete", "error": {"message": "private detail"}}}):
            with self.subTest(signal=signal):
                with self.assertRaises(nodes.PromptEnhancerError) as caught:
                    self.nonstream({"index": 0, "message": {"content": "incomplete"}, **signal})
                self.assertNotIn("private detail", str(caught.exception))

    def test_failed_alternative_and_null_error_do_not_hide_valid_primary(self):
        secondary = {"index": 1, "error": {"message": "not selected"}, "finish_reason": "error"}
        primary = {"index": "0", "message": {"content": basic_output(), "error": None}, "error": False}
        self.assertEqual(self.nonstream(secondary, primary), basic_output())
        self.assertEqual(self.run_stream([secondary, primary]), basic_output())

    def test_boolean_index_must_not_beat_an_actual_primary(self):
        other = {"index": False, "message": {"content": "wrong answer"}}
        primary = {"index": 0, "message": {"content": basic_output()}}
        self.assertEqual(self.run_stream([other, primary]), basic_output())
        self.assertEqual(self.nonstream(other, primary), basic_output())


del _Base
