// Kling 4.5 controls. The saved order is independent from LiteGraph's live
// widget order (converted sockets, actions and the section picker can move).
import { effectiveMode, linkedProvider, providerLabel } from "./h3_image_ui.mjs";

export const ID = "Kling45PromptEnhancerT8";
export const STATE = "t8_kling45_widgets_v1";
export const NAMES = [
    "prompt", "target_channel", "task_type", "duration_seconds", "shot_count", "total_chars",
    "split_mode", "prompt_count", "active_part", "output_language", "director_profile", "performance_mode",
    "api_mode", "local_model", "local_mmproj", "ai_workshop_model", "custom_model", "openai_base_url",
    "image_roles", "analysis_only_images", "original_prompt", "edit_range", "edit_excerpt", "include_next_beat",
    "revision_output", "keep", "trim_start", "ratio", "resolution", "sound_mode", "bpm", "beat_offset", "beat_notes",
    "measure_audio", "cut_times", "system_prompt", "constraints", "locked_text", "reference_context",
    "skill_mode", "chapter", "rewrite_mode", "quality_mode", "media_policy", "allow_cloud_media",
    "allow_multiple_calls", "local_context_size", "local_max_tokens", "local_think_mode",
    "local_reasoning_effort", "local_video_sample_fps", "local_unload_policy", "local_comfy_memory_policy",
    "seed", "recovery_slot", "recovery_action"
];
export const widget = (n, k) => n.widgets?.find(w => w.name === k);
const value = (n, k) => widget(n, k)?.value;
const linked = n => new Set((n.inputs || []).filter(p => p.link != null).map(p => p.widget?.name || p.name));
const pages = [
    ["镜头与输出 / Shots", ["keep", "trim_start", "ratio", "resolution", "cut_times", "skill_mode", "chapter", "quality_mode", "rewrite_mode"]],
    ["创作约束 / Brief", ["system_prompt", "constraints", "locked_text", "reference_context"]],
    ["声画与节拍 / Sound", ["sound_mode", "bpm", "beat_offset", "beat_notes", "measure_audio"]],
    ["本地与渠道 / Writer", ["local_context_size", "local_max_tokens", "local_think_mode", "local_reasoning_effort",
        "local_video_sample_fps", "local_unload_policy", "local_comfy_memory_policy", "seed", "media_policy",
        "allow_cloud_media", "allow_multiple_calls"]],
    ["参考与返修 / Edit", ["image_roles", "analysis_only_images", "original_prompt", "edit_range", "edit_excerpt", "include_next_beat", "revision_output"]]
];
export const SECTIONS = pages.map(row => row[0]);
const defaults = new WeakMap();
const layout = new WeakMap();
const state = new WeakMap();
const extraPorts = new Set(["api_key", "performance_director_config", "character_performance_bible",
    "storyboard_director_config", "combat_camera_config", "color_style_config", "creator_style_config",
    "speech_reference"]);
const compactPorts = new Set([...extraPorts, "first_frame", "last_frame"]);
const portSpecs = new WeakMap();

// Classic canvas ignores the advanced flag for sockets. Use LiteGraph's own
// link-aware slot operations, never splice inputs or move a live connection.
// Keep the autogrow group's inputs exclusively under ComfyUI's control.
function syncPorts(node, advanced, network, task) {
    const specs = portSpecs.get(node);
    if (!specs?.size || !node.graph || !node.removeInput || !node.addInput) return;
    const wants = key => {
        if (key === "first_frame" || key === "last_frame")
            return advanced || !["text","first","last","reference"].includes(task) ||
                (key === "first_frame" ? task === "first" : task === "last");
        return advanced || (key === "api_key" && network);
    };
    for (let i = node.inputs.length - 1; i >= 0; i--) {
        const pin = node.inputs[i];
        if (!specs.has(pin.name) || pin.widget || pin.link != null || wants(pin.name)) continue;
        const floating = node.graph.floatingLinks?.values?.();
        if (floating && Array.from(floating).some(l => l.target_id === node.id && l.target_slot === i)) continue;
        node.removeInput(i);
    }
    for (const [key,spec] of specs) if (wants(key) && !node.inputs.some(p => p.name === key)) {
        node.addInput(key,spec.type,{shape:spec.shape,localized_name:spec.label});
    }
}

