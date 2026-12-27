import test from "node:test";
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {MODES} from "../../web/js/h3_image_ui.mjs";
import {
    ID, NAMES, STATE, init, page, pictureRows, project, readMap, refresh, restore, serialize, summary, widget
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
