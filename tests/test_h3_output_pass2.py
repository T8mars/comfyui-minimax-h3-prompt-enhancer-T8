"""H3 video responses across real transport code, without a paid or network call."""
import json
import unittest
from unittest.mock import patch

from test_nodes import FakeSession, PromptEnhancerTests as _Enhancer, basic_output, nodes


class Lines:
    status_code = 200
    headers = {"Content-Type": "text/event-stream"}

    def __init__(self, *events):
        self.events = events
        self.closed = 0
        self.after_done = False

    def iter_lines(self, **kwargs):
        for item in self.events:
            if isinstance(item, bytes):
                yield item
            else:
                yield b"data: " + json.dumps(item).encode()
        yield b"data: [DONE]"
        self.after_done = True
        yield b'data: {"choices":[{"delta":{"content":"trailing text"}}]}'

    def close(self):
        self.closed += 1


def choice(value, index=0):
    return {"index": index, "delta": {"content": value}}


class H3TransportPass2(unittest.TestCase):
    run_enhancer = _Enhancer.run_enhancer

    def run_stream(self, lines):
        with patch.object(FakeSession, "post", return_value=lines) as post:
            try:
                return self.run_enhancer(FakeSession(""))
            finally:
                self.assertEqual(post.call_count, 1)
                self.assertEqual(lines.closed, 1)

    def test_done_is_terminal_even_if_the_http_connection_stays_open(self):
        stream = Lines({"choices": [choice(basic_output())]})
        self.assertEqual(self.run_stream(stream), basic_output())
        self.assertFalse(stream.after_done)

    def test_stream_never_splices_other_completions_into_the_first(self):
        text = basic_output()
        stream = Lines({"choices": [choice("not requested", 1), choice(text[:12])]},
                       {"choices": [choice("also not requested", 1)]},
                       {"choices": [choice(text[12:])]}, {"choices": [], "usage": {}})
        self.assertEqual(self.run_stream(stream), text)

    def test_stream_error_in_200_response_is_not_a_complete_prompt(self):
        stream = Lines({"choices": [choice("partial")]}, {"error": {"message": "untrusted detail"}})
        with self.assertRaises(nodes.PromptEnhancerError) as caught:
            self.run_stream(stream)
        self.assertNotIn("untrusted detail", str(caught.exception))

    def test_malformed_middle_event_cannot_disappear_from_paid_result(self):
        stream = Lines({"choices": [choice("part")]}, b'data: {"choices":[', {"choices": [choice("end")]})
        with self.assertRaises(nodes.PromptEnhancerError):
            self.run_stream(stream)

    def test_invalid_utf8_cannot_corrupt_quoted_signage(self):
        stream = Lines(b'data: {"choices":[{"delta":{"content":"bad\xff"}}]}')
        with self.assertRaises(nodes.PromptEnhancerError):
            self.run_stream(stream)

    def test_utf8_bom_on_first_sse_event_keeps_the_first_chunk(self):
        stream = Lines(b'\xef\xbb\xbfdata: {"choices":[{"delta":{"content":"hello "}}]}',
                       {"choices": [choice("world")]})
        self.assertEqual(self.run_stream(stream), "hello world")

    def test_non_json_heartbeat_and_comment_do_not_damage_the_answer(self):
        stream = Lines(b": keep-alive", b"data: ping", {"choices": [choice(basic_output())]})
        self.assertEqual(self.run_stream(stream), basic_output())


