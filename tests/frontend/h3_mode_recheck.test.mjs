import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";
import * as widgets from "../../web/js/widget_state.mjs";
import * as recovery from "../../web/js/completion_recovery_core.mjs";
import * as strata from "../../web/js/strata_ui.mjs";
import { ensureWorkflowOwner, ensureAcrossGraphs } from "../../web/js/h3_image_ui.mjs";
import { directionalSkillId, directionalSkillLabel, isDirectionalSkillEnabled } from "../../web/js/h3_directional_skill_ui.mjs";
import { qualityLabel, creationLabel } from "../../web/js/h3_quality_ui.mjs";

import * as previewAPI from "../../web/js/h3_text_preview.mjs";

const ID = "MiniMaxH3PromptEnhancerT8";
const GGUF = "本地 GGUF（llama.cpp / Qwen，离线）";
const WORKSHOP = "贞贞的AI工坊（图片/视频）";
const OPENAI = "OpenAI兼容接口（备用）";
const RELAY = "Prompt Relay 编排";
const NORMAL = "普通增强 / Normal";
const slot = recovery.RECOVERY_SLOT_PROPERTY;
const get = (n, key) => n.widgets.find(w => w.name === key);
const visible = (n, key) => !get(n, key).hidden;
const blank = () => {};
const root = id => ({ id, _nodes: [], change() {} });

async function load(file, globals) {
    const src = await readFile(new URL("../../web/js/" + file, import.meta.url), "utf8");
    const body = src.replace(/^import\s[\s\S]*?from\s+["'][^"']+["'];\s*$/gm, "")
        .replace(/^export\s+/gm, "").replaceAll("import.meta.url", '"file:///extension.js"');
    const ctx = vm.createContext(globals);
    vm.runInContext(body, ctx, { filename: file });
    return ctx;
}

// Use the real H3 and Strata registration hooks, not a copy of their visibility logic.
async function harness(bridgeFirst = false) {
    const frames = [], extensions = [];
    const app = { registerExtension(ext) { extensions.push(ext); } };
    const host = { app, requestAnimationFrame(fn) { frames.push(fn); } };
    const buttons = await load("completion_recovery_ui.mjs", { ...host, ...recovery });
    const ui = await load("minimax_h3_prompt_enhancer.js", {
        ...host, ...widgets, ...recovery, ...previewAPI, ensureWorkflowOwner, ensureAcrossGraphs,
        addCompletionRecoveryButton: buttons.addCompletionRecoveryButton,
        document: { createElement: () => ({ style: {}, dataset: {}, append() {}, addEventListener() {} }) },
        addCaseTemplateUI: blank, serializedCaseTemplateValue: (_, w) => w.value,
        addQualityUI: blank, qualityLabel, creationLabel,
        addDirectionalSkillUI: blank, directionalSkillId, directionalSkillLabel, isDirectionalSkillEnabled,
        addOfficialPresetUI: blank, openLlamaCppPythonWheels: blank, copyLocalModelDirectory: blank,
    });
    await load("strata_bridge_ui.js", { ...host, ...strata });
    const names = [...vm.runInContext("SERIALIZED_WIDGET_NAMES", ui)];
    class Node {
        constructor() {
            this.properties = {};
            this.inputs = [];
            this.size = [600, 1000];
            this.widgets = [...names, "recovery_slot", "recovery_action"].map(name =>
                ({ name, value: "", type: "combo", visibility: {} }));
            this.onNodeCreated();
        }
        addWidget(type, name, value, callback, options) {
            const w = { name, type, value, callback, options };
            this.widgets.push(w);
            return w;
        }
        addDOMWidget(name, type, element, options) {
            const w = this.addWidget(type, name, "", null, options);
            w.element = element;
            return w;
        }
        setDirtyCanvas() {}
        computeSize() { return [600, this.widgets.filter(w => !w.hidden).length * 24]; }
        setSize(size) { this.size = size; }
        onConfigure(data) {
            this.properties = { ...data.properties };
            data.widgets_values.forEach((value, index) => { this.widgets[index].value = value; });
        }
        save() {
            const data = { properties: { ...this.properties } };
            this.onSerialize(data);
            return data;
        }
    }
    for (const ext of bridgeFirst ? extensions.reverse() : extensions) {
        await ext.beforeRegisterNodeDef(Node, { name: ID });
    }
    function flush() {
        let remaining = 100;
        while (frames.length && remaining--) frames.shift()();
        assert.equal(frames.length, 0);
    }
    function mount(graph, saved, owner = graph) {
        app.rootGraph = owner;
        const n = new Node();
        n.graph = graph;
        graph._nodes.push(n);
        n.onAdded();
        if (saved) n.onConfigure(structuredClone(saved));
        flush();
        return n;
    }
    return { mount, flush, extensions, app, ui, buttons };
}

for (const bridgeFirst of [false, true]) for (const early of [false, true]) {
    test("H3 mode switching: bridgeFirst=" + bridgeFirst + ", callbackBeforeCommit=" + early, async () => {
        const { mount, flush } = await harness(bridgeFirst);
        const n = mount(root("workflow-a"));
        function select(name, value) {
            const w = get(n, name);
            if (!early) w.value = value;
            w.callback(value);
            w.value = value;
            flush();
        }
        select("api_mode", WORKSHOP);
        assert.ok(visible(n, "ai_workshop_model"));
        select("ai_workshop_model", "Custom（自定义）");
        assert.ok(visible(n, "custom_model"));
        select("api_mode", GGUF);
        assert.ok(!visible(n, "ai_workshop_model") && !visible(n, "custom_model"));
        assert.ok(visible(n, "local_model") && visible(n, "local_mmproj"));
        select("api_mode", OPENAI);
        assert.ok(visible(n, "custom_model") && visible(n, "openai_base_url"));
        assert.ok(!n.t8ApiKeySecureWidget.element.hidden);
        select("api_mode", strata.STRATA_API_MODE);
        assert.ok(!n.t8StrataNoticeWidget.hidden);
        assert.ok(n.t8ApiKeySecureWidget.hidden);
        select("api_mode", GGUF);
        assert.ok(n.t8StrataNoticeWidget.hidden);
        assert.ok(visible(n, "local_model") && visible(n, "local_mmproj"));
        for (const value of [RELAY, NORMAL, RELAY]) {
            select("relay_mode", value);
            for (const field of ["relay_event_count", "relay_duration_seconds", "relay_time_ranges"]) {
                assert.equal(visible(n, field), value === RELAY);
            }
        }
        get(n, "local_model").value = "example.gguf";
        const copy = mount(root("workflow-a"), n.save());
        assert.equal(copy.save().widgets_values.length, 38);
        assert.equal(get(copy, "local_model").value, "example.gguf");
        assert.equal(get(copy, "relay_mode").value, RELAY);
        assert.ok(visible(copy, "relay_event_count"));
    });
}

test("H3 recovery survives same-workflow reload; duplicates and unattested legacy slots start fresh", async () => {
    const { mount } = await harness();
    const a = mount(root("workflow-a"));
    const saved = a.save();
    const original = saved.properties[slot];
    assert.ok(original);
    assert.equal(mount(root("workflow-a"), saved).save().properties[slot], original);
    const b = mount(root("workflow-b"), saved);
    assert.notEqual(get(b, "recovery_slot").value, original);
    assert.equal(b.save().properties[slot], get(b, "recovery_slot").value);
    const legacy = { widgets_values: saved.widgets_values.slice(0, 22), properties: { [slot]: original } };
    const migrated = mount(root("workflow-c"), legacy).save();
    assert.notEqual(migrated.properties[slot], original);
    assert.equal(migrated.widgets_values.length, 38);
    assert.equal(mount(root("workflow-c"), migrated).save().properties[slot], migrated.properties[slot]);
});

