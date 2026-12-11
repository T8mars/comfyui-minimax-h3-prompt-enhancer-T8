// UI-only actions. They never form part of the workflow's positional widget list.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { addCompletionRecoveryButton } from "./completion_recovery_ui.mjs";
import { ensureAcrossGraphs, ensureWorkflowOwner } from "./h3_image_ui.mjs";

const ID = "HappyWanPromptEnhancerT8", STATE = "t8_happywan_widgets_v1";
const OWNER = "t8_happywan_workflow_owner_v1";
const history = new WeakMap(), busy = new WeakSet(), submitted = new WeakSet();
const widget = (n, k) => n.widgets?.find(w => w.name === k);
const scalar = v => ["boolean", "number", "string"].includes(typeof v);
const eligible = w => w?.name && w.type !== "button" && w.type !== "converted-widget:button"
    && w.serialize !== false && w.options?.serialize !== false && scalar(w.value);
const secret = k => /(?:api_key|access_token|auth_token|password|secret)/i.test(k);
const localPath = k => k==="local_skill_path" || k==="official_skill_path";
function shareable(k,value){
    if(secret(k) || localPath(k))return "";
    if(k==="recovery_action")return "normal";
    if(k==="openai_base_url" && value){
        try{
            const u=new URL(value);
            if(!["http:","https:"].includes(u.protocol)||u.username||u.password||u.search||u.hash)return "";
        }catch{return "";}
    }
    return value;
}
const BASIC = new Set(["prompt","task_type","target_model","duration_seconds","active_part","output_language",
    "director_profile","performance_mode","api_mode","local_model","local_mmproj"]);
const layoutState=new WeakMap();
function refreshLayout(n, force=false){
    const advanced=Boolean(n.t8HappyWanAdvanced), local=String(widget(n,"api_mode")?.value).includes("GGUF");
    const signature=JSON.stringify([advanced,local,(n.inputs||[]).filter(i=>i.link!=null).map(i=>i.name)]);
    if(!force && signature===layoutState.get(n))return;
    layoutState.set(n,signature);
    for(const w of n.widgets||[]){
        if(w.type==="button" || !w.name || w.name.startsWith("recovery_") || w.name==="api_key")continue;
        if(w.serialize===false || w.options?.serialize===false)continue;
        const linked=n.inputs?.some(i=>(i.name===w.name || i.widget?.name===w.name)&&i.link!=null);
        const nativeConverted=Object.hasOwn(w,"origType") && w.type?.startsWith("converted-widget");
        const inline=typeof n.updateComputedDisabled==="function";
        const shouldShow=Boolean((advanced || BASIC.has(w.name) || (linked && inline)) &&
            (!["local_model","local_mmproj"].includes(w.name) || local || advanced || linked)
            && (!linked || inline) && !nativeConverted);
        w.t8HappyWanOriginal ||= {type:nativeConverted?w.origType:w.type,compute:nativeConverted?w.origComputeSize:w.computeSize,display:w.element?.style?.display||""};
        if(!nativeConverted){
            w.type=shouldShow?w.t8HappyWanOriginal.type:"converted-widget";
            w.computeSize=shouldShow?(linked?()=>[0,20]:w.t8HappyWanOriginal.compute):()=>[0,-4];
        }
        // Set the visibility *after* replacing converted-widget. In current
        // LiteGraph the type setter updates the extension suppression layer.
        w.hidden=!shouldShow;
        if(w.element){
            w.element.hidden=Boolean(!shouldShow || linked);
            if(w.element.style)w.element.style.display=shouldShow&&!linked?w.t8HappyWanOriginal.display:"none";
        }
    }
    if(n.computeSize && n.setSize){
        const width=Math.max(490,n.size?.[0]||550), computed=n.computeSize([width,0]);
        if(Number.isFinite(computed?.[1]))n.setSize([width,Math.max(computed[1],420)]);
    }
    n.setDirtyCanvas?.(true,true);
}
const named = n => Object.fromEntries((n.widgets || []).filter(eligible)
    .map(w => [w.name, shareable(w.name,w.value)]));

