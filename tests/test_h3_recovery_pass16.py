"""A late H3 callback must not replace the more recent use of a recovery slot."""
from concurrent.futures import ThreadPoolExecutor
import sys
import threading
import unittest
from unittest.mock import patch

from test_nodes import nodes
import test_h3_relay_integration as relay

cache = sys.modules[nodes.begin_recovery_record.__module__]
KEY = ("MiniMaxH3PromptEnhancerT8", "t8-cache-late-result-16")


class ConcurrentRecovery(unittest.TestCase):
    def setUp(self):
        cache.clear_recovery_records()
        self.addCleanup(cache.clear_recovery_records)

    def test_slow_normal_result_does_not_replace_newer_relay(self):
        fixture = relay.RelayIntegrationTests()
        inputs = fixture.inputs(recovery_slot=KEY[1])
        execute = nodes.MiniMaxH3PromptEnhancer.execute
        started, release = threading.Event(), threading.Event()

        def complete(**kwargs):
            kwargs["progress_callback"]("media_prepared")
            if kwargs.get("relay_config"):
                return fixture.draft()
            started.set()
            self.assertTrue(release.wait(10))
            return "slow normal"

        with patch.object(nodes, "enhance_prompt", side_effect=complete) as calls, ThreadPoolExecutor(1) as pool:
            old = pool.submit(execute, **inputs)
            try:
                self.assertTrue(started.wait(10))
                latest = execute(**inputs, relay_mode=nodes.RELAY)
            finally:
                release.set()
            self.assertEqual(old.result()[0], "slow normal")
            self.assertEqual(cache.recovery_status(*KEY).get("h3_output_mode"), "relay")
            restored = execute(**inputs, relay_mode=nodes.RELAY, recovery_action="restore_last")
            self.assertEqual(tuple(restored.result), tuple(latest.result))
            self.assertEqual(calls.call_count, 2)

    def test_stale_stream_and_error_callbacks_cannot_invalidate_new_result(self):
        for call, arg in (
            (cache.checkpoint_recovery_text, "unfinished"),
            (cache.mark_recovery_failed, RuntimeError()),
            (cache.mark_recovery_ambiguous, RuntimeError()),
            (cache.complete_recovery_record, ("x" * (cache.MAX_RECOVERY_TEXT_CHARS + 1),)),
        ):
            with self.subTest(callback=call.__name__), ThreadPoolExecutor(1) as pool:
                pool.submit(cache.begin_recovery_record, *KEY, "old").result()
                cache.begin_recovery_record(*KEY, "recent")
                cache.complete_recovery_record(*KEY, ("fresh",))
                pool.submit(call, *KEY, arg).result()
                self.assertEqual(cache.recovery_status(*KEY)["state"], "completed")
                self.assertEqual(cache.recover_outputs(*KEY, 1), ("fresh",))

    def test_eviction_does_not_resurrect_old_payload_or_displace_active_slot(self):
        other = (KEY[0], "t8-another-slot-16")
        with patch.object(cache, "MAX_RECOVERY_RECORDS", 1), ThreadPoolExecutor(1) as pool:
            pool.submit(cache.begin_recovery_record, *KEY, "old").result()
            cache.begin_recovery_record(*other, "new")
            cache.complete_recovery_record(*other, ("new",))
            self.assertFalse(pool.submit(cache.complete_recovery_record, *KEY, ("late",)).result())
            self.assertEqual(cache.recovery_status(*KEY)["state"], "missing")
            self.assertEqual(cache.recover_outputs(*other, 1), ("new",))
