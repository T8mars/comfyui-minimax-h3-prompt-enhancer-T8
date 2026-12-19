import { app } from "../../scripts/app.js";
import { addCaseTemplateUI, serializedCaseTemplateValue } from "./case_template_ui.js";
import { addOfficialPresetUI } from "./official_preset_previews.js";
import {
    copyLocalModelDirectory,
    openLlamaCppPythonWheels,
    showLocalQwenStatus,
} from "./local_qwen_status.js";
import { showRedactedDiagnostics } from "./diagnostics_viewer.mjs";
import { showProviderCapability } from "./provider_capability_ui.mjs";
import { addCompletionRecoveryButton } from "./completion_recovery_ui.mjs";
import { api } from "../../scripts/api.js";
import { checkH3PreviewQueue, queueH3TextPreview } from "./h3_text_preview.mjs";
import { RECOVERY_SLOT_PROPERTY } from "./completion_recovery_core.mjs";
import { ensureAcrossGraphs, ensureWorkflowOwner } from "./h3_image_ui.mjs";
import { addDirectionalSkillUI, directionalSkillId, directionalSkillLabel, isDirectionalSkillEnabled } from "./h3_directional_skill_ui.mjs";
import { addQualityUI, qualityLabel, creationLabel } from "./h3_quality_ui.mjs";
import {
    bindOpenAIProviderPersistence,
    alignLinkedWidgets,
    visitLinkedWidgets,
    expandNamedWidgetValues,
    namedWidgetValueMap,
    restoreOpenAIProviderState,
    restoreNamedWidgetValues,
    serializedOpenAIProviderState,
    serializeOpenAIProviderState,
    serializeNamedWidgetValues,
    syncNamedWidgetSerialization,
} from "./widget_state.mjs";


const NODE_ID = "MiniMaxH3PromptEnhancerT8";
const OWNER_PROPERTY = "t8_h3_video_workflow_owner_v1";
const SIGN_UP_URL = "https://api.seedance.nz/sign-up?aff=5f4w";
const AI_WORKSHOP_SIGN_UP_URL = "https://ai.t8star.org/register?aff=dP7j";
const LOCAL_SKILL_BUNDLE_URL = "https://github.com/T8mars/minimax-h3-prompt-skill-T8";
const SEEDANCE_API_MODE = "贞贞平价小屋（推荐）";
const AI_WORKSHOP_API_MODE = "贞贞的AI工坊（图片/视频）";
const OPENAI_API_MODE = "OpenAI兼容接口（备用）";
const LOCAL_QWEN_API_MODE = "本地 GGUF（llama.cpp / Qwen，离线）";
const LEGACY_LOCAL_QWEN_API_MODE = "本地 Qwen3.8-27B（GGUF，离线）";
const isLocalApiMode = (value) => [LOCAL_QWEN_API_MODE, LEGACY_LOCAL_QWEN_API_MODE].includes(value);
const AI_WORKSHOP_DEFAULT_MODEL = "gemini-3.5-flash";
const CUSTOM_MODEL_OPTION = "Custom（自定义）";
const AUTO_SHOT_COUNT = "AUTO（系统自动判断）";
const SHOT_COUNT_OPTIONS = [AUTO_SHOT_COUNT, ...Array.from({ length: 20 }, (_, index) => String(index + 1))];
const COMPAT_SKILL_PROFILE = "现有兼容（保留中英文）";
const STRICT_SKILL_PROFILE = "官方 Skill 严格（全英文协议）";
const OFFICIAL_SKILL_PROFILES = [COMPAT_SKILL_PROFILE, STRICT_SKILL_PROFILE];
const NO_CREATIVE_PRESET = "无（仅核心规则）";
const NO_CASE_TEMPLATE = "无（不使用 T8 案例）";
const MV_CREATIVE_PRESET = "音乐 MV 动态字幕（官方）";
const LEGACY_MV_CREATIVE_PRESET = "MV / 歌词贴字";
const CREATIVE_PRESET_OPTIONS = [
    NO_CREATIVE_PRESET,
    "AUTO（根据意图判断）",
    "极简产品广告",
    "3D 动画短片",
    "品牌宣传短片",
    MV_CREATIVE_PRESET,
    "双人合作游戏开场",
    "纸拼贴讲解",
    "立体纸艺停格讲解",
    "手绘实拍融合",
];
const MV_PROMPT_PLACEHOLDER = [
    "MV类型/音乐类型/视觉风格：",
    "歌词原文（逐字锁定，可空）：",
    "无歌词时：器乐 / 允许生成原创歌词",
    "演唱者或离屏人声：",
    "已知 BPM、歌词时间点或节拍事件（可空，节点不分析音频）：",
    "目标平台/画幅（可空）：",
    "字体包装与禁止项：",
].join("\n");
const MV_PROMPT_TOOLTIP = "官方 music-video-subtitle-generator v0.6.6：基础提示词可按占位模板填写。用户歌词会逐字锁定；只有明确写出“允许生成原创歌词”时才会补写短篇原创歌词。器乐、纯文字或离屏人声 MV 可以不填写演唱者。";
const MV_REFERENCE_CONTEXT_TOOLTIP = "MV 参考角色映射示例：<Picture 1>=人物外观；<Picture 2>=场景与灯光；<Picture 3>=字体包装，只参考字体、版式和动效，不参考人物与场景。";
const MV_CONSTRAINTS_TOOLTIP = "MV 硬性要求示例：不增加歌词；不遮挡眼睛与关键口型；不用淡入淡出；固定保留指定服装或场景。";
const MV_TEMPLATE_TOOLTIP = "仅迁移模板的镜头组织、节奏、运镜、转场和视觉语法；模板人物、歌词、BPM、标题、剧情和镜头数不会覆盖用户内容。";