test("H3 sibling subgraphs cannot restore another node's result", async () => {
    const { mount } = await harness();
    const main = root("workflow"), a = root("a"), b = root("b");
    main.subgraphs = new Map([["a", a], ["b", b]]);
    const saved = mount(a, null, main).save();
    assert.notEqual(mount(b, saved, main).save().properties[slot], saved.properties[slot]);
});

// Pass 2: a shared Strata route must temporarily mask, not replace, H3's
// own provider state. Use real callbacks for both ends of the connection.
async function sharedRoute(bridgeFirst) {
    const { mount, flush, extensions } = await harness(bridgeFirst);
    const graph = { ...root("shared-mode"), events: new EventTarget() };
    const n = mount(graph);
    const provider = { name: "provider", value: "Strata" };
    class Config {
        comfyClass = "T8LLMProviderConfig";
        widgets = [provider];
        addWidget(...args) { return n.addWidget.apply(this, args); }
    }
    await extensions.find(e => e.name === "T8.StrataBridgeUI")
        .beforeRegisterNodeDef(Config, { name: "T8LLMProviderConfig" });
    const config = new Config();
    config.graph = graph;
    graph._nodes.push(config);
    graph.links = new Map([[10, { origin_id: 2 }]]);
    graph.getNodeById = id => id === 2 ? config : null;
    config.onNodeCreated();
    config.onAdded();
    const port = { name: "provider_config", link: null };
    n.inputs.push(port, { name: "api_key", link: 12 });
    function connect(link) {
        port.link = link;
        n.onConnectionsChange();
        flush();
    }
    function select(widget, value) {
        widget.callback(value);
        widget.value = value;
        flush();
    }
    return { n, flush, connect, mode: value => select(get(n, "api_mode"), value),
        route: value => select(provider, value) };
}

for (const first of [false, true]) {
    test("pass2: H3 shared Strata masks key and OpenAI controls, bridgeFirst=" + first, async () => {
        const { n, connect, mode, route } = await sharedRoute(first);
        mode(OPENAI);
        connect(10);
        assert.ok(!n.t8StrataNoticeWidget.hidden);
        assert.ok(n.t8ApiKeySecureWidget.hidden && n.t8ApiKeySecureWidget.element.hidden);
        assert.ok(!visible(n, "openai_base_url") && !visible(n, "custom_model"));
        route("OpenAI Compatible");
        assert.ok(!n.t8ApiKeySecureWidget.element.hidden);
        assert.ok(visible(n, "openai_base_url") && visible(n, "custom_model"));
        assert.equal(n.inputs[1].link, 12);
    });

    test("pass2: H3 Advanced does not expose GGUF during shared Strata, bridgeFirst=" + first, async () => {
        const { n, connect, mode, flush } = await sharedRoute(first);
        mode(OPENAI);
        connect(10);
        mode(GGUF);
        get(n, "local_model").value = "retained.gguf";
        get(n, "⚙️ 高级选项（可选）").callback();
        flush();
        assert.ok(visible(n, "reference_context") && visible(n, "constraints"));
        assert.ok(!visible(n, "local_model") && !visible(n, "local_mmproj") && !visible(n, "local_context_size"));
        connect(null);
        assert.ok(visible(n, "local_model") && visible(n, "local_mmproj") && visible(n, "local_context_size"));
        assert.ok(!visible(n, "openai_base_url") && !visible(n, "custom_model"));
        assert.equal(get(n, "local_model").value, "retained.gguf");
        assert.equal(n.size[1], n.computeSize()[1]);
    });

    test("pass2: shared Strata preserves H3 native and converted model types, bridgeFirst=" + first, async () => {
        const { n, connect, mode, flush } = await sharedRoute(first);
        mode(GGUF);
        const model = get(n, "local_model");
        const projector = get(n, "local_mmproj");
        Object.assign(model, { origType: "combo", type: "converted-widget", hidden: true });
        n.inputs.push({ name: "local_model", link: 23 });
        connect(10);
        assert.equal(model.type, "converted-widget");
        assert.equal(projector.type, "combo"); // Vue must not gain another socket
        n.inputs[2].link = null;
        delete model.origType;
        Object.assign(model, { type: "combo", hidden: false });
        n.onConnectionsChange();
        flush();
        assert.ok(model.hidden);
        connect(null);
        assert.equal(model.type, "combo");
        assert.ok(!model.hidden);
    });

    test("pass2: H3 31-field reload under shared Strata restores cloud fallback, bridgeFirst=" + first, async () => {
        const { n, connect, mode, flush } = await sharedRoute(first);
        mode(OPENAI);
        get(n, "custom_model").value = "saved-cloud-model";
        const old = { widgets_values: n.save().widgets_values.slice(0, 31) };
        mode(GGUF);
        connect(10);
        n.onConfigure(old);
        flush();
        assert.ok(!visible(n, "openai_base_url") && !visible(n, "custom_model"));
        connect(null);
        assert.ok(visible(n, "openai_base_url") && visible(n, "custom_model"));
        assert.ok(!visible(n, "local_model"));
        assert.equal(n.save().widgets_values[13], "saved-cloud-model");
        assert.equal(n.save().widgets_values.length, 38);
    });
}

// Pass 3: changes to an upstream route do not always involve a socket event.
for (const first of [false, true]) {
    test("pass3: H3 shared config mute and bypass behind Reroute, bridgeFirst=" + first, async () => {
        const { n, connect, mode, flush } = await sharedRoute(first);
        const graph = n.graph, source = graph.getNodeById(2);
        const relay = { type: "Reroute", inputs: [{ link: 10 }] };
        graph.links.set(11, { origin_id: 3 });
        graph.getNodeById = id => id === 3 ? relay : id === 2 ? source : null;
        mode(GGUF);
        connect(11);
        function change(item, value) {
            item.mode = value;
            graph.events.dispatchEvent(new CustomEvent("node:property:changed", { detail: { property: "mode", node: item } }));
            flush();
        }
        for (const disabled of [2, 4]) {
            change(source, disabled);
            assert.ok(n.t8StrataNoticeWidget.hidden && visible(n, "local_model"));
            change(source, 0);
            assert.ok(!n.t8StrataNoticeWidget.hidden && !visible(n, "local_model"));
        }
        change(relay, 2);
        assert.ok(visible(n, "local_model"));
        change(relay, 4); // passthrough still reaches the provider
        assert.ok(!visible(n, "local_model"));
        assert.equal(n.inputs[0].link, 11);
    });

    test("pass3: H3 tracks upstream removal, re-add and reload, bridgeFirst=" + first, async () => {
        const { n, connect, mode, flush } = await sharedRoute(first);
        const source = n.graph.getNodeById(2);
        mode(OPENAI);
        connect(10);
        source.onRemoved(); // simulator still returns the removed node until the host unlinks it
        flush();
        assert.ok(visible(n, "custom_model"));
        source.onAdded();
        flush();
        assert.ok(!visible(n, "custom_model"));
        get(source, "provider").value = "OpenAI Compatible";
        source.onConfigure({});
        flush();
        assert.ok(visible(n, "custom_model"));
    });

    test("pass3: deferred H3 layout preserves edits made after configure, bridgeFirst=" + first, async () => {
        const { n, mode, flush } = await sharedRoute(first);
        mode(GGUF);
        get(n, "local_model").value = "saved.gguf";
        get(n, "prompt").value = "saved prompt";
        const saved = n.save();
        n.onConfigure(saved);
        assert.equal(get(n, "local_model").value, "saved.gguf");
        get(n, "prompt").value = "new prompt";
        get(n, "local_model").value = "new.gguf";
        mode(OPENAI);
        flush();
        const after = n.save();
        assert.equal(after.widgets_values[0], "new prompt");
        assert.equal(after.widgets_values[11], OPENAI);
        assert.equal(after.widgets_values[22], "new.gguf");
        assert.ok(visible(n, "custom_model"));
        assert.equal(after.properties[slot], saved.properties[slot]);
    });
}

