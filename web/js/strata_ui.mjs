import { resolveProviderLink } from "./h3_provider_link.mjs";
import { alignLinkedWidgets, visitLinkedWidgets, LOCAL_WIDGET_DEFAULTS, restoreNamedWidgetValues, serializeNamedWidgetValues, syncNamedWidgetSerialization } from "./widget_state.mjs";

export const STRATA_API_MODE = "Strata 本地服务（桥接）";
export const STRATA_PROVIDER = "Strata";
// Frozen native widget order of the pre-Strata config: required, then optional.
export const CONFIG_OLD_NAMES = ["provider", "temperature_policy", "local_model", "local_mmproj",
    "local_context_size", "local_max_tokens", "local_think_mode", "local_reasoning_effort",
    "local_video_sample_fps", "local_unload_policy", "local_comfy_memory_policy",
    "credential_alias", "openai_base_url", "custom_model", "ai_workshop_model", "extra_parameters_json"];
export const STRATA_DEFAULTS = { strata_url: "http://127.0.0.1:8080", strata_model: "AUTO",
    strata_credential_alias: "", strata_reasoning_effort: "none", strata_max_tokens: 0,
    strata_reasoning_budget_tokens: 0, strata_video_mode: "frames", strata_video_sample_fps: 1,
    strata_video_max_frames: 8, strata_timeout_s: 1800, strata_allow_private_network: false };
export const CONFIG_NAMES = [...CONFIG_OLD_NAMES, ...Object.keys(STRATA_DEFAULTS)];
const SCHEMA = "t8_provider_config_widgets_schema";
const TEMPERATURES = new Set(["AUTO（兼容策略）", "发送 temperature", "省略 temperature"]);
const PROVIDERS = new Set(["Seedance NZ", "T8 AI Workshop", "OpenAI Compatible", "Local Qwen", STRATA_PROVIDER]);
const DECLARATION_OLD = ["provider", "credential_alias", "openai_base_url", "custom_model", "ai_workshop_model",
    "temperature_policy", "extra_parameters_json", "local_model", "local_mmproj", "local_context_size",
    "local_max_tokens", "local_think_mode", "local_reasoning_effort", "local_video_sample_fps", "local_unload_policy", "local_comfy_memory_policy"];

// Only socket-capable controls can disappear. Never guess gaps in credentials,
// URLs or other free-text fields.
const LINK_DEFAULTS = {
    provider: "Seedance NZ", temperature_policy: "AUTO（兼容策略）",
    ...LOCAL_WIDGET_DEFAULTS,
    ...Object.fromEntries(Object.entries(STRATA_DEFAULTS).filter(([name, v]) =>
        typeof v !== "string" || name === "strata_video_mode" || name === "strata_reasoning_effort")),
};

function fitsConfig(name, v) {
    if (name === "provider") return PROVIDERS.has(v);
    if (name === "temperature_policy") return TEMPERATURES.has(v);
    if (typeof LINK_DEFAULTS[name] === "number") return Number.isFinite(v);
    return typeof v === (name === "strata_allow_private_network" ? "boolean" : "string");
}

function linkedConfigValues(saved, literals) {
    const raw = saved?.widgets_values;
    if (!Array.isArray(raw) || !Array.isArray(saved.inputs)) return raw;
    const linked = new Map();
    for (const pin of saved.inputs) {
        const name = pin?.widget?.name || pin?.name;
        if (pin?.link != null && Object.hasOwn(LINK_DEFAULTS, name)) linked.set(name, pin.link);
    }
    if (!linked.size || (raw.length === CONFIG_NAMES.length && !raw.includes(null))) return raw;
    const named = saved.widgets_values_named;
    for (const order of [CONFIG_NAMES, CONFIG_OLD_NAMES, DECLARATION_OLD]) {
        const fields = alignLinkedWidgets(order, raw, linked, fitsConfig);
        if (!fields) continue;
        const aligned = named && fields.every((v, i) => v === null || named[order[i]] === v);
        return fields.map((v, i) => {
            if (v !== null) return v;
            const name = order[i];
            const literal = literals?.get(linked.get(name));
            if (fitsConfig(name, literal)) return literal;
            return aligned && fitsConfig(name, named[name]) ? named[name] : LINK_DEFAULTS[name];
        });
    }
    return raw;
}

