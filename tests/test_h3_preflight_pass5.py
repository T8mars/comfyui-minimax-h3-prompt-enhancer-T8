"""H3 request validation must fail before generation or replacing the last result."""
import unittest
from unittest.mock import patch

from test_nodes import FakeSession, basic_output, nodes
import test_h3_relay_integration as relay


class H3Preflight(unittest.TestCase):
    def setUp(self):
        self.fixture = relay.RelayIntegrationTests()
        self.args = self.fixture.inputs(api_key="test-placeholder", recovery_slot="h3-guard-" + self._testMethodName)

    def reject(self, **extra):
        execute = nodes.MiniMaxH3PromptEnhancer.execute
        with patch.object(nodes, "_request_completion", return_value=basic_output()):
            original = tuple(execute(**self.args).result)
        with patch.object(nodes, "_request_completion", return_value=self.fixture.draft()) as request:
            with self.assertRaises(nodes.PromptEnhancerError):
                execute(**{**self.args, **extra})
            request.assert_not_called()
            restored = execute(**self.args, recovery_action="restore_last")
            self.assertEqual(tuple(restored.result), original)
            request.assert_not_called()

    def test_unknown_recovery_action_never_falls_through_to_generation(self):
        for invalid in ("restore", "restore_last ", "retry", True):
            with self.subTest(invalid=invalid):
                self.reject(recovery_action=invalid)

    def test_fractional_or_boolean_event_count_does_not_change_the_requested_timeline(self):
        for invalid in (2.7, -0.5, True):
            with self.subTest(invalid=invalid):
                self.reject(relay_mode=nodes.RELAY, relay_event_count=invalid)

    def test_relay_bad_numbers_raise_node_error_not_conversion_tracebacks(self):
        for invalid in (float("inf"), float("nan"), "not a count"):
            with self.subTest(invalid=invalid):
                self.reject(relay_mode=nodes.RELAY, relay_event_count=invalid)

    def test_invalid_relay_override_does_not_start_generation(self):
        for invalid in (True, False, "not a duration"):
            with self.subTest(invalid=invalid):
                self.reject(relay_mode=nodes.RELAY, relay_duration_seconds=invalid)

    def test_zero_string_duration_uses_the_target_and_accepts_integral_event_values(self):
        for count in ("2", 2.0):
            with self.subTest(count=count), patch.object(nodes, "enhance_prompt", return_value=self.fixture.draft()) as send:
                result = nodes.MiniMaxH3PromptEnhancer.execute(**self.args, relay_mode=nodes.RELAY,
                                                              relay_duration_seconds="0", relay_event_count=count)
                self.assertEqual(send.call_args.kwargs["duration_seconds"], 8)
                self.assertEqual(send.call_args.kwargs["relay_config"]["event_count"], 2)
                self.assertEqual(len(result[2].splitlines()), 2)

    def test_integer_only_controls_are_not_silently_truncated(self):
        for name, invalid in (("duration_seconds", 5.8), ("duration_seconds", True),
                              ("description_word_target", 80.25), ("description_word_target", -0.1),
                              ("duration_seconds", float("inf")), ("description_word_target", float("inf"))):
            with self.subTest(name=name, value=invalid):
                session = FakeSession(basic_output())
                with self.assertRaises(nodes.PromptEnhancerError):
                    nodes.enhance_prompt(**{**self.args, name: invalid}, session=session)
                self.assertEqual(session.chat_requests, [])

    def test_fractional_relay_duration_stays_exact_and_restore_skips_current_validation(self):
        with patch.object(nodes, "enhance_prompt", return_value=self.fixture.draft()) as send:
            result = nodes.MiniMaxH3PromptEnhancer.execute(**self.args, relay_mode=nodes.RELAY,
                                                          relay_duration_seconds="25.29", relay_event_count=2)
            restored = nodes.MiniMaxH3PromptEnhancer.execute(**self.args, relay_mode=nodes.RELAY,
                                                            relay_event_count="bad", recovery_action="restore_last")
            self.assertEqual(send.call_count, 1)
            self.assertEqual(send.call_args.kwargs["duration_seconds"], 25.29)
            self.assertEqual(tuple(result.result), tuple(restored.result))
            self.assertEqual(restored[4], 617)
