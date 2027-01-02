import test from "node:test";
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {MODES} from "../../web/js/h3_image_ui.mjs";
import {
    ID, NAMES, STATE, briefHints, connected, inputLink, init, page, pictureRows, project, readMap, refresh, restore, reviewDirector, reviewMedia, reviewRows, serialize, summary, widget
} from "../../web/js/kling45_ui.mjs";

const NUMBER = new Set("shot_count duration_seconds total_chars prompt_count active_part trim_start bpm beat_offset local_context_size local_max_tokens local_video_sample_fps seed".split(" "));
const BOOLEAN = new Set("analysis_only_images include_next_beat measure_audio allow_multiple_calls allow_cloud_media".split(" "));
const defaults = {task_type:"auto",target_channel:"comfy",split_mode:"single",output_language:"中文",api_mode:MODES[3],
    local_model:"local.gguf",local_mmproj:"Auto",ratio:"adaptive",trim_start:-1,keep:"auto",active_part:1,
    recovery_action:"normal",media_policy:"visual",director_profile:"auto"};
function fixture() {
    const make = name=>({name,value:defaults[name]??(NUMBER.has(name)?0:BOOLEAN.has(name)?false:""),type:"text",options:{}});
    const inputs=["first_frame","last_frame","reference_images.image1","api_key","color_style_config","performance_director_config","provider_config"].map(name=>({name,link:null,type:"TEST"}));
    const graph={links:{},getNodeById(id){return this._nodes.find(n=>n.id===id)},_nodes:[]};
    const n={id:9,type:ID,inputs,graph,widgets:NAMES.map(make),size:[510,630],
        removeInput(i){assert.equal(this.inputs[i].link,null);this.inputs.splice(i,1)},
        addInput(name,type,props){this.inputs.push({name,type,...props,link:null})},
        computeSize(){return [500,400]},setSize(v){this.size=v},showAdvanced:false};
    n.widgets.splice(7,0,{name:"Inspect",type:"button",value:99,serialize:false,k45status:true});
    n.widgets.push({name:"Advanced",type:"button",value:"",serialize:false,k45advanced:true});
    graph._nodes.push(n);
    init(n);
    refresh(n);
    return n;
}
const set = (n,k,v)=>{widget(n,k).value=v;refresh(n)};
const visible = (n,k)=>!widget(n,k).hidden;
const names = n=>n.inputs.map(p=>p.name);

test("Kling: Inspect translates actionable per-shot findings without projecting raw output",()=>{
    const f = {part:1,shot:4,check:["camera_motion_review","unrequested_voiceover","foreign text"]};
    const lines = reviewRows(Array(10).fill(f));
    assert.equal(lines.length,9);
    assert.match(lines[0],/镜头 4.*固定机位.*旁白/);
    assert.doesNotMatch(lines[0],/foreign/);
    assert.match(lines.at(-1),/2 处/);
    assert.deepEqual(reviewRows(null),[]);
});

test("Kling: preflight respects the effective timeline, including explicit mm:ss cuts and stale fields",()=>{
    const n=fixture();
    set(n,"prompt","0–3秒：猫蹲下。\n3–8秒：猫起身。");
    set(n,"cut_times","0,00:02.5,00:04,8");
    assert.equal(summary(n).shots_per_prompt,3);
    assert(summary(n).warnings.some(w=>w.includes("时间码")));
    assert(visible(n,"cut_times"));
    set(n,"shot_count",3);
    for(const cuts of ["00:00,00:06,00:05","0,8,8","0,1,9","0,0:65","2s", "abc",";"]) {
        set(n,"cut_times",cuts);
        assert(summary(n).warnings.some(w=>w.includes("切点无效")),cuts);
    }
    set(n,"cut_times","2秒，5s");
    assert(!summary(n).warnings.some(w=>w.includes("切点无效")));
    set(n,"task_type","revise");
    assert(summary(n).warnings.some(w=>w.includes("清空切点")));
    set(n,"api_mode","T8 Offline");
    assert(summary(n).warnings.some(w=>w.includes("仅排版")));
    set(n,"cut_times","");
    assert(!visible(n,"cut_times"));
    assert.equal(widget(n,"shot_count").value,3);
});

