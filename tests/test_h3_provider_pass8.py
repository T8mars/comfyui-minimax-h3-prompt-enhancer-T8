"""Split files can change after the user selects a model and before execution."""
import struct
import unittest
from unittest.mock import Mock, patch

import test_local_qwen4 as fixture
from test_local_qwen import catalog, python_runtime, runtime


def part(path, index):
    fixture.write_gguf(path)
    data = bytearray(path.read_bytes())
    struct.pack_into("<Q", data, 16, struct.unpack_from("<Q", data, 16)[0] + 2)
    for key, value in ((b"split.no", index), (b"split.count", 2)):
        data += struct.pack("<Q", len(key)) + key + struct.pack("<IH", 2, value)
    path.write_bytes(data)


class SplitUpdateTests(unittest.TestCase):
    def setUp(self):
        fixture.Qwen4CatalogTests.setUp(self)
        self.addCleanup(setattr, catalog, "_CATALOG_CACHE", None)
        catalog._CATALOG_CACHE = None

    def pair(self, marker="of"):
        first, tail = [self.llm / f"demo-0000{i}-{marker}-00002.gguf" for i in (1, 2)]
        part(first, 0)
        part(tail, 1)
        catalog.scan_gguf_catalog(refresh=True)
        return first, tail

    def test_uppercase_split_separator_still_hides_secondary_part(self):
        first, tail = self.pair("OF")
        self.assertEqual(catalog.model_options(), [first.name])
        with self.assertRaises(catalog.GGUFMetadataError):
            catalog.resolve_gguf_path(tail.name, label="secondary")

    def test_mixed_case_split_separator_includes_tail_in_identity(self):
        first, tail = self.pair("Of")
        old = runtime.asset_identity(first)
        swap = self.base / "swap.tmp"
        part(swap, 1)
        swap.replace(tail)
        self.assertNotEqual(runtime.asset_identity(first), old)

    def test_cached_path_and_menu_do_not_keep_incomplete_split(self):
        first, tail = self.pair()
        tail.unlink()
        self.assertIsNone(catalog.model_info_for_path(first))
        self.assertNotIn(first.name, catalog.model_options())

    def test_disappearing_part_between_resolution_and_acquisition_blocks_start(self):
        first, tail = self.pair()
        selected = catalog.resolve_gguf_path(first.name, label="model")
        tail.unlink()
        for impl in (runtime, python_runtime):
            manager = impl.LocalQwenManager()
            spec = impl.PythonRuntimeSpec(version="fixture")
            discovery = (patch.object(impl, "available_runtime_specs", return_value=([spec], []))
                         if impl is runtime else patch.object(impl, "select_runtime_spec", return_value=spec))
            with self.subTest(module=impl.__name__), discovery, \
                    patch.object(impl, "_throw_if_interrupted"), \
                    patch.object(impl, "LlamaPythonRuntime", return_value=Mock(is_running=True)) as build:
                try:
                    with self.assertRaises(impl.LocalQwenRuntimeError):
                        manager.begin_run(model=selected, mmproj=None, context_size=8192,
                                          comfy_memory_policy=impl.LOCAL_KEEP_COMFY_MODELS)
                    build.assert_not_called()
                    self.assertFalse(manager._run_lock.locked())
                finally:
                    if manager._run_lock.locked():
                        manager.end_run(impl.LOCAL_KEEP_WARM, force=True)
                    else:
                        manager.release()
