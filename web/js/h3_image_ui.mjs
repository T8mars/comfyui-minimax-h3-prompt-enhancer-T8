import { resolveProviderLink } from "./h3_provider_link.mjs";
import { alignLinkedWidgets, visitLinkedWidgets, LOCAL_WIDGET_DEFAULTS, syncNamedWidgetSerialization, bindOpenAIProviderPersistence, commitOpenAIProviderState } from "./widget_state.mjs";
import { newRecoverySlot, RECOVERY_SLOT_PROPERTY } from "./completion_recovery_core.mjs";

export const ID = "MiniMaxH3ImagePromptEnhancerT8";
export const STATE = "t8_h3_image_widgets_v1";
export const OWNER_PROPERTY = "t8_h3_image_workflow_owner_v1";
export const T2I = "文生图 / Text to image", EDIT = "图像编辑 / Image edit";
export const MODES = ["贞贞平价小屋（推荐）", "贞贞的AI工坊（图片/视频）", "OpenAI兼容接口（备用）",
    "本地 GGUF（llama.cpp / Qwen，离线）", "Strata 本地服务（桥接）"];
export const NAMES = ["prompt", "task_type", "aspect_ratio", "target_words", "api_mode", "locked_text",
    "max_corrections", "llm_max_tokens", "ai_workshop_model", "custom_model", "openai_base_url", "seed",
    "local_model", "local_mmproj", "local_context_size", "local_max_tokens", "local_think_mode",
    "local_reasoning_effort", "local_unload_policy", "local_comfy_memory_policy", "recovery_slot", "recovery_action"];
const NUMBERS = { target_words: 0, max_corrections: 1, llm_max_tokens: 16384, seed: 0, local_context_size: 32768, local_max_tokens: 16384 };
const ENUMS = { task_type: [T2I, EDIT], api_mode: MODES, recovery_action: ["normal", "restore_last"] };
const PROVIDER_MODES = { "Seedance NZ": MODES[0], "T8 AI Workshop": MODES[1], "OpenAI Compatible": MODES[2],
    "Local Qwen": MODES[3], Strata: MODES[4] };
const widget = (node, name) => node.widgets?.find(w => w.name === name);
const linked = (node, name) => Array.isArray(node.inputs) && node.inputs.some(i => i?.link != null && (i.name === name || i.widget?.name === name));

function graphTree(root) {
    const graphs = new Set(), pending = [root];
    while (pending.length) {
        const graph = pending.pop();
        if (!graph || graphs.has(graph)) continue;
        graphs.add(graph);
        if (graph.subgraphs?.values) pending.push(...graph.subgraphs.values());
        for (const item of graph._nodes || []) if (item.subgraph) pending.push(item.subgraph);
    }
    return graphs;
}

export function ensureWorkflowOwner(node, root, ownerProperty = OWNER_PROPERTY) {
    if (typeof root?.id !== "string" || !root.id || !graphTree(root).has(node.graph)) return;
    const control = widget(node, "recovery_slot");
    if (!control) return;
    node.properties ||= {};
    if (node.properties[ownerProperty] !== root.id) {
        // A copied workflow has a new root UUID. Legacy slots without an owner
        // cannot authenticate their old cached result either: start afresh.
        node.properties[ownerProperty] = root.id;
        control.value = newRecoverySlot();
        node.properties[RECOVERY_SLOT_PROPERTY] = control.value;
        node.graph?.change?.();
    }
}

export function ensureAcrossGraphs(node, root) {
    const graphs = graphTree(root);
    if (!graphs.has(node.graph)) return;
    const control = widget(node, "recovery_slot"), slot = node.properties?.[RECOVERY_SLOT_PROPERTY] || control?.value;
    if (!control || !slot) return;
    const duplicate = [...graphs].some(graph => (graph._nodes || []).some(other => other !== node
        && (other.properties?.[RECOVERY_SLOT_PROPERTY] || widget(other, "recovery_slot")?.value) === slot));
    if (duplicate) {
        control.value = newRecoverySlot(); node.properties ||= {};
        node.properties[RECOVERY_SLOT_PROPERTY] = control.value; node.graph?.change?.();
    }
}

function fitsImage(name, value) {
    if (Object.hasOwn(NUMBERS, name)) return Number.isSafeInteger(value) && value >= 0;
    return typeof value === "string" && (!ENUMS[name] || ENUMS[name].includes(value));
}

