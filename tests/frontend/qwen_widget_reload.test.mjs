import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import vm from "node:vm";
import * as widgetState from "../../web/js/widget_state.mjs";
import { RECOVERY_SLOT_PROPERTY } from "../../web/js/completion_recovery_core.mjs";
import { CONFIG_NAMES, restoreStrataVisibility, updateStrataVisibility } from "../../web/js/strata_ui.mjs";

async function harness() {
    const frames = [];
    const scans = [];
    const capabilities = [];
    let extension;
    const context = vm.createContext({ ...widgetState, RECOVERY_SLOT_PROPERTY, CONFIG_NAMES,
        app: { registerExtension(value) { extension = value; } },
        addCompletionRecoveryButton() {},
        openLlamaCppPythonWheels() {},
        copyLocalModelDirectory() {},
        showLocalQwenStatus(node) { scans.push(node); },
        showProviderCapability(...args) { capabilities.push(args); },
        requestAnimationFrame(callback) { frames.push(callback); },
    });
    const source = (await readFile(new URL("../../web/js/qwen_image21_prompt_enhancer.js", import.meta.url), "utf8"))
        .replace(/^import\s[\s\S]*?from\s+["'][^"']+["'];\s*$/gm, "")
        .replace(/^export\s+/gm, "").replaceAll("import.meta.url", '"https://example.test/extension.js"');
    vm.runInContext(`${source}\nglobalThis.names = SERIALIZED_WIDGET_NAMES;`, context);
    const names = [...context.names];
    class Node {
        constructor() { this.widgets = names.map(name => ({ name, value: null })); this.properties = {}; }
        addWidget(type, name, value, callback, options) {
            const widget = { type, name, value, callback, options };
            this.widgets.push(widget);
            return widget;
        }
        onConfigure(data) {
            data.widgets_values?.forEach((value, index) => { if (this.widgets[index]) this.widgets[index].value = value; });
            for (const widget of this.widgets) {
                if (Object.hasOwn(data.widgets_values_named || {}, widget.name)) widget.value = data.widgets_values_named[widget.name];
            }
        }
        configure(data) {
            if (data.inputs) {
                const saved = new Map(data.inputs.map(slot => [slot.name, slot]));
                const declared = new Set(this.inputs.map(slot => slot.name));
                this.inputs = [...this.inputs.map(slot => ({ ...slot, ...saved.get(slot.name) })),
                    ...data.inputs.filter(slot => !declared.has(slot.name))];
            }
            this.onConfigure(data);
        }
        onSerialize(data) { data.widgets_values_named = Object.fromEntries(this.widgets.map(w => [w.name, w.value])); }
    }
    await extension.beforeRegisterNodeDef(Node, { name: "QwenImage21PromptEnhancerT8" });
    return { Node, names, frames, scans, capabilities };
}

// Sanitized structure from the reporter's attached JSON, not a guessed layout.
const current = ["teapot brief", "文生图 / Text-to-image", 0, "auto", false,
    "OpenAI兼容接口（备用）", "Custom（自定义）", "vendor/model", "https://example.test/v1",
    0, "randomize", "Qwen3.8-27B-Q4_K_M.gguf", "AUTO（自动匹配）", 32768, 16384,
    "关闭（推荐，速度优先）", "medium", 2, "执行后卸载（推荐）", "AUTO（显存不足时释放）", "t8-test-slot", "normal"];

test("#21 extra key slot after Base URL overrides corrupted native named map before RAF", async () => {
    const { Node, names } = await harness();
    const legacy = [...current];
    legacy.splice(9, 0, "");
    legacy.push("provider tooltip", "recovery tooltip");
    const data = { widgets_values: legacy, widgets_values_named: Object.fromEntries(names.map((name, i) => [name, legacy[i]])) };
    const node = new Node();
    node.onConfigure(data);
    for (const name of ["seed", "control_after_generate", "local_model", "local_mmproj", "local_context_size", "local_max_tokens"]) {
        assert.equal(node.widgets.find(w => w.name === name).value, current[names.indexOf(name)], name);
    }
    assert.equal(data.widgets_values_named.seed, "", "do not mutate the caller's workflow");
});

