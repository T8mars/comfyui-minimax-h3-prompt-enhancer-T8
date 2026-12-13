"""HappyWan's prompt-only ComfyUI node. Video rendering belongs to the partner nodes."""
from __future__ import annotations

import json

from comfy_api.latest import io

from . import nodes as h3
from .case_templates import CASE_TEMPLATE_OPTIONS, NO_CASE_TEMPLATE
from .directional_skills import DIRECTOR_OPTIONS
from .performance_director import PERFORMANCE_MODES, PERFORMANCE_AUTO, T8PerformanceDirectorConfigIO
from .film_workflow import T8CharacterPerformanceBibleIO
from .storyboard_director import T8StoryboardDirectorConfigIO
from .combat_camera import T8CombatCameraConfigIO
from .visual_style_nodes import ColorStyleIO, CreatorStyleIO
from .h3_visual_marker import CONFIG_IO as VisualMarkerConfigIO
from .speech_reference import SpeechReferenceIO
from .local_qwen_runtime import (
    AUTO_MMPROJ, LOCAL_UNLOAD_POLICIES, LOCAL_COMFY_MEMORY_POLICIES,
    LOCAL_THINK_OFF, LOCAL_THINK_OPTIONS, LOCAL_REASONING_OPTIONS, list_gguf_models, list_mmproj_models,
)
from .local_qwen_provider import LOCAL_QWEN_API_MODE
from .provider_config import T8ProviderConfigIO
from .strata_provider import strata_execution
from .completion_recovery import recover_outputs
from .visual_styles import consumer_fingerprint, MISSING

NODE_ID = "HappyWanPromptEnhancerT8"
TASKS = ["auto", "text", "first", "last", "first_last", "reference", "edit", "extend_forward",
         "extend_backward", "extend_both", "bridge", "remix"]
OUTS = ("enhanced_prompt", "generation_settings_json", "media_bindings_json", "segments_json", "enhancement_report_json")
CONFIGS = (
    ("provider_config", T8ProviderConfigIO), ("performance_director_config", T8PerformanceDirectorConfigIO),
    ("character_performance_bible", T8CharacterPerformanceBibleIO), ("storyboard_director_config", T8StoryboardDirectorConfigIO),
    ("combat_camera_config", T8CombatCameraConfigIO), ("color_style_config", ColorStyleIO), ("creator_style_config", CreatorStyleIO),
    ("speech_reference", SpeechReferenceIO), ("visual_marker_config", VisualMarkerConfigIO),
)

def select_saved_part(outputs,part):
    _,settings,bindings,segments,report=outputs
    settings,segments,report=map(json.loads,(settings,segments,report))
    rows=segments["segments"]
    if type(part) is not int or not 1<=part<=len(rows):
        raise ValueError(f"所选段落不存在：保存的方案共 {len(rows)} 段。")
    row=rows[part-1]
    settings["duration"]=row["duration"]
    segments["active_part"]=report["active_part"]=part
    report["selection_source"]="last_completed_plan"
    report["selection_llm_calls"]=0
    encode=lambda data:json.dumps(data,ensure_ascii=False,separators=(",",":"))
    return row["prompt"],encode(settings),bindings,encode(segments),encode(report)

def text_field(name, label, **options):
    return io.String.Input(name, display_name=label, default="", optional=True, multiline=True, dynamic_prompts=False, advanced=True, **options)

def choice(name, label, options, default=None, advanced=False):
    return io.Combo.Input(name, display_name=label, options=list(options), default=default if default is not None else options[0],
                          optional=True, advanced=advanced)

def slots(kind, typ, limit):
    return io.Autogrow.Input("reference_"+({"image":"images","video":"videos","audio":"audios"}[kind]), optional=True,
        template=io.Autogrow.TemplateNames(input=typ.Input("reference_"+kind, lazy=True),
            names=[f"{kind}{i}" for i in range(1,limit+1)], min=0))

def _node_output(outputs):
    return io.NodeOutput(*outputs,ui={"t8_happywan_prompt":[outputs[0]],"t8_happywan_report":[outputs[4]]})

@strata_execution
def _generate_node_output(**values):
    from .happywan_runtime import generate
    return _node_output(generate(values))

