"""Keep H3's literal and time checks consistent with actual Relay inputs."""
import unittest

from h3_quality import check_h3, protected_text, run_quality
from test_h3_prompt_relay import NATIVE, compile_payload, payload


def scene(words):
    return NATIVE.replace("She hands over the ticket.", words)


class H3QualityBoundaries(unittest.TestCase):
    def test_display_with_colon_is_not_dialogue_and_does_not_spend_repair(self):
        for source in ('A sign says: "EXIT".', 'The screen clearly says： “EXIT”.', 'A label says : "EXIT".'):
            with self.subTest(source=source):
                self.assertEqual([(p.kind, p.text) for p in protected_text(source)], [("visible", "EXIT")])
                native = scene('A sign displays "EXIT".')
                calls = []
                result, metrics = run_quality(
                    native, mode="repair", messages=[], check=lambda x: check_h3(x, source=source),
                    complete=lambda messages: calls.append(messages) or native,
                )
                self.assertEqual((result, calls, metrics["issue_codes"]), (native, [], []))
                for wrong in (scene('A sign displays "GO".'), scene('Alice (S1) says: <d>[English] EXIT</d>')):
                    self.assertIn("h3_visible_text_changed", {i["code"] for i in check_h3(wrong, source=source)["issues"]})

    def test_actor_with_colon_stays_vocal(self):
        source = 'Alice says: "EXIT".'
        self.assertEqual([(p.kind, p.text) for p in protected_text(source)], [("vocal", "EXIT")])
        self.assertIn("semantic_exact_text_missing",
                      {i["code"] for i in check_h3(scene('A sign reads "EXIT".'), source=source)["issues"]})

    def test_explicit_daytime_is_not_an_opening_cut(self):
        for wall_clock in ("At 12:30 p.m.", "At 8:15AM", "At 07:12 A.M."):
            with self.subTest(wall_clock=wall_clock):
                native = scene(wall_clock + ", she steps off the train.")
                self.assertEqual(check_h3(native)["issues"], [])
                self.assertEqual(compile_payload(payload(native_prompt=native))["enhanced_prompt"], native)
        for prefix in ("At 00:00.000,", "At 00:12.500 PM,", "At 00:02,", "At 12:30,"):
            with self.subTest(prefix=prefix):
                self.assertIn("h3_shot_timecode",
                              {i["code"] for i in check_h3(scene(prefix + " She waits."))["issues"]})

    def test_shot_label_spelling_matches_relay(self):
        for native in (NATIVE.replace("[Shot 1]", "[Shot 01]"), NATIVE.replace("[Shot 1]", "[Shot １]"),
                       scene("A. [Shot 02] At 00:04.000, B.")):
            with self.subTest(native=native):
                self.assertIn("shot_sequence", {i["code"] for i in check_h3(native)["issues"]})
                with self.assertRaisesRegex(ValueError, "native_prompt"):
                    compile_payload(payload(native_prompt=native))
        self.assertEqual(check_h3(scene('A sign reads "[Shot 01]".'))["issues"], [])
