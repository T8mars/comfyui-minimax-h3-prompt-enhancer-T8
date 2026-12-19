"""Offline H3 regression cases: preserve paid history and exact foreign literals."""
import json
import sys
import unittest
from unittest.mock import patch

from test_nodes import FakeSession, nodes
import test_h3_relay_integration as relay


H3 = nodes.MiniMaxH3PromptEnhancer
COMPONENT = "MiniMaxH3PromptEnhancerT8"
RECOVERY = sys.modules[nodes.begin_recovery_record.__module__]
CONFIG = {"event_count": 2, "time_ranges": ""}
ZH = "开往首都的各位旅客请注意，请照看好随身物品，在列车进站之前请站在黄色安全线以内候车。"
EN = ("All passengers travelling to the capital please keep your belongings close and wait behind "
      "the yellow safety line until the train arrives at the platform.")


class RecoveryRecheck(unittest.TestCase):
    def setUp(self):
        self.fixture = relay.RelayIntegrationTests()

    def seed(self, mode):
        args = self.fixture.inputs(recovery_slot="h3-recheck-" + self._testMethodName, relay_mode=mode,
                                   api_key="test-placeholder")
        response = self.fixture.draft() if mode == nodes.RELAY else "Saved H3 output."
        with patch.object(nodes, "_request_completion", return_value=response):
            result = H3.execute(**args)
        return args, tuple(result.result)

    def test_preflight_errors_preserve_all_previous_outputs_without_billing(self):
        for mode in (nodes.NORMAL, nodes.RELAY):
            args, cached = self.seed(mode)
            for override in ({"prompt": "  "}, {"description_word_target": 15}, {"task_type": "I2VA"},
                             {"duration_seconds": 0}, {"prompt_mode": "参考模板融合", "reference_template": ""}):
                with self.subTest(mode=mode, override=override), \
                        patch.object(nodes, "_request_completion", side_effect=AssertionError("No request")), \
                        patch.object(nodes, "begin_recovery_record", wraps=nodes.begin_recovery_record) as begin:
                    with self.assertRaises(nodes.PromptEnhancerError):
                        H3.execute(**{**args, **override})
                    restored = H3.execute(**args, recovery_action=nodes.RECOVERY_ACTION_RESTORE)
                    self.assertEqual(tuple(restored.result), cached)
                    begin.assert_not_called()

    def test_provider_preflight_error_does_not_overwrite_complete_result(self):
        args, cached = self.seed(nodes.NORMAL)
        with patch.object(nodes, "_provider_config", side_effect=nodes.PromptEnhancerError("Invalid provider")):
            with self.assertRaisesRegex(nodes.PromptEnhancerError, "Invalid provider"):
                H3.execute(**args)
        self.assertEqual(tuple(H3.execute(**args, recovery_action="restore_last").result), cached)

    def test_invalid_slot_rejected_before_upload_or_generation(self):
        with patch.object(nodes, "_upload_media_plan", side_effect=AssertionError("No upload")), \
                patch.object(nodes, "_request_completion", side_effect=AssertionError("No request")), \
                self.assertRaises(nodes.CompletionRecoveryError):
            H3.execute(**self.fixture.inputs(api_key="test-placeholder", recovery_slot="bad"))

    def test_started_request_failure_cannot_restore_stale_success(self):
        args, _ = self.seed(nodes.NORMAL)
        slot = args["recovery_slot"]
        def fail(*unused, **kwargs):
            self.assertEqual(RECOVERY.recovery_status(COMPONENT, slot)["state"], "started")
            raise nodes.PromptEnhancerError("Request failed")
        with patch.object(nodes, "_request_completion", side_effect=fail):
            with self.assertRaisesRegex(nodes.PromptEnhancerError, "Request failed"):
                H3.execute(**args)
        self.assertEqual(RECOVERY.recovery_status(COMPONENT, slot)["state"], "failed")
        with self.assertRaises(nodes.PromptEnhancerError):
            H3.execute(**args, recovery_action="restore_last")

    def test_interrupted_stream_never_falls_back_to_stale_result(self):
        args, _ = self.seed(nodes.RELAY)
        slot = args["recovery_slot"]
        def interrupt(*unused, **kwargs):
            error = nodes.PromptEnhancerError("Interrupted")
            nodes.checkpoint_recovery_text(COMPONENT, slot, "partial")
            nodes.mark_recovery_ambiguous(COMPONENT, slot, error)
            raise error
        with patch.object(nodes, "_request_completion", side_effect=interrupt):
            with self.assertRaisesRegex(nodes.PromptEnhancerError, "Interrupted"):
                H3.execute(**args)
        self.assertEqual(RECOVERY.recovery_status(COMPONENT, slot)["state"], "ambiguous_partial")
        with self.assertRaises(nodes.PromptEnhancerError):
            H3.execute(**args, recovery_action="restore_last")