// Pass 4: the host can insert extension controls before a saved field. The
// catalog is asynchronous; it is not a safe source for positional recovery.
for (const first of [false, true]) {
    test("pass4: legacy GGUF reload keeps the template before the catalog arrives, bridgeFirst=" + first, async () => {
        const { mount, flush } = await harness(first);
        const n = mount(root("legacy-gguf"));
        const file = new URL("../../example_workflows/minimax_h3_prompt_enhancer_example.json", import.meta.url);
        const graph = JSON.parse(await readFile(file, "utf8"));
        const values = graph.nodes.find(node => node.type === ID).widgets_values.slice(0, 31);
        values[11] = GGUF;
        values[22] = "selected-model.gguf";
        values[23] = "selected-vision.gguf";
        n.widgets.unshift({ name: "extra action", type: "button", serialize: false });
        n.onConfigure({ widgets_values: values });
        assert.equal(get(n, "case_template").value, values[10]);
        assert.equal(get(n, "local_model").value, values[22]);
        flush();
        const saved = n.save();
        assert.equal(saved.widgets_values.length, 38);
        assert.equal(saved.widgets_values_named.case_template, values[10]);
        assert.ok(visible(n, "local_model") && visible(n, "local_mmproj"));

        const index = n.widgets.indexOf(get(n, "case_template"));
        [n.widgets[index], n.widgets[22]] = [n.widgets[22], n.widgets[index]];
        n.onConfigure(saved);
        assert.equal(get(n, "case_template").value, values[10]);
        assert.deepEqual(n.widgets.filter(w => String(w.value).endsWith(".gguf")).map(w => w.name).sort(),
            ["local_mmproj", "local_model"]);
        flush();
        assert.equal(n.save().widgets_values[10], values[10]);
    });

    test("pass4: a template chosen right after load survives label conversion, bridgeFirst=" + first, async () => {
        const { mount, flush } = await harness(first);
        const n = mount(root("template-edit"));
        const entry = get(n, "case_template");
        const saved = n.save();
        saved.widgets_values[10] = "old-id";
        saved.widgets_values_named.case_template = "old-id";
        n.t8RestoreCaseTemplate = value => { if (value === "old-id") entry.value = "Old label"; };
        n.onConfigure(saved);
        entry.value = "New label";
        flush();
        assert.equal(entry.value, "New label");
    });
}

// Pass 5: converted STRING widgets may be omitted, not just saved as null.
// Use the same linked node and the shipped field orders for both variants.
for (const first of [false, true]) {
    test("pass5: omitted linked prompt matches null across GGUF reloads, bridgeFirst=" + first, async () => {
        const { n, connect, flush } = await sharedRoute(first);
        const fixtures = [
            "minimax_h3_prompt_enhancer_example", "h3_prompt_relay_example",
            "directional_cinematic_gunfight_comparison", "combat_camera_h3",
        ];
        const prompt = { name: "prompt", link: 0 };
        n.inputs.push(prompt);
        const layouts = new Set();
        for (const name of fixtures) {
            const file = new URL("../../example_workflows/" + name + ".json", import.meta.url);
            const graph = JSON.parse(await readFile(file, "utf8"));
            const values = graph.nodes.find(node => node.type === ID).widgets_values;
            layouts.add(values.length);
            values[0] = null;
            values[11] = GGUF;
            values[22] = "model.gguf";
            values[23] = "vision.gguf";
            n.onConfigure({ inputs: [prompt], widgets_values: values });
            flush();
            const expected = n.save().widgets_values;
            connect(10);
            const omitted = Object.freeze(values.slice(1));
            n.onConfigure({ inputs: [prompt], widgets_values: omitted });
            assert.equal(get(n, "local_model").value, values[22], name + " before first frame");
            assert.equal(get(n, "local_mmproj").value, values[23]);
            flush();
            assert.ok(!visible(n, "local_model"));
            connect(null);
            assert.ok(visible(n, "local_model") && visible(n, "local_mmproj"));
            const saved = n.save();
            assert.deepEqual(saved.widgets_values, expected, name);
            assert.equal(saved.widgets_values_named.prompt, null);
            assert.equal(saved.widgets_values_named.api_mode, GGUF);
            assert.equal(prompt.link, 0);
        }
        assert.deepEqual([...layouts], [31, 35, 36, 38]);
    });
}

test("pass5: only an omitted connected prompt gets a placeholder, not a task-like literal", async () => {
    const { mount } = await harness();
    const full = mount(root("source")).save().widgets_values;
    full[0] = "T2VA";
    full[1] = "Hybrid";
    full[2] = 12;
    full[11] = GGUF;
    full[22] = "local.gguf";
    const values = full.slice(0, 35); // also the size of a 36-field layout missing its prompt
    const open = (inputs, widgets_values) => mount(root("saved"), { inputs, widgets_values }).save().widgets_values;
    const linked = [{ name: "converted", widget: { name: "prompt" }, link: 9 }];
    assert.equal(open(linked, values)[0], "T2VA");
    const missing = full.slice(1);
    assert.equal(open([{ name: "prompt", link: null }], missing)[0], "Hybrid");
    assert.equal(open(linked, missing)[0], null);
    assert.equal(open(linked, missing)[22], "local.gguf");
});

// Pass 6: a host that strips linked STRING widgets can omit several fields.
// The connected values themselves are unknown until execution.
for (const first of [false, true]) {
    test("pass6: linked text omissions keep GGUF, seed and Relay in their slots, bridgeFirst=" + first, async () => {
        const { mount } = await harness(first);
        const fields = new Map([[0, "prompt"], [14, "reference_context"], [15, "constraints"],
            [16, "api_key"], [17, "reference_template"], [34, "relay_time_ranges"]]);
        for (const name of ["minimax_h3_prompt_enhancer_example", "h3_prompt_relay_example",
            "directional_cinematic_gunfight_comparison", "combat_camera_h3"]) {
            const file = new URL("../../example_workflows/" + name + ".json", import.meta.url);
            const graph = JSON.parse(await readFile(file, "utf8"));
            const values = graph.nodes.find(node => node.type === ID).widgets_values;
            values[11] = GGUF;
            values.splice(14, 4, "context", "constraints", "placeholder", "template");
            values.splice(20, 4, 444, "fixed", "main.gguf", "vision.gguf");
            const groups = [[14, 15], [0, 14, 15, 17], [0, 14, 15, 16, 17]];
            if (values.length >= 35) groups.push([34], [...fields.keys()]);
            const retained = mount(root("plain"), { widgets_values: values }).save().widgets_values;
            for (const group of groups) {
                const inputs = group.map(i => ({ name: fields.get(i), link: i }));
                const open = widgets_values => mount(root("linked-" + name), { inputs, widgets_values }).save();
                const canonical = open(values.map((v, i) => group.includes(i) ? null : v));
                const compact = open(values.filter((_, i) => !group.includes(i)));
                assert.deepEqual(compact.widgets_values, canonical.widgets_values, name + ": " + group);
                assert.equal(compact.widgets_values_named.seed, 444);
                assert.equal(compact.widgets_values_named.local_model, "main.gguf");
                assert.equal(compact.widgets_values_named.local_mmproj, "vision.gguf");
                // A normal file can keep dormant values under the same links.
                assert.deepEqual(open(values).widgets_values, retained, name + " retained values");
            }
        }
    });
}