export function init(node) {
    const map = new Map();
    for (const key of NAMES) {
        const w = widget(node, key);
        if (w) map.set(key, w.value);
    }
    defaults.set(node, map);
    const pins = new Map();
    for (const input of node.inputs || []) if (!input.widget && compactPorts.has(input.name)) {
        pins.set(input.name, { type: input.type, shape: input.shape, label: input.localized_name || input.label });
    }
    portSpecs.set(node, pins);
    state.set(node, { advanced: false, page: 0 });
}
export function page(node, index, advanced = true) {
    const current = state.get(node);
    if (!current) return;
    current.advanced = Boolean(advanced);
    if (Number.isInteger(index) && pages[index]) current.page = index;
    if ("showAdvanced" in node) node.showAdvanced = current.advanced;
    refresh(node, true);
}
export function isOpen(node) { return Boolean(state.get(node)?.advanced); }

function portable(k, v) {
    if (k === "recovery_action") return "normal";
    if (typeof v !== "string") return v;
    if (/(?:\b(?:sk-|hf_|ghp_|github_pat_)[a-z0-9_-]{16,}|\bBearer\s+[\w.-]{12,}|data:[^;\s]+;base64,|[?&](?:signature|x-amz-signature|x-oss-signature|access_token|api_key)=|(?:^|\s)[a-z]:[\\/])/i.test(v)) return "";
    if (k === "openai_base_url" && v) {
        try {
            const u = new URL(v);
            if (!/^https?:$/.test(u.protocol) || u.username || u.password || u.search || u.hash) return "";
        } catch { return ""; }
    }
    return v;
}

function fits(w, key, v, fallback) {
    if (typeof v !== typeof fallback || v == null || !["number", "string", "boolean"].includes(typeof v)) return false;
    if (typeof v === "number") {
        if (!Number.isFinite(v)) return false;
        if (!["duration_seconds", "trim_start", "bpm", "beat_offset", "local_video_sample_fps"].includes(key) && !Number.isSafeInteger(v)) return false;
        if (v < w?.options?.min || v > w?.options?.max) return false;
    }
    if (!["local_model", "local_mmproj"].includes(key) && Array.isArray(w?.options?.values) && !w.options.values.includes(v)) return false;
    return true;
}

export function readMap(node, data) {
    const original = defaults.get(node);
    if (!original) return null;
    const named = [data?.properties?.[STATE], data?.widgets_values_named].filter(x => x && typeof x === "object" && !Array.isArray(x));
    const raw = Array.isArray(data?.widgets_values) ? [...data.widgets_values] : [];
    const linkedNames = new Set((data?.inputs || []).filter(p => p.link != null).map(p => p.widget?.name || p.name));
    if (!named.length && !raw.length) return null;
    // Some legacy exporters leave out the linked multiline widget. The
    // order of target/task is unambiguous; never infer a missing API key.
    if (linkedNames.has("prompt") && ["comfy", "api", "web", "zzai", "vibex"].includes(raw[0])
        && !["comfy", "api", "web", "zzai", "vibex"].includes(raw[1])) raw.unshift("");
    const cropAt = NAMES.indexOf("trim_start");
    if (raw.length === NAMES.length - 1 && typeof raw[cropAt] === "string" &&
        /^(?:adaptive|[0-9]+:[0-9]+)$/.test(raw[cropAt])) raw.splice(cropAt, 0, -1);
    const omitted = NAMES.filter(k => linkedNames.has(k) && !(k === "prompt" && raw[0] === ""));
    if (raw.length && raw.length + omitted.length === NAMES.length) {
        for (const key of omitted) raw.splice(NAMES.indexOf(key), 0, null);
    }
    if (raw.length > NAMES.length && typeof raw[NAMES.indexOf("analysis_only_images")] !== "boolean"
        && typeof raw[NAMES.indexOf("analysis_only_images")+1] === "boolean") raw.splice(NAMES.indexOf("image_roles"), 1);
    const map = {};
    for (const [i, key] of NAMES.entries()) {
        const w = widget(node, key), fallback = original.get(key);
        if (!w || !original.has(key)) continue;
        const selected = [...named.map(x => x[key]), raw[i]].find(x => fits(w, key, x, fallback) &&
            (!["local_model","local_mmproj"].includes(key) || x.trim()));
        map[key] = portable(key, selected ?? fallback);
    }
    return map;
}
export function project(node, data, map) {
    if (!map) return data;
    return { ...data, widgets_values_named: map, widgets_values: (node.widgets || []).map(w =>
        w.name === "api_key" ? "" : Object.hasOwn(map, w.name) ? map[w.name] : w.value) };
}
export function restore(node, map) {
    const cache = state.get(node);
    if (cache) delete cache.mapping;
    for (const [key, v] of Object.entries(map || {})) {
        const w = widget(node, key);
        if (!w) continue;
        w.value = v;
        if (w.inputEl) w.inputEl.value = String(v);
    }
    const key = widget(node, "api_key");
    if (key) key.value = "";
    const action = widget(node, "recovery_action");
    if (action) action.value = "normal";
}
export function serialize(node, data) {
    node.t8EnsureRecoverySlot?.(data);
    const map = {};
    for (const key of NAMES) {
        const v = value(node, key);
        map[key] = portable(key, v ?? defaults.get(node)?.get(key) ?? null);
    }
    data.properties = { ...data.properties, [STATE]: map };
    data.widgets_values_named = { ...map };
    data.widgets_values = Object.values(map);
}

