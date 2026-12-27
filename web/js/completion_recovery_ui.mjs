import { api } from "../../scripts/api.js";
import { app } from "../../scripts/app.js";
import {
    NORMAL_ACTION,
    ensureUniqueSlot,
    ensureBoundSlot,
    restoreCompletionResult,
} from "./completion_recovery_core.mjs";



function hideInternalWidget(widget) {
    if (!widget) return;
    if (!("t8RecoveryOriginalType" in widget)) {
        widget.t8RecoveryOriginalType = widget.type;
        widget.t8RecoveryOriginalComputeSize = widget.computeSize;
        widget.t8RecoveryOriginalDisplay = widget.element?.style.display || "";
    }
    widget.type = "converted-widget";
    widget.computeSize = () => [0, -4];
    widget.hidden = true;
    if (widget.element) {
        widget.element.dataset.shouldHide = "true";
        widget.element.style.display = "none";
        widget.element.hidden = true;
    }
}


export function addCompletionRecoveryButton(node, component, { workflowScoped = false, beforeQueue = null, queuePrompt = (...args) => app.queuePrompt(...args) } = {}) {
    const slotWidget = node.widgets?.find((widget) => widget.name === "recovery_slot");
    const actionWidget = node.widgets?.find((widget) => widget.name === "recovery_action");
    if (!slotWidget || !actionWidget) return null;
    hideInternalWidget(slotWidget);
    hideInternalWidget(actionWidget);
    actionWidget.value = NORMAL_ACTION;
    ensureUniqueSlot(node, slotWidget);

    let recovering = false;
    const button = node.addWidget(
        "button",
        "🔄 恢复上次云端结果（不重新生成）",
        "只读取当前 ComfyUI 进程中的完整检查点；不会发送新的付费请求",
        async () => {
            if (recovering) return;
            recovering = true;
            try {
                node.t8EnsureRecoverySlot?.();
                await restoreCompletionResult({
                    node,
                    component,
                    slotWidget,
                    actionWidget,
                    beforeQueue,
                    currentRoot: () => app.rootGraph || app.graph,
                    fetchFn: (...args) => api.fetchApi(...args),
                    alertFn: (message) => window.alert(message),
                    queuePrompt,
                });
            } finally {
                recovering = false;
            }
        },
        { serialize: false },
    );
    button.serializeValue = () => undefined;
    // These legacy serializers deliberately exclude the hidden fields.
    // Keep both published widget arrays intact; bind only the node properties.
    const propertyOnly = component === "Seedance20PromptEnhancerT8" || component === "MiniMaxMusic3PromptEnhancerT8";
    if (workflowScoped || propertyOnly) {
        node.t8EnsureRecoverySlot = serialized => ensureBoundSlot(node, app.rootGraph || app.graph, serialized);
        // LiteGraph can configure a clone before it has a graph.
        const added = node.onAdded;
        node.onAdded = function () {
            const result = added?.apply(this, arguments);
            this.t8EnsureRecoverySlot?.();
            return result;
        };
    } else {
        node.t8EnsureRecoverySlot = () => ensureUniqueSlot(node, slotWidget);
    }
    if (propertyOnly) {
        const configure = node.onConfigure;
        node.onConfigure = function () {
            const result = configure?.apply(this, arguments);
            actionWidget.value = NORMAL_ACTION;
            this.t8EnsureRecoverySlot?.();
            return result;
        };
        const serialize = node.onSerialize;
        node.onSerialize = function (data) {
            const result = serialize?.apply(this, arguments);
            this.t8EnsureRecoverySlot?.(data);
            return result;
        };
    }
    return button;
}
