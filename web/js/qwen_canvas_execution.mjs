const TYPE = "QwenImage21PromptEnhancerT8";
const IGNORE = new Set(["seed", "control_after_generate", "recovery_slot", "recovery_action"]);
const rootOf = app => app.rootGraph || app.graph;
const find = (graph, id) => graph?.getNodeById?.(id)
    || graph?._nodes?.find(node => String(node.id) === String(id));

function nodeAt(root, id) {
    let graph = root;
    let node;
    for (const part of String(id).split(":")) {
        node = find(graph, part);
        graph = node?.subgraph;
    }
    return node;
}

const getLink = ({ graph }, id) => graph?.links?.get?.(id) || graph?.links?.[id];
const childFrame = (parent, wrapper) => ({
    graph: wrapper.subgraph, parent, wrapper, prefix: `${parent.prefix}${wrapper.id}:`,
});
const scalar = value => ["string", "number", "boolean"].includes(typeof value) ? value : null;

// Keep transient comparison data in browser memory, never in a workflow or
// status response. Follow only the connected branch, including through native
// subgraph boundaries. IDs are relative to a particular subgraph instance.
function snapshot(root, id, node) {
    let scope = { graph: root, prefix: "" };
    for (const part of String(id).split(":").slice(0, -1)) {
        const wrapper = find(scope.graph, part);
        if (!wrapper?.subgraph) return null;
        scope = childFrame(scope, wrapper);
    }
    const visited = new Set(), state = [];
    let available = true;
    const ownSeedControl = node.widgets?.find(w => w.name === "control_after_generate");
    const fixedSeed = !ownSeedControl || ownSeedControl.value === "fixed";
    function enter(key, ...value) {
        if (visited.has(key)) return false;
        if (visited.size >= 256) { available = false; return false; }
        visited.add(key);
        state.push([key, ...value]);
        return true;
    }

    function follow(frame, id, consumerName) {
        const link = getLink(frame, id);
        if (!link) return;
        const slot = link.origin_slot;
        if (frame.parent && String(link.origin_id) === String(frame.graph.inputNode?.id)) {
            const input = frame.wrapper.inputs?.[slot];
            const name = input?.widget?.name ?? input?.name;
            const widget = input?.link == null && (consumerName !== "seed" || fixedSeed)
                ? frame.wrapper.widgets?.find(w => w.name === name) : null;
            if (enter(`in:${frame.prefix}${slot}`, frame.wrapper.mode, input?.link, scalar(widget?.value))
                && input?.link != null) follow(frame.parent, input.link, consumerName);
            return;
        }
        const source = find(frame.graph, link.origin_id);
        if (!source) return;
        if (!source.subgraph) {
            walk(frame, source);
            return;
        }
        const inner = childFrame(frame, source);
        const outputs = Array.from(inner.graph.outputs?.[slot]?.linkIds || []);
        if (!enter(`out:${inner.prefix}${slot}`, source.mode, outputs)) return;
        for (const output of outputs) follow(inner, output, consumerName);
    }

    function walk(frame, current) {
        const wired = new Set((current.inputs || []).filter(i => i.link != null).map(i => i.widget?.name || i.name));
        const fields = (current.widgets || []).filter(w => w.type !== "button" && w.serialize !== false
            && w.options?.serialize !== false && (!IGNORE.has(w.name) || (current === node && fixedSeed && w.name === "seed"))
            && !wired.has(w.name))
            .map(w => [w.name, scalar(w.value)]);
        if (!enter(`node:${frame.prefix}${current.id}`, current.mode, fields,
            (current.inputs || []).map(i => [i.name, i.link]))) return;
        for (const input of current.inputs || []) {
            if (input.link != null) follow(frame, input.link, input.widget?.name || input.name);
        }
    }
    walk(scope, node);
    return available ? JSON.stringify(state) : null;
}

function includedIds(output, targets) {
    if (!targets?.length) return Object.keys(output);
    const pending = [...targets].map(String), ids = new Set();
    while (pending.length) {
        const id = pending.pop();
        if (ids.has(id) || !Object.hasOwn(output, id)) continue;
        ids.add(id);
        for (const value of Object.values(output[id]?.inputs || {})) {
            if (Array.isArray(value) && value.length === 2 && Number.isInteger(value[1])
                && Object.hasOwn(output, value[0])) pending.push(String(value[0]));
        }
    }
    return ids;
}

