"""GGUF rescan, cancelled reuse and cache identity; no process, GPU, or model load."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import test_local_qwen4 as fixture
from test_local_qwen import catalog, python_runtime, runtime


class CatalogBoundaries(unittest.TestCase):
    def setUp(self):
        fixture.Qwen4CatalogTests.setUp(self)
        self.addCleanup(setattr, catalog, "_CATALOG_CACHE", None)
        catalog._CATALOG_CACHE = None

    @staticmethod
    def status(impl):
        known = {impl.DEFAULT_MODEL_FILENAME: (5, "unused")}
        with patch.object(impl, "available_runtime_specs", return_value=([impl.PythonRuntimeSpec()], [])), \
                patch.object(impl, "KNOWN_MODEL_FILES", known), patch.object(impl, "DEFAULT_MMPROJ_SIZE", 4):
            return impl.runtime_status(refresh=True)

    def test_empty_legacy_and_direct_weights_are_not_ready_or_loadable(self):
        legacy = self.llm / "Qwen3.8"
        legacy.mkdir()
        (legacy / "empty.gguf").touch()
        (self.llm / "partial.gguf").touch()
        for impl in (runtime, python_runtime):
            with self.subTest(module=impl.__name__):
                self.assertFalse(self.status(impl)["text_ready"])
                for name in ("empty.gguf", "partial.gguf"):
                    with self.assertRaises(impl.LocalQwenRuntimeError):
                        impl.resolve_model_path(name, label="local model")

    def test_empty_legacy_placeholder_does_not_shadow_valid_copy(self):
        legacy = self.llm / "Qwen3.8"
        legacy.mkdir()
        (legacy / fixture.AD).touch()
        fixture.write_gguf(self.llm / fixture.AD)
        catalog.scan_gguf_catalog(refresh=True)
        for impl in (runtime, python_runtime):
            with self.subTest(module=impl.__name__):
                self.assertEqual(impl.resolve_model_path(fixture.AD, label="local model"), self.llm / fixture.AD)

    def test_projector_truncated_after_scan_must_not_reach_runtime(self):
        fixture.write_gguf(self.llm / fixture.AD)
        path = self.vision / fixture.AD_PROJ
        fixture.write_gguf(path, True)
        catalog.scan_gguf_catalog(refresh=True)
        path.write_bytes(b"")
        for selection in (catalog.AUTO_MMPROJ, "clip_vision/" + fixture.AD_PROJ):
            with self.subTest(selection=selection), self.assertRaises(catalog.GGUFMetadataError):
                catalog.resolve_projector_path(selection, model_identifier=fixture.AD)

    def test_duplicate_nested_pinned_names_do_not_abort_status(self):
        for sub, data in (("first", b"model"), ("second", b"shorter_copy")):
            folder = self.llm / sub
            folder.mkdir()
            (folder / runtime.DEFAULT_MODEL_FILENAME).write_bytes(data)
            (folder / runtime.DEFAULT_MMPROJ_FILENAME).write_bytes(b"proj")
        for impl in (runtime, python_runtime):
            with self.subTest(module=impl.__name__):
                result = self.status(impl)
                self.assertTrue(result["model_installed"])
                self.assertTrue(result["mmproj_installed"])
                self.assertEqual(result["model_count"], 2)
                with self.assertRaisesRegex(impl.LocalQwenRuntimeError, "ambiguous"):
                    impl.resolve_model_path(impl.DEFAULT_MODEL_FILENAME, label="model")

    def test_matching_name_does_not_inherit_another_copys_verification(self):
        (self.llm / runtime.DEFAULT_MODEL_FILENAME).write_bytes(b"model")
        (self.external / runtime.DEFAULT_MODEL_FILENAME).write_bytes(b"shorter_copy")
        for impl in (runtime, python_runtime):
            with self.subTest(module=impl.__name__):
                models = self.status(impl)["models"]
                flags = {m["size"]: m["verification_tier"] for m in models}
                self.assertEqual(flags[5], "project_tested_pinned_size_match")
                self.assertNotEqual(flags[12], "project_tested_pinned_size_match")

    def test_unrelated_pinned_projector_does_not_claim_qwen4_vision_ready(self):
        fixture.write_gguf(self.llm / fixture.AD)
        (self.vision / runtime.DEFAULT_MMPROJ_FILENAME).write_bytes(b"proj")
        for impl in (runtime, python_runtime):
            with self.subTest(module=impl.__name__):
                result = self.status(impl)
                self.assertTrue(result["text_ready"])
                self.assertTrue(result["mmproj_installed"])
                self.assertFalse(result["models"][0]["vision_capable"])
                self.assertFalse(result["vision_ready"])


class CacheBoundaries(unittest.TestCase):
    def test_cancelled_reentry_cannot_lose_expired_idle_unload(self):
        for impl in (runtime, python_runtime):
            manager = impl.LocalQwenManager()
            backend = Mock(is_running=True)
            storage = "_server" if impl is runtime else "_runtime"
            setattr(manager, storage, backend)
            with self.subTest(module=impl.__name__), patch.object(impl.threading, "Timer") as timer, \
                    patch.object(impl, "_throw_if_interrupted"):
                manager.finish(impl.LOCAL_IDLE_TTL)
                callback = timer.call_args.args[1]

                def cancel(**_):
                    callback()
                    backend.stop.assert_not_called()
                    raise InterruptedError

                with patch.object(manager, "acquire", side_effect=cancel), self.assertRaises(InterruptedError):
                    manager.begin_run(model=Path("fake.gguf"), mmproj=None, context_size=4096,
                                      comfy_memory_policy=impl.LOCAL_KEEP_COMFY_MODELS)
                self.assertFalse(manager._run_lock.locked())
                backend.stop.assert_called_once()
                self.assertIsNone(getattr(manager, storage))
                self.assertIsNone(manager._idle_timer)

    def test_same_timestamp_server_replacement_rechecks_reasoning_flag(self):
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(runtime, "_REASONING_SWITCH_CACHE", {}), \
                patch.object(runtime.subprocess, "run") as probe:
            exe = Path(folder) / "fixture"
            exe.write_bytes(b"old")
            spec = runtime.RuntimeSpec(executable=exe, library_dirs=(), backend="test")
            probe.return_value.stdout = b"old flags"
            self.assertFalse(runtime._supports_server_reasoning_switch(spec))
            stamp = exe.stat()
            swap = exe.with_suffix(".tmp")
            swap.write_bytes(b"new")
            os.utime(swap, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
            swap.replace(exe)
            probe.return_value.stdout = b"--reasoning [on|off|auto]"
            self.assertTrue(runtime._supports_server_reasoning_switch(spec))
            self.assertTrue(runtime._supports_server_reasoning_switch(spec))
            self.assertEqual(probe.call_count, 2)
