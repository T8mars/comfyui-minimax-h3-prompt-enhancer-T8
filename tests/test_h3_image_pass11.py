"""H3 Image: complete fenced JSON must not trigger a second provider call."""
import json
import unittest
from unittest.mock import patch

import numpy as np

from test_h3_image_node import Node, Response, Session, StreamResponse, c, h, reply


class ImageFenceTests(unittest.TestCase):
    def test_complete_fences_do_not_spend_a_correction_or_change_locked_copy(self):
        title = "咖啡馆 <think>keep</think> ```"
        answer = reply(text=f"The sign reads '{title}'.")
        for prefix, suffix in (("```json\n", "```"), ("```json ", " ```"), ("```", "```"),
                               ("```JSON\r", "\r```"), ("\ufeff```JSON \ufeff", "```")):
            with self.subTest(prefix=prefix):
                session = Session(Response(prefix + answer + suffix), Response(answer))
                with patch.object(h.requests, "Session", return_value=session):
                    out = Node.execute(prompt="A sign.", locked_text=title, api_key="test-placeholder").result
                self.assertEqual(len(session.calls), 1)
                self.assertEqual(out[2], answer)
                report = json.loads(out[3])
                self.assertEqual(report["correction_calls"], 0)
                self.assertEqual(report["normalized_wrapper"], "json_fence")

    def test_streamed_complete_fence_without_done(self):
        answer = reply()
        session = Session(StreamResponse("```json " + answer + "```"))
        with patch.object(h.requests, "Session", return_value=session):
            out = Node.execute(prompt="A cup.", api_key="test-placeholder", max_corrections=0).result
        self.assertEqual(out[2], answer)
        self.assertEqual(len(session.calls), 1)

    def test_inline_fence_keeps_edit_ratio_and_locked_copy(self):
        answer = reply(c.EDIT, text="The sign reads 雨 and 雨.", ratio="1001:999")
        session = Session(Response("```json " + answer + "```"))
        with patch.object(h.requests, "Session", return_value=session):
            out = Node.execute(prompt="Change the sign.", task_type=c.EDIT, locked_text="雨\n雨",
                               api_mode=h.AI_WORKSHOP_API_MODE, api_key="test-placeholder",
                               reference_images={"reference_image_3": np.zeros((1, 3, 4, 3))},
                               width=1001, height=999, max_corrections=0).result
        self.assertEqual(out[2], answer)
        self.assertEqual(len(session.calls), 1)

    def test_inline_fences_do_not_hide_invalid_or_mixed_answers(self):
        answer = reply()
        for bad in (answer[:-1], answer + " extra", "prefix " + answer, answer + "``````" + answer,
                    '{"expanded_caption":"A","aspect_ratio":"4:3","aspect_ratio":"4:3"}'):
            with self.subTest(bad=bad), self.assertRaises(c.H3ImageContractError):
                c.parse_result("```json " + bad + "```", c.T2I)
