import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { addCompletionRecoveryButton } from "./completion_recovery_ui.mjs";
import { RECOVERY_SLOT_PROPERTY } from "./completion_recovery_core.mjs";
import { showRedactedDiagnostics } from "./diagnostics_viewer.mjs";
import {
    copyLocalModelDirectory,
    openLlamaCppPythonWheels,
    showLocalQwenStatus,
} from "./local_qwen_status.js";
import { showProviderCapability } from "./provider_capability_ui.mjs";
import { restoreNamedWidgetValues, serializeNamedWidgetValues, syncNamedWidgetSerialization } from "./widget_state.mjs";
import { ensureAcrossGraphs, ensureWorkflowOwner } from "./h3_image_ui.mjs";
import { CONFIG_NAMES } from "./strata_ui.mjs";
import { observeQwenCanvasExecutions } from "./qwen_canvas_execution.mjs";


const NODE_ID = "QwenImage21PromptEnhancerT8";
const LEGACY_EXAMPLE_TITLE = "填写 API Key（建议使用环境变量，不要把密钥保存到工作流）";
const EXAMPLE_TITLE = "Qwen Image 2.1 提示词增强（本地 GGUF 无需 API Key）";
const SIGN_UP_URL = "https://api.seedance.nz/sign-up?aff=5f4w";
const AI_WORKSHOP_SIGN_UP_URL = "https://ai.t8star.org/register?aff=dP7j";
const AI_WORKSHOP_API_MODE = "贞贞的AI工坊（图片/视频）";
const OPENAI_API_MODE = "OpenAI兼容接口（备用）";
const LOCAL_QWEN_API_MODES = new Set([
    "本地 GGUF（llama.cpp / Qwen，离线）",
    "本地 Qwen3.8-27B（GGUF，离线）",
]);
const API_MODES = new Set([
    "贞贞平价小屋（推荐）", AI_WORKSHOP_API_MODE, OPENAI_API_MODE,
    ...LOCAL_QWEN_API_MODES,
    "Strata 本地服务（桥接）",
]);
const SEED_CONTROLS = new Set(["fixed", "increment", "decrement", "randomize"]);
const CLASSIC_PROFILE = "经典兼容 / Classic";
const EDIT_PROFILE = "编辑专用（T8）/ Edit-aware";
const PROFILE_OPTIONS = new Set([CLASSIC_PROFILE, EDIT_PROFILE]);
const PROFILE_SCHEMA = "t8_qwen_image21_widgets_schema";
const OWNER_PROPERTY = "t8_qwen_image21_workflow_owner_v1";
let executions;
const SHARED_MODES = new Map([
    ["Seedance NZ", "贞贞平价小屋（推荐）"],
    ["T8 AI Workshop", AI_WORKSHOP_API_MODE],
    ["OpenAI Compatible", OPENAI_API_MODE],
    ["Local Qwen", "本地 GGUF（llama.cpp / Qwen，离线）"],
    ["Strata", "Strata 本地服务（桥接）"],
]);
const SHARED_WIDGET_OBSERVER = Symbol("t8QwenImage21SharedWidget");
const SHARED_GRAPH_OBSERVER = Symbol("t8QwenImage21SharedGraph");
// Canonical workflow order has no api_key widget: the backend declares it as
// force_input. The seed's linked control is a widget on newer frontends.
const SERIALIZED_WIDGET_NAMES = [
    "prompt", "input_mode", "max_output_chars", "wh_ratio", "transparent_alpha",
    "api_mode", "ai_workshop_model", "custom_model", "openai_base_url", "seed",
    "control_after_generate", "local_model", "local_mmproj", "local_context_size",
    "local_max_tokens", "local_think_mode", "local_reasoning_effort",
    "local_video_sample_fps", "local_unload_policy", "local_comfy_memory_policy",
    "recovery_slot", "recovery_action",
    "rewrite_profile",
];
const WIDGET_DEFAULTS = { prompt: "", api_key: "", control_after_generate: "randomize", recovery_action: "normal", rewrite_profile: CLASSIC_PROFILE };


