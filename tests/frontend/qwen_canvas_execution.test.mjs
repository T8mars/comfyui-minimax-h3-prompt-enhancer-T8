import assert from "node:assert/strict";
import test from "node:test";
import { observeQwenCanvasExecutions } from "../../web/js/qwen_canvas_execution.mjs";

const type = "QwenImage21PromptEnhancerT8";
function fixture(submit = async () => ({ prompt_id: "job-a" }), editor = new EventTarget()) {
    const listeners = new Map(), updates = [], staleSignals = [];
    const api = {
        queuePrompt: submit,
        addEventListener(kind, fn) { listeners.set(kind, fn); },
    };
    const emit = (kind, detail) => listeners.get(kind)?.({ detail });
    const ratio = { name: "wh_ratio", value: "auto" };
    const prompt = { name: "text", value: "old source text" };
    const graph = { id: "workflow-a", links: { 1: { origin_id: 1 } }, _nodes: [] };
    const gen = { id: 2, graph, type, mode: 0, widgets: [ratio], inputs: [{ name: "prompt", link: 1 }],
        t8QwenImage21Status: { update(msg, provenance) { updates.push({ msg, ...provenance }); },
            stale() { staleSignals.push(gen); } } };
    graph._nodes = [{ id: 1, graph, mode: 0, widgets: [prompt] }, gen];
    const app = { graph };
    const payload = { workflow: { id: "workflow-a" }, output: {
        1: { class_type: "T8PromptText", inputs: { text: "old source text" } },
        2: { class_type: type, inputs: { prompt: ["1", 0], recovery_action: "normal" } },
        3: { class_type: "T8ShowText", inputs: { text: ["2", 0] } },
        4: { class_type: "T8ShowText", inputs: { text: ["1", 0] } },
    } };
    const tracking = observeQwenCanvasExecutions(api, app, editor);
    const signal = { prompt_id: "job-a", node: "2", output: { t8_qwen_image21_status: ["{}"] } };
    return { api, app, emit, gen, payload, ratio, prompt, tracking, signal, updates, staleSignals };
}

test("Native submission guards duplicate node runs until its actual terminal event", async () => {
    let accept;
    const h = fixture(() => new Promise(resolve => { accept = resolve; }));
    const accepted = h.api.queuePrompt(0, h.payload, { partialExecutionTargets: ["3"] });
    assert.equal(h.tracking.busy(h.gen), true);
    accept({ prompt_id: "job-a" });
    await accepted;
    assert.equal(h.tracking.busy(h.gen), true);
    h.emit("execution_success", { prompt_id: "another-job" });
    assert.equal(h.tracking.busy(h.gen), true);
    h.emit("execution_success", h.signal);
    assert.equal(h.tracking.busy(h.gen), false);
});

test("A different partial branch does not make Qwen busy", async () => {
    const h = fixture();
    await h.api.queuePrompt(0, h.payload, { partialExecutionTargets: ["4"] });
    assert.equal(h.tracking.busy(h.gen), false);
});

test("Only the submitted settings and upstream STRING can get a current result badge", async () => {
    for (const field of ["ratio", "prompt", null]) {
        const h = fixture();
        await h.api.queuePrompt(0, h.payload);
        if (field) h[field].value = "changed";
        h.emit("executed", h.signal);
        assert.equal(h.tracking.saw(h.signal.output), true);
        assert.equal(h.updates.length, 1);
        assert.equal(h.updates[0].stale, Boolean(field));
    }
});

test("A late result cannot affect a replacement node with the same ID or another workflow", async () => {
    const h = fixture();
    await h.api.queuePrompt(0, h.payload);
    h.app.graph = { ...h.app.graph, id: "workflow-b" };
    h.emit("executed", h.signal);
    assert.deepEqual(h.updates, []);
    h.app.graph = h.gen.graph;
    h.app.graph._nodes[1] = { ...h.gen };
    h.emit("executed", h.signal);
    assert.deepEqual(h.updates, []);
});