export function restoreProviderLinks(data) {
    visitLinkedWidgets(data, "T8LLMProviderConfig", (cfg, literals) => {
        const values = linkedConfigValues(cfg, literals);
        if (values !== cfg.widgets_values) cfg.widgets_values = values;
    });
}

export function configSavedValues(saved) {
    const values = linkedConfigValues(saved);
    const named = saved?.widgets_values_named;
    const marked = saved?.properties?.[SCHEMA] === 1;
    let names;
    if (Array.isArray(values) && PROVIDERS.has(values[0])) {
        const newFields = values.slice(CONFIG_OLD_NAMES.length, CONFIG_NAMES.length);
        const typedNew = newFields.length === 11 && typeof newFields[0] === "string" && typeof newFields[1] === "string"
            && typeof newFields[2] === "string" && ["none", "low", "medium", "high"].includes(newFields[3])
            && Number.isInteger(newFields[4]) && Number.isInteger(newFields[5]) && ["frames", "native"].includes(newFields[6])
            && Number.isFinite(newFields[7]) && Number.isInteger(newFields[8]) && Number.isFinite(newFields[9]) && typeof newFields[10] === "boolean";
        if (TEMPERATURES.has(values[1]) && values.length >= CONFIG_NAMES.length && (marked || typedNew)) names = CONFIG_NAMES;
        else if (TEMPERATURES.has(values[1]) && values.length >= CONFIG_OLD_NAMES.length) names = CONFIG_OLD_NAMES;
        else if (TEMPERATURES.has(values[5]) && values.length >= DECLARATION_OLD.length) names = DECLARATION_OLD;
    }
    const result = names ? new Map(names.map((name, i) => [name, values[i]])) : new Map();
    // Native named metadata can restore a new workflow whose host strips our
    // marker. Reject conflicting positional/named maps instead of trusting one.
    if (named && typeof named === "object" && !Array.isArray(named)
        && PROVIDERS.has(named.provider) && TEMPERATURES.has(named.temperature_policy)
        && [...result].every(([name, value]) => !Object.hasOwn(named, name) || named[name] === value)) {
        for (const name of CONFIG_NAMES) if (Object.hasOwn(named, name)) result.set(name, named[name]);
    }
    for (const [name, value] of Object.entries(STRATA_DEFAULTS)) if (!result.has(name)) result.set(name, value);
    return result;
}

export function projectConfigValues(node, values) {
    return node.widgets?.map(widget => values.has(widget.name) ? values.get(widget.name) : widget.value) || [];
}

export function configureConfig(node, saved, original, args) {
    const values = configSavedValues(saved);
    const projected = { ...saved, widgets_values: projectConfigValues(node, values), widgets_values_named: Object.fromEntries(values) };
    const result = original?.apply(node, [projected, ...args.slice(1)]);
    restoreNamedWidgetValues(node, values);
    return result;
}

export function serializeConfig(node, saved) {
    saved.widgets_values = serializeNamedWidgetValues(node, CONFIG_NAMES);
    saved.properties = { ...(saved.properties || {}), [SCHEMA]: 1 };
    syncNamedWidgetSerialization(saved, CONFIG_NAMES);
}

export function strataValues(node, overrides = {}) {
    return Object.fromEntries(Object.entries(STRATA_DEFAULTS).map(([name, fallback]) =>
        [name, Object.hasOwn(overrides, name) ? overrides[name] : node.widgets?.find(widget => widget.name === name)?.value ?? fallback]));
}

async function fetchStrataStatus(path, options) {
    const { api } = await import("../../scripts/api.js");
    return api.fetchApi(path, options);
}

export async function probeStrata(node, overrides = {}, fetchFn = fetchStrataStatus) {
    const values = strataValues(node, overrides);
    const snapshot = JSON.stringify([node.widgets?.find(widget => widget.name === "provider")?.value, values]);
    const generation = (node.t8StrataProbeGeneration || 0) + 1;
    node.t8StrataProbeGeneration = generation;
    const response = await fetchFn("/t8-prompt-enhancer/strata/status", { method: "POST", credentials: "same-origin",
        cache: "no-store", headers: { "Content-Type": "application/json", Accept: "application/json" }, body: JSON.stringify(values) });
    const result = await response.json();
    const current = JSON.stringify([node.widgets?.find(widget => widget.name === "provider")?.value, strataValues(node, overrides)]);
    if (node.t8StrataRemoved || generation !== node.t8StrataProbeGeneration || current !== snapshot) return null;
    return result;
}

