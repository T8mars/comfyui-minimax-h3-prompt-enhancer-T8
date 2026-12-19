import guardTest from "node:test";
import guardAssert from "node:assert/strict";
import * as guard from "../../web/js/completion_recovery_core.mjs";

async function simulateRestore(change, queuedResult, status = {recoverable: true, state: "completed"}) {
    const slot = "t8-h3-restore-race-001";
    const slotWidget = { name: "recovery_slot", value: slot };
    const actionWidget = { name: "recovery_action", value: guard.NORMAL_ACTION };
    const node = {
        id: 42,
        widgets: [slotWidget, actionWidget],
        properties: { [guard.RECOVERY_SLOT_PROPERTY]: slot }
    };
    const graph = node.graph = { _nodes: [node], getNodeById(id) { return this._nodes.find(n => n.id === id); } };
    const context = {node, graph, root: graph, slotWidget, actionWidget};
    const queue = [], notices = [];
    const result = await guard.restoreCompletionResult({
        component: "MiniMaxH3PromptEnhancerT8", node, slotWidget, actionWidget,
        currentRoot: () => context.root,
        fetchFn: async () => ({ok: true, json: async () => {
            change(context);
            return status;
        }}),
        alertFn: message => notices.push(message),
        queuePrompt: async (...args) => {
            queue.push([actionWidget.value, ...args]);
            return queuedResult;
        },
    });
    guardAssert.equal(actionWidget.value, guard.NORMAL_ACTION);
    return {result, queue, notices};
}

for (const [name, change] of [
    ["a different workflow tab became active", c => { c.root = {_nodes: [{id: 42}]}; }],
    ["removed and replaced with the same numeric id", c => { c.graph._nodes = [{id: 42}]; }],
    ["node moved", c => { c.node.graph = {_nodes: [c.node]}; }],
    ["node id changed", c => { c.node.id = 43; }],
    ["slot changed", c => { c.slotWidget.value = "other-h3-slot"; }],
    ["saved slot changed", c => { c.node.properties[guard.RECOVERY_SLOT_PROPERTY] = "other-h3-slot"; }],
    ["action widget replaced", c => { c.node.widgets[1] = {...c.actionWidget}; }]
]) {
    guardTest("H3: do not enqueue a stale restore after " + name, async () => {
        const {queue, result, notices} = await simulateRestore(change);
        guardAssert.equal(queue.length, 0);
        guardAssert.equal(result.queued, false);
        guardAssert.equal(notices.length, 1);
    });
}

guardTest("H3: a rejected queue operation is not a successful restore", async () => {
    const {queue, result, notices} = await simulateRestore(() => {}, false);
    guardAssert.equal(queue.length, 1);
    guardAssert.equal(result.queued, false);
    guardAssert.equal(notices.length, 1);
});

guardTest("H3: string false does not authorize recovery", async () => {
    const {queue, result} = await simulateRestore(() => {}, undefined, { recoverable: "false" });
    guardAssert.equal(result.queued, false);
    guardAssert.equal(queue.length, 0);
});

guardTest("H3: stable node queues exactly once with the restore flag", async () => {
    const {queue, result} = await simulateRestore(() => {});
    guardAssert.equal(result.queued, true);
    guardAssert.deepEqual(queue, [[guard.RESTORE_ACTION, 0, 1, ["42"]]]);
});

guardTest("H3: repair malformed saved slots and preserve valid legacy identifiers", () => {
    const key = guard.RECOVERY_SLOT_PROPERTY;
    for (const old of ["normal", "bad/slot:44", "x".repeat(161), "未保存123456789", 12345678]) {
        const node = { properties: { [key]: old } };
        const widget = {value: "t8-obsolete-slot"};
        const value = guard.ensureUniqueSlot(node, widget);
        guardAssert.match(value, /^[a-zA-Z0-9._:-]{8,160}$/);
        guardAssert.notEqual(value, String(old));
        guardAssert.notEqual(value, "t8-obsolete-slot");
        guardAssert.equal(widget.value, value);
        guardAssert.equal(node.properties[key], value);
        guardAssert.equal(guard.ensureUniqueSlot(node, widget), value);
    }
    for (const id of ["x".repeat(8), "a".repeat(160), "t8-legacy._:001"]) {
        guardAssert.equal(guard.ensureUniqueSlot({}, {value: id}), id);
    }
});

for (const [saved, label, other] of [
    ["normal", "普通增强 / Normal", "Prompt Relay 编排"],
    ["relay", "Prompt Relay 编排", "普通增强 / Normal"]
]) {
    guardTest("H3: queue only for matching saved mode " + saved, async () => {
        const status = {state:"completed", recoverable:true, h3_output_mode:saved};
        const mode = {name:"relay_mode", value:other};
        const add = c => c.node.widgets.push(mode);
        const blocked = await simulateRestore(add, true, status);
        guardAssert.equal(blocked.result.queued, false);
        guardAssert.equal(blocked.queue.length, 0);
        guardAssert.equal(mode.value, other);
        guardAssert.ok(blocked.notices[0].includes(label));
        mode.value = label;
        const ok = await simulateRestore(add, true, status);
        guardAssert.equal(ok.result.queued, true);
        guardAssert.equal(ok.queue.length, 1);
    });
}

for (const switched of [false, true]) {
    guardTest("H3 Image: restore waits for preflight and checks ownership again, switched=" + switched, async () => {
        const slotWidget={name:"recovery_slot",value:"t8-restore-image-9"};
        const actionWidget={name:"recovery_action",value:guard.NORMAL_ACTION};
        const node={id:36,widgets:[slotWidget,actionWidget],properties:{}};
        let root=node.graph={_nodes:[node]};
        let finish, start;
        const started=new Promise(resolve=>{start=resolve;});
        const pending=new Promise(resolve=>{finish=resolve;});
        const actions=[];
        const restore=guard.restoreCompletionResult({
            component:"MiniMaxH3ImagePromptEnhancerT8",node,slotWidget,actionWidget,
            currentRoot:()=>root,
            fetchFn:async()=>({ok:true,json:async()=>({recoverable:true,state:"completed"})}),
            beforeQueue:()=>{start();return pending;},
            queuePrompt:async()=>{actions.push(actionWidget.value);return true;},
        });
        await started;
        const early=actions.length;
        if(switched) root={_nodes:[]};
        finish();
        const result=await restore;
        guardAssert.equal(early,0);
        guardAssert.equal(result.queued,!switched);
        guardAssert.deepEqual(actions,switched?[]:[guard.RESTORE_ACTION]);
        guardAssert.equal(actionWidget.value,guard.NORMAL_ACTION);
    });
}
