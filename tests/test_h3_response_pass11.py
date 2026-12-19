"""Regression tests for native H3 gateway failures, with no network requests."""
from io import BytesIO
import json
import unittest
from unittest.mock import patch

import requests

from test_nodes import FakeSession, PromptEnhancerTests as _Base, basic_output, nodes


def encode(*choices):
    return json.dumps({"choices": choices}, ensure_ascii=False).encode()


class H3ResponsePass11(unittest.TestCase):
    run_enhancer = _Base.run_enhancer

    def receive(self, body, streaming=False, content_type="application/json"):
        response = requests.Response()
        response.status_code = 200
        response.headers["Content-Type"] = "text/event-stream" if streaming else content_type
        response.encoding = requests.utils.get_encoding_from_headers(response.headers)
        response.raw = BytesIO(b"data: " + body + b"\n\ndata: [DONE]\n\n" if streaming else body)
        with patch.object(FakeSession, "post", return_value=response) as post, \
                patch.object(response, "close", wraps=response.close) as close:
            try:
                return self.run_enhancer(FakeSession(""))
            finally:
                post.assert_called_once()
                close.assert_called_once()

    def test_damaged_utf8_is_not_a_successful_prompt(self):
        text = basic_output().replace("daylight.", 'daylight. A sign reads "出发".')
        body = encode({"message": {"content": text}}).replace("出".encode(), b"\xff")
        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                with self.assertRaisesRegex(nodes.PromptEnhancerError, "invalid JSON"):
                    self.receive(body, streaming)

    def test_intentional_replacement_character_is_valid_text(self):
        text = basic_output().replace("daylight.", 'daylight. A sign reads "出发\ufffd".')
        body = encode({"message": {"content": text}})
        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                self.assertEqual(self.receive(body, streaming), text)

    def test_explicit_legacy_charset_is_still_respected(self):
        text = basic_output().replace("daylight.", 'daylight. A sign reads "café".')
        raw = encode({"message": {"content": text}}).decode().encode("latin-1")
        self.assertEqual(self.receive(raw, content_type="application/json; charset=iso-8859-1"), text)

    def test_error_part_overrides_stale_answer(self):
        for field, streaming in (("message", False), ("message", True), ("delta", True)):
            for failure in ({"type": "error", "message": "private detail"},
                            {"error": {"message": "private detail"}}):
                parts = [{"type": "text", "text": basic_output()}, failure]
                with self.subTest(field=field, streaming=streaming, failure=failure):
                    with self.assertRaises(nodes.PromptEnhancerError) as caught:
                        self.receive(encode({"index": 0, field: {"content": parts}}), streaming)
                    self.assertNotIn("private detail", str(caught.exception))

    def test_error_in_an_alternative_does_not_hide_valid_primary(self):
        secondary = {"index": 1, "message": {"content": [{"type": "error"}]}}
        parts = [{"type": "text", "text": basic_output(), "error": None}]
        body = encode(secondary, {"index": 0, "message": {"content": parts}})
        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                self.assertEqual(self.receive(body, streaming), basic_output())


del _Base