function safeMap(n, data) {
    // New workflows carry named state. Positional-only legacy inputs are left to Comfy.
    const saved = [data?.properties?.[STATE], data?.widgets_values_named].filter(
        value=>value && typeof value==="object" && !Array.isArray(value));
    if (!saved.length) return null;
    const map = {};
    for (const w of n.widgets || []) {
        if (!eligible(w)) continue;
        if (secret(w.name) || localPath(w.name)) { map[w.name] = ""; continue; }
        if (w.name === "recovery_action") { map[w.name] = "normal"; continue; }
        for(const candidate of saved){
            const value=candidate[w.name];
            if(!Object.hasOwn(candidate,w.name)||!scalar(value)||typeof value!==typeof w.value)continue;
            if(typeof value==="number" && !Number.isFinite(value))continue;
            const choices=w.options?.values;
            if(Array.isArray(choices)&&!["local_model","local_mmproj"].includes(w.name)&&!choices.includes(value))continue;
            map[w.name]=shareable(w.name,value);break;
        }
    }
    return map;
}

function openText(title, text) {
    const dlg = document.createElement("dialog");
    dlg.style.cssText = "width:min(740px,85vw);max-height:85vh;padding:20px;border-radius:8px";
    const h=document.createElement("h3"), pre=document.createElement("pre"), close=document.createElement("button");
    h.textContent=title; pre.textContent=text; pre.style.cssText="white-space:pre-wrap;overflow-wrap:anywhere;max-height:60vh;overflow:auto;user-select:text";
    close.textContent="关闭 / Close"; close.onclick=()=>dlg.close();
    dlg.append(h,pre,close); document.body.appendChild(dlg);
    dlg.addEventListener("close",()=>dlg.remove(),{once:true}); dlg.showModal();
}

function drawLinkedText(n,ctx){
    if(n.flags?.collapsed || typeof n.updateComputedDisabled!=="function" || !ctx?.fillText)return;
    ctx.save();ctx.font="12px sans-serif";ctx.fillStyle="#aaa";ctx.textAlign="left";
    for(const pin of n.inputs || []){
        if(pin.link==null)continue;
        const w=widget(n,pin.widget?.name || pin.name);
        // Inline host hides a linked DOM textarea. The socket remains in the
        // row, so render its label instead of leaving an unexplained green dot.
        if(w?.element?.hidden && !w.type?.startsWith("converted-widget") && Number.isFinite(w.last_y))
            ctx.fillText(`${w.label || pin.localized_name || w.name}（已连接）`,14,w.last_y+14);
    }
    ctx.restore();
}