test("Qwen serializer keeps native named and stable positional maps consistent and omits UI/key", async () => {
    const { Node, names } = await harness();
    const node = new Node();
    current.forEach((value, i) => { node.widgets[i].value = value; });
    node.widgets.push({ name: "button tooltip", value: "not a schema field" });
    node.widgets.push({ name: "api_key", value: "private test value" });
    const saved = {};
    node.onSerialize(saved);
    assert.deepEqual(Object.keys(saved.widgets_values_named), names);
    names.forEach((name, i) => assert.equal(saved.widgets_values_named[name], saved.widgets_values[i], name));
    const reloaded = new Node();
    reloaded.onConfigure(saved);
    assert.equal(reloaded.widgets.find(w => w.name === "seed").value, 0);
    assert.equal(reloaded.widgets.find(w => w.name === "local_model").value, current[11]);
});

const classic = "经典兼容 / Classic";
const editAware = "编辑专用（T8）/ Edit-aware";
const schemaKey = "t8_qwen_image21_widgets_schema";

test("native configure keeps Autogrow input indexes for clipboard and subgraph boundary links", async () => {
    const { Node } = await harness();
    const n = new Node();
    const image = index => ({ name: `reference_images.reference_image_${index}`, type: "IMAGE" });
    const key = { name: "api_key", type: "STRING" };
    const provider = { name: "provider_config", type: "T8_LLM_PROVIDER_CONFIG" };
    const prompt = { name: "prompt", type: "STRING", widget: { name: "prompt" } };
    const mode = { name: "input_mode", type: "COMBO", widget: { name: "input_mode" } };
    const future = { name: "future_input", type: "INT" };
    n.inputs = [image(0), key, provider, prompt, mode, future]; // host constructor order
    n.comfyDynamic = { autogrow: { reference_images: { max: 10 } } };
    const sourceOrder = [image(0), image(1), image(2), key, provider, { ...prompt, link: 23 }, mode];
    const saved = { inputs: sourceOrder, widgets_values: current };
    n.configure(saved);
    assert.deepEqual(Array.from(n.inputs, slot => slot.name), [...sourceOrder, future].map(slot => slot.name));
    assert.equal(n.inputs[5].type, "STRING");
    assert.equal(n.inputs[5].link, 23);
    assert.equal(n.inputs[6].type, "COMBO");
    assert.equal(n.inputs[6].link, undefined);
    assert.equal(saved.inputs, sourceOrder);
    assert.equal(saved.inputs[1].link, undefined);
    assert.equal(n.widgets.find(widget => widget.name === "local_max_tokens").value, 16384);
});

test("new profile appends to the frozen 22-field order and survives a versioned reload before RAF", async () => {
    const { Node, names } = await harness();
    assert.equal(names.length, 23);
    assert.equal(names.at(-1), "rewrite_profile");
    const node = new Node();
    [...current, editAware].forEach((value, i) => { node.widgets[i].value = value; });
    const saved = {};
    node.onSerialize(saved);
    assert.equal(saved.properties[schemaKey], 2);
    assert.deepEqual([...saved.widgets_values].slice(0, 22), current);
    const reload = new Node();
    reload.widgets.reverse(); // The native runtime order is not the saved order.
    reload.onConfigure({ ...saved, widgets_values: [...saved.widgets_values, "trailing button"] });
    assert.equal(reload.widgets.find(w => w.name === "rewrite_profile").value, editAware);
    assert.equal(reload.widgets.find(w => w.name === "api_mode").value, current[5]);
    assert.equal(reload.widgets.find(w => w.name === "seed").value, 0);
});

