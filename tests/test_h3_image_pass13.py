"""Invisible layout rows must not cause another H3 Image provider request."""
import json
import unittest
from unittest.mock import patch

import numpy as np

from test_h3_image_node import Node, Response, Session, c, h, reply


class H3ImageVisibleCopyTests(unittest.TestCase):
    def test_blank_format_only_copy_needs_no_provider_correction(self):
        for task in (c.T2I, c.EDIT):
            session = Session(Response(reply(task)), Response(reply(task)))
            refs = {"reference_image_0": np.zeros((1, 2, 3, 3))} if task == c.EDIT else None
            with self.subTest(task=task), patch.object(h.requests, "Session", return_value=session):
                out = Node.execute(prompt="An ivory cup.", task_type=task, reference_images=refs,
                                   api_mode=h.AI_WORKSHOP_API_MODE, api_key="test-placeholder",
                                   locked_text="\ufeff\r\n \u200b\u2060 \n\t\u200d").result
                self.assertEqual(len(session.calls), 1)
                self.assertNotIn("Exact visible text data", str(session.calls[0][1]["json"]["messages"]))
                report = json.loads(out[3])
                self.assertEqual(report["locked_line_count"], 0)
                self.assertIs(report["exact_text_order_verified"], False)
                self.assertEqual(report["correction_calls"], 0)

    def test_edit_visible_copy_and_budget_survive_blank_rows_and_restore(self):
        slot = "t8-h3-image-visible-copy-pass13"
        line = "  \ufeff杯\u200b子 👩\u200d🔬  "
        locks = line + "\u2028 \u200b\u200d \u2029" + line
        caption = f"The two signs read '{line}' and '{line}'."
        session = Session(Response(reply(c.EDIT, text=caption, ratio="1001:999")))
        with patch.object(h.requests, "Session", return_value=session):
            out = Node.execute(prompt="Change the two signs.", task_type=c.EDIT, aspect_ratio="4:3",
                               width=1001, height=999, reference_images={"reference_image_15": np.zeros((1, 2, 3, 3))},
                               api_mode=h.AI_WORKSHOP_API_MODE, api_key="test-placeholder", llm_max_tokens=4096,
                               locked_text=locks, max_corrections=0, recovery_slot=slot).result
            restored = Node.execute(recovery_action="restore_last", recovery_slot=slot).result
        self.assertEqual(len(session.calls), 1)
        sent = session.calls[0][1]["json"]["messages"][0]["content"][-1]["text"]
        self.assertIn(json.dumps([line, line], ensure_ascii=False), sent)
        self.assertEqual(out[:2], (caption, "1001:999"))
        self.assertEqual(restored[:3], out[:3])
        report = json.loads(restored[3])
        self.assertEqual(report["locked_line_count"], 2)
        self.assertEqual(report["output_budgets"][0]["requested"], 4096)
        self.assertEqual(report["image_map"][0]["source_slot"], "reference_image_15")

    def test_formatting_inside_visible_text_still_matters(self):
        for changed in ("SALE and SALE", "SA\u200bLE"):
            with self.subTest(changed=changed), self.assertRaisesRegex(c.H3ImageContractError, "Preserve exact"):
                c.parse_result(reply(text=changed), c.T2I, locked_text="SA\u200bLE\n\u2060\nSA\u200bLE")
