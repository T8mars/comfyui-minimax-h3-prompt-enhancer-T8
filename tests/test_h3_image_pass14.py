"""H3 Image: isolated variation selectors have no visible glyph."""
import json
import unittest
from unittest.mock import patch

import numpy as np

from test_h3_image_node import Node, Response, Session, c, h, reply


class H3ImageSelectorTests(unittest.TestCase):
    def test_isolated_selectors_are_neither_briefs_nor_captions(self):
        for blank in ("\ufe0f", "\ufeff \ufe0e\u200d", "\U000e0100", "\u180b\u180f", "\u034f"):
            with self.subTest(blank=repr(blank)), patch.object(h, "_generate") as generate:
                self.assertIsNot(Node.validate_inputs(prompt=blank), True)
                with self.assertRaisesRegex(h.H3ImageError, "brief"):
                    Node.execute(prompt=blank)
                generate.assert_not_called()
                with self.assertRaises(c.H3ImageContractError) as error:
                    c.parse_result(reply(text=blank), c.T2I)
                self.assertEqual(error.exception.code, "empty_caption")

    def test_blank_selector_row_never_requires_a_repair(self):
        for task in (c.T2I, c.EDIT):
            refs = {"reference_image_15": np.zeros((1, 2, 3, 3))} if task == c.EDIT else None
            session = Session(Response(reply(task)), Response(reply(task)))
            with self.subTest(task=task), patch.object(h.requests, "Session", return_value=session):
                result = Node.execute(prompt="A cup.", task_type=task, reference_images=refs,
                                      api_mode=h.AI_WORKSHOP_API_MODE, api_key="test-placeholder",
                                      locked_text="\ufe0f").result
                self.assertEqual(len(session.calls), 1)
                self.assertEqual(json.loads(result[3])["locked_line_count"], 0)

    def test_selector_inside_visible_copy_survives_restore_and_stays_required(self):
        slot = "t8-h3-image-visible-selectors-pass14"
        title = "❤\ufe0f 茶\U000e0100"
        session = Session(Response(reply(text=title)))
        with patch.object(h.requests, "Session", return_value=session):
            output = Node.execute(prompt=title, locked_text=title, recovery_slot=slot, api_key="test-placeholder").result
            restored = Node.execute(recovery_action="restore_last", recovery_slot=slot).result
        self.assertEqual(output[0], title)
        self.assertEqual(restored[:3], output[:3])
        self.assertEqual(len(session.calls), 1)
        with self.assertRaisesRegex(c.H3ImageContractError, "Preserve exact"):
            c.parse_result(reply(text="❤ 茶"), c.T2I, locked_text=title)