function preserveSavedReferenceInputOrder(node, saved) {
    const max = node.comfyDynamic?.autogrow?.reference_images?.max;
    if (!Number.isInteger(max) || !Array.isArray(saved?.inputs) || !Array.isArray(node.inputs)) return;
    const live = new Map(node.inputs.map(input => [input.name, input]));
    const ordered = [];
    const seen = new Set();
    for (const input of saved.inputs) {
        const name = input?.name;
        if (typeof name !== "string" || seen.has(name)) continue;
        let slot = live.get(name);
        const reference = /^reference_images\.reference_image_(0|[1-9]\d*)$/.exec(name);
        if (!slot && reference && Number(reference[1]) < max && input.type === "IMAGE") {
            slot = { ...input, link: null };
        }
        if (!slot) continue;
        ordered.push(slot);
        seen.add(name);
    }
    ordered.push(...node.inputs.filter(input => !seen.has(input.name)));
    // Native clipboard and subgraph boundaries replay links by index. The
    // generic ComfyNode configure merges sockets in constructor order, so a
    // saved Autogrow reference in front of the prompt can move to the end.
    // Prime only this node's socket order before the host installs its links.
    if (ordered.length !== node.inputs.length || ordered.some((slot, index) => slot !== node.inputs[index])) {
        node.inputs = ordered;
    }
}


function savedWidgetValueMap(values, data = {}) {
    // Some hosts omit a converted, linked prompt widget entirely rather than
    // serializing its empty value. Normalize that historical shape first.
    if (Array.isArray(values) && ["文生图 / Text-to-image", "图像编辑 / Image edit"].includes(values[0])
        && Number.isInteger(values[1])) values = ["", ...values];
    if (!Array.isArray(values) || values.length < 19 || (typeof values[0] !== "string" && values[0] != null)
        || !["文生图 / Text-to-image", "图像编辑 / Image edit"].includes(values[1])
        || !Number.isInteger(values[2]) || values[2] < 0 || values[2] > 12000
        || !["auto", "1:1", "3:4", "4:3", "16:9", "9:16", "2:1", "1:2"].includes(values[3])
        || typeof values[4] !== "boolean") return null;
    const hasApiKey = API_MODES.has(values[6]) && !API_MODES.has(values[5]);
    const withoutApiKey = API_MODES.has(values[5]) && !API_MODES.has(values[6]);
    if (!hasApiKey && !withoutApiKey) return null;
    // Desktop 1.52.7 exports can retain the force_input key widget after Base
    // URL rather than before API mode (#21). Require both numeric seed and its
    // control as discriminators; never shift an arbitrary invalid seed.
    const keyBeforeSeed = withoutApiKey && (typeof values[9] === "string" || values[9] == null)
        && typeof values[10] === "number" && SEED_CONTROLS.has(values[11]);
    const seedIndex = hasApiKey || keyBeforeSeed ? 10 : 9;
    if (typeof values[seedIndex] !== "number" || !Number.isFinite(values[seedIndex])) return null;
    const hasSeedControl = SEED_CONTROLS.has(values[seedIndex + 1]);
    const names = SERIALIZED_WIDGET_NAMES.slice(0, -3);
    if (!hasSeedControl) names.splice(names.indexOf("control_after_generate"), 1);
    if (hasApiKey) names.splice(names.indexOf("api_mode"), 0, "api_key");
    if (keyBeforeSeed) names.splice(names.indexOf("seed"), 0, "api_key");
    if (values.length < names.length) return null;
    const mapped = new Map(names.map((name, index) => [name, values[index]]));
    if (mapped.get("prompt") == null) mapped.set("prompt", "");
    const recovery = values.slice(names.length);
    if (typeof recovery[0] === "string" && (recovery[0] === "" || recovery[0].startsWith("t8-"))) {
        mapped.set("recovery_slot", recovery[0]);
        if (["normal", "restore_last"].includes(recovery[1])) mapped.set("recovery_action", "normal");
    }
    // A button tail must never turn on a new contract in a historical workflow.
    const declared = data.properties?.[PROFILE_SCHEMA] === 2;
    const named = data.widgets_values_named;
    const consistentNamed = named && names.every(name => name === "api_key" || named[name] === mapped.get(name));
    const profile = recovery[2];
    mapped.set("rewrite_profile", PROFILE_OPTIONS.has(profile) && (declared || consistentNamed && named.rewrite_profile === profile)
        ? profile : CLASSIC_PROFILE);
    return mapped;
}


function projectWidgetValues(node, mapped) {
    return (node.widgets || []).map((widget) => {
        if (mapped.has(widget.name)) return mapped.get(widget.name);
        if (Object.hasOwn(WIDGET_DEFAULTS, widget.name)) return WIDGET_DEFAULTS[widget.name];
        return widget.value;
    });
}


