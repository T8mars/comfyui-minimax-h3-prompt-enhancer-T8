"""OpenAI-compatible JSON responses without declared character sets."""
from io import BytesIO
import json
import unittest
from unittest.mock import patch

import requests

from test_nodes import FakeSession, PromptEnhancerTests as _Base, basic_output, nodes


class H3JsonMediaType(unittest.TestCase):
    run_enhancer = _Base.run_enhancer

    def read_reply(self, content_type, body):
        response = requests.Response()
        response.status_code = 200
        response.headers["Content-Type"] = content_type
        response.encoding = requests.utils.get_encoding_from_headers(response.headers)
        response.raw = BytesIO(body)
        with patch.object(FakeSession, "post", return_value=response) as post, \
                patch.object(response, "close", wraps=response.close) as close:
            try:
                return self.run_enhancer(FakeSession(""))
            finally:
                post.assert_called_once()
                close.assert_called_once()

    def test_undeclared_json_charset_preserves_visible_text(self):
        text = basic_output().replace("daylight.", 'daylight. A sign reads "出发🚲".')
        raw = json.dumps({"choices": [{"message": {"content": text}}]}, ensure_ascii=False).encode()
        for kind in ("text/json", "Text/JSON; version=1", "application/openai+json"):
            with self.subTest(kind=kind):
                self.assertEqual(self.read_reply(kind, raw), text)

    def test_corrupt_json_bytes_do_not_become_mojibake(self):
        text = basic_output().replace("daylight.", 'daylight. A sign reads "出发🚲".')
        raw = json.dumps({"choices": [{"message": {"content": text}}]}, ensure_ascii=False).encode()
        damaged = raw.replace("出".encode(), b"\xff")
        for kind in ("text/json", "application/openai+json"):
            with self.subTest(kind=kind):
                with self.assertRaisesRegex(nodes.PromptEnhancerError, "invalid JSON"):
                    self.read_reply(kind, damaged)

    def test_explicit_charset_still_wins(self):
        text = basic_output().replace("daylight.", 'daylight. A sign reads "été".')
        raw = json.dumps({"choices": [{"message": {"content": text}}]}, ensure_ascii=False).encode("latin1")
        self.assertEqual(self.read_reply("text/json; Charset=iso-8859-1", raw), text)


del _Base
