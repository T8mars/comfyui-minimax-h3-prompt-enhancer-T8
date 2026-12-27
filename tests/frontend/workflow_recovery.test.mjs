import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";
import { ensureBoundSlot, recoveryTarget, restoreCompletionResult, RECOVERY_SLOT_PROPERTY as SLOT } from "../../web/js/completion_recovery_core.mjs";

function add(graph, properties = {}) {
    const node = { graph, properties: { ...properties }, widgets: [{ name: "recovery_slot", value: "" }] };
    graph._nodes.push(node);
    return node;
}

test("copies in a graph and a subgraph do not rotate the original checkpoint", () => {
    const child = { _nodes: [] };
    const root = { id: "workflow-A", _nodes: [], subgraphs: new Map([["scene", child]]) };
    const original = add(root);
    const saved = { properties: { keep: true } };
    const slot = ensureBoundSlot(original, root, saved);
    assert.ok(slot);
    assert.equal(saved.properties[SLOT], slot);
    assert.equal(saved.properties.keep, true);
    const copy = add(root, saved.properties);
    const nested = add(child, saved.properties);
    const slots = [slot, ensureBoundSlot(copy, root), ensureBoundSlot(nested, root)];
    assert.equal(new Set(slots).size, 3);
    assert.equal(ensureBoundSlot(original, root), slot);
    assert.equal(ensureBoundSlot(nested, root), nested.properties[SLOT]);
    root._nodes = [];
    const reloaded = add(root, saved.properties);
    assert.equal(ensureBoundSlot(reloaded, root), slot);
    root.id = "workflow-B";
    const changed = ensureBoundSlot(reloaded, root);
    assert.notEqual(changed, slot);
    assert.equal(ensureBoundSlot(reloaded, root), changed);
});

async function yue() {
    const js = await readFile(new URL("../../web/js/yue2_prompt_enhancer.js", import.meta.url), "utf8");
    let extension;
    vm.runInNewContext(js.replace(/^import .*;$/gm, "").replace(/^export /gm, ""), {
        app: { registerExtension: ext => { extension = ext; } },
    });
    class Music {}
    await extension.beforeRegisterNodeDef(Music, { name: "YuE2MusicPromptEnhancerT8" });
    const node = new Music();
    node.widgets = [
        { name: "music_idea", value: "restore_last" },
        { name: "recovery_slot", value: "slot-123456" },
        { name: "recovery_action", value: "restore_last" },
        { name: "abc_source", value: "Compose" },
    ];
    node.t8Yue2UI = {
        widgets: node.widgets,
        field: key => node.widgets.find(w => w.name === key),
        refresh() {},
    };
    return node;
}

test("YuE2 restore reaches the current queue but is not saved or replayed", async () => {
    const node = await yue();
    const data = { properties: {}, widgets_values: node.widgets.map(w => w.value), widgets_values_named: {} };
    node.onSerialize(data);
    assert.equal(node.widgets[2].value, "restore_last");
    assert.equal(data.widgets_values_named.recovery_action, "normal");
    assert.deepEqual(data.widgets_values, ["restore_last", "slot-123456", "normal", "Compose"]);
    const saved = data.properties.t8_yue2_widgets_v1;
    assert.equal(saved.recovery_action, "normal");
    assert.equal(saved.music_idea, "restore_last");
    saved.recovery_action = "restore_last"; // workflow created before this fix
    node.onConfigure(data);
    assert.equal(node.widgets[2].value, "normal");
    assert.equal(node.widgets[3].value, "Compose");
});

test("YuE2 skips positional checkpoint writes when the host omits hidden widgets", async () => {
    const node = await yue();
    const data = { properties: {}, widgets_values: ["restore_last", "Compose", "button"] };
    node.onSerialize(data);
    assert.deepEqual(data.widgets_values, ["restore_last", "Compose", "button"]);
    assert.equal(data.properties.t8_yue2_widgets_v1.recovery_action, "normal");
});

test("Seedance and Music 3 reset temporary commands without changing legacy saved arrays", async () => {
    const core = await import("../../web/js/completion_recovery_core.mjs");
    const js = await readFile(new URL("../../web/js/completion_recovery_ui.mjs", import.meta.url), "utf8");
    const root = { id: "workflow-A", _nodes: [] };
    const env = { ...core, app: { rootGraph: root } };
    vm.runInNewContext(js.replace(/^import [^;]+;/gm, "").replace(/^export /gm, ""), env);
    for (const id of ["Seedance20PromptEnhancerT8", "MiniMaxMusic3PromptEnhancerT8"]) {
        const original = add(root);
        const action = { name: "recovery_action", value: "normal" };
        original.widgets.push(action);
        original.addWidget = () => ({ options: {} });
        original.onConfigure = () => { action.value = "off"; };
        original.onSerialize = data => { data.widgets_values = ["legacy", 42]; };
        env.addCompletionRecoveryButton(original, id);
        original.onAdded();
        original.onConfigure({});
        assert.equal(action.value, "normal");
        const data = {};
        original.onSerialize(data);
        assert.deepEqual(data.widgets_values, ["legacy", 42]);
        assert.ok(data.properties[SLOT]);
        assert.equal(data.properties[SLOT], original.widgets[0].value);
    }
});

test("flattened subgraph instances serialize separately but never change the template slot", () => {
    const scene = { _nodes: [] };
    const root = { id: "scene", _nodes: [{ id: 10, subgraph: scene }] };
    const node = add(scene);
    node.id = 9;
    const base = ensureBoundSlot(node, root);
    const control = node.widgets[0];
    const first = control.serializeValue({ id: "10:9" });
    const second = control.serializeValue({ id: "20:9" });
    assert.notEqual(first, second);
    assert.equal(control.value, base);
    assert.equal(control.serializeValue({ id: 9 }), base);
    assert.deepEqual(recoveryTarget(node, root, base), { id: "10:9", slot: first });
    root._nodes.push({ id: 20, subgraph: scene });
    assert.throws(() => recoveryTarget(node, root, base), /unique subgraph/);
    assert.equal(control.serializeValue({ id: "9:" + "1".repeat(161) }), "");
    assert.equal(node.properties[SLOT], base);
});

test("restore addresses the same nested instance and aborts if a second host appears while checking", async () => {
    const scene = { _nodes: [] }, group = { _nodes: [{ id: 20, subgraph: scene }] };
    const root = { id: "workflow", _nodes: [{ id: 10, subgraph: group }] };
    const node = add(scene);
    node.id = 9;
    ensureBoundSlot(node, root);
    const actionWidget = { name: "recovery_action", value: "normal" };
    node.widgets.push(actionWidget);
    const slotWidget = node.widgets[0], requests = [], queued = [];
    const restore = (change) => restoreCompletionResult({
        node, component: "YuE2MusicPromptEnhancerT8", slotWidget, actionWidget, currentRoot: () => root,
        fetchFn: async url => {
            requests.push(decodeURIComponent(url.split("/").at(-1)));
            change?.();
            return { ok: true, json: async () => ({ recoverable: true }) };
        },
        queuePrompt: (position, batches, targets) => queued.push([targets, actionWidget.value]),
    });
    assert.equal((await restore()).queued, true);
    assert.equal(requests[0], slotWidget.serializeValue({ id: "10:20:9" }));
    assert.deepEqual(queued, [[["10:20:9"], "restore_last"]]);
    assert.equal((await restore(() => root._nodes.push({ id: 30, subgraph: group }))).queued, false);
    assert.equal((await restore()).queued, false);
    assert.equal(queued.length, 1);
    assert.equal(requests.length, 2);
    assert.equal(actionWidget.value, "normal");
});
