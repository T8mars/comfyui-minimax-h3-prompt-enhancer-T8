// Read live provider_config wiring, not a widget's dormant value or a
// serialized graph. A subgraph definition can have several parent instances.
function uniquePath(target) {
    const stack = [{ graph: target.rootGraph || target, path: [] }];
    let found = null, budget = 4096;
    while (stack.length) {
        if (--budget < 0) return null;
        const { graph, path } = stack.pop();
        if (graph === target) {
            if (found) return null;
            found = path;
            continue;
        }
        for (const n of graph._nodes || []) {
            if (n.subgraph && !path.includes(n)) stack.push({ graph: n.subgraph, path: [...path, n] });
        }
    }
    return found;
}

function cable(graph, id) {
    return graph?.getLink?.(id) || graph?.links?.get?.(id) || graph?.links?.[id];
}

// A muted or disconnected branch uses the node's own settings. An
// ambiguous/live upstream value is unknown, not evidence of a local model.
export function resolveProviderLink(node) {
    const local = { fallback: true };
    const input = node.inputs?.find(pin => pin.name === "provider_config");
    if (input?.link == null) return local;
    let graph = node.graph, link = cable(graph, input.link), path;
    const visited = new Set();
    while (link && visited.size < 128 && !visited.has(link)) {
        visited.add(link);
        if (graph?.inputNode && String(link.origin_id) === String(graph.inputNode.id)) {
            path ??= uniquePath(graph);
            const wrapper = path?.pop();
            if (!wrapper || wrapper.subgraph !== graph) return {};
            const pin = wrapper.inputs?.[link.origin_slot];
            if (!pin) return {};
            if (pin.link == null) return local;
            graph = wrapper.graph;
            link = cable(graph, pin.link);
            continue;
        }
        const source = graph?.getNodeById?.(link.origin_id);
        if (!source) return {};
        if (source.t8StrataRemoved || source.mode === 2) return local;
        if ([source.type, source.comfyClass].includes("Reroute")) {
            const next = source.inputs?.[0]?.link;
            if (next == null) return local;
            link = cable(graph, next);
            continue;
        }
        if (source.mode === 4) return local;
        if (!source.subgraph) {
            const dynamic = source.inputs?.some(pin => pin.name === "provider" && pin.link != null);
            const choice = dynamic ? null : source.widgets?.find(w => w.name === "provider")?.value;
            return { source, choice };
        }
        path ??= uniquePath(graph);
        if (!path) return {};
        path.push(source);
        graph = source.subgraph;
        const edges = graph.outputNode?.slots?.[link.origin_slot]?.getLinks?.();
        if (edges?.length !== 1) return {};
        link = edges[0];
    }
    return {};
}