function restoreWidgetValues(node, mapped, restoreSavedSlot = false) {
    if (mapped) restoreNamedWidgetValues(node, mapped, new Set(["recovery_action"]));
    const apiKey = node.widgets?.find((widget) => widget.name === "api_key");
    if (mapped && apiKey && !mapped.has("api_key")) apiKey.value = "";
    const seedControl = node.widgets?.find((widget) => widget.name === "control_after_generate");
    if (mapped && seedControl && !mapped.has("control_after_generate")) seedControl.value = WIDGET_DEFAULTS.control_after_generate;
    const savedSlot = mapped?.get("recovery_slot");
    if (restoreSavedSlot && typeof savedSlot === "string" && savedSlot.startsWith("t8-")) {
        node.properties ||= {};
        node.properties[RECOVERY_SLOT_PROPERTY] = savedSlot;
    }
    for (const name of ["prompt", "custom_model", "openai_base_url", "api_key"]) {
        const widget = node.widgets?.find((item) => item.name === name);
        if (widget?.inputEl && mapped && (mapped.has(name) || name === "api_key")) {
            widget.inputEl.value = String(mapped.get(name) ?? "");
        }
    }
    const action = node.widgets?.find((widget) => widget.name === "recovery_action");
    if (action) action.value = "normal";
    node.t8EnsureRecoverySlot?.();
    node.t8QwenImage21UpdateApiMode?.();
}


export function qwenImage21SignUpUrl(apiMode) {
    return apiMode === AI_WORKSHOP_API_MODE ? AI_WORKSHOP_SIGN_UP_URL : SIGN_UP_URL;
}


export function installQwenImage21Status(node) {
    if (node.t8QwenImage21Status || !node.addWidget) return;
    let last = null;
    let stale = false;
    let restored = false;
    const find = name => node.widgets?.find(widget => widget.name === name);
    const active = () => find("input_mode")?.value === "图像编辑 / Image edit";
    let summary = "编辑专用：只改指定部分，其他内容引用原图保留。多图可写‘图1人物放进图2场景’；固定比例优先。";
    const widget = addAction(node, "编辑结果状态 / Edit status", summary, () => window.alert(summary));
    const refresh = () => {
        const visible = active() || last?.profile === "edit_t8_v1" || last?.warning;
        setActionVisible(widget, Boolean(visible));
        widget.label = widget.name = restored && !stale ? "↶ 已恢复历史结果 / Restored" : stale ? "⚠ 配置已修改，尚未重新执行 / Changed" : last
            ? `${last.warning ? "⚠" : "✓"} 上次结果：${last.profile === "edit_t8_v1" ? "编辑专用" : "经典"} · ${last.language} · ${last.follow || "固定/建议"} · ${last.ratio || "比例未校验"}`
            : "编辑专用：待执行（点击查看说明）/ Ready";
        widget.value = summary;
        resizeNode(node);
    };
    node.t8QwenImage21Status = {
        refresh,
        stale() { stale = true; refresh(); },
        reset() { last = null; stale = false; restored = false; refresh(); },
        update(message, provenance = {}) {
            try {
                const parsed = JSON.parse(message?.t8_qwen_image21_status?.[0]);
                last = {
                    profile: parsed.profile === "edit_t8_v1" ? "edit_t8_v1" : "legacy",
                    language: ["English", "中文"].includes(parsed.language) && parsed.structured ? parsed.language : "未校验",
                    ratio: /^[1-9]\d{0,6}:[1-9]\d{0,6}$/.test(parsed.ratio) ? parsed.ratio : "",
                    follow: /^<image(?:[1-9]|10)>$/.test(parsed.follow) ? parsed.follow : "",
                    warning: Boolean(parsed.warning),
                };
                stale = Boolean(provenance.stale && !provenance.restored);
                restored = Boolean(provenance.restored);
                summary = `${last.warning ? "⚠ 请核对 / Check" : "结构通过，语义与实际出图效果仍需核对 / Structure checked only"}\n`
                    + (restored ? "已恢复历史结果，未按当前配置生成。/ Historical result restored.\n"
                        : stale ? "此结果来自修改前配置。/ Result is from previous settings.\n" : "")
                    + `上次执行 / Last result: ${last.profile}, ${last.language}, ${last.follow || "ratio"}, ${last.ratio || "unknown"}\n`
                    + (parsed.over_limit ? "字数超限，完整草稿已保留。/ Character limit exceeded.\n" : "")
                    + (parsed.repair_failed ? "一次纠正未成功，已保留可用草稿。/ One repair failed; draft retained.\n" : "")
                    + "参考图比例可能不在下游预设列表内，请核对；不会自动裁剪或近似。/ No silent crop or nearest-ratio conversion.";
                refresh();
            } catch { /* Older cached runs may not provide a status message. */ }
        },
    };
    for (const input of node.widgets || []) {
        if (!SERIALIZED_WIDGET_NAMES.includes(input.name) || input.t8QwenStatusWrapped) continue;
        input.t8QwenStatusWrapped = true;
        const callback = input.callback;
        input.callback = function () {
            const result = callback?.apply(this, arguments);
            node.t8QwenImage21Status.stale();
            return result;
        };
        input.inputEl?.addEventListener("input", () => node.t8QwenImage21Status.stale());
    }
    refresh();
}


