import { app } from "../../scripts/app.js";
import { STRATA_API_MODE, restoreProviderLinks, effectiveStrata, restoreStrataVisibility, updateStrataVisibility } from "./strata_ui.mjs";

const IDS = new Set(["MiniMaxH3PromptEnhancerT8", "Seedance20PromptEnhancerT8", "MiniMaxMusic3PromptEnhancerT8",
    "YuE2MusicPromptEnhancerT8", "QwenImage21PromptEnhancerT8", "T8LyricWriter", "T8ArrangementPlanner", "T8LLMProviderConfig",
    "T8DirectedRevision", "T8LongFormPlanner", "T8ReferenceRoleMapper", "T8CreativeCandidateLab", "T8StoryboardPack",
    "T8MusicCreativeLab", "T8MusicVideoBeatSheet"]);

const GRAPH_OBSERVER = Symbol("t8StrataGraphObserver");
// A provider and its H3 consumer may sit on opposite sides of a wrapper.
// Keep other extensions' existing same-graph notifications unchanged.
function refreshConsumers(graph, writerOnly = false) {
    if (!graph) return;
    const pending = [graph.rootGraph || graph], seen = new Set();
    while (pending.length) {
        const scope = pending.pop();
        if (seen.has(scope)) continue;
        seen.add(scope);
        observeConnections(scope);
        for (const item of scope._nodes || []) {
            if (item.subgraph) pending.push(item.subgraph);
            if (item.t8StrataRemoved || item.t8H3ImageRemoved) continue;
            item.t8RefreshWriter?.();
            if (writerOnly) continue;
            if (scope === graph || item.t8UpdateApiMode || item.t8H3ImageRefresh) item.t8RefreshStrata?.();
        }
    }
    if (!writerOnly && !seen.has(graph)) {
        for (const item of graph._nodes || []) if (!item.t8StrataRemoved && !item.t8H3ImageRemoved) item.t8RefreshStrata?.();
    }
}

function observeConnections(graph) {
    if (!graph || graph[GRAPH_OBSERVER]) return;
    let pending = false;
    const schedule = () => {
        if (pending) return;
        pending = true;
        requestAnimationFrame(() => {
            pending = false;
            refreshConsumers(graph);
        });
    };
    graph[GRAPH_OBSERVER] = schedule;
    const original = graph.onNodeConnectionChange;
    graph.onNodeConnectionChange = function () {
        const result = original?.apply(this, arguments);
        // Changing a reroute's input does not notify the distant enhancer.
        schedule();
        return result;
    };
    graph.events?.addEventListener?.("node:property:changed", event => {
        if (event.detail?.property === "mode") schedule();
    });
}

function refresh(node) {
    restoreStrataVisibility(node);
    updateStrataVisibility(node);
    if (node.t8StrataNoticeWidget) {
        const report = node.t8StrataLastRun;
        node.t8StrataNoticeWidget.label = report
            ? `Strata：${report.model} · ${report.request_count} 次生成 · 不读取音频`
            : "Strata 桥接：使用已启动服务；高级连接参数在共享渠道配置";
    }
    if (effectiveStrata(node)) {
        if (!node.t8StrataWasActive) node.t8StrataPreviousSize = [...(node.size || [400, 200])];
        node.t8StrataWasActive = true;
        node.setSize?.([node.size?.[0] || 400, node.computeSize?.()?.[1] || node.size?.[1] || 200]);
    } else if (node.t8StrataWasActive) {
        node.t8StrataWasActive = false;
        node.setSize?.(node.t8StrataPreviousSize || node.size);
        // H3's saved mode or inline Advanced state may have changed while
        // masked. Rebuild from current controls, not the pre-link snapshot.
        node.t8UpdateApiMode?.();
    }
}

