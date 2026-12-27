// Isolated Kling 4.5 enhancement controls. Only explicit text previews can be queued.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { addCompletionRecoveryButton } from "./completion_recovery_ui.mjs";
import { recoveryTarget } from "./completion_recovery_core.mjs";
import {
    ID, NAMES, SECTIONS, init, isOpen, page, pictureRows, project, readMap, refresh, restore, serialize, summary, widget
} from "./kling45_ui.mjs";

const history = new WeakMap(), busy = new WeakSet(), submitted = new WeakSet();
const nextLayout = node => requestAnimationFrame(() => refresh(node, true));

function previewTile(node, socket) {
    const pin = node.inputs?.find(p => p.name === socket);
    const graph = node.graph, id = pin?.link;
    const link = graph?.links?.get?.(id) || graph?.links?.[id];
    const source = link && graph.getNodeById(link.origin_id);
    // Only a cached single output preview is meaningful; never trace through
    // processing nodes to show an unrelated original, enqueue, or fetch.
    if (!source || source.mode || link.origin_slot !== 0) return null;
    const tile = document.createElement("canvas");
    tile.width = 144; tile.height = 96;
    tile.style.cssText = "width:108px;height:72px;flex-shrink:0;background:#111;border-radius:5px";
    const ctx = tile.getContext("2d");
    if (!ctx) return null;
    const draw = (w,h,f) => {
        const r = Math.min(tile.width/w,tile.height/h);
        if (!(w>0 && h>0 && Number.isFinite(r))) return null;
        f((tile.width-r*w)/2,(tile.height-r*h)/2,r*w,r*h);
        return tile;
    };
    if ((source.comfyClass || source.type)==="EmptyImage") {
        if (source.inputs?.some(p=>p.link!=null)) return null;
        const read = k => widget(source,k)?.value;
        const c = read("color");
        if (!Number.isInteger(c) || c<0 || c>0xffffff || read("batch_size")!==1) return null;
        ctx.fillStyle = "#"+c.toString(16).padStart(6,"0");
        return draw(read("width"),read("height"),(...args)=>ctx.fillRect(...args));
    }
    const imgs = source.imgs;
    if (imgs?.length!==1 || source.outputs?.[0]?.type!=="IMAGE") return null;
    const img = imgs[0];
    if (!img || img.complete===false) return null;
    try {
        return draw(img.naturalWidth ?? img.width,img.naturalHeight ?? img.height,(...args)=>ctx.drawImage(img,...args));
    } catch { return null; }
}

function wiring(node) {
    const rows = pictureRows(node);
    if (!rows.length) return null;
    const panel = document.createElement("section"), note = document.createElement("small");
    panel.style.cssText = "max-height:28vh;overflow:auto;margin:0 0 10px";
    note.textContent = "当前接线 · 上游预览可能滞后，以本次执行的素材表为准 / Cached previews only";
    panel.append(note);
    for (const row of rows) {
        const wrap = document.createElement("div"), caption = document.createElement("div");
        wrap.style.cssText = "display:flex;gap:12px;align-items:center;padding:6px;border-bottom:1px solid #8884";
        caption.style.cssText = "white-space:pre-wrap;overflow-wrap:anywhere;min-width:0;user-select:text";
        const tile = previewTile(node,row.socket);
        if (tile) wrap.append(tile);
        caption.textContent = row.slot+"  →  "+row.signal+"\n"+row.role+(tile ? "" : "\n无单图预览 / No single preview");
        wrap.append(caption); panel.append(wrap);
    }
    return panel;
}

function dialog(title, text, panel = null) {
    const view = document.createElement("dialog");
    view.style.cssText = "width:min(720px,85vw);padding:20px;border:1px solid #7776;border-radius:12px;max-height:84vh;color:var(--fg-color);background:var(--comfy-menu-bg)";
    const h = document.createElement("h3"), body = document.createElement("pre"), close = document.createElement("button");
    h.textContent = title;
    body.style.cssText = "max-height:60vh;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;user-select:text;line-height:1.65";
    body.textContent = text;
    close.textContent = "关闭 / Close";
    close.onclick = () => view.close();
    view.append(h);
    if (panel) { view.append(panel); body.style.maxHeight = "30vh"; }
    view.append(body,close);
    document.body.appendChild(view);
    view.addEventListener("close", () => view.remove(), { once: true });
    view.showModal();
}

function action(node, label, callback) {
    const button = node.addWidget("button", label, "", async () => {
        try { await callback(); } catch (err) { dialog("Kling 4.5", String(err?.message || err)); }
    }, { serialize: false });
    button.serialize = false;
    button.serializeValue = () => undefined;
    return button;
}

