// Local, data-only checks for the film handoff. This module has no file,
// network, queue or media APIs. Times are half-open; frame ranges use integers.
function requireField(condition, text) {
    if (!condition) throw new Error(text);
}
const list = (value,label,empty=false) => {
    requireField(Array.isArray(value) && (empty || value.length) && value.length<=10000, label+" 需要有效列表");
    return value;
};
function object(data,label) {
    requireField(data && typeof data==="object" && !Array.isArray(data),label+" 应为对象");
    return data;
}
function word(data,name) {
    const text=data?.[name];
    requireField(typeof text==="string" && !!text.trim(),name+" 需要非空文字");
    return text.trim();
}
function num(n,lo=0,hi=Number.MAX_SAFE_INTEGER,integer=false) {
    requireField(Number.isFinite(n) && n>=lo && n<=hi && (!integer || Number.isSafeInteger(n)),
        "数字、时长或范围异常："+lo+"–"+hi+(integer?"（整数）":""));
    return n;
}
function span(values,limit,integer=false) {
    requireField(Array.isArray(values) && values.length===2,"时间窗必须有两个端点");
    const [a,b]=values.map(x=>num(x,0,limit,integer));
    requireField(a<b,"时间窗起止错误："+a+"–"+b);
    return [a,b];
}
const cross = ([a,b],[t,u])=>a<u && b>t;
function unique(ids,id,label) {
    requireField(!ids.has(id),label+" 重复："+id);
    ids.add(id);
}

function takes(doc) {
    word(doc,"title");
    const seconds=num(doc.target,0.001);
    const lo=num(doc.min_seconds ?? 3,1,45,true), hi=num(doc.max_seconds ?? 45,lo,45,true);
    const seen=new Set(), marked=new Set(), receipts=new Set(), usable=new Set();
    let last="",kept=0;
    const rows=[], notes=[];
    for (const part of list(doc.segments,"segments")) {
        const id=word(part,"id"),goal=word(part,"goal"),start=word(part,"enter");
        const wait=list(part.depends_on ?? [],"depends_on",true);
        requireField(wait.every(v=>seen.has(v)),id+" 依赖未定义的前段");
        unique(seen,id,"段号");
        if (last && start!==last) notes.push(id+" 入口与前段出口不同，请复核手势、位置和声音。");
        last=word(part,"exit");
        const items=list(part.takes ?? [],"takes",true);
        const cap=num(part.limit ?? 1,1,3,true);
        requireField(items.length<=cap,id+" 已超拍摄条数上限");
        let next="首条候选 "+num(part.seconds,lo,hi,true)+" 秒", pickup=null, vetted=false;
        for (const [i,t] of items.entries()) {
            const ref=word(t,"id");
            unique(marked,ref,"条次");
            if ("task" in t) unique(receipts,word(t,"task"),"原任务");
            requireField(!i || pickup,ref+" 缺前条审片与具体缺口，不能排补拍");
            const state=word(t,"state");
            if (state!=="reviewed") {
                const stop={submitted:"只查原任务，不重投",unknown:"先找回原任务，禁止重投",failed:"先查失败原因，不重试",received:"先审原片"};
                requireField(Object.hasOwn(stop,state) && i===items.length-1 && !("pickup" in t),ref+" 状态或后续条次异常");
                if (state==="submitted") word(t,"task");
                next=stop[state];vetted=false;
                break;
            }
            const length=num(t.length,0.001), windows=list(t.keep,"keep",true);
            requireField(!("discard" in t) || typeof t.discard==="boolean" && !(windows.length && t.discard),ref+" 弃用与可剪窗冲突");
            let end=0;
            for (const win of windows) {
                const [a,b]=span(win,length);
                requireField(a>=end,ref+" 可剪窗重叠或乱序");
                end=b; kept+=b-a;
            }
            pickup=t.pickup;
            if (pickup!=null) {
                object(pickup,"pickup");
                span(pickup.at,length);
                const reason=word(pickup,"why"), keep=word(pickup,"preserve"), change=word(pickup,"change");
                const duration=num(pickup.seconds,lo,hi,true);
                next=i+1===cap ? "已达上限，先用已有素材重剪" :
                    "复核替代镜后仅补一条候选 · "+duration+" 秒\n缺口："+reason+"；保护："+keep+"；只改："+change;
                vetted=false;
            } else {
                requireField(windows.length || t.discard,ref+" 需可剪窗、弃用标记或明确补拍理由");
                next=windows.length?"保留可用窗，不补拍":"弃用，复核覆盖";
                vetted=!!windows.length;
            }
        }
        const blocked=wait.filter(k=>!usable.has(k));
        if (blocked.length) next+=" · 等 "+blocked.join("、")+" 审定，禁止抢拍";
        else if (vetted) usable.add(id);
        rows.push(id+" · "+items.length+"/"+cap+" · "+next+" ｜ "+goal);
    }
    if (kept+1e-6<seconds) notes.push("可剪源窗合计至多 "+Number(kept.toFixed(4))+" 秒，至少缺 "+Number((seconds-kept).toFixed(4))+" 秒；先审在途素材和替代镜。");
    return {kind:"拍摄与补拍",seconds,notes,rows};
}

