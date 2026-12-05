"""Dedicated native Qwen4 GGUF chat/vision node, with no enhancer prompt template."""
from __future__ import annotations

import json
from typing import Any

from comfy_api.latest import io

from .local_gguf_catalog import model_info_for, scan_gguf_catalog
from .local_qwen4_support import is_qwen4
from .local_qwen_provider import (
    LocalQwenProvider,
    LocalQwenProviderError,
    build_local_multimodal_parts,
    local_visual_part_budget,
    settings_from_values,
)
from .local_qwen_runtime import (
    AUTO_MMPROJ,
    LOCAL_COMFY_MEMORY_POLICIES,
    LOCAL_THINK_OFF,
    LOCAL_THINK_ON,
    LOCAL_THINK_OPTIONS,
    LOCAL_UNLOAD_AFTER_RUN,
    LOCAL_UNLOAD_POLICIES,
    list_mmproj_models,
)


NODE_ID = "Qwen4GGUFChatT8"
PREFERRED_MODEL = "Qwen4-35B-A3B-Uncensored-Q4_K_M.gguf"
MISSING_MODEL = "未找到 Qwen4 GGUF / No Qwen4 GGUF found"
IMAGE_SLOTS = ("image_1", "image_2", "image_3", "image_4")
CONTEXT_SIZE = 16384
OUTPUT_TOKENS = 2048
VIDEO_SAMPLE_FPS = 2.0


def qwen4_model_options() -> list[str]:
    choices = [entry.identifier for entry in scan_gguf_catalog() if entry.is_model and is_qwen4(entry)]
    return choices or [MISSING_MODEL]