const originals = new WeakMap();
function display(node, w, visible, pin) {
    const converted = Object.hasOwn(w, "origType") && w.type?.startsWith("converted-widget");
    const inline = typeof node.updateComputedDisabled === "function";
    const shown = !!((visible || pin && inline) && (!pin || inline) && !converted);
    if (!originals.has(w)) originals.set(w, { type: converted ? w.origType : w.type,
        size: converted ? w.origComputeSize : w.computeSize, display: w.element?.style?.display || "" });
    const base = originals.get(w);
    if (!converted) {
        if (!w.visibility && w.type !== "button") w.type = shown ? base.type : "converted-widget";
        w.computeSize = shown ? pin && inline ? () => [0,20] : base.size : () => [0,-4];
    }
    w.hidden = !shown;
    if (w.element) {
        w.element.hidden = !shown || !!pin;
        if (w.element.style) w.element.style.display = shown && !pin ? base.display : "none";
    }
}
// This is a local wiring preview, not an inference result. Do not serialize
// upstream elements, guess values of converted inputs, or read remote URLs.
function roleLabels(node, keys) {
    if (linked(node).has("image_roles")) return keys.map(() => "运行时输入 / Linked roles");
    const raw = String(value(node,"image_roles") || "").trim();
    if (!raw) return keys.map(() => "未指定用途 / No role");
    const roles = new Map();
    function add(k,v) {
        if (!keys.includes(k) || roles.has(k) || typeof v !== "string" || !v.trim() || [...v].length > 300)
            throw Error("bad role");
        roles.set(k,portable("image_roles",v.trim()) || "（已隐藏）");
    }
    try {
        if (raw.startsWith("{")) {
            const entries = Object.entries(JSON.parse(raw));
            // JSON.parse alone would silently keep only the last duplicate.
            const count = [...raw.matchAll(/"(?:\\.|[^"\\])*"\s*:/g)].length;
            if (count !== entries.length) throw Error("duplicate");
            for (const [k,v] of entries) add(k,v);
        } else {
            const lines = raw.split(/\r\n?|\n/).filter(s=>s.trim());
            lines.forEach((line,i)=>{
                const m = /^\s*(?:image|图)\s*([1-9])\s*[:：=]\s*(.*)$/i.exec(line);
                if (!m && /^\s*@?(?:image|图)[_\s]*\d+\s*[:：=]/i.test(line)) throw Error("bad slot");
                add(m ? "image"+m[1] : keys[i], m ? m[2] : line.trim());
            });
        }
        return keys.map(k=>roles.get(k) || "未指定用途 / No role");
    } catch {
        return keys.map(()=>"请核对端口与用途 / Check role keys");
    }
}

export function pictureRows(node) {
    const pins = linked(node);
    const frames = ["first_frame","last_frame"].filter(k=>pins.has(k));
    const keys = [...pins].filter(k=>/^reference_images\.image[1-9]$/.test(k)).sort();
    const roles = roleLabels(node,keys.map(k=>k.split(".")[1]));
    const route = value(node,"target_channel"), task = value(node,"task_type");
    const dynamic = ["analysis_only_images","task_type","target_channel","output_language"].some(k=>pins.has(k));
    const only = task === "analyze" || value(node,"analysis_only_images");
    return [...frames,...keys].map((socket,i)=>{
        const slot = socket.split(".").pop(), j = i-frames.length;
        const role = j<0 ? (socket==="first_frame" ? "首帧 / Start" : "尾帧 / End") : roles[j];
        let signal;
        if (dynamic) signal = "运行时确定 / Linked";
        else if (task==="analyze" || (j>=0 && only)) signal = "仅分析 / Analysis";
        else if (j<0) signal = route==="comfy" ? "@Image"+(i+1) : "端点 / Frame";
        else if (frames.length || !["api","zzai","vibex"].includes(route)) signal = "请检查入口 / Check target";
        else if (route==="zzai") signal = (value(node,"output_language")==="English" ? "Image " : "图")+(j+1);
        else signal = "@image_"+(j+1);
        return {socket,slot,role,signal};
    });
}

