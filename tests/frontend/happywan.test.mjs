import assert from "node:assert/strict";
import {test} from "node:test";
import {readFile} from "node:fs/promises";
const source=(await readFile(new URL("../../web/js/happywan_ui.js",import.meta.url),"utf8")).replace(/^import .*?;$/gm,"");
function harness(queueStatus={queue_running:[],queue_pending:[]}){
    const queued=[];const g={_nodes:[],links:{},getNodeById(id){return this._nodes.find(n=>n.id===id);}};
    const app={graph:g,registerExtension(){},queuePrompt(...p){queued.push(p);}};
    const api={fetchApi:async()=>({ok:true,json:async()=>queueStatus})};
    const {safeMap,named,queueText,preflight}=new Function("app","api",source+"\nreturn {safeMap,named,queueText,preflight};")(app,api);
    return {g,app,safeMap,named,queueText,preflight,queued};
}
test("HappyWan saves by field name; keys, active recovery and transient buttons are never persisted",()=>{
    const {named,safeMap}=harness();
    const node={widgets:[{name:"duration_seconds",value:5},{name:"task_type",value:"text",options:{values:["text","edit"]}},
        {name:"api_key",value:"private"},{name:"recovery_action",value:"restore_last"},
        {type:"button",name:"Inspect",value:"",serialize:false}]};
    assert.deepEqual(named(node),{duration_seconds:5,task_type:"text",api_key:"",recovery_action:"normal"});
    const map=safeMap(node,{properties:{t8_happywan_widgets_v1:{task_type:"bad",duration_seconds:"5"}},
        widgets_values_named:{task_type:"edit",duration_seconds:15}});
    assert.equal(map.task_type,"edit");assert.equal(map.duration_seconds,15);assert.equal(map.api_key,"");
});
test("partial queue includes exactly the directly connected native text output nodes",async()=>{
    const {g,queueText,queued}=harness(), n={graph:g,type:"HappyWanPromptEnhancerT8",id:1,inputs:[],outputs:[{links:[4,5]},{links:[6]}]};
    const sink=(id,type)=>({id,type,mode:0,inputs:[{name:"text"}]});
    g._nodes=[n,sink(2,"T8ShowText"),sink(3,"HappyWanVideoEditApi"),sink(4,"T8ShowText")];
    g.links={4:{target_id:3,target_slot:0},5:{target_id:2,target_slot:0},6:{target_id:4,target_slot:0}};
    await queueText(n);assert.deepEqual(queued,[[0,1,["2","4"]]]);
});
test("export and import exclude local Skill paths and credential-bearing base URLs, not ordinary provider addresses",()=>{
    const {named,safeMap}=harness();
    for(const url of ["https://alice:pw@example.org/v1","https://example.org/v1?signature=abc","https://example.org/#access_token=abc","file:///private/key","https://example.org/v1"]){
        const expected=url==="https://example.org/v1"?url:"";
        const n={widgets:[{name:"local_skill_path",value:"private/SKILL.md"},{name:"official_skill_path",value:"private/path"},
            {name:"openai_base_url",value:url},{name:"recovery_slot",value:"slot-for-this-owner"}]};
        const state={local_skill_path:"",official_skill_path:"",openai_base_url:expected,recovery_slot:"slot-for-this-owner"};
        assert.deepEqual(named(n),state);
        assert.deepEqual(safeMap(n,{widgets_values_named:Object.fromEntries(n.widgets.map(w=>[w.name,w.value]))}),state);
        assert.equal(n.widgets[0].value,"private/SKILL.md","the live node remains usable until reloaded");
    }
});
test("partial queue refuses external generation ancestors and ambiguous graphs",async()=>{
    const {g,queueText,queued}=harness();
    g._nodes=[{id:2,type:"HappyWanReferenceToVideoApi",inputs:[]}];g.links={6:{origin_id:2}};
    const n={id:1,graph:g,inputs:[{link:6}]};await assert.rejects(queueText(n),/上游/);
    await assert.rejects(queueText({...n,graph:{}}),/主画布/);assert.deepEqual(queued,[]);
});
test("static checks flag concrete invalid routes without judging unresolved links or claiming a successful model run",()=>{
    const {preflight}=harness();
    const check=(fields,pins=[])=>preflight({widgets:Object.entries({active_part:1,duration_seconds:5,...fields}).map(([name,value])=>({name,value})),
        inputs:pins.map(name=>({name,link:1}))});
    assert.match(check({task_type:"extend_forward"}).errors.join(" "),/原视频/);
    assert.match(check({task_type:"edit",prompt:"无需修改。"},["source_video"]).errors.join(" "),/修改内容/);
    assert.match(check({task_type:"first",duration_seconds:1},["first_frame","reference_images.image3"]).errors.join(" "),/混接.*2–3600/);
    assert.deepEqual(check({task_type:"edit",prompt:"只把红色改成黄色，其余不改。",duration_seconds:-1},["source_video"]).errors,[]);
    const deferred=check({task_type:"edit",prompt:"",duration_seconds:1},["prompt","duration_seconds","task_type"]);
    assert.deepEqual(deferred.errors,[]);assert.deepEqual(deferred.runtime_checks,["prompt","duration_seconds","task_type"]);
    assert.equal(deferred.current_duration,null);assert.equal(deferred.current_task,null);
    assert.deepEqual(check({task_type:"edit",prompt:"",duration_seconds:-1},["source_video","prompt"]).errors,[]);
    assert.match(deferred.note,/未运行模型、未检测媒体内容/);
});
test("a second preview click cannot buy the same in-flight task twice",async()=>{
    const {g,queueText,queued}=harness({queue_running:[[0,"first",{a:{class_type:"HappyWanPromptEnhancerT8",inputs:{recovery_slot:"slot-a"}}}]],queue_pending:[]});
    const n={id:1,type:"HappyWanPromptEnhancerT8",graph:g,widgets:[{name:"recovery_slot",value:"slot-a"}],inputs:[],outputs:[{links:[9]}]};
    g._nodes=[n,{id:2,type:"T8ShowText",inputs:[{name:"text"}]}];g.links={9:{target_id:2,target_slot:0}};
    await queueText(n);await assert.rejects(queueText(n),/重复请求/);assert.equal(queued.length,1);
});