test("old workflows always default Classic even when a button tail resembles the new choice", async () => {
    const { Node } = await harness();
    for (const values of [current, [...current, editAware], current.slice(0, 20),
                          [...current.slice(0, 20), "tooltip", "normal", editAware]]) {
        const node = new Node();
        node.widgets.find(w => w.name === "rewrite_profile").value = editAware;
        node.onConfigure({ widgets_values: values });
        assert.equal(node.widgets.find(w => w.name === "rewrite_profile").value, classic);
        assert.equal(node.widgets.find(w => w.name === "seed").value, 0);
    }
});

test("consistent native named metadata retains new choice if host strips schema marker", async () => {
    const { Node, names } = await harness();
    const values = [...current, editAware];
    const node = new Node();
    node.onConfigure({ widgets_values: values, widgets_values_named: Object.fromEntries(names.map((name, i) => [name, values[i]])) });
    assert.equal(node.widgets.find(w => w.name === "rewrite_profile").value, editAware);
});

test("deferred layout work does not overwrite a selection made immediately after loading", async () => {
    const { Node, frames } = await harness();
    const node = new Node();
    node.onConfigure({ widgets_values: current });
    node.widgets.find(w => w.name === "rewrite_profile").value = editAware;
    node.widgets.find(w => w.name === "seed").value = 42;
    frames.splice(0).forEach(callback => callback());
    assert.equal(node.widgets.find(w => w.name === "rewrite_profile").value, editAware);
    assert.equal(node.widgets.find(w => w.name === "seed").value, 42);
});

test("versioned key/omitted linked prompt/seed control migrations preserve new choice", async () => {
    const { Node } = await harness();
    for (const location of ["beforeApi", "beforeSeed", "noPrompt", "noControl"]) {
        const values = [...current, editAware];
        if (location === "beforeApi") values.splice(5, 0, "");
        if (location === "beforeSeed") values.splice(9, 0, "");
        if (location === "noPrompt") values.shift();
        if (location === "noControl") values.splice(10, 1);
        const node = new Node();
        node.onConfigure({ widgets_values: values, properties: { [schemaKey]: 2 } });
        assert.equal(node.widgets.find(w => w.name === "rewrite_profile").value, editAware, location);
        assert.equal(node.widgets.find(w => w.name === "local_model").value, current[11], location);
        assert.equal(node.widgets.find(w => w.name === "seed").value, 0, location);
    }
});

