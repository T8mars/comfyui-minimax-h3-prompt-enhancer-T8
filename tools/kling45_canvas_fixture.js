async ({case: example, title, brief, settings, reload}) => {
    const {app} = await import("/scripts/app.js");
    const wait = (ms=300) => new Promise(resolve => setTimeout(resolve,ms));
    const id = "Kling45PromptEnhancerT8";
    if (reload) {
        await app.loadGraphData(reload,true,true);
        await wait(450);
    } else {
        const g = app.graph;
        g.clear();
        const add = (type,x,y,w,h,title) => {
            const n = LiteGraph.createNode(type);
            if (!n) throw Error("Missing type "+type);
            n.pos = [x,y];
            g.add(n);
            n.title = title;
            n.setSize([w,h]);
            return n;
        };
        const put = (n,key,value) => {
            const widget = n.widgets?.find(w => w.name===key);
            if (!widget) throw Error("Missing control "+key);
            widget.value=value;
            if (widget.inputEl) widget.inputEl.value=String(value);
            widget.callback?.(value);
        };
        const prompt=add("T8PromptText",68,220,400,195,"01   创意  /  Creative brief");
        const node=add(id,536,220,558,618,"02   可灵 4.5   /   "+title);
        const sink=add("T8ShowText",1160,220,438,430,"03   提示词预览  /  Text preview");
        put(prompt,"text",brief);
        for (const [key,value] of Object.entries(settings)) put(node,key,value);
        await wait();
        const link=(a,b,name)=>{
            const index=b.findInputSlot(name);
            if (index<0 || !a.connect(0,b,index)) throw Error("Connection failed: "+name);
        };
        link(prompt,node,"prompt");
        link(node,sink,"text");
        if (["frames","reference"].includes(example)) {
            const ends=example==="frames";
            const ports=ends?["first_frame","last_frame"]:["reference_images.image1","reference_images.image2"];
            for (const [i,port] of ports.entries()) {
                const caption=ends?["首帧 / First frame","尾帧 / Last frame"]:["参考色 A / Left","参考色 B / Right"];
                const source=add("EmptyImage",68,516+i*253,400,172,caption[i]+"   ·   可替换图片");
                put(source,"width",768);
                put(source,"height",512);
                put(source,"color",i===0?0xbc1628:0x174ec0);
                link(source,node,port);
                await wait(200);
            }
        }
    }
    const n = app.graph._nodes.find(node=>node.type===id);
    if (!n) throw Error("Missing Kling node");
    const ds=app.canvas.ds;
    ds.scale=Math.min(.88,840/Math.max(760,n.size[1]+65));
    ds.offset[0]=790/ds.scale-833;
    ds.offset[1]=180/ds.scale-220;
    app.canvas.deselectAllNodes?.();
    app.canvas.setDirty(true,true);
    await wait(470);
    const {workflow,output}=await app.graphToPrompt();
    const request=output[String(n.id)]?.inputs;
    for (const [key,value] of Object.entries(settings)) {
        if (request[key]!==value) throw Error(example+" · "+key+" not preserved: "+request[key]);
    }
    const writer = settings.api_mode === "T8 Offline"
        ? request.api_mode === "T8 Offline"
        : request.api_mode?.includes("GGUF") && request.local_model;
    if (!writer || !Array.isArray(request.prompt))
        throw Error("Model or prompt socket lost");
    if (output[request.prompt[0]].inputs.text!==brief) throw Error("Upstream prompt shifted");
    return workflow;
}