function install(node) {
    observeConnections(node.graph);
    if (node.t8StrataUIInstalled) return;
    node.t8StrataUIInstalled = true;
    const notice = node.addWidget("button", "Strata 桥接：使用已启动服务", "",
        () => {
            const report = node.t8StrataLastRun;
            const samples = report?.videos?.map(v => `${v.label}: ${v.sample_count} 个样本，${v.first_sample_s.toFixed(3)}–${v.last_sample_s.toFixed(3)}秒，最大间隙${v.max_sample_gap_s.toFixed(3)}秒`).join("\n") || "尚未执行视频采样；不宣称逐帧覆盖。";
            window.alert(`Strata 设置由上游共享渠道配置优先决定；断开后使用原节点设置。\n默认连接 ComfyUI 后端本机 127.0.0.1:8080，AUTO 使用服务当前模型。\n无需云端 API Key；认证服务使用独立 Strata 凭据。\nGGUF 的模型路径/上下文/卸载参数不控制此服务。\n取消仅请求结束本次连接，不保证显存释放；桥接不负责起停或卸载。\n${samples}`);
        }, { serialize: false });
    notice.serializeValue = () => undefined;
    node.t8StrataNoticeWidget = notice;
    node.t8RefreshStrata = () => refresh(node);
    for (const widget of node.widgets || []) {
        // Vue does not call consumers' foreground draw hooks. Forward
        // model and projector changes without running other Strata actions.
        if ((node.comfyClass || node.type)==="T8LLMProviderConfig" && ["local_model","local_mmproj"].includes(widget.name)) {
            const change = widget.callback;
            widget.callback = function () {
                const result = change?.apply(this, arguments);
                requestAnimationFrame(() => { if (!node.t8StrataRemoved) refreshConsumers(node.graph, true); });
                return result;
            };
        }
        if (!["api_mode", "provider"].includes(widget.name)) continue;
        const old = widget.callback;
        let pending = false;
        const reconcile = () => {
            if (node.t8StrataRemoved) return;
            refresh(node);
            if (widget.name === "provider") refreshConsumers(node.graph);
        };
        widget.callback = function (value) {
            restoreStrataVisibility(node);
            const result = old?.apply(this, arguments);
            // Never snapshot the previous Strata route over rows the enhancer
            // just updated. Some hosts assign the new value after this call.
            if (value === undefined || value === widget.value) reconcile();
            else if (!pending) {
                pending = true;
                requestAnimationFrame(() => { pending = false; reconcile(); });
            }
            return result;
        };
    }
    refresh(node);
}

app.registerExtension({
    name: "T8.StrataBridgeUI",
    beforeConfigureGraph(data) { restoreProviderLinks(data); },
    async beforeRegisterNodeDef(nodeType, data) {
        if (!IDS.has(data.name)) return;
        // Reload, removal and undo can change the shared route without a
        // provider widget callback or a connection event on the consumer.
        const providerChanged = node => {
            if (data.name === "T8LLMProviderConfig") node.graph?.[GRAPH_OBSERVER]?.();
        };
        const created = nodeType.prototype.onNodeCreated;
        const configured = nodeType.prototype.onConfigure;
        const executed = nodeType.prototype.onExecuted;
        const connected = nodeType.prototype.onConnectionsChange;
        const removed = nodeType.prototype.onRemoved;
        const added = nodeType.prototype.onAdded;
        nodeType.prototype.onNodeCreated = function () { created?.apply(this, arguments); install(this); };
        nodeType.prototype.onConfigure = function () {
            restoreStrataVisibility(this);
            const result = configured?.apply(this, arguments);
            updateStrataVisibility(this);
            providerChanged(this);
            requestAnimationFrame(() => refresh(this));
            return result;
        };
        nodeType.prototype.onExecuted = function (message) {
            executed?.apply(this, arguments);
            const value = message?.strata_bridge?.[0];
            if (value?.provider === "Strata") this.t8StrataLastRun = value;
            refresh(this);
        };
        nodeType.prototype.onConnectionsChange = function () {
            restoreStrataVisibility(this);
            const result = connected?.apply(this, arguments);
            requestAnimationFrame(() => refresh(this));
            return result;
        };
        nodeType.prototype.onRemoved = function () {
            this.t8StrataRemoved = true;
            providerChanged(this);
            this.t8StrataProbeGeneration = (this.t8StrataProbeGeneration || 0) + 1;
            return removed?.apply(this, arguments);
        };
        nodeType.prototype.onAdded = function () {
            const result = added?.apply(this, arguments);
            this.t8StrataRemoved = false;
            observeConnections(this.graph);
            providerChanged(this);
            requestAnimationFrame(() => { if (!this.t8StrataRemoved) refresh(this); });
            return result;
        };
    },
});