// A mixed host may retain null for some linked widgets and omit the rest.
for (const first of [false, true]) {
    test("pass7: mixed null and omitted text links preserve GGUF and cloud state, bridgeFirst=" + first, async () => {
        const { mount } = await harness(first);
        const fields = new Map([[0, "prompt"], [14, "reference_context"], [15, "constraints"],
            [16, "api_key"], [17, "reference_template"]]);
        const properties = { t8_openai_provider_state: { base_url: "http://127.0.0.1:8080/v1", model_id: "cloud-model" } };
        for (const name of ["minimax_h3_prompt_enhancer_example", "h3_prompt_relay_example",
            "directional_cinematic_gunfight_comparison", "combat_camera_h3"]) {
            const file = new URL("../../example_workflows/" + name + ".json", import.meta.url);
            const graph = JSON.parse(await readFile(file, "utf8"));
            const values = graph.nodes.find(node => node.type === ID).widgets_values;
            values[11] = GGUF;
            values.splice(14, 4, "context", "constraints", "placeholder", "template");
            values.splice(20, 4, 444, "fixed", "main.gguf", "vision.gguf");
            for (const [links, omit] of [[[14, 15], [14]], [[0, 14, 16, 17], [0, 17]], [[15, 16, 17], [15, 16]]]) {
                const inputs = links.map(i => ({ name: fields.get(i), link: i }));
                const load = widgets_values => mount(root("mixed"), { inputs, properties, widgets_values }).save();
                const full = values.map((v, i) => links.includes(i) ? null : v);
                const expected = load(full);
                const got = load(full.filter((_, i) => !omit.includes(i)));
                assert.deepEqual(got.widgets_values, expected.widgets_values, name + ": " + omit);
                assert.deepEqual(got.properties.t8_openai_provider_state, properties.t8_openai_provider_state);
            }
        }
    });
}

async function previewHarness() {
    const { mount, app, ui, buttons } = await harness();
    const graph = root("root-preview");
    graph.getNodeById = id => graph._nodes.find(n => n.id === id);
    graph.add = n => { n.graph = graph; graph._nodes.push(n); };
    graph.remove = n => graph._nodes.splice(graph._nodes.indexOf(n), 1);
    const node = mount(graph);
    Object.assign(node, { id: 9, pos: [0, 0], mode: 0, outputs: [{}, {}] });
    const targets = [[], []], calls = [], notices = [];
    const text = id => ({id, graph, type: "T8ShowText", mode: 0, pos:[0,0], size:[440,220]});
    const api = ui.api = {fetchApi:async () => ({ok:true,json:async () => ({queue_running:[],queue_pending:[]})})};
    ui.LiteGraph = { createNode: type => type === "T8ShowText" ? text(22) : null };
    ui.window = buttons.window = { alert: message => notices.push(message) };
    buttons.api = { fetchApi: async path => {
        assert.match(path, /^\/t8-prompt-enhancer\/completion-recovery\/MiniMaxH3PromptEnhancerT8\/[^/]+$/);
        return { ok:true, json: async () => ({recoverable:true, state:"completed"}) };
    } };
    node.connect = (i, sink) => targets[i].push(sink);
    node.getOutputNodes = slot => targets[slot];
    app.queuePrompt = async (pos, count, ids) => {
        calls.push([pos,count,Array.from(ids),get(node,"recovery_action").value]);
        return true;
    };
    const click = label => node.widgets.find(w => w.name.includes(label)).callback();
    return { node, graph, app, text, targets, calls, notices, click, api };
}

test("H3 run creates one preview and recovery reuses only that OUTPUT_NODE", async () => {
    const {node,graph,targets,calls,notices,click} = await previewHarness();
    const other = {id:55,type:"UnrelatedVideoOutput",mode:0,graph,pos:[670,0],size:[600,240]};
    targets[0].push(other);
    graph.add(other);
    await click("运行提示词优化");
    await click("恢复上次云端结果");
    assert.deepEqual(calls, [[0,1,["22"],"normal"],[0,1,["22"],"restore_last"]]);
    assert.equal(targets[0].length,2);
    assert.ok(targets[0][1].pos[1] >= 240);
    assert.equal(get(node,"recovery_action").value,"normal");
    assert.deepEqual(notices,[]);
});

test("H3 preview follows reroutes, skips muted sinks and targets exact subgraph instance", async () => {
    const {graph,app,targets,calls,text,click} = await previewHarness();
    app.rootGraph = { _nodes:[{id:7,subgraph:graph}] };
    const reroute = {graph,type:"Reroute",getOutputNodes:()=>[reroute,text(13)]};
    targets[0].push(reroute, {...text(14),mode:2});
    targets[1].push(text(15));
    await click("运行提示词优化");
    assert.deepEqual(calls,[[0,1,["7:13","7:15"],"normal"]]);
    app.rootGraph._nodes.push({id:8,subgraph:graph});
    await click("运行提示词优化");
    assert.equal(calls.length,1);
});

test("H3 never falls back to a full queue on muted writer or failed preview wiring", async () => {
    const {node,graph,calls,notices,click} = await previewHarness();
    node.mode=4;
    await click("运行提示词优化");
    node.mode=0;
    node.connect=()=>false;
    await click("运行提示词优化");
    assert.equal(graph._nodes.length,1);
    assert.deepEqual(calls,[]);
    assert.equal(notices.length,2);
});

// Native subgraph boundaries are ports, not ordinary downstream nodes.
// Queue the existing text display in the correct graph, without creating
// a second display or following unrelated wrapper ports.
for (const inward of [true, false]) {
    test("H3 preview crosses the exact subgraph " + (inward ? "input" : "output") + " port", async () => {
        const { node, graph, app, text, targets, calls, notices, click } = await previewHarness();
        const outer = inward ? graph : { _nodes: [] };
        const inner = inward ? { _nodes: [] } : graph;
        app.rootGraph = outer;
        inner.rootGraph = outer;
        for (const g of [outer, inner]) {
            g.links = new Map();
            g.getNodeById = id => g._nodes.find(n => n.id === id);
        }
        const pin = name => ({ name, type: "STRING", link: null });
        const output = () => ({ type: "STRING", links: [] });
        const wrapper = { id: 7, type: "Subgraph", mode: 0, graph: outer, subgraph: inner,
            inputs: [pin("A"), pin("B")], outputs: [output(), output()], pos: [700, 0], size: [350, 200] };
        outer._nodes.push(wrapper);
        inner.inputNode = { id: -10, graph: inner, slots: [output(), output()] };
        inner.outputNode = { id: -20, graph: inner, slots: [pin("A"), pin("B")] };
        const destination = inward ? inner : outer;
        const sink = (id, mode = 0) => ({ ...text(id), graph: destination, mode, inputs: [pin("text")] });
        const active = sink(13), unrelated = sink(14), muted = sink(15, 2);
        const relay = { id: 16, graph: destination, type: "Reroute", mode: 0,
            inputs: [pin("in")], outputs: [output()], getOutputNodes: () => [active, muted] };
        destination._nodes.push(active, unrelated, muted, relay);

        let id = 0;
        const wire = (g, src, out, dst, input) => {
            const link = { id: ++id, origin_id: src.id, origin_slot: out, target_id: dst.id, target_slot: input, type: "STRING" };
            g.links.set(id, link);
            const port = (src.outputs || src.slots)[out];
            (port.links ??= []).push(id);
            port.getLinks = () => port.links.map(i => g.links.get(i));
            (dst.inputs || dst.slots)[input].link = id;
        };
        wire(destination, relay, 0, active, 0);
        wire(destination, relay, 0, muted, 0);
        if (inward) {
            targets[0].push(wrapper);
            wire(outer, node, 0, wrapper, 0);
            wire(inner, inner.inputNode, 0, relay, 0);
            wire(inner, inner.inputNode, 1, unrelated, 0);
        } else {
            wrapper.getOutputNodes = slot => slot === 1 ? [relay] : [unrelated];
            wire(inner, node, 0, inner.outputNode, 1);
            wire(outer, wrapper, 0, unrelated, 0);
            wire(outer, wrapper, 1, relay, 0);
        }
        const sizes = [outer._nodes.length, inner._nodes.length];
        await click("运行提示词优化");
        assert.deepEqual(notices, []);
        assert.deepEqual(calls, [[0, 1, [inward ? "7:13" : "13"], "normal"]]);
        assert.deepEqual([outer._nodes.length, inner._nodes.length], sizes);
    });
}

