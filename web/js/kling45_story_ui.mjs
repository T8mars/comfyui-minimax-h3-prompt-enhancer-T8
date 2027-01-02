// Result-only controls. No graph mutations, serialization, model requests or media uploads.
import {openStory,reviewFilmDoc} from "./kling45_post.mjs";

const make=(tag,text,style="")=>{
    const item=document.createElement(tag);
    item.style.cssText=style;
    if (text!=null) item.textContent=text;
    return item;
};
const hint=text=>make("div",text,"opacity:.8;line-height:1.6;font-size:12px;margin:6px 0;white-space:pre-wrap");
const row=()=>make("div",null,"display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:8px 0");
const card=(text)=>make("div",text,"white-space:pre-wrap;overflow-wrap:anywhere;border:1px solid #8885;padding:10px 12px;border-radius:10px;margin:6px 0;line-height:1.65");
function button(name, action) {
    const b=make("button",name,"font-size:13px;line-height:1.5;padding:5px 10px;border:1px solid #8886;border-radius:7px;cursor:pointer;color:inherit;background:var(--comfy-input-bg)");
    b.type="button"; b.onclick=action;
    return b;
}
function save(name,value) {
    const a=make("a");
    const json=name.endsWith(".json");
    const content=json ? JSON.stringify(value,null,2) : value;
    const url=URL.createObjectURL(new Blob([content],{type:json?"application/json;charset=utf-8":"text/plain;charset=utf-8"}));
    a.href=url; a.download=name; a.click();
    setTimeout(()=>URL.revokeObjectURL(url),10000);
}
function copy(label,content,host) {
    const b=button(label,async()=>{
        try {
            await navigator.clipboard.writeText(content);
            b.textContent="✓ 已复制";
            setTimeout(()=>{ b.textContent=label; },1600);
        } catch {
            const manual=make("textarea",null,"display:block;width:100%;height:120px;margin-top:8px");
            manual.value=content; manual.readOnly=true; manual.setAttribute("aria-label","复制文本 / Copy text");
            manual.onblur=()=>manual.remove();
            host.append(manual); manual.focus(); manual.select();
        }
    });
    return b;
}

export function storyboard(plan) {
    return plan.segments.map(segment=>{
        const title=segment.story.id+" · "+segment.story.at.join("–")+" s";
        return [title,...segment.shots.map(s=>s.full_delivery.join("–")+"s  |  "+
            s.delivery.join("–")+"s  |  "+[s.camera,s.action,s.sound].filter(Boolean).join(" · "))].join("\n");
    }).join("\n\n");
}

function timeline(body,plan,jump) {
    const {turnsheet,continuity}=plan.film;
    body.append(card(turnsheet.question+"\n→ "+turnsheet.answer));
    if (continuity) body.append(hint(continuity));
    if (turnsheet.inventory) body.append(hint("物件与材质："+turnsheet.inventory));
    const pending=new Set(turnsheet.events.flatMap(e=>e.plant || []));
    for (const e of turnsheet.events) for (const k of e.pay || []) pending.delete(k);
    if (pending.size) body.append(hint("待回收的伏笔（开放式结局可保留）："+[...pending].join("、")));
    for (const [index,e] of turnsheet.events.entries()) {
        const item=card();
        const bar=row();
        bar.style.margin="0 0 4px";
        // Several authored events can share a prompt. Show one jump per
        // segment, not hundreds of duplicate controls for dense timelines.
        const segment=plan.segments.findIndex(part=>Math.abs(part.story.at[0]-e.start)<1e-6);
        bar.append(make("strong",e.id+"   "+e.start+"–"+e.end+" s","margin-right:auto"));
        if (segment>=0) {
            const id=plan.segments[segment].story.id;
            bar.append(button("查看 "+id+" 分镜",()=>jump(1,segment)),button(id+" 分段词",()=>jump(2,segment)));
        }
        item.append(bar,make("div",e.action));
        if (e.result && !e.action.endsWith(e.result)) item.append(make("div","→ "+e.result));
        const markers=[["after","承接"],["plant","埋设"],["pay","回收"]]
            .filter(([key])=>e[key]?.length).map(([key,label])=>label+" "+e[key].join("、"));
        if (index && !e.after?.length) markers.push("未标前因，核对是否刻意断开");
        if (index && e.result===turnsheet.events[index-1].result) markers.push("前后结果相同，核对是否只换机位");
        if (e.bridge) markers.push("声音交接："+e.bridge);
        if (markers.length) item.append(hint(markers.join(" · ")));
        body.append(item);
    }
    const actions=row();
    actions.append(copy("复制事件表",JSON.stringify(turnsheet),body),
        button("导出事件表 / Events",()=>save("turnsheet.json",turnsheet)),
        button("导出拍摄表 / Takes",()=>save("plan.json",plan.film.shooting)),
        button("整片方案 / All JSON",()=>save("kling-story.json",plan)));
    body.prepend(actions);
    body.append(hint("事件不是镜头。可将事件表粘回创意框锁定剧情和时间，拍摄表单独交给审片使用。"));
}

