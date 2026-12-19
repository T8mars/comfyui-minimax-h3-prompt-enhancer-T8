"""Offline H3 GGUF resource and runtime-cache tests; no process or device starts."""
import io
import json
import subprocess
import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from test_local_qwen import python_runtime, runtime


class ReleaseChecks(unittest.TestCase):
    def test_cleanup_releases_vision_handler_even_when_model_close_raises(self):
        for impl in (runtime, python_runtime):
            llm, handler = Mock(), Mock()
            llm.close.side_effect = ValueError("already closed")
            backend = impl.LlamaPythonRuntime(model=Path("fixture.gguf"), mmproj=None,
                context_size=4096, spec=impl.PythonRuntimeSpec(), think_mode=False)
            backend.llm, backend.chat_handler = llm, handler
            with self.subTest(module=impl.__name__), patch.object(impl.gc, "collect") as collect:
                backend.stop()
                handler._exit_stack.close.assert_called_once()
                collect.assert_called_once()
                self.assertFalse(backend.is_running)
                backend.stop()
                llm.close.assert_called_once()
                handler._exit_stack.close.assert_called_once()

    def test_failed_idle_timer_releases_immediately_instead_of_leaving_resident(self):
        for impl in (runtime, python_runtime):
            manager = impl.LocalQwenManager()
            backend = Mock(is_running=True)
            attr = "_server" if impl is runtime else "_runtime"
            setattr(manager, attr, backend)
            manager._run_lock.acquire()
            with self.subTest(module=impl.__name__), patch.object(impl.threading, "Timer") as timer:
                timer.return_value.start.side_effect = RuntimeError("can't start new thread")
                manager.end_run(impl.LOCAL_IDLE_TTL)
                self.assertFalse(manager._run_lock.locked())
                self.assertIsNone(manager._idle_timer)
                self.assertIsNone(getattr(manager, attr))
                backend.stop.assert_called_once()

    def test_failed_termination_blocks_reload_until_process_has_exited(self):
        backend = object.__new__(runtime.LlamaServer)
        backend._stop_lock = threading.RLock()
        backend.log = io.BytesIO()
        process = backend.process = Mock()
        process.poll.return_value = None
        process.wait.side_effect = subprocess.TimeoutExpired("fixture", 1)
        manager = runtime.LocalQwenManager()
        manager._server = backend
        manager._run_lock.acquire()
        with self.assertRaises(runtime.LocalQwenRuntimeError):
            manager.end_run(runtime.LOCAL_UNLOAD_AFTER_RUN)
        self.assertFalse(manager._run_lock.locked())
        self.assertIs(manager._server, backend)
        self.assertIsNone(manager._key)
        process.kill.assert_called_once()
        with patch.object(runtime, "model_info_for_path", return_value=None), \
                patch.object(runtime, "available_runtime_specs", return_value=([runtime.PythonRuntimeSpec()], [])), \
                patch.object(runtime, "LlamaPythonRuntime") as build:
            args = dict(model=Path("fixture.gguf"), mmproj=None, context_size=4096,
                        comfy_memory_policy=runtime.LOCAL_KEEP_COMFY_MODELS)
            with self.assertRaises(runtime.LocalQwenRuntimeError):
                manager.begin_run(**args)
            self.assertFalse(manager._run_lock.locked())
            build.assert_not_called()
            process.poll.return_value = 0
            manager.begin_run(**args)
            manager.end_run(runtime.LOCAL_UNLOAD_AFTER_RUN)
            build.assert_called_once()


class ServerCacheChecks(unittest.TestCase):
    def test_numeric_zero_gpu_layers_is_not_auto(self):
        with tempfile.TemporaryDirectory() as directory:
            fake = Path(directory) / "fake-server"
            fake.touch()
            config = fake.with_suffix(".json")
            config.write_text(json.dumps({"schema_version": 1, "executable": str(fake),
                                         "runtime_options": {"n_gpu_layers": 0}}), encoding="utf-8")
            with patch.object(runtime, "RUNTIME_CONFIG_PATH", config):
                self.assertEqual(runtime.load_runtime_spec().n_gpu_layers, "0")

    def exercise(self, change):
        manager = runtime.LocalQwenManager()
        spec = runtime.RuntimeSpec(executable=Path("server"), library_dirs=(), backend="fixture")
        specs = [spec]
        first, second = Mock(is_running=True), Mock(is_running=True)
        self.addCleanup(manager.release)
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(runtime, "available_runtime_specs", return_value=(specs, [])), \
                patch.object(runtime, "model_info_for_path", return_value=None), \
                patch.object(runtime, "LlamaServer", side_effect=[first, second]) as create:
            model = Path(directory) / "fixture.gguf"
            model.write_bytes(b"initial")
            if change == "during_load":
                first.start.side_effect = lambda: model.write_bytes(b"new file")
            args = dict(model=model, mmproj=None, context_size=4096,
                        comfy_memory_policy=runtime.LOCAL_KEEP_COMFY_MODELS)
            self.assertIs(manager.begin_run(**args), first)
            manager.end_run(runtime.LOCAL_KEEP_WARM)
            if change == "settings":
                specs[0] = replace(spec, n_gpu_layers="0", fit_target_mib=3072)
            selected = manager.begin_run(**args)
            manager.end_run(runtime.LOCAL_KEEP_WARM)
            self.assertIs(selected, second)
            first.stop.assert_called_once()
            self.assertIs(manager.begin_run(**args), second)
            manager.end_run(runtime.LOCAL_UNLOAD_AFTER_RUN)
            self.assertEqual(create.call_count, 2)

    def test_gpu_settings_change_invalidates_warm_server(self):
        self.exercise("settings")

    def test_replacement_during_load_cannot_relabel_old_weights(self):
        self.exercise("during_load")
