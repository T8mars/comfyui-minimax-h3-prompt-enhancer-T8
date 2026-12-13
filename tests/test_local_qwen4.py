"""No weights or downloads: folder, pair and native-template regressions."""
import importlib.util
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import local_qwen4_support as support


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


catalog = load("qwen4_catalog_test", "local_gguf_catalog.py")
OPEN = "Qwen4-35B-A3B-Uncensored-Q4_K_M.gguf"
AD = "Qwen4-35B-A3B-Uncensored-AD-Q4_K_M.gguf"
OPEN_PROJ = "mmproj-Qwen4-35B-A3B-Uncensored-BF16.gguf"
AD_PROJ = "mmproj-Qwen4-35B-A3B-BF16.gguf"


def write_gguf(path, projector=False, *, dim=2048, name="Qwen4-35B-A3B-Uncensored"):
    def string(value):
        data = value.encode("utf-8")
        return struct.pack("<Q", len(data)) + data
    metadata = {"general.architecture": "clip" if projector else "qwen4exp", "general.name": name}
    if projector:
        metadata.update({"general.type": "mmproj", "clip.projector_type": "qwen3vl_merger",
                         "clip.vision.projection_dim": dim})
    else:
        metadata.update({"qwen4exp.embedding_length": dim, "tokenizer.chat_template": "{{ messages }}"})
    data = b"GGUF" + struct.pack("<IQQ", 3, 0, len(metadata))
    for key, value in metadata.items():
        data += string(key)
        data += struct.pack("<IQ", 10, value) if isinstance(value, int) else struct.pack("<I", 8) + string(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


class Qwen4CatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.llm, self.vision = self.base / "LLM", self.base / "clip_vision"
        self.external = self.base / "external"
        for root in (self.llm, self.vision, self.external):
            root.mkdir()
        folders = {"LLM": ([str(self.llm), str(self.external)], {".gguf"}),
                   "clip_vision": ([str(self.vision)], {".safetensors"})}
        fake = SimpleNamespace(models_dir=str(self.base), folder_names_and_paths=folders,
                               get_folder_paths=lambda key: folders[key][0])
        self.patch = patch.dict(sys.modules, {"folder_paths": fake})
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.addCleanup(setattr, catalog, "_CATALOG_CACHE", None)
        catalog._CATALOG_CACHE = None

    def populate(self, destination):
        write_gguf(self.llm / OPEN)
        write_gguf(self.llm / AD)
        write_gguf(destination / OPEN_PROJ, True)
        write_gguf(destination / AD_PROJ, True, name="Qwen4-35B-A3B")
        catalog.scan_gguf_catalog(refresh=True)

    def test_original_llm_and_separate_vision_directory_fixed_pairs(self):
        self.populate(self.vision)
        for model, projector in ((OPEN, OPEN_PROJ), (AD, AD_PROJ)):
            self.assertEqual(catalog.resolve_projector_path(catalog.AUTO_MMPROJ, model_identifier=model), self.vision / projector)
        options = catalog.projector_options()
        self.assertIn("clip_vision/" + AD_PROJ, options)
        self.assertEqual(catalog.resolve_gguf_path("clip_vision/" + AD_PROJ, label="projector"), self.vision / AD_PROJ)

    def test_original_llm_same_directory_remains_supported(self):
        self.populate(self.llm)
        self.assertEqual(catalog.recommended_projector(AD).path, str(self.llm / AD_PROJ))

    def test_registered_external_folders_and_original_vision_folder(self):
        write_gguf(self.external / OPEN)
        write_gguf(self.vision / OPEN_PROJ, True)
        catalog.scan_gguf_catalog(refresh=True)
        self.assertIn(OPEN, catalog.model_options())
        self.assertEqual(catalog.resolve_gguf_path(OPEN, label="model"), self.external / OPEN)
        self.assertEqual(catalog.recommended_projector(OPEN).path, str(self.vision / OPEN_PROJ))

    def test_recover_overwritten_llm_and_vision_without_replaying_global_config(self):
        folders = sys.modules["folder_paths"]
        folders.__file__ = str(self.base / "folder_paths.py")
        folders.folder_names_and_paths["LLM"] = ([str(self.llm)], [".gguf"])
        del folders.folder_names_and_paths["clip_vision"]
        (self.base / "extra_model_paths.yaml").write_text(
            "store:\n  base_path: external\n  LLM: |\n    first\n    second\n"
            "  clip_vision: vision\n  checkpoints: unrelated\n", encoding="utf-8")
        write_gguf(self.external / "second" / AD)
        write_gguf(self.external / "first" / OPEN)
        write_gguf(self.external / "vision" / AD_PROJ, True, name="Qwen4-35B-A3B")
        write_gguf(self.external / "unrelated" / "ignored.gguf")
        with patch.object(catalog, "_extra_path_configs", return_value=[self.base / "extra_model_paths.yaml"]):
            catalog.scan_gguf_catalog(refresh=True)
            self.assertEqual(set(catalog.model_options()), {OPEN, AD})
            self.assertEqual(catalog.resolve_gguf_path(AD, label="model"), self.external / "second" / AD)
            self.assertEqual(catalog.resolve_projector_path(catalog.AUTO_MMPROJ, model_identifier=AD),
                             self.external / "vision" / AD_PROJ)
        self.assertEqual(folders.get_folder_paths("LLM"), [str(self.llm)])
        self.assertNotIn("clip_vision", folders.folder_names_and_paths)

    def test_llm_registration_does_not_widen_other_categories(self):
        folders = sys.modules["folder_paths"]
        shared = {".safetensors"}
        folders.folder_names_and_paths["LLM"] = ([str(self.external)], shared)
        folders.folder_names_and_paths["clip_vision"] = ([str(self.vision)], shared)
        self.assertEqual(catalog._registered_model_roots(), (self.external, self.llm))
        self.assertIn(".gguf", folders.folder_names_and_paths["LLM"][1])
        self.assertEqual(shared, {".safetensors"})

    def test_startup_yaml_files_default_priority_dedup_and_refresh(self):
        folders = sys.modules["folder_paths"]
        folders.__file__ = str(self.base / "folder_paths.py")
        default = self.base / "extra_model_paths.yaml"
        default.write_text("broken: [", encoding="utf-8")
        config = self.base / "nested" / "custom.yaml"
        config.parent.mkdir()
        config.write_text("one:\n  is_default: true\n  LLM: |\n    preferred\n    ../LLM\n", encoding="utf-8")
        cli = SimpleNamespace(args=SimpleNamespace(extra_model_paths_config=[[str(config)]]))
        with patch.dict(sys.modules, {"comfy.cli_args": cli}):
            self.assertEqual(catalog._extra_path_configs(folders), [default, config])
            self.assertEqual(catalog._registered_model_roots(),
                             (config.parent / "preferred", self.llm, self.external))
            config.write_text("two:\n  LLM: backup\n", encoding="utf-8")
            self.assertEqual(catalog._registered_model_roots(),
                             (self.llm, self.external, config.parent / "backup"))

    def test_missing_source_pair_never_falls_back_to_other_distribution(self):
        self.populate(self.vision)
        (self.vision / AD_PROJ).unlink()
        catalog.scan_gguf_catalog(refresh=True)
        self.assertIsNone(catalog.recommended_projector(AD))
        with self.assertRaisesRegex(catalog.GGUFMetadataError, "Missing or ambiguous"):
            catalog.resolve_projector_path(catalog.AUTO_MMPROJ, model_identifier=AD)

    def test_renamed_model_with_shared_metadata_does_not_guess_a_source(self):
        self.populate(self.vision)
        write_gguf(self.llm / "renamed.gguf")
        catalog.scan_gguf_catalog(refresh=True)
        self.assertIsNone(catalog.recommended_projector("renamed.gguf"))

    def test_explicit_other_distribution_pair_rejected(self):
        self.populate(self.vision)
        with self.assertRaisesRegex(catalog.GGUFMetadataError, "other distribution"):
            catalog.resolve_projector_path("clip_vision/" + OPEN_PROJ, model_identifier=AD)

    def test_embedding_projection_conflict_rejected(self):
        self.populate(self.vision)
        write_gguf(self.vision / AD_PROJ, True, dim=4096)
        catalog.scan_gguf_catalog(refresh=True)
        self.assertIsNone(catalog.recommended_projector(AD))
        with self.assertRaisesRegex(catalog.GGUFMetadataError, "dimension"):
            catalog.resolve_projector_path("clip_vision/" + AD_PROJ, model_identifier=AD)

    def test_same_name_external_asset_is_not_hidden(self):
        write_gguf(self.llm / OPEN)
        write_gguf(self.external / OPEN)
        items = catalog.scan_gguf_catalog(refresh=True)
        self.assertEqual(len(items), 2)
        self.assertEqual(len({item.identifier for item in items}), 2)
        for item in items:
            self.assertEqual(catalog.resolve_gguf_path(item.identifier, label="model"), Path(item.path))

    def test_vision_folder_does_not_offer_language_or_non_gguf_models(self):
        write_gguf(self.vision / "language.gguf")
        (self.vision / "vision.safetensors").write_text("not gguf")
        self.assertEqual(catalog.scan_gguf_catalog(refresh=True), ())

    def test_virtual_paths_reject_traversal_and_absolute_paths(self):
        for value in ("clip_vision/../../x.gguf", "@roots/../x.gguf", str(self.llm / OPEN)):
            with self.subTest(value=value), self.assertRaises(catalog.GGUFMetadataError):
                catalog.resolve_gguf_path(value, label="model")


class Qwen4NativeContractTests(unittest.TestCase):
    def test_reasoning_boundary_token_is_visible_without_unhiding_other_tokens(self):
        class Tokenizer:
            def tokenize(self, value, **kwargs):
                return [99]
            def detokenize(self, tokens, prev_tokens=None, special=False):
                return b"".join({1: b"thought", 2: b"final", 99: b"</think>" if special else b""}.get(t, b"") for t in tokens)
        tokenizer = support._ReasoningBoundaryTokenizer(Tokenizer())
        self.assertEqual(tokenizer.detokenize([1, 99, 2]), b"thought</think>final")
        self.assertEqual(tokenizer.detokenize([2]), b"final")
        self.assertEqual(tokenizer.tokenize(b"x"), [99])

    def test_final_answer_strips_only_prefilled_reasoning_prefix(self):
        final = '{"text":"literal </think> stays"}'
        self.assertEqual(support.final_answer("private</think>" + final, think_mode=True), final)
        self.assertEqual(support.final_answer(final, think_mode=False), final)
        self.assertEqual(support.final_answer(final, think_mode=True, separated=True), final)
        for text in ("unfinished thought", "thought</think>"):
            with self.assertRaisesRegex(ValueError, "completed final answer"):
                support.final_answer(text, think_mode=True)

    def test_asset_replacement_at_same_path_changes_runtime_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "model.gguf"
            path.write_bytes(b"old")
            first = support.asset_identity(path)
            path.write_bytes(b"new bytes")
            self.assertNotEqual(first, support.asset_identity(path))

    def test_reasoning_translation_keeps_existing_saved_fields(self):
        self.assertEqual(support.template_arguments(False)["reasoning_effort"], "off")
        self.assertEqual(support.template_arguments(True, "medium")["reasoning_effort"], "high")
        for value in ("low", "xhigh"):
            self.assertEqual(support.template_arguments(True, value)["reasoning_effort"], value)
        with self.assertRaises(ValueError):
            support.template_arguments(True, "unknown")

    def test_old_runtime_or_missing_native_template_fails_before_load(self):
        class Native:
            def __init__(self, mmproj_path=None):
                pass
        info = SimpleNamespace(has_chat_template=True)
        with self.assertRaisesRegex(ValueError, "0.4.10"):
            support.validate_python_runtime(Native, "0.3.30", info)
        support.validate_python_runtime(Native, "0.4.10+cu130", info)
        with self.assertRaisesRegex(ValueError, "embedded"):
            support.validate_python_runtime(Native, "0.4.10", SimpleNamespace(has_chat_template=False))

    def test_native_vision_handler_retains_media_and_thinking_options(self):
        arguments = {}
        llm = SimpleNamespace(chat_handler=SimpleNamespace(extra_template_arguments=arguments))
        support.configure_chat(llm, False)
        self.assertFalse(arguments["enable_thinking"])
        support.configure_chat(llm, True, "xhigh")
        self.assertEqual(arguments["reasoning_effort"], "xhigh")

    def test_both_distribution_runtime_branches_have_native_api_and_shared_contract(self):
        for name in ("local_qwen_python_runtime.py", "local_qwen_standalone_runtime.py"):
            source = (ROOT / name).read_text(encoding="utf-8")
            self.assertIn('llama_options["mmproj_path"] = str(self.mmproj)', source)
            self.assertIn("configure_chat(self.llm, think_mode, reasoning_effort)", source)
            self.assertIn("validate_python_runtime(Llama, __version__, model_info)", source)

    def test_both_real_runtime_classes_use_native_constructor_not_old_handler(self):
        for filename in ("local_qwen_python_runtime.py", "local_qwen_standalone_runtime.py"):
            runtime = load("qwen4_native_" + filename[:-3], filename)
            for vision in (False, True):
                captured = {}
                class FakeLlama:
                    def __init__(self, model_path, mmproj_path=None, chat_handler_kwargs=None, **kwargs):
                        captured.update(model_path=model_path, mmproj_path=mmproj_path,
                                        chat_handler_kwargs=chat_handler_kwargs, **kwargs)
                        self.chat_handler = SimpleNamespace(extra_template_arguments={})
                    def close(self):
                        captured["closed"] = True
                    def create_chat_completion(self, **kwargs):
                        return {"choices": [{"message": {"content": "OK"}, "finish_reason": "stop"}]}
                fake = SimpleNamespace(Llama=FakeLlama, __version__="0.4.10+cu130")
                info = SimpleNamespace(architecture="qwen4exp", has_chat_template=True)
                instance = runtime.LlamaPythonRuntime(model=Path("model.gguf"),
                    mmproj=Path("mmproj.gguf") if vision else None, context_size=8192,
                    spec=runtime.PythonRuntimeSpec(version="0.4.10"), think_mode=False)
                with self.subTest(filename=filename, vision=vision), \
                        patch.dict(sys.modules, {"llama_cpp": fake}), \
                        patch.object(runtime, "model_info_for_path", return_value=info), \
                        patch.object(instance, "_handler_class", side_effect=AssertionError("old handler called")):
                    instance.start()
                    output, _ = instance.chat([{"role": "user", "content": "OK"}], seed=1,
                        max_tokens=128, temperature=0, think_mode=False, reasoning_effort="medium")
                    self.assertEqual(output, "OK")
                    self.assertEqual(captured["mmproj_path"], "mmproj.gguf" if vision else None)
                    self.assertTrue(captured["use_mmap"])
                    self.assertEqual(instance.chat_handler.extra_template_arguments["reasoning_effort"], "off")
                    instance.stop()
                    self.assertTrue(captured["closed"])


if __name__ == "__main__":
    unittest.main()