test("Kling: distinguish predicted video/audio inputs from actual sample coverage and silent audio",()=>{
    const n=fixture();
    assert.deepEqual(summary(n).media_inputs,[]);
    n.inputs.push({name:"reference_video",link:23},{name:"reference_audio",link:24});
    set(n,"local_video_sample_fps",2);
    set(n,"measure_audio",true);
    const view=()=>summary(n).media_inputs.join("\n");
    assert.match(view(),/参考视频.*抽帧.*2 fps/);
    assert.match(view(),/参考音频.*本地.*不发送原音频/);
    set(n,"media_policy","description_only");
    assert.match(view(),/视频.*不读画面/);
    set(n,"media_policy","original_video");
    assert.match(view(),/原片.*可能含声/);
    n.inputs.push({name:"media_policy",link:25});
    assert.match(view(),/视频.*运行时确定/);
    assert.doesNotMatch(view(),/可能含声|2 fps/);
    n.inputs.find(x=>x.name==="reference_video").link=null;
    set(n,"task_type","analyze");
    set(n,"measure_audio",false);
    assert.match(view(),/测量已关闭/);
    assert(summary(n).warnings.some(x=>x.includes("音频测量")));
    assert.doesNotMatch(view(),/参考视频/);
    const data={video_samples:{samples:[0,0.5,1,1.5,2,2.5],duration:3,largest_gap:.5,possible_cut_intervals:[[.5,1],[1.5,2]]},
        sound:{measured:{onset_count:0},bpm:0},media_evidence:{reference_audio:"local_energy_only"}};
    const result=reviewMedia(data).join("\n");
    assert.match(result,/抽帧 6 帧.*最大间隔 0.5 秒.*2 个候选区间/);
    assert.match(result,/音频.*0.*未估出/);
    assert.doesNotMatch(result,/0 BPM/);
    assert.deepEqual(reviewMedia(null),[]);
    assert.deepEqual(reviewMedia({video_samples:{samples:"private"},sound:{measured:true}}),[]);
    assert.deepEqual(reviewMedia({media_evidence:{reference_video:"original_video_with_possible_audio"}}),
        ["视频：原片已提供给写词渠道，可能含声。"]);
});
test("Kling: switching a connected video to original never breaks Inspect or loses consent controls",()=>{
    for(const writer of [...MODES,"T8 Offline"]) {
        const n=fixture();
        n.inputs.push({name:"reference_video",link:23});
        set(n,"task_type","reconstruct");
        set(n,"api_mode",writer);
        for(const mode of ["original_video","description_only","visual","original_video"]) {
            set(n,"media_policy",mode);
            const plan=summary(n);
            const unsupported=[MODES[2],MODES[3],MODES[4]].includes(writer);
            assert.equal(plan.warnings.some(x=>x.includes("不接收原片")),mode==="original_video" && unsupported);
            assert.equal(visible(n,"allow_cloud_media"),![MODES[3],"T8 Offline"].includes(writer) && mode!=="description_only");
            if (mode==="description_only" && writer!=="T8 Offline")
                assert(visible(n,"reference_context"));
            assert.equal(n.inputs.find(x=>x.name==="reference_video").link,23);
            assert.equal(widget(n,"allow_cloud_media").value,false);
        }
    }
});

test("Kling: wiring panel maps sparse socket roles without serializing or reading images",()=>{
    const n=fixture();
    set(n,"target_channel","api");
    n.inputs.push({name:"reference_images.image4",link:22});
    const port=n.inputs.find(p=>p.name.endsWith("image1"));
    port.link=21;
    set(n,"image_roles","image4:玻璃门\nimage1:服装");
    const view=()=>pictureRows(n).map(r=>[r.slot,r.role,r.signal]);
    assert.deepEqual(view(),[["image1","服装","@image_1"],["image4","玻璃门","@image_2"]]);
    set(n,"target_channel","zzai");
    port.link=null;
    assert.match(view()[0][1],/Check role keys/);
    for (const raw of ['{"image4":"A","image4":"B"}',"image01:a","图10:b","@image_1:c","图0:d"]) {
        set(n,"image_roles",raw);
        assert.match(view()[0][1],/Check role keys/);
    }
    set(n,"image_roles",'{"image4":"玻璃门"}');
    assert.deepEqual(view(),[["image4","玻璃门","图1"]]);
    set(n,"output_language","English");
    assert.equal(view()[0][2],"Image 1");
    set(n,"analysis_only_images",true);
    assert.match(view()[0][2],/Analysis/);
    n.inputs.push({name:"image_roles",link:19});
    assert.match(view()[0][1],/Linked roles/);
    const data={};serialize(n,data);
    assert.doesNotMatch(JSON.stringify(data),/Linked roles|Cached previews|@image_2/);
    n.inputs.find(p=>p.name==="last_frame").link=8;
    set(n,"task_type","analyze");
    assert.equal(pictureRows(n).length,2);
    assert(!summary(n).notes.some(x=>x.includes("first frame")));
    assert(view().every(r=>r[2].includes("Analysis")));
});