test("An edit to the dormant widget behind a linked prompt does not change the submitted input", async () => {
    const h = fixture();
    const fallback = { name: "prompt", value: "unused" };
    h.gen.widgets.push(fallback);
    await h.api.queuePrompt(0, h.payload);
    fallback.value = "different unused fallback";
    h.emit("executed", h.signal);
    assert.equal(h.updates[0].stale, false);
});

test("Fast cached or restored WS events before HTTP acknowledgement are associated once", async () => {
    let accept;
    const h = fixture(() => new Promise(resolve => { accept = resolve; }));
    h.payload.output[2].inputs.recovery_action = "restore_last";
    const submitted = h.api.queuePrompt(0, h.payload);
    h.emit("executed", h.signal);
    h.emit("execution_success", h.signal);
    accept({ prompt_id: "job-a" });
    await submitted;
    assert.equal(h.updates.length, 1);
    assert.equal(h.updates[0].restored, true);
    assert.equal(h.tracking.busy(h.gen), false);
});

test("Rejected submission and interrupted execution do not leave the node stuck", async () => {
    const failed = fixture(async () => { throw new Error("unavailable"); });
    await assert.rejects(failed.api.queuePrompt(0, failed.payload), /unavailable/);
    assert.equal(failed.tracking.busy(failed.gen), false);
    const cancelled = fixture();
    await cancelled.api.queuePrompt(0, cancelled.payload);
    cancelled.emit("execution_interrupted", cancelled.signal);
    assert.equal(cancelled.tracking.busy(cancelled.gen), false);
});

test("Confirmed pending deletion releases Run while an unrelated job is still active", async () => {
    const h = fixture();
    await h.api.queuePrompt(0, h.payload);
    h.api.fetchApi = async (path, options) => {
        assert.equal(path, "/queue"); assert.equal(options.cache, "no-store");
        return { ok: true, json: async () => ({ queue_running: [[1, "other"]], queue_pending: [] }) };
    };
    assert.equal(await h.tracking.refreshBusy(h.gen), false);
    assert.equal(h.tracking.busy(h.gen), false);
    // An HTTP snapshot can precede delivery of the already-completed result.
    h.emit("executed", h.signal);
    assert.equal(h.updates.length, 1);
});

test("Queue reconciliation never unlocks on network failure, malformed rows, or a live job", async () => {
    for (const body of [null, { queue_running: [{}], queue_pending: [] },
        { queue_running: [], queue_pending: [[1, "job-a"]] },
        { queue_running: [[1, "job-a"]], queue_pending: [] }]) {
        const h = fixture();
        await h.api.queuePrompt(0, h.payload);
        h.api.fetchApi = async () => {
            if (body === null) throw Error("offline");
            return { ok: true, json: async () => body };
        };
        assert.equal(await h.tracking.refreshBusy(h.gen), true);
    }
});

test("A job accepted during a queue read is not discarded by its earlier snapshot", async () => {
    let count = 0, giveSnapshot;
    const h = fixture(async () => ({ prompt_id: count++ === 0 ? "job-a" : "job-b" }));
    await h.api.queuePrompt(0, h.payload);
    h.api.fetchApi = () => new Promise(resolve => { giveSnapshot = resolve; });
    const checking = h.tracking.refreshBusy(h.gen);
    await h.api.queuePrompt(0, h.payload);
    giveSnapshot({ ok: true, json: async () => ({ queue_running: [], queue_pending: [] }) });
    assert.equal(await checking, true);
});

test("Editing a fixed seed invalidates the result; the automatic next seed does not", async () => {
    for (const control of ["fixed", "increment"]) {
        const h = fixture();
        const seed = { name: "seed", value: 72 };
        h.gen.widgets.push(seed, { name: "control_after_generate", value: control });
        await h.api.queuePrompt(0, h.payload);
        seed.value = 73;
        h.emit("executed", h.signal);
        assert.equal(h.updates[0].stale, control === "fixed");
    }
});