function safeSinks(node, graph) {
    const linkAt = id => graph.links?.get?.(id) || graph.links?.[id];
    const pending = [node], seen = new Set();
    while (pending.length) {
        const item = pending.pop();
        if (!item || seen.has(item)) continue;
        seen.add(item);
        if (item !== node && (item.subgraph || item.constructor?.nodeData?.api_node ||
            item.constructor?.nodeData?.is_api_node || /(?:Api|API)$/.test(item.comfyClass || item.type || "")))
            throw Error("上游包含外部生成或子图，请先保存素材。不会运行其他付费节点。");
        for (const port of item.inputs || []) if (port.link != null)
            pending.push(graph.getNodeById(linkAt(port.link)?.origin_id));
    }
    const targets = new Set();
    let primary = false;
    for (const [index, port] of (node.outputs || []).entries()) for (const id of port.links || []) {
        const link = linkAt(id), target = graph.getNodeById(link?.target_id);
        if ((target?.comfyClass || target?.type) !== "T8ShowText" || target.mode ||
            target.inputs?.[link.target_slot]?.name !== "text") continue;
        if (index === 0) primary = true;
        targets.add(String(target.id));
    }
    if (!primary) {
        const sink = globalThis.LiteGraph?.createNode?.("T8ShowText");
        if (!sink) throw Error("缺少 T8 Show Text，无法安全预览。");
        const x = node.pos[0]+node.size[0]+64;
        let y = node.pos[1];
        const obstacles = (graph._nodes || []).map(n => n.getBounding?.() || [n.pos[0],n.pos[1]-30,n.size[0],n.size[1]+30])
            .filter(([left,,width]) => left<x+460 && left+width>x).sort((a,b) => a[1]-b[1]);
        for (const [,top,,height] of obstacles) {
            if (top > y+350) break;
            if (top+height > y-40) y = top+height+50;
        }
        graph.beforeChange?.();
        try {
            sink.pos = [x,y]; graph.add(sink); sink.setSize?.([460,300]);
            if (!node.connect(0,sink,sink.findInputSlot("text"))) {
                graph.remove(sink); throw Error("无法连接正文预览。");
            }
            targets.add(String(sink.id));
        } finally { graph.afterChange?.(); }
    }
    return [...targets];
}

async function queueText(node) {
    const graph = node.graph;
    if (!graph || graph !== (app.rootGraph || app.graph) || node.mode)
        throw Error("请在主画布启用可灵增强器。不会回退到运行整张工作流。");
    if (busy.has(node)) throw Error("正在提交预览，请稍候。");
    busy.add(node);
    try {
        node.t8EnsureRecoverySlot?.();
        const slot = widget(node,"recovery_slot")?.value;
        if (submitted.has(node)) {
            const response = await api.fetchApi("/queue", { cache:"no-store", signal:globalThis.AbortSignal?.timeout?.(4000) });
            if (!response.ok) throw Error("无法确认上次写词状态，不会重复提交。");
            const queue = await response.json();
            for (const row of [...queue.queue_running, ...queue.queue_pending]) {
                if (!row?.[2] || typeof row[2] !== "object") throw Error("无法核对队列来源。");
                if (Object.values(row[2]).some(r => r?.class_type === ID && r.inputs?.recovery_slot === slot))
                    throw Error("此增强器已有运行中的请求，请勿重复提交。");
            }
        }
        if (graph !== (app.rootGraph || app.graph) || graph.getNodeById(node.id) !== node ||
            widget(node, "recovery_slot")?.value !== slot) throw Error("图已更改，请重试。");
        const targets = safeSinks(node,graph);
        if (!targets.length) throw Error("没有安全的预览节点。");
        const ok = await app.queuePrompt(0,1,targets);
        if (ok !== false) submitted.add(node);
    } finally { busy.delete(node); }
}

async function selectPart(node) {
    node.t8EnsureRecoverySlot?.();
    const current = () => recoveryTarget(node,app.rootGraph || app.graph,widget(node,"recovery_slot")?.value);
    const { slot } = current(), control = widget(node, "recovery_action");
    if (!slot || !control) throw Error("恢复槽未就绪。");
    const res = await api.fetchApi("/t8-prompt-enhancer/completion-recovery/"+ID+"/"+encodeURIComponent(slot),
        { cache:"no-store", headers:{ Accept:"application/json" } });
    if (!res.ok || !(await res.json()).recoverable) throw Error("没有可用的完整缓存，请先运行增强。");
    if (current().slot !== slot || widget(node,"recovery_action") !== control) throw Error("工作流已更改，请重试。");
    control.value = "select_part";
    try { await queueText(node); } finally { control.value = "normal"; }
}