// Local navigation never updates a widget, selected output, history or recovery.
function browse(body,plan,state,label,render) {
    const choices=row(),content=make("div");
    const picker=make("select",null,"max-width:100%;padding:6px;font-size:14px;color:inherit;background:var(--comfy-input-bg);border-radius:5px");
    picker.setAttribute("aria-label",label);
    for (const p of plan.segments) picker.append(make("option",p.story.id+" · "+p.story.at.join("–")+" s · "+p.shots.length+" 镜"));
    const previous=button("‹ 上一段",()=>show(state.index-1)), next=button("下一段 ›",()=>show(state.index+1));
    function show(index) {
        if (!Number.isInteger(index) || !plan.segments[index]) return;
        state.index=index;
        picker.selectedIndex=index;
        previous.disabled=index===0;
        next.disabled=index===plan.segments.length-1;
        for (const b of [previous,next]) {
            b.style.opacity=b.disabled?".4":"1";
            b.style.cursor=b.disabled?"default":"pointer";
        }
        content.replaceChildren();
        render(index,content);
        body.scrollTop=0;
    }
    picker.onchange=()=>show(picker.selectedIndex);
    choices.append(previous,picker,next);
    body.append(choices,content);
    show(state.index);
    return choices;
}

function shots(body,plan,state) {
    const actions=row();
    const all=storyboard(plan);
    actions.append(button("导出分镜 / Board",()=>save("storyboard.txt",all)),copy("复制分镜",all,body));
    body.append(actions,hint("按段查看，复制与导出包含整片。全片秒数 · 段内秒数 · 主视点、动作与声音。视频模型请用「分段词」。"));
    // Up to 12,000 shots in a plan. Mount only the selected part.
    browse(body,plan,state,"浏览分镜 / Browse shots",(index,content)=>{
        const part=plan.segments[index];
        for (const s of part.shots) {
            const block=card();
            block.append(make("strong",s.full_delivery.join("–")+" s  ·  "+s.delivery.join("–")+" s  ·  #"+s.number),
                make("div",[s.camera,s.action].filter(Boolean).join(" ｜ ")));
            if (s.sound) block.append(hint("声音："+s.sound));
            content.append(block);
        }
    });
}

function prompts(body,plan,external,state) {
    const choices=browse(body,plan,state,"浏览分段 / Browse prompts",(index,content)=>{
        const {settings,story,prompt}=plan.segments[index];
        const actions=row();
        actions.append(copy("复制本段投喂词 / Copy",prompt,content),
            button("下载本段",()=>save(story.id+".txt",prompt)));
        content.replaceChildren(hint("生成 "+settings.duration+" s，保留 "+settings.keep_window.join("–")+" s"+
            (settings.review_sync?" · 变速需复核原声":"")+"。下面只复制本段正文。"),actions,card(prompt),
            hint("接入："+story.enter+"\n接出："+story.exit));
        if (story.audio_in || story.audio_out)
            content.append(hint("声音接口："+(story.audio_in||"—")+" → "+(story.audio_out||"—")));
    });
    choices.append(button("下载全部提示词",()=>save("prompts.txt",
        plan.segments.map(p=>p.story.id+"\n"+p.prompt).join("\n\n"))));
    choices.after(hint(external ? "文件浏览不改变节点输出。" :
        "仅浏览，不改接线或输出。要换第一路正文，请用节点「从上次方案切换段」。"));
}