function checkedValues(raw, data) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
    const map = new Map();
    for (const name of NAMES) {
        if (!Object.hasOwn(raw, name)) return null;
        let value = raw[name];
        if (value === null && linked(data, name)) value = name === "aspect_ratio" ? "auto"
            : NUMBERS[name] ?? LOCAL_WIDGET_DEFAULTS[name] ?? ENUMS[name]?.[0] ?? "";
        if (!fitsImage(name, value)) return null;
        map.set(name, value);
    }
    return map;
}

// Compact exports can omit linked widgets. Never infer a missing URL,
// custom cloud model or recovery field among adjacent free-text values.
function linkedImageValues(data, literals) {
    const raw = data?.widgets_values;
    if (!Array.isArray(raw) || !Array.isArray(data.inputs) || raw.length > NAMES.length
        || (raw.length === NAMES.length && !raw.includes(null))) return;
    const pins = new Map();
    for (const input of data.inputs) {
        const name = input?.widget?.name || input?.name;
        if (input?.link != null && NAMES.includes(name) &&
            !["custom_model", "openai_base_url", "recovery_slot", "recovery_action"].includes(name)) {
            pins.set(name, input.link);
        }
    }
    if (!pins.size) return;
    const row = alignLinkedWidgets(NAMES, raw, pins, fitsImage);
    if (!row) return;
    return Object.fromEntries(NAMES.map((name, i) => {
        const literal = literals?.get(pins.get(name));
        return [name, row[i] === null && fitsImage(name, literal) ? literal : row[i]];
    }));
}

export function restoreImageLinks(data) {
    visitLinkedWidgets(data, ID, (saved, literals) => {
        const row = linkedImageValues(saved, literals);
        if (!row) return;
        const values = checkedValues(row, saved);
        if (values) saved.widgets_values = NAMES.map(name => values.get(name));
    });
}

function valuesFrom(data) {
    const candidates = [data?.properties?.[STATE], data?.widgets_values_named,
        Array.isArray(data?.widgets_values) && data.widgets_values.length === NAMES.length
            ? Object.fromEntries(NAMES.map((name, i) => [name, data.widgets_values[i]])) : null];
    for (const raw of candidates) {
        const values = checkedValues(raw, data);
        if (values) return values;
    }
    return checkedValues(linkedImageValues(data), data);
}

export function configure(node, data, original, args) {
    const values = valuesFrom(data);
    const safe = { ...(data || {}), widgets_values_named: {} };
    // Never let an unknown positional layout shift credentials or actions.
    safe.widgets_values = (node.widgets || []).map(w => values?.has(w.name) ? values.get(w.name) : w.name === "api_key" ? "" : w.value);
    if (values) safe.widgets_values_named = Object.fromEntries(values);
    const result = original?.apply(node, [safe, ...Array.from(args || []).slice(1)]);
    for (const [name, value] of values || []) {
        const w = widget(node, name);
        if (!w) continue;
        w.value = value;
        if (w.inputEl) w.inputEl.value = String(value);
    }
    if (widget(node, "api_key")) widget(node, "api_key").value = "";
    if (widget(node, "recovery_action")) widget(node, "recovery_action").value = "normal";
    if (values?.get("recovery_slot")) {
        node.properties ||= {};
        node.properties.t8_completion_recovery_slot = values.get("recovery_slot");
    }
    if (typeof data?.properties?.[OWNER_PROPERTY] === "string") {
        node.properties ||= {};
        node.properties[OWNER_PROPERTY] = data.properties[OWNER_PROPERTY];
    }
    bindOpenAIProviderPersistence(node);
    commitOpenAIProviderState(node);
    node.t8EnsureRecoverySlot?.();
    return result;
}

export function serialize(node, data) {
    node.t8EnsureRecoverySlot?.();
    commitOpenAIProviderState(node);
    data.widgets_values = NAMES.map(name => name === "recovery_action" ? "normal" : widget(node, name)?.value ?? null);
    syncNamedWidgetSerialization(data, NAMES);
    data.properties = { ...(data.properties || {}), [STATE]: { ...data.widgets_values_named },
        [RECOVERY_SLOT_PROPERTY]: node.properties?.[RECOVERY_SLOT_PROPERTY] || widget(node, "recovery_slot")?.value || "",
        ...(node.properties?.[OWNER_PROPERTY] ? { [OWNER_PROPERTY]: node.properties[OWNER_PROPERTY] } : {}) };
}

export function linkedProvider(node) {
    return resolveProviderLink(node).source || null;
}

function providerState(node) {
    const { choice, fallback } = resolveProviderLink(node);
    const selected = Object.hasOwn(PROVIDER_MODES, choice) ? PROVIDER_MODES[choice] : null;
    const mode = selected || widget(node, "api_mode")?.value || MODES[0];
    return { mode, label: fallback || selected ? mode : "共享配置（执行时确定）/ Shared config at execution" };
}