test("Kling: auto-renumber or duplicate source is visible, never rewrites the role field",()=>{
    const n=fixture(), p=n.inputs.find(p=>p.name.endsWith("image1"));
    set(n,"target_channel","api");
    p.link=41;
    n.inputs.push({name:"reference_images.image2",link:42});
    n.graph.links[41]={origin_id:10,origin_slot:0};
    n.graph.links[42]={origin_id:11,origin_slot:0};
    set(n,"image_roles","image1:红色");
    assert(!summary(n).notes.length);
    n.inputs.pop();
    p.link=42;
    assert(summary(n).notes.some(x=>x.includes("reassigned")));
    assert.equal(widget(n,"image_roles").value,"image1:红色");
    set(n,"image_roles","image1:蓝色");
    assert(!summary(n).notes.length);
    n.inputs.push({name:"reference_images.image2",link:43});
    n.graph.links[43]={origin_id:11,origin_slot:0};
    assert(summary(n).notes.some(x=>x.includes("Repeated reference")));
});

test("Kling: V3 order includes 56 values, no API key, sections, recovery request or buttons",async()=>{
    assert.equal(NAMES.length,56);
    const loc=JSON.parse(await readFile(new URL("../../locales/en/nodeDefs.json",import.meta.url),"utf8"));
    const pins=new Set("first_frame last_frame reference_images reference_video reference_audio provider_config api_key performance_director_config character_performance_bible storyboard_director_config combat_camera_config color_style_config creator_style_config speech_reference".split(" "));
    assert.deepEqual(Object.keys(loc[ID].inputs).filter(key=>!pins.has(key)),NAMES);
    const n=fixture();
    const marker="保持 {literal} https://example.test/view?a=1&b=2";
    set(n,"prompt",marker);set(n,"recovery_action","restore_last");
    set(n,"system_prompt","Bearer "+"z".repeat(20));
    set(n,"openai_base_url","https://person:demo@example.test/v1");
    set(n,"reference_context","https://example.test/p?X-Amz-Signature=demo");
    set(n,"original_prompt","D:\\private\\demo");
    n.widgets.push({name:"api_key",value:"never-store"});
    const data={};
    serialize(n,data);
    const m=data.properties[STATE];
    assert.equal(m.prompt,marker);
    assert.equal(m.recovery_action,"normal");
    assert.equal(m.system_prompt+m.openai_base_url+m.reference_context+m.original_prompt,"");
    assert.doesNotMatch(JSON.stringify(data),/never-store|restore_last|Advanced|Inspect/);
    assert.deepEqual(data.widgets_values,NAMES.map(k=>m[k]));
    assert.deepEqual(data.widgets_values_named,m);
    const projected=project(n,data,readMap(n,data)).widgets_values;
    assert.equal(projected[n.widgets.findIndex(w=>w.name==="task_type")],"auto");
    assert.equal(projected.at(-1),"");
});