function preflight(node) {
    const connections=(node.inputs || []).filter(i=>i.link!=null).map(i=>i.name), linked=new Set(connections);
    const task=widget(node,"task_type")?.value, duration=widget(node,"duration_seconds")?.value;
    const part=widget(node,"active_part")?.value, errors=[],notices=[];
    const first=linked.has("first_frame"),last=linked.has("last_frame"),source=linked.has("source_video");
    const refs=connections.filter(k=>/^reference_(?:images|videos|audios)\.(?:image|video|audio)\d+$/.test(k));
    const actualFrames=first&&last?"first_last":first?"first":last?"last":null;
    if(actualFrames&&(refs.length||source))errors.push("首尾帧不能与普通参考或原视频混接 / Keyframes and reference/source media are mutually exclusive");
    if(!linked.has("task_type")){
        if(["edit","extend_forward","extend_backward","extend_both","bridge"].includes(task)&&!source)errors.push("缺少原视频 / Connect the source video");
        if(["first","first_last"].includes(task)&&!first)errors.push("缺少首帧 / Connect the first frame");
        if(["last","first_last"].includes(task)&&!last)errors.push("缺少尾帧 / Connect the last frame");
        if(actualFrames && task!=="auto" && task!==actualFrames)errors.push("首尾帧接线与所选任务不符 / Keyframe connections do not match the task");
        if(["auto","text","reference"].includes(task)&&source)errors.push("原视频须明确选择编辑或延长等任务 / Choose an explicit source-video task");
        if(task==="text"&&refs.length)errors.push("文生视频模式不消费参考素材 / Choose reference mode for connected references");
        if(task==="reference"&&!refs.length)errors.push("参考生成至少需要一个已连接的参考素材 / Connect at least one reference");
        if(task==="remix"&&!source&&!refs.length)errors.push("混剪需要原视频或参考素材 / Remix needs source media");
        if(task==="bridge"&&!refs.some(k=>k.startsWith("reference_videos.")))errors.push("桥接还需要第二段参考视频 / Bridge also needs a second video");
        if(String(task).startsWith("extend_")&&refs.length)errors.push("延长只接原视频，不接普通参考 / Extension uses a single source video");
        if(task==="edit"&&!linked.has("prompt")){
            const brief=String(widget(node,"prompt")?.value || "").trim();
            if(!brief || /^(?:(?:不改|不编辑|无需修改|不做任何修改|什么都不改|保持原样|原样不动)|(?:no (?:edit|changes?)|do not (?:edit|change anything)|keep (?:it|everything) unchanged))[。.!！\s]*$/i.test(brief))
                errors.push("编辑需说明具体修改内容 / Supply an edit instruction");
        }
        if(task==="edit"&&!linked.has("duration_seconds")&&duration!==-1)notices.push("视频编辑用智能时长 -1 / Editing uses adaptive duration");
    }
    if(!linked.has("duration_seconds") && Number.isFinite(duration) &&
        (duration!==-1 && (!Number.isInteger(duration)||duration<2||duration>3600)))errors.push("有效时长为 -1 或 2–3600 秒，超过 45 秒分段");
    if(!linked.has("active_part") && !linked.has("duration_seconds") && part>1 && (duration===-1 || duration<=45))
        errors.push("当前单段设置没有该段号 / Active part exceeds this plan");
    const dynamic=connections.filter(k=>!["source_video","first_frame","last_frame"].includes(k)&&!k.startsWith("reference_"));
    return {current_task:linked.has("task_type")?null:task,current_duration:linked.has("duration_seconds")?null:duration,
        current_part:linked.has("active_part")?null:part,connected:connections,errors,notices,runtime_checks:dynamic,
        note:"静态检查仅核对当前接线与字面值，未运行模型、未检测媒体内容。外接设置/提示词需运行时校验；设置与素材不会自动传给视频节点。"};
}

function button(node, label, fn) {
    const w = node.addWidget("button",label,"", async () => {
        try { await fn(); } catch(e) { openText("HappyWan", String(e?.message || e)); }
    },{serialize:false});
    w.serialize=false; w.serializeValue=()=>undefined;
    return w;
}

