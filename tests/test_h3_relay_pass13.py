"""A literal is not whitespace separating parts of the H3 protocol."""
import json
import unittest

from h3_quality import check_h3, mask_literals, repair_protocol, sections
from test_h3_prompt_relay import NATIVE, payload, compile_payload
from test_nodes import FakeSession, nodes


def scene(prose):
    return NATIVE.replace("She hands over the ticket.", prose)


class H3LiteralBoundaries(unittest.TestCase):
    def test_displayed_exact_text_keeps_comma_and_reasoning_spelling(self):
        for phrase in ("displays the exact text", "shows text:", "reads the text"):
            native = scene(f"The sign {phrase} 'Don't erase <think>logo</think> [Shot 99] At 00:58.000，stop'.")
            for relay in (False, True):
                with self.subTest(phrase=phrase, relay=relay):
                    raw = json.dumps(payload(1, native_prompt=native)) if relay else native
                    session = FakeSession(raw)
                    result = nodes.enhance_prompt(
                        prompt="Woman and ticket.", duration_seconds=8, output_language="English",
                        api_key="test-placeholder", session=session,
                        relay_config={"event_count": 1, "time_ranges": "0-8"} if relay else None,
                    )
                    self.assertEqual(len(session.chat_requests), 1)
                    self.assertEqual(json.loads(result)["native_prompt"] if relay else result, native)

    def test_closing_quote_does_not_manufacture_a_new_field(self):
        for sep in ("\n", "\r", "\r\n", "\u2028", "\u2029"):
            with self.subTest(sep=sep):
                native = scene(f'The sign reads "ONE{sep}TWO" summary: a ticket.')
                self.assertEqual(len(sections(native)), 3)
                self.assertEqual(len(mask_literals(native)), len(native))
                self.assertEqual(compile_payload(payload(native_prompt=native))["enhanced_prompt"], native)
                duplicate = native + sep + "overall_soundscape: extra"
                with self.assertRaisesRegex(ValueError, "native_prompt"):
                    compile_payload(payload(native_prompt=duplicate))

    def test_literal_cannot_join_halves_of_a_cut_label(self):
        for content in ('"test"', "“字幕”", "<d>[English] Stop.</d>"):
            with self.subTest(content=content):
                native = scene(f'The card says [Shot {content} 2] At 00:03.000，freeze.')
                self.assertEqual(repair_protocol(native)[0], native)
                self.assertEqual(check_h3(native)["detected_shots"], 1)

    def test_true_cut_and_true_fields_after_literals_remain_visible(self):
        native = scene("A sign displays the exact text '[Shot 98]'.\n[Shot 2] At 00:04.000，She turns.")
        self.assertEqual(check_h3(native)["detected_shots"], 2)
        self.assertEqual(repair_protocol(native)[0], native.replace(".000，", ".000,"))
        with self.assertRaisesRegex(ValueError, "native_prompt"):
            compile_payload(payload(native_prompt=native.replace("04.000", "09.000")))