const TASK_TYPE_LABELS = {
    T2VA: "T2VA（文生音视频）",
    I2VA: "I2VA（首帧图生音视频）",
    FL2VA: "FL2VA（首尾帧生音视频）",
    L2VA: "L2VA（尾帧图生音视频）",
    Ref2VA: "Ref2VA（参考图/视频生音视频）",
    Hybrid: "Hybrid（关键帧+参考混合生成）",
};
const LEGACY_UI_VALUES = new Set(["展开", "收起", "提交当前工作流", "打开 Seedance 注册页面"]);
const API_KEY_PATTERN = /^sk-[A-Za-z0-9_-]{16,}$/;
const SERIALIZED_WIDGET_NAMES = [
    "prompt",
    "task_type",
    "duration_seconds",
    "shot_count",
    "rewrite_mode",
    "description_word_target",
    "output_language",
    "prompt_mode",
    "official_skill_profile",
    "creative_preset",
    "case_template",
    "api_mode",
    "ai_workshop_model",
    "custom_model",
    "reference_context",
    "constraints",
    "api_key",
    "reference_template",
    "openai_base_url",
    "openai_video_urls",
    "seed",
    "control_after_generate",
    "local_model",
    "local_mmproj",
    "local_context_size",
    "local_max_tokens",
    "local_think_mode",
    "local_reasoning_effort",
    "local_video_sample_fps",
    "local_unload_policy",
    "local_comfy_memory_policy",
    "relay_mode",
    "relay_event_count",
    "relay_duration_seconds",
    "relay_time_ranges",
    "director_skill",
    "quality_mode",
    "creation_mode",
];
const LOCAL_WIDGET_DEFAULTS = {
    local_model: "Qwen3.8-27B-Q4_K_M.gguf",
    local_mmproj: "mmproj-F16.gguf",
    local_context_size: 32768,
    local_max_tokens: 16384,
    local_think_mode: "关闭（推荐，速度优先）",
    local_reasoning_effort: "medium",
    local_video_sample_fps: 2.0,
    local_unload_policy: "执行后卸载（推荐）",
    local_comfy_memory_policy: "AUTO（显存不足时释放）",
    relay_mode: "普通增强 / Normal",
    relay_event_count: 0,
    relay_duration_seconds: 0,
    relay_time_ranges: "",
    director_skill: "关闭 / Off",
    quality_mode: "保持原样 / Off",
    creation_mode: "原有编排 / Original",
};


function setWidgetVisible(widget, visible) {
    // A shared Strata route masks these rows even if Advanced is toggled
    // or a workflow restores a different fallback mode underneath it.
    if (widget.t8StrataHiddenState) return;
    // A linked conversion belongs to the host, not this visibility toggle.
    if (widget.origType && widget.type?.startsWith("converted-widget")) return;
    if (!("t8OriginalType" in widget)) {
        widget.t8OriginalType = widget.type;
        widget.t8OriginalComputeSize = widget.computeSize;
        widget.t8OriginalDisplay = widget.element?.style.display || "";
        widget.t8OriginalHidden = Boolean(widget.hidden);
    }

    // Vue renders converted-widget as a socket, even for a hidden combo.
    if (!widget.visibility) widget.type = visible ? widget.t8OriginalType : "converted-widget";
    widget.computeSize = visible ? widget.t8OriginalComputeSize : () => [0, -4];
    widget.hidden = visible ? widget.t8OriginalHidden : true;
    if (widget.element) {
        widget.element.dataset.shouldHide = visible ? "false" : "true";
        widget.element.style.display = visible ? widget.t8OriginalDisplay : "none";
        widget.element.hidden = !visible;
    }
}


function resizeNode(node) {
    const apply = () => {
        for (const widget of node.widgets || []) {
            if (widget.element) delete widget.computedHeight;
        }
        node.setSize([node.size[0], node.computeSize()[1]]);
        node.setDirtyCanvas(true, true);
        app.canvas?.setDirty?.(true, true);
    };
    requestAnimationFrame(() => {
        apply();
        requestAnimationFrame(apply);
    });
}


function isApiKeyLinked(node) {
    const input = node.inputs?.find((item) => item.name === "api_key" || item.widget?.name === "api_key");
    return input?.link != null;
}


function normalizeChoice(widget, options, fallback) {
    if (widget && !options.includes(widget.value)) widget.value = fallback;
}


function setTextWidgetValue(widget, value) {
    if (!widget) return;
    widget.value = value;
    const input = widget.inputEl
        || (widget.element?.matches?.("textarea, input") ? widget.element : null)
        || widget.element?.querySelector?.("textarea, input");
    if (input) input.value = value;
}


function getWidgetInput(widget) {
    return widget?.inputEl
        || (widget?.element?.matches?.("textarea, input") ? widget.element : null)
        || widget?.element?.querySelector?.("textarea, input")
        || null;
}


function addMvPresetBehavior(node, presetWidget, promptWidget, referenceContextWidget, constraintsWidget, templateWidget) {
    const tracked = [
        [promptWidget, MV_PROMPT_TOOLTIP, MV_PROMPT_PLACEHOLDER],
        [referenceContextWidget, MV_REFERENCE_CONTEXT_TOOLTIP, ""],
        [constraintsWidget, MV_CONSTRAINTS_TOOLTIP, ""],
        [templateWidget, MV_TEMPLATE_TOOLTIP, ""],
    ].filter(([widget]) => Boolean(widget));

    for (const [widget] of tracked) {
        if (!("t8MvOriginalTooltip" in widget)) widget.t8MvOriginalTooltip = widget.tooltip || "";
    }

    const update = (preset = presetWidget.value) => {
        const isMv = preset === MV_CREATIVE_PRESET && !isDirectionalSkillEnabled(node.widgets?.find((widget) => widget.name === "director_skill")?.value);
        for (const [widget, mvTooltip, mvPlaceholder] of tracked) {
            widget.tooltip = isMv ? mvTooltip : widget.t8MvOriginalTooltip;
            const input = getWidgetInput(widget);
            if (!input) continue;
            if (!("t8MvOriginalPlaceholder" in widget)) {
                widget.t8MvOriginalPlaceholder = input.placeholder || "";
            }
            input.placeholder = isMv && mvPlaceholder ? mvPlaceholder : widget.t8MvOriginalPlaceholder;
            input.title = widget.tooltip;
        }
        node.setDirtyCanvas(true, true);
    };

    const originalCallback = presetWidget.callback;
    presetWidget.callback = function (value) {
        originalCallback?.apply(this, arguments);
        update(value);
    };
    node.t8UpdateMvPreset = update;
    update();
    requestAnimationFrame(() => update());
}


// Modern LiteGraph tracks the canvas and the Vue/panel tiers separately.
function useInlineVisibility(widget) {
    widget.advanced = false;
    if (widget.options?.advanced) widget.options.advanced = false;
}