export function statusText(status) {
    if (!status?.connected) return `Strata 连接未通过：${status?.category || "connection"}（没有生成请求）`;
    const vision = !status.vision_enabled ? "未启用" : status.vision_available === false ? "已启用但尚不可用" : "已启用";
    const model = status.loaded ? "已加载" : status.auto_load === false ? "未加载；请先在 Strata 手动加载模型" : "由服务按配置自动加载";
    return `Strata 只读检查：${status.model} · 上下文 ${status.context}\n视觉：${vision} · native：${status.native_verified ? "已核验" : "尚未核验"}\n模型${model}；桥接不控制起停/卸载。`;
}

function isProviderConfig(node) {
    return node.comfyClass === "T8LLMProviderConfig" || node.type === "T8LLMProviderConfig";
}

export function effectiveStrata(node) {
    if (isProviderConfig(node)) return node.widgets?.find(w => w.name === "provider")?.value === STRATA_PROVIDER;
    const { choice } = resolveProviderLink(node);
    if (choice != null) return choice === STRATA_PROVIDER;
    return node.widgets?.find(w => w.name === "api_mode")?.value === STRATA_API_MODE;
}

// Converted H3 and shared configuration inputs belong to the host. A link can change while
// Strata is active, so check again before restoring a previous snapshot.
function linkedH3Widget(node, widget) {
    return (node.t8UpdateApiMode || isProviderConfig(node)) && widget.origType && widget.type?.startsWith("converted-widget");
}

export function restoreStrataVisibility(node) {
    for (const widget of node.widgets || []) {
        const state = widget.t8StrataHiddenState;
        if (!state) continue;
        delete widget.t8StrataHiddenState;
        if (linkedH3Widget(node, widget)) continue;
        widget.type = state.type; widget.computeSize = state.computeSize; widget.hidden = state.hidden;
        if (widget.element) { widget.element.style.display = state.display; widget.element.hidden = state.elementHidden; }
    }
}

function hide(widget, keepType = false) {
    if (!widget || widget.t8StrataHiddenState) return;
    widget.t8StrataHiddenState = { type: widget.type, computeSize: widget.computeSize, hidden: widget.hidden,
        display: widget.element?.style.display || "", elementHidden: widget.element?.hidden || false };
    if (!keepType) widget.type = "converted-widget";
    widget.computeSize = () => [0, -4]; widget.hidden = true;
    if (widget.element) { widget.element.style.display = "none"; widget.element.hidden = true; }
}

export function updateStrataVisibility(node) {
    const strata = effectiveStrata(node);
    const config = isProviderConfig(node);
    const local = config && node.widgets?.find(w => w.name === "provider")?.value === "Local Qwen";
    for (const widget of node.widgets || []) {
        if (widget.t8OwnProviderActionVisibility || linkedH3Widget(node, widget)) continue;
        if (config) {
            // Expose the active provider's selectors without opening the native
            // advanced group. Keep connected sockets available on mode changes.
            const model = widget.name === "local_model" || widget.name === "local_mmproj";
            if (model || widget.name === "strata_url" || widget.name === "strata_model") {
                const advanced = model ? !local : !strata;
                widget.advanced = advanced;
                if (widget.options && "advanced" in widget.options) widget.options.advanced = advanced;
            }
            if (node.inputs?.some(pin => pin?.link != null &&
                (pin.name === widget.name || pin.widget?.name === widget.name))) continue;
            // Vue renders a converted-widget as a socket even when hidden.
            if (widget.name.startsWith("strata_") && !strata) hide(widget, widget.visibility);
        }
        if (strata && (widget === node.t8ApiKeySecureWidget || widget.name.startsWith("local_") || ["api_key", "credential_alias", "ai_workshop_model", "custom_model", "openai_base_url", "openai_video_urls", "temperature_policy", "extra_parameters_json"].includes(widget.name)
            || /获取.*API Key|扫描本地 GGUF|检查本地 Qwen|本地 GGUF 安装|模型路径：|(?:安装|获取).*Wheel/.test(widget.name))) {
            hide(widget, (config || node.t8UpdateApiMode) && widget.visibility);
        }
        if (widget === node.t8StrataNoticeWidget && !strata) hide(widget);
    }
    node.setDirtyCanvas?.(true, true);
}
