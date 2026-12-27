import asyncio
import importlib
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image

from test_directional_skills import h3


def module(name):
    return importlib.import_module(f"{h3.__package__}.{name}")


q4 = module("qwen4_gguf")
catalog = module("local_gguf_catalog")
media = module("local_qwen_media")
provider_config = module("provider_config")
creative = module("creative_suite")
authoring_runtime = module("moss_authoring_runtime")
local_provider = module("local_qwen_provider")
OPEN = q4.PREFERRED_MODEL
AD = "Qwen4-35B-A3B-Uncensored-AD-Q4_K_M.gguf"
AD_PROJ = "mmproj-Qwen4-35B-A3B-BF16.gguf"
OLD = "Qwen3.5-9B-Q4_K_M.gguf"


def info(identifier, architecture="qwen4exp", *, is_model=True):
    return SimpleNamespace(identifier=identifier, architecture=architecture, is_model=is_model,
                           is_projector=not is_model, has_chat_template=True)


DIRECT = {
    "MiniMaxH3PromptEnhancerT8", "Seedance20PromptEnhancerT8", "MiniMaxMusic3PromptEnhancerT8",
    "YuE2MusicPromptEnhancerT8", "T8LyricWriter", "T8ArrangementPlanner", "QwenImage21PromptEnhancerT8",
    "MOSSImagePromptEnhancerT8", "MiniMaxH3ImagePromptEnhancerT8",
}
SHARED = {
    "T8DirectedRevision", "T8LongFormPlanner", "T8ReferenceRoleMapper", "T8CreativeCandidateLab",
    "T8StoryboardPack", "T8MusicCreativeLab", "T8MusicVideoBeatSheet", "MOSSAuthoringDirectorT8",
}


class DedicatedQwen4NodeTests(unittest.TestCase):
    def test_picker_filters_by_architecture_not_filename_and_has_an_empty_placeholder(self):
        rename = "external/CustomQuant.gguf"
        with patch.object(q4, "scan_gguf_catalog", return_value=(info(OLD, "qwen35"), info(rename), info(OPEN), info(AD), info(AD_PROJ, "clip", is_model=False))):
            schema = q4.Qwen4GGUFChat.define_schema()
            inputs = {item.id: item for item in schema.inputs}
            self.assertEqual(schema.node_id, "Qwen4GGUFChatT8")
            self.assertEqual(inputs["local_model"].options, [rename, OPEN, AD])
            self.assertEqual(inputs["local_model"].default, OPEN)
            self.assertEqual(inputs["local_max_tokens"].as_dict()["step"], 1)
            self.assertEqual([item.as_dict()["display_name"] for item in schema.outputs], ["回答文本", "运行报告 JSON"])
        with patch.object(q4, "scan_gguf_catalog", return_value=(info(OLD, "qwen35"),)):
            self.assertEqual(q4.qwen4_model_options(), [q4.MISSING_MODEL])

    def test_linked_none_defers_but_blank_resolved_text_and_wrong_model_fail_before_loading(self):
        self.assertIs(q4.Qwen4GGUFChat.validate_inputs(prompt=None), True)
        self.assertIsInstance(q4.Qwen4GGUFChat.validate_inputs(prompt="  \n"), str)
        with patch.object(q4, "LocalQwenProvider") as backend:
            for invalid in (None, " \n", 5):
                with self.assertRaisesRegex(q4.LocalQwenProviderError, "empty"):
                    q4.Qwen4GGUFChat.execute(invalid, OPEN)
            for item in (None, info(OLD, "qwen35"), info(AD_PROJ, "clip", is_model=False)):
                with patch.object(q4, "model_info_for", return_value=item):
                    with self.assertRaisesRegex(q4.LocalQwenProviderError, "qwen4exp"):
                        q4.Qwen4GGUFChat.execute("hello", OLD)
            backend.assert_not_called()

    def test_literal_text_and_system_prompt_use_no_media_or_enhancer_template(self):
        system = "Return the string without reformatting."
        user = 'See https://example.invalid/help; preserve {"a":[1,2]}.\nNew line.'
        with patch.object(q4, "model_info_for", return_value=info(OPEN)), \
             patch.object(q4, "LocalQwenProvider") as context, \
             patch.object(q4, "build_local_multimodal_parts", side_effect=AssertionError("No projector needed")):
            backend = context.return_value.__enter__.return_value
            backend.complete.return_value = "Unformatted answer\n"
            output, trace = q4.Qwen4GGUFChat.execute(user, OPEN, "unused mmproj", system_prompt=system,
                                                    local_max_tokens=2049, seed=7).result
        self.assertEqual(output, "Unformatted answer\n")
        self.assertFalse(context.call_args.kwargs["vision"])
        self.assertEqual(context.call_args.args[0].max_tokens, 2049)
        backend.complete.assert_called_once_with([{"role": "system", "content": system},
                                                   {"role": "user", "content": user}],
                                                  temperature=0.2, seed=7, require_complete=True)
        self.assertIsNone(json.loads(trace)["projector_selection"])
        self.assertEqual(json.loads(trace)["reasoning_effort"], "off")

    def test_visual_slots_remain_ordered_and_video_is_sampled_without_audio(self):
        im = np.zeros((1, 24, 32, 3), dtype=np.float32)
        video = object()
        frames = [media.SampledFrame(0.0, Image.new("RGB", (24, 16), "red"))]
        with patch.object(q4, "model_info_for", return_value=info(AD)), \
             patch.object(q4, "LocalQwenProvider") as context, \
             patch.object(media, "sample_video", return_value=(frames, 1.0)) as sample:
            backend = context.return_value.__enter__.return_value
            backend.complete.return_value = "Two pictures and one sampled video."
            backend.server = SimpleNamespace(mmproj=Path("vision") / AD_PROJ)
            result = q4.Qwen4GGUFChat.execute("Describe <image1>, <image4>, <video1>.", AD,
                image_1=im, image_4=im, video=video, local_video_sample_fps=1.5,
                local_think_mode=q4.LOCAL_THINK_ON, reasoning_effort="high")
        sample.assert_called_once_with(video, 1.5)
        self.assertTrue(context.call_args.kwargs["vision"])
        self.assertEqual(context.call_args.args[0].reasoning_effort, "medium")
        sent = backend.complete.call_args.args[0][0]["content"]
        self.assertIn("<image1>", sent[1]["text"])
        self.assertIn("<image4>", sent[3]["text"])
        self.assertIn("<video1>", sent[5]["text"])
        self.assertEqual(sum(x["type"] == "image_url" for x in sent), 3)
        trace = json.loads(result.result[1])
        self.assertEqual(trace["projector_file"], AD_PROJ)
        self.assertEqual(trace["reasoning_effort"], "high")
        self.assertFalse(trace["media"]["audio_analyzed"])

    def test_budget_error_is_raised_before_loading_and_empty_answer_is_an_error(self):
        with patch.object(q4, "model_info_for", return_value=info(OPEN)), \
             patch.object(q4, "LocalQwenProvider") as context:
            with self.assertRaisesRegex(q4.LocalQwenProviderError, "usable input context"):
                q4.Qwen4GGUFChat.execute("hi", OPEN, local_context_size=8192, local_max_tokens=8192)
            context.assert_not_called()
            context.return_value.__enter__.return_value.complete.return_value = " \n"
            with self.assertRaisesRegex(q4.LocalQwenProviderError, "no usable answer"):
                q4.Qwen4GGUFChat.execute("hi", OPEN)