export function observeQwenCanvasExecutions(api, app, editor = globalThis.document) {
    if (typeof api?.queuePrompt !== "function" || typeof api?.addEventListener !== "function") return null;
    const jobs = new Map(), early = new Map(), waiting = new Set(), seen = new WeakSet();
    const completed = new WeakMap();
    const original = api.queuePrompt;
    const hasNode = (job, node) => [...job.nodes.values()].some(item => item.node === node);
    const busy = node => [...waiting].some(job => hasNode(job, node))
        || [...jobs.values()].some(job => !job.noLongerQueued && hasNode(job, node));

    function accept(kind, detail) {
        const id = detail?.prompt_id;
        if (!id) return;
        if (kind === "executed" && detail.output && typeof detail.output === "object") seen.add(detail.output);
        const job = jobs.get(id);
        if (!job) {
            if (waiting.size && (kind !== "executed" || detail.output?.t8_qwen_image21_status)) {
                const events = early.get(id) || [];
                if (events.length < 16) events.push([kind, detail]);
                early.set(id, events);
                if (early.size > 32) early.delete(early.keys().next().value);
            }
            return;
        }
        if (kind !== "executed") { jobs.delete(id); return; }
        const executionId = String(detail.display_node || detail.node);
        const item = job.nodes.get(executionId);
        if (!item || rootOf(app) !== job.root || nodeAt(job.root, executionId) !== item.node
            || job.workflowId !== job.root.id) return;
        const fresh = item.state !== null && item.state === snapshot(job.root, executionId, item.node);
        item.node.t8QwenImage21Status?.update(detail.output, { stale: !fresh, restored: item.restore });
        let records = completed.get(job.root);
        records?.delete(executionId);
        if (fresh && !item.restore && detail.output?.t8_qwen_image21_status) {
            if (!records) completed.set(job.root, records = new Map());
            records.set(executionId, { ...item, workflowId: job.workflowId });
            if (records.size > 256) records.delete(records.keys().next().value);
        }
    }

    for (const kind of ["executed", "execution_success", "execution_error", "execution_interrupted"]) {
        api.addEventListener(kind, event => accept(kind, event.detail));
    }
    let checkingInputs = false;
    function scheduleInputCheck() {
        if (checkingInputs || !completed.get(rootOf(app))?.size) return;
        checkingInputs = true;
        const check = () => {
            checkingInputs = false;
            const root = rootOf(app), records = completed.get(root);
            for (const [id, item] of records || []) {
                if (item.workflowId !== root.id || nodeAt(root, id) !== item.node) {
                    records.delete(id);
                } else if (item.state !== snapshot(root, id, item.node)) {
                    // The result stays available, but it no longer describes
                    // the current connected inputs. No rerun is implied.
                    records.delete(id);
                    item.node.t8QwenImage21Status?.stale();
                }
            }
        };
        if (globalThis.requestAnimationFrame) globalThis.requestAnimationFrame(check);
        else queueMicrotask(check);
    }
    api.addEventListener("graphChanged", scheduleInputCheck);
    // Native textarea/number editors can apply input without graphChanged.
    // Wait for their widget handlers; never inspect or store DOM event values.
    editor?.addEventListener?.("input", scheduleInputCheck, true);
    editor?.addEventListener?.("change", scheduleInputCheck, true);
    api.queuePrompt = async function (number, prompt, options) {
        const root = rootOf(app);
        const output = prompt?.output || {};
        const nodes = new Map();
        for (const id of includedIds(output, options?.partialExecutionTargets)) {
            if (output[id]?.class_type !== TYPE) continue;
            const node = nodeAt(root, id);
            if (node && (node.comfyClass || node.type) === TYPE) {
                nodes.set(id, { node, state: snapshot(root, id, node), restore: output[id].inputs?.recovery_action === "restore_last" });
            }
        }
        if (!nodes.size) return original.apply(this, arguments);
        const job = { root, workflowId: root.id, nodes };
        waiting.add(job);
        try {
            const response = await original.apply(this, arguments);
            if (response?.prompt_id) {
                const id = response.prompt_id;
                jobs.set(id, job);
                if (jobs.size > 256) jobs.delete(jobs.keys().next().value);
                const events = early.get(id) || [];
                early.delete(id);
                for (const [kind, detail] of events) accept(kind, detail);
            }
            return response;
        } finally {
            waiting.delete(job);
            if (!waiting.size) early.clear();
        }
    };
    return {
        saw: message => Boolean(message && typeof message === "object" && seen.has(message)),
        busy,
        async refreshBusy(node) {
            if (!busy(node) || [...waiting].some(job => hasNode(job, node))) return busy(node);
            if (typeof api.fetchApi !== "function") return true;
            const tracked = [...jobs].filter(([, job]) => !job.noLongerQueued && hasNode(job, node));
            try {
                // ComfyUI can delete pending tasks without an execution_* event.
                // Ask only on a busy click; the full queue, not a paginated jobs
                // view, can safely prove that this particular ID disappeared.
                const response = await api.fetchApi("/queue", {
                    cache: "no-store", signal: globalThis.AbortSignal?.timeout?.(2500),
                });
                if (!response.ok) return busy(node);
                const { queue_running: running, queue_pending: pending } = await response.json();
                if (!Array.isArray(running) || !Array.isArray(pending)) return busy(node);
                const ids = new Set();
                for (const row of [...running, ...pending]) {
                    if (!Array.isArray(row) || typeof row[1] !== "string" || !row[1]) return busy(node);
                    ids.add(row[1]);
                }
                for (const [id, job] of tracked) {
                    if (jobs.get(id) === job && !ids.has(id)) job.noLongerQueued = true;
                }
            } catch {
                // A failed/malformed read is not evidence of cancellation.
            }
            return busy(node);
        },
    };
}