const queueSample = (node, branch = "10", slot = get(node, "recovery_slot").value) =>
    [0, "current-job", {
        "7:9": { class_type: ID, inputs: { recovery_slot: slot } },
        "10": { class_type: "T8ShowText", inputs: { text: ["7:9",0] } },
        "11": { class_type: "T8ShowText", inputs: { text: "not this writer" } },
    }, {}, [branch]];

for (const key of ["queue_running","queue_pending"]) {
    test("H3 repeated clicks do not resubmit a job in " + key, async () => {
        const {click, node, calls, notices, api} = await previewHarness();
        const state = {queue_running:[], queue_pending:[]};
        api.fetchApi = async path => {
            assert.equal(path, "/queue");
            return {ok:true, json:async()=>state};
        };
        await click("运行提示词优化");
        state[key] = [queueSample(node)];
        await click("运行提示词优化");
        await click("恢复上次云端结果");
        assert.equal(calls.length,1);
        assert.equal(notices.length,2);
        state[key] = [queueSample(node,"11"),queueSample(node,"10","t8-id-of-another-writer")];
        await click("运行提示词优化");
        assert.equal(calls.length,2,"another output from same graph should not block this writer");
        state[key] = [];
        await click("恢复上次云端结果");
        assert.equal(calls.length,3,"finished or cancelled jobs cannot block this slot");
        assert.equal(calls[2][3],"restore_last");
    });
}

for (const restoreFirst of [false,true]) {
    test("H3 Run + Restore share an in-flight lock; restoreFirst=" + restoreFirst, async () => {
        const {click, node, app, notices} = await previewHarness();
        const events = [];
        let release, ready;
        const begun = new Promise(resolve=>{ready=resolve;});
        const wait = new Promise(resolve=>{release=resolve;});
        app.queuePrompt = async () => { events.push(get(node,"recovery_action").value); ready(); await wait; };
        const a = click(restoreFirst ? "恢复上次云端结果" : "运行提示词优化");
        await begun;
        const b = click(restoreFirst ? "运行提示词优化" : "恢复上次云端结果");
        await new Promise(resolve=>setImmediate(resolve));
        release();
        await Promise.all([a,b]);
        assert.deepEqual(events,[restoreFirst?"restore_last":"normal"]);
        assert.equal(get(node,"recovery_action").value,"normal");
        assert.deepEqual(notices,[]);
    });
}

test("H3 preflight refuses a stale workflow, a changed slot or an unreadable queue", async () => {
    for (const kind of ["workflow","slot","network","pending","bad status"]) {
        const {app, api, click, calls, node, notices} = await previewHarness();
        api.fetchApi = async () => {
            if (kind==="network") throw Error("offline");
            if (kind==="workflow") app.rootGraph=root("new tab");
            if (kind==="slot") get(node,"recovery_slot").value="new-slot-891";
            return { ok:kind!=="bad status", json:async()=>({queue_running:[],queue_pending:kind==="pending"?[null]:[]}) };
        };
        await click("运行提示词优化");
        assert.equal(calls.length,0,kind);
        assert.equal(notices.length,1,kind);
    }
});

for (const [name, mode, inputs, slot, expected] of [
    ["bypassed display", 4, ["STRING"], 0, ["41", "40"]],
    ["second String pin", 4, ["STRING","STRING"], 1, ["41"]],
    ["first exact pin", 4, ["INT","STRING"], 1, ["41", "40"]],
    ["wildcard on another branch", 4, ["*","STRING"], 1, ["41"]],
    ["muted display", 2, ["STRING"], 0, ["22"]],
    ["active transform", 0, ["STRING"], 0, ["22"]],
]) {
    test("H3 resolves only native STRING bypass edges: " + name, async () => {
        const { node,graph,text,calls,notices } = await previewHarness();
        graph.links = new Map();
        const bridge = {...text(11), mode, type:name==="bypassed display"?"T8ShowText":"Transform",
            inputs:inputs.map(type=>({type})),outputs:[{type:"STRING",links:[2]},{type:"STRING",links:[3]}]};
        graph.add(bridge);
        node.outputs[0].links=[1];
        graph.links.set(1,{target_id:11,target_slot:slot});
        for(const id of [40,41]){
            graph.add({...text(id),inputs:[{name:"text",type:"STRING"}]});
            graph.links.set(id-38,{target_id:id,target_slot:0});
        }
        const liteGraph={createNode:()=>text(22),isValidConnection:(a,b)=>a==="*"||a===b};
        await previewAPI.queueH3TextPreview({graph,queuePrompt:(...args)=>calls.push(args)},node,liteGraph);
        assert.deepEqual(calls,[[0,1,expected]]);
        assert.deepEqual(notices,[]);
        assert.equal(graph._nodes.length,expected.includes("22")?5:4);
    });
}

for (const key of ["queue_running","queue_pending"]) {
    test("H3 Image rejects a second restore in " + key + " only for its own branch", async () => {
        const {node, app, api}=await previewHarness();
        const imageID="MiniMaxH3ImagePromptEnhancerT8";
        const row=queueSample(node);
        row[2]["7:9"].class_type=imageID;
        const status={queue_running:[],queue_pending:[],[key]:[row]};
        api.fetchApi=async()=>({ok:true,json:async()=>status});
        const check=()=>previewAPI.checkH3PreviewQueue(app,node,api,imageID);
        await assert.rejects(check,/排队或运行/);
        row[4]=["11"];
        await check();
        row[4]=["10"];
        row[2]["7:9"].inputs.recovery_slot="another-image-slot";
        await check();
        status[key]=[];
        await check();
    });
}

import * as imageRoute from "../../web/js/h3_image_ui.mjs";

function boxedRoute(packProvider) {
    const outer = root("outer"), inner = root("inner");
    inner.rootGraph = outer;
    for (const g of [outer, inner]) {
        g.links = new Map();
        g.getNodeById = id => g._nodes.find(n => n.id === id);
    }
    const source = { id:2, type:"T8LLMProviderConfig", graph:packProvider?inner:outer,
        widgets:[{name:"provider",value:"Strata"}] };
    const consumer = { id:3, graph:packProvider?outer:inner, inputs:[{name:"provider_config",link:1}],
        widgets:[{name:"api_mode",value:GGUF}] };
    source.graph._nodes.push(source);
    consumer.graph._nodes.push(consumer);
    const wrapper={id:7,graph:outer,subgraph:inner,inputs:[{link:null},{link:1}]};
    outer._nodes.push(wrapper);
    outer.links.set(1,packProvider?{origin_id:7,origin_slot:1}:{origin_id:2,origin_slot:0});
    // Independent graphs can reuse both link ids and node ids.
    inner.inputNode={id:-10};
    inner.links.set(1,packProvider?{origin_id:2,origin_slot:0}:{origin_id:-10,origin_slot:1});
    inner.outputNode={slots:[{getLinks:()=>[]},{getLinks:()=>[inner.links.get(1)]}]};
    return { outer, inner, wrapper, consumer, source };
}

for(const packed of [false,true]) {
    test("H3 Image + video use the exact live shared provider port, packed provider="+packed,()=>{
        const { consumer, source }=boxedRoute(packed);
        assert.equal(imageRoute.linkedProvider(consumer)===source,true);
        assert.equal(strata.effectiveStrata(consumer),true);
        assert.equal(imageRoute.providerLabel(consumer),imageRoute.MODES[4]);
        source.widgets[0].value="OpenAI Compatible";
        assert.equal(strata.effectiveStrata(consumer),false);
        assert.equal(imageRoute.effectiveMode(consumer),OPENAI);
        assert.equal(get(consumer,"api_mode").value,GGUF);
    });
    test("H3 mute and bypass restore the local fallback, packed provider="+packed,()=>{
        const { consumer, source }=boxedRoute(packed);
        for (const mode of [2,4]) {
            source.mode=mode;
            assert.equal(strata.effectiveStrata(consumer),false);
            assert.equal(imageRoute.providerLabel(consumer),GGUF);
        }
        source.mode=0;
        assert.equal(imageRoute.effectiveMode(consumer),imageRoute.MODES[4]);
    });
}

