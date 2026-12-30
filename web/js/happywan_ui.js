// UI-only actions. They never form part of the workflow's positional widget list.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { addCompletionRecoveryButton } from "./completion_recovery_ui.mjs";
import { ensureAcrossGraphs, ensureWorkflowOwner, writerPreview } from "./h3_image_ui.mjs";

const ID = "HappyWanPromptEnhancerT8", STATE = "t8_happywan_widgets_v1";
const OWNER = "t8_happywan_workflow_owner_v1";
const history = new WeakMap(), busy = new WeakSet();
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
    "director_profile","performance_mode","api_mode","local_model","local_mmproj","shot_count","total_chars","prompt_count"]);
const layoutState=new WeakMap();
const writerFields=new Set(["custom_model","openai_base_url","ai_workshop_model","local_model","local_mmproj"]);
const pinName=i=>i.widget?.name || i.name;
// Classic ignores advanced flags on sockets. Store the definitions once;
// never splice node.inputs or remove a live, floating or auto-grow input.
const optionSpecs=new WeakMap();
const optionNames=new Set(["performance_director_config","character_performance_bible","storyboard_director_config",
    "combat_camera_config","color_style_config","creator_style_config","speech_reference","visual_marker_config","api_key"]);
function rememberOptions(n){
    const specs=new Map();
    for(const p of n.inputs||[])if(!p.widget && optionNames.has(p.name))
        specs.set(p.name,{type:p.type,shape:p.shape,localized_name:p.localized_name||p.label});
    optionSpecs.set(n,specs);
}
function syncOptions(n,advanced,cloud){
    const specs=optionSpecs.get(n);
    if(!specs?.size || !n.graph || !n.removeInput || !n.addInput)return;
    const wants=k=>advanced || (k==="api_key" && cloud);
    for(let i=n.inputs.length-1;i>=0;i--){
        const p=n.inputs[i];
        if(!specs.has(p.name)||p.widget||p.link!=null||wants(p.name))continue;
        const floating=n.graph.floatingLinks?.values?.();
        if(floating && Array.from(floating).some(l=>l.target_id===n.id && l.target_slot===i))continue;
        n.removeInput(i);
    }
    for(const [name,{type,...options}] of specs)
        if(wants(name) && !n.inputs.some(p=>p.name===name))n.addInput(name,type,options);
}
function labelMedia(n){
    const names={image:"参考图",video:"参考视频",audio:"参考音频"};
    for(const input of n.inputs||[]){
        const m=/^reference_(?:images|videos|audios)\.(image|video|audio)(\d+)$/.exec(input.name);
        if(!m || (input.label && !input.label.startsWith(names[m[1]])))continue;
        input.label=names[m[1]]+" "+m[2]+" / Ref "+m[1]+" "+m[2];
    }
}
// Only constrain literal canvas fields. Linked inputs are resolved at execution
// and a cached plan can have more parts than the currently displayed one.
function syncPartSelector(n){
    const part=widget(n,"active_part");
    if(!part || !part.options)return;
    const duration=widget(n,"duration_seconds")?.value;
    const count=widget(n,"prompt_count")?.value ?? 0;
    const linked=(n.inputs || []).some(i=>i.link!=null &&
        ["active_part","duration_seconds","prompt_count","task_type"].includes(i.widget?.name || i.name));
    let limit=100;
    if(!linked && Number.isInteger(duration) && (duration===-1 || duration>=2) &&
        Number.isInteger(count) && count>=0 && count<=100){
        const planned=widget(n,"task_type")?.value==="edit"?1:(count || (duration===-1?1:Math.ceil(duration/45)));
        limit=Math.max(planned,history.get(n)?.report?.segment_count || 0);
    }
    if(part.options.max!==limit)part.options.max=limit;
    if(limit===1 && part.value>1 && (widget(n,"recovery_action")?.value || "normal")==="normal"){
        // There is exactly one possible selection. Do not repurpose it as a shot count.
        part.value=1;
        if(part.inputEl)part.inputEl.value="1";
        n.setDirtyCanvas?.(true,true);
    }
}
function refreshLayout(n, force=false){
    labelMedia(n);
    syncPartSelector(n);
    const advanced=Boolean(n.t8HappyWanAdvanced);
    const {mode,shared}=writerPreview(n);
    const local=mode.includes("GGUF");
    const signature=JSON.stringify([advanced,mode,shared,(n.inputs||[]).filter(i=>i.link!=null).map(pinName)]);
    if(!force && signature===layoutState.get(n))return;
    layoutState.set(n,signature);
    syncOptions(n,advanced,!local && !mode.includes("Strata"));
    const provider=widget(n,"api_mode"), run=n.widgets?.find(w=>w.t8HappyRun);
    if(provider)provider.label=shared?"共享优先，以下为备用 / Shared override":"写词渠道 / Writer";
    if(run){
        const kind=!mode?"渠道待定，可能计费":local?"本地 GGUF":mode.includes("Strata")?"Strata":"云端可能计费";
        run.label="▶ 只运行提示词增强 / Enhance only · "+(shared?"共享 · ":"")+kind;
    }
    for(const w of n.widgets||[]){
        if(w.type==="button" || !w.name || w.name.startsWith("recovery_") || w.name==="api_key")continue;
        if(w.serialize===false || w.options?.serialize===false)continue;
        const linked=n.inputs?.some(i=>(i.name===w.name || i.widget?.name===w.name)&&i.link!=null);
        const nativeConverted=Object.hasOwn(w,"origType") && w.type?.startsWith("converted-widget");
        const inline=typeof n.updateComputedDisabled==="function";
        const legacyLength=w.name==="target_chars" && (!widget(n,"total_chars") || (w.value>0 && !widget(n,"total_chars").value));
        const directField=!shared && (local ? ["local_model","local_mmproj"].includes(w.name)
            : mode.includes("OpenAI") ? ["openai_base_url","custom_model"].includes(w.name)
            : mode.includes("工坊") && w.name==="ai_workshop_model");
        const basic=writerFields.has(w.name)?directField:BASIC.has(w.name);
        const shouldShow=Boolean((advanced || legacyLength || basic || (linked && inline)) &&
            (!linked || inline) && !nativeConverted);
        if((directField || legacyLength) && w.advanced)w.advanced=false;
        w.t8HappyWanOriginal ||= {type:nativeConverted?w.origType:w.type,compute:nativeConverted?w.origComputeSize:w.computeSize,display:w.element?.style?.display||""};
        if(!nativeConverted){
            // Vue Nodes renders converted-widget as a real socket even when
            // hidden. Keep native types and hide the row, not the value.
            if(!w.visibility)w.type=shouldShow?w.t8HappyWanOriginal.type:"converted-widget";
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
// Runtime presentation is independent of the positional workflow format.
// Keep the original widget objects (including converted inputs and callbacks).
const savedOrder=new WeakMap();
function arrangeControls(n){
    if(savedOrder.has(n) || !n.widgets?.length)return;
    const widgets=[...n.widgets];
    savedOrder.set(n,widgets.map(w=>w.name));
    const primary=["prompt","duration_seconds","shot_count",widget(n,"total_chars")?"total_chars":"target_chars",
        "prompt_count","active_part"];
    const front=primary.map(k=>widget(n,k)).filter(Boolean);
    for(const w of front)if(w.advanced)w.advanced=false;
    n.widgets.splice(0,widgets.length,...front,...widgets.filter(w=>!front.includes(w)));
}
function named(n){
    const values=new Map((n.widgets || []).filter(eligible).map(w=>[w.name,shareable(w.name,w.value)]));
    const keys=new Set([...(savedOrder.get(n)||[]),...values.keys()]);
    return Object.fromEntries([...keys].filter(k=>values.has(k)).map(k=>[k,values.get(k)]));
}

function safeMap(n, data) {
    // New workflows carry named state. Positional-only legacy inputs are left to Comfy.
    const saved = [data?.properties?.[STATE], data?.widgets_values_named].filter(
        value=>value && typeof value==="object" && !Array.isArray(value));
    let raw=data?.widgets_values;
    if (!saved.length && savedOrder.has(n) && Array.isArray(raw)){
        const keys=savedOrder.get(n);
        // ComfyUI may group required numbers before optional combos. A
        // legacy linked prompt can be omitted in either ordering. Require
        // the full task/model + numeric pair before shifting anything.
        if(keys[0]==="prompt" && keys.slice(1,5).every(k=>["duration_seconds","active_part","task_type","target_model"].includes(k))
            && keys.length>=5){
            const taskAt=i=>typeof raw[i]==="string" && ["happywan","happywan-prime"].includes(raw[i+1]) &&
                (!Array.isArray(widget(n,"task_type").options?.values) || widget(n,"task_type").options.values.includes(raw[i]));
            const numsAt=i=>Number.isInteger(raw[i]) && Number.isInteger(raw[i+1]);
            const offset=data.inputs?.some(p=>pinName(p)==="prompt" && p.link!=null) &&
                ((taskAt(0)&&numsAt(2)) || (numsAt(0)&&taskAt(2))) ? 0 : 1;
            const numbersFirst=numsAt(offset) && taskAt(offset+2);
            if(numbersFirst || (taskAt(offset)&&numsAt(offset+2))){
                const names=numbersFirst ? ["duration_seconds","active_part","task_type","target_model"]
                    : ["task_type","target_model","duration_seconds","active_part"];
                const head=keys.slice(1,5).map(k=>raw[offset+names.indexOf(k)]);
                raw=[offset ? raw[0] : "",...head,...raw.slice(offset+4)];
            }
        }
        saved.push(Object.fromEntries(keys.map((key,i)=>[key,raw[i]])));
    }
    if (!saved.length) return null;
    const map = {};
    for(const name of ["prompt_count","total_chars"])if(widget(n,name))map[name]=0;
    for (const w of n.widgets || []) {
        if (!eligible(w)) continue;
        if (secret(w.name) || localPath(w.name)) { map[w.name] = ""; continue; }
        if (w.name === "recovery_action") { map[w.name] = "normal"; continue; }
        // A ComfyUI debug export redacts any name containing "token", even
        // this integer. Never feed the redaction string to the runtime.
        if(w.name==="local_max_tokens"){
            const fallback=raw?.[savedOrder.get(n)?.indexOf(w.name)];
            const value=[...saved.map(item=>item[w.name]),fallback].find(v=>Number.isInteger(v) && v>=256 && v<=61440);
            map[w.name]=value ?? 2048;
            continue;
        }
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
    const connections=(node.inputs || []).filter(i=>i.link!=null).map(pinName), linked=new Set(connections);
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
        const textOnly=task==="text" || (task==="auto" && !actualFrames && !refs.length && !source);
        if((textOnly || ["remix","bridge","extend_forward","extend_backward","extend_both"].includes(task))
            && widget(node,"prompt") && !linked.has("prompt") && !String(widget(node,"prompt").value || "").trim())
            errors.push("请填写创意或任务说明 / Add a brief");
        if(task==="edit"&&!linked.has("prompt")){
            const brief=String(widget(node,"prompt")?.value || "").trim();
            if(!brief || /^(?:(?:不改|不编辑|无需修改|不做任何修改|什么都不改|保持原样|原样不动)|(?:no (?:edit|changes?)|do not (?:edit|change anything)|keep (?:it|everything) unchanged))[。.!！\s]*$/i.test(brief))
                errors.push("编辑需说明具体修改内容 / Supply an edit instruction");
        }
        if(task==="edit"&&!linked.has("duration_seconds")&&duration!==-1)notices.push("视频编辑用智能时长 -1 / Editing uses adaptive duration");
    }
    if(!linked.has("duration_seconds") && Number.isFinite(duration) &&
        (duration!==-1 && (!Number.isInteger(duration)||duration<2||duration>3600)))errors.push("有效时长为 -1 或 2–3600 秒，超过 45 秒分段");
    const count=widget(node,"prompt_count")?.value ?? 0;
    if(!linked.has("prompt_count") && !linked.has("task_type")){
        if(task==="edit" && count>1)errors.push("视频编辑只支持一条提示词 / Editing uses one prompt");
        if(!linked.has("duration_seconds")){
            const parts=task==="edit"?1:(count || (duration===-1?1:Math.ceil(duration/45)));
            if(task!=="edit" && count>0 && duration!==-1 && (duration<2*count || duration>45*count))
                errors.push("每条需 2–45 秒，请调整总时长或条数 / Allow 2–45 seconds per prompt");
            if(!linked.has("active_part") && part>parts)
                errors.push("段号超出提示词条数；单段请选 1，镜头数填「每段镜数」 / Use Shots per part for shot count");
        }
    }
    const dynamic=connections.filter(k=>!["source_video","first_frame","last_frame"].includes(k)&&!k.startsWith("reference_"));
    const writer=writerPreview(node);
    if(!writer.mode)notices.push("写词渠道执行时确定，可能计费。请核对上游配置和素材授权。");
    return {writing_provider:writer.label,shared_provider:writer.shared,current_task:linked.has("task_type")?null:task,current_duration:linked.has("duration_seconds")?null:duration,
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
function previewTargets(node,graph) {
    const linkAt = id => graph.links?.get?.(id) || graph.links?.[id];
    // Prevent partial queue from pulling an unexpected upstream partner inference.
    const seen=new Set(), todo=[node];
    while(todo.length) {
        const n=todo.pop(); if(!n || seen.has(n)) continue; seen.add(n);
        if(n!==node && (n.subgraph || n.constructor?.nodeData?.api_node || n.constructor?.nodeData?.is_api_node ||
           /(?:Api|API)$/.test(n.comfyClass || n.type || ""))) throw Error("上游包含外部生成节点或子图。请先保存素材并用加载节点输入，避免单独写词触发其他推理。");
        for(const port of n.inputs || []) if(port.link!=null){
            const source=graph.getNodeById(linkAt(port.link)?.origin_id);
            if(!source)throw Error("上游接线已断开，请重新连接。");
            todo.push(source);
        }
    }
    let sink;
    for(const id of node.outputs?.[0]?.links || []) {
        const link=linkAt(id), target=graph.getNodeById(link?.target_id);
        if(!link || !target)throw Error("输出接线已断开，请重新连接。");
        if((target.comfyClass || target.type)==="T8ShowText" && !target.mode && target.inputs?.[link.target_slot]?.name==="text") {sink=target;break;}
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
    return [...targets];
}

// The first click after a reload can collide with a pending job started by
// the main Run button. Inspect the live queue before mutating the graph.
async function checkQueue(slot){
    const response=await api.fetchApi("/queue",{cache:"no-store",signal:globalThis.AbortSignal?.timeout?.(3500)});
    if(!response.ok)throw Error("无法确认上次写词是否完成，不会重复提交。");
    const status=await response.json();
    if(!Array.isArray(status?.queue_running)||!Array.isArray(status?.queue_pending))throw Error("无法确认队列状态。");
    for(const row of [...status.queue_running,...status.queue_pending]){
        if(!Array.isArray(row)||!row[2] || typeof row[2]!=="object")throw Error("无法核对任务来源。");
        if(Object.values(row[2]).some(r=>r?.class_type===ID && r.inputs?.recovery_slot===slot))
            throw Error("此节点已有排队或运行的写词任务。为避免重复请求，请等待完成。");
    }
}

// An asynchronous queue read must not retarget an action to a different
// provider or newly wired branch. Ignore harmless moves and layout updates.
function previewRoute(node){
    const {mode,shared}=writerPreview(node);
    return JSON.stringify([mode,shared,
        (node.inputs||[]).filter(p=>p.link!=null).map(p=>[pinName(p),p.link]),
        (node.outputs||[]).map(p=>p.links||[])]);
}

async function queueText(node,action="normal"){
    const graph=node.graph;
    if(!graph || graph!==(app.rootGraph || app.graph))throw Error("请在主画布使用单节点预览；不会运行整个工作流。");
    if(node.mode)throw Error("请先启用 HappyWan 增强节点。");
    if(busy.has(node))throw Error("正在提交当前预览，请稍候。");
    busy.add(node);
    try{
        node.t8EnsureRecoverySlot?.();
        const slot=widget(node,"recovery_slot")?.value, control=widget(node,"recovery_action");
        const part=widget(node,"active_part")?.value, expected=action==="select_part"?"normal":action;
        if(!slot || !control || control.value!==expected)throw Error("恢复槽未就绪或正在恢复，请稍后重试。");
        const route=previewRoute(node);
        if(action==="select_part"){
            const resp=await api.fetchApi("/t8-prompt-enhancer/completion-recovery/"+ID+"/"+encodeURIComponent(slot),
                {cache:"no-store",headers:{Accept:"application/json"},signal:globalThis.AbortSignal?.timeout?.(4000)});
            if(!resp.ok || !(await resp.json()).recoverable)throw Error("没有可切换的完整缓存，请先运行增强。");
        }
        await checkQueue(slot);
        if(node.mode || node.graph!==graph || graph!==(app.rootGraph || app.graph) || graph.getNodeById(node.id)!==node ||
            widget(node,"recovery_slot")?.value!==slot || widget(node,"recovery_action")!==control ||
            control.value!==expected || widget(node,"active_part")?.value!==part || previewRoute(node)!==route)
            throw Error("工作流或段号已更改，请重试。");
        const targets=previewTargets(node,graph);
        if(action==="select_part")control.value=action;
        try{return await app.queuePrompt(0,1,targets);}
        finally{if(action==="select_part")control.value="normal";}
    } finally{busy.delete(node);}
}

function install(n) {
    if(n.t8HappyWanUI)return;
    n.t8HappyWanUI=true;
    n.t8RefreshWriter=()=>refreshLayout(n);
    rememberOptions(n);
    arrangeControls(n);
    labelMedia(n);
    button(n,"高级设置 / Advanced",()=>{
        n.t8HappyWanAdvanced=!n.t8HappyWanAdvanced;
        if("showAdvanced" in n)n.showAdvanced=n.t8HappyWanAdvanced;
        refreshLayout(n,true);
    });
    button(n,"▶ 只运行提示词增强 / Enhance only",()=>queueText(n)).t8HappyRun=true;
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
    const recovery=addCompletionRecoveryButton(n,ID,{
        beforeQueue:()=>{if(busy.has(n))throw Error("正在提交预览，请稍候。");},
        queuePrompt:()=>queueText(n,"restore_last")
    });
    if(recovery){recovery.label=recovery.name="恢复上次结果 / Restore last";recovery.serialize=false;}
    button(n,"从上次结果切换段 / Select cached part",()=>queueText(n,"select_part"));
    const ensure=n.t8EnsureRecoverySlot;
    n.t8EnsureRecoverySlot=()=>{ensure?.(); const g=app.rootGraph || app.graph;ensureWorkflowOwner(n,g,OWNER);ensureAcrossGraphs(n,g);};
    for(const name of ["duration_seconds","prompt_count","task_type","active_part","total_chars"]){
        const field=widget(n,name);
        if(!field)continue;
        const original=field.callback;
        field.callback=function(){
            const result=original?.apply(this,arguments);
            queueMicrotask(()=>name==="total_chars"?refreshLayout(n,true):syncPartSelector(n));
            return result;
        };
    }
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
        // LiteGraph may assign positional values before calling onConfigure.
        // Project from the stored layout while widget types are still pristine.
        const configure=proto.configure;
        if(typeof configure==="function")proto.configure=function(info,...args){
            const map=safeMap(this,info);
            if(map)info={...info,widgets_values_named:map,
                widgets_values:this.widgets.map(w=>map[w.name] ?? w.value)};
            return configure.call(this,info,...args);
        };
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
            this.t8EnsureRecoverySlot?.();history.delete(this);
            syncPartSelector(this);
            requestAnimationFrame(()=>refreshLayout(this,true));return r;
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
            if(typeof p==="string"){let parsed=null;try{parsed=JSON.parse(report);}catch{/* absent */}history.set(this,{prompt:p,report:parsed});syncPartSelector(this);}
            return r;
        };
        proto.onConnectionsChange=function(){const r=onConnectionsChange?.apply(this,arguments);requestAnimationFrame(()=>refreshLayout(this));return r;};
    }
});