function addAdvancedToggle(node, widgets, modeWidget, localWidgets) {
    let expanded = false;
    const selectors = localWidgets.filter((w) => w.name === "local_model" || w.name === "local_mmproj");
    const tuning = localWidgets.filter((w) => !selectors.includes(w));
    // One in-node switch owns these rows, not a second fold at the node footer.
    for (const widget of [...localWidgets, ...widgets]) useInlineVisibility(widget);
    // Vue snaps numeric edits relative to min. With 256 + n*1024 a typed
    // 4096 became 4352; even a 256-step grid changes 5000 to 5120.
    const tokens = tuning.find((w) => w.name === "local_max_tokens")?.options;
    if (tokens?.min === 256 && (tokens.step2 === 1024 || tokens.step === 10240)) {
        tokens.step2 = 1;
        tokens.step = 10;
    }
    const toggle = node.addWidget(
        "button",
        "⚙️ 高级选项（可选）",
        "展开",
        () => {
            expanded = !expanded;
            update();
            resizeNode(node);
        },
        { serialize: false },
    );
    toggle.serializeValue = () => undefined;

    // Only change display order. Keep the original widget instances and the
    // published 38-value save layout in SERIALIZED_WIDGET_NAMES.
    if (modeWidget) {
        const cloud = node.widgets.filter((w) =>
            ["ai_workshop_model", "custom_model", "openai_base_url", "openai_video_urls"].includes(w.name));
        const group = [...selectors, ...cloud, toggle, ...tuning, ...widgets];
        const rest = node.widgets.filter((w) => !group.includes(w));
        rest.splice(rest.indexOf(modeWidget) + 1, 0, ...group);
        node.widgets.splice(0, node.widgets.length, ...rest);
    }
    const update = (mode = modeWidget?.value) => {
        const local = isLocalApiMode(mode);
        const label = local ? "GGUF 高级设置 / Advanced" : "⚙️ 高级选项（可选）";
        toggle.label = (expanded ? "▼ " : "▶ ") + label;
        toggle.value = expanded ? "收起" : "展开";
        for (const widget of selectors) setWidgetVisible(widget, local);
        for (const widget of tuning) setWidgetVisible(widget, local && expanded);
        for (const widget of widgets) setWidgetVisible(widget, expanded);
    };
    node.t8UpdateAdvanced = update;
    update();
}


function addReferenceTemplateBehavior(node, modeWidget, templateWidget) {
    const update = (mode = modeWidget.value) => {
        if (LEGACY_UI_VALUES.has(String(templateWidget.value || "").trim())) {
            setTextWidgetValue(templateWidget, "");
        }
        setWidgetVisible(templateWidget, mode === "参考模板融合" && !isDirectionalSkillEnabled(node.widgets?.find((widget) => widget.name === "director_skill")?.value));
        resizeNode(node);
    };
    const originalCallback = modeWidget.callback;
    modeWidget.callback = function (value) {
        originalCallback?.apply(this, arguments);
        update(value);
    };
    node.t8UpdateReferenceTemplate = update;
    update();
}


function addApiModeBehavior(node, modeWidget, baseUrlWidget, videoUrlsWidget, modelWidget, customModelWidget) {
    // Native combos may announce the next selection before committing .value.
    const updateModel = (mode = modeWidget.value, model = modelWidget.value) => {
        const workshop = mode === AI_WORKSHOP_API_MODE;
        const compatible = mode === OPENAI_API_MODE;
        setWidgetVisible(modelWidget, workshop);
        setWidgetVisible(customModelWidget, compatible || (workshop && model === CUSTOM_MODEL_OPTION));
        customModelWidget.label = compatible ? "OpenAI 模型 ID（必填）" : "AI工坊自定义模型 ID";
    };
    const originalModelCallback = modelWidget.callback;
    modelWidget.callback = function (value) {
        originalModelCallback?.apply(this, arguments);
        updateModel(modeWidget.value, value);
        resizeNode(node);
    };
    const update = (mode = modeWidget.value) => {
        for (const widget of [baseUrlWidget, videoUrlsWidget]) {
            if (LEGACY_UI_VALUES.has(String(widget.value || "").trim())) setTextWidgetValue(widget, "");
        }
        const compatible = mode === OPENAI_API_MODE;
        const local = isLocalApiMode(mode);
        baseUrlWidget.label = "OpenAI Base URL";
        videoUrlsWidget.label = "视频素材 URL（可选，每行一个）";
        setWidgetVisible(baseUrlWidget, compatible);
        setWidgetVisible(videoUrlsWidget, compatible);
        node.t8UpdateAdvanced(mode);
        updateModel(mode);
        const cloud = !local && mode !== "Strata 本地服务（桥接）";
        if (node.t8SignUpWidget) {
            setWidgetVisible(node.t8SignUpWidget, cloud && !compatible);
            const signupLabel = mode === AI_WORKSHOP_API_MODE
                ? "🔑 获取 AI 工坊 API Key"
                : "🔑 获取贞贞 API Key";
            node.t8SignUpWidget.label = signupLabel;
            node.t8SignUpWidget.name = signupLabel;
        }
        if (node.t8ApiKeySecureWidget) setWidgetVisible(node.t8ApiKeySecureWidget, cloud);
        if (node.t8LocalQwenStatusWidget) setWidgetVisible(node.t8LocalQwenStatusWidget, local);
        node.t8UpdateApiKeyPlaceholder?.(mode);
        resizeNode(node);
    };
    const originalCallback = modeWidget.callback;
    modeWidget.callback = function (value) {
        originalCallback?.apply(this, arguments);
        update(value);
    };
    node.t8UpdateApiMode = update;
    update();
}