// Use just a directly connected Show Text sink. A full queue, paid partner
// node, rerouted arbitrary sink, or an ambiguous nested graph is never a fallback.
async function queueText(node) {
    const graph = node.graph;
    if (!graph || graph !== (app.rootGraph || app.graph)) throw Error("请在主画布使用单节点预览；不会运行整个工作流。");
    if (node.mode !== 0 && node.mode != null) throw Error("请先启用 HappyWan 增强节点。");
    if (busy.has(node)) throw Error("正在提交当前预览，请稍候。");
    const linkAt = id => graph.links?.get?.(id) || graph.links?.[id];
    // Prevent partial queue from pulling an unexpected upstream partner inference.
    const seen=new Set(), todo=[node];
    while(todo.length) {
        const n=todo.pop(); if(!n || seen.has(n)) continue; seen.add(n);
        if(n!==node && (n.subgraph || n.constructor?.nodeData?.api_node || n.constructor?.nodeData?.is_api_node ||
           /(?:Api|API)$/.test(n.comfyClass || n.type || ""))) throw Error("上游包含外部生成节点或子图。请先保存素材并用加载节点输入，避免单独写词触发其他推理。");
        for(const port of n.inputs || []) if(port.link!=null) todo.push(graph.getNodeById(linkAt(port.link)?.origin_id));
    }
    let sink;
    for(const id of node.outputs?.[0]?.links || []) {
        const link=linkAt(id), target=graph.getNodeById(link?.target_id);
        if((target?.comfyClass || target?.type)==="T8ShowText" && !target.mode && target.inputs?.[link.target_slot]?.name==="text") {sink=target;break;}
    }
    if(!sink) {
        sink=globalThis.LiteGraph?.createNode?.("T8ShowText");
        if(!sink) throw Error("T8 Show Text 未注册，无法安全预览。");
        const x=node.pos[0]+node.size[0]+64; let y=node.pos[1];
        const obstacles=(graph._nodes || []).map(n=>n.getBounding?.() || [n.pos[0],n.pos[1]-30,n.size[0],n.size[1]+30])
            .filter(([left,,width])=>left<x+440 && left+width>x).sort((a,b)=>a[1]-b[1]);
        for(const [,top,,height] of obstacles) {if(top>y+240)break;if(top+height>y-40)y=top+height+48;}
        graph.beforeChange?.();
        try{
            sink.pos=[x,y]; graph.add(sink); sink.setSize?.([440,200]);
            if(!node.connect(0,sink,sink.findInputSlot("text"))){graph.remove(sink);throw Error("无法创建预览接线。");}
        } finally{graph.afterChange?.();}
    }
    const targets=new Set([String(sink.id)]);
    for(const output of node.outputs || [])for(const id of output.links || []){
        const l=linkAt(id), s=graph.getNodeById(l?.target_id);
        if((s?.comfyClass || s?.type)==="T8ShowText" && !s.mode && s.inputs?.[l.target_slot]?.name==="text")targets.add(String(s.id));
    }
    busy.add(node);
    try {
        if(submitted.has(node)){
            const slot=widget(node,"recovery_slot")?.value;
            if(!slot)throw Error("无法核对上次任务所属节点；请等待队列完成。");
            const response=await api.fetchApi("/queue",{cache:"no-store",signal:globalThis.AbortSignal?.timeout?.(3500)});
            if(!response.ok)throw Error("无法确认上次写词是否完成，不会重复提交。");
            const status=await response.json();
            if(!Array.isArray(status.queue_running)||!Array.isArray(status.queue_pending))throw Error("无法确认队列状态。");
            for(const row of [...status.queue_running,...status.queue_pending]){
                if(!Array.isArray(row)||!row[2] || typeof row[2]!=="object")throw Error("无法核对任务来源。");
                if(Object.values(row[2]).some(r=>r?.class_type===ID && r.inputs?.recovery_slot===slot))
                    throw Error("此节点已有排队或运行的写词任务。为避免重复请求，请等待完成。");
            }
        }
        const queued=await app.queuePrompt(0,1,[...targets]);if(queued!==false)submitted.add(node);
    } finally{busy.delete(node);}
}

function install(n) {
    if(n.t8HappyWanUI)return;
    n.t8HappyWanUI=true;
    button(n,"高级设置 / Advanced",()=>{
        n.t8HappyWanAdvanced=!n.t8HappyWanAdvanced;
        if("showAdvanced" in n)n.showAdvanced=n.t8HappyWanAdvanced;
        refreshLayout(n,true);
    });
    button(n,"▶ 只运行提示词增强 / Enhance only",()=>queueText(n));
    button(n,"预览上次输出 / Last prompt",()=>openText("上次返回的提示词 / Last result",history.get(n)?.prompt || "尚无本次画布的运行结果。"));
    button(n,"复制上次正文 / Copy last prompt",async()=>{
        const text=history.get(n)?.prompt; if(!text)throw Error("请先运行增强节点。");
        if(navigator.clipboard?.writeText){try{await navigator.clipboard.writeText(text);return;}catch{/* manual fallback */}}
        openText("无法直接写入剪贴板，请手动复制",text);
    });
    button(n,"预检与上次诊断 / Inspect",()=>{
        const prior=history.get(n)?.report;
        openText("当前画布接线 / 上次执行诊断",JSON.stringify({...preflight(n),
            last_execution:prior || null},null,2));
    });
    const recovery=addCompletionRecoveryButton(n,ID,{queuePrompt:()=>queueText(n)});
    if(recovery){recovery.label=recovery.name="恢复上次结果 / Restore last";recovery.serialize=false;}
    button(n,"从上次结果切换段 / Select cached part",async()=>{
        n.t8EnsureRecoverySlot?.();
        const slot=widget(n,"recovery_slot")?.value, action=widget(n,"recovery_action");
        if(!slot || !action) throw Error("恢复槽未就绪。");
        const resp=await fetch(`/t8-prompt-enhancer/completion-recovery/${encodeURIComponent(ID)}/${encodeURIComponent(slot)}`,
            {cache:"no-store",headers:{Accept:"application/json"}});
        if(!resp.ok || !(await resp.json()).recoverable)throw Error("没有可切换的完整缓存，请先运行增强。");
        action.value="select_part";
        try{await queueText(n);}finally{action.value="normal";}
    });
    const ensure=n.t8EnsureRecoverySlot;
    n.t8EnsureRecoverySlot=()=>{ensure?.(); const g=app.rootGraph || app.graph;ensureWorkflowOwner(n,g,OWNER);ensureAcrossGraphs(n,g);};
    const provider=widget(n,"api_mode");
    if(provider){
        const change=provider.callback;provider.callback=function(){const r=change?.apply(this,arguments);requestAnimationFrame(()=>refreshLayout(n));return r;};
    }
    requestAnimationFrame(()=>refreshLayout(n,true));
}

