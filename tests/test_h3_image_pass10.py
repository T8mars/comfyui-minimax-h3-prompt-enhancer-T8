"""H3 Image: a byte order mark is not prose, and dimensions must match on restore."""
import json
import unittest
from unittest.mock import patch

import numpy as np

from test_h3_image_node import Node, Response, Session, StreamResponse, c, h, reply


class ImagePass10(unittest.TestCase):
    def run_once(self, response, **kwargs):
        session = Session(response)
        try:
            with patch.object(h.requests, "Session", return_value=session):
                return Node.execute(prompt="A cup.", api_key="test-placeholder", **kwargs).result
        finally:
            self.assertEqual(len(session.calls), 1)
            self.assertTrue(session.closed)

    def test_bom_outside_json_never_buys_a_repair_or_changes_copy(self):
        title = "咖啡\ufeff馆，<think>keep</think>"
        raw = reply(text="A sign reads '" + title + "'.")
        for value in ("\ufeff" + raw, "\ufeff```json\n" + raw + "\n```",
                      "```json\r\n\ufeff" + raw + "\r\n```"):
            with self.subTest(value=value):
                out = self.run_once(Response(value), locked_text=title)
                self.assertEqual(out[2], raw)
                report = json.loads(out[3])
                self.assertEqual(report["correction_calls"], 0)
                self.assertFalse(report["leading_reasoning_removed"])

    def test_bom_complete_stream_without_done_uses_validated_answer(self):
        raw = reply(text='A sign reads "慢一点".')
        out = self.run_once(StreamResponse("\ufeff" + raw), locked_text="慢一点")
        self.assertEqual(out[2], raw)

    def test_edit_bom_preserves_exact_ratio_and_original_visible_copy(self):
        raw = reply(c.EDIT, text="A sign reads '雨天'.", ratio="1001:999")
        out = self.run_once(Response("\ufeff" + raw), api_mode=h.AI_WORKSHOP_API_MODE,
                            reference_images={"reference_image_0": np.zeros((1, 4, 7, 3))},
                            width=1001, height=999, task_type=c.EDIT, locked_text="雨天",
                            max_corrections=0)
        self.assertEqual(out[2], raw)
        self.assertEqual(out[1], "1001:999")

    def test_bom_does_not_authorize_partial_duplicate_or_mixed_payload(self):
        for raw in (reply()[:-1], reply() + " extra", reply() + reply(),
                    '{"expanded_caption":"A","aspect_ratio":"4:3","aspect_ratio":"1:1"}'):
            with self.subTest(raw=raw), self.assertRaises(c.H3ImageContractError):
                c.parse_result("\ufeff" + raw, c.T2I)

    def test_cached_dimensions_and_caption_ratio_must_agree(self):
        slot = "t8-image-ratio-pass10"
        out = self.run_once(Response(reply()), width=1200, height=900, recovery_slot=slot)
        for change in ({"canvas_dimensions": {"width": 900, "height": 900}},
                       {"canvas_dimensions": {"width": -1, "height": 900}},
                       {"exact_canvas_aspect_ratio": "1:1"}, {"ratio_source": "adaptive"},
                       {"resolved_canvas_aspect_ratio": "16:9"}, {"ratio_mapped_to_supported": True}):
            report = {**json.loads(out[3]), **change}
            with self.subTest(change=change), patch.object(h, "recover_outputs", return_value=(*out[:3], json.dumps(report))):
                with self.assertRaisesRegex(h.H3ImageError, "recovery_invalid"):
                    Node.execute(recovery_slot=slot, recovery_action="restore_last")

    def test_valid_mapped_cached_dimensions_ignore_new_inputs(self):
        slot = "t8-image-mapped-pass10"
        out = self.run_once(Response(reply(ratio="1:1")), width=1001, height=999, recovery_slot=slot)
        restored = Node.execute(width=1920, height=1080, recovery_slot=slot, recovery_action="restore_last").result
        self.assertEqual(restored[:3], out[:3])
        self.assertTrue(json.loads(restored[3])["ratio_mapped_to_supported"])
