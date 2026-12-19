"""Synthetic GGUF split headers, never actual weights or device access."""
import os
import struct
import unittest
from unittest.mock import Mock, patch

import test_local_qwen4 as fixture
from test_local_qwen import catalog, python_runtime, runtime


def write_shard(path, index, count=2):
    fixture.write_gguf(path)
    data = bytearray(path.read_bytes())
    struct.pack_into("<Q", data, 16, struct.unpack_from("<Q", data, 16)[0] + 2)
    for key, value in ((b"split.no", index), (b"split.count", count)):
        data += struct.pack("<Q", len(key)) + key + struct.pack("<IH", 2, value)
    path.write_bytes(data)


class SplitAssets(unittest.TestCase):
    def setUp(self):
        fixture.Qwen4CatalogTests.setUp(self)
        self.addCleanup(setattr, catalog, "_CATALOG_CACHE", None)
        catalog._CATALOG_CACHE = None
        self.first = self.llm / "Qwen4-00001-of-00002.gguf"
        self.tail = self.llm / "Qwen4-00002-of-00002.gguf"
        write_shard(self.first, 0)
        write_shard(self.tail, 1)

    def test_one_entry_per_split_and_no_filename_only_filtering(self):
        ordinary = self.llm / "Demo-00002-of-00003.gguf"
        fixture.write_gguf(ordinary)
        fixture.write_gguf(self.llm / "plain.gguf")
        with patch.object(catalog, "_metadata_values", wraps=catalog._metadata_values) as read:
            catalog.scan_gguf_catalog(refresh=True)
            catalog.scan_gguf_catalog(refresh=True)
            self.assertEqual(set(catalog.model_options()), {self.first.name, ordinary.name, "plain.gguf"})
            self.assertEqual(read.call_count, 4, "repeat scan should reuse all four metadata reads")

    def test_secondary_part_cannot_be_selected_via_legacy_shortcut(self):
        legacy = self.llm / "Qwen3.8" / self.tail.name
        write_shard(legacy, 1)
        for impl in (runtime, python_runtime):
            with self.subTest(impl=impl.__name__):
                self.assertEqual(impl.resolve_model_path(self.first.name, label="model"), self.first)
                with self.assertRaises(impl.LocalQwenRuntimeError):
                    impl.resolve_model_path(self.tail.name, label="model")

    def test_missing_or_misnumbered_tail_cannot_use_cached_first_part(self):
        catalog.scan_gguf_catalog(refresh=True)
        self.tail.unlink()
        for index in (None, 0):
            if index is not None:
                write_shard(self.tail, index)
            for impl in (runtime, python_runtime):
                with self.subTest(impl=impl.__name__, index=index), self.assertRaises(impl.LocalQwenRuntimeError):
                    impl.resolve_model_path(self.first.name, label="model")
            catalog.scan_gguf_catalog(refresh=True)
            self.assertNotIn(self.first.name, catalog.model_options())

    def test_replacing_only_tail_invalidates_warm_model(self):
        for impl in (runtime, python_runtime):
            spec = impl.PythonRuntimeSpec(version="test")
            discovery = (patch.object(impl, "available_runtime_specs", return_value=([spec], []))
                         if impl is runtime else patch.object(impl, "select_runtime_spec", return_value=spec))
            manager = impl.LocalQwenManager()
            self.addCleanup(manager.release)
            old, new = Mock(is_running=True), Mock(is_running=True)
            args = dict(model=self.first, mmproj=None, context_size=4096,
                        comfy_memory_policy=impl.LOCAL_KEEP_COMFY_MODELS)
            with self.subTest(impl=impl.__name__), discovery, \
                    patch.object(impl, "_throw_if_interrupted"), \
                    patch.object(impl, "LlamaPythonRuntime", side_effect=[old, new]):
                self.assertIs(manager.begin_run(**args), old)
                manager.end_run(impl.LOCAL_KEEP_WARM)
                stamp = self.tail.stat()
                swap = self.base / "replacement.tmp"
                write_shard(swap, 1)
                os.utime(swap, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
                swap.replace(self.tail)
                chosen = manager.begin_run(**args)
                manager.end_run(impl.LOCAL_KEEP_WARM)
                self.assertIs(chosen, new)
                old.stop.assert_called_once()
                self.assertIs(manager.begin_run(**args), new)
                manager.end_run(impl.LOCAL_UNLOAD_AFTER_RUN)
                new.stop.assert_called_once()