test("Kling: repeated configure, converted inputs, missing linked widgets and transient buttons",()=>{
    const first=fixture();
    Object.entries({prompt:"one",target_channel:"zzai",duration_seconds:7.7,shot_count:6,total_chars:680,
        system_prompt:"only",original_prompt:"note",seed:701,trim_start:.12}).forEach(([k,v])=>set(first,k,v));
    const saved={};serialize(first,saved);
    for (const omissions of [["prompt"],["system_prompt","original_prompt"],["prompt","system_prompt","shot_count"]]){
        const data={widgets_values:saved.widgets_values.filter((_,i)=>!omissions.includes(NAMES[i])),
            inputs:omissions.map((name,i)=>({name,widget:{name},link:i+5}))};
        const n=fixture();
        const mapped=readMap(n,data);
        for (const key of NAMES.filter(k=>!omissions.includes(k))) assert.equal(mapped[key],saved.widgets_values_named[key],key);
    }
    for(const controls of [["button"],["adv","section"],["adv","run","inspect","section"]]){
        const values=saved.widgets_values.slice();
        values.splice(NAMES.indexOf("image_roles"),0,...controls);
        values.push("copy","restore","parts");
        const actual=readMap(first,{widgets_values:values});
        assert.deepEqual(actual,saved.widgets_values_named);
    }
    const next=fixture();
    next.widgets.reverse();
    const raw={...saved,widgets_values:["bad"]};
    for(let i=0;i<2;i++){
        restore(next,readMap(next,raw));serialize(next,raw);
        assert.deepEqual(raw.widgets_values,saved.widgets_values);
    }
    const portable=readMap(next,{widgets_values:[],widgets_values_named:{task_type:"text",local_model:"",shot_count:"many"}});
    assert.equal(portable.local_model,"local.gguf");
    assert.equal(portable.shot_count,0);
});

test("Kling: fold only idle ports; retain live style and endpoint, keep autogrow owned by Comfy",()=>{
    const n=fixture();
    assert(!names(n).includes("api_key"));
    assert(!names(n).includes("color_style_config"));
    page(n,0,true);
    const style=n.inputs.find(x=>x.name==="color_style_config");
    const last=n.inputs.find(x=>x.name==="last_frame");
    style.link=33;last.link=34;
    page(n,0,false);
    set(n,"task_type","text");
    assert(!names(n).includes("first_frame"));
    assert(n.inputs.includes(style)&&n.inputs.includes(last));
    assert(names(n).includes("reference_images.image1"));
    style.link=null;last.link=null;refresh(n);
    assert(!names(n).includes("color_style_config"));
    set(n,"task_type","first_last");
    assert(names(n).includes("first_frame")&&names(n).includes("last_frame"));
    for(let i=0;i<8;i++)page(n,i%5,!!(i%2));
    assert.equal(names(n).length,new Set(names(n)).size);
});

test("Kling: direct and shared provider switches, GGUF and budget controls",()=>{
    const n=fixture();
    assert(visible(n,"local_model")&&visible(n,"local_mmproj"));
    set(n,"api_mode",MODES[2]);
    assert(!visible(n,"local_model")&&visible(n,"openai_base_url")&&names(n).includes("api_key"));
    const shared={id:5,type:"T8LLMProviderConfig",widgets:[{name:"provider",value:"Local Qwen"},{name:"local_model",value:"pack/qwen.gguf"}],inputs:[]};
    n.graph._nodes.push(shared);n.graph.links[7]={origin_id:5};
    n.inputs.find(p=>p.name==="provider_config").link=7;
    refresh(n);
    assert.equal(summary(n).model,"qwen.gguf");
    assert(!visible(n,"local_model")&&!visible(n,"openai_base_url"));
    assert.match(n.widgets.find(w=>w.k45advanced).label,/qwen\.gguf/);
    shared.widgets[1].value="second.gguf";refresh(n);
    assert.match(n.widgets.find(w=>w.k45advanced).label,/second\.gguf/);
    shared.mode=2;refresh(n);
    assert(visible(n,"openai_base_url"));
    set(n,"shot_count",60);
    assert(visible(n,"allow_multiple_calls"));
    set(n,"api_mode",MODES[3]);
    assert(visible(n,"local_model")&&!visible(n,"openai_base_url"));
});

test("Kling: prompts, shots, linked duration, media consent and optional pages are separate",()=>{
    const n=fixture();
    set(n,"duration_seconds",45);set(n,"shot_count",60);
    assert.equal(summary(n).prompts,1);assert.equal(summary(n).shots_per_prompt,60);
    set(n,"duration_seconds",46);
    assert(summary(n).notes.length>0);
    set(n,"split_mode","segments");
    assert(visible(n,"active_part")&&visible(n,"prompt_count"));
    assert.equal(summary(n).prompts,2);
    n.inputs.push({name:"duration_seconds",link:4});
    assert.equal(summary(n).seconds,"auto");
    n.inputs.find(p=>p.name.endsWith("image1")).link=8;
    set(n,"api_mode",MODES[2]);
    assert(visible(n,"image_roles")&&visible(n,"allow_cloud_media"));
    set(n,"media_policy","description_only");
    assert(!visible(n,"allow_cloud_media"));
    set(n,"task_type","revise");assert(visible(n,"edit_range"));
    page(n,1);assert(visible(n,"system_prompt"));
    page(n,1,false);assert(!visible(n,"system_prompt"));
    set(n,"director_profile","mv");assert(visible(n,"bpm"));
});