test("H3 Image never claims a dormant choice when a provider is dynamic or an instance is ambiguous",()=>{
    const {outer,wrapper,consumer,source}=boxedRoute(false);
    outer._nodes.push({...wrapper,id:8});
    assert.match(imageRoute.providerLabel(consumer),/执行时确定/);
    outer._nodes.pop();
    source.inputs=[{name:"provider",link:0}];
    assert.match(imageRoute.providerLabel(consumer),/执行时确定/);
    wrapper.inputs[1].link=null;
    assert.equal(imageRoute.providerLabel(consumer),GGUF);
});

test("H3 Image Vue keeps both GGUF selectors native through repeated mode changes",()=>{
    const node={widgets:["api_mode","local_model","local_mmproj"].map(name=>({
        name,type:"combo",value:"",visibility:{}
    }))};
    for(const mode of [imageRoute.MODES[4],GGUF,OPENAI,GGUF]){
        get(node,"api_mode").value=mode;
        imageRoute.refresh(node);
        for(const key of ["local_model","local_mmproj"]){
            assert.equal(get(node,key).type,"combo");
            assert.equal(get(node,key).hidden,mode!==GGUF);
        }
    }
});

test("H3 Image uses one advanced toggle, not a second ComfyUI footer",()=>{
    const node={widgets:imageRoute.NAMES.map(name=>({name,value:"",type:"combo",visibility:{},
        advanced:true,options:{advanced:true}}))};
    get(node,"api_mode").value=GGUF;
    for(const expanded of [false,true,false]){
        node.t8H3ImageAdvanced=expanded;
        imageRoute.refresh(node);
        for (const w of node.widgets) {
            assert.equal(w.advanced,false,w.name);
            assert.equal(w.options.advanced,false,w.name);
        }
        assert.equal(get(node,"local_context_size").hidden,!expanded);
        assert.equal(get(node,"recovery_slot").hidden,true);
        assert.equal(get(node,"recovery_action").hidden,true);
    }
});

test("H3 Image token grids allow exact 4096 as well as old saved values",()=>{
    for (const [name,mode] of [["local_max_tokens",GGUF],["llm_max_tokens",OPENAI]]) {
        const budget={name,type:"number",value:4352,options:{min:256,step:10240,step2:1024}};
        const node={widgets:[{name:"api_mode",value:mode},budget],t8H3ImageAdvanced:true};
        imageRoute.refresh(node);
        assert.equal(budget.value,4352);
        for(const tokens of [257,2048,4096,4352,5000,16384]) {
            assert.equal((tokens-budget.options.min)%budget.options.step2,0);
        }
        assert.equal(budget.options.step,10*budget.options.step2);
    }
});

async function compactImageCase(omitted, connected = omitted) {
    const doc = JSON.parse(await readFile(new URL("../../example_workflows/h3_image_t2i_example.json", import.meta.url), "utf8"));
    const saved = doc.nodes.find(n => n.type === imageRoute.ID).widgets_values_named;
    const fields = { ...saved, prompt: "Edit", task_type: imageRoute.EDIT, aspect_ratio: "4:3", target_words: 1500,
        locked_text: "Keep line", api_mode: GGUF, seed: 731, local_max_tokens: 4096, local_model: "sub/fixture.gguf",
        custom_model: "writer", openai_base_url: "http://127.0.0.1:8200/v1" };
    const node = { properties: {}, widgets: imageRoute.NAMES.map(name => ({ name, value: saved[name] })).reverse() };
    node.widgets.splice(3, 0, { name: "api_key", value: "never serialize" }, { name: "advanced", value: "" });
    const data = {
        inputs: connected.map((name, link) => ({ widget: { name }, link })),
        widgets_values: imageRoute.NAMES.filter(name => !omitted.includes(name)).map(name => fields[name]),
    };
    const original = structuredClone(data);
    imageRoute.configure(node, data, function (record) {
        record.widgets_values.forEach((value, i) => { this.widgets[i].value = value; });
    }, [data]);
    assert.deepEqual(data, original);
    assert.equal(get(node, "api_key").value, "");
    const out = {};
    imageRoute.serialize(node, out);
    assert.equal(out.widgets_values.length, 22);
    assert.deepEqual(out.widgets_values, imageRoute.NAMES.map(k => out.widgets_values_named[k]));
    return { saved, fields, actual: out.widgets_values_named };
}

test("H3 Image restores omitted linked fields in compact workflows without shifting GGUF settings", async () => {
    const defaults = { prompt: "", aspect_ratio: "auto", target_words: 0, locked_text: "" };
    const ports = Object.keys(defaults);
    for (let mask = 1; mask < 16; mask++) {
        const omitted = ports.filter((_, i) => mask & (1 << i));
        const { fields, actual } = await compactImageCase(omitted, ports);
        for (const name of omitted) fields[name] = defaults[name];
        assert.deepEqual(actual, fields, omitted.join(","));
    }
});

test("H3 Image rejects compact arrays without links and never guesses adjacent provider strings", async () => {
    for (const [missing, linked] of [[["prompt"], []], [["prompt"], ["locked_text"]],
        [["custom_model"], ["custom_model", "openai_base_url"]], [["seed"], ["prompt"]]]) {
        const { saved, actual } = await compactImageCase(missing, linked);
        assert.deepEqual(actual, saved);
    }
});

function providerRoundTrip12(order, linked, layout, keepNamed = false) {
    const old = ["Local Qwen", "AUTO（兼容策略）", "sub/fixture.gguf", "AUTO（自动匹配）", 24576, 5120,
        "关闭（推荐，速度优先）", "medium", 3, "执行后卸载（推荐）", "AUTO（显存不足时释放）",
        "alias", "http://127.0.0.1:9986/v1", "alt-12", "gemini-3.5-flash", "{}"];
    const fields = { ...Object.fromEntries(strata.CONFIG_OLD_NAMES.map((name, i) => [name, old[i]])),
        ...strata.STRATA_DEFAULTS };
    if (order.length === 27) Object.assign(fields, { strata_model: "writer-12", strata_url: "http://127.0.0.1:9987",
        strata_max_tokens: 3500, strata_video_max_frames: 11, strata_timeout_s: 360 });
    const input = {
        inputs: linked.map((name, link) => link % 2 ? { widget: { name }, link } : { name, link }),
        widgets_values: order.flatMap(name => !linked.includes(name) ? [fields[name]] : layout === "null" || (layout === "mixed" && name === linked[0]) ? [null] : []),
    };
    if (keepNamed) input.widgets_values_named = { ...fields };
    const initial = structuredClone(input);
    const node = { widgets: [...strata.CONFIG_NAMES].reverse().map(name => ({ name, value: "wrong" })) };
    node.widgets.splice(4, 0, { name: "nonserialized action", value: "button" });
    strata.configureConfig(node, input, function (saved) {
        saved.widgets_values.forEach((value, i) => { this.widgets[i].value = value; });
    }, [input]);
    assert.deepEqual(input, initial);
    const out = {};
    strata.serializeConfig(node, out);
    assert.equal(out.widgets_values.length, 27);
    assert.deepEqual(out.widgets_values, strata.CONFIG_NAMES.map(k => out.widgets_values_named[k]));
    const defaults = { ...fields, local_model: "Qwen3.8-27B-Q4_K_M.gguf", local_context_size: 32768,
        local_max_tokens: 16384, local_video_sample_fps: 2, ...strata.STRATA_DEFAULTS };
    if (!keepNamed) for (const name of linked) fields[name] = defaults[name];
    assert.deepEqual(out.widgets_values_named, fields);
}

