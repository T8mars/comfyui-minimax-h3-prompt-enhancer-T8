"""Keep multiline display copy distinct from real H3 fields and cuts."""
import unittest

from h3_quality import check_h3, mask_literals, repair_protocol, sections
from test_h3_prompt_relay import NATIVE, compile_payload, payload


class MultilineSigns(unittest.TestCase):
    def test_caption_survives_but_real_cut_is_validated_and_repaired(self):
        for sep in ("\n", "\r", "\r\n", "\u2028", "\u2029"):
            with self.subTest(sep=sep):
                sign = f"The sign reads 'Don't erase{sep}summary: [Shot 99] At 00:58.000，停'."
                native = NATIVE.replace("the ticket.", f"the ticket. {sign}{sep}[Shot 2] At 00:04.000，She turns.")
                expected = native.replace("04.000，", "04.000,")
                self.assertEqual(len(mask_literals(native)), len(native))
                self.assertEqual(len(sections(native)), 3)
                self.assertEqual(check_h3(native)["detected_shots"], 2)
                self.assertEqual(repair_protocol(native)[0], expected)
                self.assertEqual(compile_payload(payload(native_prompt=native))["enhanced_prompt"], native)
                with self.assertRaisesRegex(ValueError, "native_prompt"):
                    compile_payload(payload(native_prompt=native.replace("04.000", "09.000")))

    def test_contraction_cannot_close_an_unfinished_sign(self):
        for sep in (" ", "\n", "\r\n", "\u2028"):
            with self.subTest(sep=sep):
                text = f"The sign reads 'OPEN{sep}[Shot 3] At 00:04.000, It's late."
                self.assertIn("[Shot 3]", mask_literals(text))