class HappyWanPromptEnhancer(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        models=list_gguf_models()
        preferred=next((m for m in models if "Qwen4-35B" in m and "AD-" not in m),models[0])
        schema=io.Schema(node_id=NODE_ID, display_name="HappyWan 提示词增强器（T8）", category="T8/HappyWan",
            description="Prepare HappyWan prompts, settings and independent episode plans; never submits a video task.",
            inputs=[
                slots("image",io.Image,50),slots("video",io.Video,10),slots("audio",io.Audio,10),
                io.String.Input("prompt", display_name="创意 / 编辑指令", default="", multiline=True, dynamic_prompts=False),
                choice("task_type","任务",TASKS),choice("target_model","视频模型",["happywan","happywan-prime"]),
                io.Int.Input("duration_seconds",display_name="总秒数（-1 自动；超过45秒分段）",default=5,min=-1,max=3600),
                io.Int.Input("active_part",display_name="输出段号（非镜数）",default=1,min=1,max=100,
                             tooltip="单段选 1；多段填要导出的段号。镜头数量请填「每段镜数」。"),
                choice("output_language","输出语言",["中文","English"]),choice("director_profile","导演方案",["basic","local_drama","clay"]),
                choice("performance_mode","表情 / 表演",PERFORMANCE_MODES,PERFORMANCE_AUTO),
                choice("api_mode","写词渠道",h3.API_MODES,LOCAL_QWEN_API_MODE),
                choice("local_model","本地 GGUF",models,preferred),choice("local_mmproj","视觉投影器",list_mmproj_models(),AUTO_MMPROJ),
                io.Image.Input("first_frame", optional=True,lazy=True), io.Image.Input("last_frame", optional=True,lazy=True),
                io.Video.Input("source_video",display_name="编辑 / 延长源片",optional=True,lazy=True),
                choice("target_channel","下游格式",["comfy","bailian","runninghub"],advanced=True),
                choice("ratio","画幅",["adaptive","16:9","9:16","1:1","4:3","3:4","21:9"],advanced=True),
                choice("resolution","分辨率",["720P","1080P","480P"],advanced=True),
                io.Boolean.Input("audio",display_name="成片保留音轨",default=True,optional=True,advanced=True),
                io.Boolean.Input("return_last_frame",display_name="建议返回尾帧",default=False,optional=True,advanced=True),
                io.Int.Input("video_seed",display_name="下游视频种子",default=42,min=0,max=2147483647,control_after_generate=False,optional=True,advanced=True),
                io.Int.Input("shot_count",display_name="每段镜头数 / SHOTS（0 自动）",default=0,min=0,max=99,optional=True),
                choice("rewrite_mode","改写力度",["balanced","strict","creative"],advanced=True),
                io.Int.Input("target_chars",display_name="每段目标字数（总字数为 0 时生效）",default=0,min=0,max=25000,optional=True,advanced=True),
                text_field("system_prompt","系统补充"),text_field("constraints","硬约束"),text_field("locked_text","逐行锁定的原文"),
                text_field("reference_context","素材与角色说明 / 上游创作上下文"),text_field("media_roles_json","素材用途 JSON"),
                text_field("edit_scope","授权修改的领域"),text_field("reference_template","参考模板"),text_field("beat_sheet_json","节拍表（中性 JSON）"),
                choice("director_skill","定向创作（T8）",DIRECTOR_OPTIONS,advanced=True),
                choice("case_template","案例机制",CASE_TEMPLATE_OPTIONS,NO_CASE_TEMPLATE,advanced=True),
                choice("creation_mode","动作因果编排",["off","causal"],advanced=True),
                choice("quality_mode","质量流程",["check","off","repair"],advanced=True),
                io.Boolean.Input("include_delivery_plan",display_name="剪辑 / 零剧透封面方案",default=False,optional=True,advanced=True),
                text_field("local_skill_path","已配置的本地导演包"),text_field("official_skill_path","已配置的官方 Skill"),
                choice("media_policy","给写词模型的素材",["visual","description_only"],advanced=True),
                io.Boolean.Input("allow_cloud_media",display_name="允许向云端发送素材（原视频可能含原声）",default=False,optional=True,advanced=True),
                choice("ai_workshop_model","工坊模型",h3.AI_WORKSHOP_MODEL_OPTIONS,advanced=True),
                text_field("custom_model","自定义写词模型"),text_field("openai_base_url","OpenAI 兼容地址"),
                io.String.Input("api_key",optional=True,force_input=True,advanced=True),
                io.Int.Input("local_context_size",display_name="本地上下文",default=16384,min=8192,max=65536,step=4096,optional=True,advanced=True),
                io.Int.Input("local_max_tokens",display_name="本地输出 Token",default=2048,min=256,max=61440,optional=True,advanced=True),
                choice("local_think_mode","本地思考",LOCAL_THINK_OPTIONS,LOCAL_THINK_OFF,True),
                choice("local_reasoning_effort","推理强度",LOCAL_REASONING_OPTIONS,"medium",True),
                io.Float.Input("local_video_sample_fps",display_name="视觉采样 FPS",default=2.0,min=0.25,max=8.0,step=0.25,optional=True,advanced=True),
                choice("local_unload_policy","模型卸载",LOCAL_UNLOAD_POLICIES,advanced=True),
                choice("local_comfy_memory_policy","显存策略",LOCAL_COMFY_MEMORY_POLICIES,advanced=True),
                io.Int.Input("seed",display_name="写词种子",default=0,min=0,max=2147483647,control_after_generate=False,optional=True,advanced=True),
                io.String.Input("recovery_slot",default="",optional=True,advanced=True,socketless=True),
                io.String.Input("recovery_action",default="normal",optional=True,advanced=True,socketless=True),
                *(typ.Input(name,optional=True,lazy=True,advanced=True) for name,typ in CONFIGS),
                # Append the new widget: legacy positional workflows keep the same order.
                io.Int.Input("prompt_count",display_name="提示词条数（0 自动分段）",default=0,min=0,max=100,
                             optional=True,tooltip="每段一条，按总时长均分；0 沿用自动分段。不是同一镜头的多个备选版本。"),
                io.Int.Input("total_chars",display_name="提示词总字数（0 自动）",default=0,min=0,max=25000,
                             optional=True,tooltip="全部提示词正文的目标字符数，多条均分。总字数优先于高级设置中的每段目标。不硬截断。"),
            ],outputs=[io.String.Output(display_name=name) for name in OUTS])
        # Restore only needs the recovery key; do not execute an upstream writer
        # even if it is connected to the main prompt or an ordinary widget.
        for port in schema.inputs:
            if port.id not in {"recovery_slot","recovery_action","reference_images","reference_videos","reference_audios"}:
                port.lazy=True
        return schema

    @classmethod
    def validate_inputs(cls, **kwargs):
        # Connected STRING and other computed sockets are unresolved here.
        return True

    @classmethod
    def check_lazy_status(cls, recovery_action="normal", **kwargs):
        if recovery_action=="restore_last":
            return []
        if recovery_action=="select_part":
            return ["active_part"] if "active_part" in kwargs and kwargs["active_part"] is None else []
        groups=("reference_images","reference_videos","reference_audios")
        needed=[k for k,v in kwargs.items() if v is None and k not in groups]
        def unresolved(value, path):
            if isinstance(value, tuple) and len(value)==2 and isinstance(value[1],str):
                if value[0] is None:
                    needed.append(value[1])  # host supplies the original flattened link key
            elif isinstance(value,dict):
                for sub, item in value.items():
                    unresolved(item,f"{path}.{sub}")
            elif value is None:
                needed.append(path)
        for key in groups:
            if key in kwargs:
                unresolved(kwargs[key],key)
        return needed

    @classmethod
    def fingerprint_inputs(cls, recovery_action="normal", color_style_config=MISSING, creator_style_config=MISSING, **kwargs):
        # Recovery is mutable node-scoped RAM. Ordinary queues reuse Comfy's
        # input/seed cache; adding a downstream sink must not buy another draft.
        if recovery_action in {"restore_last","select_part"}:
            return float("nan")
        return consumer_fingerprint(color_style_config,creator_style_config,recovery_action)

    @classmethod
    def execute(cls, **kwargs):
        action=kwargs.get("recovery_action","normal")
        if action in {"restore_last","select_part"}:
            outputs=recover_outputs(NODE_ID,kwargs.get("recovery_slot",""),5)
            if action=="select_part":
                outputs=select_saved_part(outputs,kwargs.get("active_part",1))
        elif action=="normal":
            return _generate_node_output(**kwargs)
        else:
            raise ValueError("Unknown HappyWan recovery action")
        return _node_output(outputs)