test("Kling: preview interprets only unquoted, affirmative brief controls",()=>{
    for (const [input,seconds,shots,mv] of [
        ["女人跳KPOP，45秒视频，60个镜头。",45,60,true],
        ["三十秒，八镜，舞者跳K-pop。",30,8,true],
        ["K-pop dance, 45 seconds, 60 shots",45,60,true],
        ["时长（秒）：45，镜头数量：六十，女舞者独舞。",45,60,false],
        ["Duration (s): 12, SHOTS: 4, zoom out.",12,4,false],
        ["12秒，镜头数：4–8，按内容调整。",12,0,false],
        ["她说“总秒数：30，镜头数：8”。不要二十秒。",0,0,false],
        ["她说“45秒、60镜、KPOP”。片长12秒，不要一镜到底，四个镜头。",12,4,false],
        ["A 12-second 4-shot film. Not a music video.",12,4,false],
        ["6个镜头，每个镜头一镜到底，片长24秒。",24,6,false],
        ["1. [00:00–00:03] Cold.\n2. [00:03-00:09] Dawn.",9,2,false],
        ["0-6秒：小猫碰窗户。",6,1,false],
        ["切到她的侧脸两秒，切回玻璃柱。",0,0,false],
        ["8秒，三镜，切到他皱眉1.5秒，再切回刻度。",8,3,false],
        ["Cut to her face for 2 seconds, then cut back to the clock.",0,0,false],
        ["保持2秒后离开。不要卡点，不拍MV。",0,0,false]
    ]) {
        const h=briefHints(input);
        assert.deepEqual([h.seconds,h.shots,h.mv],[seconds,shots,mv],input);
    }
    assert.deepEqual(briefHints(null),{});
    assert.deepEqual(briefHints("她说“30秒，12镜头"),{});
});

test("Kling: automatic controls follow the typed brief, never overwrite the workflow",()=>{
    const n=fixture();
    set(n,"api_mode",MODES[2]);
    const review=n.widgets.find(w=>w.k45status);
    assert(!visible(n,"allow_multiple_calls"));
    set(n,"prompt","女人跳KPOP，45秒视频，60个镜头");
    assert(visible(n,"allow_multiple_calls") && visible(n,"bpm"));
    assert.match(review.label,/45 s.*60 镜.*MV/);
    assert(summary(n).warnings.some(x=>x.includes("24")));
    assert.equal(widget(n,"duration_seconds").value,0);
    assert.equal(widget(n,"shot_count").value,0);
    set(n,"duration_seconds",18);set(n,"shot_count",6);
    assert.equal(summary(n).seconds,18);
    assert.match(review.label,/18 s.*6 镜/);
    assert(!visible(n,"allow_multiple_calls"));
    n.setSize([578,810]);
    set(n,"prompt","舞者编舞，继续向前。");
    assert.deepEqual(n.size,[578,810],"typing must not reset the node's height");
    set(n,"api_mode",MODES[3]);
    set(n,"local_model","未找到本地模型 / No GGUF found");
    assert(summary(n).warnings.some(x=>x.includes("LLM")));
    set(n,"local_model","new.gguf");
    assert.equal(summary(n).model,"new.gguf");
    assert(!summary(n).warnings.some(x=>x.includes("LLM")));
    assert(!names(n).includes("api_key"));
    const seen=n.size[1];
    for(let i=0;i<3;i++){
        page(n,0);assert(names(n).includes("color_style_config")&&!names(n).includes("api_key"));
        page(n,3);assert(!names(n).includes("color_style_config"));
        page(n,5);assert(visible(n,"cut_times"));
        page(n,5,false);
    }
    assert.equal(n.size[1],seen);
});

