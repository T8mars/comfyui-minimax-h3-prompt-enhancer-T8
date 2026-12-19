"""H3 Image: invisible responses, numeric decoding and cache provenance."""
import json
import unittest
from unittest.mock import patch

from test_h3_image_node import Node, Response, Session, c, h, reply


class ImagePass12(unittest.TestCase):
    def test_empty_brief_including_format_characters_stops_before_provider(self):
        self.assertIs(Node.validate_inputs(prompt=None), True)
        for blank in ("\ufeff", " \u200b\u2060\t", "\u200d"):
            with self.subTest(brief=repr(blank)), patch.object(h, "_generate") as generate:
                self.assertIsNot(Node.validate_inputs(prompt=blank), True)
                with self.assertRaisesRegex(h.H3ImageError, "brief"):
                    Node.execute(prompt=blank)
                generate.assert_not_called()

    def test_invisible_answer_only_never_buys_a_correction(self):
        session = Session(Response("\ufeff \u200b"), Response(reply()))
        with patch.object(h.requests, "Session", return_value=session):
            with self.assertRaisesRegex(h.H3ImageError, "empty_content"):
                Node.execute(prompt="A cup.", api_key="test-placeholder")
        self.assertEqual(len(session.calls), 1)
        self.assertTrue(session.closed)

    def test_invisible_caption_cannot_replace_a_previous_success(self):
        slot = "t8-h3-image-empty-pass12"
        title = "\ufeff杯\u200b子 👩\u200d🔬"
        session = Session(Response(reply(text=title)), Response(reply(text=" \u200b\ufeff")))
        with patch.object(h.requests, "Session", return_value=session):
            good = Node.execute(prompt=title, locked_text=title, recovery_slot=slot, api_key="test-placeholder").result
            self.assertEqual(good[0], title)
            with self.assertRaisesRegex(h.H3ImageError, "empty_caption"):
                Node.execute(prompt="A cup.", recovery_slot=slot, max_corrections=0, api_key="test-placeholder")
            self.assertEqual(Node.execute(recovery_action="restore_last", recovery_slot=slot).result[:3], good[:3])
        self.assertEqual(len(session.calls), 2)

    def test_bad_caption_or_numeric_field_respects_one_correction(self):
        bad_number = '{"expanded_caption":"A cup.","aspect_ratio":' + "1" * 6000 + "}"
        for bad in (reply(text="\ufeff"), bad_number):
            session = Session(Response(bad), Response(reply()))
            with self.subTest(size=len(bad)), patch.object(h.requests, "Session", return_value=session):
                out = Node.execute(prompt="A cup.", api_key="test-placeholder").result
                self.assertEqual(out[2], reply())
                self.assertEqual(json.loads(out[3])["correction_calls"], 1)
                self.assertEqual(len(session.calls), 2)

    def test_restore_rejects_impossible_report_claims(self):
        slot = "t8-h3-image-invalid-pass12"
        with patch.object(h.requests, "Session", return_value=Session(Response(reply()))):
            out = Node.execute(prompt="A cup.", recovery_slot=slot, width=1200, height=900,
                               api_key="test-placeholder").result
        for invalid in ({"ratio_mapped_to_supported": 0}, {"origin": "cache"}, {"recovery_saved": False},
                        {"locked_line_count": len(out[0]) + 1, "exact_text_order_verified": True},
                        {"downstream_token_check": {"status": "verified", "measured": 4}},
                        {"output_budgets": "wrong"}):
            values = (*out[:3], json.dumps({**json.loads(out[3]), **invalid}))
            with self.subTest(invalid=invalid), patch.object(h, "recover_outputs", return_value=values):
                with self.assertRaisesRegex(h.H3ImageError, "recovery_invalid"):
                    Node.execute(recovery_slot=slot, recovery_action="restore_last")