function conform(doc) {
    const frames=num(doc.frames,1,Number.MAX_SAFE_INTEGER,true), fps=num(doc.fps,1,1000,true);
    const sources=object(doc.sources,"sources"), seen=new Set(), spans=[];
    let cursor=0;
    for (const row of list(doc.cuts,"cuts")) {
        const key=word(row,"key"), source=word(row,"source");
        unique(seen,key,"剪辑段");
        requireField(Object.hasOwn(sources,source),key+" 未定义素材");
        const [a,b]=span([row.src,row.end],num(sources[source],1,Number.MAX_SAFE_INTEGER,true),true);
        const [d,u]=span([row.dst,row.out],frames,true);
        requireField(d===cursor && b-a===u-d,key+" 断档、重叠或变速，不是等速直切");
        spans.push({at:[d,u],source,offset:a-d});
        cursor=u;
    }
    requireField(cursor===frames,"未覆盖锁画全长");
    const rows=[];
    for (const p of list(doc.protect ?? [],"protect",true)) {
        const name=word(p,"name"), win=span(p.at,frames,true), offset=num(p.src,0,Number.MAX_SAFE_INTEGER,true)-win[0];
        const source=word(p,"source");
        requireField(spans.every(x=>!cross(x.at,win) || x.source===source && x.offset===offset),
            name+" 的保护区跨源或源帧错位");
        rows.push(name+" · "+win.join("–")+" 帧 · "+source);
    }
    return {kind:"锁画帧表",seconds:frames/fps,notes:["只核对等速直切标注；请另看原片内部切点、色彩与穿帮。"],
        rows:[frames+" 帧 / "+fps+" fps · "+spans.length+" 个剪辑区间（非镜数）", ...rows]};
}