function packFixture(h, id, child, parent) {
    child._nodes = [h.gen];
    h.gen.graph = child;
    const owner = { id, graph: parent, mode: 0, subgraph: child, inputs: [{ name: "prompt", link: 1 }] };
    parent._nodes[parent._nodes.length - 1] = owner;
    return owner;
}

function scopedFixture(depth = 1) {
    const h = fixture(), graph = h.app.graph;
    const port = { origin_id: "input-boundary", origin_slot: 0 };
    const inner = { id: "sub-inner", inputNode: { id: port.origin_id }, links: new Map([[1, port]]) };
    if (depth === 2) {
        const outer = { id: "sub-outer", inputNode: { id: port.origin_id }, links: new Map([[1, port]]), _nodes: [{}] };
        packFixture(h, 8, inner, outer);
        graph._nodes[1] = { id: 7, graph, mode: 0, subgraph: outer, inputs: [{ name: "prompt", link: 1 }] };
    } else packFixture(h, 8, inner, graph);
    const id = depth === 2 ? "7:8:2" : "8:2";
    h.payload.output[id] = h.payload.output[2];
    delete h.payload.output[2];
    h.payload.output[3].inputs.text = [id, 0];
    h.signal.node = h.signal.display_node = id;
    return h;
}

test("Editing an upstream STRING across one or two native input boundaries invalidates an in-flight result", async () => {
    for (const depth of [1, 2]) {
        const h = scopedFixture(depth);
        await h.api.queuePrompt(0, h.payload, { partialExecutionTargets: ["3"] });
        assert.equal(h.tracking.busy(h.gen), true);
        h.prompt.value = "new external instructions";
        h.emit("executed", h.signal);
        assert.equal(h.updates.length, 1);
        assert.equal(h.updates[0].stale, true);
    }
});

test("An unrelated wrapper input or a dormant fallback does not invalidate a nested result", async () => {
    const h = scopedFixture(2), root = h.app.graph, fallback = { name: "prompt", value: "unwired" };
    h.gen.widgets.push(fallback);
    const other = { name: "text", value: "unrelated" };
    root._nodes.push({ id: 50, graph: root, widgets: [other] });
    root.links[50] = { origin_id: 50, origin_slot: 0 };
    root._nodes[1].inputs.push({ name: "unrelated", link: 50 });
    await h.api.queuePrompt(0, h.payload);
    other.value = "new unrelated text";
    fallback.value = "new dormant text";
    h.emit("executed", h.signal);
    assert.equal(h.updates[0].stale, false);
});

test("Only the actual output slot of an upstream subgraph contributes to result freshness", async () => {
    for (const changed of ["actual", "unused"]) {
        const h = fixture(), root = h.app.graph;
        const actual = h.prompt, unused = { name: "text", value: "other output" };
        const inner = { outputs: [{ linkIds: [1] }, { linkIds: [2] }], links: new Map([
            [1, { origin_id: 1, origin_slot: 0 }], [2, { origin_id: 2, origin_slot: 0 }],
        ]) };
        inner._nodes = [{ id: 1, graph: inner, widgets: [actual] }, { id: 2, graph: inner, widgets: [unused] }];
        root._nodes[0] = { id: 1, graph: root, mode: 0, subgraph: inner, inputs: [] };
        root.links[1].origin_slot = 0;
        h.payload.output["1:1"] = h.payload.output[1];
        h.payload.output[2].inputs.prompt = ["1:1", 0];
        await h.api.queuePrompt(0, h.payload);
        (changed === "actual" ? actual : unused).value = "modified";
        h.emit("executed", h.signal);
        assert.equal(h.updates[0].stale, changed === "actual");
    }
});