class H3WrappingPass2(unittest.TestCase):
    run_enhancer = _Enhancer.run_enhancer

    def fields(self, input_text=None):
        return dict(part.split(": ", 1) for part in (input_text or basic_output()).split("\n\n"))

    def reject(self, value):
        session = FakeSession(value)
        with self.assertRaises(nodes.PromptEnhancerError):
            self.run_enhancer(session)
        self.assertEqual(len(session.chat_requests), 1)

    def test_native_signage_and_spoken_think_markers_are_not_control_tokens(self):
        for literal in ('"<think>sign</think>"', '“<think>”', '(S1) <d>[English] <think>keep</think></d>'):
            text = basic_output().replace("daylight.", f"daylight. The screen displays {literal}.")
            with self.subTest(literal=literal):
                self.assertEqual(self.run_enhancer(FakeSession("<think>draft</think>\n"+text)), text)

    def test_real_marker_outside_literal_is_removed_but_quoted_pair_survives(self):
        expected = basic_output().replace("daylight.", 'daylight. The sign says "<think>keep</think>".')
        text = expected.replace("street", "street<think>drop this</think>")
        self.assertEqual(self.run_enhancer(FakeSession(text)), expected)

    def test_compact_json_fence_protects_literals(self):
        text = basic_output().replace("daylight.", 'daylight. The sign says "<think>keep</think>".')
        raw = chr(96)*3 + "json " + json.dumps(self.fields(text)) + " " + chr(96)*3
        self.assertEqual(self.run_enhancer(FakeSession(raw)), text)

    def test_json_bom_cannot_escape_normalization(self):
        self.assertEqual(self.run_enhancer(FakeSession("\ufeff" + json.dumps(self.fields()))), basic_output())

    def test_json_array_is_not_a_video_prompt(self):
        for raw in ('[12, 34]', '[true]', '[null]', '[[1,2]]'):
            with self.subTest(raw=raw):
                self.reject(raw)

    def test_valid_time_range_and_quoted_prose_are_not_json_envelopes(self):
        for raw in ('[0-5s] A cyclist crosses.', '[Shot 1] Rain.', '"A silent evening."'):
            self.assertEqual(self.run_enhancer(FakeSession(raw)), raw)

    def test_double_encoded_field_object_never_leaks_as_native_text(self):
        self.reject(json.dumps(json.dumps(self.fields())))

    def test_malformed_unicode_in_json_is_not_sent_to_frontend(self):
        self.reject(json.dumps({**self.fields(), "overall_soundscape": "bad\ud800"}))

    def test_unpaired_unicode_in_native_text_is_not_cached(self):
        self.reject(basic_output() + "\udc00")

    def test_valid_surrogate_pair_and_field_like_quoted_lines_stay_intact(self):
        text = basic_output().replace('daylight.', 'daylight. A sign says “🚲\noverall_soundscape: SILENCE”.')
        self.assertEqual(self.run_enhancer(FakeSession(json.dumps(self.fields(text)))), text)

    def test_embedded_fenced_object_with_other_prose_is_not_raw_output(self):
        fence = chr(96)*3
        self.reject("Here is the result:\n" + fence + "json\n" + json.dumps(self.fields()) + "\n" + fence)

    def test_reordered_native_fields_ignore_headers_in_signage(self):
        sign = ' A sign says "Quiet street\noverall_soundscape: Follow the beat".'
        expected = basic_output().replace("daylight.", "daylight." + sign)
        raw = "\n\n".join(reversed(expected.split("\n\n")))
        self.assertEqual(self.run_enhancer(FakeSession(raw)), expected)

    def test_missing_field_cannot_be_filled_from_inside_a_sign(self):
        raw = 'integrated_multimodal_description: [Shot 1] The sign reads “First line\nnon_diegetic_music: next line”.\n\noverall_soundscape: silent'
        self.assertEqual(self.run_enhancer(FakeSession(raw)), raw)

    def test_quote_only_field_survives_reordering(self):
        expected = basic_output().replace("non_diegetic_music: N/A", 'non_diegetic_music: "Song title"')
        raw = "\n\n".join(reversed(expected.split("\n\n")))
        self.assertEqual(self.run_enhancer(FakeSession(raw)), expected)

    def test_relay_object_cannot_be_used_as_an_ordinary_h3_prompt(self):
        session = FakeSession('{"events": [], "native_prompt": "ambiguous"}')
        with self.assertRaises(nodes.PromptEnhancerError):
            self.run_enhancer(session)


del _Enhancer
