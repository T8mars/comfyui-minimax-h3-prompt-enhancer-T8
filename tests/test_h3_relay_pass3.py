"""A header or cut alone is not a shot. Quoted content still counts as text."""
import json
import unittest

from test_h3_prompt_relay import NATIVE, REF_NATIVE, compile_payload, frames, payload, relay


class RelayBoundaryRecheck(unittest.TestCase):
    def test_empty_first_middle_and_last_shots_do_not_pass_static_validation(self):
        for task, native, number in (
            ("T2VA", NATIVE.replace(" She hands over the ticket.", ""), 1),
            ("T2VA", NATIVE.replace("ticket.", "ticket. [Shot 2] At 00:05.000,"), 2),
            ("T2VA", NATIVE.replace("ticket.", "ticket. [Shot 2] At 00:01.000, \n[Shot 3] At 00:02.000, She nods."), 2),
            ("Ref2VA", REF_NATIVE.replace("[Shot 1]", "[Shot 1]\n[Shot 2] At 00:02.000,"), 1),
        ):
            with self.subTest(task=task, native=native), self.assertRaisesRegex(ValueError, f"native_prompt.*Shot {number}"):
                compile_payload(payload(native_prompt=native), task_type=task)

    def test_literal_only_shots_count_and_keep_the_original_bytes(self):
        for end in ('At 00:01.000, "Scene [Shot 8]"', 'At 00:01.000，<d>[English] Hi.</d>',
                    'At 00:01.000 "A"'):
            body = '[Shot 1] <d>[English] Intro.</d>\n[Shot 2] ' + end
            native = NATIVE.replace("[Shot 1] She hands over the ticket.", body)
            with self.subTest(end=end):
                self.assertEqual(compile_payload(payload(native_prompt=native))["enhanced_prompt"], native)

    def test_reference_roles_do_not_add_shots_or_require_multiple_events(self):
        native = REF_NATIVE.replace("fully_preserved", "(appears in [Shot 1], [Shot 2]): fully_preserved")
        native = native.replace("hands over the ticket.", "hands over the ticket.\n[Shot 2] At 00:03.750, The platform empties.")
        out = compile_payload(payload(1, native_prompt=native), task_type="Ref2VA")
        self.assertEqual(out["enhanced_prompt"], native)
        self.assertEqual(frames(out), [(0, 192)])

    def test_oversized_weight_reports_relay_context_even_with_int_digit_limit(self):
        text = json.dumps(payload(1)).replace('"weight": 1', '"weight": ' + "9" * 4600)
        with self.assertRaisesRegex(ValueError, r"Prompt Relay: .*weight"):
            relay.compile_relay_response(text, 8)
