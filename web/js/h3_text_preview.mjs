// ComfyUI partial execution targets are OUTPUT_NODE ids, qualified by
// subgraph *instances*. A writer or a subgraph wrapper is not a target.
function previewScope(graph, root) {
    if (!graph || !root) throw Error("H3 节点不在当前工作流。");
    const paths = [];
    function visit(scope) {
        if (paths.length > 1) return;
        if (scope.graph === graph) {
            paths.push(scope);
            return;
        }
        for (const n of scope.graph._nodes || []) {
            const child = childOf(scope, n);
            if (child) visit(child);
        }
    }
    visit({graph: root, prefix: ""});
    if (paths.length !== 1) throw Error("无法确定唯一的 H3 子图实例，请在主画布单独预览。");
    return paths[0];
}

function childOf(scope, wrapper) {
    if (!wrapper.subgraph || wrapper.mode) return null;
    for (let p = scope; p; p = p.parent) if (p.graph === wrapper.subgraph) return null;
    return {graph: wrapper.subgraph, prefix: scope.prefix + wrapper.id + ":", parent: scope, wrapper};
}

function collectDisplays(node, scope, liteGraph) {
    const targets = new Set();
    let hasPrompt = false;
    for (let slot = 0; slot < node.outputs.length; slot++) {
        const pending = [], visited = new Set();
        function follow(s, source, port) {
            const edges = source.outputs?.[port]?.links;
            if (s.graph.links && edges) {
                for (const id of edges) {
                    const link = s.graph.links.get?.(id) || s.graph.links[id];
                    if (link) pending.push([s, link.target_id, link.target_slot]);
                }
            } else {
                // Older frontends can expose only getOutputNodes. Never
                // guess the port for a subgraph with no cable metadata.
                for (const n of source.getOutputNodes?.(port) || []) {
                    if (n?.graph === s.graph) pending.push([s, n.id, null, n]);
                }
            }
        }
        follow(scope, node, slot);
        while (pending.length) {
            const [s, id, input, legacy] = pending.pop();
            const key = JSON.stringify([s.prefix, id, input]);
            if (visited.has(key)) continue;
            visited.add(key);
            if (s.parent && input != null && id === s.graph.outputNode?.id) {
                follow(s.parent, s.wrapper, input);
                continue;
            }
            const n = legacy || s.graph.getNodeById(id);
            if (!n || n === node || n.mode === 2) continue;
            const type = n.comfyClass || n.type;
            if (type === "Reroute" && (!n.mode || n.mode === 4)) {
                follow(s, n, 0);
            } else if (type === "T8ShowText" && !n.mode &&
                       (input == null || n.inputs?.[input]?.name === "text")) {
                targets.add(s.prefix + n.id);
                if (slot === 0) hasPrompt = true;
            } else if (n.mode === 4 && input != null && n.inputs?.[input]?.type === "STRING") {
                // Mirror Comfy's bypass selection for a STRING display. A
                // compatible positional pin wins, even if it is a wildcard.
                // Do not send text through another branch or a live transform.
                const first = n.inputs.findIndex(pin => pin?.type === "STRING");
                for (const [port, out] of (n.outputs || []).entries()) {
                    if (out?.type !== "STRING") continue;
                    const pin = n.inputs[port];
                    const positional = pin && (pin.type === "STRING"
                        || liteGraph?.isValidConnection?.(pin.type, "STRING"));
                    if (input === (positional ? port : first)) follow(s, n, port);
                }
            } else if (input != null && n.subgraph) {
                const child = childOf(s, n);
                if (!child) continue;
                for (const link of child.graph.inputNode?.slots?.[input]?.getLinks?.() || []) {
                    pending.push([child, link.target_id, link.target_slot]);
                }
            }
        }
    }
    return {targets, hasPrompt};
}

