import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import vm from "node:vm";

const source = (await readFile(new URL("../../web/js/qwen_image21_prompt_enhancer.js", import.meta.url), "utf8"))
    .replace(/^import\s[\s\S]*?from\s+["'][^"']+["'];\s*$/gm, "")
    .replace(/^export\s+/gm, "").replaceAll("import.meta.url", '"https://example.test/extension.js"');

function harness() {
    const frames = [], queues = []; let next = 10;
    const graph = {
        _nodes: [],
        add(node) { node.id = next++; this._nodes.push(node); },
        remove(node) { this._nodes.splice(this._nodes.indexOf(node), 1); },
    };
    const app = { graph, registerExtension() {}, queuePrompt(...args) { queues.push(JSON.parse(JSON.stringify(args))); } };
    const context = vm.createContext({ app, LiteGraph: { createNode(comfyClass) {
        return { comfyClass, size: [60, 60], mode: 0, setSize(size) { this.size = size; } };
    } }, requestAnimationFrame(fn) { frames.push(fn); } });
    vm.runInContext(source, context);
    const connections = [[], [], [], []];
    const node = { graph, id: 1, mode: 0, pos: [30, 40], size: [480, 700], outputs: connections,
        getOutputNodes(slot) { return connections[slot]; },
        connect(slot, target) { connections[slot].push(target); return { id: 1 }; },
    };
    graph._nodes.push(node);
    return { context, node, frames, queues, graph, connections };
}

test("Qwen Run queues existing text sinks only, never the enhancer or unrelated generation", async () => {
    const { context, node, queues, graph, connections } = harness();
    connections[0].push({ comfyClass: "T8ShowText", id: 6, mode: 0 }, { comfyClass: "ImageOutput", id: 99 });
    connections[1].push({ comfyClass: "T8ShowText", id: 7, mode: 0 });
    await context.queueQwenTextPreview(node);
    assert.deepEqual(queues, [[0, 1, ["6", "7"]]]);
    assert.equal(graph._nodes.length, 1);
});

test("Qwen Run reuses preview through native reroutes and excludes other or muted branches", async () => {
    const { context, node, queues, graph, connections } = harness();
    const preview = { comfyClass: "T8ShowText", id: 11, mode: 0 };
    const other = { comfyClass: "ImageOutput", id: 12, mode: 0 };
    const muted = { type: "Reroute", mode: 2, getOutputNodes: () => [{ comfyClass: "T8ShowText", id: 13, mode: 0 }] };
    const second = { type: "Reroute", mode: 4, getOutputNodes: () => [preview, first] };
    const first = { type: "Reroute", getOutputNodes: () => [second, other] };
    connections[0].push(first, muted);
    connections[1].push(preview);
    await context.queueQwenTextPreview(node);
    assert.deepEqual(queues, [[0, 1, ["11"]]]);
    assert.equal(graph._nodes.length, 1);
});

test("Qwen Run creates and reuses one connected prompt preview without covering another node", async () => {
    const { context, node, queues, graph, connections } = harness();
    graph._nodes.push({ pos: [575, 50], size: [500, 250] });
    connections[0].push({ comfyClass: "T8ShowText", id: 8, mode: 2 });
    connections[1].push({ comfyClass: "T8ShowText", id: 9, mode: 0 });
    await context.queueQwenTextPreview(node);
    await context.queueQwenTextPreview(node);
    assert.deepEqual(queues, [[0, 1, ["9", "10"]], [0, 1, ["10", "9"]]]);
    assert.equal(graph._nodes.length, 3);
    assert.equal(connections[0][1].id, 10);
    assert.ok(connections[0][1].pos[1] >= 300);
});

test("Qwen places its preview in the first clear vertical gap independent of graph node order", async () => {
    const nearby = [{ pos: [565, 30], size: [500, 110] }, { pos: [565, 220], size: [500, 160] }];
    const remote = { pos: [565, 1850], size: [500, 250] };
    for (const occupants of [[remote], [...nearby, remote], [remote, ...nearby.slice().reverse()]]) {
        const { context, node, graph, connections } = harness();
        graph._nodes.push(...occupants);
        await context.queueQwenTextPreview(node);
        assert.equal(connections[0][0].pos[1], occupants.length === 1 ? 40 : 426);
    }
});

