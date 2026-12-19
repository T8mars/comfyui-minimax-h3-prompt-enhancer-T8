"""Check native H3 literal preservation through the JSON and SSE chat paths."""
import unittest
from unittest.mock import patch

from test_json_reasoning_preservation import StreamResponse
from test_nodes import FakeSession, PromptEnhancerTests as _Base, basic_output


class H3ResponsePass14(unittest.TestCase):
    run_enhancer = _Base.run_enhancer

    def test_bom_before_native_header_does_not_erase_sign_text(self):
        for literal in ("<think>logo</think>", "<think>"):
            native = basic_output().replace("daylight.", f'daylight. A sign reads "{literal}".')
            for prefix in ("\ufeff", "\ufeff \t"):
                expected = prefix + native
                with self.subTest(prefix=prefix, literal=literal, stream=False):
                    choices = [{"index": 0, "message": {"content": expected}}]
                    session = FakeSession("", chat_payload={"choices": choices})
                    result = self.run_enhancer(session)
                    self.assertEqual(len(session.chat_requests), 1)
                    self.assertEqual(result, expected)
                with self.subTest(prefix=prefix, literal=literal, stream=True):
                    split = native.index("<think>") + 3
                    response = StreamResponse(["<think>remove me</think>", prefix,
                                               native[:split], native[split:]])
                    with patch.object(FakeSession, "post", return_value=response) as post:
                        result = self.run_enhancer(FakeSession(""))
                        post.assert_called_once()
                        self.assertTrue(response.closed)
                        self.assertEqual(result, expected)


del _Base