function clock(t) {
    const ms=Math.round(t*1000), two=v=>String(v).padStart(2,"0");
    return [Math.floor(ms/3600000), Math.floor(ms/60000)%60, Math.floor(ms/1000)%60].map(two).join(":")+
        ","+String(ms%1000).padStart(3,"0");
}
function voice(doc) {
    const seconds=num(doc.seconds,0.001), cast=new Set(), refs=new Set(), subtitles=[];
    const text=(d,k)=>{
        const s=word(d,k);
        requireField(!/[\r\n“”"]|-->/.test(s),k+" 不能嵌套引号、换行或字幕箭头");
        return s;
    };
    const rows=[text(doc,"direction"),"只说引号中的原句。不朗读时码或说明，不替旁人开口。"],notes=[];
    if (seconds<4 || seconds>360) notes.push("超出随包整片配音参考窗口（4–360 秒）；先复核时长，不自动切条。");
    for (const person of list(doc.roles,"roles")) {
        const id=text(person,"name");
        unique(cast,id,"角色");
        let ref="";
        if ("file" in person) {
            requireField(["consented","own","generated"].includes(person.rights),id+" 未标声音授权");
            unique(refs,word(person,"file"),"角色声音参考");
            requireField(refs.size<=6,"超过 6 条角色参考");
            ref=" · 参考音频 "+refs.size;
        }
        rows.push(id+ref+"："+text(person,"voice"));
    }
    const quiet=list(doc.no_speech ?? [],"no_speech",true).map(p=>span(p,seconds));
    for (const item of quiet) rows.push(item.join("–")+"s · 禁人声");
    let prev=0,end=0;
    for (const cue of list(doc.cues,"cues")) {
        const a=num(cue.at);
        requireField(a>=prev && a<seconds,"cue 乱序或超出片长"); prev=a;
        if ("fx" in cue) {
            requireField(!["say","who","end","how"].some(k=>k in cue),"台词与声音分行写");
            rows.push(a+"s · "+text(cue,"fx"));
            continue;
        }
        const who=text(cue,"who"), say=text(cue,"say"), win=span([a,cue.end],seconds);
        requireField(cast.has(who),"台词角色未定义："+who);
        requireField(a>=end && Math.round(a*1000)<Math.round(cue.end*1000) && !quiet.some(x=>cross(x,win)),
            who+" 的对白与前句、禁人声窗冲突，或不足 1 毫秒");
        end=cue.end;
        rows.push(win.join("–")+"s · "+who+" · "+(cue.how ? text(cue,"how") : "")+"：“"+say+"”");
        subtitles.push((subtitles.length+1)+"\n"+clock(a)+" --> "+clock(end)+"\n"+say);
    }
    requireField(subtitles.length>0,"缺少完整台词，纯音乐或音效不套用整片配音台本");
    requireField(rows.join("\n").length<=5000,"台本超过随包工具的 5000 字符参考上限，请精简说明");
    if (doc.listened!==true) notes.push("尚未声明完成听校，不提供 SRT。请对照锁画逐句核实。");
    return {kind:"整片配音台本",seconds,rows,notes,srt:doc.listened===true && subtitles.length?subtitles.join("\n\n")+"\n":null};
}

function mix(doc) {
    const seconds=num(doc.seconds,0.01,360), sources=object(doc.sources,"sources");
    num(doc.master_db ?? 0,-120,18);
    const blocked=list(doc.no_speech ?? [],"no_speech",true).map(p=>span(p,seconds));
    const rows=[];
    for (const item of list(doc.clips,"clips")) {
        const source=word(item,"source"), track=word(item,"track"),win=span(item.at,seconds);
        requireField(Object.hasOwn(sources,source) && ["dialogue","space","fx","music"].includes(track),"未知音源或声轨");
        word(sources,source);
        num(item.in); num(item.db ?? 0,-120,18);
        const fade=item.fade ?? [0.005,0.005];
        requireField(Array.isArray(fade) && fade.length===2 && num(fade[0])+num(fade[1])<=win[1]-win[0]+1e-9,
            "淡入淡出长于选区");
        if (track==="dialogue") {
            requireField(!blocked.some(x=>cross(x,win)),source+" · 双重人声或撞入禁人声窗");
            blocked.push(win);
        } else {
            requireField(item.speech_free===true,source+" · 非对白轨请先实听确认无人声（speech_free）");
        }
        rows.push(track+" · "+win.join("–")+"s · "+source+" · "+word(item,"why"));
    }
    return {kind:"混录表",seconds,rows,notes:["未验证文件、实听、峰值或声道；需另核源窗和终混。"]};
}

// Accept only an explicit document pasted/opened here, never one from a graph link.
export function reviewFilmDoc(doc,target) {
    object(doc,"整片清单");
    const modes=[["segments", takes],["cuts",conform],["cues",voice],["clips",mix]]
        .filter(([field])=>Object.hasOwn(doc,field));
    requireField(modes.length===1,"请单独提供拍摄表、锁画表、配音台本或混录表。");
    const result=modes[0][1](doc);
    if (target && Math.abs(target-result.seconds)>=.002)
        result.notes.push("清单为 "+result.seconds+" 秒，上次整片为 "+target+" 秒。请确认版本和锁画时长。");
    return result;
}

// Reopen an exported storyboard for reading only. Never trust it as a graph,
// a provider config, a recovery slot, a path or an instruction to queue work.
export function openStory(data) {
    const fail=msg=>{throw Error("整片方案："+msg);};
    const doc=object(data,"整片方案"), film=object(doc.film,"film");
    const seconds=num(doc.total_seconds,1,3600), parts=list(doc.segments,"segments");
    if (doc.version!==1 || parts.length>100) fail("格式或段数不符");
    num(doc.active_part,1,parts.length,true);
    word(film,"title");
    const sheet=object(film.turnsheet,"turnsheet");
    if (sheet.duration!==seconds || film.shooting?.target!==seconds) fail("整片时长不一致");
    word(sheet,"question"); word(sheet,"answer");
    const events=list(sheet.events,"events");
    if (events.length>600) fail("事件过多");
    const ids=new Set();
    let end=0;
    for (const e of events) {
        const [a,b]=span([e.start,e.end],seconds);
        if (a!==end) fail("事件不连续");
        end=b;
        unique(ids,word(e,"id"),"事件编号"); word(e,"action"); word(e,"result");
        for (const k of ["after","plant","pay"]) {
            if (!list(e[k] ?? [],k,true).every(v=>typeof v==="string")) fail("事件标注格式不符");
        }
    }
    if (end!==seconds) fail("事件未覆盖全片");
    takes(film.shooting);
    if (film.shooting.segments.length!==parts.length) fail("拍摄段数不符");
    const close=(a,b)=>Math.abs(a-b)<1e-6;
    end=0;
    for (const [i,part] of parts.entries()) {
        const id="P"+String(i+1).padStart(2,"0");
        const story=object(part.story,id), settings=object(part.settings,"settings");
        word(part,"prompt");
        const [a,b]=span(story.at,seconds);
        const length=num(settings.delivery_seconds,1,45);
        span(settings.keep_window,num(settings.duration,1,45,true));
        if (a!==end || id!==story.id || id!==film.shooting.segments[i].id ||
            !close(b-a,length) || part.part!==i+1 || settings.offset!==a) fail("分段编号、时长或起点不符");
        const shots=list(part.shots,"shots");
        if (shots.length>120 || settings.shot_count!==shots.length) fail("镜数不符");
        let local=0;
        for (const [j,shot] of shots.entries()) {
            word(shot,"action");
            const [x,y]=span(shot.delivery,length), [left,right]=span(shot.full_delivery,seconds);
            if (shot.number!==j+1 || x!==local || !close(left,a+x) || !close(right,a+y)) fail("分镜时码不符");
            local=y;
        }
        if (!close(local,length)) fail("分镜未覆盖本段");
        end=b;
    }
    if (end!==seconds) fail("分段未覆盖全片");
    for (const cue of list(film.post?.dialogue_windows,"dialogue_windows",true)) {
        num(cue.part,1,parts.length,true); num(cue.shot,1,parts[cue.part-1].shots.length,true);
        span(cue.window,seconds); word(cue,"say");
    }
    return doc;
}