test("Qwen resolves shared local actions and stale edit status through a reroute without changing fallback values", async () => {
    const { Node, frames, scans } = await harness();
    const node = new Node();
    const get = (n, name) => n.widgets.find(w => w.name === name);
    const flush = () => {
        while (frames.length) frames.splice(0).forEach(callback => callback());
    };
    const fallback = "贞贞平价小屋（推荐）";
    const local = "本地 GGUF（llama.cpp / Qwen，离线）";
    get(node, "api_mode").value = fallback;
    get(node, "input_mode").value = "图像编辑 / Image edit";
    get(node, "local_model").value = "fallback.gguf";
    node.inputs = [{ name: "provider_config", link: 4 }];
    const source = { type: "T8LLMProviderConfig", widgets: [
        { name: "provider", value: "Local Qwen" },
        { name: "local_model", value: "OpenUncensored.gguf", callback() { return 71; } },
    ] };
    const reroute = { type: "Reroute", inputs: [{ link: 5 }] };
    const graph = { _nodes: [node, source, reroute], links: new Map([[4, { origin_id: 2 }], [5, { origin_id: 3 }]]),
        getNodeById: id => id === 2 ? reroute : id === 3 ? source : null,
        onNodeConnectionChange: () => 88 };
    node.graph = source.graph = graph;
    node.onNodeCreated();
    node.onAdded();
    flush();
    const scan = node.widgets.find(w => w.name.includes("扫描 GGUF"));
    const signup = node.widgets.find(w => /获取.*API Key/.test(w.name));
    assert.equal(scan.hidden, false);
    assert.equal(signup.hidden, true);
    scan.callback();
    assert.deepEqual(scans, [source]);
    node.onExecuted({ t8_qwen_image21_status: [JSON.stringify({ profile: "edit_t8_v1", ratio: "3:2", structured: true })] });
    assert(node.widgets.some(w => w.name.includes("上次结果")));
    const model = get(source, "local_model");
    assert.equal(model.callback("AD.gguf"), 71);
    model.value = "AD.gguf"; // Host commits after callback.
    flush();
    assert(node.widgets.some(w => w.name.includes("配置已修改")));
    assert.equal(get(node, "local_model").value, "fallback.gguf");
    const provider = get(source, "provider");
    const refreshStrata = () => { restoreStrataVisibility(node); updateStrataVisibility(node); };
    provider.callback("Strata");
    provider.value = "Strata";
    flush();
    refreshStrata();
    assert.equal(scan.hidden, true);
    assert.equal(signup.hidden, true);
    provider.callback("Local Qwen");
    provider.value = "Local Qwen";
    flush();
    refreshStrata();
    assert.equal(scan.hidden, false);
    assert.equal(signup.hidden, true);
    provider.callback("Seedance NZ");
    provider.value = "Seedance NZ";
    flush();
    assert.equal(scan.hidden, true);
    assert.equal(signup.hidden, false);
    // An unresolved typed link is not a claim that the fallback cloud route applies.
    reroute.inputs[0].link = null;
    assert.equal(graph.onNodeConnectionChange(), 88);
    flush();
    assert.equal(scan.hidden, true);
    assert.equal(signup.hidden, true);
    node.inputs[0].link = null;
    node.onConnectionsChange();
    assert.equal(get(node, "api_mode").value, fallback);
    assert.equal(signup.hidden, false);
    get(node, "api_mode").callback(local);
    get(node, "api_mode").value = local;
    assert.equal(scan.hidden, false);
    scan.callback();
    assert.equal(scans.at(-1), node);
});

test("Qwen bypassed or muted known Shared Config restores fallback without disconnecting its wire", async () => {
    const { Node, frames } = await harness();
    const node = new Node(), events = new EventTarget();
    const flush = () => { while (frames.length) frames.splice(0).forEach(callback => callback()); };
    const source = { type: "T8LLMProviderConfig", mode: 0, widgets: [{ name: "provider", value: "Local Qwen" }] };
    const fallback = "贞贞平价小屋（推荐）";
    node.widgets.find(w => w.name === "api_mode").value = fallback;
    node.inputs = [{ name: "provider_config", link: 8 }];
    node.graph = source.graph = { events, _nodes: [node, source],
        links: new Map([[8, { origin_id: 3 }]]), getNodeById: id => id === 3 ? source : null };
    node.onNodeCreated();
    node.onAdded();
    flush();
    const scan = node.widgets.find(w => w.name.includes("扫描 GGUF"));
    const signup = node.widgets.find(w => /获取.*API Key/.test(w.name));
    assert.equal(scan.hidden, false);
    const mode = (v) => {
        source.mode = v;
        events.dispatchEvent(new CustomEvent("node:property:changed", { detail: { property: "mode" } }));
        flush();
    };
    for (const v of [4, 2]) {
        mode(v);
        assert.equal(scan.hidden, true);
        assert.equal(signup.hidden, false);
        assert.equal(node.inputs[0].link, 8);
    }
    mode(0);
    assert.equal(scan.hidden, false);
    assert.equal(signup.hidden, true);
});

