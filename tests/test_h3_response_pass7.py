"""A JSON wrapper must not skip Relay vocal normalization or incur a repair."""
import json
import unittest

from h3_prompt_relay import compile_relay_response
from h3_quality import QUALITY_CHECK, QUALITY_OFF
from test_nodes import FakeSession, nodes


FENCE = chr(96) * 3
DATA = {
    "global_prompt": "Stay in the same room.",
    "events": [{"prompt": "Alice says: <d>[English] Wait.</d>", "end_state": "Alice waits.", "weight": 1}],
    "native_prompt": (
        "integrated_multimodal_description: [Shot 1] Alice says: <d>[English] Wait.</d>\n\n"
        "overall_soundscape: Quiet station ambience.\n\nnon_diegetic_music: N/A"
    ),
}
RAW = json.dumps(DATA)
WRAPPED = (
    FENCE + "json\n" + RAW + "\n" + FENCE,
    FENCE + "JSON " + RAW + " " + FENCE,
    "\ufeff" + RAW,
    "\ufeff " + FENCE + "\r\n\ufeff " + RAW + "\r\n" + FENCE,
)


class H3RelayEnvelopePass7(unittest.TestCase):
    def test_complete_wrappers_have_identical_frames_and_words(self):
        expected = compile_relay_response(RAW, 7.01)
        for raw in WRAPPED:
            with self.subTest(prefix=raw[:10]):
                self.assertEqual(compile_relay_response(raw, 7.01), expected)

    def test_fenced_response_receives_same_free_speaker_fix_in_one_call(self):
        for quality in (QUALITY_OFF, QUALITY_CHECK):
            for raw in WRAPPED:
                with self.subTest(quality=quality, prefix=raw[:10]):
                    session = FakeSession(raw)
                    result = nodes.enhance_prompt(
                        prompt="Alice waits.", duration_seconds=8, output_language="English",
                        api_key="test-placeholder", session=session, quality_mode=quality,
                        relay_config={"event_count": 1, "time_ranges": "0-8"},
                    )
                    self.assertEqual(len(session.chat_requests), 1)
                    obj = json.loads(result)
                    self.assertEqual(obj["events"], DATA["events"])
                    self.assertEqual(obj["global_prompt"], DATA["global_prompt"])
                    self.assertIn("Alice (S1) says: <d>[English] Wait.</d>", obj["native_prompt"])

    def test_no_salvage_of_prefix_prose_wrong_language_duplicate_or_truncation(self):
        for raw in ("other " + WRAPPED[0], WRAPPED[0] + " other", WRAPPED[0] + WRAPPED[0],
                    WRAPPED[0].replace("json", "python", 1), WRAPPED[0][:-1],
                    WRAPPED[0].replace('"weight": 1', '"weight": 1, "weight": 2')):
            with self.subTest(prefix=raw[:10]), self.assertRaises(ValueError):
                compile_relay_response(raw, 8)

    def test_reasoning_only_disconnect_cannot_publish_an_empty_answer(self):
        from test_json_reasoning_preservation import StreamResponse, request
        for disconnect in (False, True):
            response = StreamResponse(["<think>draft</think>"], disconnect=disconnect)
            with self.subTest(disconnect=disconnect), self.assertRaisesRegex(RuntimeError, "empty"):
                request(response)
            self.assertTrue(response.closed)

    def test_late_stop_does_not_override_truncation_for_the_same_choice(self):
        from test_json_reasoning_preservation import StreamResponse, request, transport

        class WithFooter(StreamResponse):
            def iter_lines(self, decode_unicode=False):
                for line in super().iter_lines(decode_unicode):
                    if line == b"data: [DONE]":
                        yield b'data: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}'
                    yield line

        for reason in ("length", "max_tokens", "content_filter"):
            response = WithFooter(["partial"], finish=reason)
            with self.subTest(reason=reason), self.assertRaises(transport.ChatCompletionTruncatedError):
                request(response)
            self.assertTrue(response.closed)

    def test_alternative_choice_truncation_does_not_invalidate_primary(self):
        from test_json_reasoning_preservation import StreamResponse, request

        class WithAlternative(StreamResponse):
            def iter_lines(self, decode_unicode=False):
                yield b'data: {"choices":[{"index":1,"delta":{},"finish_reason":"length"}]}'
                yield b'data: {"choices":[{"index":0,"delta":{"content":"primary"},"finish_reason":"stop"}]}'
                yield b'data: {"choices":[{"index":1,"delta":{},"finish_reason":"content_filter"}]}'
                yield b"data: [DONE]"

        self.assertEqual(request(WithAlternative([])), ("primary", 1))
