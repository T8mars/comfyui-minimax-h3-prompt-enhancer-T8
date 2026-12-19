"""Relay must not mistake dialogue, keyframe metadata or padding for delivery shots."""
import json
import re
import unittest

from test_h3_prompt_relay import NATIVE, REF_NATIVE, compile_payload, frames, payload, relay
from h3_quality import alignment_sentence


class RelayContractRecheck(unittest.TestCase):
    def test_mixed_case_duplicate_or_wrong_task_header_is_not_body_text(self):
        for task, native in (
            ("T2VA", NATIVE + "\nsummary: extra"),
            ("Ref2VA", REF_NATIVE + "\nintegrated_multimodal_description: extra"),
            ("T2VA", NATIVE + "\nOVERALL_SOUNDSCAPE: extra"),
            ("T2VA", NATIVE.replace("the ticket.", "a sign “first line") + "”"),
        ):
            with self.subTest(task=task, native=native), self.assertRaisesRegex(ValueError, "native_prompt"):
                compile_payload(payload(native_prompt=native), task_type=task)

    def test_literal_fields_and_shots_remain_byte_identical(self):
        for literal in ('"headline\noverall_soundscape: [Shot 8]"',
                        "“headline\nsummary: [Shot 8]”",
                        "<d>[English] Real words:\noverall_soundscape: [Shot 8]</d>"):
            native = NATIVE.replace("the ticket.", literal).replace("\n", "\r\n")
            with self.subTest(literal=literal):
                self.assertEqual(compile_payload(payload(native_prompt=native))["enhanced_prompt"], native)

    def test_keyframe_alignment_uses_delivery_and_real_last_shot(self):
        # 7 seconds deliver 168 frames, but the plan extends to 175.
        body = NATIVE.replace("the ticket.", "the ticket. [Shot 2] At 00:05.000, She turns.")
        for task in ("I2VA", "L2VA", "FL2VA"):
            valid = alignment_sentence(task, 7, 2) + "\n\n" + body
            with self.subTest(task=task):
                out = compile_payload(payload(3, native_prompt=valid), duration=7, task_type=task)
                self.assertEqual(out["enhanced_prompt"], valid)
                self.assertEqual((len(frames(out)), out["relay_length"]), (3, 175))
                with self.assertRaisesRegex(ValueError, "alignment"):
                    compile_payload(payload(native_prompt=body), duration=7, task_type=task)
            if task != "I2VA":
                for duration, shot in ((175 / 24, 2), (7, 3)):
                    bad = alignment_sentence(task, duration, shot) + "\n\n" + body
                    with self.subTest(task=task, duration=duration, shot=shot), self.assertRaisesRegex(ValueError, "alignment"):
                        compile_payload(payload(native_prompt=bad), duration=7, task_type=task)

    def test_native_shots_must_progress_inside_delivery_not_padding(self):
        for extra in ("[Shot 2] No cut.", "[Shot 2] At 00:07.100，Late.",
                      "[Shot 1] Again.", "[Shot 3] At 00:01.000, Jump.",
                      "[Shot 2] At 00:07.000, Late.", "[Shot 2] At 00:07.100, In padding.",
                      "[Shot 2] At 00:03.000, A. [Shot 3] At 00:02.000, B."):
            native = NATIVE.replace("the ticket.", "the ticket. " + extra)
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, "native_prompt"):
                compile_payload(payload(native_prompt=native), duration=7)

    def test_repairable_cut_punctuation_does_not_force_a_retry_or_rewrite(self):
        for separator in (" ", "，"):
            native = NATIVE.replace("the ticket.", "the ticket. [Shot 2] At 00:05.000" + separator + "She smiles.")
            self.assertEqual(compile_payload(payload(native_prompt=native))["enhanced_prompt"], native)

    def test_duration_in_instruction_agrees_with_delivery_on_rounding_boundary(self):
        text = relay.relay_instruction(1.02083335)
        seconds, frames = re.search(r"Requested duration: ([\d.]+) seconds; delivery: (\d+) frames", text).groups()
        self.assertEqual(round(float(seconds) * relay.FPS), int(frames))

    def test_outputs_must_be_utf8_before_signalling_success(self):
        for field in ("global_prompt", "native_prompt", "prompt", "end_state"):
            data = payload()
            obj = data if field in data else data["events"][0]
            obj[field] += "\ud800"
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                relay.compile_relay_response(json.dumps(data), 8)
        valid = payload(global_prompt="Emoji: 🎬")
        out = relay.compile_relay_response(json.dumps(valid, ensure_ascii=True), 8)
        self.assertEqual(out["global_prompt"], valid["global_prompt"])