function addApiKeyWidget(node, sourceWidget, apiModeWidget) {
    const container = document.createElement("div");
    container.style.cssText = [
        "display:flex",
        "flex-direction:column",
        "gap:6px",
        "width:100%",
    ].join(";");

    const inputRow = document.createElement("div");
    inputRow.style.cssText = [
        "display:flex",
        "align-items:center",
        "gap:6px",
        "width:100%",
        "height:30px",
    ].join(";");

    const input = document.createElement("input");
    input.type = "password";
    const updatePlaceholder = (mode = apiModeWidget?.value) => {
        if (isApiKeyLinked(node)) {
            input.placeholder = "已连接外部 API Key STRING（连接值优先生效）";
        } else if (mode === OPENAI_API_MODE) {
            input.placeholder = "OpenAI兼容 API Key（输入后保存到工作流）";
        } else if (mode === AI_WORKSHOP_API_MODE) {
            input.placeholder = "AI 工坊 API Key（输入后保存到工作流）";
        } else if (isLocalApiMode(mode)) {
            input.placeholder = "本地模式不需要 API Key";
        } else {
            input.placeholder = "贞贞 API Key（输入后保存到工作流）";
        }
    };
    node.t8UpdateApiKeyPlaceholder = updatePlaceholder;
    updatePlaceholder();
    input.autocomplete = "new-password";
    input.spellcheck = false;
    input.style.cssText = [
        "flex:1",
        "min-width:0",
        "height:28px",
        "box-sizing:border-box",
        "border:1px solid var(--border-color, #555)",
        "border-radius:6px",
        "background:var(--comfy-input-bg, #1f1f1f)",
        "color:var(--input-text, #ddd)",
        "padding:0 9px",
    ].join(";");

    const reveal = document.createElement("button");
    reveal.type = "button";
    reveal.textContent = "显示";
    reveal.title = "显示或隐藏 API Key";
    reveal.style.cssText = [
        "height:28px",
        "padding:0 9px",
        "border:1px solid var(--border-color, #555)",
        "border-radius:6px",
        "background:var(--comfy-input-bg, #2a2a2a)",
        "color:var(--input-text, #ddd)",
        "cursor:pointer",
    ].join(";");
    reveal.onclick = () => {
        const show = input.type === "password";
        input.type = show ? "text" : "password";
        reveal.textContent = show ? "隐藏" : "显示";
    };

    inputRow.append(input, reveal);

    const actionRow = document.createElement("div");
    actionRow.style.cssText = [
        "display:flex",
        "gap:6px",
        "width:100%",
        "height:28px",
    ].join(";");

    const save = document.createElement("button");
    save.type = "button";
    save.textContent = "💾 保存到工作流";
    save.title = "API Key 将写入工作流 JSON，分享前请清空";

    const clear = document.createElement("button");
    clear.type = "button";
    clear.textContent = "清空";
    clear.title = "从输入框和工作流中删除 API Key";

    for (const button of [save, clear]) {
        button.style.cssText = [
            "flex:1",
            "height:28px",
            "border:1px solid var(--border-color, #555)",
            "border-radius:6px",
            "background:var(--comfy-input-bg, #2a2a2a)",
            "color:var(--input-text, #ddd)",
            "cursor:pointer",
        ].join(";");
    }
    actionRow.append(save, clear);
    container.append(inputRow, actionRow);

    let value = String(sourceWidget.value || "");
    if (LEGACY_UI_VALUES.has(value.trim())) value = "";
    Object.defineProperty(sourceWidget, "value", {
        configurable: true,
        get() {
            return value;
        },
        set(nextValue) {
            const next = String(nextValue || "");
            value = LEGACY_UI_VALUES.has(next.trim()) ? "" : next;
            input.value = value;
        },
    });
    input.value = value;
    input.addEventListener("input", () => {
        save.textContent = "💾 保存到工作流";
        node.setDirtyCanvas(true, true);
    });

    const commit = () => {
        if (isApiKeyLinked(node)) {
            updateConnectionState();
            return;
        }
        sourceWidget.value = input.value.trim();
        sourceWidget.callback?.(sourceWidget.value);
        node.graph?.change?.();
        node.setDirtyCanvas(true, true);
        save.textContent = "✓ 已保存到工作流";
    };
    save.onclick = commit;
    clear.onclick = () => {
        input.value = "";
        sourceWidget.value = "";
        sourceWidget.callback?.(sourceWidget.value);
        node.graph?.change?.();
        node.setDirtyCanvas(true, true);
        save.textContent = "💾 保存到工作流";
    };
    node.t8CommitApiKey = commit;

    const updateConnectionState = () => {
        const linked = isApiKeyLinked(node);
        input.disabled = linked;
        reveal.disabled = linked;
        save.disabled = linked;
        input.title = linked
            ? "当前使用 api_key 插口连接的外部 STRING；下方工作流密钥不会覆盖连接值。"
            : "可在此输入 API Key，并选择是否保存到工作流。";
        save.textContent = linked ? "✓ 外部 STRING 已连接" : "💾 保存到工作流";
        updatePlaceholder();
    };
    node.t8UpdateApiKeyConnection = updateConnectionState;
    updateConnectionState();

    setWidgetVisible(sourceWidget, false);
    const secureWidget = node.addDOMWidget("seedance_api_key_secure", "custom", container, {
        getValue: () => "",
        setValue: () => {},
        getMinHeight: () => 78,
        getMaxHeight: () => 78,
        hideOnZoom: false,
        serialize: false,
        beforeResize() {
            delete this.width;
        },
        afterResize(resizedNode) {
            delete this.width;
            resizedNode.setDirtyCanvas(true, true);
        },
        onDraw(widget) {
            if (!("width" in widget)) return;
            delete widget.width;
        },
    });
    delete secureWidget.width;
    secureWidget.serializeValue = () => undefined;
    node.t8ApiKeySecureWidget = secureWidget;
}


export function configureRelayWidgets(node) {
    const mode = node.widgets?.find((widget) => widget.name === "relay_mode");
    const controls = ["relay_event_count", "relay_duration_seconds", "relay_time_ranges"]
        .map((name) => node.widgets?.find((widget) => widget.name === name)).filter(Boolean);
    node.t8UpdateRelayMode = (value = mode?.value) => {
        const enabled = value === "Prompt Relay 编排";
        for (const widget of controls) setWidgetVisible(widget, enabled);
    };
    if (mode) {
        mode.tooltip = "普通增强保持原功能。Relay 输出接 Plan 的 global/local/time + length，timing_mode=seconds；不要同时连接 typed events。通常一次创作；语言和格式纠正各可能额外一次。";
        const callback = mode.callback;
        mode.callback = (...args) => {
            callback?.apply(mode, args);
            node.t8UpdateRelayMode(args[0]);
            resizeNode(node);
        };
    }
    node.t8UpdateRelayMode();
}

// Linked GGUF inputs can be absent from the saved array. Identify the
// published layout by typed anchors, not length: 36 can mean a director
// workflow or a current workflow missing both selectors.
const VIDEO_NUMBERS = {
    duration_seconds: 5, description_word_target: 0, seed: 0,
    local_context_size: 32768, local_max_tokens: 16384, local_video_sample_fps: 2,
    relay_event_count: 0, relay_duration_seconds: 0,
};

function fitsVideoField(name, value) {
    // Native Vue writes null for a socket-only API key even when disconnected.
    if (name === "api_key" && value === null) return true;
    if (Object.hasOwn(VIDEO_NUMBERS, name)) return Number.isFinite(value);
    if (name === "api_mode") return [SEEDANCE_API_MODE, AI_WORKSHOP_API_MODE, OPENAI_API_MODE,
        LOCAL_QWEN_API_MODE, LEGACY_LOCAL_QWEN_API_MODE, "Strata 本地服务（桥接）"].includes(value);
    if (name === "control_after_generate") return ["fixed", "randomize", "increment", "decrement"].includes(value);
    if (name === "relay_mode") return ["普通增强 / Normal", "Prompt Relay 编排"].includes(value);
    return typeof value === "string";
}