class LiteralLanguageRecheck(unittest.TestCase):
    def test_relay_foreign_spoken_and_visible_text_requires_no_translation_call(self):
        fixture = relay.RelayIntegrationTests()
        for language, text, draft in (
            ("English", f"A sign reads “{ZH}”", fixture.draft()),
            ("English", f"An announcement plays (S1) <d>[Chinese] {ZH}</d>.", fixture.draft()),
            ("中文", f'屏幕显示"{EN}"。', fixture.chinese_draft()),
            ("中文", f"站内播报(S1) <d>[English] {EN}</d>。", fixture.chinese_draft()),
        ):
            with self.subTest(language=language, text=text):
                data = json.loads(draft)
                data["events"][0]["prompt"] = text
                data["native_prompt"] = data["native_prompt"].replace("[Shot 1]", "[Shot 1] " + text, 1)
                reply = json.dumps(data)
                session = FakeSession(reply)
                args = dict(fixture.inputs(), output_language=language, prompt=text)
                result = nodes.enhance_prompt(**args, api_key="test-placeholder", session=session, relay_config=CONFIG)
                self.assertEqual(len(session.chat_requests), 1)
                self.assertEqual(result, reply)

    def test_offline_local_provider_does_not_retranslate_exact_dialogue(self):
        from test_local_qwen import FakeLocalProvider
        fixture = relay.RelayIntegrationTests()
        data = json.loads(fixture.draft())
        text = f"She says (S1) <d>[Chinese] {ZH}</d>."
        data["events"][0]["prompt"] = text
        for config, reply in ((None, text), (CONFIG, json.dumps(data))):
            with self.subTest(relay=bool(config)), patch.object(nodes, "LocalQwenProvider", FakeLocalProvider), \
                    patch.object(FakeLocalProvider, "instances", []), patch.object(FakeLocalProvider, "response", reply):
                result = nodes.enhance_prompt(prompt=text, output_language="English", relay_config=config,
                                              api_mode=nodes.LOCAL_QWEN_API_MODE)
                self.assertEqual(result, reply)
                self.assertEqual(len(FakeLocalProvider.instances[0].calls), 1)

    def test_relay_bad_description_cannot_hide_behind_native_dialogue(self):
        data = json.loads(relay.RelayIntegrationTests().chinese_draft())
        data["events"][0]["prompt"] = f"The woman waves goodbye. <d>[Chinese] {ZH}</d>"
        self.assertTrue(nodes._needs_h3_language_repair(json.dumps(data), "中文", CONFIG))

    def test_normal_mode_preserves_quotes_and_still_flags_wrong_prose(self):
        for text, target in ((f"屏幕写着“{EN}”。", "中文"), (f"She reads <d>[Chinese] {ZH}</d>.", "English")):
            with self.subTest(target=target):
                session = FakeSession(text)
                result = nodes.enhance_prompt(prompt=text, output_language=target, api_key="test-placeholder",
                                              session=session)
                self.assertEqual((result, len(session.chat_requests)), (text, 1))
        for text in (EN, f'"{EN}"', f"{EN} <d>[Chinese] {ZH}</d>"):
            with self.subTest(text=text):
                self.assertTrue(nodes._needs_h3_language_repair(text, "中文", None))
