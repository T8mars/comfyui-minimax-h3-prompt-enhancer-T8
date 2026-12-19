"""Relay cuts must be anchored to real labels and fit the delivered frames."""
import json
import unittest

from h3_prompt_relay import compile_relay_response
from h3_quality import alignment_sentence


def compile_shots(scene, seconds=8, task="T2VA", alignment=""):
    native = (
        alignment + "integrated_multimodal_description: " + scene
        + "\noverall_soundscape: Station ambience.\nnon_diegetic_music: N/A"
    )
    response = json.dumps({
        "global_prompt": "An empty station.",
        "events": [{"prompt": "The clock turns.", "end_state": "The clock stops.", "weight": 1}],
        "native_prompt": native,
    })
    return compile_relay_response(response, seconds, task_type=task)


class RelayCutTests(unittest.TestCase):
    def test_first_shot_clock_cannot_evade_rule_with_missing_or_localized_comma(self):
        for delimiter in (" ", "，", ", "):
            with self.subTest(delimiter=delimiter), self.assertRaisesRegex(ValueError, "native_prompt"):
                compile_shots("[Shot 1] At 00:00.000" + delimiter + "The clock turns.")

    def test_quoted_words_are_not_whitespace_before_a_cut(self):
        for literal in ('"A"', '<d>[English] Wait!</d>'):
            with self.subTest(literal=literal), self.assertRaisesRegex(ValueError, "native_prompt"):
                compile_shots(f"[Shot 1] The clock turns. [Shot 2] {literal} At 00:02.000, It stops.")

    def test_floor_or_ceil_of_delivery_cannot_extend_cut_budget(self):
        # 7.01 * 24 rounds down to 168; 6.99 * 24 rounds up to 168.
        for requested, timestamp in ((7.01, "07.000"), (7.01, "07.005"), (6.99, "06.995")):
            with self.subTest(requested=requested, cut=timestamp), self.assertRaisesRegex(ValueError, "native_prompt"):
                compile_shots(f"[Shot 1] The clock turns. [Shot 2] At 00:{timestamp}, It stops.", requested)

    def test_dialogue_and_keyframe_request_are_not_rounded_to_plan_padding(self):
        scene = ('[Shot 1] At the station, a sign reads "At 00:07.005, [Shot 2]". '
                 '[Shot 2] At 00:06.950, She says <d>[English] At 00:07.000, stop.</d>')
        for task in ("L2VA", "FL2VA"):
            with self.subTest(task=task):
                prefix = alignment_sentence(task, 7.01, 2) + "\n\n"
                result = compile_shots(scene, 7.01, task, prefix)
                self.assertTrue(result["enhanced_prompt"].startswith(prefix))
                self.assertIn(scene, result["enhanced_prompt"])
                self.assertEqual(json.loads(result["relay_report"])["delivery_frames"], 168)
                self.assertEqual(result["relay_length"], 175)
