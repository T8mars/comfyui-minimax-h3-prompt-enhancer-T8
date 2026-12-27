"""In-process GGUF placement. No CUDA, model downloads or external services."""
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from test_local_qwen import catalog, python_runtime, runtime

memory = sys.modules[python_runtime.placement_options.__module__]
MIB = 1024**2
MODEL = Path("model.gguf")
PROJ = Path("mmproj.gguf")


def info(arch="qwen35"):
    return catalog.GGUFModelInfo(
        str(MODEL), str(MODEL), MODEL.name, 16031 * MIB,
        architecture=arch, block_count=40 if arch == "qwen4exp" else 65,
        kv_bytes_per_token=20480 if arch == "qwen4exp" else 69632,
        has_chat_template=True,
    )


class LocalPlacementTests(unittest.TestCase):
    def plan(self, *, arch="qwen35", free=15235, size=16031, vision=True, context=32768,
             parameters=("use_mmap", "n_cpu_moe")):
        sizes = {MODEL: size * MIB, PROJ: 884 * MIB}
        with patch.object(memory, "_free_vram", return_value=None if free is None else free * MIB), \
                patch.object(memory, "_size", side_effect=sizes.__getitem__):
            return memory.placement_options(MODEL, info(arch), PROJ if vision else None, context, parameters)

    def test_restricted_affinity_caps_only_declared_pools_on_all_placement_paths(self):
        names = ("n_threads", "n_threads_batch")
        with patch.object(memory.os, "cpu_count", return_value=28), \
                patch.object(memory, "_allowed_cpu_count", return_value=10):
            self.assertEqual(self.plan(parameters=names, free=None),
                             {"n_threads": 5, "n_threads_batch": 10})
            small = SimpleNamespace(architecture="qwen35", block_count=32)
            self.assertEqual(memory.placement_options(MODEL, small, None, 32768, names[:1]),
                             {"n_threads": 5})
            self.assertEqual(self.plan(parameters=names[1:], free=24000), {"n_threads_batch": 10})
            self.assertEqual(self.plan(parameters=(), free=None), {})
            for arch in ("qwen35", "qwen4exp"):
                original = self.plan(arch=arch)
                limited = self.plan(arch=arch, parameters=names + ("use_mmap", "n_cpu_moe"))
                self.assertEqual(limited, dict(original, n_threads=5, n_threads_batch=10))

    def test_affinity_fallback_and_single_cpu(self):
        params = ("n_threads", "n_threads_batch")
        with patch.object(memory.os, "cpu_count", return_value=8):
            for allowed in (None, 0, -1, 8, 16):
                with self.subTest(allowed=allowed), patch.object(memory, "_allowed_cpu_count", return_value=allowed):
                    self.assertEqual(self.plan(parameters=params, free=None), {})
            with patch.object(memory, "_allowed_cpu_count", return_value=1):
                self.assertEqual(self.plan(parameters=params, free=None), {"n_threads": 1, "n_threads_batch": 1})
            with patch.object(memory.os, "sched_getaffinity", side_effect=PermissionError(), create=True):
                self.assertEqual(self.plan(parameters=params, free=None), {})
            with patch.object(memory.os, "sched_getaffinity", return_value={0, 2, 4, 6}, create=True):
                self.assertEqual(self.plan(parameters=params, free=None), {"n_threads": 2, "n_threads_batch": 4})

    def test_budget_scales_with_memory_context_and_projector(self):
        dense = self.plan()
        self.assertTrue(dense["use_mmap"])
        self.assertNotIn("n_cpu_moe", dense)
        layers = dense["n_gpu_layers"]
        self.assertTrue(0 < layers < 43)
        self.assertGreater(self.plan(vision=False)["n_gpu_layers"], layers)
        self.assertGreater(self.plan(context=16384)["n_gpu_layers"], layers)
        self.assertLess(self.plan(context=65536)["n_gpu_layers"], layers)
        self.assertLess(self.plan(free=11264)["n_gpu_layers"], layers)
        self.assertEqual(self.plan(free=0)["n_gpu_layers"], 0)

    def test_legacy_and_low_memory_moe_use_plain_layer_split(self):
        for params in (self.plan(arch="qwen4exp", size=34340, parameters=()),
                       self.plan(arch="qwen4exp", size=34340, free=8192)):
            self.assertTrue(0 < params["n_gpu_layers"] < 40)
            self.assertNotIn("n_cpu_moe", params)

    def test_small_model_larger_card_and_no_probe_keep_defaults(self):
        self.assertEqual(self.plan(size=7400), {})
        self.assertEqual(self.plan(free=24000), {})
        self.assertEqual(self.plan(free=None), {})
        self.assertEqual(memory.placement_options(MODEL, None, None, 32768, {}), {})

    def test_shallow_qwen35_stays_on_native_path_even_with_other_apps_open(self):
        entry = catalog.GGUFModelInfo(
            str(MODEL), str(MODEL), MODEL.name, 9350 * MIB,
            architecture="qwen35", block_count=33, kv_bytes_per_token=36864,
        )
        with patch.object(memory, "_free_vram", return_value=10540 * MIB), \
                patch.object(memory, "_size", return_value=9350 * MIB):
            self.assertEqual(memory.placement_options(MODEL, entry, PROJ, 32768, {}), {})

    def test_35b_prefers_expert_offload_with_10_gib_available(self):
        plan = self.plan(arch="qwen4exp", size=34340, free=10560)
        self.assertTrue(0 < plan["n_cpu_moe"] < 40)

    def test_does_not_initialize_cuda_or_count_the_cpu_memory_pool(self):
        cuda = SimpleNamespace(is_initialized=lambda: False, mem_get_info=lambda _: self.fail())
        with patch.dict(sys.modules, {"torch": SimpleNamespace(cuda=cuda)}):
            self.assertIsNone(memory._free_vram())
            cuda.is_initialized = lambda: True
            cuda.mem_get_info = lambda index: (1234, 5678)
            self.assertEqual(memory._free_vram(), 1234)
            cuda.device_memory_used = lambda index: 5000
            self.assertEqual(memory._free_vram(), 678)
            cuda.device_memory_used = lambda index: (_ for _ in ()).throw(RuntimeError("no NVML"))
            self.assertEqual(memory._free_vram(), 1234)
            cuda.mem_get_info = lambda index: (9999, 0)
            self.assertIsNone(memory._free_vram())

    def test_shard_sizes_are_summed(self):
        parts = [SimpleNamespace(stat=lambda: SimpleNamespace(st_size=10)) for _ in range(3)]
        with patch.object(memory, "gguf_parts", return_value=parts):
            self.assertEqual(memory._size(MODEL), 30)

    def test_layer_metadata_is_private_and_counts_full_attention_only(self):
        def string(s):
            return struct.pack("<Q", len(s)) + s.encode("ascii")
        fields = {"block_count": 65, "full_attention_interval": 4,
                  "attention.head_count_kv": 4, "attention.key_length": 256}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "renamed.gguf"
            path.write_bytes(
                struct.pack("<4sIQQ", b"GGUF", 3, 0, 1 + len(fields))
                + string("general.architecture") + struct.pack("<I", 8) + string("qwen35")
                + b"".join(string("qwen35." + k) + struct.pack("<II", 4, v)
                           for k, v in fields.items())
            )
            entry = catalog._file_info(path, path.name)
            self.assertEqual(entry.block_count, 65)
            self.assertEqual(entry.kv_bytes_per_token, 17 * 4 * (256 + 256) * 2)
            self.assertNotIn("block_count", entry.as_public_dict())
            self.assertNotIn("kv_bytes_per_token", entry.as_public_dict())

    def test_both_python_loaders_apply_plan_without_clipping_context(self):
        captured = {}

        class FakeLlama:
            def __init__(self, model_path, mmproj_path=None, n_gpu_layers=-1, load_mode=-1,
                         n_cpu_moe=0, **kwargs):
                captured.update(layers=n_gpu_layers, experts=n_cpu_moe, mode=load_mode, **kwargs)
                self.chat_handler = SimpleNamespace(extra_template_arguments={})

            def close(self):
                pass

        wheel = SimpleNamespace(Llama=FakeLlama, __version__="0.4.10+cu130",
                                llama_load_mode=SimpleNamespace(LLAMA_LOAD_MODE_MMAP=1))
        for impl in (python_runtime, runtime):
            for arch, weight_mib in (("qwen35", 16031), ("qwen4exp", 34340)):
                with self.subTest(impl=impl.__name__, arch=arch), \
                        patch.dict(sys.modules, {"llama_cpp": wheel}), \
                        patch.object(impl, "model_info_for_path", return_value=info(arch)), \
                        patch.object(memory, "_free_vram", return_value=15235 * MIB), \
                        patch.object(memory, "_size", return_value=weight_mib * MIB):
                    captured.clear()
                    obj = impl.LlamaPythonRuntime(model=MODEL, mmproj=None, context_size=32768,
                        spec=impl.PythonRuntimeSpec(), think_mode=False)
                    try:
                        obj.start()
                        self.assertEqual(captured["mode"], 1)
                        self.assertEqual(captured["n_ctx"], 32768)
                        if arch == "qwen4exp":
                            self.assertTrue(0 < captured["experts"] < 40)
                        else:
                            self.assertTrue(0 < captured["layers"] < 43)
                            self.assertEqual(captured["experts"], 0)
                    finally:
                        obj.stop()