function sound(body,plan) {
    const post=plan.film.post;
    const labels={silent:"静音：保持无声，不排配音。",preserve_music:"保留原曲和口型关系，不套用整片新配。",
        whole_film_after_picture_lock:"锁画后再做整片配音。整片等时无声代理 + 一份台本，保留同期原声。",
        review_production_audio_first:"先对听同期声。若声线跨条断裂，再考虑锁画后的整片新配。"};
    body.append(card(labels[post.voice_policy]),hint("先看静音版确认因果。下方只标注剧本中可识别的对白所在镜头，不是实测嘴形、字幕或授权。"));
    for (const cue of post.dialogue_windows) body.append(card("P"+String(cue.part).padStart(2,"0")+" · #"+cue.shot+
        " · "+cue.window.join("–")+"s\n"+cue.say));
    if (!post.dialogue_windows.length) body.append(hint("本稿未提取到带说话标记的对白。"));
    const bridges=plan.segments.filter(p=>p.story.audio_out).map(p=>p.story.id+" · "+p.story.audio_out);
    if (bridges.length) body.append(card("声音交接\n"+bridges.join("\n")));
    body.append(hint("逐句择优，禁人声窗保持留白。锁画变动需重新对照。不会上传素材、克隆声音或调用配音接口。"));
}

function checks(body,plan,external) {
    body.append(hint("粘贴或选择一份本地 JSON：plan（拍摄 / 补拍）、cut（锁画）、voice（台本）或 mix（混录）。"+
        "仅检查标注，不读取素材、不上传、不保存到工作流。同一窗口切换页签保留草稿，关闭前请自行保存。"));
    const input=make("textarea",null,"width:100%;height:155px;resize:vertical;padding:8px;box-sizing:border-box;color:inherit;background:var(--comfy-input-bg);font-family:monospace;border-radius:6px");
    input.setAttribute("aria-label","本地复核清单 / Local checklist");
    const file=make("input",null,"max-width:100%;margin-bottom:6px");
    file.type="file";file.accept=".json,application/json";
    const result=make("div"),actions=row();
    result.setAttribute("aria-live","polite");
    const run=()=>{
        result.replaceChildren();
        try {
            if (input.value.length>1e6) throw new Error("请使用不超过 1 MB 的清单。");
            const raw=JSON.parse(input.value.replace(/^\uFEFF/,""));
            const report=reviewFilmDoc(raw,plan?.total_seconds);
            result.append(make("strong",report.kind+" · "+Number(report.seconds.toFixed(4))+" s · 仅标注复核"));
            for (const n of report.notes) result.append(hint(n));
            const tools=row();
            tools.append(copy("复制核对内容",report.rows.join("\n"),result),
                button("保存清单副本",()=>save("review.json",raw)));
            if (report.srt) tools.append(button("听校 SRT",()=>save("listening.srt",report.srt)));
            result.append(tools,card(report.rows.join("\n")));
        } catch (e) {
            result.append(card("请检查："+(e instanceof SyntaxError?"JSON 格式错误":String(e.message).slice(0,300))));
        }
    };
    file.onchange=async()=>{
        const f=file.files?.[0];
        if (!f) return;
        result.replaceChildren();
        try {
            if (f.size>1000000) { result.append(hint("清单超过 1 MB。"));return; }
            const value=await f.text();
            if (file.files?.[0]===f) { input.value=value; run(); }
        } catch {
            if (file.files?.[0]===f) result.append(hint("无法读取这份清单。"));
        } finally {
            if (file.files?.[0]===f) file.value="";
        }
    };
    input.oninput=()=>{ file.value=""; result.replaceChildren(); };
    actions.append(button("本地复核 / Check",run));
    if (plan) actions.append(button(external?"载入文件内的拍摄表":"载入上次拍摄表",()=>{
        file.value="";
        input.value=JSON.stringify(plan.film.shooting,null,2);
        run();
    }));
    body.append(file,input,actions,result);
}

