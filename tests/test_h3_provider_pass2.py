"""H3 folder refresh and cancellation at load boundaries. No weights or GPU."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import test_local_qwen4 as fixture
from test_local_qwen import python_runtime, runtime


catalog = fixture.catalog
write_gguf = fixture.write_gguf


class CatalogPassTwo(unittest.TestCase):
    setUp = fixture.Qwen4CatalogTests.setUp

    @unittest.skipUnless(os.path.normcase("A") == "a", "case-sensitive host")
    def test_windows_case_collision_keeps_each_selection_distinct(self):
        for relative, root, name in (
            ("same.gguf", self.llm, "first"), ("Same.GGUF", self.external, "second"),
            ("sub/a.gguf", self.llm, "third"), ("Sub/A.gguf", self.external, "fourth"),
        ):
            write_gguf(root / relative, name=name)
        entries = catalog.scan_gguf_catalog(refresh=True)
        self.assertEqual(len(entries), 4)
        for entry in entries:
            with self.subTest(key=entry.identifier):
                self.assertEqual(catalog.model_info_for(entry.identifier).name, entry.name)

    def test_removed_model_root_cannot_serve_cached_alias(self):
        write_gguf(self.llm / fixture.AD)
        write_gguf(self.external / fixture.AD)
        entries = catalog.scan_gguf_catalog(refresh=True)
        key = next(e.identifier for e in entries if Path(e.path) == self.external / fixture.AD)
        self.assertTrue(key.startswith("@roots/"))
        sys.modules["folder_paths"].get_folder_paths("LLM").remove(str(self.external))
        with self.assertRaisesRegex(catalog.GGUFMetadataError, "Missing"):
            catalog.resolve_gguf_path(key, label="model")

    def test_removed_vision_root_cannot_serve_auto(self):
        other = self.base / "other_vision"
        vision = sys.modules["folder_paths"].get_folder_paths("clip_vision")
        vision.append(str(other))
        write_gguf(self.llm / fixture.AD)
        write_gguf(other / fixture.AD_PROJ, True)
        catalog.scan_gguf_catalog(refresh=True)
        vision.remove(str(other))
        with self.assertRaisesRegex(catalog.GGUFMetadataError, "No matching"):
            catalog.resolve_projector_path(catalog.AUTO_MMPROJ, model_identifier=fixture.AD)

    def test_root_priority_change_invalidates_ttl_but_unchanged_roots_reuse_it(self):
        write_gguf(self.llm / fixture.AD)
        write_gguf(self.external / fixture.AD)
        entries = catalog.scan_gguf_catalog(refresh=True)
        self.assertIs(catalog.scan_gguf_catalog(), entries)
        sys.modules["folder_paths"].get_folder_paths("LLM").reverse()
        current = catalog.scan_gguf_catalog()
        for entry in current:
            self.assertEqual(Path(entry.path), catalog.resolve_gguf_path(entry.identifier, label="model"))

    def test_refresh_reads_atomic_config_swap_with_preserved_size_and_time(self):
        config = self.base / "extra_model_paths.yaml"
        config.write_text("store:\n  LLM: folder1\n", encoding="utf-8")
        stamp = config.stat()
        write_gguf(self.base / "folder1" / "first.gguf")
        write_gguf(self.base / "folder2" / "second.gguf")
        with patch.object(catalog, "_extra_path_configs", return_value=[config]):
            self.assertEqual(catalog.scan_gguf_catalog(refresh=True)[0].identifier, "first.gguf")
            swap = self.base / "replacement.tmp"
            swap.write_text("store:\n  LLM: folder2\n", encoding="utf-8")
            os.utime(swap, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
            swap.replace(config)
            self.assertEqual(catalog.scan_gguf_catalog(refresh=True)[0].identifier, "second.gguf")


class LoadCancellationPassTwo(unittest.TestCase):
    def test_cold_checks_do_not_initialize_an_absent_comfy_device_manager(self):
        import builtins
        original = builtins.__import__

        def no_device_import(name, *args, **kwargs):
            if name in {"comfy", "comfy.model_management"}:
                raise AssertionError("polling tried to initialize a new device manager")
            return original(name, *args, **kwargs)

        for impl in (runtime, python_runtime):
            for probe in ("interrupt", "memory"):
                with self.subTest(module=impl.__name__, probe=probe), patch.dict(sys.modules):
                    sys.modules.pop("comfy.model_management", None)
                    with patch.object(builtins, "__import__", side_effect=no_device_import):
                        if probe == "interrupt":
                            impl._throw_if_interrupted()
                        else:
                            impl._release_comfy_models_if_needed(impl.LOCAL_RELEASE_COMFY_AUTO)

    def exercise(self, impl, phase):
        manager = impl.LocalQwenManager()
        backend = Mock(is_running=True)
        spec = impl.PythonRuntimeSpec(version="fixture")
        specs = [spec, impl.PythonRuntimeSpec(version="fallback")]
        discovery = (patch.object(impl, "available_runtime_specs", return_value=(specs, []))
                     if impl is runtime else patch.object(impl, "select_runtime_spec", return_value=spec))
        cancelled = False

        def cancel():
            nonlocal cancelled
            cancelled = True

        def check():
            if cancelled:
                raise InterruptedError("cancelled")

        def start():
            if phase == "starting":
                cancel()
            elif phase == "fallback":
                cancel()
                raise impl.LocalQwenRuntimeError("failed first attempt")

        args = dict(model=Path("unused.gguf"), mmproj=None, context_size=8192,
                    comfy_memory_policy=impl.LOCAL_RELEASE_COMFY_AUTO)
        backend.start.side_effect = start
        with discovery, patch.object(impl, "model_info_for_path", return_value=None, create=True), \
                patch.object(impl, "LlamaPythonRuntime", return_value=backend), \
                patch.object(impl, "_release_comfy_models_if_needed") as release, \
                patch.object(impl, "_throw_if_interrupted", side_effect=check):
            try:
                if phase == "warm":
                    manager.begin_run(**args)
                    manager.end_run(impl.LOCAL_KEEP_WARM)
                if phase in ("unload", "warm"):
                    release.side_effect = lambda *_: cancel()
                with self.assertRaises(InterruptedError):
                    manager.begin_run(**args)
                self.assertFalse(manager._run_lock.locked())
                self.assertEqual(backend.start.call_count, int(phase != "unload"))
                self.assertEqual(backend.stop.call_count, int(phase != "unload"))
                cancelled = False
                release.side_effect = None
                backend.start.side_effect = None
                self.assertIs(manager.begin_run(**args), backend)
                manager.end_run(impl.LOCAL_KEEP_WARM, force=True)
                self.assertFalse(manager._run_lock.locked())
            finally:
                if manager._run_lock.locked():
                    manager.end_run(impl.LOCAL_KEEP_WARM, force=True)
                else:
                    manager.release()

    def test_cancellation_during_memory_release_does_not_start_or_reuse_backend(self):
        for impl in (runtime, python_runtime):
            for phase in ("unload", "warm"):
                with self.subTest(module=impl.__name__, phase=phase):
                    self.exercise(impl, phase)

    def test_cancellation_during_native_load_stops_backend_and_allows_retry(self):
        for impl in (runtime, python_runtime):
            with self.subTest(module=impl.__name__):
                self.exercise(impl, "starting")

    def test_cancellation_during_failed_load_prevents_fallback(self):
        self.exercise(runtime, "fallback")
