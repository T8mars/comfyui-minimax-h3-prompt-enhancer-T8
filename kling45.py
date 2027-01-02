"""ComfyUI V3 node for Kling 4.5 Preview writing; no video-generation operations."""
from __future__ import annotations

import json

from comfy_api.latest import io

from . import nodes as host
from .combat_camera import T8CombatCameraConfigIO
from .completion_recovery import recover_outputs
from .film_workflow import T8CharacterPerformanceBibleIO
from .kling45_contract import CHANNELS, NODE_ID, OFFLINE, PROFILES, RATIOS, TASKS
from .kling45_output import select_saved
from .kling45_rules import INDEX as DIRECTOR_CHAPTERS
from .local_qwen_provider import LOCAL_QWEN_API_MODE
from .local_qwen_runtime import (
    AUTO_MMPROJ, LOCAL_COMFY_MEMORY_POLICIES, LOCAL_REASONING_OPTIONS,
    LOCAL_THINK_OFF, LOCAL_THINK_OPTIONS, LOCAL_UNLOAD_POLICIES, list_gguf_models, list_mmproj_models,
)
from .performance_director import PERFORMANCE_AUTO, PERFORMANCE_MODES, T8PerformanceDirectorConfigIO
from .provider_config import T8ProviderConfigIO
from .speech_reference import SpeechReferenceIO
from .storyboard_director import T8StoryboardDirectorConfigIO
from .strata_provider import strata_execution
from .visual_style_nodes import ColorStyleIO, CreatorStyleIO
from .visual_styles import MISSING, consumer_fingerprint

OUTS = ("prompt", "settings_json", "bindings_json", "segments_json", "report_json")
CONFIGS = (
    ("performance_director_config", T8PerformanceDirectorConfigIO),
    ("character_performance_bible", T8CharacterPerformanceBibleIO),
    ("storyboard_director_config", T8StoryboardDirectorConfigIO),
    ("combat_camera_config", T8CombatCameraConfigIO),
    ("color_style_config", ColorStyleIO), ("creator_style_config", CreatorStyleIO),
    ("speech_reference", SpeechReferenceIO),
)


def choice(name, label, values, selected=None, *, advanced=False, tip=None):
    options = list(values)
    return io.Combo.Input(name, display_name=label, options=options, default=selected or options[0],
                          optional=True, advanced=advanced, tooltip=tip, socketless=True)


def text(name, label, *, multiline=True, link=False, tip=None):
    return io.String.Input(name, display_name=label, default="", optional=True, multiline=multiline,
                           dynamic_prompts=False, socketless=not link, tooltip=tip)


def integer(name, label, top, *, low=0, default=0, advanced=False, tip=None):
    return io.Int.Input(name, display_name=label, default=default, min=low, max=top, step=1,
                        optional=True, advanced=advanced, tooltip=tip, control_after_generate=False,
                        socketless=name not in ("shot_count", "total_chars"))


def toggle(name, label, default=False):
    return io.Boolean.Input(name, display_name=label, optional=True, default=default, socketless=True)


def _action(value):
    if value in (None, "", 0, "0", "normal"):
        return "normal"
    if value in ("restore_last", "select_part"):
        return value
    raise ValueError("请重新选择恢复或正常写词。未发起请求 / Unknown recovery action; no new request sent.")


def _node_result(result):
    ui = {"t8_kling45_prompt": [result[0]], "t8_kling45_report": [result[4]],
          "t8_kling45_settings": [result[1]]}
    if "film" in json.loads(result[4]):
        ui["t8_kling45_story"] = [result[3]]
    return io.NodeOutput(*result, ui=ui)


@strata_execution
def _write(**kwargs):
    from .kling45_runtime import generate
    return _node_result(generate(kwargs))