test("Qwen Run never queues all outputs when preview wiring fails", async () => {
    const { context, node, queues, graph } = harness();
    node.connect = () => null;
    await assert.rejects(context.queueQwenTextPreview(node), /无法连接/);
    assert.deepEqual(queues, []);
    assert.equal(graph._nodes.length, 1);
});

function nativeLinks(graph, ...wires) {
    graph.links = new Map(wires.map(([origin_id, origin_slot, target_id, target_slot], id) =>
        [id, { origin_id, origin_slot, target_id, target_slot }]));
    return [...graph.links.values()];
}

const nativePreview = (id, mode = 0) => ({ id, mode, type: "T8ShowText", inputs: [{ name: "text", type: "STRING" }] });

test("Qwen Run uses qualified nested preview IDs and exact external input ports", async () => {
    const { context, node, graph, queues } = harness();
    const child = { _nodes: [nativePreview(4), nativePreview(5)] };
    const [own, unrelated] = nativeLinks(child, ["input", 0, 4, 0], ["input", 1, 5, 0]);
    child.inputNode = { slots: [{ getLinks: () => [own] }, { getLinks: () => [unrelated] }] };
    const middle = { _nodes: [{ id: 3, subgraph: child }] };
    const [through] = nativeLinks(middle, ["input", 0, 3, 0]);
    middle.inputNode = { slots: [{ getLinks: () => [through] }] };
    graph._nodes.push({ id: 2, subgraph: middle }, nativePreview(7));
    nativeLinks(graph, [node.id, 0, 2, 0], [node.id, 1, 7, 0]);
    context.app.graphToPrompt = () => { throw new Error("Do not pre-serialize or run queued widget controls"); };

    await context.queueQwenTextPreview(node);

    assert.deepEqual(queues, [[0, 1, ["2:3:4", "7"]]]);
    assert.equal(graph._nodes.length, 3);
});

test("Qwen follows only its own native wrapper pass-through output", async () => {
    const { context, node, graph, queues } = harness();
    const child = { outputNode: { id: "output" } };
    const [internal] = nativeLinks(child, ["input", 0, "output", 0]);
    child.inputNode = { slots: [{ getLinks: () => [internal] }] };
    graph._nodes.push({ id: 2, subgraph: child }, nativePreview(4), nativePreview(5));
    nativeLinks(graph, [node.id, 0, 2, 0], [2, 0, 4, 0], [2, 1, 5, 0]);

    await context.queueQwenTextPreview(node);

    assert.deepEqual(queues, [[0, 1, ["4"]]]);
});

test("Qwen follows the selected native STRING bypass input, not another same-type cable", async () => {
    const { context, node, graph } = harness();
    const string = { type: "STRING" }, choice = { type: "COMBO" };
    const bypass = { id: 2, type: "StringNode", mode: 4, inputs: [string, choice, string], outputs: [string] };
    graph._nodes.push(bypass, nativePreview(4));
    nativeLinks(graph, [node.id, 0, 2, 2], [2, 0, 4, 0]);
    assert.deepEqual([...context.collectNativeTextPreviews(node, graph).previews], []);
    nativeLinks(graph, [node.id, 0, 2, 0], [2, 0, 4, 0]);
    assert.deepEqual([...context.collectNativeTextPreviews(node, graph).previews], ["4"]);
});

test("Qwen refresh coalesces once and does not replace a manual height", () => {
    const { context, node, frames } = harness();
    let minimum = 820;
    node.computeSize = () => [480, minimum];
    node.setSize = size => { node.size = size; };
    for (let i = 0; i < 20; i++) context.resizeNode(node);
    assert.equal(frames.length, 1);
    frames.shift()(); assert.equal(node.size[1], 820);
    minimum = 800; context.resizeNode(node); frames.shift()(); assert.equal(node.size[1], 800);
    node.size[1] = 1050; context.resizeNode(node); frames.shift()(); assert.equal(node.size[1], 1050);
});