function setActionVisible(widget, visible) {
    if (!widget) return;
    if (!("t8OriginalType" in widget)) {
        widget.t8OriginalType = widget.type;
        widget.t8OriginalComputeSize = widget.computeSize;
        widget.t8OriginalHidden = Boolean(widget.hidden);
    }
    widget.type = visible ? widget.t8OriginalType : "converted-widget";
    widget.computeSize = visible ? widget.t8OriginalComputeSize : () => [0, -4];
    widget.hidden = visible ? widget.t8OriginalHidden : true;
}


function resizeNode(node) {
    if (!node?.computeSize || !node?.setSize || !node?.size || node.t8QwenResizePending) return;
    node.t8QwenResizePending = true;
    requestAnimationFrame(() => {
        node.t8QwenResizePending = false;
        const current = node.size[1];
        const minimum = node.computeSize()[1];
        // Only shrink a height our layout owns. Workflow sizes and manual
        // sizing may include deliberate extra room for the prompt textarea.
        if (minimum > current || (current === node.t8QwenAutoHeight && minimum !== current)) {
            node.setSize([node.size[0], minimum]);
            node.t8QwenAutoHeight = node.size[1];
        }
        node.setDirtyCanvas?.(true, true);
    });
}


function addAction(node, label, tooltip, callback) {
    const widget = node.addWidget("button", label, tooltip, callback, { serialize: false });
    widget.serialize = false;
    widget.serializeValue = () => undefined;
    return widget;
}

const typedNode = node => node?.comfyClass || node?.type;
const inputLink = (node, name) => node?.inputs?.find(input => input.name === name)?.link;
const graphLink = (graph, id) => id == null ? null : graph?.getLink?.(id) || graph?.links?.get?.(id) || graph?.links?.[id];

function* graphNodes(root) {
    const stack = [root], visited = new Set();
    while (stack.length) {
        const graph = stack.pop();
        if (!graph || visited.has(graph)) continue;
        visited.add(graph);
        for (const node of graph._nodes || []) {
            yield node;
            if (node.subgraph) stack.push(node.subgraph);
        }
    }
}

function uniqueWrapperPath(graph) {
    const root = graph?.rootGraph || graph;
    if (!graph || graph === root) return [];
    const stack = [{ graph: root, path: [] }];
    let found = null, steps = 0;
    while (stack.length && steps++ < 4096) {
        const state = stack.pop();
        for (const wrapper of state.graph._nodes || []) {
            if (!wrapper.subgraph || state.path.includes(wrapper)) continue;
            const path = [...state.path, wrapper];
            if (wrapper.subgraph === graph) {
                // A definition may have multiple instances with different
                // parent values. Do not guess which external source applies.
                if (found) return null;
                found = path;
            } else stack.push({ graph: wrapper.subgraph, path });
        }
    }
    return stack.length ? null : found;
}

function resolveSharedProvider(node) {
    const first = inputLink(node, "provider_config");
    if (first == null) return { fallback: true };
    let graph = node.graph, link = graphLink(graph, first), path;
    const visited = new Set();
    for (let steps = 0; link && steps < 128; steps++) {
        if (visited.has(link)) break;
        visited.add(link);
        observeSharedQwenConnections(graph);
        if (graph?.inputNode && String(link.origin_id) === String(graph.inputNode.id)) {
            path ??= uniqueWrapperPath(graph);
            const wrapper = path?.pop();
            if (!wrapper || wrapper.subgraph !== graph) break;
            graph = wrapper.graph;
            const parentPin = wrapper.inputs?.[link.origin_slot];
            if (parentPin?.link == null) return { fallback: true };
            link = graphLink(graph, parentPin.link);
            continue;
        }
        const source = graph?.getNodeById?.(link.origin_id);
        if (!source) break;
        if (source.mode === 2) return { fallback: true };
        if (typedNode(source) === "T8LLMProviderConfig") {
            // This config node has no typed passthrough input.
            return source.mode === 4 ? { fallback: true } : { source };
        }
        if (typedNode(source) === "Reroute") {
            link = graphLink(graph, source.inputs?.[0]?.link);
            continue;
        }
        if (!source.subgraph || source.mode === 4) break;
        path ??= uniqueWrapperPath(graph);
        if (!path) break;
        path.push(source);
        graph = source.subgraph;
        const output = graph.outputNode?.slots?.[link.origin_slot];
        const links = output?.getLinks?.() || [];
        if (links.length !== 1) break;
        link = links[0];
    }
    return {};
}