test("Kling: linked preview reads only a T8 literal, reacts to upstream edits and never exports it",()=>{
    const n=fixture();
    set(n,"prompt","old local prompt 44s 33 shots.");
    const src={id:12,type:"T8PromptText",inputs:[],widgets:[{name:"text",value:"secret-sentinel 15秒，6镜"}]};
    n.graph._nodes.push(src);
    n.graph.links[8]={origin_id:12,origin_slot:0};
    n.inputs.push({name:"prompt",link:8});
    refresh(n);
    let s=summary(n);
    assert.deepEqual([s.seconds,s.shots_per_prompt],[15,6]);
    assert.doesNotMatch(JSON.stringify(s),/sentinel/);
    src.widgets[0].value="女人跳KPOP，45秒视频，60个镜头";
    refresh(n);
    assert.match(n.widgets.find(w=>w.k45status).label,/45 s.*60 镜.*MV/);
    assert(visible(n,"bpm"));
    src.type="ThirdPartyWriter";
    set(n,"api_mode",MODES[2]);
    s=summary(n);
    assert.equal(s.seconds,"auto");assert(s.linked_brief_unknown);
    assert(visible(n,"allow_multiple_calls"));
    assert(!visible(n,"bpm"));
    src.type="T8PromptText";
    src.inputs.push({name:"text",link:13});
    assert(summary(n).linked_brief_unknown);
    const snapshot={};serialize(n,snapshot);
    assert.equal(snapshot.widgets_values.length,NAMES.length);
    assert.doesNotMatch(JSON.stringify(snapshot),/KPOP|60个镜头/);
});

test("Kling: preflight flags wrong material mode, unknown direct links and stale edit fields",()=>{
    const n=fixture();
    set(n,"task_type","first_last");
    assert(summary(n).warnings.some(x=>x.includes("接线不符")));
    n.inputs.find(p=>p.name==="first_frame").link=7;
    n.inputs.find(p=>p.name==="last_frame").link=9;
    refresh(n);
    assert(!summary(n).warnings.some(x=>x.includes("接线不符")));
    set(n,"task_type","revise");
    set(n,"original_prompt","0-4秒：猫卧下。\n4-7秒：猫起身。");
    set(n,"edit_excerpt","猫起身。");set(n,"edit_range","4-7");
    assert.equal(summary(n).seconds,7);
    assert.equal(summary(n).shots_per_prompt,2);
    assert(summary(n).warnings.some(x=>x.includes("只能填一种")));
    set(n,"edit_range","");
    assert(!summary(n).warnings.some(x=>x.includes("只能填一种")));
});

test("Kling shows the verified chapter in Inspect without inventing an installed version", () => {
    const director = {source:"verified_chapter", pack_version:"1.89.0", used:["X844"], mv:"verified_0.4.0"};
    assert.deepEqual(reviewDirector({director,generation_calls:0}),[]);
    assert.match(reviewDirector({director,generation_calls:1})[0],/已校验本地章节.*v1\.89\.0.*X844.*MV Skill 0\.4\.0/);
    const legacy = {generation_calls:1,director:{...director,pack_version:"1.56.0",notes:["legacy_pack_upgrade_available"]}};
    assert.match(reviewDirector(legacy).join(" "),/1\.56\.0.*旧版/);
    const fallback = {generation_calls:1,director:{requested:["X803"],used:[],selection:"ambiguous_event",
        notes:["private_pack_local_only_builtin_selected","sensitive_data","constructor"]}};
    const text = reviewDirector(fallback).join(" ");
    assert.match(text,/内置规则.*冲突.*本地 GGUF/);
    assert.doesNotMatch(text,/X803|本地包 v|sensitive_data|constructor/);
});

