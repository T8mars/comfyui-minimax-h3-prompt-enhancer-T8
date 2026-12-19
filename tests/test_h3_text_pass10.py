"""H3 native checks must distinguish literal signage, prose and real cut clocks."""
import json
import unittest

from h3_quality import QUALITY_REPAIR, check_h3, repair_protocol, repair_shot_timecodes
from test_h3_prompt_relay import NATIVE, payload
from test_nodes import FakeSession, nodes


def scene(body):
    return NATIVE.replace("She hands over the ticket.", body)


def issues(text):
    return {item["code"] for item in check_h3(text, task_type="T2VA", duration=8)["issues"]}


class H3TextPass10(unittest.TestCase):
    def run_once(self, text, *, relay=False, **kwargs):
        value = json.dumps(payload(1, native_prompt=text)) if relay else text
        session = FakeSession(value)
        try:
            result = nodes.enhance_prompt(
                prompt="Woman at the station.", duration_seconds=8, output_language="English",
                api_key="test-placeholder", session=session,
                relay_config={"event_count": 1, "time_ranges": "0-8"} if relay else None,
                **kwargs,
            )
        finally:
            self.assertEqual(len(session.chat_requests), 1)
        return json.loads(result)["native_prompt"] if relay else result

    def test_curly_contractions_keep_literal_tags_and_commas(self):
        for caption in ("‘Don’t skip <think>keep</think>’", "‘Alice’s [Shot 19] At 00:13.000，stop’"):
            with self.subTest(caption=caption):
                text = scene("The sign reads " + caption + ".")
                self.assertEqual(self.run_once(text), text)

    def test_relay_does_not_retry_on_a_quoted_shot_after_an_apostrophe(self):
        text = scene("The sign reads ‘Don’t skip [Shot 19] At 00:13.000，stop’.")
        self.assertEqual(self.run_once(text, relay=True), text)

    def test_first_shot_location_is_not_a_clock(self):
        text = scene("At the station, she waits.")
        self.assertEqual(self.run_once(text, quality_mode=QUALITY_REPAIR), text)
        self.assertNotIn("h3_shot_timecode", issues(text))
        for comma in (",", "，", ""):
            self.assertIn("h3_shot_timecode", issues(scene(f"At 00:00.000{comma} she waits.")))

    def test_literal_between_shot_and_clock_is_not_whitespace(self):
        for literal in ('"Wait"', '<d>[English] Wait!</d>', '“等等”'):
            with self.subTest(literal=literal):
                text = scene(f"She waits. [Shot 2] {literal} At 00:03.000, she leaves.")
                self.assertIn("h3_shot_timecode", issues(text))
                malformed = text.replace(".000,", ".000，")
                self.assertEqual(repair_shot_timecodes(malformed), malformed)

    def test_cut_space_before_comma_normalized_once(self):
        prefix = "She waits. [Shot 2] At 00:03.000"
        expected = scene(prefix + ", she leaves.")
        for sep in (" ,", "  ,", " ，", "\t，"):
            with self.subTest(sep=sep):
                text = scene(prefix + sep + " she leaves.")
                self.assertEqual(self.run_once(text), expected)
                self.assertEqual(repair_protocol(text)[0], expected)
                self.assertEqual(repair_protocol(expected), (expected, []))

    def test_adjacent_chinese_signs_do_not_hide_the_real_cut(self):
        for delimiter in (("‘", "’"), ("'", "'")):
            left, right = delimiter
            text = scene(f"招牌写着{left}入口{right}两字。[Shot 2] At 00:03.000，另一块写着{left}出口{right}。")
            self.assertEqual(repair_shot_timecodes(text), text.replace(".000，", ".000,"))
            self.assertEqual(check_h3(text, task_type="T2VA")["detected_shots"], 2)