function effectiveProvider(node, fallbackMode) {
    const { source, fallback } = resolveSharedProvider(node);
    if (fallback) return { source: null, mode: fallbackMode };
    const provider = inputLink(source, "provider") == null
        ? source?.widgets?.find(widget => widget.name === "provider")?.value : null;
    return { source: source || null, mode: SHARED_MODES.get(provider) };
}

function observeSharedQwenProvider(source) {
    if (!source) return;
    let pending = false;
    const changed = () => {
        if (pending) return;
        pending = true;
        // Native combos can call the callback before assigning .value.
        requestAnimationFrame(() => {
            pending = false;
            for (const node of graphNodes(source.graph?.rootGraph || source.graph)) {
                if (node.t8QwenImage21UpdateApiMode && resolveSharedProvider(node).source === source) {
                    node.t8QwenImage21UpdateApiMode();
                    node.t8QwenImage21Status?.stale();
                }
            }
        });
    };
    for (const widget of source.widgets || []) {
        if (!CONFIG_NAMES.includes(widget.name) || widget[SHARED_WIDGET_OBSERVER]) continue;
        widget[SHARED_WIDGET_OBSERVER] = true;
        const callback = widget.callback;
        widget.callback = function () {
            const result = callback?.apply(this, arguments);
            changed();
            return result;
        };
        const editor = widget.inputEl || widget.element?.querySelector?.("input, textarea");
        editor?.addEventListener?.("input", changed);
    }
}

function observeSharedQwenConnections(graph) {
    if (!graph || graph[SHARED_GRAPH_OBSERVER]) return;
    graph[SHARED_GRAPH_OBSERVER] = true;
    let pending = false;
    const refresh = () => {
        if (pending) return;
        pending = true;
        requestAnimationFrame(() => {
            pending = false;
            for (const node of graphNodes(graph.rootGraph || graph)) node.t8QwenImage21UpdateApiMode?.();
        });
    };
    const callback = graph.onNodeConnectionChange;
    graph.onNodeConnectionChange = function () {
        const result = callback?.apply(this, arguments);
        // Updating the input of a reroute does not notify distant consumers.
        refresh();
        return result;
    };
    graph.events?.addEventListener?.("node:property:changed", (event) => {
        if (event.detail?.property === "mode") refresh();
    });
}