test("Kling: infer affirmative controls and parse delivery cuts at backend precision",()=>{
    for (const text of ["不要做15秒，不要用一镜到底，改成8秒，三个镜头", "８秒，３个镜头。她说“４５秒，６０镜”。",
                        "8秒，0个镜头，改为3个镜头"]) {
        assert.deepEqual(briefHints(text),{seconds:8,shots:3,mv:false});
    }
    assert.equal(briefHints("0 cuts").shots,1);
    assert.deepEqual(briefHints("０–３秒：列车进站。\n３–８秒：站台。"),{seconds:8,shots:2,mv:false,script:true});
    const n=fixture();
    set(n,"prompt","飞鸟。");
    set(n,"duration_seconds",8);
    for(const raw of ["0 秒，2 秒；00:05.5 s，8 秒","２ 秒，００：０５．５ 秒","2 5.5","2 seconds 5.5 秒钟"]) {
        set(n,"cut_times",raw);
        assert.equal(summary(n).shots_per_prompt,3);
        assert(!summary(n).warnings.some(w=>w.includes("切点")));
    }
    for(const raw of ["2,2.0000001","00:60",",,；"]) {
        set(n,"cut_times",raw);
        assert(summary(n).warnings.some(w=>w.includes("切点无效")));
    }
    set(n,"cut_times","");
    set(n,"split_mode","segments");
    set(n,"active_part",2);
    assert.equal(summary(n).active,1);
    assert(!summary(n).notes.some(w=>w.includes("Part out")));
    set(n,"duration_seconds",60);
    assert.equal(summary(n).active,2);
});

test("Kling: canvas status follows audio measurement and upstream cuts without a forced resize",()=>{
    const flag=n=>n.widgets.find(w=>w.k45status).label.startsWith("⚠");
    const m=fixture();
    set(m,"task_type","analyze");
    m.inputs.push({name:"reference_audio",link:77,type:"AUDIO"});
    refresh(m);
    assert(flag(m));
    set(m,"measure_audio",true);
    assert(!flag(m));
    const n=fixture(), text={name:"text",value:"2,5"};
    set(n,"prompt","风停。");
    set(n,"duration_seconds",8);
    set(n,"shot_count",3);
    n.inputs.push({name:"cut_times",link:20,type:"STRING"});
    n.graph.links[20]={origin_id:11,origin_slot:0};
    n.graph._nodes.push({id:11,comfyClass:"T8PromptText",inputs:[],widgets:[text]});
    refresh(n);
    assert(!flag(n));
    n.size=[640,903];
    text.value="4,2";
    refresh(n);
    assert(flag(n));
    text.value="2 秒，5 秒";
    refresh(n);
    assert(!flag(n));
    assert.deepEqual(n.size,[640,903]);
});

test("Kling: unresolved writers and linked model choices cannot claim an offline run or a dormant model",()=>{
    const n=fixture(),p={id:17,type:"T8LLMProviderConfig",inputs:[{name:"provider",link:0}],
        widgets:[{name:"provider",value:"Local Qwen"},{name:"local_model",value:"chosen.gguf"},{name:"local_mmproj",value:"vision.gguf"}]};
    n.graph._nodes.push(p);
    n.graph.links[5]={origin_id:17};
    const pin=n.inputs.find(i=>i.name==="provider_config");
    pin.link=5;
    n.inputs.push({name:"reference_video",link:6});
    set(n,"api_mode","T8 Offline");
    assert.equal(summary(n).network,null);
    assert.match(summary(n).media_inputs[0],/运行时确定/);
    assert.match(summary(n).writer,/执行时确定/);
    p.inputs=[{name:"local_model",link:0},{name:"local_mmproj",link:1}];
    refresh(n);
    assert.equal(summary(n).model,"");assert.equal(summary(n).projector,"");
    assert(!summary(n).warnings.some(x=>x.includes("未找到本地")));
    p.inputs=[];refresh(n);assert.equal(summary(n).model,"chosen.gguf");
    pin.link=null;n.inputs.push({name:"api_mode",link:8});refresh(n);
    assert.equal(summary(n).network,null);assert.match(summary(n).writer,/执行时确定/);
});

