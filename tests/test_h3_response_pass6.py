"""Exercise H3's real response path with a local fake transport."""
import json
import unittest

from test_nodes import FakeSession, PromptEnhancerTests as _Base, basic_output, nodes


class H3EnvelopePass6(unittest.TestCase):
    run_enhancer = _Base.run_enhancer

    def reject(self, text):
        session = FakeSession(text)
        with self.assertRaises(nodes.PromptEnhancerError) as caught:
            self.run_enhancer(session)
        self.assertNotIn("private detail", str(caught.exception))
        self.assertEqual(len(session.chat_requests), 1)

    def test_json_after_prose_is_not_safe_just_because_first_key_is_metadata(self):
        fields = dict(part.split(": ", 1) for part in basic_output().split("\n\n"))
        for obj in ({"meta": "private detail", **fields},
                    {"events": [], "native_prompt": basic_output()},
                    {"metadata": {"version": 1}, "enhanced_prompt": basic_output()}):
            with self.subTest(first=next(iter(obj))):
                self.reject("Here is the result:\n" + json.dumps(obj, indent=2))

    def test_escaped_keys_and_nested_field_object_cannot_leak_through(self):
        fields = dict(part.split(": ", 1) for part in basic_output().split("\n\n"))
        self.reject("Result: " + json.dumps(fields).replace("integrated_", r"integrated\u005f"))
        self.reject(json.dumps({**fields, "overall_soundscape": json.dumps(fields)}))

    def test_unrelated_braces_and_quoted_examples_are_preserved(self):
        for example in ('The label reads “{"notes": 1, "native_prompt": "art"}”.',
                        '(S1) <d>[English] {"events": [], "enhanced_prompt": "art"}</d>',
                        "The sign reads '{\"meta\": 0, \"native_prompt\": \"sample\"}'.",
                        'Use {red,blue}, "native_prompt": the printed caption.'):
            text = basic_output().replace("daylight.", "daylight. " + example)
            with self.subTest(example=example):
                self.assertEqual(self.run_enhancer(FakeSession(text)), text)

    def test_single_quoted_screen_text_survives_think_cleanup(self):
        for literal in ("The sign reads '<think>keep</think>'.", "The screen displays '<think>'.",
                        "招牌写着：'</think>'"):
            text = basic_output().replace("daylight.", "daylight. " + literal)
            fields = dict(part.split(": ", 1) for part in text.split("\n\n"))
            for source in (text, json.dumps(fields)):
                with self.subTest(literal=literal, native=source == text):
                    session = FakeSession("<think>private detail</think>\n" + source)
                    self.assertEqual(self.run_enhancer(session), text)
                    self.assertEqual(len(session.chat_requests), 1)

    def test_real_inline_think_after_signage_is_still_removed(self):
        text = basic_output().replace("daylight.", "daylight. The sign reads 'Clear'.")
        raw = text.replace("'Clear'.", "'Clear'.<think>private detail</think>")
        self.assertEqual(self.run_enhancer(FakeSession(raw)), text)


del _Base
