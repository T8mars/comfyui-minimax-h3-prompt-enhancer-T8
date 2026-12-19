"""Offline H3 regressions for conflicting GGUF roles, hot installs and memory errors."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import comfy
import test_local_qwen4 as fixture
from test_local_qwen import catalog, python_runtime, runtime


class AssetRoles(unittest.TestCase):
    def setUp(self):
        fixture.Qwen4CatalogTests.setUp(self)
        self.addCleanup(setattr, catalog, "_CATALOG_CACHE", None)
        catalog._CATALOG_CACHE = None

    def test_saved_main_model_selection_now_pointing_to_projector_fails_early(self):
        model = self.llm / "active.gguf"
        fixture.write_gguf(model)
        catalog.scan_gguf_catalog(refresh=True)
        for impl in (runtime, python_runtime):
            self.assertEqual(impl.resolve_model_path(model.name, label="model"), model)
        fixture.write_gguf(model, projector=True)
        for impl in (runtime, python_runtime):
            with self.subTest(module=impl.__name__), self.assertRaisesRegex(impl.LocalQwenRuntimeError, "mmproj"):
                impl.resolve_model_path(model.name, label="model")

    def test_mmproj_filename_does_not_override_language_model_metadata(self):
        fixture.write_gguf(self.llm / fixture.AD)
        fixture.write_gguf(self.llm / fixture.AD_PROJ)
        catalog.scan_gguf_catalog(refresh=True)
        for selection in (catalog.AUTO_MMPROJ, fixture.AD_PROJ):
            with self.subTest(selection=selection), self.assertRaises(catalog.GGUFMetadataError):
                catalog.resolve_projector_path(selection, model_identifier=fixture.AD)
        self.assertIn(fixture.AD_PROJ, catalog.model_options())
        self.assertNotIn(fixture.AD_PROJ, catalog.projector_options())

    def test_explicit_projector_added_after_initial_scan_is_found(self):
        fixture.write_gguf(self.llm / fixture.AD)
        catalog.scan_gguf_catalog(refresh=True)
        target = self.vision / fixture.AD_PROJ
        fixture.write_gguf(target, projector=True)
        self.assertEqual(catalog.resolve_projector_path("clip_vision/" + fixture.AD_PROJ,
                         model_identifier=fixture.AD), target)

    def test_auto_prefers_new_source_sibling_over_stale_remote_copy(self):
        fixture.write_gguf(self.llm / fixture.AD)
        fixture.write_gguf(self.vision / fixture.AD_PROJ, projector=True)
        catalog.scan_gguf_catalog(refresh=True)
        sibling = self.llm / fixture.AD_PROJ
        fixture.write_gguf(sibling, projector=True)
        selected = catalog.resolve_projector_path(catalog.AUTO_MMPROJ, model_identifier=fixture.AD)
        self.assertEqual(selected, sibling)
        catalog.scan_gguf_catalog(refresh=True)
        self.assertEqual(catalog.resolve_projector_path(catalog.AUTO_MMPROJ, model_identifier=fixture.AD), selected)


class MemoryProbe(unittest.TestCase):
    def test_device_oom_during_memory_probe_prevents_second_load_and_cleans_up(self):
        class OutOfMemoryError(RuntimeError):
            pass

        for impl in (runtime, python_runtime):
            manager = impl.LocalQwenManager()
            backend = Mock(is_running=True)
            spec = impl.PythonRuntimeSpec(version="fixture")
            host = SimpleNamespace(get_free_memory=Mock(side_effect=OutOfMemoryError("CUDA out of memory")),
                                   throw_exception_if_processing_interrupted=lambda: None)
            discovery = (patch.object(impl, "available_runtime_specs", return_value=([spec], []))
                         if impl is runtime else patch.object(impl, "select_runtime_spec", return_value=spec))
            with self.subTest(module=impl.__name__), discovery, \
                    patch.object(comfy, "model_management", host, create=True), \
                    patch.dict(sys.modules, {"comfy.model_management": host}), \
                    patch.object(impl, "model_info_for_path", return_value=None), \
                    patch.object(impl, "LlamaPythonRuntime", return_value=backend):
                args = dict(model=Path("test.gguf"), mmproj=None, context_size=4096,
                            comfy_memory_policy=impl.LOCAL_RELEASE_COMFY_AUTO)
                try:
                    with self.assertRaises(impl.LocalQwenRuntimeError):
                        manager.begin_run(**args)
                    backend.start.assert_not_called()
                    self.assertFalse(manager._run_lock.locked())
                    host.get_free_memory.side_effect = RuntimeError("device probe unavailable")
                    manager.begin_run(**args)
                    manager.end_run(impl.LOCAL_KEEP_WARM)
                    host.get_free_memory.side_effect = OutOfMemoryError("CUDA out of memory")
                    with self.assertRaises(impl.LocalQwenRuntimeError):
                        manager.begin_run(**args)
                    backend.stop.assert_called_once()
                    self.assertFalse(manager._run_lock.locked())
                finally:
                    if manager._run_lock.locked():
                        manager.end_run(impl.LOCAL_KEEP_WARM, force=True)
                    else:
                        manager.release()