export function installQwenImage21Actions(node) {
    if (node.t8QwenImage21ActionsInstalled) return;
    node.t8QwenImage21ActionsInstalled = true;
    const find = (name) => node.widgets?.find((widget) => widget.name === name);
    const apiModeWidget = find("api_mode");
    const activeProvider = () => effectiveProvider(node, apiModeWidget?.value);

    addAction(node, "🧭 渠道能力预检", "查看当前渠道的已知与未知能力边界", () => {
        const { source, mode } = activeProvider();
        if (!mode) return window.alert("共享渠道将在执行时确定 / Shared provider resolves at execution.");
        const settings = source || node;
        const baseUrl = inputLink(settings, "openai_base_url") == null
            ? settings.widgets?.find(widget => widget.name === "openai_base_url")?.value : "";
        return showProviderCapability(mode, baseUrl);
    });
    addAction(node, "🩺 查看/复制脱敏诊断", "不包含 Key、提示词、图片或响应正文", () =>
        showRedactedDiagnostics(NODE_ID));
    addCompletionRecoveryButton(node, NODE_ID, { queuePrompt: () => queueQwenTextPreview(node) });
    const ensure = node.t8EnsureRecoverySlot;
    if (ensure) node.t8EnsureRecoverySlot = () => {
        ensure();
        const root = app.rootGraph || app.graph;
        ensureWorkflowOwner(node, root, OWNER_PROPERTY);
        ensureAcrossGraphs(node, root);
    };

    let queuing = false;
    addAction(node, "▶ 运行 Qwen Image 提示词优化", "只运行本节点与 T8 Show Text 预览，不运行下游生图", async () => {
        if (queuing) return;
        queuing = true;
        try {
            await queueQwenTextPreview(node, { silentBusy: true });
        } catch (error) {
            window.alert(error?.message || "无法提交提示词预览。");
        } finally {
            queuing = false;
        }
    });

    const signUpWidget = addAction(node, "🔑 获取贞贞 API Key", "打开当前渠道注册页面", () =>
        window.open(qwenImage21SignUpUrl(activeProvider().mode), "_blank", "noopener,noreferrer"));
    const localStatusWidget = addAction(node, "🧩 检查本地 Qwen 安装 / 扫描 GGUF",
        "扫描已注册 LLM/视觉目录并检查实际本地运行时", () => showLocalQwenStatus(activeProvider().source || node));
    // These two actions already use the effective route, including Strata.
    // A second independently timed visibility owner could restore stale state.
    signUpWidget.t8OwnProviderActionVisibility = true;
    localStatusWidget.t8OwnProviderActionVisibility = true;
    addAction(node, "🛞 获取 llama-cpp-python 预编译 Wheel", "打开预编译 Wheel 下载页面",
        openLlamaCppPythonWheels);
    addAction(node, "📁 模型路径：ComfyUI/models/LLM（点击复制）", "复制本地 GGUF 主模型与 mmproj 目录",
        copyLocalModelDirectory);
    addAction(node, "📖 Qwen Image 2.1 使用说明", "打开此节点的使用说明",
        () => window.open(new URL("./docs/qwen_image21.md", import.meta.url).href, "_blank", "noopener,noreferrer"));

    let previousSource = null;
    let previousActions = "";
    const updateApiMode = (fallback = apiModeWidget?.value) => {
        const { source, mode } = effectiveProvider(node, fallback);
        if (source !== previousSource) {
            previousSource = source;
            node.t8QwenImage21Status?.stale();
        }
        observeSharedQwenProvider(source);
        const local = LOCAL_QWEN_API_MODES.has(mode);
        const signup = mode === "贞贞平价小屋（推荐）" || mode === AI_WORKSHOP_API_MODE;
        setActionVisible(signUpWidget, signup);
        setActionVisible(localStatusWidget, local);
        const label = mode === AI_WORKSHOP_API_MODE ? "🔑 获取 AI 工坊 API Key" : "🔑 获取贞贞 API Key";
        signUpWidget.label = label;
        signUpWidget.name = label;
        const actions = `${local}:${signup}:${label}`;
        if (actions !== previousActions) {
            previousActions = actions;
            resizeNode(node);
        }
    };
    if (apiModeWidget) {
        const originalCallback = apiModeWidget.callback;
        apiModeWidget.callback = function (mode) {
            const result = originalCallback?.apply(this, arguments);
            updateApiMode(mode);
            return result;
        };
    }
    node.t8QwenImage21UpdateApiMode = updateApiMode;
    updateApiMode();
    installQwenImage21Status(node);
}


function collectLegacyTextPreviews(node) {
    const previews = new Set();
    let hasPromptPreview = false;
    for (let slot = 0; slot < (node.outputs?.length || 0); slot++) {
        const downstream = [...(node.getOutputNodes?.(slot) || [])];
        const visited = new Set([node]);
        for (let i = 0; i < downstream.length; i++) {
            const target = downstream[i];
            if (!target || visited.has(target)) continue;
            visited.add(target);
            const type = target.comfyClass || target.type;
            const active = target.mode === 0 || target.mode == null;
            if (type === "Reroute" && (active || target.mode === 4)) {
                for (const next of target.getOutputNodes?.(0) || []) downstream.push(next);
            } else if (type === "T8ShowText" && active) {
                previews.add(String(target.id));
                if (slot === 0) hasPromptPreview = true;
            }
        }
    }
    return { previews, hasPromptPreview };
}


