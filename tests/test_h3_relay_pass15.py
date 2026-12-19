"""Native H3 checks must not pass shots that Relay rejects as empty."""
import unittest

from h3_quality import check_h3, run_quality
from test_h3_prompt_relay import NATIVE, REF_NATIVE, compile_payload, payload


class NativeShotContent(unittest.TestCase):
    def test_labels_or_cut_clocks_alone_are_not_complete_shots(self):
        for task, native in (
            ("T2VA", NATIVE.replace(" She hands over the ticket.", "")),
            ("T2VA", NATIVE.replace("ticket.", "ticket. [Shot 2] At 00:04.000,")),
            ("T2VA", NATIVE.replace("ticket.", "ticket. [Shot 2] At 00:01.000,\r\n[Shot 3] At 00:04.000, She nods.")),
            ("Ref2VA", REF_NATIVE.replace("[Shot 1]", "[Shot 1]\u2028[Shot 2] At 00:04.000,")),
        ):
            with self.subTest(task=task, native=native):
                report = check_h3(native, task_type=task, duration=8)
                self.assertIn("shot_sequence", {i["code"] for i in report["issues"]})
                with self.assertRaisesRegex(ValueError, "native_prompt"):
                    compile_payload(payload(native_prompt=native), task_type=task)

    def test_opening_cut_before_first_label_is_diagnosed_without_rewriting(self):
        for separator in (",", "，", ""):
            native = NATIVE.replace("[Shot 1]", f"At 00:00.000{separator} [Shot 1]")
            with self.subTest(separator=separator):
                value, metrics = run_quality(native, mode="check", messages=[], check=check_h3, complete=None)
                self.assertEqual(value, native)
                self.assertEqual(metrics["correction_calls"], 0)
                self.assertIn("h3_shot_timecode", metrics["issue_codes"])
                with self.assertRaisesRegex(ValueError, "native_prompt"):
                    compile_payload(payload(native_prompt=native))

    def test_scene_text_counts_even_when_entirely_quoted(self):
        for words in ('"At 00:00.000, [Shot 77]"', '“出口”', 'At the station, she waits.'):
            native = NATIVE.replace("She hands over the ticket.",
                                    f'{words} [Shot 2] At 00:04.000, "End [Shot 99]"')
            with self.subTest(words=words):
                report = check_h3(native, task_type="T2VA", shot_count=2, duration=8)
                self.assertEqual(report["issues"], [])
                self.assertEqual(compile_payload(payload(native_prompt=native))["enhanced_prompt"], native)

    def test_repair_fills_empty_shot_once_and_respects_existing_budget(self):
        empty = NATIVE.replace("ticket.", "ticket. [Shot 2] At 00:04.000,")
        fixed = empty.replace("04.000,", "04.000, She nods.")
        for used in (False, True):
            calls = []
            result, metrics = run_quality(empty, mode="repair", messages=[], check=check_h3,
                                          complete=lambda msg: calls.append(msg) or fixed, budget_used=used)
            self.assertEqual(result, empty if used else fixed)
            self.assertEqual(len(calls), 0 if used else 1)
            self.assertEqual(metrics["correction_calls"], len(calls))
