"""H3 recovery: respect the saved result format, independent of director metadata."""
import sys
import unittest
from unittest.mock import patch

from test_nodes import nodes
import test_h3_relay_integration as relay

recovery = sys.modules[nodes.begin_recovery_record.__module__]
COMPONENT = "MiniMaxH3PromptEnhancerT8"


class H3CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.slot = "t8-checkpoint-" + self._testMethodName
        self.addCleanup(recovery.clear_recovery_records)

    def test_status_marks_only_complete_h3_results(self):
        for name, values, mode in (
            (COMPONENT, ("first",), "normal"),
            (COMPONENT, ("first", "global", "local", "0-1", 25, "{}"), "relay"),
            ("Seedance20PromptEnhancerT8", ("first",), None),
        ):
            recovery.begin_recovery_record(name, self.slot, "fixture")
            self.assertNotIn("h3_output_mode", recovery.recovery_status(name, self.slot))
            recovery.complete_recovery_record(name, self.slot, values)
            status = recovery.recovery_status(name, self.slot)
            self.assertEqual(status.get("h3_output_mode"), mode)
            self.assertNotIn("first", str(status))
            recovery.mark_recovery_failed(name, self.slot, RuntimeError())
            self.assertNotIn("h3_output_mode", recovery.recovery_status(name, self.slot))

    def test_status_is_a_snapshot_not_a_mutable_reference(self):
        speech = dict(schema_version="t8-speech-reference/v1", purpose="reference",
                      source="provided_plain", status="complete", cue_count=1,
                      timed=False, requires_review=False)
        recovery.begin_recovery_record(COMPONENT, self.slot, "fixture", metadata={"speech_reference": speech})
        recovery.complete_recovery_record(COMPONENT, self.slot, ("first",))
        status = recovery.recovery_status(COMPONENT, self.slot)
        status["creation_metadata"]["speech_reference"]["cue_count"] = 42
        again = recovery.recovery_status(COMPONENT, self.slot)
        self.assertEqual(again["creation_metadata"]["speech_reference"]["cue_count"], 1)

    def check_switch(self, original, other, values, label):
        recovery.begin_recovery_record(COMPONENT, self.slot, "fixture")
        recovery.complete_recovery_record(COMPONENT, self.slot, values)
        inputs = relay.RelayIntegrationTests().inputs(recovery_action="restore_last", recovery_slot=self.slot)
        execute = nodes.MiniMaxH3PromptEnhancer.execute
        with patch.object(nodes, "enhance_prompt", side_effect=AssertionError("resubmitted")):
            with self.assertRaisesRegex(nodes.PromptEnhancerError, label):
                execute(**inputs, relay_mode=other)
            self.assertTrue(recovery.recovery_status(COMPONENT, self.slot)["recoverable"])
            result = execute(**inputs, relay_mode=original)
        self.assertEqual(tuple(result.result), values if len(values) == 6 else (values[0], "", "", "", 0, ""))
        self.assertIsInstance(result[4], int)

    def test_suggest_normal_and_keep_checkpoint(self):
        self.check_switch(nodes.NORMAL, nodes.RELAY, ("first",), "Normal")

    def test_suggest_relay_and_keep_checkpoint(self):
        self.check_switch(nodes.RELAY, nodes.NORMAL, ("first", "global", "local", "0-1", 25, "{}"), "Prompt Relay")