function collectNativeTextPreviews(node, graph) {
    if (!graph.links) return collectLegacyTextPreviews(node);
    const previews = new Set(), edges = new Map();
    let hasPromptPreview = false;
    const find = (g, id) => g.getNodeById?.(id) || g._nodes?.find(n => String(n.id) === String(id));
    const portKey = (id, slot) => JSON.stringify([String(id), slot]);
    function outgoing(g, id, slot) {
        if (!edges.has(g)) {
            const table = new Map();
            for (const link of g.links?.values?.() || Object.values(g.links || {})) {
                if (link?.origin_id == null || link.target_id == null) continue;
                const key = portKey(link.origin_id, link.origin_slot);
                if (!table.has(key)) table.set(key, []);
                table.get(key).push(link);
            }
            edges.set(g, table);
        }
        return edges.get(g).get(portKey(id, slot)) || [];
    }
    const root = { graph, prefix: "" };
    for (let slot = 0; slot < (node.outputs?.length || 0); slot++) {
        const visited = new Set();
        const pending = outgoing(graph, node.id, slot).map(link => ({ scope: root, link }));
        function append(scope, links) {
            for (const link of links) pending.push({ scope, link });
        }
        for (let i = 0; i < pending.length; i++) {
            const { scope, link } = pending[i];
            const key = JSON.stringify([scope.prefix, link.origin_id, link.origin_slot, link.target_id, link.target_slot]);
            if (visited.has(key)) continue;
            visited.add(key);
            // A native subgraph output is a pseudo-node. Forward only this
            // external port of the exact instance that supplied the input.
            if (scope.parent && String(link.target_id) === String(scope.graph.outputNode?.id)) {
                append(scope.parent, outgoing(scope.parent.graph, scope.wrapper.id, link.target_slot));
                continue;
            }
            const target = find(scope.graph, link.target_id);
            if (!target || target === node || target.mode === 2) continue;
            const type = typedNode(target), active = target.mode == null || target.mode === 0;
            if (type === "Reroute" && (active || target.mode === 4)) {
                append(scope, outgoing(scope.graph, target.id, 0));
            } else if (type === "T8ShowText" && active && target.inputs?.[link.target_slot]?.name === "text") {
                previews.add(scope.prefix + String(target.id));
                if (slot === 0) hasPromptPreview = true;
            } else if (target.mode === 4 && target.inputs?.[link.target_slot]?.type === "STRING") {
                // Mirror the native bypass choice for the known STRING sink:
                // compatible positional input first, otherwise exact type.
                // Never follow a different or wildcard input speculatively.
                const exact = target.inputs.findIndex(input => input.type === "STRING");
                for (const [index, output] of (target.outputs || []).entries()) {
                    if (output.type !== "STRING") continue;
                    const pin = target.inputs[index];
                    const positional = pin && (pin.type === "STRING" || globalThis.LiteGraph?.isValidConnection?.(pin.type, "STRING"));
                    if (link.target_slot === (positional ? index : exact)) {
                        append(scope, outgoing(scope.graph, target.id, index));
                    }
                }
            } else if (target.subgraph && active) {
                let ancestor = scope;
                for (; ancestor && ancestor.graph !== target.subgraph; ancestor = ancestor.parent) {}
                if (ancestor) continue;
                const inner = { graph: target.subgraph, parent: scope, wrapper: target, prefix: scope.prefix + target.id + ":" };
                append(inner, inner.graph.inputNode?.slots?.[link.target_slot]?.getLinks?.() || []);
            }
        }
    }
    return { previews, hasPromptPreview };
}


async function queueQwenTextPreview(node, { silentBusy = false } = {}) {
    if (executions && await executions.refreshBusy(node)) {
        if (silentBusy) return;
        throw new Error("此 Qwen 节点已有排队或运行中的任务，请等它完成。");
    }
    const graph = node.graph;
    if (!graph || graph !== (app.rootGraph || app.graph)) {
        throw new Error("子图中的 Qwen 请从主画布运行工作流，或将输出接到主画布的 T8 Show Text。");
    }
    if (node.mode !== 0 && node.mode != null) throw new Error("请先启用 Qwen 节点，再运行提示词预览。");
    const { previews, hasPromptPreview } = collectNativeTextPreviews(node, graph);
    if (!hasPromptPreview) {
        const preview = globalThis.LiteGraph?.createNode?.("T8ShowText");
        if (!preview) throw new Error("找不到 T8 Show Text；请重新加载 ComfyUI 后再试。");
        const width = Math.max(420, preview.size?.[0] || 0);
        const height = Math.max(200, preview.size?.[1] || 0);
        const x = node.pos[0] + node.size[0] + 50;
        let y = node.pos[1];
        const titleHeight = globalThis.LiteGraph?.NODE_TITLE_HEIGHT ?? 30;
        const clearance = 16;
        const obstacles = (graph._nodes || []).map(other => other.getBounding?.()
            ?? [other.pos[0], other.pos[1] - titleHeight, other.size[0], other.size[1] + titleHeight])
            .filter(([left, , w]) => left < x + width && left + w > x)
            .sort((a, b) => a[1] - b[1]);
        for (const [, top, , h] of obstacles) {
            if (top >= y + height + clearance) break;
            if (top + h + clearance > y - titleHeight) y = top + h + clearance + titleHeight;
        }
        graph.beforeChange?.();
        try {
            preview.pos = [x, y];
            graph.add(preview);
            preview.setSize?.([width, height]);
            if (!node.connect(0, preview, 0)) {
                graph.remove(preview);
                throw new Error("无法连接 Qwen 提示词预览；请手动连接 T8 Show Text。");
            }
        } finally {
            graph.afterChange?.();
        }
        previews.add(String(preview.id));
    }
    // ComfyUI partial queue targets must be OUTPUT_NODE sinks, not the
    // enhancer ID. Never fall back to queuing unrelated image/cloud branches.
    return app.queuePrompt(0, 1, [...previews]);
}