for (const layout of ["omitted", "null", "mixed"]) {
    test("H3 shared provider preserves GGUF, URL and Strata with " + layout + " numeric links", () => {
        const names = ["local_context_size", "local_max_tokens", "local_video_sample_fps", "strata_max_tokens",
            "strata_reasoning_budget_tokens", "strata_video_sample_fps", "strata_video_max_frames", "strata_timeout_s"];
        for (const keepNamed of [true, false]) for (const group of [...names.map(n => [n]), names, names.slice(0, 3)]) {
            providerRoundTrip12(strata.CONFIG_NAMES, group, layout, keepNamed);
        }
    });
    test("H3 shared provider restores both pre-Strata orders with " + layout + " numeric links", () => {
        const old = strata.CONFIG_OLD_NAMES;
        const declared = [old[0], ...old.slice(11, 15), old[1], old[15], ...old.slice(2, 11)];
        for (const order of [old, declared]) {
            providerRoundTrip12(order, ["local_context_size", "local_video_sample_fps"], layout);
        }
    });
}

function sharedConfig13() {
    const names = ["provider", "local_model", "local_mmproj", "local_context_size", "local_max_tokens",
        "strata_url", "strata_model", "strata_max_tokens", "strata_video_mode"];
    return { comfyClass: "T8LLMProviderConfig", inputs: [], widgets: names.map(name => ({
        name, value: name, type: name.endsWith("_tokens") || name.endsWith("_size") ? "number" :
            ["strata_url", "strata_model"].includes(name) ? "text" : "combo",
        advanced: name !== "provider", options: { advanced: name !== "provider" }, visibility: {}, hidden: false,
    })) };
}

function route13(node, name) {
    strata.restoreStrataVisibility(node);
    get(node, "provider").value = name;
    strata.updateStrataVisibility(node);
}

test("H3 shared config: Vue selectors are basic only on their active route; hidden fields are not sockets", () => {
    const n = sharedConfig13();
    const types = n.widgets.map(w => w.type);
    for (const provider of ["Local Qwen", "Strata", "OpenAI Compatible", "Strata", "Local Qwen"]) {
        route13(n, provider);
        assert.deepEqual(n.widgets.map(w => w.type), types);
        for (const w of n.widgets.slice(1)) {
            const local = w.name.startsWith("local_");
            const primary = ["local_model", "local_mmproj", "strata_url", "strata_model"].includes(w.name);
            const basic = primary && (local ? provider === "Local Qwen" : provider === "Strata");
            assert.equal(w.advanced, !basic, w.name);
            assert.equal(w.options.advanced, !basic, w.name);
            assert.equal(w.hidden, local ? provider === "Strata" : provider !== "Strata", w.name);
            assert.equal(w.value, w.name);
        }
    }
});

test("H3 shared config: keep linked inputs addressable across route changes and hide only after disconnect", () => {
    const n = sharedConfig13();
    n.inputs = [{ name: "local_context_size", link: 0 }, { widget: { name: "strata_max_tokens" }, link: 13 }];
    for (const mode of ["Strata", "Local Qwen", "Strata"]) {
        route13(n, mode);
        for (const key of ["local_context_size", "strata_max_tokens"]) {
            assert.equal(get(n, key).type, "number");
            assert.equal(get(n, key).hidden, false);
        }
    }
    n.inputs[0].link = null;
    route13(n, "Strata");
    assert.equal(get(n, "local_context_size").hidden, true);
    assert.equal(get(n, "local_context_size").type, "number");
});

test("H3 shared config: legacy host owns a conversion made while the provider was hidden", () => {
    const n = sharedConfig13();
    for (const w of n.widgets) delete w.visibility;
    const model = get(n, "local_model");
    route13(n, "Strata");
    assert.equal(model.type, "converted-widget");
    model.origType = "combo";
    model.type = "converted-widget:linked";
    route13(n, "Local Qwen");
    assert.equal(model.type, "converted-widget:linked");
    assert.equal(get(n, "local_mmproj").type, "combo");
});

test("H3 video keeps non-grid generation limits without changing existing budgets", async () => {
    const { ui } = await harness();
    const budget = { name: "local_max_tokens", value: 4352, options: { min: 256, step: 10240, step2: 1024 } };
    const node = { widgets: [budget], addWidget: () => ({ options: {} }) };
    ui.addAdvancedToggle(node, [], { value: GGUF }, [budget]);
    assert.equal(budget.value, 4352);
    assert.equal(budget.options.step2, 1);
    assert.equal(budget.options.step, 10);
});

for (const layout of ["omitted", "null", "mixed"]) {
    test("H3 provider preserves model, projector, URL and settings for " + layout + " combo links", () => {
        const old = strata.CONFIG_OLD_NAMES;
        const declared = [old[0], ...old.slice(11, 15), old[1], old[15], ...old.slice(2, 11)];
        const combos = ["local_model", "local_mmproj", "local_think_mode", "local_reasoning_effort",
            "local_unload_policy", "local_comfy_memory_policy"];
        for (const order of [strata.CONFIG_NAMES, old, declared]) for (const keepNamed of [true, false]) {
            for (const group of [...combos.map(n => [n]), combos, ["local_model", "local_mmproj", "local_context_size"]]) {
                providerRoundTrip12(order, group, layout, keepNamed);
            }
        }
    });
}

test("H3 provider reads connected primitive models only within their own graph", async () => {
    const { extensions } = await harness();
    function graph(model) {
        const widgets_values = ["Local Qwen", "AUTO（兼容策略）", "AUTO（自动匹配）", 24576, 5120,
            "关闭（推荐，速度优先）", "medium", 3, "执行后卸载（推荐）", "AUTO（显存不足时释放）",
            "alias", "http://127.0.0.1:9986/v1", "other", "gemini-3.5-flash", "{}"];
        return { nodes: [
            { id: 1, type: "T8LLMProviderConfig", widgets_values, inputs: [{ name: "local_model", link: 0 }] },
            { id: 2, type: "PrimitiveNode", widgets_values: [model], outputs: [{type:"COMBO", links: [0]}] },
            { id: 3, type: "OtherNode", widgets_values: ["ignored"] },
        ] };
    }
    const outer = graph("root.gguf"), inner = graph("child.gguf");
    outer.definitions = { subgraphs: [inner] };
    const bridge = extensions.find(e => e.name === "T8.StrataBridgeUI");
    for (let round = 0; round < 2; round++) {
        bridge.beforeConfigureGraph(outer);
        for (const [scope, model] of [[outer, "root.gguf"], [inner, "child.gguf"]]) {
            const saved = scope.nodes[0].widgets_values;
            assert.equal(saved.length, 16);
            assert.equal(saved[2], model);
            assert.equal(saved[12], "http://127.0.0.1:9986/v1");
            assert.deepEqual(scope.nodes[2].widgets_values, ["ignored"]);
        }
    }
});

test("H3 Image restores linked numeric settings without sacrificing the image edit or endpoint", async () => {
    const defaults = { max_corrections: 1, llm_max_tokens: 16384, seed: 0, local_context_size: 32768, local_max_tokens: 16384 };
    for (const routes of [Object.keys(defaults), ["seed"], ["local_context_size"], ["local_max_tokens"],
        ["max_corrections", "llm_max_tokens"], ["seed", "local_max_tokens", "locked_text", "prompt"]]) {
        const { fields, actual } = await compactImageCase(routes);
        for (const name of routes) fields[name] = defaults[name] ?? "";
        assert.deepEqual(actual, fields, routes.join(","));
    }
});

