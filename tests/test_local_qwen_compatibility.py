"""Regression probes for both Python backends and the optional local llama-server."""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import test_local_qwen_text_thinking as thinking
from test_local_qwen import python_runtime, runtime


BACKENDS = (python_runtime, runtime)
OPTIONS = dict(messages=[{"role": "user", "content": "7"}], seed=123,
               max_tokens=32, temperature=0, think_mode=False, reasoning_effort="medium")


def response(content="answer", *, index=0, finish="stop", **message):
    return dict(index=index, message=dict(content=content, **message), finish_reason=finish)


def instance(impl, **kwargs):
    return impl.LlamaPythonRuntime(
        model=Path("test.gguf"), mmproj=kwargs.get("mmproj"), context_size=4096,
        spec=impl.PythonRuntimeSpec(), think_mode=False,
    )


class LocalPrefillTests(unittest.TestCase):
    def test_fixed_empty_block_and_comments_do_not_spend_another_token(self):
        run = thinking.TextThinkingTests().run_chat
        for impl in BACKENDS:
            for suffix in (r"{{- '<|im_start|>assistant\n<think>\n\n</think>\n' }}",
                           r"{{- '<|im_start|>assistant\n' }}{# <think> #}"):
                with self.subTest(backend=impl.__name__, suffix=suffix):
                    template = "{{ '<think>history</think>' }}{% if add_generation_prompt %}" + suffix + "{% endif %}"
                    self.assertEqual(run(impl, template=template).budget, (-1, False))

    def test_comment_is_not_a_thinking_switch(self):
        for impl in BACKENDS:
            template = "{# enable_thinking #}{% if add_generation_prompt %}assistant<think>{% endif %}"
            model = thinking.TextThinkingTests().run_chat(impl, template=template)
            self.assertEqual(model.budget, (0, True))

    def test_template_keeps_available_special_tokens(self):
        class Formatter(thinking.Formatter):
            def __init__(self, special_tokens_map=None, **kwargs):
                super().__init__(**kwargs)
                self.template.globals.update(special_tokens_map or {})

        class Wheel(thinking.Wheel):
            metadata = {
                "general.architecture": "qwen35",
                "tokenizer.chat_template": "{{ eot_token }}{{ pad_token }}{{ enable_thinking }}",
            }

            def token_pad(self):
                return 3

            def detokenize(self, tokens, special):
                return {1: b"<eos>", 2: b"<eot>", 3: b"<pad>"}[tokens[0]]

        fmt = SimpleNamespace(Jinja2ChatFormatter=Formatter)
        for impl in BACKENDS:
            model = Wheel("test.gguf")
            with patch.dict(sys.modules, {"llama_cpp.llama_chat_format": fmt}):
                self.assertEqual(impl.configure_qwen3_text(model), {})
                self.assertEqual(model.chat_handler.template.render(), "<eot><pad>False")

    def test_positional_only_controls_are_not_keyword_options(self):
        class Positional(thinking.Wheel):
            def create_chat_completion(self, reasoning_budget=-1, reasoning_start_in_prompt=False, /, *, messages, **kw):
                if "reasoning_budget" in kw or "reasoning_start_in_prompt" in kw:
                    raise AssertionError("positional-only controls passed as keywords")
                return super().create_chat_completion(messages=messages)

        for impl in BACKENDS:
            model = thinking.TextThinkingTests().run_chat(impl, wheel=Positional, template="assistant\n<think>")
            self.assertEqual(model.budget, (-1, False))


