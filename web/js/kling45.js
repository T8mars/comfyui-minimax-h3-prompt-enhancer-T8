// Isolated Kling 4.5 enhancement controls. Only explicit text previews can be queued.
import { app } from "../../scripts/app.js";
import { filmPanel } from "./kling45_story_ui.mjs";
import { api } from "../../scripts/api.js";
import { addCompletionRecoveryButton } from "./completion_recovery_ui.mjs";
import { recoveryTarget } from "./completion_recovery_core.mjs";
import {
    ID, NAMES, SECTIONS, connected, inputLink, init, isOpen, page, pictureRows, project, readMap, refresh, restore, reviewDirector, reviewMedia, reviewRows, serialize, summary, widget
} from "./kling45_ui.mjs";

const history = new WeakMap(), busy = new WeakSet();
const nextLayout = node => requestAnimationFrame(() => refresh(node, true));

function previewTile(node, socket) {
    const link = inputLink(node,node.inputs?.findIndex(p => p.name === socket));
    const source = link?.origin_id!=null && node.graph?.getNodeById(link.origin_id);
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
        if (source.inputs?.some((_,i)=>connected(source,i))) return null;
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

const el = (tag, text, css = "") => {
    const item = document.createElement(tag);
    item.style.cssText = css;
    if (text != null) item.textContent = text;
    return item;
};
const buttonStyle = "border:1px solid #8886;border-radius:7px;padding:6px 12px;cursor:pointer;background:var(--comfy-input-bg);color:inherit;white-space:nowrap";
function dialog(title, text, content = null) {
    const view = el("dialog",null,"width:min(680px,89vw);padding:0;border:1px solid #8886;border-radius:14px;max-height:85vh;color:var(--fg-color);background:var(--comfy-menu-bg);line-height:1.5;font-size:14px");
    if (content?.querySelector?.("[data-kling-film]")) view.style.width="min(940px,92vw)";
    const bar = el("div",null,"display:flex;align-items:center;gap:14px;justify-content:space-between;position:sticky;top:0;z-index:1;background:inherit;padding:14px 18px;border-bottom:1px solid #8884");
    const close = el("button","关闭 / Close",buttonStyle);
    close.onclick = () => view.close();
    bar.append(el("strong",title,"font-size:16px"),close);
    const inner = el("div",null,"padding:16px 18px;overflow-wrap:anywhere;user-select:text");
    const body = el("pre",text,"white-space:pre-wrap;overflow-wrap:anywhere;user-select:text;line-height:1.55;font-size:13px;margin:0;max-height:42vh;overflow:auto");
    if (content) {
        const raw = el("details",null,"margin-top:14px");
        raw.append(el("summary","技术详情 / JSON","cursor:pointer;opacity:.8;padding:4px 0"),body);
        inner.append(content,raw);
    } else inner.append(body);
    view.append(bar,inner);
    document.body.appendChild(view);
    view.addEventListener("close", () => view.remove(), { once: true });
    view.showModal();
}

const reviewLabels = {
    story_assumed_90_seconds:"未指定整片时长，采用 90 秒。可直接设置交付秒数。",
    story_no_spare_handles:"首轮没有额外剪辑余量，请检查首尾动作能否顺接，不用静帧补时。",
    story_ending_review:"请核对末镜，可能没有落在用户指定的最终动作。",
    story_author_ending_restored:"末镜偏离原定动作，已按原稿恢复该镜。请复核前一镜的衔接与声音。",
    story_material_review:"请复核原稿物料：发现相同颜色但材质可能改变的物件。",
    story_inventory_review:"请核对关键物的数量和归属：草稿可能多出了备用物品或改变了原有数量。",
    story_event_review:"事件表有未注明前因或结果相同的段，请在整片工作台核对。",
    story_open_setup_review:"事件表还有未回收的伏笔，请确认是否保留开放结局。",
    assumed_10_seconds:"未指定时长，采用 10 秒。",
    rapid_cuts_review_legibility:"平均每镜不足 1 秒，请复核动作可读性。",
    soft_character_target_missed_no_truncation:"与目标字数有偏差，已保留完整正文，没有硬截断。",
    no_visual_inspection:"没有读取画面；仅使用已填的文字和用途。",
    writer_evidence_not_proof_of_understanding:"已提供参考画面，请复核识别是否正确。",
    sampled_intervals_not_exact_cut_times:"采样区间只表示画面差异，不能确认准确剪点。",
    model_timing_separated_from_measurements:"未核实的时间、转场或覆盖范围已与实测记录分开，详见技术详情。",
    writer_receives_original_video_with_possible_audio:"写词渠道接收的是原片，可能包含原声。",
    check_opening_for_reference_grid:"多参：请复核首镜没有拼图或参考边框。",
    wrong_output_language:"请核对正文语言。",
    spatial_cue_review:"请核对左右、上下与持物手。",
    replayed_action_review:"镜头中的动作与前段相同，请核对是否有意重复。",
    brief_echo_review:"某镜照抄了整段创意，请核对动作。",
    continuity_review:"请复核镜头间的方向、持物或声音连续性。",
    reference_as_prop_review:"参考材料可能被写成道具，请复核。",
    interrupted_action_review:"可能写出了本应中止的动作，请复核。",
    repeated_action:"存在重复动作，请复核。",
    restored_empty_script_dialogue:"写词模型漏掉了台词，已按同镜原稿补回空白对白，请核对说话人。",
    rhythm_needs_explicit_bpm:"按拍切镜需要填写 BPM；估算值只作参考。",
    rhythm_kept_original_timing:"切点无法安全吸附节拍，已保留原时间。",
    format_only_no_llm_or_visual_analysis:"离线排版：没有调用写词模型或分析画面。"
};

async function copyLast(node, control) {
    const text = history.get(node)?.prompt;
    if (!text) throw Error("此画布尚无正文。请先运行，或从本次 ComfyUI 进程恢复上次结果。");
    if (navigator.clipboard?.writeText) {
        try {
            await navigator.clipboard.writeText(text);
            const prop = control.tagName ? "textContent" : "label";
            control[prop] = "复制上次正文 / Copy last prompt  ·  ✓ 已复制";
            node.setDirtyCanvas?.(true,true);
            clearTimeout(control.k45Reset);
            control.k45Reset = setTimeout(() => {
                control[prop] = "复制上次正文 / Copy last prompt";
                node.setDirtyCanvas?.(true,true);
            },1800);
            return;
        } catch { /* Clipboard may be unavailable on a remote HTTP host. */ }
    }
    dialog("复制上次结果 / Last result",text);
}

function inspect(node) {
    const plan = summary(node), last = history.get(node), data = last?.report, settings = last?.settings;
    const panel = el("div"), stats = el("div",null,"display:grid;grid-template-columns:repeat(auto-fit,minmax(105px,1fr));gap:9px;margin-bottom:14px");
    const label = s => el("strong",s,"display:block;margin:15px 0 6px");
    const line = s => el("div",s,"font-size:13px;line-height:1.65;overflow-wrap:anywhere");
    const tips = [...plan.warnings,...plan.notes];
    function alerts(items) {
        if (!items.length) return;
        const box = el("div",null,"border-left:3px solid #dfa657;padding:7px 12px;margin:10px 0;background:#df9d3514;border-radius:5px");
        for (const tip of items) box.append(line(tip));
        panel.append(box);
    }
    panel.append(el("div","当前计划 / "+(plan.estimated ? "Estimate · 含估算，以执行为准" : "Preflight")+
        "  ·  仅本地预检，不提交任务","opacity:.8;margin-bottom:9px"));
    if (plan.film) {
        panel.append(line("story · 交付秒数为整片时长，单条不超过 45 秒。"+
            (plan.planner ? "先规划事件，再逐段写词。" : "按已有素材编排。")));
    }
    const fields = plan.task === "analyze" ? [["任务","分析"],["目标入口",plan.route]] :
        [["交付时长",plan.seconds==="auto"?"自动":plan.seconds+" s"],["提示词条数",plan.prompts],
            [plan.prompts>1?"本条镜头":"镜头 SHOTS",plan.shots_per_prompt],["总目标字数",plan.target_chars||"自动"]];
    for (const [k,v] of fields) {
        const tile = el("div",null,"background:#8080801c;border:1px solid #8883;border-radius:9px;padding:9px 12px");
        tile.append(el("div",k,"font-size:12px;opacity:.8"),el("b",v??"连接","font-size:19px;font-variant-numeric:tabular-nums"));
        stats.append(tile);
    }
    panel.append(stats, line(["目标格式 "+(plan.route||"连接"),"任务 "+(plan.task==="auto"?"auto → "+plan.mode:plan.task||"连接"),
        "导演 "+(plan.profile||"连接")].join("  ·  ")),line("写词渠道  "+plan.writer+"  ·  不生成视频"));
    if (plan.film || last?.story?.film) panel.append(filmPanel(last?.story?.film ? last.story : null));
    if (plan.model) panel.append(line("GGUF   "+plan.model+(plan.projector?"   ·   "+plan.projector:"")));
    if (plan.prompts>1) panel.append(line("从第 "+(plan.active || "—")+" 条输出正文；同一次的其他分段保存在「逐镜与分段 JSON」。"));
    if (plan.linked_brief_unknown) panel.append(line("上游文本待运行时读取，未执行任何上游节点。"));
    if (plan.network) panel.append(line("写词渠道可能计费"+(plan.quality==="repair"?"；一次修正最多再调用一次。":"。")));
    for (const row of plan.media_inputs) panel.append(line(row));
    alerts(tips);
    const media = wiring(node);
    if (media) panel.append(label("素材用途 / References"),media);
    if (last && data && settings) {
        panel.append(label("上次完成 / Last result  ·  不代表当前参数"));
        const counts = settings.output_kind==="analysis" ? ["分析结果", [...last.prompt].length+" 字"] :
            ["第 "+data.active_part+"/"+data.prompt_count+" 条", settings.delivery_seconds+" 秒",
                settings.shot_count ? settings.shot_count+" 镜" : "", "本条 "+[...last.prompt].length+" 字",
                "全部 "+data.total_chars+" 字"];
        counts.push("写词 "+data.generation_calls+" 次","修正 "+data.repair_calls+" 次");
        panel.append(line(counts.filter(Boolean).join("  ·  ")));
        if (data.film) panel.append(line("全片 "+data.film.total_seconds+" s · "+data.film.event_count+
            " 个事件 · "+data.film.whole_shots+" 镜 · 分段 "+data.film.part_lengths.join(" / ")+
            " s · 写词调用中包含 "+data.film.planning_calls+" 次整片策划。"));
        for (const row of reviewMedia(data)) panel.append(line(row));
        for (const row of reviewDirector(data)) panel.append(line(row));
        const reviews = reviewRows(data.continuity?.findings);
        if (reviews.length) {
            panel.append(label("逐镜复核建议 / Shot review"));
            for (const row of reviews) panel.append(line(row));
        }
        if (settings.delivery_seconds !== settings.duration && settings.keep_window)
            panel.append(line("生成 "+settings.duration+" 秒，保留 "+settings.keep_window.join("–")+" 秒"+(settings.review_sync?"；请复核画面变速和声音。":"。")));
        const sync = data.source_alignment?.cut_alignment?.[data.active_part-1];
        if (sync?.status==="beat_grid") panel.append(line("已按 "+data.sound?.bpm+" BPM 对齐 "+sync.cuts+" 个切点。"));
        alerts((data.warnings || []).map(k=>reviewLabels[k] || k));
        const preview = el("div",last.prompt,"white-space:pre-wrap;max-height:23vh;overflow:auto;padding:11px 13px;background:#80808017;border-radius:8px;margin:10px 0;line-height:1.7");
        const copy = el("button","复制上次正文 / Copy last prompt",buttonStyle);
        copy.onclick = () => copyLast(node,copy).catch(e=>dialog("Kling 4.5",e.message));
        panel.append(preview,copy);
    }
    dialog("Kling 4.5 · 当前接线与上次设置",JSON.stringify({
        current:plan, last_settings:settings || null, last_report:data || null
    },null,2),panel);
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
        for (const [i] of (item.inputs || []).entries()) if (connected(item,i)) {
            const link=inputLink(item,i);
            const upstream=link?.origin_id!=null && graph.getNodeById(link.origin_id);
            if (!upstream) throw Error("无法确认上游接线，请重连后再预览。");
            pending.push(upstream);
        }
    }
    const targets = new Set();
    let primary = false;
    for (const [index, port] of (node.outputs || []).entries()) {
        const downstream = typeof node.getOutputNodes === "function" ? (node.getOutputNodes(index) || []) :
            (port.links || []).map(id=>graph.getNodeById(linkAt(id)?.target_id));
        for (const target of downstream) {
            if ((target?.comfyClass || target?.type) !== "T8ShowText" || target.mode) continue;
            const link=inputLink(target,target.inputs?.findIndex(p=>p.name==="text"));
            if (!link || String(link.origin_id)!==String(node.id) || link.origin_slot!==index) continue;
            if (index===0) primary = true;
            targets.add(String(target.id));
        }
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

// Also check jobs started from the global Run button and after a reload.
// A missing queue response is not proof that another paid call is safe.
async function checkQueue(slot) {
    const response = await api.fetchApi("/queue", {cache:"no-store",signal:globalThis.AbortSignal?.timeout?.(4000)});
    if (!response.ok) throw Error("无法确认上次写词状态，不会重复提交。");
    const queue = await response.json();
    if (!Array.isArray(queue?.queue_running) || !Array.isArray(queue?.queue_pending))
        throw Error("无法核对队列状态。");
    for (const row of [...queue.queue_running,...queue.queue_pending]) {
        if (!row?.[2] || typeof row[2] !== "object") throw Error("无法核对队列来源。");
        if (Object.values(row[2]).some(r => r?.class_type === ID && r.inputs?.recovery_slot === slot))
            throw Error("此增强器已有运行中的请求，请勿重复提交。");
    }
}

async function queueText(node,action = "normal",requestedSlot = null) {
    const graph = node.graph;
    if (!graph || graph !== (app.rootGraph || app.graph) || node.mode)
        throw Error("请在主画布启用可灵增强器。不会回退到运行整张工作流。");
    if (busy.has(node)) throw Error("正在提交预览，请稍候。");
    busy.add(node);
    try {
        node.t8EnsureRecoverySlot?.();
        const slot = widget(node,"recovery_slot")?.value;
        const control = widget(node,"recovery_action"), active = widget(node,"active_part")?.value;
        const original = action==="select_part" ? "normal" : action;
        if (!slot || (requestedSlot && slot !== requestedSlot) || !control || control.value !== original)
            throw Error("恢复或切换仍在进行，请稍后重试。");
        await checkQueue(slot);
        if (node.mode || graph !== (app.rootGraph || app.graph) || graph.getNodeById(node.id) !== node ||
            widget(node, "recovery_slot")?.value !== slot || widget(node,"recovery_action") !== control ||
            control.value !== original || widget(node,"active_part")?.value !== active)
            throw Error("图或当前段号已更改，请重试。");
        const targets = safeSinks(node,graph);
        if (!targets.length) throw Error("没有安全的预览节点。");
        if (action==="select_part") control.value = action;
        try {
            return await app.queuePrompt(0,1,targets);
        } finally {
            if (action==="select_part") control.value = "normal";
        }
    } finally { busy.delete(node); }
}

async function selectPart(node) {
    node.t8EnsureRecoverySlot?.();
    const current = () => recoveryTarget(node,app.rootGraph || app.graph,widget(node,"recovery_slot")?.value);
    const { slot } = current(), control = widget(node, "recovery_action"), active = widget(node,"active_part")?.value;
    if (!slot || !control) throw Error("恢复槽未就绪。");
    const res = await api.fetchApi("/t8-prompt-enhancer/completion-recovery/"+ID+"/"+encodeURIComponent(slot),
        { cache:"no-store", headers:{ Accept:"application/json" } });
    if (!res.ok || !(await res.json()).recoverable) throw Error("没有可用的完整缓存，请先运行增强。");
    if (current().slot !== slot || widget(node,"recovery_action") !== control) throw Error("工作流已更改，请重试。");
    if (widget(node,"active_part")?.value !== active) throw Error("段号已更改，请重新选择。");
    return await queueText(node,"select_part",slot);
}

function install(node) {
    if (node.t8Kling45Installed) return;
    node.t8Kling45Installed = true;
    init(node);
    node.t8RefreshWriter = () => refresh(node);
    const advanced = action(node,"高级设置 / Advanced", () => page(node, undefined, !isOpen(node)));
    advanced.k45advanced = true;
    const selector = node.addWidget("combo", "分组 / Section", SECTIONS[0], val => {
        requestAnimationFrame(() => page(node, SECTIONS.indexOf(val)));
    }, { values: SECTIONS, serialize: false });
    selector.serialize = false; selector.serializeValue = () => undefined; selector.k45section = true;
    const run = action(node,"▶ 仅增强提示词 / Enhance only", () => queueText(node));
    run.k45run = true;
    const status = action(node,"预检与上次诊断 / Inspect", () => inspect(node));
    status.k45status = true;
    // Actions stay directly below the writer. Only their presentation moves.
    const before = widget(node,"image_roles");
    for (const w of [advanced,run,status,selector]) {
        if (!before || !node.widgets.includes(w)) continue;
        node.widgets.splice(node.widgets.indexOf(w),1);
        node.widgets.splice(node.widgets.indexOf(before),0,w);
    }
    const copy = action(node,"复制上次正文 / Copy last prompt", () => copyLast(node,copy));
    const recovery = addCompletionRecoveryButton(node, ID, {
        workflowScoped:true,
        beforeQueue:()=>{ if (busy.has(node)) throw Error("正在提交预览，请稍候。"); },
        queuePrompt:()=>queueText(node,"restore_last")
    });
    if (recovery) {
        recovery.label = recovery.name = "恢复上次结果 / Restore last";
        recovery.serialize = false;
    }
    action(node,"从上次方案切换段 / Select cached part", () => selectPart(node)).k45parts = true;
    for (const name of NAMES) {
        const w = widget(node,name);
        if (!w || name.startsWith("recovery_")) continue;
        const cb = w.callback;
        if (["prompt","original_prompt","image_roles","cut_times","edit_excerpt","edit_range","reference_context"].includes(name)) {
            const element = w.inputEl || w.element;
            element?.addEventListener?.("input",()=>requestAnimationFrame(() => refresh(node)));
        }
        w.callback = function() {
            const result = cb?.apply(this,arguments);
            requestAnimationFrame(() => refresh(node));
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
                history.set(this,{ prompt, report:parsed("t8_kling45_report"), settings:parsed("t8_kling45_settings"),
                                    story:parsed("t8_kling45_story") });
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
                for (const [i,pin] of (this.inputs || []).entries()) if (connected(this,i)) {
                    const w = widget(this, pin.widget?.name || pin.name);
                    if (w?.element?.hidden && Number.isFinite(w.last_y)) ctx.fillText((w.label || pin.name)+"（已连接）",14,w.last_y+14);
                }
                ctx.restore();
            }
            return result;
        };
    }
});