function linkedVideoValues(saved, literals) {
    const raw = saved?.widgets_values;
    if (!Array.isArray(raw) || !Array.isArray(saved.inputs)
        || (raw.length === SERIALIZED_WIDGET_NAMES.length && !raw.includes(null))) return raw;
    const pins = new Map();
    for (const pin of saved.inputs) {
        const name = pin?.widget?.name || pin?.name;
        if (pin?.link != null && SERIALIZED_WIDGET_NAMES.includes(name)) pins.set(name, pin.link);
    }
    const typed = name => name.startsWith("local_") || Object.hasOwn(VIDEO_NUMBERS, name);
    if (![...pins.keys()].some(typed)) return raw;
    const text = ["prompt", "reference_context", "constraints", "api_key", "reference_template", "relay_time_ranges"];
    const linked = new Set([...pins.keys()].filter(name => typed(name) || text.includes(name)));
    for (const length of [38, 36, 35, 31]) {
        const order = SERIALIZED_WIDGET_NAMES.slice(0, length);
        const row = alignLinkedWidgets(order, raw, linked, fitsVideoField);
        if (!row) continue;
        const named = saved.widgets_values_named;
        const aligned = named && row.every((v, i) => v === null || named[order[i]] === v);
        return row.map((v, i) => {
            const name = order[i];
            // Keep external STRING values on their links. Never copy a
            // primitive API key or other linked text into the saved fields.
            if (v !== null || !typed(name)) return v;
            const literal = literals?.get(pins.get(name));
            if (fitsVideoField(name, literal)) return literal;
            if (aligned && fitsVideoField(name, named[name])) return named[name];
            if (name === "local_mmproj") return "AUTO（自动匹配）";
            return VIDEO_NUMBERS[name] ?? LOCAL_WIDGET_DEFAULTS[name];
        });
    }
    return raw;
}