function reader(plan,external) {
    const panel=make("section",null,"margin:12px 0;border:1px solid #8886;border-radius:12px;padding:12px;background:#8080800a");
    panel.append(make("strong",plan ? (external?"本地文件 / Local · ":"上次整片 / Last film · ")+plan.film.title :
        "整片工作台 / Story"));
    if (external) panel.append(hint("只读浏览本地方案，不替换画布缓存或正文。需要重新写词时，复制事件表到创意输入。"));
    if (!plan) panel.append(hint("创意框可填故事梗概、连续时间稿、按顺序写「第1段：…」或粘贴事件表。"+
        "长故事默认 90 秒，交付时长是全片，镜数按条。自定分界：高级设置 → 画幅与切点 → 全片分段点。"));
    const controls=row(), body=make("div",null,"max-height:44vh;overflow:auto;overscroll-behavior:contain;padding-right:4px");
    const state={index:plan ? plan.active_part-1 : 0};
    let checklist;
    function restoreChecks() {
        if (!checklist) {
            checklist=make("div");
            checks(checklist,plan,external);
        }
        body.append(checklist);
    }
    const tabs=plan?[
        ["事件表",()=>timeline(body,plan,(tab,part)=>{ state.index=part; select(tab); })],
        ["分镜",()=>shots(body,plan,state)],
        ["分段词",()=>prompts(body,plan,external,state)],
        ["声音",()=>sound(body,plan)],
        ["拍摄与后期复核",restoreChecks]
    ]:[["拍摄与后期复核",restoreChecks]];
    const select=index=>{
        for (const [i,b] of Array.from(controls.children).entries()) {
            b.style.boxShadow=i===index ? "inset 0 -3px #47ad95" : "";
            b.setAttribute("aria-pressed",String(i===index));
        }
        body.replaceChildren(); tabs[index][1](); body.scrollTop=0;
    };
    tabs.forEach(([name],index)=>controls.append(button(name,()=>select(index))));
    panel.append(controls,body);
    if (plan) select(0);
    return panel;
}

export function filmPanel(plan) {
    const host=make("div"), controls=row(), view=make("div"), note=hint("");
    const canvasView=reader(plan,false);
    host.setAttribute("data-kling-film","1");
    note.setAttribute("role","status");
    const file=make("input");
    file.type="file"; file.accept=".json,application/json"; file.hidden=true;
    file.setAttribute("aria-label","打开整片方案 / Open story");
    const reset=button("返回画布结果",()=>{
        file.value=""; note.textContent=""; reset.hidden=true;
        view.replaceChildren(canvasView);
    });
    reset.hidden=true;
    file.onchange=async()=>{
        const f=file.files?.[0];
        if (!f) return;
        note.textContent="";
        try {
            if (f.size>12000000) throw Error("请使用不超过 12 MB 的方案。");
            const text=await f.text();
            if (file.files?.[0]!==f) return;
            const data=openStory(JSON.parse(text.replace(/^\uFEFF/,"")));
            view.replaceChildren(reader(data,true));
            reset.hidden=false;
        } catch {
            note.textContent="未打开：请选择从「整片方案」导出的完整 kling-story.json（≤ 12 MB）。单项清单用「拍摄与后期复核」。";
        } finally {
            if (file.files?.[0]===f) file.value="";
        }
    };
    controls.append(button("打开整片 JSON / Open",()=>file.click()),file,reset,note);
    view.append(canvasView);
    host.append(view,controls);
    return host;
}