class Kling45PromptEnhancer(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        models = list_gguf_models()
        preferred = next((x for x in models if "qwen" in x.lower() and "9b" in x.lower()), models[0])
        inputs = [
            io.String.Input("prompt", display_name="创意 / 剧本 / 修改要求", default="", multiline=True, dynamic_prompts=False),
            io.Image.Input("first_frame", optional=True, display_name="首帧"),
            io.Image.Input("last_frame", optional=True, display_name="尾帧"),
            io.Autogrow.Input("reference_images", optional=True, template=io.Autogrow.TemplateNames(
                input=io.Image.Input("reference_image", lazy=True), names=[f"image{i}" for i in range(1, 10)], min=0)),
            io.Video.Input("reference_video", optional=True, display_name="参考视频（分析）"),
            io.Audio.Input("reference_audio", optional=True, display_name="参考音频（本地节拍）"),
            T8ProviderConfigIO.Input("provider_config", optional=True, display_name="共享写词渠道"),
            choice("target_channel", "目标入口", CHANNELS,
                   tip="comfy 本机 / web 官网 / api 开发者 / zzai 真真 / vibex。与写词渠道相互独立。"),
            choice("task_type", "任务", TASKS,
                   tip="auto / text / first / first_last / last / reference 多参 / reconstruct 拆片写词 / revise 返修 / analyze 仅分析"),
            io.Float.Input("duration_seconds", display_name="交付秒数（0 自动）", optional=True,
                           min=0, max=3600, step=0.1, round=0.001, default=0),
            integer("shot_count", "镜头数 SHOTS（0 自动）", 120, tip="1 一镜到底，多条模式下为每条独立镜数。"),
            integer("total_chars", "总目标字数（0 自动）", 100000, tip="所有正文合计；保留原句优先，不硬截断。"),
            choice("split_mode", "输出方式 · story 整片", ("single", "segments", "story"),
                   tip="single 单条；segments 常规分段；story 长故事先排事件，再写分镜和分段词。整片结果在预检中。"),
            integer("prompt_count", "提示词条数（0 自动分段）", 100),
            integer("active_part", "当前输出段号（非镜数）", 100, low=1, default=1),
            choice("output_language", "输出语言", ("中文", "English")),
            choice("director_profile", "导演模式", PROFILES, tip="auto 自动 / subtle 克制 / action 动作 / vfx 特效 / mv 声画 / faithful 忠实"),
            choice("performance_mode", "表情 / 表演强化", PERFORMANCE_MODES, PERFORMANCE_AUTO),
            choice("api_mode", "写词渠道", [*host.API_MODES, OFFLINE], LOCAL_QWEN_API_MODE,
                   tip="本地 GGUF 默认。T8 Offline 只排版现成稿，创作请选择写词模型。"),
            choice("local_model", "本地 GGUF 主模型", models, preferred),
            choice("local_mmproj", "视觉投影器", list_mmproj_models(), AUTO_MMPROJ),
            choice("ai_workshop_model", "工坊模型", host.AI_WORKSHOP_MODEL_OPTIONS, host.AI_WORKSHOP_DEFAULT_MODEL),
            text("custom_model", "自定义模型 ID", multiline=False),
            text("openai_base_url", "OpenAI 兼容地址", multiline=False),
            io.String.Input("api_key", display_name="写词 API Key", optional=True, force_input=True, advanced=True),
            text("image_roles", "逐图用途（如 image1:人物）", tip="每行一个已连接图片的用途，或以 image1 等为键的 JSON。"),
            toggle("analysis_only_images", "参考图仅分析，不作为下游多参"),
            text("original_prompt", "待修原稿 / 分析脚本", link=True),
            text("edit_range", "返修交付区间（如 4–6）", multiline=False),
            text("edit_excerpt", "或：精确定位唯一原句"),
            toggle("include_next_beat", "允许联动修正下一镜"),
            choice("revision_output", "返修输出", ("full", "changes")),
            choice("keep", "短片保留", ("auto", "free", "first", "last", "both")),
            io.Float.Input("trim_start", display_name="自由裁取起点秒数（-1 自动）", optional=True, default=-1,
                           min=-1, max=3, step=0.05, round=0.001, socketless=True),
            choice("ratio", "目标画幅", RATIOS),
            choice("resolution", "目标分辨率", ("480p", "1080p")),
            choice("sound_mode", "声音策略", ("auto", "silent", "native", "voiceover", "singing", "master")),
            io.Float.Input("bpm", display_name="指定 BPM（0 按音轨估算）", optional=True, default=0, min=0, max=360, step=0.1, socketless=True),
            io.Float.Input("beat_offset", display_name="首拍位置（秒）", optional=True, default=0, min=0, max=3600, step=.01, socketless=True),
            text("beat_notes", "乐句 / 卡点说明"),
            toggle("measure_audio", "本地测音频起音（不发送原始音频）", True),
            text("cut_times", "交付切点（秒，用逗号分隔）", multiline=False,
                 tip="single 镜头切点；story 全片分段点，不切断时间稿或事件。"),
            text("system_prompt", "附加系统提示词", link=True),
            text("constraints", "硬性约束 / 禁改项", link=True),
            text("locked_text", "逐字保留（一行一项）", link=True),
            text("reference_context", "素材与角色说明", link=True),
            choice("skill_mode", "导演规则来源", ("auto", "builtin", "verified")),
            text("chapter", f"导演章节（可选 X02–X{max(DIRECTOR_CHAPTERS)}）", multiline=False),
            choice("rewrite_mode", "改写力度", ("balanced", "faithful", "creative")),
            choice("quality_mode", "质量检查", ("check", "repair", "off"), tip="repair 最多追加一次写词请求。"),
            choice("media_policy", "给写词模型的素材", ("visual", "description_only", "original_video")),
            toggle("allow_cloud_media", "允许发送画面给写词渠道（原片可能含声）"),
            toggle("allow_multiple_calls", "允许多次云端写词（分段 / 长镜表）"),
            integer("local_context_size", "本地上下文", 65536, low=8192, default=16384),
            integer("local_max_tokens", "本地最大输出 Token", 61440, low=256, default=2048),
            choice("local_think_mode", "本地思考", LOCAL_THINK_OPTIONS, LOCAL_THINK_OFF),
            choice("local_reasoning_effort", "本地推理强度", LOCAL_REASONING_OPTIONS, "medium"),
            io.Float.Input("local_video_sample_fps", display_name="视频抽帧 FPS", optional=True, default=2,
                           min=.25, max=8, step=.25, socketless=True),
            choice("local_unload_policy", "模型卸载", LOCAL_UNLOAD_POLICIES),
            choice("local_comfy_memory_policy", "显存策略", LOCAL_COMFY_MEMORY_POLICIES),
            integer("seed", "写词种子", 2147483647),
            io.String.Input("recovery_slot", default="", optional=True, advanced=True, socketless=True),
            io.String.Input("recovery_action", default="normal", optional=True, advanced=True, socketless=True),
            *(typ.Input(name, optional=True, advanced=True) for name, typ in CONFIGS),
        ]
        for item in inputs:
            if item.id not in {"reference_images", "recovery_slot", "recovery_action"}:
                item.lazy = True
        return io.Schema(node_id=NODE_ID, display_name="可灵 4.5 提示词增强器（T8）", category="T8/Kling",
                         description="Kling 4.5 Prompt Enhancer. Director, shot lists and targeted revision; never submits a video job.",
                         inputs=inputs, outputs=[io.String.Output(display_name=k) for k in OUTS])

    @classmethod
    def validate_inputs(cls, prompt=None, task_type=None, recovery_action="normal", **kwargs):
        if _action(recovery_action) != "normal" or prompt is None or task_type in (None, "reconstruct", "analyze"):
            return True
        return True if isinstance(prompt, str) and prompt.strip() else "请输入创意或修改要求 / Empty Kling brief."

    @classmethod
    def check_lazy_status(cls, recovery_action="normal", **kwargs):
        action = _action(recovery_action)
        if action != "normal":
            return ["active_part"] if action == "select_part" and kwargs.get("active_part", 1) is None else []
        needed = []
        def visit(key, value):
            if isinstance(value, tuple) and len(value) == 2 and isinstance(value[1], str):
                if value[0] is None:
                    needed.append(value[1])
            elif key == "reference_images" and isinstance(value, dict):
                for slot, image in value.items():
                    visit(key+"."+slot, image)
            elif value is None:
                needed.append(key)
        for key, value in kwargs.items():
            if key != "reference_images" or value is not None:
                visit(key, value)
        return needed

    @classmethod
    def fingerprint_inputs(cls, recovery_action="normal", color_style_config=MISSING, creator_style_config=MISSING, **kwargs):
        if _action(recovery_action) != "normal":
            return float("nan")
        return consumer_fingerprint(color_style_config, creator_style_config, "normal")

    @classmethod
    def execute(cls, **kwargs):
        action = _action(kwargs.get("recovery_action"))
        if action == "normal":
            return _write(**kwargs)
        saved = recover_outputs(NODE_ID, kwargs.get("recovery_slot", ""), len(OUTS))
        return _node_result(select_saved(saved, kwargs.get("active_part", 1) if action == "select_part" else None))