export function effectiveMode(node) {
    return providerState(node).mode;
}

export function providerLabel(node) {
    return providerState(node).label;
}

function visible(node, w, show) {
    const converted = Object.hasOwn(w, "origType") && w.type?.startsWith("converted-widget");
    const connected = linked(node, w.name), coexisting = typeof node.updateComputedDisabled === "function";
    show = (show || (connected && coexisting)) && (!connected || coexisting) && !converted;
    w.t8H3ImageOriginal ||= { type: converted ? w.origType : w.type, compute: converted ? w.origComputeSize : w.computeSize,
        display: w.element?.style?.display || "" };
    if (!converted) {
        // Never convert a Vue combo into a socket to hide it. Vue owns
        // the widget type; restore the type before visibility on legacy hosts.
        if (!w.visibility) w.type = show ? w.t8H3ImageOriginal.type : "converted-widget";
        w.computeSize = show ? connected && coexisting ? () => [0, 20] : w.t8H3ImageOriginal.compute : () => [0, -4];
    }
    w.hidden = !show;
    if (w.element) {
        if (w.element.dataset) w.element.dataset.shouldHide = show && !connected ? "false" : "true";
        w.element.hidden = !show || Boolean(connected);
        if (w.element.style) w.element.style.display = show && !connected ? w.t8H3ImageOriginal.display : "none";
    }
}

export function refresh(node, compact = false) {
    const { mode, label } = providerState(node), local = mode === MODES[3], strata = mode === MODES[4], advanced = Boolean(node.t8H3ImageAdvanced);
    const dimensions = linked(node, "width") || linked(node, "height");
    for (const w of node.widgets || []) {
        if (!NAMES.includes(w.name) && w.name !== "api_key") continue;
        // The node has one Advanced toggle. Otherwise Vue keeps the native
        // advanced group folded even after this switch exposes its widgets.
        if (w.name !== "api_key") {
            w.advanced = false;
            if (w.options?.advanced) w.options.advanced = false;
        }
        // Vue snaps edits to the grid starting at min. Keep every legal
        // integer (including 5000), just like the shared provider.
        if ((w.name === "llm_max_tokens" || w.name === "local_max_tokens")
            && w.options?.min === 256 && (w.options.step2 === 1024 || w.options.step === 10240)) {
            w.options.step2 = 1;
            w.options.step = 10;
        }
        let show = NAMES.indexOf(w.name) < 5 || advanced;
        if (w.name === "aspect_ratio" && dimensions) show = false;
        if (w.name.startsWith("local_") || w.name === "seed") show = local && advanced;
        if (["local_model", "local_mmproj"].includes(w.name)) show = local;
        if (w.name === "llm_max_tokens") show = !local && !strata && advanced;
        if (["ai_workshop_model", "custom_model", "openai_base_url"].includes(w.name)) {
            show = !local && !strata && advanced
                && (w.name !== "ai_workshop_model" || mode === MODES[1])
                && (w.name !== "openai_base_url" || mode === MODES[2]);
        }
        if (w.name.startsWith("recovery_")) show = false;
        if (w.name === "api_key") show = !local && !strata;
        visible(node, w, show);
    }
    if (node.t8H3ImageProvider) node.t8H3ImageProvider.label = `实际渠道 / Effective: ${label}`;
    if (node.computeSize && node.setSize) {
        const layout = (node.widgets || []).map(w => `${w.name}:${w.hidden}:${Boolean(linked(node, w.name))}`).join("|");
        // DOM widgets can report their allocated height back as a new minimum.
        // Reapplying that on an unchanged layout creates an ever-growing node.
        if (compact || node.t8H3ImageLayout !== layout) {
            const width = Math.max(node.size?.[0] || 550, 480), height = node.computeSize([width, 0])[1];
            if (Number.isFinite(height)) node.setSize([width, height]);
        }
        node.t8H3ImageLayout = layout;
    }
    node.setDirtyCanvas?.(true, true);
}

export function drawLinked(node, ctx) {
    if (node.flags?.collapsed || typeof node.updateComputedDisabled !== "function" || !ctx?.fillText) return;
    ctx.save(); ctx.fillStyle = "#aaa"; ctx.font = "12px sans-serif";
    for (const name of ["prompt", "locked_text"]) {
        const w = widget(node, name);
        if (w && linked(node, name) && Number.isFinite(w.last_y)) ctx.fillText(`${name}（已连接）`, 14, w.last_y + 14);
    }
    ctx.restore();
}
