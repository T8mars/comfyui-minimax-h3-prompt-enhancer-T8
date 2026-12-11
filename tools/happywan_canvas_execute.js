async ({stage,kind,replayUrl,sparseFixture,observeMedia})=>{
    const {app}=await import("/scripts/app.js"),{api}=await import("/scripts/api.js"),g=app.graph;
    const n=g._nodes.find(x=>x.type==="HappyWanPromptEnhancerT8");
    const t=globalThis.t8HappyWanTest;
    if(stage==="read_actions"){
        const expected=t.values[t.ids[0]]?.[0];if(!expected)throw Error("No emitted result to inspect");
        const readAction=async(label)=>{
            const action=n.widgets.find(w=>w.name.includes(label));await action.callback();
            const modal=document.querySelector("dialog[open]");if(!modal)throw Error("No result dialog for "+label);
            const value=modal.querySelector("pre").textContent;modal.close();await new Promise(r=>setTimeout(r,30));return value;
        };
        if(await readAction("Last prompt")!==expected)throw Error("Last prompt preview did not match the actual sink");
        const inspection=JSON.parse(await readAction(" / Inspect"));
        if(!inspection.last_execution || inspection.last_execution.video_generation_calls!==0 || inspection.errors?.length ||
           !inspection.runtime_checks?.includes("prompt"))throw Error("Inspection disagreed with linked brief, native report or media: "+JSON.stringify(inspection.errors));
        await navigator.clipboard.writeText("");
        await n.widgets.find(w=>w.name.includes("Copy last prompt")).callback();
        if(await navigator.clipboard.readText()!==expected)throw Error("Copy last prompt did not match the actual sink");
        return {preview_matches_output:true,clipboard_matches_output:true,inspection_shows_runtime_report:true,
            linked_brief_deferred:true,static_errors:inspection.errors};
    }
    if(stage==="result"){
        if(t.error)throw Error(t.error);
        const values=t.ids.map(id=>t.values[id]?.[0]);
        if(!values.every(v=>typeof v==="string"))throw Error("Missing one of the five real outputs: "+JSON.stringify(Object.keys(t.values)));
        return {safeTargets:t.queued.length===5 && t.queued.every(id=>t.ids.includes(String(id))),prompt:values[0],
            settings:JSON.parse(values[1]),bindings:JSON.parse(values[2]),segments:JSON.parse(values[3]),report:JSON.parse(values[4])};
    }
    const w=name=>n.widgets.find(w=>w.name===name);
    if(n.inputs.some(i=>i.name==="provider_config"&&i.link!=null))throw Error("Shared provider disallowed in isolated QA");
    for(const x of g._nodes)if(/HappyWan.*Api$/.test(x.type)&&x.mode!==2)throw Error("Video generator must be disabled");
    if(replayUrl){
        if(new URL(replayUrl).hostname!=="127.0.0.1")throw Error("Loopback-only replay gate");
        w("api_mode").value="OpenAI兼容接口（备用）";w("custom_model").value="t8-happywan-offline-replay";w("openai_base_url").value=replayUrl;
        if(sparseFixture){
            w("media_policy").value="description_only";
            if(kind==="reference"&&stage==="prepare"){
                const src=g._nodes.find(x=>x.type==="LoadImage");
                // Disconnecting a middle input compacts the canvas. A disabled
                // middle source preserves the sockets but compiles to real 1/3.
                for(const [slot,source] of [["image2",src.clone()],["image3",src]]){
                    if(source!==src){g.add(source);source.mode=2;}
                    if(!source.connect(0,n,n.findInputSlot("reference_images."+slot)))throw Error("Sparse fixture socket missing: "+slot);
                    await new Promise(r=>setTimeout(r,120));
                }
                const pins=Object.keys((await app.graphToPrompt()).output[String(n.id)].inputs).filter(k=>k.startsWith("reference_images."));
                if(pins.join(",")!=="reference_images.image1,reference_images.image3")throw Error("Native compiler did not produce sparse 1/3: "+pins);
            }
        }
        if(!n.inputs.find(i=>i.name==="api_key")?.link){
            const src=LiteGraph.createNode("T8PromptText");g.add(src);src.widgets.find(w=>w.name==="text").value="offline-test-placeholder";
            if(!src.connect(0,n,n.findInputSlot("api_key")))throw Error("Missing fixture API-key socket");
        }
    }else{
        if(!w("api_mode").value.includes("GGUF"))throw Error("Local-GGUF-only QA gate");
        if(observeMedia)w("media_policy").value="visual";
        const selected=w("local_model").options?.values?.find(x=>String(x).includes("Qwen4-35B")&&!String(x).includes("-AD-"));
        if(!selected)throw Error("Expected a real Qwen4 GGUF in native combo");
        w("local_model").value=selected;
    }
    const ids=[];
    for(let i=0;i<5;i++){
        const linkId=n.outputs[i].links?.[0],link=g.links.get?.(linkId) || g.links[linkId];
        let sink=g.getNodeById(link?.target_id);
        if(sink?.type!=="T8ShowText"){sink=LiteGraph.createNode("T8ShowText");sink.pos=[2100,100+i*255];g.add(sink);if(!n.connect(i,sink,0))throw Error("QA link "+i);}
        ids.push(String(sink.id));
    }
    if(t?.cleanup)t.cleanup();
    const live=globalThis.t8HappyWanTest={ids,values:{},queued:[],finished:false,error:null};
    const handlers=[];
    for(const name of ["execution_error","execution_interrupted","executed","execution_success"]){
        const fn=e=>{const d=e.detail;
            if(name==="execution_error")live.error=d.exception_message || "Execution error";
            if(name==="execution_interrupted")live.error="Interrupted";
            if(name==="executed"&&d.output?.text)live.values[String(d.node)]=d.output.text;
            if(name==="execution_success")live.finished=true;
        }; api.addEventListener(name,fn);handlers.push([name,fn]);
    }
    const orig=app.queuePrompt;
    app.queuePrompt=function(...args){live.queued=(args[2]||[]).map(String);return orig.apply(this,args);};
    live.cleanup=()=>{for(const [k,v] of handlers)api.removeEventListener(k,v);app.queuePrompt=orig;};
    if(stage==="select")w("active_part").value=2;
    const b=n.widgets.find(w=>w.name.includes(stage==="select"?"Select cached part":stage==="restore"?"Restore last":"Enhance only"));
    for(let k=0;k<4;k++){
        app.canvas.ds.scale=.82;
        app.canvas.ds.offset=[-n.pos[0]+200,-n.pos[1]-(b.last_y??b.y??0)+350];
        app.canvas.setDirty(true,true); await new Promise(r=>setTimeout(r,140));
    }
    const y=b.last_y??b.y,rect=app.canvas.canvas.getBoundingClientRect();
    const x=rect.x+(n.pos[0]+app.canvas.ds.offset[0]+n.size[0]*.62)*app.canvas.ds.scale,
          yView=rect.y+(n.pos[1]+app.canvas.ds.offset[1]+y+10)*app.canvas.ds.scale;
    return {x,y:yView};
}