test("Kling story: 56-field legacy map, per-part counts and local preview without graph execution",()=>{
    const n=fixture();
    set(n,"split_mode","story");
    set(n,"prompt","一分半，分成三段，每段4个镜头。她说“只剩两秒”。");
    const s=summary(n);
    assert(s.film && s.planner);
    assert.deepEqual([s.seconds,s.prompts,s.shots_per_prompt],[90,3,4]);
    assert(visible(n,"prompt_count") && visible(n,"active_part"));
    assert(widget(n,"cut_times").label.includes("全片分段点"));
    assert(n.widgets.find(w=>w.k45status).label.includes("整片工作台"));
    set(n,"prompt","2 minutes 12 seconds, 4 parts, 3 shots per part.");
    assert.deepEqual([summary(n).seconds,summary(n).prompts,summary(n).shots_per_prompt],[132,4,3]);
    set(n,"prompt","三分之二的桥面在逆光里，等一分钟后，车子停下。");
    assert.equal(summary(n).seconds,90);
    set(n,"cut_times","23,65");
    assert.equal(summary(n).prompts,3);
    assert(!summary(n).warnings.some(x=>x.includes("分段点")));
    const obj={properties:{}};
    serialize(n,obj);
    assert.equal(obj.widgets_values.length,56);
    const next=fixture();
    restore(next,readMap(next,obj));refresh(next,true);
    assert.equal(summary(next).seconds,90);
    assert.equal(widget(next,"cut_times").value,"23,65");
    assert.equal(widget(next,"split_mode").value,"story");
    set(next,"split_mode","single");
    assert(!summary(next).film);
    assert(!visible(next,"active_part"));
    assert(!widget(next,"cut_times").label.includes("分段点"));
});

test("Kling story: exact timeline, declared breaks, invalid event boundary and no planner cost on authored text",()=>{
    const n=fixture();
    set(n,"split_mode","story"); set(n,"active_part",2);
    set(n,"prompt","0–9秒：A\n9–25秒：B\n25–40秒：C\n40–58秒：D\n58–70秒：E");
    let data=summary(n);
    assert.equal(data.story_source,"timeline");
    assert.deepEqual([data.seconds,data.prompts,data.shots_per_prompt],[70,2,2]);
    assert(!data.planner);
    set(n,"shot_count",2);
    assert(summary(n).warnings.some(t=>/无法完整分段|时间稿/.test(t)));
    set(n,"shot_count",0);set(n,"cut_times","35");
    assert(summary(n).warnings.some(t=>t.includes("分段点")));
    set(n,"cut_times","");
    const doc={duration:70,events:[{start:0,end:25},{start:25,end:40},{start:40,end:70}],
        part_breaks:[25,40],source_format:"timed_shots"};
    set(n,"prompt",JSON.stringify(doc));
    data=summary(n);
    assert.deepEqual([data.story_source,data.seconds,data.prompts,data.shots_per_prompt],["events",70,3,1]);
    set(n,"prompt","第1段：车子进站。\n第2段：车门打开。");set(n,"duration_seconds",60);
    assert(!summary(n).planner);
    assert.equal(summary(n).prompts,2);
    set(n,"api_mode","T8 Offline");set(n,"prompt","一段梗概。");
    assert(summary(n).warnings.some(t=>t.includes("每镜一行")));
});

test("Kling story: unknown wires are never replaced by cached values; network consent before even a one-part plan",()=>{
    const n=fixture();
    set(n,"split_mode","story");set(n,"duration_seconds",30);set(n,"prompt","小车在风中向前滑行。");
    set(n,"api_mode",MODES.find(x=>x.includes("OpenAI")));
    assert(summary(n).warnings.some(x=>x.includes("多次写词")));
    n.inputs.push({name:"prompt",type:"STRING",link:665},{name:"prompt_count",type:"INT",link:778});
    refresh(n,true);
    assert(summary(n).linked_brief_unknown);
    assert.equal(summary(n).story_source,"unknown");
    assert.equal(summary(n).prompts,"auto");
    assert.equal(n.inputs.find(p=>p.name==="prompt_count").link,778);
});

test("Kling uses live LiteGraph links, including slot and link zero, but keeps the Classic fallback",()=>{
    const link={id:0,origin_id:5,origin_slot:0};
    const node={graph:{},inputs:[{get link(){throw Error("deprecated input reader");}}],
        getInputLink(i){return i===0?link:null;},isInputConnected(i){return i===0;}};
    assert.equal(connected(node,0),true);
    assert.equal(inputLink(node,0),link);
    assert.equal(inputLink(node,-1),null);
    assert.equal(connected(node,1),false);
    const old={graph:{links:new Map([[0,link]])},inputs:[{link:0},{link:null}]};
    assert.equal(connected(old,0),true);
    assert.equal(inputLink(old,0),link);
    assert.equal(connected(old,1),false);
    assert.equal(inputLink(old,1),null);
});