app.registerExtension({
    name: "T8.MiniMaxH3PromptEnhancer",

    beforeConfigureGraph(data) {
        visitLinkedWidgets(data, NODE_ID, (saved, literals) => {
            const values = linkedVideoValues(saved, literals);
            if (values !== saved.widgets_values) saved.widgets_values = values;
        });
    },

    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData.name !== NODE_ID) return;

        const originalOnNodeCreated = nodeType.prototype.onNodeCreated;
        const originalOnConfigure = nodeType.prototype.onConfigure;
        const originalOnSerialize = nodeType.prototype.onSerialize;
        const originalOnConnectionsChange = nodeType.prototype.onConnectionsChange;
        nodeType.prototype.onNodeCreated = function () {
            originalOnNodeCreated?.apply(this, arguments);

            const promptWidget = this.widgets?.find((widget) => widget.name === "prompt");
            const outputLanguageWidget = this.widgets?.find((widget) => widget.name === "output_language");
            const rewriteModeWidget = this.widgets?.find((widget) => widget.name === "rewrite_mode");
            const taskTypeWidget = this.widgets?.find((widget) => widget.name === "task_type");
            const shotCountWidget = this.widgets?.find((widget) => widget.name === "shot_count");
            const promptModeWidget = this.widgets?.find((widget) => widget.name === "prompt_mode");
            const officialSkillProfileWidget = this.widgets?.find((widget) => widget.name === "official_skill_profile");
            const creativePresetWidget = this.widgets?.find((widget) => widget.name === "creative_preset");
            const caseTemplateWidget = this.widgets?.find((widget) => widget.name === "case_template");
            const directorSkillWidget = this.widgets?.find((widget) => widget.name === "director_skill");
            const referenceTemplateWidget = this.widgets?.find((widget) => widget.name === "reference_template");
            const referenceContextWidget = this.widgets?.find((widget) => widget.name === "reference_context");
            const constraintsWidget = this.widgets?.find((widget) => widget.name === "constraints");
            const apiKeyWidget = this.widgets?.find((widget) => widget.name === "api_key");
            const apiModeWidget = this.widgets?.find((widget) => widget.name === "api_mode");
            const aiWorkshopModelWidget = this.widgets?.find((widget) => widget.name === "ai_workshop_model");
            const customModelWidget = this.widgets?.find((widget) => widget.name === "custom_model");
            const openaiBaseUrlWidget = this.widgets?.find((widget) => widget.name === "openai_base_url");
            const openaiVideoUrlsWidget = this.widgets?.find((widget) => widget.name === "openai_video_urls");
            const seedWidget = this.widgets?.find((widget) => widget.name === "seed");
            configureRelayWidgets(this);
            addQualityUI(this);
            const localWidgets = [
                "local_model", "local_mmproj", "local_context_size", "local_max_tokens",
                "local_think_mode", "local_reasoning_effort", "local_video_sample_fps",
                "local_unload_policy", "local_comfy_memory_policy",
            ].map((name) => this.widgets?.find((widget) => widget.name === name)).filter(Boolean);
            bindOpenAIProviderPersistence(this, openaiBaseUrlWidget, customModelWidget);
            const seedControlWidget = seedWidget?.linkedWidgets?.[0]
                || this.widgets?.find((widget) => widget.name === "control_after_generate");
            if (seedControlWidget) {
                seedControlWidget.label = "种子状态（运行后）";
                seedControlWidget.tooltip = "fixed 固定；randomize 随机；increment 递增；decrement 递减。";
            }
            if (rewriteModeWidget) {
                rewriteModeWidget.tooltip = "改写模式只控制扩写幅度：strict 最保守，balanced 平衡补全，creative 更具创造性；它不控制官方协议语言。";
            }
            if (officialSkillProfileWidget) {
                officialSkillProfileWidget.label = "H3 核心写作 Skill（始终启用）";
                officialSkillProfileWidget.tooltip = "官方 9 个 Skill = 1 个始终启用的 H3 核心写作 Skill + 8 个可选场景 Skill。这里控制核心规范的输出协议：兼容模式服从中文/English，严格模式强制英文说明；它不等同于改写模式 strict。";
            }
            if (creativePresetWidget) {
                creativePresetWidget.label = "MiniMax 官方场景 Skill（8 个可选）";
                creativePresetWidget.tooltip = "选择一个官方场景 Skill 后，节点下方会显示用途、推荐输入、结构锚点、官方 GIF 与来源；GIF 不会发送给 LLM。选择 T8 非官方模板时，T8 模板优先，本项暂不生效。";
            }

            this.t8IsT8CaseTemplateActive = () => {
                const value = String(caseTemplateWidget?.value || "").trim();
                return isDirectionalSkillEnabled(directorSkillWidget?.value) || Boolean(value && value !== NO_CASE_TEMPLATE);
            };
            this.t8UpdateSkillPriority = () => {
                if (!creativePresetWidget) return;
                const directionalActive = isDirectionalSkillEnabled(directorSkillWidget?.value);
                const t8Active = this.t8IsT8CaseTemplateActive();
                creativePresetWidget.label = directionalActive
                    ? "MiniMax 官方场景 Skill（定向技能优先，当前停用）"
                    : t8Active
                    ? "MiniMax 官方场景 Skill（T8 优先，当前停用）"
                    : "MiniMax 官方场景 Skill（8 个可选）";
                creativePresetWidget.tooltip = directionalActive
                    ? "当前使用独立定向创作 Skill；官方场景选择已保留，关闭定向技能后恢复。H3 核心格式仍生效。"
                    : t8Active
                    ? "已选择 T8 非官方模板：本次只应用 T8 模板，8 个可选官方场景 Skill（包括 AUTO）暂不生效；H3 核心写作 Skill 仍始终启用。取消 T8 模板后，本项自动恢复。"
                    : "选择一个官方场景 Skill 后，节点下方会显示用途、推荐输入、结构锚点、官方 GIF 与来源；GIF 不会发送给 LLM。选择 T8 非官方模板时，T8 模板优先，本项暂不生效。";
                this.t8UpdateOfficialPreset?.();
                if (directionalActive) this.t8UpdateCaseTemplate?.(NO_CASE_TEMPLATE);
                this.t8UpdateDirectionalSkill?.();
                this.setDirtyCanvas?.(true, true);
            };

            if (promptModeWidget && referenceTemplateWidget) {
                addReferenceTemplateBehavior(this, promptModeWidget, referenceTemplateWidget);
            }
            const advancedWidgets = [referenceContextWidget, constraintsWidget].filter(Boolean);
            addAdvancedToggle(this, advancedWidgets, apiModeWidget, localWidgets);
            if (apiModeWidget && openaiBaseUrlWidget && openaiVideoUrlsWidget && aiWorkshopModelWidget && customModelWidget) {
                addApiModeBehavior(
                    this, apiModeWidget, openaiBaseUrlWidget, openaiVideoUrlsWidget,
                    aiWorkshopModelWidget, customModelWidget,
                );
            }
            if (creativePresetWidget && promptWidget) {
                addMvPresetBehavior(this, creativePresetWidget, promptWidget, referenceContextWidget, constraintsWidget, referenceTemplateWidget);
            }
            this.t8NormalizePromptOptions = () => {
                if (["hybrid", "Hybrid — 关键帧+参考混合生成"].includes(taskTypeWidget?.value)) taskTypeWidget.value = TASK_TYPE_LABELS.Hybrid;
                if (TASK_TYPE_LABELS[taskTypeWidget?.value]) taskTypeWidget.value = TASK_TYPE_LABELS[taskTypeWidget.value];
                normalizeChoice(taskTypeWidget, Object.values(TASK_TYPE_LABELS), TASK_TYPE_LABELS.T2VA);
                normalizeChoice(shotCountWidget, SHOT_COUNT_OPTIONS, AUTO_SHOT_COUNT);
                normalizeChoice(outputLanguageWidget, ["中文", "English"], "中文");
                normalizeChoice(promptModeWidget, ["官方增强", "参考模板融合"], "官方增强");
                normalizeChoice(officialSkillProfileWidget, OFFICIAL_SKILL_PROFILES, COMPAT_SKILL_PROFILE);
                if (creativePresetWidget?.value === LEGACY_MV_CREATIVE_PRESET) {
                    creativePresetWidget.value = MV_CREATIVE_PRESET;
                }
                normalizeChoice(creativePresetWidget, CREATIVE_PRESET_OPTIONS, NO_CREATIVE_PRESET);
                if (directorSkillWidget) directorSkillWidget.value = directionalSkillLabel(directorSkillWidget.value);
                normalizeChoice(
                    apiModeWidget,
                    [SEEDANCE_API_MODE, AI_WORKSHOP_API_MODE, OPENAI_API_MODE, LOCAL_QWEN_API_MODE, LEGACY_LOCAL_QWEN_API_MODE, "Strata 本地服务（桥接）"],
                    SEEDANCE_API_MODE,
                );
                normalizeChoice(
                    aiWorkshopModelWidget,
                    [AI_WORKSHOP_DEFAULT_MODEL, CUSTOM_MODEL_OPTION],
                    AI_WORKSHOP_DEFAULT_MODEL,
                );
                if (LEGACY_UI_VALUES.has(String(apiKeyWidget?.value || "").trim())) apiKeyWidget.value = "";
                for (const widget of [referenceContextWidget, constraintsWidget, referenceTemplateWidget, customModelWidget, openaiBaseUrlWidget, openaiVideoUrlsWidget]) {
                    const value = String(widget?.value || "").trim();
                    if (LEGACY_UI_VALUES.has(value)) setTextWidgetValue(widget, "");
                    if (API_KEY_PATTERN.test(value)) {
                        if (!String(apiKeyWidget?.value || "").trim()) apiKeyWidget.value = value;
                        setTextWidgetValue(widget, "");
                    }
                }
                this.t8UpdateReferenceTemplate?.();
                this.t8UpdateApiMode?.();
                this.t8UpdateMvPreset?.();
                this.t8UpdateOfficialPreset?.();
                this.t8UpdateSkillPriority?.();
                this.t8UpdateRelayMode?.();
            };
            this.t8NormalizePromptOptions();

            addDirectionalSkillUI(this, directorSkillWidget, {
                target: "h3",
                onChange: (active) => {
                    this.t8UpdateReferenceTemplate?.();
                    this.t8UpdateMvPreset?.();
                    this.t8UpdateCaseTemplate?.(active ? NO_CASE_TEMPLATE : undefined);
                    this.t8UpdateSkillPriority?.();
                    resizeNode(this);
                },
            });

            addOfficialPresetUI(this, creativePresetWidget, promptWidget, () => resizeNode(this));
            addCaseTemplateUI(this, caseTemplateWidget, promptWidget, () => resizeNode(this));

            if (apiKeyWidget) addApiKeyWidget(this, apiKeyWidget, apiModeWidget);

            const capabilityWidget = this.addWidget(
                "button",
                "🧭 渠道能力预检",
                "查看图片、视频、URL 与可选参数的已知/未知支持边界",
                () => showProviderCapability(apiModeWidget?.value, openaiBaseUrlWidget?.value),
                { serialize: false },
            );
            capabilityWidget.serializeValue = () => undefined;

            const diagnosticsWidget = this.addWidget(
                "button",
                "🩺 查看/复制脱敏诊断",
                "只显示安全字段，不包含 Key、提示词、模板、素材或响应正文",
                () => showRedactedDiagnostics(NODE_ID),
                { serialize: false },
            );
            diagnosticsWidget.serializeValue = () => undefined;

            const restoreButton = addCompletionRecoveryButton(this, NODE_ID, {
                queuePrompt: () => queueH3TextPreview(app, this, globalThis.LiteGraph),
                beforeQueue: () => {
                    this.t8CommitOpenAIProviderState?.();
                    this.t8CommitApiKey?.();
                },
            });

            const ensure = this.t8EnsureRecoverySlot;
            if (ensure) this.t8EnsureRecoverySlot = () => {
                ensure();
                const root = app.rootGraph || app.graph;
                ensureWorkflowOwner(this, root, OWNER_PROPERTY);
                ensureAcrossGraphs(this, root);
            };

            // The two internal recovery fields stay suppressed. They must not
            // be the sole reason for an empty Show advanced inputs footer.
            for (const widget of this.widgets || []) {
                if (widget.hidden && ["recovery_slot", "recovery_action"].includes(widget.name)) {
                    useInlineVisibility(widget);
                    if (widget.visibility && widget.t8RecoveryOriginalType) {
                        widget.type = widget.t8RecoveryOriginalType;
                        widget.hidden = true;
                    }
                }
            }

            let queuing = false;
            // Run and Restore share both a writer and a transient action widget.
            // Lock before either asynchronous preflight, not just during POST.
            const guarded = callback => async (...args) => {
                if (queuing) return;
                queuing = true;
                try {
                    await checkH3PreviewQueue(app, this, api);
                    return await callback(...args);
                } catch (error) {
                    window.alert(error?.message || String(error));
                } finally {
                    queuing = false;
                }
            };
            if (restoreButton?.callback) restoreButton.callback = guarded(restoreButton.callback);
            const runWidget = this.addWidget(
                "button",
                "▶ 运行提示词优化",
                "只提交 H3 文本预览；写词可能调用所选模型",
                guarded(async () => {
                    this.t8CommitOpenAIProviderState?.();
                    this.t8CommitApiKey?.();
                    if (await queueH3TextPreview(app, this, globalThis.LiteGraph) === false) throw Error("H3 提示词预览未入队。");
                }),
                { serialize: false },
            );
            runWidget.serializeValue = () => undefined;

            const signUpWidget = this.addWidget(
                "button",
                "🔑 获取贞贞 API Key",
                "打开当前渠道注册页面",
                () => window.open(
                    apiModeWidget?.value === AI_WORKSHOP_API_MODE ? AI_WORKSHOP_SIGN_UP_URL : SIGN_UP_URL,
                    "_blank",
                    "noopener,noreferrer",
                ),
                { serialize: false },
            );
            signUpWidget.serializeValue = () => undefined;
            this.t8SignUpWidget = signUpWidget;

            const localStatusWidget = this.addWidget(
                "button",
                "🧩 检查本地 Qwen 安装 / 扫描 GGUF",
                "重新扫描 models/LLM，刷新模型列表并检查 llama.cpp 运行时",
                () => showLocalQwenStatus(this),
                { serialize: false },
            );
            localStatusWidget.serializeValue = () => undefined;
            this.t8LocalQwenStatusWidget = localStatusWidget;

            const localWheelWidget = this.addWidget(
                "button",
                "🛞 获取 llama-cpp-python 预编译 Wheel",
                "打开 JamePeng Releases；请选择匹配 ComfyUI Python、系统与 CUDA 的 Wheel",
                openLlamaCppPythonWheels,
                { serialize: false },
            );
            localWheelWidget.serializeValue = () => undefined;

            const localPathWidget = this.addWidget(
                "button",
                "📁 模型路径：ComfyUI/models/LLM（点击复制）",
                "主模型与 mmproj 可放在 LLM 的任意子目录",
                copyLocalModelDirectory,
                { serialize: false },
            );
            localPathWidget.serializeValue = () => undefined;

            const localSkillBundleWidget = this.addWidget(
                "button",
                "MiniMax & Seedance本地Skill和整合包",
                "在新标签页打开本地 Skill 与整合包",
                () => window.open(LOCAL_SKILL_BUNDLE_URL, "_blank", "noopener,noreferrer"),
                { serialize: false },
            );
            localSkillBundleWidget.serializeValue = () => undefined;
            const relayHelp = this.addWidget("button", "📖 Prompt Relay 使用说明 / Wiring guide", "global / local / time + length",
                () => window.open(new URL("./docs/h3_prompt_relay.md", import.meta.url).href, "_blank", "noopener,noreferrer"), { serialize: false });
            relayHelp.serializeValue = () => undefined;
            this.t8UpdateApiMode?.();
            resizeNode(this);
        };
        const originalOnAdded = nodeType.prototype.onAdded;
        nodeType.prototype.onAdded = function () {
            const result = originalOnAdded?.apply(this, arguments);
            this.t8EnsureRecoverySlot?.();
            return result;
        };
        nodeType.prototype.onConfigure = function () {
            const args = [...arguments];
            const serialized = args[0];
            const openAIProviderState = serializedOpenAIProviderState(serialized);
            const hadLegacyUploadUrl = serialized?.inputs?.some((input) => input.name === "openai_upload_url");
            // Converted STRING widgets may be omitted rather than null. Never
            // infer a gap from length alone: published layout sizes overlap.
            let values = linkedVideoValues(serialized);
            if (Array.isArray(values) && serialized.inputs?.length) {
                const linked = name => serialized.inputs.some(input => input.link != null
                    && (input.name === name || input.widget?.name === name));
                const taskAt = i => typeof values[i] === "string" && Number.isInteger(values[i + 1]) && values[i + 1] > 0
                    && (Object.hasOwn(TASK_TYPE_LABELS, values[i]) || Object.values(TASK_TYPE_LABELS).includes(values[i])
                        || ["hybrid", "Hybrid — 关键帧+参考混合生成"].includes(values[i]));
                if (linked("prompt") && taskAt(0)) values = [null, ...values];

                const seedAt = i => Number.isInteger(values[i]) && values[i] >= 0
                    && ["fixed", "randomize", "increment", "decrement"].includes(values[i + 1]);
                if (taskAt(1) && [SEEDANCE_API_MODE, AI_WORKSHOP_API_MODE, OPENAI_API_MODE, LOCAL_QWEN_API_MODE,
                    LEGACY_LOCAL_QWEN_API_MODE, "Strata 本地服务（桥接）"].includes(values[11])) {
                    // Some hosts retain null for only a subset of connected
                    // fields. Try at most 15 ways to restore the four slots;
                    // never move text across the API key if alignment is ambiguous.
                    const slots = [14, 15, 16, 17].filter(i => linked(SERIALIZED_WIDGET_NAMES[i]));
                    if (slots.length && !seedAt(20)) {
                        let aligned;
                        for (let mask = 1; mask < (1 << slots.length); mask++) {
                            const missing = slots.filter((_, i) => mask & (1 << i));
                            if (!seedAt(20 - missing.length)) continue;
                            const candidate = [...values];
                            for (const i of missing) candidate.splice(i, 0, null);
                            if (!slots.every(i => candidate[i] === null)) continue;
                            if (aligned && candidate.some((v, i) => v !== aligned[i])) {
                                aligned = null;
                                break;
                            }
                            aligned = candidate;
                        }
                        if (aligned) values = aligned;
                    }
                    // 35 may be an intact Relay workflow or a 36-field file
                    // with the director selection in the time ranges slot.
                    const skill = values[34];
                    if (linked("relay_time_ranges") && seedAt(20) && (values.length === 34 || values.length === 37
                        || (values.length === 35 && typeof skill === "string" && skill.trim()
                            && (directionalSkillId(skill) === "none" || isDirectionalSkillEnabled(skill))))) {
                        values = [...values.slice(0, 34), null, ...values.slice(34)];
                    }
                }
            }
            if (values !== serialized?.widgets_values && [16, 17, 19, 21, 22, 31, 35, 36, SERIALIZED_WIDGET_NAMES.length].includes(values.length)) {
                args[0] = { ...serialized, widgets_values: values };
            } else if (Array.isArray(serialized?.widgets_values)
                && [16, 17, 19, 21].includes(serialized.widgets_values.length)) {
                args[0] = { ...serialized, widgets_values: [...serialized.widgets_values] };
            }
            if (Array.isArray(args[0]?.widgets_values) && args[0].widgets_values.length === 16) {
                args[0].widgets_values.splice(3, 0, AUTO_SHOT_COUNT);
            }
            if (Array.isArray(args[0]?.widgets_values) && args[0].widgets_values.length === 17) {
                args[0].widgets_values.splice(8, 0, COMPAT_SKILL_PROFILE, NO_CREATIVE_PRESET);
            }
            if (Array.isArray(args[0]?.widgets_values) && args[0].widgets_values.length === 19) {
                args[0].widgets_values.splice(11, 0, AI_WORKSHOP_DEFAULT_MODEL, "");
            }
            if (Array.isArray(args[0]?.widgets_values) && args[0].widgets_values.length === 21) {
                args[0].widgets_values.splice(10, 0, NO_CASE_TEMPLATE);
            }
            let restoredValues = namedWidgetValueMap(
                SERIALIZED_WIDGET_NAMES,
                args[0]?.widgets_values,
                [22, 31, 35, 36, SERIALIZED_WIDGET_NAMES.length],
            );
            if (restoredValues) {
                args[0] = {
                    ...args[0],
                    widgets_values: expandNamedWidgetValues(
                        SERIALIZED_WIDGET_NAMES,
                        args[0].widgets_values,
                        LOCAL_WIDGET_DEFAULTS,
                        [22, 31, 35, 36, SERIALIZED_WIDGET_NAMES.length],
                    ),
                };
                args[0].widgets_values[35] = directionalSkillLabel(args[0].widgets_values[35]);
                args[0].widgets_values[36] = qualityLabel(args[0].widgets_values[36]);
                args[0].widgets_values[37] = creationLabel(args[0].widgets_values[37]);
                // Restore appended defaults by name as well: the optional
                // director control is displayed beside templates, not at the end.
                restoredValues = namedWidgetValueMap(SERIALIZED_WIDGET_NAMES, args[0].widgets_values);
            }
            if (Array.isArray(args[0]?.widgets_values)) {
                this.t8PendingCaseTemplateValue = args[0].widgets_values[10];
            }
            originalOnConfigure?.apply(this, args);
            const restoreSchemaValues = () => {
                const excluded = new Set(["case_template"]);
                if (hadLegacyUploadUrl) excluded.add("openai_video_urls");
                restoreNamedWidgetValues(this, restoredValues, excluded);
                restoreOpenAIProviderState(this, openAIProviderState);
                if (hadLegacyUploadUrl) {
                    setTextWidgetValue(this.widgets?.find((widget) => widget.name === "openai_video_urls"), "");
                }
            };
            // Missing-model detection runs before the next animation frame.
            restoreSchemaValues();
            // A restore is a one-shot queue action, never workflow state.
            // Native positional loading can put a layout value here even
            // though the 38 saved H3 fields do not include this control.
            const action = this.widgets?.find(w => w.name === "recovery_action");
            if (action) action.value = "normal";
            // The template catalog resolves IDs to labels asynchronously. Do
            // not leave the host's positional value in this field meanwhile.
            const template = restoredValues && this.widgets?.find(w => w.name === "case_template");
            if (template) template.value = restoredValues.get("case_template");
            this.t8EnsureRecoverySlot?.();
            requestAnimationFrame(() => {
                // Restore once, above. Layout must not overwrite edits made
                // after configure (e.g. a newly selected model or template).
                if (template) this.t8PendingCaseTemplateValue = template.value;
                this.t8RestoreCaseTemplate?.(this.t8PendingCaseTemplateValue);
                if (this.t8RestoreCaseTemplate) this.t8PendingCaseTemplateValue = "";
                this.t8NormalizePromptOptions?.();
                this.t8UpdateQuality?.();
                this.t8EnsureRecoverySlot?.();
            });
        };
        nodeType.prototype.onConnectionsChange = function () {
            const result = originalOnConnectionsChange?.apply(this, arguments);
            requestAnimationFrame(() => this.t8UpdateApiKeyConnection?.());
            return result;
        };
        nodeType.prototype.onSerialize = function (serialized) {
            originalOnSerialize?.apply(this, arguments);
            this.t8EnsureRecoverySlot?.();
            serializeOpenAIProviderState(this, serialized);
            // LiteGraph may already have copied properties before this hook.
            if (this.properties?.[OWNER_PROPERTY]) {
                serialized.properties[OWNER_PROPERTY] = this.properties[OWNER_PROPERTY];
                serialized.properties[RECOVERY_SLOT_PROPERTY] = this.properties[RECOVERY_SLOT_PROPERTY];
            }
            serialized.widgets_values = serializeNamedWidgetValues(
                this,
                SERIALIZED_WIDGET_NAMES,
                (name, value, widget) => name === "case_template"
                    ? serializedCaseTemplateValue(this, widget)
                    : name === "director_skill" ? directionalSkillId(value) : value,
            );
            syncNamedWidgetSerialization(serialized, SERIALIZED_WIDGET_NAMES);
        };
    },
});