class OriginalLLMQwen4RoutingTests(unittest.TestCase):
    def test_nine_direct_selectors_eight_shared_consumers_and_speech_boundary(self):
        extension = asyncio.run(sys.modules[h3.__package__].comfy_entrypoint())
        with patch.object(catalog, "scan_gguf_catalog", return_value=(info(OLD, "qwen35"), info(OPEN),
                                                                         info(AD), info(AD_PROJ, "clip", is_model=False))):
            schema = {}
            for cls in asyncio.run(extension.get_node_list()):
                definition = cls.define_schema()
                schema[definition.node_id] = {x.id: x for x in definition.inputs}
        self.assertEqual(list(schema)[-3:], [q4.NODE_ID, "HappyWanPromptEnhancerT8", "Kling45PromptEnhancerT8"])
        direct_with_happywan = DIRECT | {"HappyWanPromptEnhancerT8", "Kling45PromptEnhancerT8"}
        self.assertEqual(set(k for k, v in schema.items() if "provider_config" in v), direct_with_happywan | SHARED | {"T8SpeechReference"})
        for name in direct_with_happywan | {"T8LLMProviderConfig"}:
            with self.subTest(name=name):
                self.assertTrue({OPEN, AD, OLD}.issubset(schema[name]["local_model"].options))
        for name in direct_with_happywan:
            self.assertIn(local_provider.LOCAL_QWEN_API_MODE, schema[name]["api_mode"].options)
        for name in SHARED:
            self.assertIsInstance(schema[name]["provider_config"], provider_config.T8ProviderConfigIO.Input)
        self.assertNotIn("local_model", schema["T8SpeechReference"])

    def test_shared_qwen4_choices_reach_creative_engine_and_moss_authoring_without_cloud(self):
        for model in (OPEN, AD):
            with self.subTest(model=model):
                config = provider_config.build_provider_config(provider=provider_config.PROVIDER_LOCAL,
                    local_model=model, local_mmproj=q4.AUTO_MMPROJ, local_context_size=16384, local_max_tokens=2048,
                    credential_alias="leftover-cloud-alias")
                values = authoring_runtime.provider_values(config, llm_max_tokens=1024)
                self.assertEqual(values["local_model"], model)
                self.assertTrue(local_provider.is_local_qwen_api_mode(values["api_mode"]))
                with patch.object(creative, "LocalQwenProvider") as local, \
                     patch.object(creative.h3, "_provider_config", side_effect=AssertionError("Cloud must not run")):
                    local.return_value.__enter__.return_value.complete.return_value = "Qwen4 routed locally"
                    result = creative._run_completion(system="system", user="input", api_key="", provider_config=config,
                                                      rewrite_mode=creative.REWRITE_MODES[0], seed=7)
                self.assertEqual(result.text, "Qwen4 routed locally")
                self.assertEqual(local.call_args.args[0].model_filename, model)


if __name__ == "__main__":
    unittest.main()