test("subgraph provider scan and widgets track the actual source across the native output boundary", async () => {
    const { Node, frames, scans } = await harness();
    const node = new Node(), provider = { name: "provider", value: "Local Qwen" };
    const src = { id: 2, type: "T8LLMProviderConfig", mode: 0, widgets: [provider] };
    const inner = { _nodes: [src], getNodeById: id => id === 2 ? src : null,
        outputNode: { slots: [{ getLinks: () => [{ origin_id: 2, origin_slot: 0 }] }] }, events: new EventTarget() };
    const wrapper = { id: 3, subgraph: inner };
    const root = { _nodes: [node, wrapper], links: new Map([[6, { origin_id: 3, origin_slot: 0 }]]),
        getNodeById: id => id === 3 ? wrapper : null };
    src.graph = inner; inner.rootGraph = root; wrapper.graph = node.graph = root;
    node.inputs = [{ name: "provider_config", link: 6 }];
    node.widgets.find(w => w.name === "api_mode").value = "贞贞平价小屋（推荐）";
    node.onNodeCreated(); node.onAdded();
    const flush = () => { while (frames.length) frames.splice(0).forEach(fn => fn()); };
    flush();
    const scan = node.widgets.find(w => w.name.includes("扫描 GGUF"));
    assert.equal(scan.hidden, false);
    scan.callback(); assert.deepEqual(scans, [src]);
    provider.callback("T8 AI Workshop"); provider.value = "T8 AI Workshop"; flush();
    assert.equal(scan.hidden, true);
    assert.equal(node.widgets.find(w => w.name.includes("获取 AI 工坊 API Key")).hidden, false);
    src.mode = 2; inner.events.dispatchEvent(new CustomEvent("node:property:changed", { detail: { property: "mode" } }));
    flush();
    assert.equal(node.widgets.find(w => w.name.includes("获取贞贞 API Key")).hidden, false);
});

test("Qwen inside a subgraph resolves its parent provider without guessing between instances", async () => {
    const { Node, frames } = await harness();
    const node = new Node();
    const provider = { type: "T8LLMProviderConfig", widgets: [{ name: "provider", value: "Local Qwen" }] };
    const inner = { _nodes: [node], inputNode: { id: -19 }, links: new Map([[7, { origin_id: -19, origin_slot: 0 }]]) };
    const wrapper = { subgraph: inner, inputs: [{ name: "provider_config", link: 4 }] };
    const root = { _nodes: [provider, wrapper], links: new Map([[4, { origin_id: 1 }]]),
        getNodeById: id => id === 1 ? provider : null };
    node.graph = inner; inner.rootGraph = root; wrapper.graph = provider.graph = root;
    node.inputs = [{ name: "provider_config", link: 7 }];
    node.widgets.find(w => w.name === "api_mode").value = "贞贞平价小屋（推荐）";
    node.onNodeCreated(); node.onAdded();
    const flush = () => { while (frames.length) frames.splice(0).forEach(fn => fn()); };
    flush();
    const scan = node.widgets.find(w => w.name.includes("扫描 GGUF"));
    const signup = node.widgets.find(w => w.name.includes("获取贞贞 API Key"));
    assert.equal(scan.hidden, false);
    assert.equal(signup.hidden, true);
    root._nodes.push({ subgraph: inner, graph: root, inputs: [] });
    root.onNodeConnectionChange(); flush();
    assert.equal(scan.hidden, true);
    assert.equal(signup.hidden, true);
});

test("linked OpenAI Base URL preflight does not use the dormant literal address", async () => {
    const { Node, capabilities } = await harness();
    const node = new Node();
    node.widgets.find(w => w.name === "api_mode").value = "OpenAI兼容接口（备用）";
    node.widgets.find(w => w.name === "openai_base_url").value = "https://api.kimi.com/coding/v1";
    const pin = { name: "openai_base_url", link: 0 };
    node.inputs = [pin]; node.onNodeCreated();
    const action = node.widgets.find(w => w.name.includes("渠道能力预检"));
    action.callback();
    pin.link = null; action.callback();
    assert.deepEqual(capabilities.map(args => args[1]), ["", "https://api.kimi.com/coding/v1"]);
});
