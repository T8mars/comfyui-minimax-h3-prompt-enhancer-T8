"""Qwen3 text-only thinking on the GitHub and Registry Python runtimes."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from jinja2 import Template

from test_local_qwen import python_runtime, runtime


# Same switch and default reasoning instruction as the Unsloth Qwen3.8 template.
SWITCH = (
    "{% if enable_thinking is undefined or enable_thinking %}xhigh {% endif %}"
    "{{ messages[0].content }}<think>"
    "{% if enable_thinking is defined and enable_thinking is false %}</think>{% endif %}"
)


class Formatter:
    def __init__(self, template, eos_token, bos_token, stop_token_ids):
        self.template = Template(template)
        self.stops = stop_token_ids

    def to_chat_handler(self):
        return self


class Wheel:
    metadata = {}

    def __init__(self, model_path, chat_handler=None, **kwargs):
        self.chat_handler = chat_handler
        self.options = kwargs

    def token_eos(self):
        return 1

    def token_bos(self):
        return -1

    def token_eot(self):
        return 2

    def detokenize(self, tokens, special):
        return b"<eos>"

    def create_chat_completion(self, *, messages, reasoning_budget=-1, reasoning_start_in_prompt=False, **kwargs):
        self.budget = reasoning_budget, reasoning_start_in_prompt
        self.messages = messages
        raw = "</think>\nfinal" if reasoning_budget == 0 else "final"
        return {"choices": [{"message": {"content": raw}}]}

    def close(self):
        pass


class TextThinkingTests(unittest.TestCase):
    def run_chat(self, impl, *, wheel=Wheel, thinking=False, vision=False, template=SWITCH, arch="qwen35"):
        fmt = SimpleNamespace(Jinja2ChatFormatter=Formatter)
        modules = {"llama_cpp": SimpleNamespace(Llama=wheel), "llama_cpp.llama_chat_format": fmt}
        backend = impl.LlamaPythonRuntime(
            model=Path("renamed.gguf"), mmproj=Path("vision.gguf") if vision else None,
            context_size=4096, spec=impl.PythonRuntimeSpec(), think_mode=thinking,
        )
        metadata = {"general.architecture": arch, "tokenizer.chat_template": template}
        messages = [{"role": "user", "content": "literal <think>title</think>"}]
        with patch.dict(sys.modules, modules), patch.object(wheel, "metadata", metadata), \
                patch.object(impl, "model_info_for_path", return_value=SimpleNamespace(architecture=arch)), \
                patch.object(impl, "placement_options", return_value={}), \
                patch.object(backend, "_handler_class", return_value=(SimpleNamespace, {})), \
                patch.object(impl.gc, "collect"):
            backend.start()
            try:
                text, _ = backend.chat(messages, seed=1, max_tokens=16, temperature=0.2,
                                       think_mode=thinking, reasoning_effort="medium")
                self.assertEqual(text, "final")
                self.assertEqual(backend.llm.messages[0]["content"], "literal <think>title</think>")
                return backend.llm
            finally:
                backend.stop()

    def test_embedded_template_closes_reasoning_before_sampling(self):
        for impl in (python_runtime, runtime):
            llm = self.run_chat(impl)
            self.assertEqual(llm.chat_handler.template.render(messages=llm.messages),
                             "literal <think>title</think><think></think>")
            self.assertEqual(llm.chat_handler.stops, [1, 2])
            self.assertEqual(llm.budget, (-1, False))
            self.assertNotIn("chat_template_kwargs", llm.options)

    def test_open_prefill_uses_both_sampler_controls_and_cleans_closing_tag(self):
        for impl in (python_runtime, runtime):
            llm = self.run_chat(impl, template="assistant\n<think>\n")
            self.assertEqual(llm.budget, (0, True))

    def test_native_switch_vision_thinking_and_unrelated_templates_are_unchanged(self):
        class Native(Wheel):
            def __init__(self, model_path, chat_template_kwargs=None, **kwargs):
                super().__init__(model_path, **kwargs)
                self.native = chat_template_kwargs

        for impl in (python_runtime, runtime):
            native = self.run_chat(impl, wheel=Native)
            self.assertEqual(native.native, {"enable_thinking": False, "preserve_thinking": False})
            for llm in (native, self.run_chat(impl, thinking=True), self.run_chat(impl, arch="gemma3"),
                        self.run_chat(impl, template="plain"), self.run_chat(impl, template=None)):
                self.assertIsNone(llm.chat_handler)
                self.assertEqual(llm.budget, (-1, False))
            vision = self.run_chat(impl, vision=True)
            self.assertEqual(vision.chat_handler.clip_model_path, "vision.gguf")
            self.assertEqual(vision.budget, (-1, False))

    def test_partial_sampler_signature_does_not_get_unsupported_options(self):
        class Partial(Wheel):
            def create_chat_completion(self, *, messages, reasoning_budget=-1, **kwargs):
                if "reasoning_start_in_prompt" in kwargs:
                    raise AssertionError("unsupported option")
                return super().create_chat_completion(messages=messages, reasoning_budget=reasoning_budget)

        for impl in (python_runtime, runtime):
            self.assertEqual(self.run_chat(impl, wheel=Partial, template="<think>").budget, (-1, False))