app.registerExtension({
    name: "T8.QwenImage21PromptEnhancer",
    setup() { executions ||= observeQwenCanvasExecutions(api, app); },
    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData.name !== NODE_ID) return;
        const originalConfigure = nodeType.prototype.configure;
        const originalOnNodeCreated = nodeType.prototype.onNodeCreated;
        const originalOnConfigure = nodeType.prototype.onConfigure;
        const originalOnSerialize = nodeType.prototype.onSerialize;
        const originalOnExecuted = nodeType.prototype.onExecuted;
        const originalOnConnectionsChange = nodeType.prototype.onConnectionsChange;
        const originalOnAdded = nodeType.prototype.onAdded;
        if (typeof originalConfigure === "function") {
            nodeType.prototype.configure = function (saved) {
                preserveSavedReferenceInputOrder(this, saved);
                return originalConfigure.apply(this, arguments);
            };
        }
        nodeType.prototype.onNodeCreated = function () {
            originalOnNodeCreated?.apply(this, arguments);
            installQwenImage21Actions(this);
        };
        nodeType.prototype.onConfigure = function () {
            const args = [...arguments];
            const mapped = savedWidgetValueMap(args[0]?.widgets_values, args[0]);
            if (mapped) args[0] = { ...args[0], widgets_values: projectWidgetValues(this, mapped),
                widgets_values_named: Object.fromEntries(mapped) };
            const result = originalOnConfigure?.apply(this, args);
            if (this.title === LEGACY_EXAMPLE_TITLE || args[0]?.title === LEGACY_EXAMPLE_TITLE) {
                this.title = EXAMPLE_TITLE;
            }
            restoreWidgetValues(this, mapped, true);
            this.t8QwenImage21Status?.reset();
            // Values have already been restored synchronously. A second restore
            // on the next frame would overwrite edits made just after loading.
            requestAnimationFrame(() => {
                this.t8QwenImage21UpdateApiMode?.();
                this.t8QwenImage21Status?.refresh();
            });
            return result;
        };
        nodeType.prototype.onSerialize = function (serialized) {
            originalOnSerialize?.apply(this, arguments);
            this.t8EnsureRecoverySlot?.();
            serialized.widgets_values = serializeNamedWidgetValues(this, SERIALIZED_WIDGET_NAMES,
                (name, value) => name === "recovery_action" ? "normal"
                    : (value === null || value === undefined || value === "") && Object.hasOwn(WIDGET_DEFAULTS, name)
                        ? WIDGET_DEFAULTS[name] : value);
            syncNamedWidgetSerialization(serialized, SERIALIZED_WIDGET_NAMES);
            serialized.properties ||= {};
            serialized.properties[PROFILE_SCHEMA] = 2;
            for (const key of [OWNER_PROPERTY, RECOVERY_SLOT_PROPERTY]) {
                if (this.properties?.[key]) serialized.properties[key] = this.properties[key];
            }
        };
        nodeType.prototype.onExecuted = function (message) {
            originalOnExecuted?.apply(this, arguments);
            installQwenImage21Status(this);
            // Native queue notifications have provenance and are handled by
            // the monitor. Other hosts/history replay only have an old result.
            if (!executions) this.t8QwenImage21Status?.update(message);
            else queueMicrotask(() => {
                if (!executions.saw(message)) this.t8QwenImage21Status?.update(message, { stale: true });
            });
        };
        nodeType.prototype.onConnectionsChange = function () {
            const result = originalOnConnectionsChange?.apply(this, arguments);
            this.t8QwenImage21Status?.stale();
            this.t8QwenImage21UpdateApiMode?.();
            return result;
        };
        nodeType.prototype.onAdded = function () {
            const result = originalOnAdded?.apply(this, arguments);
            observeSharedQwenConnections(this.graph);
            this.t8EnsureRecoverySlot?.();
            this.t8QwenImage21UpdateApiMode?.();
            return result;
        };
    },
});
