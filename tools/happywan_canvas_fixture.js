// This file runs only in the local QA browser, not as a Comfy extension.
async ({kind, mode="build", graph: saved}) => {
    const {app}=await import("/scripts/app.js"), {api}=await import("/scripts/api.js");
    const tick=()=>new Promise(r=>setTimeout(r,220));
    const H="HappyWanPromptEnhancerT8";
    const defs={
      text:["text","HappyWanReferenceToVideoApi","一只橙猫推开半掩的花店门，店员回头微笑。只写一个可拍的镜头。"],
      reference:["reference","HappyWanReferenceToVideoApi","参考第一张图中主体的外观。镜头缓慢靠近主体，然后停住。"],
      image:["first","HappyWanImageToVideoApi","以接入的图像为首帧。保持构图，从静止开始，让前景出现轻微运动。"],
      edit:["edit","HappyWanVideoEditApi","只把源片中的红色方块改成黄色，保留构图、运动、时长与背景，其余不改。"],
      extend:["extend_forward","HappyWanVideoExtendApi","从源片末帧向后接续：保持主体与空间位置，镜头缓慢拉远后停住。"],
      drama85:["text",null,"一个雨夜，店员捡到钥匙，先找到与钥匙对应的旧锁，最后把钥匙交还失主。两段围绕同一人物、同一钥匙和地点，各自有可独立拍摄的起止状态。"],
    };
    const [task,peer,prompt]=defs[kind], L=globalThis.LiteGraph; let g=app.graph;
    const add=(type,pos,size)=>{const n=L.createNode(type);if(!n)throw Error("Node unavailable: "+type);n.pos=pos;g.add(n);if(size)n.setSize(size);return n;};
    const get=(n,k)=>n.widgets?.find(w=>w.name===k);
    const set=(n,k,v)=>{const w=get(n,k);if(!w)throw Error("Widget not found: "+k+" in "+n.type);w.value=v;w.callback?.(v);};
    const find=(n,k)=>n.inputs?.findIndex(i=>i.name===k || i.widget?.name===k) ?? -1;
    const link=(a,slot,b,k)=>{
        const i=find(b,k);if(i<0)throw Error("Socket not found: "+k+" ["+b.inputs.map(p=>p.name)+"]");
        if(!a.connect(slot,b,i))throw Error("Cannot connect: "+a.type+" -> "+b.type+" "+k);
    };
    let n,t,p,show,opened;
    if(mode==="build"){
        g.clear();
        t=add("T8PromptText",[40,130],[420,240]);set(t,"text",prompt);
        n=add(H,[550,130],[625,790]);
        set(n,"task_type",task);set(n,"duration_seconds",kind==="drama85"?85:kind==="edit"?-1:5);
        if(kind==="drama85"){set(n,"director_profile","local_drama");set(n,"include_delivery_plan",true);set(n,"target_chars",220);}
        if(kind==="edit" || kind==="extend")set(n,"media_policy","description_only");
        show=add("T8ShowText",[1270,100],[480,230]); link(t,0,n,"prompt");link(n,0,show,"text");
        if(peer){
            p=add(peer,[1270,435],[490,650]);await tick();
            // partner model is a DynamicCombo; the native graph socket has a literal dot.
            link(n,0,p,"model.prompt");
            const save=add("SaveVideo",[1880,440],[380,225]); link(p,0,save,"video");
            p.mode=2;save.mode=2;
        }
        if(kind==="image" || kind==="reference"){
            const src=add("LoadImage",[40,480],[400,420]);
            set(src,"image","example.png");
            link(src,0,n,kind==="image"?"first_frame":"reference_images.image1");
            link(src,0,p,kind==="image"?"model.first_frame":"model.reference_images.image1");
        }
        if(kind==="edit" || kind==="extend"){
            const src=add("LoadVideo",[40,480],[400,400]);
            set(src,"file","happywan-3s.mp4");
            link(src,0,n,"source_video");link(src,0,p,"model.video");
        }
        if(kind==="drama85"){
            const segments=add("T8ShowText",[1270,440],[480,320]);link(n,3,segments,"text");
        }
        await tick();
    }else{
        opened=await app.loadGraphData(saved);await tick();g=app.graph;
        n=g._nodes.find(x=>x.type===H);p=g._nodes.find(x=>x.type===peer);
        t=g._nodes.find(x=>x.type==="T8PromptText");show=g._nodes.find(x=>x.type==="T8ShowText");
    }
    if(!n?.t8HappyWanUI)throw Error("HappyWan extension did not load");
    function safe(x){return JSON.parse(JSON.stringify(x));}
    const workflow=safe(g.serialize());const q=await app.graphToPrompt();
    let alternate=null;
    if(p){
        p.mode=0; const enabled=await app.graphToPrompt(); p.mode=2;
        const inputs=enabled.output[String(p.id)]?.inputs;
        if(String(inputs?.["model.prompt"]?.[0])!==String(n.id) || inputs["model.prompt"][1]!==0)
            throw Error("Downstream native compiled socket mismatch: "+JSON.stringify({id:p.id,type:p.type,inputs,types:Object.fromEntries(Object.entries(enabled.output).map(([id,v])=>[id,v.class_type]))}));
        if(mode==="audit"){
            const w=get(p,"model");w.value="happywan-prime";w.callback?.("happywan-prime");await tick();
            p.mode=0;
            const switched=(await app.graphToPrompt()).output[String(p.id)]?.inputs;
            alternate={model:switched?.model,prompt:switched?.["model.prompt"]};
            if(alternate.model!=="happywan-prime" || String(alternate.prompt?.[0])!==String(n.id))
                throw Error("Switch to Prime disconnected the prompt: "+JSON.stringify(alternate));
            p.mode=2;
        }
    }
    let advanced=null;
    if(mode==="audit"){
        const labels=[];
        const paint=document.createElement("canvas").getContext("2d");
        const paintText=paint.fillText.bind(paint);paint.fillText=(v,...rest)=>{labels.push(v);paintText(v,...rest);};
        n.onDrawForeground?.(paint);
        if(typeof n.updateComputedDisabled==="function" && !labels.some(v=>String(v).includes("（已连接）")))
            throw Error("Missing linked label: "+JSON.stringify({field:get(n,"prompt")?.name, element:get(n,"prompt")?.element?.hidden,hidden:get(n,"prompt")?.hidden,y:get(n,"prompt")?.y,last:get(n,"prompt")?.last_y,label:get(n,"prompt")?.label,actual:get(n,"prompt")?.type,ports:n.inputs.filter(i=>i.link!=null).map(i=>[i.name,i.widget?.name]),drawing:String(n.onDrawForeground).slice(0,140)}));
        const control=n.widgets.find(w=>w.name.includes(" / Advanced")), basic=n.size[1];await control.callback();await tick();
        const expanded=n.size[1], sys=get(n,"system_prompt");if(sys.hidden)throw Error("System prompt was hidden in Advanced: "+JSON.stringify({wtype:sys.type,orig:sys.origType,initial:sys.t8HappyWanOriginal,advanced:n.t8HappyWanAdvanced,advancedFlag:sys.advanced,nodeFlags:n.flags,connected:n.inputs.find(i=>i.name==='system_prompt')?.link,button:control.name,buttons:n.widgets.filter(w=>w.type==="button").map(w=>w.name)}));
        if(typeof n.toggleAdvanced==="function"){
            n.toggleAdvanced();await tick();
            if(!sys.hidden||n.size[1]>=expanded)throw Error("Host Advanced menu did not collapse layout: "+JSON.stringify({hidden:sys.hidden,advanced:n.t8HappyWanAdvanced,show:n.showAdvanced,height:n.size[1],expanded,has:n.hasAdvancedWidgets(),method:String(n.toggleAdvanced).slice(0,240)}));
            n.toggleAdvanced();await tick();
            if(sys.hidden||n.size[1]<=basic)throw Error("Host Advanced menu did not expand our controls");
        }
        set(n,"system_prompt","QA-test named field");set(n,"active_part",1);
        const livePrivate={local_skill_path:"/native-test-private/director/SKILL.md",official_skill_path:"/native-test-private/official/SKILL.md",
            openai_base_url:"https://test:user@example.invalid/v1?signature=private-test-only"};
        for(const [key,value] of Object.entries(livePrivate))set(n,key,value);
        const snap=safe(g.serialize()), id=String(n.id);
        const current=(await app.graphToPrompt()).output[id]?.inputs;
        const serialized=JSON.stringify(snap);
        for(const [key,value] of Object.entries(livePrivate))
            if(current?.[key]!==value||serialized.includes(value))throw Error("Privacy filter affected live execution or leaked through workflow export: "+key);
        // Passing no existing ComfyWorkflow imports into a *new* workspace;
        // a same-document reload targets the existing workflow explicitly.
        await app.loadGraphData(snap,true,true,opened);await tick();g=app.graph;
        const loaded=g._nodes.find(item=>String(item.id)===id);
        if(get(loaded,"system_prompt").value!=="QA-test named field")throw Error("Named state did not survive an additional native save/load");
        if(Object.keys(livePrivate).some(key=>get(loaded,key)?.value!==""))throw Error("Private fields survived workflow reload");
        if(!(expanded>basic))throw Error("Advanced failed to expand; node layout may overlap");
        const slot=node=>get(node,"recovery_slot")?.value;
        const owner=node=>node.properties?.t8_happywan_workflow_owner_v1;
        const stableSlot=slot(loaded);
        if(!stableSlot || stableSlot!==slot(n) || !owner(loaded) || owner(loaded)!==g.id)
            throw Error("Native save/reload changed owner/slot: "+JSON.stringify({stableSlot,previous:slot(n),beforeRoot:snap.id,afterRoot:g.id,priorOwner:owner(n),loadedOwner:owner(loaded),p:snap.nodes.find(x=>String(x.id)===id)?.properties?.t8_completion_recovery_slot}));
        if(kind==="drama85"){
            const copied=loaded.clone();
            if(!copied)throw Error("Unable to clone this node in LiteGraph");
            g.add(copied);await tick();
            copied.t8EnsureRecoverySlot?.();
            if(!slot(copied) || slot(copied)===stableSlot || slot(loaded)!==stableSlot)throw Error("A copied node shared its source recovery slot");
            g.remove(copied);
            const separate=safe(snap);separate.id=crypto.randomUUID();
            await app.loadGraphData(separate);await tick();g=app.graph;
            const other=g._nodes.find(item=>String(item.id)===id);
            if(!slot(other)||slot(other)===stableSlot || owner(other)!==g.id || g.id===snap.id)throw Error("A cloned workflow shared the source recovery slot");
            await app.loadGraphData(snap,true,true,opened);await tick();g=app.graph;
            const original=g._nodes.find(item=>String(item.id)===id);
            if(slot(original)!==stableSlot||owner(original)!==snap.id)throw Error("Original workflow cannot recover its original slot after switching");
        }
        advanced={basic,expanded,named_state:true,reloaded_slot_stable:true,private_fields_exported:false,live_settings_retained:true,
            linked_labels:labels.filter(v=>String(v).includes("（已连接）")),
            ...(kind==="drama85"?{cloned_node_isolated:true,copied_workflow_isolated:true,original_owner_restored:true}:{})};
    }
    if(q.output[String(n.id)]?.inputs?.task_type!==task||String(q.output[String(n.id)].inputs.prompt[0])!==String(t.id))
        throw Error("Current native prompt/task did not survive: "+JSON.stringify(q.output[String(n.id)]));
    return {workflow,task,peer,mode,alternate,advanced,output_count:n.outputs.length,enhancer:n.id,consumer:p?.id || null,
        sink:show.id,input_prompt: q.output[String(n.id)].inputs.prompt,
        fields:n.widgets.map(w=>w.name),size:n.size,inputs:n.inputs.map(i=>i.name),
        output_links: n.outputs.map(o=>o.links?.length || 0)};
}