test("H3 Image restores wired primitive selections from their own graph before native configure", async () => {
    const wf = JSON.parse(await readFile(new URL("../../example_workflows/h3_image_t2i_example.json", import.meta.url), "utf8"));
    const original = wf.nodes.find(n => n.type === imageRoute.ID).widgets_values_named;
    const keys = ["local_max_tokens", "local_model", "local_mmproj", "seed", "prompt"];
    function make(scope, count, layout) {
        const fields = { ...original, prompt: "old brief", locked_text: "Exact", task_type: imageRoute.EDIT,
            api_mode: GGUF, target_words: 731, local_max_tokens: 5000, local_model: scope + "/fixture.gguf",
            local_context_size: 24576, local_mmproj: scope + "/mmproj.gguf", seed: 390,
            custom_model: "writer", openai_base_url: "http://127.0.0.1:8200/v1" };
        const linked = keys.slice(0, count);
        const rec = { type: imageRoute.ID, inputs: linked.map((name, link) => ({ widget: { name }, link })),
            widgets_values: imageRoute.NAMES.flatMap((key, i) => {
                if (!linked.includes(key) || layout === "normal") return [fields[key]];
                return layout === "null" || (layout === "mixed" && i % 2) ? [null] : [];
            }) };
        const nodes = linked.map((key, link) => ({ type: key === "prompt" ? "T8PromptText" : "PrimitiveNode",
            widgets_values: [fields[key]], outputs: [{ links: [link] }] }));
        if (linked.includes("prompt") && layout !== "normal") fields.prompt = "";
        return { graph: { nodes: [rec, ...nodes] }, fields };
    }
    for (let count = 1; count <= keys.length; count++) for (const layout of ["normal", "omitted", "null", "mixed"]) {
        const a = make("root", count, layout), b = make("nested", count, layout);
        a.graph.definitions = { subgraphs: [b.graph] };
        const before = structuredClone(a.graph.nodes.slice(1));
        imageRoute.restoreImageLinks(a.graph);
        imageRoute.restoreImageLinks(a.graph);
        assert.deepEqual(a.graph.nodes.slice(1), before);
        for (const { graph, fields } of [a, b]) {
            const rec = graph.nodes[0];
            assert.deepEqual(rec.widgets_values, imageRoute.NAMES.map(k => fields[k]), count + ":" + layout);
            const node = { widgets: imageRoute.NAMES.map(name => ({ name, value: "wrong" })).reverse() };
            imageRoute.configure(node, rec, undefined, []);
            const saved = {};
            imageRoute.serialize(node, saved);
            assert.deepEqual(saved.widgets_values_named, fields);
        }
    }
});

test("H3 video: compact local links preserve mode, seed and Relay for every GGUF save generation", async () => {
    for (const first of [false, true]) {
        const { mount, extensions, ui } = await harness(first);
        const names = [...vm.runInContext("SERIALIZED_WIDGET_NAMES", ui)];
        const extension = extensions.find(e => e.name === "T8.MiniMaxH3PromptEnhancer");
        const files = ["minimax_h3_prompt_enhancer_example", "h3_prompt_relay_example", "directional_cinematic_gunfight_comparison", "combat_camera_h3"];
        for (const file of files) {
            const wf = JSON.parse(await readFile(new URL("../../example_workflows/" + file + ".json", import.meta.url), "utf8"));
            const raw = wf.nodes.find(n => n.type === ID).widgets_values.slice();
            raw[11] = GGUF;
            if (first) raw[16] = null; // Native Vue socket-only API key, no cable.
            raw.splice(20, 6, 731, "fixed", "sub/video.gguf", "sub/mmproj.gguf", 24576, 5000);
            const expected = mount(root("full"), { widgets_values: raw }).save().widgets_values;
            for (const ports of [[22], [23], [24], [25], [22, 23], [20, 22, 23, 24, 25]]) {
                for (const layout of ["full", "null", "omitted", "mixed"]) {
                    const rec = { type: ID, inputs: ports.map((i, link) => ({ widget: { name: names[i] }, link })),
                        widgets_values: raw.flatMap((v, i) => {
                            if (!ports.includes(i) || layout === "full") return [v];
                            return layout === "null" || (layout === "mixed" && i % 2) ? [null] : [];
                        }) };
                    const graph = { nodes: [rec, ...ports.map((i, link) => ({
                        type: "PrimitiveNode", widgets_values: [raw[i]], outputs: [{ links: [link] }],
                    }))] };
                    extension.beforeConfigureGraph?.(graph);
                    assert.deepEqual([...rec.widgets_values], raw, file + " " + layout + " " + ports);
                    assert.deepEqual(mount(root(file), rec).save().widgets_values, expected);
                }
            }
        }
    }
});

test("H3 video: configure without graph hook restores a named linked fallback, never a shifted provider", async () => {
    const { mount, ui } = await harness();
    const names = [...vm.runInContext("SERIALIZED_WIDGET_NAMES", ui)];
    const wf = JSON.parse(await readFile(new URL("../../example_workflows/combat_camera_h3.json", import.meta.url), "utf8"));
    const raw = wf.nodes.find(n => n.type === ID).widgets_values.slice();
    raw[11] = GGUF;
    raw[22] = "video.gguf";
    raw[23] = "video-projector.gguf";
    const named = Object.fromEntries(names.map((k, i) => [k, raw[i]]));
    for (const ports of [[22], [23], [20, 22, 23, 24, 25, 28], [22, 23, 32, 33]]) {
        const saved = { widgets_values_named: named, inputs: ports.map((i, link) => ({ name: names[i], link })),
            widgets_values: raw.filter((_, i) => !ports.includes(i)) };
        const snapshot = structuredClone(saved);
        const actual = mount(root("linked"), saved).save().widgets_values;
        assert.deepEqual(actual, mount(root("full"), { widgets_values: raw }).save().widgets_values);
        assert.deepEqual(saved, snapshot);
    }
});

test("H3 video: graph primitive selection is local to each scope, not copied from a linked credential", async () => {
    const { extensions } = await harness();
    const ext = extensions.find(e => e.name === "T8.MiniMaxH3PromptEnhancer");
    const wf = JSON.parse(await readFile(new URL("../../example_workflows/combat_camera_h3.json", import.meta.url), "utf8"));
    const raw = wf.nodes.find(n => n.type === ID).widgets_values.slice();
    raw[11] = GGUF;
    function graph(model) {
        return { nodes: [
            { type: ID, inputs: [{ name: "api_key", link: 0 }, { name: "local_model", link: 1 }],
                widgets_values: raw.filter((_, i) => ![16, 22].includes(i)) },
            { type: "PrimitiveNode", outputs: [{ links: [0] }], widgets_values: ["private-placeholder"] },
            { type: "PrimitiveNode", outputs: [{ links: [1] }], widgets_values: [model] },
        ] };
    }
    const outer = graph("main.gguf"), inner = graph("child.gguf");
    outer.definitions = { subgraphs: [inner] };
    ext.beforeConfigureGraph?.(outer);
    for (const [scope, model] of [[outer, "main.gguf"], [inner, "child.gguf"]]) {
        const values = scope.nodes[0].widgets_values;
        assert.equal(values[22], model);
        assert.equal(values[16], null);
        assert.ok(!values.includes("private-placeholder"));
    }
});

test("H3 video: reload clears misplaced recovery actions but save keeps pending restore active", async () => {
    const { mount, flush } = await harness();
    const wf = JSON.parse(await readFile(new URL("../../example_workflows/combat_camera_h3.json", import.meta.url), "utf8"));
    const values = wf.nodes.find(n => n.type === ID).widgets_values.slice();
    const n = mount(root("action"));
    const action = get(n, "recovery_action");
    n.widgets.splice(n.widgets.indexOf(action), 1);
    n.widgets.splice(37, 0, action);
    for (const stale of ["restore_last", "off", "原有编排 / Original"]) {
        values[37] = stale;
        n.onConfigure({ widgets_values: values.slice() });
        assert.equal(action.value, "normal");
        action.value = "restore_last";
        flush();
        const saved = n.save();
        assert.equal(action.value, "restore_last");
        assert.equal(saved.widgets_values.length, 38);
        assert.ok(!Object.hasOwn(saved.widgets_values_named, "recovery_action"));
    }
});