class LoadModeTests(unittest.TestCase):
    def test_native_load_mode_without_offload_or_vram_probe(self):
        class Modern:
            def __init__(self, model_path, mmproj_path=None, load_mode=-1, **options):
                if "use_mmap" in options:
                    raise TypeError("use_mmap was removed in 0.4.12")
                self.mode = load_mode
                self.chat_handler = SimpleNamespace(extra_template_arguments={})

            def close(self):
                pass

        info = SimpleNamespace(architecture="qwen4exp", has_chat_template=True,
                               block_count=40, kv_bytes_per_token=20480)
        for impl in BACKENDS:
            memory = sys.modules[impl.placement_options.__module__]
            for free in (None, 96 * 1024**3, 14 * 1024**3):
                for vision in (False, True):
                    for expose_enum in (False, True):
                        wheel = SimpleNamespace(Llama=Modern, __version__="0.4.12")
                        if expose_enum:
                            wheel.llama_load_mode = SimpleNamespace(LLAMA_LOAD_MODE_MMAP=1)
                        with self.subTest(impl=impl.__name__, free=free, vision=vision, enum=expose_enum), \
                                patch.dict(sys.modules, {"llama_cpp": wheel}), \
                                patch.object(impl, "model_info_for_path", return_value=info), \
                                patch.object(memory, "_free_vram", return_value=free), \
                                patch.object(memory, "_size", return_value=34 * 1024**3), \
                                patch.object(impl.gc, "collect"):
                            backend = instance(impl, mmproj=Path("vision.gguf") if vision else None)
                            try:
                                backend.start()
                                self.assertEqual(backend.llm.mode, 1 if expose_enum else -1)
                            finally:
                                backend.stop()


class LocalCompletionTests(unittest.TestCase):
    def paths(self, data):
        for impl in BACKENDS:
            engine = instance(impl)
            engine.llm = SimpleNamespace(create_chat_completion=lambda **kw: data)
            yield impl, engine
        server = object.__new__(runtime.LlamaServer)
        server.process = SimpleNamespace(poll=lambda: None)
        server._chat_sync = lambda payload: data
        yield runtime, server

    def test_select_primary_and_only_visible_text_in_order(self):
        parts = [{"type": "reasoning", "text": "internal"}, {"text": {"value": "bad"}},
                 {"type": "output_text", "text": "DRAFT</think>\n\n答"}, {"text": "案"}]
        data = {"choices": [response("secondary", index=1), response(parts, finish=" LENGTH ")],
                "usage": {"completion_tokens": 6}}
        for _, backend in self.paths(data):
            with self.subTest(backend=type(backend)):
                answer, usage = backend.chat(**OPTIONS)
                self.assertEqual(answer, "答案")
                self.assertEqual(usage, {"completion_tokens": 6, "finish_reason": "length"})

    def test_invalid_usage_is_not_a_second_inference_failure(self):
        for _, backend in self.paths({"choices": [response()], "usage": ["bad"]}):
            self.assertEqual(backend.chat(**OPTIONS), ("answer", {"finish_reason": "stop"}))

    def test_do_not_publish_failed_or_wrong_choice_fragments(self):
        for data in ({"error": {"message": "sensitive"}, "choices": [response()]},
                     {"choices": [response(index=1)]}, {"choices": [response(finish="error")]},
                     {"choices": [response(finish=" Content_Filter ")]},
                     {"choices": [response(refusal="sensitive")]},
                     {"choices": [response([{"text": "partial"}, {"type": "error", "text": "sensitive"}])]}):
            for impl, backend in self.paths(data):
                with self.subTest(backend=type(backend), response=data):
                    with self.assertRaises(impl.LocalQwenRuntimeError) as error:
                        backend.chat(**OPTIONS)
                    self.assertNotIn("sensitive", str(error.exception))
                    self.assertNotIn("partial", str(error.exception))

    def test_visible_signs_and_json_arrays_survive_reasoning_cleanup(self):
        for caption in ("<think>KEEP</think>", "<think>", "</think>", '<THINK key="x">KEEP</THINK>'):
            for answer in (f"The sign reads '{caption}'.", json.dumps([{"caption": caption}])):
                for prefix in ("", "<think>draft</think>\n", "</think>\n", "draft</think>\n\n"):
                    for impl in BACKENDS:
                        with self.subTest(prefix=prefix, answer=answer, backend=impl.__name__):
                            result = impl._finalize_local_content(prefix + answer, think_mode=False)
                            self.assertEqual(result, answer)

    def test_preserve_json_dialogue_and_native_h3_lettering(self):
        for value in ('{"caption":"foo </think> then <think>"}', 'The sign reads "OPEN </think> NOW".',
                      "integrated_multimodal_description: A sign reads 'OPEN </think> NOW'.\n\n"
                      "overall_soundscape: Quiet.\n\nnon_diegetic_music: N/A"):
            for impl in BACKENDS:
                self.assertEqual(impl._finalize_local_content(value, think_mode=False), value)
                self.assertEqual(impl._finalize_local_content("<think>draft</think>\n" + value,
                                                               think_mode=False), value)