function referenceNotes(node, pins, refs, notes) {
    const cache = state.get(node);
    const text = pins.has("image_roles") ? "" : String(value(node,"image_roles") || "").trim();
    const current = new Map(), seen = new Set();
    for (const k of refs) {
        const id = node.inputs.find(p=>p.name===k)?.link;
        const link = node.graph?.links?.get?.(id) || node.graph?.links?.[id];
        const src = link ? link.origin_id+":"+link.origin_slot : "link:"+id;
        if (seen.has(src)) notes.push("同一输出连接多个参考口，请核对用途 / Repeated reference source.");
        seen.add(src);
        current.set(k,src);
    }
    if (!cache) return;
    if (!text) { delete cache.mapping; return; }
    // AutoGrow may rename image2 to image1 after image1 is disconnected.
    // Warn on a changed assignment, but never rewrite the user's role text.
    if (cache.mapping?.text !== text) cache.mapping = {text,sources:current};
    const previous = cache.mapping.sources;
    if ([...previous].some(([key,src])=>current.has(key) && current.get(key)!==src) ||
        [...current].some(([key,src])=>[...previous].some(([k,old])=>old===src && k!==key)))
        notes.push("接线或参考口顺序已变，请复核逐图用途 / Check reassigned reference roles.");
    if (!current.size) notes.push("已断开全部多参，原用途不参与写词 / Unused reference roles.");
    else if (roleLabels(node,[...current.keys()].sort().map(k=>k.split(".")[1])).some(v=>v.endsWith("/ Check role keys")))
        notes.push("用途编号与当前接线不符，请按端口名填写 / Check role keys.");
    else for (const [key,src] of current) if (!previous.has(key)) previous.set(key,src);
}

