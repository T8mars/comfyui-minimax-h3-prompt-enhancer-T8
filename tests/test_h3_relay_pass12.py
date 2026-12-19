"""H3 and Relay must agree on line boundaries without rewriting the caption."""
import json
import unittest

from h3_quality import alignment_sentence, check_h3, repair_shot_timecodes
from test_h3_prompt_relay import NATIVE, REF_NATIVE, compile_payload, payload
from test_nodes import FakeSession, nodes


BREAKS = ("\r", "\n", "\r\n", "\u0085", "\u2028", "\u2029")


class RelayLineBoundaries(unittest.TestCase):
    def test_complete_response_does_not_spend_a_second_request(self):
        for sep in BREAKS:
            with self.subTest(sep=sep):
                native = NATIVE.replace("\n", sep)
                session = FakeSession(json.dumps(payload(1, native_prompt=native)))
                result = nodes.enhance_prompt(
                    prompt="Woman and ticket.", duration_seconds=8, output_language="English",
                    api_key="test-placeholder", session=session,
                    relay_config={"event_count": 1, "time_ranges": "0-8"},
                )
                self.assertEqual(len(session.chat_requests), 1)
                self.assertEqual(json.loads(result)["native_prompt"], native)

    def test_plain_and_reference_fields_preserve_literal_multiline_text(self):
        for task, base in (("T2VA", NATIVE), ("Ref2VA", REF_NATIVE)):
            for sep in BREAKS:
                with self.subTest(sep=sep, task=task):
                    native = base.replace("the ticket.", 'a sign "Title\nsummary: [Shot 99]".').replace("\n", sep)
                    result = compile_payload(payload(native_prompt=native), task_type=task)
                    self.assertEqual(result["enhanced_prompt"], native)
                    issues = {i["code"] for i in check_h3(native, task_type=task, shot_count=1)["issues"]}
                    self.assertFalse({"h3_missing_core_fields", "h3_field_order", "shot_count_mismatch"} & issues)

    def test_duplicate_header_is_not_part_of_music(self):
        for sep in BREAKS:
            with self.subTest(sep=sep):
                native = NATIVE + sep + "overall_soundscape: second version"
                with self.assertRaisesRegex(ValueError, "native_prompt"):
                    compile_payload(payload(native_prompt=native))
                self.assertIn("h3_field_order", {i["code"] for i in check_h3(native)["issues"]})

    def test_keyframe_cut_on_next_line_is_checked_against_delivery(self):
        for sep in BREAKS:
            with self.subTest(sep=sep):
                native = alignment_sentence("FL2VA", 7, 2) + sep + NATIVE.replace(
                    "the ticket.", "the ticket. [Shot 2]" + sep + "At 00:03.500，She turns.")
                self.assertEqual(repair_shot_timecodes(native), native.replace("，", ","))
                out = compile_payload(payload(1, native_prompt=native), duration=7, task_type="FL2VA")
                self.assertEqual(out["enhanced_prompt"], native)
                with self.assertRaisesRegex(ValueError, "within delivery"):
                    late = native.replace("00:03.500", "00:07.100")
                    compile_payload(payload(1, native_prompt=late), duration=7, task_type="FL2VA")
