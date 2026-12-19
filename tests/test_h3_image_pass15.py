"""H3 Image: tolerate stacked encoding marks at JSON boundaries only."""
import json
import unittest
from unittest.mock import patch

import numpy as np

from test_h3_image_node import Node, Response, Session, StreamResponse, c, h, reply


class ImageBoundaryTests(unittest.TestCase):
    def test_complete_text_and_edit_answers_never_need_an_extra_post(self):
        title = "雨\ufeff\ufeff天 <think>logo</think>"
        for task in (c.T2I, c.EDIT):
            ratio = "4:3" if task == c.T2I else "1001:999"
            refs = None if task == c.T2I else {"reference_image_8": np.zeros((1, 3, 4, 3))}
            answer = reply(task, text=f"The sign says '{title}'.", ratio=ratio)
            for raw in ("\ufeff\ufeff" + answer, "\ufeff\ufeff```JSON\n\ufeff\ufeff" + answer + "\n```"):
                session = Session(Response(raw), Response(answer))
                slot = "t8-image-stacked-mark-pass15"
                with self.subTest(task=task, wrapped="```" in raw), patch.object(h.requests, "Session", return_value=session):
                    out = Node.execute(prompt="A sign.", task_type=task, aspect_ratio=ratio, locked_text=title,
                                       api_mode=h.AI_WORKSHOP_API_MODE, api_key="test-placeholder",
                                       reference_images=refs, recovery_slot=slot).result
                    self.assertEqual(len(session.calls), 1)
                    self.assertEqual(out[2], answer)
                    self.assertEqual(json.loads(out[3])["correction_calls"], 0)
                    cached = Node.execute(recovery_slot=slot, recovery_action="restore_last").result
                    self.assertEqual(cached[:3], out[:3])
                    self.assertEqual(len(session.calls), 1)

    def test_complete_stream_without_done_keeps_literal_marks(self):
        answer = reply(text="The label reads 'T\ufeff8'.")
        for raw in ("\ufeff\ufeff" + answer, "```json \ufeff\ufeff" + answer + "```"):
            session = Session(StreamResponse(raw))
            with self.subTest(wrapped="```" in raw), patch.object(h.requests, "Session", return_value=session):
                out = Node.execute(prompt="A sign.", locked_text="T\ufeff8", api_key="test-placeholder").result
                self.assertEqual(out[2], answer)
                self.assertEqual(len(session.calls), 1)

    def test_outer_marks_cannot_hide_partial_mixed_or_invalid_json(self):
        for body in (reply()[:-1], reply() + reply(), reply() + " note",
                     reply().replace("{", "{\ufeff", 1), reply(c.EDIT)):
            with self.subTest(body=body), self.assertRaises(c.H3ImageContractError):
                c.parse_result("\ufeff\ufeff" + body, c.T2I)