test("HappyWan native hidden controls stay controls, without extra socket rows",()=>{
    const {refreshLayout,preflight}=new Function("app","api",source+"\nreturn {refreshLayout,preflight};")({registerExtension(){}},{});
    const values={duration_seconds:12,task_type:"text",prompt_count:3,active_part:2,target_chars:140,shot_count:2,ratio:"adaptive"};
    const n={inputs:[{name:"reference_videos.video1"}],widgets:Object.entries(values).map(([name,value])=>({name,value,type:"number",visibility:{}}))};
    refreshLayout(n,true);
    assert.equal(n.widgets.find(w=>w.name==="ratio").type,"number");
    assert.equal(n.widgets.find(w=>w.name==="ratio").hidden,true);
    for(const name of ["shot_count","target_chars","prompt_count"])assert.equal(n.widgets.find(w=>w.name===name).hidden,false);
    assert.match(n.inputs[0].label,/参考视频/);
    assert.deepEqual(preflight(n).errors,[]);
    n.widgets.find(w=>w.name==="duration_seconds").value=5;
    assert.match(preflight(n).errors.join(),/2–45/);
    n.inputs.push({name:"prompt_count",link:10});
    assert.deepEqual(preflight(n).errors,[]);
    n.t8HappyWanAdvanced=true;refreshLayout(n,true);
    assert.equal(n.widgets.find(w=>w.name==="ratio").hidden,false);
});

test("single-part legacy selector resets to one, not shots; linked and cached parts stay selectable",()=>{
    const {syncPartSelector,history}=new Function("app","api",source+"\nreturn {syncPartSelector,history};")({registerExtension(){}},{});
    const fields={duration_seconds:45,active_part:42,task_type:"reference",shot_count:0};
    const n={inputs:[],widgets:Object.entries(fields).map(([name,value])=>({name,value,options:{max:100}}))};
    const w=name=>n.widgets.find(i=>i.name===name);
    const sync=()=>{syncPartSelector(n);return [w("active_part").value,w("active_part").options.max,w("shot_count").value];};
    assert.deepEqual(sync(),[1,1,0]);
    w("shot_count").value=42;
    w("duration_seconds").value=85; w("active_part").value=2;
    assert.deepEqual(sync(),[2,2,42]);
    w("duration_seconds").value=45;
    n.widgets.push({name:"prompt_count",value:3});
    assert.deepEqual(sync(),[2,3,42]);
    w("prompt_count").value=0;
    for(const key of ["duration_seconds","task_type","active_part","prompt_count"]){
        n.inputs=[{name:key,link:0}];
        assert.deepEqual(sync(),[2,100,42]);
    }
    n.inputs=[];
    history.set(n,{report:{segment_count:4}});
    assert.deepEqual(sync(),[2,4,42]);
    history.delete(n);
    assert.deepEqual(sync(),[1,1,42]);
});

test("SHOTS and total length follow duration but named and positional exports keep old indexes",()=>{
    const {arrangeControls,refreshLayout,named,safeMap}=new Function("app","api",source+"\nreturn {arrangeControls,refreshLayout,named,safeMap};")({registerExtension(){}},{});
    const original={prompt:"舞者",duration_seconds:45,active_part:1,task_type:"reference",shot_count:42,target_chars:0,prompt_count:1,total_chars:2200};
    const n={inputs:[],widgets:Object.entries(original).map(([name,value])=>({name,value,visibility:{},type:typeof value,options:{}}))};
    arrangeControls(n);refreshLayout(n,true);
    assert.deepEqual(n.widgets.filter(w=>!w.hidden).map(w=>w.name),["prompt","duration_seconds","shot_count","total_chars","prompt_count","active_part","task_type"]);
    assert.deepEqual(Object.values(named(n)),Object.values(original));
    const old=safeMap(n,{widgets_values:["新内容",12,1,"text",6,450]});
    assert.deepEqual([old.prompt,old.shot_count,old.target_chars,old.prompt_count,old.total_chars],["新内容",6,450,0,0]);
});

test("debug export redaction of numeric local_max_tokens uses the stored integer, never a string",()=>{
    const {arrangeControls,safeMap}=new Function("app","api",source+"\nreturn {arrangeControls,safeMap};")({registerExtension(){}},{});
    const mask="[redacted by the debug report]";
    const n={widgets:[{name:"local_max_tokens",value:mask}]};
    arrangeControls(n);
    const info={widgets_values_named:{local_max_tokens:mask},widgets_values:[4096]};
    assert.equal(safeMap(n,info).local_max_tokens,4096);
    delete info.widgets_values;
    assert.equal(safeMap(n,info).local_max_tokens,2048);
});
