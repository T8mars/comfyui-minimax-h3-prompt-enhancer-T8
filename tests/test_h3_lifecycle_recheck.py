"""H3 GGUF lifecycle: cancellation, cleanup failure and stale provider handles."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import comfy
from test_local_qwen import provider, python_runtime, runtime


class LifecycleChecks(unittest.TestCase):
    def test_cancel_before_uncontended_acquisition_does_not_load_or_lock(self):
        for impl in (runtime, python_runtime):
            manager = impl.LocalQwenManager()
            with self.subTest(module=impl.__name__), patch.object(manager, "acquire") as load, \
                    patch.object(impl, "_throw_if_interrupted", side_effect=InterruptedError):
                with self.assertRaises(InterruptedError):
                    manager.begin_run(model=Path("unused.gguf"), mmproj=None, context_size=8192,
                                      comfy_memory_policy=impl.LOCAL_RELEASE_COMFY_AUTO)
                load.assert_not_called()
                self.assertFalse(manager._run_lock.locked())

    def test_cancel_during_last_generation_does_not_publish_partial_text(self):
        for impl in (runtime, python_runtime):
            manager = impl.LocalQwenManager()
            loaded = Mock(is_running=True)
            loaded.chat.return_value = ("partial", {})
            setattr(manager, "_server" if impl is runtime else "_runtime", loaded)
            with self.subTest(module=impl.__name__), patch.object(
                    impl, "_throw_if_interrupted", side_effect=[None, InterruptedError]):
                with self.assertRaises(InterruptedError):
                    manager.complete(loaded)
                loaded.chat.assert_called_once()
                self.assertFalse(manager._inference_lock.locked())

    def test_low_memory_unload_failure_stops_cold_and_warm_runs(self):
        for impl in (runtime, python_runtime):
            for warm in (False, True):
                host = SimpleNamespace(get_free_memory=lambda: 300 * 1024**2,
                    unload_all_models=Mock(side_effect=RuntimeError("private backend details")),
                    soft_empty_cache=Mock(), throw_exception_if_processing_interrupted=lambda: None)
                manager = impl.LocalQwenManager()
                spec = impl.PythonRuntimeSpec(version="fixture")
                backend = Mock(is_running=True)
                discovery = (patch.object(impl, "available_runtime_specs", return_value=([spec], []))
                             if impl is runtime else patch.object(impl, "select_runtime_spec", return_value=spec))
                with self.subTest(module=impl.__name__, warm=warm), discovery, \
                        patch.object(comfy, "model_management", host, create=True), \
                        patch.dict(sys.modules, {"comfy.model_management": host}), \
                        patch.object(impl, "LlamaPythonRuntime", return_value=backend):
                    args = dict(model=Path("memory.gguf"), mmproj=None, context_size=8192)
                    if warm:
                        manager.begin_run(**args, comfy_memory_policy=impl.LOCAL_KEEP_COMFY_MODELS)
                        manager.end_run(impl.LOCAL_KEEP_WARM)
                    try:
                        with self.assertRaisesRegex(impl.LocalQwenRuntimeError, "ComfyUI") as error:
                            manager.begin_run(**args, comfy_memory_policy=impl.LOCAL_RELEASE_COMFY_AUTO)
                        self.assertNotIn("private backend", str(error.exception))
                        self.assertEqual(backend.start.call_count, int(warm))
                        self.assertFalse(manager._run_lock.locked())
                        if warm:
                            backend.stop.assert_called_once()
                    finally:
                        manager.release()

    def test_closed_before_start_cannot_reacquire_and_strand_lock(self):
        client = provider.LocalQwenProvider(provider.LocalQwenSettings(), vision=False)
        with patch.object(provider, "resolve_model_path", return_value=Path("unused.gguf")), \
                patch.object(provider, "LOCAL_QWEN_MANAGER") as manager:
            client.close()
            with self.assertRaisesRegex(provider.LocalQwenProviderError, "closed"):
                client.__enter__()
            manager.begin_run.assert_not_called()

    def test_closed_warm_provider_cannot_serve_a_later_request(self):
        client = provider.LocalQwenProvider(provider.LocalQwenSettings(), vision=False)
        with patch.object(provider, "resolve_model_path", return_value=Path("unused.gguf")), \
                patch.object(provider, "LOCAL_QWEN_MANAGER") as manager:
            manager.complete.return_value = ("result", {})
            with client:
                pass
            with self.assertRaisesRegex(provider.LocalQwenProviderError, "closed"):
                client.complete([{"role":"user", "content":"next"}], temperature=0.2, seed=2)
            client.close()
            manager.end_run.assert_called_once()
            manager.complete.assert_not_called()