class Qwen4GGUFChat(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        models = qwen4_model_options()
        preferred = PREFERRED_MODEL if PREFERRED_MODEL in models else models[0]
        return io.Schema(
            node_id=NODE_ID,
            display_name="Qwen4 GGUF 本地多模态（T8）",
            category="T8/Qwen",
            description=(
                "Direct local Qwen4 text, image and sampled-video chat. "
                "Returns the model's answer as text without a Qwen Image or other enhancer template. "
                "Video images are sampled; audio is not analyzed."
            ),
            inputs=[
                io.String.Input("prompt", display_name="用户提示词", default="", multiline=True, dynamic_prompts=False),
                io.Combo.Input("local_model", display_name="Qwen4 GGUF 主模型", options=models, default=preferred),
                io.Combo.Input("local_mmproj", display_name="视觉投影器", options=list_mmproj_models(), default=AUTO_MMPROJ),
                *(io.Image.Input(name, display_name=f"参考图 {index}", optional=True,
                                 tooltip=f"Attach one IMAGE as <image{index}>.")
                  for index, name in enumerate(IMAGE_SLOTS, 1)),
                io.Video.Input("video", display_name="参考视频（只看画面）", optional=True),
                io.String.Input("system_prompt", display_name="系统提示词（可选）", default="", multiline=True,
                                dynamic_prompts=False, optional=True, advanced=True),
                io.Int.Input("local_context_size", display_name="上下文 Token", default=CONTEXT_SIZE,
                             min=8192, max=65536, step=4096, advanced=True),
                io.Int.Input("local_max_tokens", display_name="生成 Token（含思考）", default=OUTPUT_TOKENS,
                             min=256, max=61440, step=1, advanced=True),
                io.Combo.Input("local_think_mode", display_name="思考模式", options=LOCAL_THINK_OPTIONS,
                               default=LOCAL_THINK_OFF, advanced=True),
                io.Combo.Input("reasoning_effort", display_name="推理强度", options=["low", "high", "xhigh"],
                               default="high", advanced=True),
                io.Float.Input("temperature", display_name="温度", min=0.0, max=2.0, step=0.01,
                               default=0.2, advanced=True),
                io.Int.Input("seed", display_name="种子", min=0, max=2147483647, step=1,
                             default=0, control_after_generate=False, advanced=True),
                io.Float.Input("local_video_sample_fps", display_name="视频画面采样 FPS", min=0.25, max=8.0,
                               step=0.25, default=VIDEO_SAMPLE_FPS, advanced=True),
                io.Combo.Input("local_unload_policy", display_name="本地模型卸载策略", options=LOCAL_UNLOAD_POLICIES,
                               default=LOCAL_UNLOAD_AFTER_RUN, advanced=True),
                io.Combo.Input("local_comfy_memory_policy", display_name="ComfyUI 显存策略", options=LOCAL_COMFY_MEMORY_POLICIES,
                               default=LOCAL_COMFY_MEMORY_POLICIES[0], advanced=True),
            ],
            outputs=[
                io.String.Output(display_name="回答文本"),
                io.String.Output(display_name="运行报告 JSON"),
            ],
        )

    @classmethod
    def validate_inputs(cls, prompt=None, local_model=None, local_mmproj=None):
        # ComfyUI supplies None for a connected STRING until execution. Permit
        # saved installation-specific model choices; check the real file below.
        if prompt is not None and (not isinstance(prompt, str) or not prompt.strip()):
            return "请输入用户提示词，或连接 STRING 提示词。 / A user prompt is required."
        return True

    @classmethod
    def execute(
        cls, prompt, local_model, local_mmproj=AUTO_MMPROJ, image_1=None, image_2=None, image_3=None, image_4=None,
        video=None, system_prompt="", local_context_size=CONTEXT_SIZE, local_max_tokens=OUTPUT_TOKENS,
        local_think_mode=LOCAL_THINK_OFF, reasoning_effort="high", temperature=0.2, seed=0,
        local_video_sample_fps=VIDEO_SAMPLE_FPS, local_unload_policy=LOCAL_UNLOAD_AFTER_RUN,
        local_comfy_memory_policy=LOCAL_COMFY_MEMORY_POLICIES[0],
    ):
        if not isinstance(prompt, str) or not prompt.strip():
            raise LocalQwenProviderError("用户提示词为空（含上游 STRING）。 / Resolved user prompt is empty.")
        info = model_info_for(local_model) if isinstance(local_model, str) and local_model != MISSING_MODEL else None
        if not info or not info.is_model or not is_qwen4(info):
            raise LocalQwenProviderError(
                "请选择 models/LLM 或外部注册目录中可加载的 Qwen4 (qwen4exp) 主模型 GGUF。"
                "添加文件后请重启 ComfyUI；不要在此节点选择 Qwen3 或 mmproj。"
            )
        # Shared nodes still store `medium`; only Qwen4 maps that value to
        # native `high` at the template boundary. Do not change their schema.
        settings = settings_from_values(
            local_model=local_model, local_mmproj=local_mmproj, local_context_size=local_context_size,
            local_max_tokens=local_max_tokens, local_think_mode=local_think_mode,
            local_reasoning_effort="medium" if reasoning_effort == "high" else reasoning_effort,
            local_video_sample_fps=local_video_sample_fps, local_unload_policy=local_unload_policy,
            local_comfy_memory_policy=local_comfy_memory_policy,
        )
        plan: list[dict[str, Any]] = [
            {"kind": "image", "label": f"<image{n}>", "value": image}
            for n, image in enumerate((image_1, image_2, image_3, image_4), 1) if image is not None
        ]
        if video is not None:
            plan.append({"kind": "video", "label": "<video1>", "value": video})
        messages: list[dict[str, Any]] = []
        if isinstance(system_prompt, str) and system_prompt.strip():
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        media_report: dict[str, Any] = {"visual_part_count": 0, "image_count": 0, "video_count": 0, "audio_analyzed": False}
        if plan:
            budget = local_visual_part_budget(messages, settings, required_visual_parts=len(plan))
            parts, media_report = build_local_multimodal_parts(plan, settings, max_visual_parts=budget)
            messages[-1]["content"] = [{"type": "text", "text": prompt}, *parts]
        with LocalQwenProvider(settings, vision=bool(plan)) as provider:
            answer = provider.complete(messages, temperature=temperature, seed=seed, require_complete=True)
            projector = getattr(provider.server, "mmproj", None) if plan else None
        if not answer or not answer.strip():
            raise LocalQwenProviderError("Qwen4 没有返回可用回答。 / Qwen4 returned no usable answer.")
        report = {
            "node": NODE_ID, "provider": "local_gguf", "model": info.identifier,
            "architecture": info.architecture, "mode": "vision" if plan else "text",
            "projector_selection": settings.mmproj_filename if plan else None,
            "projector_file": getattr(projector, "name", None),
            "context_size": settings.context_size, "max_output_tokens": settings.max_tokens,
            "reasoning_effort": reasoning_effort if local_think_mode == LOCAL_THINK_ON else "off",
            "media": media_report,
        }
        return io.NodeOutput(answer, json.dumps(report, ensure_ascii=False))
