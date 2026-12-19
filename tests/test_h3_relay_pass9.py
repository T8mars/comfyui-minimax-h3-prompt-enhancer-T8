"""Native H3 and Relay must not route literal screen text through cut validation."""
import json
import unittest

from h3_quality import check_h3, mask_literals
from test_h3_prompt_relay import NATIVE, compile_payload, payload
from test_nodes import FakeSession, nodes


SIGNS = (
    "The sign reads 'Don't skip <think>keep</think> [Shot 99]'.",
    "The sign reads '[Shot 99] At 00:12.000，freeze'.",
    "招牌显示：'[Shot 90] At 00:03.000，开门'。",
    r"The screen shows 'Alice\'s [Shot 42]'.",
)


class RelayLabelsPass9(unittest.TestCase):
    def run_once(self, raw, relay=False):
        session = FakeSession(raw)
        try:
            return nodes.enhance_prompt(
                prompt="Woman and ticket.", duration_seconds=8, output_language="English",
                api_key="test-placeholder", session=session,
                relay_config={"event_count": 1, "time_ranges": "0-8"} if relay else None,
            )
        finally:
            self.assertEqual(len(session.chat_requests), 1)

    def test_original_title_punctuation_and_tags_survive_normal_mode(self):
        for sign in SIGNS:
            native = NATIVE.replace("She hands over the ticket.", sign)
            with self.subTest(sign=sign):
                self.assertEqual(self.run_once(native), native)

    def test_relay_does_not_rebill_for_screen_text(self):
        for sign in SIGNS:
            native = NATIVE.replace("She hands over the ticket.", sign)
            raw = json.dumps(payload(1, native_prompt=native))
            with self.subTest(sign=sign):
                self.assertEqual(json.loads(self.run_once(raw, True))["native_prompt"], native)

    def test_real_cuts_after_single_quoted_sign_are_still_checked(self):
        for sign in SIGNS:
            native = NATIVE.replace("the ticket.", "the ticket. " + sign + "\r\n[Shot 2] At 00:04.000, She turns.")
            with self.subTest(sign=sign):
                self.assertEqual(compile_payload(payload(native_prompt=native))["enhanced_prompt"], native)
                errors = {i["code"] for i in check_h3(native, task_type="T2VA", shot_count=2)["issues"]}
                self.assertFalse({"shot_count_mismatch", "shot_sequence", "h3_shot_timecode"} & errors)
                late = native.replace("00:04.000", "00:09.000")
                with self.assertRaisesRegex(ValueError, "native_prompt"):
                    compile_payload(payload(native_prompt=late))

    def test_unmatched_quotes_and_bare_apostrophes_never_hide_real_cuts(self):
        for prefix in ("Don't change it.", "It reads 'start\r\n", "招牌显示：'未完\n", "She says 'Hello'."):
            text = prefix + "[Shot 3] At 00:02.000, It's late."
            masked = mask_literals(text)
            self.assertEqual(masked.index("[Shot 3]"), text.index("[Shot 3]"))
            with self.assertRaisesRegex(ValueError, "native_prompt"):
                compile_payload(payload(native_prompt=NATIVE.replace("the ticket.", "the ticket. " + text)))

    def test_unlabelled_prose_stays_compatible_but_reports_missing_real_first_shot(self):
        for content in ("她把票递给乘客。", 'She reads "[Shot 1]".', "<d>[English] [Shot 1]</d>"):
            native = NATIVE.replace("[Shot 1] She hands over the ticket.", content)
            result = compile_payload(payload(native_prompt=native))
            self.assertEqual(result["enhanced_prompt"], native)
            self.assertTrue(any("[Shot 1]" in msg for msg in json.loads(result["relay_report"])["warnings"]))

    def test_omitting_first_label_cannot_bypass_the_opening_clock_rule(self):
        for clock in ("At 00:00.000, ", "At 00:09.000，"):
            with self.subTest(clock=clock), self.assertRaisesRegex(ValueError, "native_prompt"):
                compile_payload(payload(native_prompt=NATIVE.replace("[Shot 1] ", clock)))