function install(node) {
    if (node.t8Kling45Installed) return;
    node.t8Kling45Installed = true;
    init(node);
    const advanced = action(node,"高级设置 / Advanced", () => page(node, undefined, !isOpen(node)));
    advanced.k45advanced = true;
    const selector = node.addWidget("combo", "分组 / Section", SECTIONS[0], val => {
        requestAnimationFrame(() => page(node, SECTIONS.indexOf(val)));
    }, { values: SECTIONS, serialize: false });
    selector.serialize = false; selector.serializeValue = () => undefined; selector.k45section = true;
    // Section controls sit right under the writing provider. Only the presentation moves.
    const before = widget(node,"image_roles");
    for (const w of [advanced,selector]) {
        if (!before || !node.widgets.includes(w)) continue;
        node.widgets.splice(node.widgets.indexOf(w),1);
        node.widgets.splice(node.widgets.indexOf(before),0,w);
    }
    action(node,"▶ 仅增强提示词 / Enhance only", () => queueText(node)).k45run = true;
    const status = action(node,"预检与上次诊断 / Inspect", () => {
        const last = history.get(node);
        dialog("Kling 4.5 · 当前接线与上次设置", JSON.stringify({
            current: summary(node), last_settings: last?.settings || null, last_report: last?.report || null
        }, null, 2), wiring(node));
    });
    status.k45status = true;
    action(node,"复制上次正文 / Copy last prompt", async () => {
        const text = history.get(node)?.prompt;
        if (!text) throw Error("请先运行本节点。");
        if (navigator.clipboard?.writeText) {
            try { await navigator.clipboard.writeText(text); return; } catch { /* manual fallback */ }
        }
        dialog("复制上次结果 / Last result",text);
    });
    const recovery = addCompletionRecoveryButton(node, ID, { workflowScoped: true, queuePrompt: () => queueText(node) });
    if (recovery) {
        recovery.label = recovery.name = "恢复上次结果 / Restore last";
        recovery.serialize = false;
    }
    action(node,"从上次方案切换段 / Select cached part", () => selectPart(node)).k45parts = true;
    for (const name of NAMES) {
        const w = widget(node,name);
        if (!w || name.startsWith("recovery_")) continue;
        const cb = w.callback;
        w.callback = function() {
            const result = cb?.apply(this,arguments);
            if (!w.element) requestAnimationFrame(() => refresh(node));
            return result;
        };
    }
    nextLayout(node);
}

app.registerExtension({
    name: "T8.Kling45PromptEnhancer",
    beforeRegisterNodeDef(Type,data) {
        if (data.name !== ID) return;
        const proto = Type.prototype;
        const { onNodeCreated, configure, onConfigure, onSerialize, onExecuted, onConnectionsChange,
                onDrawForeground, toggleAdvanced } = proto;
        proto.onNodeCreated = function() {
            const result = onNodeCreated?.apply(this,arguments);
            install(this);
            return result;
        };
        if (typeof toggleAdvanced === "function") proto.toggleAdvanced = function() {
            const next = !isOpen(this);
            const result = toggleAdvanced.apply(this,arguments);
            page(this,undefined,next);
            return result;
        };
        if (typeof configure === "function") proto.configure = function(info,...args) {
            return configure.call(this, project(this, info, readMap(this,info)), ...args);
        };
        proto.onConfigure = function(info) {
            const map = readMap(this,info);
            const result = onConfigure?.call(this, project(this,info,map));
            restore(this,map);
            this.t8EnsureRecoverySlot?.();
            history.delete(this);
            nextLayout(this);
            return result;
        };
        proto.onSerialize = function(info) {
            const result = onSerialize?.apply(this,arguments);
            serialize(this,info);
            return result;
        };
        proto.onExecuted = function(msg) {
            const result = onExecuted?.apply(this,arguments);
            const prompt = msg?.t8_kling45_prompt?.[0];
            if (typeof prompt === "string") {
                const parsed = key => { try { return JSON.parse(msg?.[key]?.[0]); } catch { return null; } };
                history.set(this,{ prompt, report:parsed("t8_kling45_report"), settings:parsed("t8_kling45_settings") });
            }
            nextLayout(this);
            return result;
        };
        proto.onConnectionsChange = function() {
            const result = onConnectionsChange?.apply(this,arguments);
            nextLayout(this);
            return result;
        };
        proto.onDrawForeground = function(ctx) {
            const result = onDrawForeground?.apply(this,arguments);
            if (!this.t8Kling45Installed || this.flags?.collapsed) return result;
            refresh(this);
            if (typeof this.updateComputedDisabled === "function" && ctx?.fillText) {
                ctx.save(); ctx.font = "12px sans-serif"; ctx.fillStyle = "#aaa"; ctx.textAlign = "left";
                for (const pin of this.inputs || []) if (pin.link != null) {
                    const w = widget(this, pin.widget?.name || pin.name);
                    if (w?.element?.hidden && Number.isFinite(w.last_y)) ctx.fillText((w.label || pin.name)+"（已连接）",14,w.last_y+14);
                }
                ctx.restore();
            }
            return result;
        };
    }
});