export function summary(node) {
    const pins = linked(node);
    const dur = pins.has("duration_seconds") ? null : Number(value(node, "duration_seconds"));
    const multi = value(node, "split_mode") === "segments";
    const count = multi ? Number(value(node, "prompt_count")) || (dur ? Math.ceil(dur/45) : 0) : 1;
    const shots = pins.has("shot_count") ? null : Number(value(node, "shot_count"));
    const refs = [...pins].filter(k => k.startsWith("reference_images."));
    const route = value(node, "target_channel"), task = value(node, "task_type");
    const notes = [];
    referenceNotes(node,pins,refs,notes);
    if (!multi && dur > 45) notes.push("单条最多 45 秒，请明确选择 segments / Switch to segments.");
    if (dur && count && (dur > count*45 || dur < count)) notes.push("请检查时长和条数 / Check duration and count.");
    if (multi && count && value(node, "active_part") > count) notes.push("当前段号超出条数 / Part out of range.");
    if (refs.length && !value(node, "analysis_only_images") && task !== "analyze"
        && (["comfy","web"].includes(route) || pins.has("first_frame") || pins.has("last_frame")))
        notes.push("该入口或端点与多参不兼容；请切换目标或选择参考图仅分析。");
    if (task !== "analyze" && pins.has("last_frame") && !pins.has("first_frame") && route !== "comfy")
        notes.push("该入口需要首帧 / A first frame is required.");
    if (dur && count && dur/count < (route === "zzai" ? 4 : 3)) notes.push("短片需生成后裁取；增强器不会实际剪片。");
    const source = linkedProvider(node);
    const local = String(effectiveMode(node)).includes("GGUF");
    const model = local ? String(value(source || node,"local_model") || "").split(/[\\/]/).pop() : "";
    const projector = local ? String(value(source || node,"local_mmproj") || "").split(/[\\/]/).pop() : "";
    return { route, task, writer: providerLabel(node), model: portable("local_model",model),
        projector: portable("local_mmproj",projector), seconds: dur || "auto", prompts: count || "auto",
        shots_per_prompt: shots || "auto", connected: [...pins], notes };
}
export function refresh(node, force = false) {
    const opts = state.get(node);
    if (!opts) return;
    const pins = linked(node), read = name => value(node, name);
    const task = read("task_type"), mode = String(effectiveMode(node)), source = linkedProvider(node);
    const split = read("split_mode") === "segments", mv = read("director_profile") === "mv";
    const refs = [...pins].some(k => k.startsWith("reference_images."));
    const visuallyLinked = refs || ["first_frame","last_frame","reference_video"].some(k => pins.has(k));
    const local = mode.includes("GGUF"), network = !local && mode !== "T8 Offline";
    const key = JSON.stringify([task,mode,!!source,split,mv,[...pins],opts.advanced,opts.page,read("target_channel"),
        read("shot_count"),read("duration_seconds"),read("prompt_count"),read("active_part"),read("media_policy"),
        read("analysis_only_images"), read("image_roles"), source && value(source,"local_model"), source && value(source,"local_mmproj")]);
    if (!force && layout.get(node) === key) return;
    layout.set(node, key);
    syncPorts(node, opts.advanced, network && !source, task);
    const basic = new Set(["prompt","target_channel","task_type","duration_seconds","shot_count","total_chars",
        "split_mode","output_language","director_profile","performance_mode","api_mode"]);
    if (split) for (const k of ["prompt_count","active_part"]) basic.add(k);
    if (local && !source) for (const k of ["local_model","local_mmproj"]) basic.add(k);
    if (!source && mode.includes("OpenAI")) for (const k of ["openai_base_url","custom_model"]) basic.add(k);
    if (!source && mode.includes("工坊")) basic.add("ai_workshop_model");
    if (task === "revise") for (const k of ["original_prompt","edit_range","edit_excerpt","include_next_beat","revision_output"]) basic.add(k);
    if (task === "analyze") basic.add("original_prompt");
    if (refs || task === "reference") for (const k of ["image_roles","analysis_only_images"]) basic.add(k);
    if (visuallyLinked && network) {
        basic.add("media_policy");
        if (read("media_policy") !== "description_only") basic.add("allow_cloud_media");
    }
    if ((split || read("shot_count") > 24) && network) basic.add("allow_multiple_calls");
    if (mv || pins.has("reference_audio")) for (const k of ["bpm","beat_offset","sound_mode"]) basic.add(k);
    if (opts.advanced) for (const k of pages[opts.page][1]) {
        if (k.startsWith("local_") && !local && k !== "local_video_sample_fps") continue;
        basic.add(k);
    }
    for (const w of node.widgets || []) {
        if (w.k45section) display(node,w,opts.advanced,false);
        else if (w.k45parts) display(node,w,split,false);
        else if (NAMES.includes(w.name) && !w.name.startsWith("recovery_")) display(node,w,basic.has(w.name),pins.has(w.name));
    }
    for (const pin of node.inputs || []) {
        const m = /^reference_images\.image([1-9])$/.exec(pin.name);
        if (m) pin.label = "参考图 " + m[1] + " / Ref " + m[1];
    }
    const shots = widget(node,"shot_count");
    if (shots) shots.label = split ? "每条镜数 / Shots per prompt" : "镜头数 / SHOTS (0: auto)";
    const provider = widget(node,"api_mode");
    if (provider) provider.label = source ? "共享配置优先 / Shared override" : "写词渠道 / Writer";
    const status = (node.widgets || []).find(w => w.k45status);
    if (status) {
        const plan = summary(node);
        status.label = (plan.notes.length ? "⚠ " : "") + plan.prompts + " 条 · " +
            plan.shots_per_prompt + " 镜/条 · " + plan.seconds + " s  |  " +
            (visuallyLinked ? "素材预检 / Inspect" : "预检 / Inspect");
    }
    const advanced = (node.widgets || []).find(w => w.k45advanced);
    if (advanced) advanced.label = (opts.advanced ? "▾ " : "▸ ") + "高级设置 / Advanced" +
        (source ? " · " + (summary(node).model || providerLabel(node)).slice(0,42) : "");
    const run = (node.widgets || []).find(w => w.k45run);
    if (run) run.label = network ? "▶ 仅增强 / Enhance only · " + (mode.includes("Strata") ? "Strata" : "云写词可能计费")
                                : "▶ 仅增强提示词 / Enhance only";
    if (node.computeSize && node.setSize) {
        const width = Math.max(500,node.size?.[0] || 536), computed = node.computeSize([width,0]);
        if (Number.isFinite(computed?.[1])) node.setSize([width, Math.max(390,computed[1])]);
    }
    node.setDirtyCanvas?.(true,true);
}