function addH3Preview(node, liteGraph) {
    const graph = node.graph;
    const sink = liteGraph?.createNode?.("T8ShowText");
    if (!sink) throw Error("请先加载 T8 显示文本 / T8 Show Text，再运行提示词优化。");
    const width = Math.max(440, sink.size[0]), height = Math.max(220, sink.size[1]);
    const x = node.pos[0] + node.size[0] + 60;
    let y = node.pos[1];
    const occupied = (graph._nodes || []).map(n => n.getBounding?.()
        || [n.pos[0], n.pos[1] - 30, n.size[0], n.size[1] + 30])
        .filter(([left, , w]) => left < x + width + 16 && left + w > x - 16)
        .sort((a, b) => a[1] - b[1]);
    for (const [, top, , h] of occupied) {
        if (top >= y + height + 16) break;
        if (top + h > y - 46) y = top + h + 46;
    }
    graph.beforeChange?.();
    try {
        sink.pos = [x, y];
        graph.add(sink);
        sink.setSize?.([width, height]);
        if (!node.connect(0, sink, 0)) throw Error("无法连接 H3 预览，请手动连接 T8 显示文本。");
        return sink;
    } catch (error) {
        if (sink.graph === graph) graph.remove(sink);
        throw error;
    } finally {
        graph.afterChange?.();
    }
}

export function queueH3TextPreview(app, node, liteGraph) {
    const scope = previewScope(node.graph, app.rootGraph || app.graph);
    if (node.mode || node.graph.getNodeById(node.id) !== node) throw Error("请先启用当前 H3 节点。");
    const {targets, hasPrompt} = collectDisplays(node, scope, liteGraph);
    if (!hasPrompt) targets.add(scope.prefix + addH3Preview(node, liteGraph).id);
    return app.queuePrompt(0, 1, [...targets]);
}

// The queue holds the entire serialized graph, even for partial execution.
// Only a path from an actual output to this recovery slot makes it busy.
function usesWriter(row, slot, component) {
    const graph = row?.[2], outputs = row?.[4];
    if (!Array.isArray(row) || !graph || typeof graph !== "object" || !Array.isArray(outputs)) {
        throw Error("无法确认队列状态，请稍后重试。");
    }
    const pending = outputs.map(String), visited = new Set();
    while (pending.length) {
        const id = pending.pop();
        if (visited.has(id) || !Object.hasOwn(graph, id)) continue;
        visited.add(id);
        const item = graph[id];
        if (item?.class_type === component && item.inputs?.recovery_slot === slot) return true;
        for (const value of Object.values(item?.inputs || {})) {
            if (Array.isArray(value) && value.length === 2 && Number.isInteger(value[1])) pending.push(String(value[0]));
        }
    }
    return false;
}

export async function checkH3PreviewQueue(app, node, api, component = "MiniMaxH3PromptEnhancerT8") {
    const root = app.rootGraph || app.graph, owner = root?.id;
    const {graph, id} = node;
    const active = () => root === (app.rootGraph || app.graph) && owner === root?.id
        && node.graph === graph && node.id === id && graph?.getNodeById?.(id) === node && !node.mode;
    if (!active()) throw Error("请先启用当前 H3 节点。");
    node.t8EnsureRecoverySlot?.();
    const slot = node.widgets.find(w => w.name === "recovery_slot");
    const key = slot?.value;
    if (!key) throw Error("无法核对当前 H3 节点，请重新加载工作流。");
    let status;
    try {
        const response = await api.fetchApi("/queue", {cache: "no-store", signal: globalThis.AbortSignal?.timeout?.(3500)});
        if (!response.ok) throw Error();
        status = await response.json();
        if (!Array.isArray(status?.queue_running) || !Array.isArray(status.queue_pending)) throw Error();
    } catch {
        throw Error("无法确认 ComfyUI 队列状态，为避免重复提交，请稍后重试。");
    }
    if (!active() || !node.widgets.includes(slot) || slot.value !== key || node.properties?.t8_completion_recovery_slot !== key) {
        throw Error("工作流或节点已更改，请重新点击。");
    }
    const busy = row => usesWriter(row, key, component);
    if (status.queue_running.some(busy) || status.queue_pending.some(busy)) {
        throw Error("当前 H3 节点已有任务在排队或运行，请等待完成，避免重复请求。");
    }
}
