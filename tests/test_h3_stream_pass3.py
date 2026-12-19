"""H3 end-to-end parsing of compatible providers. No paid requests."""
import json
import unittest
from unittest.mock import patch

from test_nodes import FakeSession, PromptEnhancerTests as _Enhancer, basic_output, nodes


class Stream:
    status_code = 200
    headers = {"Content-Type": "text/event-stream"}

    def __init__(self, *lines):
        self.lines = lines
        self.closed = 0

    def iter_lines(self, decode_unicode=False):
        for line in self.lines:
            yield line.encode("utf-8")
        yield b"data: [DONE]"

    def close(self):
        self.closed += 1


def delta(text):
    return "data: " + json.dumps({"choices": [{"delta": {"content": text}}]}, ensure_ascii=False)


class H3EventTests(unittest.TestCase):
    run_enhancer = _Enhancer.run_enhancer

    def stream(self, *lines):
        response = Stream(*lines)
        with patch.object(FakeSession, "post", return_value=response) as post:
            try:
                return self.run_enhancer(FakeSession(""))
            finally:
                self.assertEqual(post.call_count, 1)
                self.assertEqual(response.closed, 1)

    def test_multiline_sse_and_unseparated_deltas(self):
        text = basic_output().replace("daylight.", 'daylight. A sign reads "出发".')
        lines = delta(text[:68]).replace("[{", "[\ndata: {").replace("}]", "}\ndata: ]").splitlines()
        self.assertEqual(self.stream("event: message", *lines, "", delta(text[68:80]), delta(text[80:])), text)

    def test_invalid_event_must_not_join_the_next_event(self):
        with self.assertRaises(nodes.PromptEnhancerError):
            self.stream(delta("partial"), 'data: {"choices":', "", "data: []}")

    def test_named_error_event_cannot_become_a_paid_success(self):
        with self.assertRaises(nodes.PromptEnhancerError) as caught:
            self.stream(delta("partial"), "", "event: error", 'data: {"message":"private details"}', "")
        self.assertNotIn("private details", str(caught.exception))

    def test_empty_error_object_cannot_publish_partial_text(self):
        with self.assertRaises(nodes.PromptEnhancerError):
            self.stream(delta("partial"), 'data: {"error":{}}')

    def test_error_null_and_contentless_footer_preserve_the_answer(self):
        end = 'data: {"error":null,"choices":[{"message":{"role":"assistant"},"finish_reason":"stop"}]}'
        self.assertEqual(self.stream(delta(basic_output()), end), basic_output())

    def test_content_parts_ignore_non_text_and_reasoning(self):
        parts = [{"type": "text", "text": None}, {"type": "text", "text": {"abc": 1}},
                 {"type": "reasoning", "text": "private details"}, {"type": "text", "text": basic_output()}]
        self.assertEqual(self.stream(delta(parts)), basic_output())

    def test_json_message_supports_output_text_parts(self):
        parts = [{"type": "reasoning", "text": "not the answer"},
                 {"type": "output_text", "text": basic_output()}]
        self.assertEqual(self.run_enhancer(FakeSession(parts)), basic_output())

    def test_json_error_overrides_stale_choices(self):
        payload = {"error": {"message": "private details"}, "choices": [{"message": {"content": basic_output()}}]}
        session = FakeSession("", chat_payload=payload)
        with self.assertRaises(nodes.PromptEnhancerError) as caught:
            self.run_enhancer(session)
        self.assertEqual(len(session.chat_requests), 1)
        self.assertNotIn("private details", str(caught.exception))


class H3LiteralTests(unittest.TestCase):
    run_enhancer = _Enhancer.run_enhancer

    def test_reasoning_prefix_before_h3_json_preserves_literal_sign(self):
        for literal in ("<think>keep</think>", "<think>keep"):
            text = basic_output().replace("daylight.", f'daylight. A sign reads "{literal}".')
            raw = json.dumps(dict(part.split(": ", 1) for part in text.split("\n\n")))
            for answer in (raw, "```json\n" + raw + "\n```"):
                with self.subTest(literal=literal, answer=answer):
                    self.assertEqual(self.run_enhancer(FakeSession("draft</think>" + answer)), text)

    def test_fenced_bom_and_spaces_keep_literal(self):
        text = basic_output().replace("daylight.", 'daylight. A sign reads "<think>keep</think>".')
        raw = json.dumps(dict(part.split(": ", 1) for part in text.split("\n\n")))
        self.assertEqual(self.run_enhancer(FakeSession("```json\n \ufeff  " + raw + "\n```")), text)

    def test_bom_is_not_an_answer(self):
        with self.assertRaises(nodes.PromptEnhancerError):
            self.run_enhancer(FakeSession("\ufeff"))


del _Enhancer
