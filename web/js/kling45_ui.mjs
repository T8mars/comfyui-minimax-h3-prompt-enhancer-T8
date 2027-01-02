// Kling 4.5 controls. The saved order is independent from LiteGraph's live
// widget order (converted sockets, actions and the section picker can move).
import { writerPreview } from "./h3_image_ui.mjs";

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
// LiteGraph now owns live input connections. Raw saved workflow records
// still use "link"; do not confuse the two during a widget reload.
export function connected(node, index) {
    if (!node?.inputs?.[index]) return false;
    if (node.graph && typeof node.isInputConnected === "function")
        return node.isInputConnected(index);
    return node.inputs[index].link != null;
}
export function inputLink(node, index) {
    if (!node?.inputs?.[index]) return null;
    if (node.graph && typeof node.getInputLink === "function") return node.getInputLink(index);
    const id=node.inputs[index].link, links=node.graph?.links;
    if (id==null) return null;
    return links?.get?.(id) || links?.[id] || {id};
}
const linked = n => new Set((n.inputs || []).filter((_,i) => connected(n,i)).map(p => p.widget?.name || p.name));
const pages = [
    ["导演接线与质检 / Director", ["skill_mode", "chapter", "quality_mode", "rewrite_mode"]],
    ["创作约束 / Brief", ["system_prompt", "constraints", "locked_text", "reference_context"]],
    ["声画与节拍 / Sound", ["sound_mode", "bpm", "beat_offset", "beat_notes", "measure_audio"]],
    ["本地与渠道 / Writer", ["local_context_size", "local_max_tokens", "local_think_mode", "local_reasoning_effort",
        "local_video_sample_fps", "local_unload_policy", "local_comfy_memory_policy", "seed", "media_policy",
        "allow_cloud_media", "allow_multiple_calls"]],
    ["参考与返修 / Edit", ["image_roles", "analysis_only_images", "original_prompt", "edit_range", "edit_excerpt", "include_next_beat", "revision_output"]],
    ["画幅与切点 / Framing & cuts", ["keep", "trim_start", "ratio", "resolution", "cut_times"]]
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
        return key === "api_key" ? network : advanced;
    };
    for (let i = node.inputs.length - 1; i >= 0; i--) {
        const pin = node.inputs[i];
        if (!specs.has(pin.name) || pin.widget || connected(node,i) || wants(pin.name)) continue;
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
    // Raw runtime dumps from some hosts include action buttons. Normal saves
    // never do. Confirm both boolean anchors and the numeric seed before
    // removing presentation-only values, leaving all user strings in place.
    const analysis = NAMES.indexOf("analysis_only_images");
    if (raw.length > NAMES.length && typeof raw[analysis] !== "boolean") {
        for (const gap of [4,2,1]) {
            if (raw.length >= NAMES.length+gap && typeof raw[analysis+gap] === "boolean" &&
                typeof raw[NAMES.indexOf("include_next_beat")+gap] === "boolean" &&
                Number.isInteger(raw[NAMES.indexOf("seed")+gap])) {
                raw.splice(NAMES.indexOf("image_roles"),gap);
                break;
            }
        }
    }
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
        const link = inputLink(node,node.inputs.findIndex(p=>p.name===k));
        const src = link?.origin_id!=null ? link.origin_id+":"+link.origin_slot : "link:"+(link?.id??k);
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

// The preview never runs upstream code. Only T8 Prompt Text is a literal;
// all other linked values are unknown until ComfyUI validates the graph.
function literal(node, key, pins) {
    if (!pins.has(key)) return String(value(node,key) ?? "");
    const link = inputLink(node,node.inputs?.findIndex(p => (p.widget?.name || p.name) === key));
    const src = link?.origin_id!=null && node.graph?.getNodeById?.(link.origin_id);
    if (!src || src.mode || (src.comfyClass || src.type) !== "T8PromptText" || link.origin_slot !== 0 ||
        linked(src).has("text")) return null;
    return typeof value(src,"text") === "string" ? value(src,"text") : null;
}

function quantity(raw) {
    if (!raw || /^\d/.test(raw)) return Number(raw || 0);
    let n = 0, d = 0;
    for (const c of raw.replaceAll("两","二")) {
        if (c === "十" || c === "百") { n += (d || 1)*(c === "十" ? 10 : 100); d = 0; }
        else d = "零一二三四五六七八九".indexOf(c);
    }
    return n+d;
}

// Only normalize numeric hints; never rewrite the user's text or linked widget.
function numericWidth(text) {
    return text.replace(/[０-９．：]/g, c => String.fromCharCode(c.charCodeAt(0)-0xfee0));
}

// Match the backend's decimal half-up clock, including collapsed adjacent cuts.
function readStamp(item) {
    const m = /^(?:(\d+):)?(\d+)(?:\.(\d+))?(?:秒钟?|s(?:ec(?:ond)?s?)?)?$/i.exec(item);
    if (!m) return NaN;
    const fraction = Number((m[3] || "").slice(0,7).padEnd(7,"0"));
    const micros = Number(m[2])*1e6 + Math.round(fraction/10);
    if (m[1] && micros >= 60e6) return NaN;
    return (Number(m[1] || 0)*60e6 + micros)/1e6;
}

function scriptHints(body, times = null) {
    const stamp = /^\s*(?:[-*•]\s*)?(?:\d+(?:\.\s+|[、)）]\s*))?(?:(?:镜头?|shot)\s*#?[0-9一二三四五六七八九十百]+|第[0-9一二三四五六七八九十百]+镜头?)?[\s:：,、\[【(（]*((?:\d{1,2}:)?\d+(?:\.\d+)?)\s*(?:秒钟?|s(?:ec(?:ond)?s?)?(?![a-z]))?\s*(?:到|至|~|～|–|—|->?|→)\s*((?:\d{1,2}:)?\d+(?:\.\d+)?)\s*(?:秒钟?|s(?:ec(?:ond)?s?)?(?![a-z]))?/i;
    let time = 0, shots = 0;
    for (const line of body.split("\n")) {
        const m = line.match(stamp);
        if (!m) { if (shots && line.trim()) return null; continue; }
        const tail = line.slice(m[0].length);
        if (!tail.trim() || (!/[秒:s镜\[【(（]/i.test(m[0]) && !/^\s*[:：\]】)）]/.test(tail))) return null;
        const end = readStamp(m[2]);
        if (time !== readStamp(m[1]) || !Number.isFinite(end) || end <= time) return null;
        time = end; shots++;
        times?.push(end);
    }
    return time >= 1 && shots <= (times ? 600 : 120) ? {seconds:time,shots,script:true} : null;
}

// Hints, not a second scheduler. Never change a widget, infer an API key,
// cache the text in the saved graph, or interpret quoted dialogue as controls.
export function briefHints(text) {
    if (!text?.trim() || text.length > 24000) return {};
    const masked = numericWidth(text).replace(/[ \t]+/g," ").replace(/“[^”]*”|「[^」]*」|『[^』]*』|‘[^’]*’|"[^"]*"|(?<![a-z0-9])'[^']*'/gi," ");
    if (/[“「『‘"]/.test(masked)) return {};
    const yes = re => [...masked.matchAll(re)].filter(m =>
        !/(?:不要|不是|不(?:要)?(?:做|拍|用|需|是|要|采用|使用|加入|选择)|取消|而非|避免|禁止|无需|\b(?:not|no|never|without|avoid|don't|do not)(?: (?:a|an|the|use|make|shoot)){0,2})\s*$/i
            .test(masked.slice(Math.max(0,m.index-32),m.index)));
    const mv = !!yes(/音乐录像|音乐视频|编舞|随(?:着)?节拍|卡点|舞曲|(?<![a-z0-9_])(?:MV|music video|choreograph[a-z]*|K[- ]?pop)(?![a-z0-9_])/gi).length;
    const clock = scriptHints(masked);
    if (clock) return {...clock,mv};
    const before = m => masked.slice(Math.max(0,m.index-32),m.index).trim();
    const secondsLabel = yes(/(?:总秒数|(?:总?时长|片长|全长|\bduration)\s*[(（]\s*(?:秒|s|seconds?)\s*[)）])\s*[:：=为]\s*(\d+(?:\.\d+)?|[零一二两三四五六七八九十百]{1,6})\s*(?=[，,。；;！!\n]|\.(?:\s|$)|$)/gi)
        .find(m=>quantity(m[1])>=1);
    const shotsLabel = yes(/(?:镜头(?:总数|数(?:量)?)|总镜数|\b(?:shot count|shots))\s*[:：=为]\s*(\d+|[零一二两三四五六七八九十百]{1,6})\s*(?=[，,。；;！!\n]|\.(?:\s|$)|$)/gi)
        .find(m=>quantity(m[1])>0);
    // Keep the cutaway's local duration out of the running time (see _CUTAWAY).
    const inserts = new Set();
    const cutaway = /(?:切(?:换)?[到至向]|\bcuts? (?:away )?to\b)[^，,。;；!！?？\n]{1,64}?(?<![\d.第至到\-–—~～])(\d+(?:\.\d+)?|[零一二两三四五六七八九十百]{1,6})\s*(?:秒钟?|s(?:ec(?:ond)?s?)?\b)(?:后)?\s*[,，。;；.]?\s*(?:再?切回|(?:then )?cuts? back\b)/dgi;
    for (const m of masked.matchAll(cutaway)) inserts.add(m.indices[1][0]);
    const durations = new Set();
    for (const m of yes(/(?<![\d.])(\d+(?:\.\d+)?|[零一二两三四五六七八九十百]{1,6})\s*(?:秒|-?\s*s(?:ec(?:ond)?s?)?(?![a-z]))/gi)) {
        const prev = before(m), after = masked.slice(m.index+m[0].length,m.index+m[0].length+15).trim();
        const dur = quantity(m[1]);
        if (/(?:总长|片长|全片|共计?|时长|duration|runtime|total)\s*(?:为|是|约|[:：=])?$/i.test(prev)) {
            durations.clear(); durations.add(dur); break;
        }
        if (inserts.has(m.index)) continue;
        if (/(?:[第前后每到至:：\-–—~～]|最后|等|停|停留|停顿|等待|延迟|持续|只剩|倒计时|保留|静止|定格|每镜|倒数|保持|\b(?:at|after|for|last|first|hold|until|per))$/i.test(prev)
            || /^(?:后|前|时|内|处|再|至|到|钟?[的地]?(?:停|静止)|[-~–—～]|later\b|into\b|remaining\b|each\b)/i.test(after)) continue;
        if (dur >= 1) durations.add(dur);
    }
    const single = yes(/一镜到底|(?<![a-z0-9_])(?:single (?:continuous )?(?:take|shot)|one[- ]take)(?![a-z0-9_])/gi)
        .some(m => !/(?:每(?:个)?(?:镜头?|段)|each (?:shot|segment))[^，,。;；\n]{0,10}$/i.test(before(m)));
    const count = yes(/(?<![\d.第\-–至到零一二两三四五六七八九十百])(\d+|[零一二两三四五六七八九十百]{1,6})\s*(?:个?镜头|镜(?!头|到|片|子|面|像|位)|-?\s*(?:shots?|cuts?)(?![a-z0-9_]))/gi)
        .find(m => (quantity(m[1]) > 0 || /cut/i.test(m[0])) &&
            !/(?:第|最后|倒数|前|后|下|上|每|另|开始|开头|镜头|\b(?:first|last|next|previous|shots?))$/i.test(before(m)));
    return {seconds:secondsLabel ? quantity(secondsLabel[1]) : durations.size === 1 ? [...durations][0] : 0,
        shots:single ? 1 : shotsLabel ? quantity(shotsLabel[1]) : count ? quantity(count[1])+Number(/cut/i.test(count[0])) : 0, mv};
}

// Accept the same delivery-axis notation as _schedule: interior cuts alone
// or the same list with either endpoint. Do not guess a connected duration.
function cutCount(raw,duration) {
    if (!duration || !raw?.trim()) return null;
    const points = numericWidth(raw).replace(/(\d)[ \t　]+(?=秒|s)/gi,"$1")
        .split(/[,，;；\s]+/).filter(Boolean).map(readStamp);
    if (!points.length || !points.every(Number.isFinite)) return 0;
    if (points[0] !== 0) points.unshift(0);
    if (points.at(-1) !== duration) points.push(duration);
    return points.every((t,i) => !i || t > points[i-1]) ? points.length-1 : 0;
}

// Film boundaries are not shot cuts. Work in integer microseconds so a
// displayed range never straddles a cut that the backend would reject.
function filmRanges(edges, target, cap=120, exact=false) {
    const n = edges.length-1;
    if (n<1 || n>600 || cap<1 || cap>120 || target>100 || exact && n%cap) return null;
    const total = edges[n];
    let paths = new Map([[0, {cost:0, stops:[]}]]);
    for (let k=1;k<=(target || Math.min(100,n));k++) {
        const layer = new Map();
        for (const [i,path] of paths) {
            for (let j=i+(exact ? cap : 1);j<=Math.min(i+cap,n);j++) {
                const length = edges[j]-edges[i];
                if (length>45e6) break;
                if (length<1e6 || (target && (n-j<target-k || n-j>cap*(target-k) ||
                        total-edges[j]<(target-k)*1e6 || total-edges[j]>45e6*(target-k)))) continue;
                const cost = path.cost+length*length;
                if (!layer.has(j) || layer.get(j).cost>cost) layer.set(j,{cost,stops:[...path.stops,j]});
            }
        }
        if (layer.has(n) && (!target || target===k)) return [0,...layer.get(n).stops];
        paths = layer;
    }
    return null;
}

function storyPreview(read, task, text, pins, custom, hints) {
    const warnings = [], unknown = text===null;
    const masked = numericWidth(text || "").replace(/“[^”]*”|「[^」]*」|『[^』]*』|‘[^’]*’|"[^"]*"/g," ");
    const lines = [];
    let source = "writer", timing, headingCount = 0, perPart=0, suggestedCount=0;
    let timedShots=false;
    if (["revise","analyze","reconstruct"].includes(task)) warnings.push("整片写词与分析、拆片、局改互斥，请切换 single。");
    if (text!=null && !text.trim()) warnings.push("请填写整片故事或时间稿。");
    if (text?.trimStart().startsWith("{")) {
        source = "events";
        try {
            const sheet = JSON.parse(text);
            if (!Array.isArray(sheet.events) || !sheet.events.length || sheet.events.length>600) throw Error();
            let last=0;
            for (const e of sheet.events) {
                if (+e.start!==last || !(+e.end>last)) throw Error();
                lines.push(last=+e.end);
            }
            if (+sheet.duration!==last) throw Error();
            timing=last;
            timedShots=sheet.source_format==="timed_shots";
            if (!custom?.trim() && !pins.has("cut_times") && !pins.has("prompt_count") && !Number(read("prompt_count"))
                && Array.isArray(sheet.part_breaks)) custom=sheet.part_breaks.join(",");
        } catch { lines.length=0; warnings.push("请核对事件表 JSON、全长和连续的起止时间。"); }
    } else if (scriptHints(numericWidth(text || ""), lines)) {
        source="timeline";
        timedShots=true;
        timing=lines.at(-1);
    } else {
        lines.length=0;
        headingCount=[...masked.matchAll(/(?:^|[\n。；;])\s*(?:第\s*(?:[0-9]{1,3}|[一二两三四五六七八九十百]{1,4})\s*段|(?:part|segment)\s*#?\d{1,3}\b)\s*[:：、]\s*/gi)].length;
        if (headingCount) source="headings";
        const extract = re => {
            const match=[...masked.matchAll(re)].find(m=>!/(?:不要|不拍|不是|不分|不想|not|avoid)\s*$/i.test(masked.slice(0,m.index)));
            return quantity(match?.[1] || match?.[2]);
        };
        if (!headingCount && !custom?.trim())
            suggestedCount=extract(/(?:分为|分成|分作|分做|共|拆为|拆成|拆作)\s*(\d+|[零一二两三四五六七八九十百]{1,6})\s*(?:个?段(?:落)?|条(?:提示词|投喂词))|\b(?:split into |in |make )?(\d+)[ -]+(?:parts|segments|prompts)\b/gi);
        perPart=extract(/(?:每(?:个)?(?:段|条)(?:提示词)?|each (?:part|prompt|segment))\s*(?:约|为|有|用|:|：|含|分)?\s*(\d+|[零一二两三四五六七八九十百]{1,6})\s*(?:个?镜头|镜(?!片|面|位)|shots?\b)|\b(\d+)\s+shots?\s+(?:per|each)\s+(?:part|segment|prompt)\b/gi);
        for (const m of masked.matchAll(/(?<![\d.])(\d+(?:\.\d+)?|[零一二两三四五六七八九十百]{1,6})\s*(?:分钟|分(?=\s*(?:[0-9零一二两三四五六七八九十]+秒|半))|\s*[- ]?min(?:ute)?s?\b)(?:\s*(\d+(?:\.\d+)?|[零一二两三四五六七八九十百]{1,6})\s*(?:秒|s(?:ec(?:ond)?s?)?\b)|\s*(半))?/gi)) {
            if (/(?:不要|不拍|不是|第|每段|等|停留|最后|前|后|after|wait|at|for)\s*$/i.test(masked.slice(0,m.index)) ||
                /^\s*(?:后|前|处|时|later\b|into\b)/i.test(masked.slice(m.index+m[0].length))) continue;
            timing=quantity(m[1])*60+(m[3]?30:quantity(m[2]));
            break;
        }
    }
    const dur = read("duration_seconds")==null ? null :
        Number(read("duration_seconds")) || timing || hints.seconds || (!unknown ? 90 : null);
    if (timing && lines.length && timing!==dur && dur) warnings.push("交付时长与原稿不符，设为 0 可沿用原稿。");
    let count=Number(read("prompt_count")) || headingCount || suggestedCount;
    let shots=pins.has("shot_count") ? null : Number(read("shot_count")) || perPart || null;
    const active=()=>count===1?1:Number(read("active_part"));
    if (count && headingCount && count!==headingCount) warnings.push("标题段数与提示词条数不符。");
    const edges=[0,...lines.map(x=>Math.round(x*1e6))];
    let stops;
    if (dur && custom?.trim()) {
        const times = numericWidth(custom).replace(/(\d)[ \t　]+(?=秒|s)/gi,"$1").split(/[,，;；\s]+/).filter(Boolean).map(readStamp);
        if (times[0]!==0) times.unshift(0);
        if (times.at(-1)!==dur) times.push(dur);
        if (lines.length) stops=times.map(t=>edges.indexOf(Math.round(t*1e6)));
        if (times.some((t,i)=>!Number.isFinite(t) || i && (t-times[i-1]<1 || t-times[i-1]>45)) ||
                stops?.includes(-1) || count && count!==times.length-1)
            warnings.push("请核对分段点、事件边界和条数，每条 1–45 秒。");
        count=times.length-1;
    } else if (lines.length && !pins.has("prompt_count") && !pins.has("cut_times")) {
        stops=filmRanges(edges,count,shots || 120,!!(timedShots && shots));
        if (!stops) warnings.push("当前时码无法完整分段，请检查每镜时长和分段数。");
        else count=stops.length-1;
    } else if (!count && dur && !unknown) count=Math.min(100,Math.ceil(dur/30));
    if (pins.has("prompt_count") || pins.has("cut_times")) count=null;
    if (count>100 || dur>3600) warnings.push("整片上限 3600 秒、100 段。");
    if (timedShots && stops && !pins.has("shot_count")) {
        if (shots && stops.some((x,i)=>i && x-stops[i-1]!==shots)) warnings.push("时间稿每行一镜，请将镜头数设为 0。");
        if (active()>=1 && active()<stops.length) shots=stops[active()]-stops[active()-1];
    }
    if (source==="events" && shots && stops?.some((x,i)=>i && x-stops[i-1]>shots))
        warnings.push("分段内的定时事件比指定镜头多，请增加镜数或使用自动镜数。");
    if (shots>120) warnings.push("每条最多 120 镜。");
    if (source==="writer" && !shots && count && hints.shots && (hints.shots<count || hints.shots>120*count))
        warnings.push("全片镜数无法分配到各段，请检查镜数或条数。");
    return {task, multi:true, film:true, source:unknown?"unknown":source, dur,count,active:active(),shots,
        warnings, estimated:true,unknown,mv:read("director_profile")==="mv" || (read("director_profile")==="auto" && !!hints.mv)};
}

function previewPlan(node,pins) {
    const read = k => pins.has(k) ? null : value(node,k);
    const task = read("task_type"), multi = read("split_mode") === "segments";
    const text = literal(node,"prompt",pins);
    const original = literal(node,"original_prompt",pins);
    const source = task === "revise" ? original : text;
    const hints = task === "analyze" ? {} : briefHints(source);
    if (read("split_mode")==="story")
        return storyPreview(read, task, text, pins, literal(node,"cut_times",pins), hints);
    if (task === "revise" && !hints.script) { delete hints.seconds; delete hints.shots; }
    const known = !!source?.trim() && task !== "analyze" && task !== "revise";
    const mv = read("director_profile") === "mv" || (read("director_profile") === "auto" &&
        (task === "revise" ? !!briefHints(text).mv : !!hints.mv));
    const dur = read("duration_seconds") == null ? null : Number(read("duration_seconds")) || hints.seconds || (known ? 10 : 0);
    const count = multi ? (read("prompt_count") == null ? null : Number(read("prompt_count")) ||
        (dur ? Math.ceil(dur/45) : 0)) : (read("split_mode") == null ? null : 1);
    const active = count === 1 ? 1 : Number(read("active_part"));
    const custom = literal(node,"cut_times",pins);
    let shots = read("shot_count") == null ? null : Number(read("shot_count")) || hints.shots;
    const cuts = cutCount(custom,dur);
    if (cuts && !read("shot_count") && !pins.has("shot_count") && (!hints.shots || hints.script) && task !== "revise")
        shots = cuts;
    if (!shots && known && dur && count && !custom?.trim() && !pins.has("shot_count") && !pins.has("cut_times")) {
        const length = Number.isInteger(dur) ? Math.floor(dur/count)+Number(active <= dur%count) : dur/count;
        const rough = length/(mv ? 4 : 6);
        const rounded = rough%1 === .5 ? Math.floor(rough) + Math.floor(rough)%2 : Math.round(rough);
        shots = length <= 8 ? 1 : Math.min(12, Math.max(2,rounded));
    }
    const warnings = [];
    if (text != null && !text.trim() && !["analyze","reconstruct"].includes(task))
        warnings.push("请输入创意或修改要求 / Add a brief.");
    if (task === "revise") {
        if (original != null && !original.trim()) warnings.push("请粘贴原稿 / Paste the original script.");
        if (read("edit_range")?.trim() && read("edit_excerpt")?.trim())
            warnings.push("返修时段和原句只能填一种 / Choose range or excerpt, not both.");
    }
    if (read("duration_seconds") && hints.seconds && dur !== hints.seconds)
        warnings.push("时长与原稿不同，控件优先；返修需保留原时长。");
    if (read("shot_count") && hints.shots && shots !== hints.shots)
        warnings.push("镜头数与原稿不同，控件优先；返修需保留原镜数。");
    if (custom?.trim() && task === "revise") warnings.push("返修固定原时间轴，请清空切点 / Clear custom cuts.");
    else if (custom?.trim() && count===1) {
        if (cuts===0 || cuts && shots && cuts!==shots)
            warnings.push("切点无效或与镜数不符。请按交付秒数递增，3 镜只填两个内部切点，如 2,5。");
        if (hints.script) warnings.push("手填切点会覆盖原稿时间码；保留原节奏请清空切点。");
    }
    if (count>1 && (custom?.trim() || hints.shots && !read("shot_count") && !pins.has("shot_count")))
        warnings.push("多条请清空单条切点，并在「每条镜数」明确分配。");
    if (shots > 120) warnings.push("每条最多 120 镜，请减少镜数或分段。");
    if (read("trim_start") >= 0 && read("trim_start") != null && (
            !["free","auto"].includes(read("keep")) ||
            read("keep")==="auto" && (pins.has("first_frame") || pins.has("last_frame"))))
        warnings.push("自定义裁取只适用于 free。到「画幅与切点」恢复起点 -1 或选择 free。");
    const estimated = !!(dur && !read("duration_seconds") || shots && !read("shot_count"));
    return {task, multi, dur, count, active, shots, mv, estimated, warnings, unknown:text===null};
}

const reviewTerms = new Map([
    ["camera_motion_review","固定机位与跟移是否矛盾"],
    ["face_visibility_review","是否露出本应遮挡的脸"],
    ["unrequested_voiceover","是否多出旁白"],
    ["unrequested_caption","是否多出字幕"],
    ["hidden_mouth_lip_sync_review","口型与遮挡"],
    ["prop_hand_change_without_transfer","持物手是否换边"],
    ["screen_direction_reversal_review","画面运动方向是否反转"],
    ["prop_owner_reappears","交接后物品归属"],
    ["loop_direction_mismatch","循环首尾方向"],
    ["loop_boundaries_unobserved","循环首尾状态"]
]);

export function reviewRows(findings) {
    if (!Array.isArray(findings)) return [];
    const rows = [];
    for (const f of findings.slice(0,8)) {
        if (!Number.isInteger(f?.shot) || !Number.isInteger(f?.part)) continue;
        const cues = Array.isArray(f.check) ? f.check.map(k=>reviewTerms.get(k)).filter(Boolean) : [];
        rows.push("第 "+f.part+" 段 · 镜头 "+f.shot+"："+(cues.join("、") || "详见技术详情"));
    }
    if (findings.length > 8) rows.push("另有 "+(findings.length-8)+" 处，请查看技术详情。");
    return rows;
}

function plannedMedia(node, pins, source, writer) {
    const lines = [];
    if (pins.has("reference_video")) {
        const policy = value(node,"media_policy");
        const fps = source && writer.includes("GGUF") ? source : node;
        const rate = linked(fps).has("local_video_sample_fps") ? null : Number(value(fps,"local_video_sample_fps"));
        let detail;
        if (pins.has("media_policy") || !writer)
            detail = "处理方式运行时确定";
        else if (writer==="T8 Offline" || policy==="description_only") detail = "不读画面，仅用文字";
        else if (policy==="original_video") detail = "请求原片，可能含声；需渠道支持及授权";
        else if (writer.includes("Strata")) detail = "Strata 抽帧，实际覆盖以运行报告为准";
        else detail = "仅抽帧"+(rate>=.25 && rate<=8 ? " · 目标 "+rate+" fps" : "")+"，不读取视频原声";
        lines.push("参考视频 / VIDEO  ·  "+detail);
    }
    if (pins.has("reference_audio")) {
        const detail = pins.has("measure_audio") ? "是否测量在运行时确定" :
            value(node,"measure_audio")===false ? "测量已关闭" : "仅本地分析节拍，不转录";
        lines.push("参考音频 / AUDIO  ·  "+detail+"，不发送原音频");
    }
    return lines;
}

// Report the writer's actual selection, not the requested chapter or a
// version inferred from this browser's assets. Don't echo unknown details.
export function reviewDirector(data) {
    const d = data?.director;
    if (!data?.generation_calls || !d) return [];
    const ids = Array.isArray(d.used) ? d.used.filter(x=>/^X[0-9]{2,3}$/.test(x)).slice(0,2) : [];
    const source = d.source==="verified_chapter" ? "已校验本地章节" : "内置规则";
    const version = /^\d+\.\d+\.\d+$/.test(d.pack_version) ? "本地包 v"+d.pack_version : "";
    const mv = /^verified_\d+\.\d+\.\d+$/.test(d.mv) ? "MV Skill "+d.mv.slice(9) : "";
    const notes = {
        legacy_pack_upgrade_available: "本地包仍是旧版，升级后可使用整片导演资料。",
        verified_skill_unavailable_using_builtin: "本地包未安装或未通过校验，已使用内置规则。",
        private_pack_local_only_builtin_selected: "私有章节仅供本地 GGUF，当前使用内置规则。",
        no_verified_cue_index_builtin_selection: "未读取到匹配的索引，自动选章只使用内置线索。",
        selected_chapter_not_verified: "选中章节未通过校验，未使用该章原文。",
        mv_verified_pack_unavailable: "未验证本地 MV 包，使用内置 MV 规则。"
    };
    const reason = String(d.selection || "").startsWith("ambiguous") ? "多个动作冲突，未指定章节" : "未指定章节";
    const row = ["导演 "+(data.director_profile || "auto"),source,version,ids.join(" / ") || reason,mv];
    const flags = Array.isArray(d.notes) ? d.notes.filter(key=>Object.hasOwn(notes,key)).map(key=>notes[key]) : [];
    const methods = [];
    if (d.film_methods) {
        const sourceName = key => /^(?:kling45-motion-director|direct-story-film)\/\d+\.\d+\.\d+$/.test(key) ? key : "内置";
        methods.push("事件接力 · "+sourceName(d.film_methods.turns));
        if (d.film_methods.production !== "off") methods.push("整片制作 · "+sourceName(d.film_methods.production));
    }
    for (const p of d.part_methods || []) {
        const ids=Array.isArray(p?.used) ? p.used.filter(x=>/^X[0-9]{2,3}$/.test(x)) : [];
        if (ids.length) methods.push("第 "+p.part+" 条 · "+(p.source==="verified_chapter"?"本地":"内置")+" "+ids.join(" / "));
    }
    return [row.filter(Boolean).join("  ·  "), ...methods, ...new Set(flags)];
}

export function reviewMedia(report) {
    const lines = [], video = report?.video_samples, sound = report?.sound?.measured;
    const via = report?.media_evidence?.reference_video;
    if (Array.isArray(video?.samples) && video.samples.length && Number.isFinite(video.largest_gap)) {
        const gaps = Array.isArray(video.possible_cut_intervals) ? video.possible_cut_intervals.length : null;
        lines.push("视频：抽帧 "+video.samples.length+" 帧，最大间隔 "+video.largest_gap+" 秒"+
            (gaps==null ? "" : "，"+gaps+" 个候选区间")+"；不能据此确认剪点。");
    } else if (via==="original_video_with_possible_audio") lines.push("视频：原片已提供给写词渠道，可能含声。");
    else if (via==="strata_sampled_frames") lines.push("视频：已使用 Strata 抽帧。");
    else if (via==="unread" || via==="description_only") lines.push("视频：本次未读取画面。");
    if (Number.isSafeInteger(sound?.onset_count) && sound.onset_count>=0) {
        const bpm = sound.estimated_bpm;
        lines.push("音频：本地检测到 "+sound.onset_count+" 个起音点，"+
            (Number.isFinite(bpm) && bpm>0 ? "估算 "+bpm+" BPM" : "未估出稳定速度")+"。");
    } else if (report?.media_evidence?.reference_audio==="unread") lines.push("音频：本次未测量。");
    return lines;
}

export function summary(node, prepared = null) {
    const pins = linked(node);
    const { source, mode:writer, label } = writerPreview(node);
    const local = writer.includes("GGUF"), network = writer ? !local && writer !== "T8 Offline" : null;
    const preview = prepared || previewPlan(node,pins);
    const {dur, count, shots, multi, task, active, mv, estimated, warnings, unknown, film} = preview;
    const refs = [...pins].filter(k => k.startsWith("reference_images."));
    const route = pins.has("target_channel") ? null : value(node, "target_channel");
    const notes = [];
    referenceNotes(node,pins,refs,notes);
    if (!writer) notes.push("写词渠道执行时确定，可能计费。请核对上游配置和素材授权。");
    if (!multi && dur > 45 && !pins.has("split_mode")) notes.push("单条最多 45 秒，请选 segments 或 story / Choose segments or story.");
    else if (dur && count && (dur > count*45 || dur < count)) notes.push("请检查时长和条数 / Check duration and count.");
    if (multi && count && active > count) notes.push("当前段号超出条数 / Part out of range.");
    const first = pins.has("first_frame"), last = pins.has("last_frame"), video = pins.has("reference_video");
    const only = value(node, "analysis_only_images") || task === "analyze";
    const mode = first ? (last ? "first_last" : "first") : last ? "last" : refs.length && !only ? "reference" : "text";
    if (refs.length && !only && !pins.has("analysis_only_images") &&
        (["comfy","web"].includes(route) || first || last))
        notes.push("多参请选 api / zzai / vibex 且不接首尾帧；或选「参考图仅分析」并将任务设为 auto。");
    if (task !== "analyze" && last && !first && route && route !== "comfy")
        notes.push("该入口需要首帧 / A first frame is required.");
    if (task && !pins.has("analysis_only_images") && ["first","last","first_last","reference","text"].includes(task) && mode !== task)
        warnings.push("任务与接线不符。当前素材对应 "+mode+"，可改用 auto。");
    if (task === "auto" && mode === "reference" && refs.length > 1 && !pins.has("image_roles") &&
        pictureRows(node).some(r => r.role.endsWith("/ No role")))
        warnings.push("请逐图填写用途，或选择 reference 确认多参。");
    if (writer==="T8 Offline" && ["analyze","reconstruct","revise"].includes(task))
        warnings.push("T8 Offline 仅排版分镜原稿；拆片、分析、返修请选写词模型。");
    if (task === "reconstruct" && !first && !last && !video && !refs.length)
        warnings.push("拆片需要参考视频或画面 / Connect video or images.");
    else if (task === "reconstruct" && value(node,"media_policy")==="description_only" &&
             literal(node,"reference_context",pins)?.trim() === "")
        warnings.push("只读文字时无法看到画面。请填写参考素材说明，或切换 visual 抽帧。");
    if (video && !pins.has("media_policy") && value(node,"media_policy")==="original_video" && (local || writer.includes("OpenAI") || writer.includes("Strata")))
        warnings.push("当前写词渠道不接收原片，请改为 visual 抽帧。");
    if (task === "analyze" && !first && !last && !video && !refs.length && !pins.has("reference_audio")
            && literal(node,"original_prompt",pins)?.trim() === "")
        warnings.push("分析需要素材或原稿 / Connect media or paste a script.");
    if (task==="analyze" && pins.has("reference_audio") && !pins.has("measure_audio") && value(node,"measure_audio")===false &&
            !first && !last && !video && !refs.length && literal(node,"original_prompt",pins)?.trim()==="" &&
            literal(node,"reference_context",pins)?.trim()==="")
        warnings.push("仅接了音频但未启用音频测量。请在「声画与节拍」开启测量，或补充素材说明。");
    if (count>1 && (first || last || ["analyze","revise"].includes(task)))
        warnings.push("首尾帧、分析和返修请使用单条模式。");
    if (dur && count && dur/count < (route === "zzai" ? 4 : 3)) notes.push("短片需生成后裁取；增强器不会实际剪片。");
    const upstream = source ? linked(source) : pins;
    const model = local && !upstream.has("local_model") ? String(value(source || node,"local_model") || "").split(/[\\/]/).pop() : "";
    const projector = local && !upstream.has("local_mmproj") ? String(value(source || node,"local_mmproj") || "").split(/[\\/]/).pop() : "";
    if (local && !upstream.has("local_model") && (!model.trim() || /未找到|no .*gguf found/i.test(model)))
        warnings.push("未找到本地主模型，请检查 models/LLM，再刷新模型列表。");
    const planner = film && ["writer", "unknown"].includes(preview.source) && writer!=="T8 Offline";
    if (film && writer==="T8 Offline" && preview.source==="writer" && count && !unknown) {
        const lines=literal(node,"prompt",pins)?.split("\n").filter(x=>x.trim()).length;
        if (lines<count || shots && lines!==count*shots)
            warnings.push("离线排版请按每镜一行提供成稿。只有梗概时，请选本地 GGUF 或云写词。");
    }
    if (network && (count>1 || shots>24 || planner) && task!=="analyze" && !value(node,"allow_multiple_calls") && !pins.has("allow_multiple_calls"))
        warnings.push(planner ? "先策划整片再写分镜，需多次写词。确认费用后开启「允许多次云端写词」，或改用本地 GGUF。" :
            "分段或超过 24 镜需多次写词。确认费用后开启「允许多次云端写词」，或改用本地 GGUF。");
    if (network && !writer.includes("Strata") && (first || last || video || refs.length) && value(node,"media_policy")!=="description_only" &&
        !value(node,"allow_cloud_media") && !pins.has("allow_cloud_media"))
        warnings.push("尚未允许发送画面。可选 description_only 仅用文字说明，或改用本地 GGUF。");
    return { route, task, mode, film:!!film, story_source:preview.source, planner:!!planner, writer: label, model: portable("local_model",model),
        media_inputs: plannedMedia(node,pins,source,writer),
        projector: portable("local_mmproj",projector), seconds: dur || "auto", prompts: count || "auto",
        shots_per_prompt: shots || "auto", target_chars: pins.has("total_chars") ? null : Number(value(node,"total_chars")) || 0,
        profile: pins.has("director_profile") ? null : mv ? "mv" : value(node,"director_profile"), active:active||null,
        estimated, linked_brief_unknown:unknown, network, quality:value(node,"quality_mode"), connected:[...pins], notes, warnings };
}
export function refresh(node, force = false) {
    const opts = state.get(node);
    if (!opts) return;
    const pins = linked(node), read = name => value(node, name);
    const task = read("task_type"), {source, mode, shared} = writerPreview(node);
    const upstream = source ? linked(source) : pins;
    const story = read("split_mode") === "story";
    const split = story || read("split_mode") === "segments";
    const refs = [...pins].some(k => k.startsWith("reference_images."));
    const visuallyLinked = refs || ["first_frame","last_frame","reference_video"].some(k => pins.has(k));
    const local = mode.includes("GGUF"), network = !local && mode !== "T8 Offline";
    const brief = literal(node, "prompt", pins);
    const cuts = literal(node,"cut_times",pins);
    const original = ["revise","analyze"].includes(task) ? literal(node,"original_prompt",pins) : null;
    // Keep the strings out of layout keys and graph properties. A change of
    // text, linked constant or model should update feedback without resizing.
    const key = JSON.stringify([task,mode,shared,upstream.has("local_model"),upstream.has("local_mmproj"),split,story,[...pins],opts.advanced,opts.page,read("target_channel"),
        read("director_profile"),read("shot_count"),read("duration_seconds"),read("prompt_count"),read("active_part"),
        read("media_policy"),read("allow_cloud_media"),read("allow_multiple_calls"),read("keep"),read("trim_start"),
        read("analysis_only_images"), read("image_roles"), read("measure_audio"), read("sound_mode"),
        !!read("edit_range")?.trim(), !!read("edit_excerpt")?.trim(), !!literal(node,"reference_context",pins)?.trim(),
        value(source || node,"local_model"), value(source || node,"local_mmproj")]);
    const prev = layout.get(node);
    if (!force && prev?.key === key && prev.brief === brief && prev.original === original && prev.cuts === cuts) return;
    const preview = previewPlan(node,pins), mv = preview.mv;
    syncPorts(node, opts.advanced && opts.page===0, network && !mode.includes("Strata"), task);
    const basic = new Set(["prompt","target_channel","task_type","duration_seconds","shot_count","total_chars",
        "split_mode","output_language","director_profile","performance_mode","api_mode"]);
    if (split) for (const k of ["prompt_count","active_part"]) basic.add(k);
    // Keep non-default constraints discoverable, especially after a task change.
    if (String(read("cut_times") || "").trim()) basic.add("cut_times");
    if (read("trim_start") != null && Number(read("trim_start")) >= 0) {
        basic.add("keep");
        basic.add("trim_start");
    }
    if (local && !source) for (const k of ["local_model","local_mmproj"]) basic.add(k);
    if (!source && mode.includes("OpenAI")) for (const k of ["openai_base_url","custom_model"]) basic.add(k);
    if (!source && mode.includes("工坊")) basic.add("ai_workshop_model");
    if (task === "revise") for (const k of ["original_prompt","edit_range","edit_excerpt","include_next_beat","revision_output"]) basic.add(k);
    if (task === "analyze") basic.add("original_prompt");
    if (refs || task === "reference") for (const k of ["image_roles","analysis_only_images"]) basic.add(k);
    if (visuallyLinked && mode !== "T8 Offline") {
        if (network || read("media_policy") !== "visual" || task === "reconstruct") basic.add("media_policy");
        if (read("media_policy") === "description_only") basic.add("reference_context");
        else if (network) basic.add("allow_cloud_media");
    }
    if ((split || preview.shots > 24 || preview.unknown || pins.has("shot_count")) && network) basic.add("allow_multiple_calls");
    if (story && read("sound_mode") !== "auto") basic.add("sound_mode");
    if (mv || pins.has("reference_audio")) for (const k of ["bpm","beat_offset","sound_mode"]) basic.add(k);
    if (opts.advanced) for (const k of pages[opts.page][1]) {
        if (k.startsWith("local_") && (source || (!local && k !== "local_video_sample_fps"))) continue;
        if (k === "allow_cloud_media" && !(network && visuallyLinked && read("media_policy") !== "description_only")) continue;
        if (k === "allow_multiple_calls" && !network) continue;
        if (k === "ratio" && (pins.has("first_frame") || pins.has("last_frame"))) continue;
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
    const grouping=widget(node,"split_mode"), cut=widget(node,"cut_times");
    if (grouping) grouping.label = "输出方式 · story 整片 / Group";
    if (cut) cut.label = story ? "全片分段点（秒）/ Part breaks" : "交付切点（秒）/ Shot cuts";
    const shots = widget(node,"shot_count");
    if (shots) shots.label = split ? "每条镜数 / Shots per prompt" : "镜头数 / SHOTS (0: auto)";
    const provider = widget(node,"api_mode");
    if (provider) provider.label = shared ? "共享配置优先 / Shared override" : "写词渠道 / Writer";
    const status = (node.widgets || []).find(w => w.k45status);
    const plan = summary(node, preview);
    if (status) {
        const detail = task === "analyze" ? "拆解分析" : (plan.estimated ? "预计 " : "") +
            plan.seconds+" s · "+plan.prompts+" 条 · "+plan.shots_per_prompt+(split ? " 镜/条" : " 镜");
        if (story) {
            status.label = (plan.notes.length || plan.warnings.length ? "⚠ " : "") + "整片工作台 / Story · " +
                (plan.seconds==="auto"?"待定":plan.seconds+" s")+" · "+(plan.prompts==="auto"?"自动":plan.prompts)+" 条 · 预检 / Inspect";
        } else status.label = (plan.notes.length || plan.warnings.length ? "⚠ " : "") + detail +
            (plan.profile==="mv" ? " · MV" : "") + (plan.media_inputs.length || visuallyLinked ? "  |  素材预检 / Inspect" : "  |  预检 / Inspect");
    }
    const advanced = (node.widgets || []).find(w => w.k45advanced);
    if (advanced) advanced.label = (opts.advanced ? "▾ " : "▸ ") + "高级设置 / Advanced" +
        (shared ? " · " + (plan.model || plan.writer).slice(0,42) : "");
    const run = (node.widgets || []).find(w => w.k45run);
    if (run) run.label = !mode ? "▶ 仅增强 / Enhance only · 渠道待定，可能计费" : network ? "▶ 仅增强 / Enhance only · " + (mode.includes("Strata") ? "Strata" : "云写词可能计费")
                                : "▶ 仅增强提示词 / Enhance only";
    const shape = JSON.stringify([[...basic],[...pins],opts.advanced,opts.page,
        node.inputs?.map(p=>p.name),node.widgets?.length]);
    layout.set(node, {key,brief,original,cuts,shape});
    if (shape !== prev?.shape && node.computeSize && node.setSize) {
        const width = Math.max(500,node.size?.[0] || 536), computed = node.computeSize([width,0]);
        if (Number.isFinite(computed?.[1])) {
            // Do not carry LiteGraph's height delta for auto-added inputs into
            // the next group. Plain text/value changes never reset a manual resize.
            const writingRoom = pins.has("prompt") || opts.advanced ? 0 : 26;
            node.setSize([width, Math.max(390,computed[1]+writingRoom)]);
        }
    }
    node.setDirtyCanvas?.(true,true);
}