app.registerExtension({
    name:"T8.HappyWanPromptEnhancer",
    beforeRegisterNodeDef(Type, data){
        if(data.name!==ID)return;
        const proto=Type.prototype;
        const {onNodeCreated,onAdded,onConfigure,onSerialize,onExecuted,onConnectionsChange,onDrawForeground,toggleAdvanced,hasAdvancedWidgets}=proto;
        if(typeof toggleAdvanced==="function"){
            if(typeof hasAdvancedWidgets==="function")proto.hasAdvancedWidgets=function(){
                // Native visibility probes no longer see controls once this
                // extension compacts them, but our extended controls still exist.
                return Boolean(this.t8HappyWanUI && widget(this,"system_prompt")) || hasAdvancedWidgets.apply(this,arguments);
            };
            proto.toggleAdvanced=function(){
                const result=toggleAdvanced.apply(this,arguments);
                this.t8HappyWanAdvanced=Boolean(this.showAdvanced);
                refreshLayout(this,true);return result;
            };
        }
        proto.onNodeCreated=function(){ const r=onNodeCreated?.apply(this,arguments);install(this);return r; };
        proto.onDrawForeground=function(ctx){const result=onDrawForeground?.apply(this,arguments);drawLinkedText(this,ctx);return result;};
        proto.onAdded=function(){const r=onAdded?.apply(this,arguments);this.t8EnsureRecoverySlot?.();return r;};
        proto.onConfigure=function(info){
            const map=safeMap(this,info);
            const adjusted=map ? {...info,widgets_values:(this.widgets || []).map(w=>map[w.name] ?? w.value),widgets_values_named:map} : info;
            const r=onConfigure?.call(this,adjusted);
            for(const [k,v] of Object.entries(map || {})){const w=widget(this,k);if(w){w.value=v;if(w.inputEl)w.inputEl.value=String(v);}}
            // The host may have restored positional values from an imported file
            // without named metadata. Treat private values identically there.
            for(const w of this.widgets || []){
                if(!eligible(w))continue;
                const v=shareable(w.name,w.value);
                if(v!==w.value){w.value=v;if(w.inputEl)w.inputEl.value=String(v);}
            }
            if(typeof info?.properties?.[OWNER]==="string") (this.properties ||= {})[OWNER]=info.properties[OWNER];
            this.t8EnsureRecoverySlot?.();history.delete(this);requestAnimationFrame(()=>refreshLayout(this,true));return r;
        };
        proto.onSerialize=function(info){
            const r=onSerialize?.apply(this,arguments);
            this.t8EnsureRecoverySlot?.();
            const map=named(this);
            info.properties={...info.properties,[STATE]:map,...(this.properties?.[OWNER]?{[OWNER]:this.properties[OWNER]}:{})};
            info.widgets_values_named={...map};info.widgets_values=Object.values(map);
            return r;
        };
        proto.onExecuted=function(msg){
            const r=onExecuted?.apply(this,arguments);
            const p=msg?.t8_happywan_prompt?.[0], report=msg?.t8_happywan_report?.[0];
            if(typeof p==="string"){let parsed=null;try{parsed=JSON.parse(report);}catch{/* absent */}history.set(this,{prompt:p,report:parsed});}
            return r;
        };
        proto.onConnectionsChange=function(){const r=onConnectionsChange?.apply(this,arguments);requestAnimationFrame(()=>refreshLayout(this));return r;};
    }
});