test("Native promoted fixed seed is tracked without treating automatic increments as edits", async () => {
    for (const control of ["fixed", "increment"]) {
        const h = scopedFixture(), wrapper = h.app.graph._nodes[1];
        const seed = { name: "seed", value: 4 };
        wrapper.inputs.push({ name: "seed", widget: { name: "seed" }, link: null });
        wrapper.widgets = [seed];
        wrapper.subgraph.links.set(2, { origin_id: wrapper.subgraph.inputNode.id, origin_slot: 1 });
        h.gen.inputs.push({ name: "seed", link: 2 });
        h.gen.widgets.push({ name: "seed", value: 4 }, { name: "control_after_generate", value: control });
        await h.api.queuePrompt(0, h.payload);
        seed.value = 5;
        h.emit("executed", h.signal);
        assert.equal(h.updates[0].stale, control === "fixed");
    }
});

test("A completed result becomes stale on a real graph change to its external STRING without rerunning", async () => {
    const h = scopedFixture(2);
    const unrelated = { id: 91, graph: h.app.graph, widgets: [{ name: "text", value: "unrelated" }] };
    h.app.graph._nodes.push(unrelated);
    await h.api.queuePrompt(0, h.payload);
    h.emit("executed", h.signal);
    h.emit("execution_success", h.signal);
    assert.equal(h.updates[0].stale, false);
    unrelated.widgets[0].value = "edited elsewhere";
    h.emit("graphChanged");
    await Promise.resolve();
    assert.deepEqual(h.staleSignals, []);
    h.prompt.value = "new request after completion";
    h.emit("graphChanged");
    h.emit("graphChanged");
    await Promise.resolve();
    assert.deepEqual(h.staleSignals, [h.gen]);
    assert.equal(h.updates.length, 1);
    h.emit("graphChanged");
    await Promise.resolve();
    assert.equal(h.staleSignals.length, 1);
});

test("A replacement or a different workflow with the same node ID does not inherit result freshness tracking", async () => {
    const h = fixture(), original = h.app.graph;
    await h.api.queuePrompt(0, h.payload);
    h.emit("executed", h.signal);
    h.emit("execution_success", h.signal);
    h.app.graph = { ...original, id: "another workflow" };
    h.prompt.value = "unrelated edit in another view";
    h.emit("graphChanged");
    await Promise.resolve();
    assert.deepEqual(h.staleSignals, []);
    h.app.graph = original;
    original._nodes[1] = { ...h.gen };
    h.emit("graphChanged");
    await Promise.resolve();
    assert.deepEqual(h.staleSignals, []);
});

test("Native text entry without graphChanged updates freshness after the widget handles the event", async () => {
    const editor = new EventTarget(), h = fixture(undefined, editor);
    await h.api.queuePrompt(0, h.payload);
    h.emit("executed", h.signal);
    h.emit("execution_success", h.signal);
    editor.addEventListener("input", () => { h.prompt.value = "changed by a native widget input handler"; });
    editor.dispatchEvent(new Event("input"));
    await Promise.resolve();
    assert.deepEqual(h.staleSignals, [h.gen]);
});

test("A successful restore replaces the last fresh result and does not relabel historical output on a linked edit", async () => {
    let n = 0;
    const h = fixture(async () => ({ prompt_id: n++ ? "history" : "job-a" }));
    await h.api.queuePrompt(0, h.payload);
    h.emit("executed", h.signal);
    h.emit("execution_success", h.signal);
    h.payload.output[2].inputs.recovery_action = "restore_last";
    await h.api.queuePrompt(0, h.payload);
    h.emit("executed", { ...h.signal, prompt_id: "history" });
    h.emit("execution_success", { ...h.signal, prompt_id: "history" });
    h.prompt.value = "post-restore edit";
    h.emit("graphChanged");
    await Promise.resolve();
    assert.equal(h.updates.at(-1).restored, true);
    assert.deepEqual(h.staleSignals, []);
});
