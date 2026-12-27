export const NORMAL_ACTION = "normal";
export const RESTORE_ACTION = "restore_last";
export const RECOVERY_SLOT_PROPERTY = "t8_completion_recovery_slot";


export function newRecoverySlot() {
    const uuid = globalThis.crypto?.randomUUID?.();
    if (uuid) return `t8-${uuid}`;
    return `t8-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`;
}


// Multiple instances of one LiteGraph subgraph share the actual widget.
// The execution node, unlike the editor node, has a qualified id (e.g. 10:9).
// Keep the template slot in the saved workflow and qualify only the request.
function executionSlot(base, id) {
    if (!String(id).includes(":")) return base;
    const qualified = base + ":sg:" + id;
    // An invalid or too-long locator must never alias another instance.
    return base && /^[A-Za-z0-9._:-]{8,160}$/.test(qualified) ? qualified : "";
}

function serializeRecoverySlot(executionNode) {
    return executionSlot(this.value, executionNode?.id);
}

export function recoveryTarget(node, root, base) {
    if (!root || !node.graph || root === node.graph || !Array.isArray(root._nodes)) {
        return { id: node.id, slot: base };
    }
    const paths = [], visiting = new Set();
    function walk(graph, prefix) {
        if (visiting.has(graph) || paths.length > 1) return;
        if (graph === node.graph) {
            paths.push(prefix + node.id);
            return;
        }
        visiting.add(graph);
        for (const host of graph._nodes || []) {
            if (host.subgraph) walk(host.subgraph, prefix + host.id + ":");
        }
        visiting.delete(graph);
    }
    walk(root, "");
    if (paths.length !== 1) throw Error("无法确定唯一的子图实例，未请求恢复。 / No unique subgraph instance.");
    const slot = executionSlot(base, paths[0]);
    if (!slot) throw Error("子图恢复标识过长或无效。 / Invalid subgraph recovery ID.");
    return { id: paths[0], slot };
}

export function ensureUniqueSlot(node, slotWidget) {
    if (!slotWidget) return "";
    slotWidget.serializeValue = serializeRecoverySlot;
    const saved = node.properties?.[RECOVERY_SLOT_PROPERTY] || slotWidget.value;
    let slot = typeof saved === "string" ? saved.trim() : "";
    const duplicates = (node.graph?._nodes || []).some((other) => {
        if (other === node) return false;
        const otherSlot = other.widgets?.find((widget) => widget.name === "recovery_slot");
        const otherValue = other.properties?.[RECOVERY_SLOT_PROPERTY] || otherSlot?.value || "";
        return slot && String(otherValue).trim() === slot;
    });
    // Match completion_recovery._safe_slot before saving or submitting.
    const rotate = duplicates || !/^[A-Za-z0-9._:-]{8,160}$/.test(slot);
    if (rotate) slot = newRecoverySlot();
    slotWidget.value = slot;
    if (!node.properties || typeof node.properties !== "object" || Array.isArray(node.properties)) {
        node.properties = {};
    }
    node.properties[RECOVERY_SLOT_PROPERTY] = slot;
    if (rotate) node.graph?.change?.();
    return slot;
}


const WORKFLOW_OWNER = "t8_completion_workflow_owner_v1";
const slotControl = node => node.widgets?.find(w => w.name === "recovery_slot");

function graphTree(root) {
    const graphs = new Set(), pending = [root];
    while (pending.length) {
        const graph = pending.pop();
        if (!graph || graphs.has(graph)) continue;
        graphs.add(graph);
        if (graph.subgraphs?.values) pending.push(...graph.subgraphs.values());
        for (const item of graph._nodes || []) if (item.subgraph) pending.push(item.subgraph);
    }
    return graphs;
}

export function ensureWorkflowOwner(node, root, ownerProperty = WORKFLOW_OWNER) {
    if (typeof root?.id !== "string" || !root.id || !graphTree(root).has(node.graph)) return;
    const control = slotControl(node);
    if (!control) return;
    node.properties ||= {};
    if (node.properties[ownerProperty] !== root.id) {
        // A copied workflow has a new root UUID. Legacy slots without an owner
        // cannot authenticate their old cached result either: start afresh.
        node.properties[ownerProperty] = root.id;
        control.value = newRecoverySlot();
        node.properties[RECOVERY_SLOT_PROPERTY] = control.value;
        node.graph?.change?.();
    }
}

export function ensureAcrossGraphs(node, root) {
    const graphs = graphTree(root);
    if (!graphs.has(node.graph)) return;
    const control = slotControl(node), slot = node.properties?.[RECOVERY_SLOT_PROPERTY] || control?.value;
    if (!control || !slot) return;
    const duplicate = [...graphs].some(graph => (graph._nodes || []).some(other => other !== node
        && (other.properties?.[RECOVERY_SLOT_PROPERTY] || slotControl(other)?.value) === slot));
    if (duplicate) {
        control.value = newRecoverySlot(); node.properties ||= {};
        node.properties[RECOVERY_SLOT_PROPERTY] = control.value; node.graph?.change?.();
    }
}

// Run at attachment, configure, and save. A newly inserted copy must
// rotate before serializing the original, not the other way around.
export function ensureBoundSlot(node, root, serialized) {
    const control = slotControl(node);
    if (!control) return "";
    ensureUniqueSlot(node, control);
    ensureWorkflowOwner(node, root);
    ensureAcrossGraphs(node, root);
    if (serialized) {
        serialized.properties = { ...(serialized.properties || {}),
            [RECOVERY_SLOT_PROPERTY]: control.value };
        const owner = node.properties?.[WORKFLOW_OWNER];
        if (owner) serialized.properties[WORKFLOW_OWNER] = owner;
    }
    return control.value;
}


export function recoveryMessage(status) {
    if (status.recoverable) {
        const meta = status.creation_metadata;
        const provenance = meta?.director_skill
            ? `\n原结果来源 / Original result: ${meta.director_skill} v${meta.director_revision || "?"}${meta.authoring_revision ? ` · Authoring v${meta.authoring_revision}` : ""} · ${meta.output_language || "?"} · ${meta.output_mode || "?"}。恢复的是原稿，不是按当前 Skill 重新创作。`
            : "";
        return "已找到完整的本地结果检查点。恢复只读取内存，不会调用云端或再次扣费。" + provenance + cameraSelectionMessage(meta) + emotionSelectionMessage(meta) + hybridSelectionMessage(meta) + speechSelectionMessage(meta) + storyboardSelectionMessage(meta) + visualMarkerSelectionMessage(meta) + visualStyleSelectionMessage(meta);
    }
    if (status.state === "ambiguous_partial") {
        return `上次请求返回途中断开，只收到 ${status.partial_chars || 0} 个字符；为防止把截断提示词当成完整结果，节点不会自动输出这段内容，也不会重新扣费。`;
    }
    if (status.state === "ambiguous_no_checkpoint") {
        return "上游可能已经完成，但没有任何响应字节到达 ComfyUI。当前服务没有按 Chat Completion ID 查询结果的接口，因此无法安全取回，也不会偷偷重新提交付费请求。";
    }
    if (status.state === "failed") {
        return "上次执行失败，且没有完整结果检查点可恢复。";
    }
    if (status.state === "unavailable_oversize") {
        return "上次执行已成功，但完整输出超过内存恢复安全上限；原节点输出不受影响，本次不提供恢复缓存。";
    }
    if (status.state === "streaming" || status.state === "stream_complete" || status.state === "started") {
        return "上次请求仍处于本地记录的处理中状态，请稍后再点。";
    }
    return "当前 ComfyUI 进程中还没有这个节点的完整结果。先正常运行一次；重启 ComfyUI 会清空恢复缓存。";
}


export async function restoreCompletionResult({
    node,
    component,
    slotWidget,
    actionWidget,
    beforeQueue = null,
    fetchFn,
    alertFn,
    queuePrompt,
    currentRoot,
}) {
    const slot = ensureUniqueSlot(node, slotWidget);
    const { graph, id } = node;
    const root = currentRoot?.();
    let target;
    // The status request is asynchronous. An identically numbered node in
    // a reloaded graph would otherwise run normally, not in restore mode.
    const assertCurrent = () => {
        const owner = graph?.getNodeById?.(id);
        if (currentRoot?.() !== root || node.graph !== graph || node.id !== id
            || recoveryTarget(node, root, slot).id !== target.id
            || (graph?.getNodeById && owner !== node)
            || (Array.isArray(graph?._nodes) && !graph._nodes.includes(node))
            || node.properties?.[RECOVERY_SLOT_PROPERTY] !== slot || slotWidget.value !== slot
            || !node.widgets?.includes(slotWidget) || !node.widgets.includes(actionWidget)) {
            throw new Error("工作流或恢复节点已更改，请重新点击恢复。 / Workflow changed; please retry recovery.");
        }
    };
    try {
        if (typeof fetchFn !== "function" || typeof queuePrompt !== "function") {
            throw new Error("恢复运行环境不可用");
        }
        target = recoveryTarget(node, root, slot);
        const response = await fetchFn(
            `/t8-prompt-enhancer/completion-recovery/${encodeURIComponent(component)}/${encodeURIComponent(target.slot)}`,
            { cache: "no-store", headers: { Accept: "application/json" } },
        );
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const status = await response.json();
        assertCurrent();
        if (typeof status?.recoverable !== "boolean") throw new Error("无效的恢复状态 / Invalid recovery status");
        if (!status.recoverable) {
            alertFn?.(recoveryMessage(status));
            return { queued: false, status };
        }
        if (component === "MiniMaxH3PromptEnhancerT8" && status.h3_output_mode) {
            const saved = status.h3_output_mode === "relay" ? "Prompt Relay 编排"
                : status.h3_output_mode === "normal" ? "普通增强 / Normal" : null;
            const current = node.widgets.find(w => w.name === "relay_mode")?.value;
            if (saved && current && saved !== current) {
                alertFn?.('上次结果仍在，请将输出模式切回「' + saved + '」再恢复。 / Switch output mode to ' + saved + ' to restore the saved result.');
                return { queued: false, status };
            }
        }
        if (status.creation_metadata?.director_skill || cameraSelectionMessage(status.creation_metadata) || emotionSelectionMessage(status.creation_metadata) || hybridSelectionMessage(status.creation_metadata) || speechSelectionMessage(status.creation_metadata) || storyboardSelectionMessage(status.creation_metadata) || visualMarkerSelectionMessage(status.creation_metadata) || visualStyleSelectionMessage(status.creation_metadata)) alertFn?.(recoveryMessage(status));
        // Keep recovery_action normal until any asynchronous queue check
        // finishes, then verify that the same workflow still owns this slot.
        const ready = beforeQueue?.();
        if (typeof ready?.then === "function") await ready;
        assertCurrent();
        actionWidget.value = RESTORE_ACTION;
        if (await queuePrompt(0, 1, [String(target.id)]) === false) {
            throw new Error("恢复未入队 / Recovery was not queued");
        }
        return { queued: true, status };
    } catch (error) {
        alertFn?.(`恢复检查失败：${error?.message || error}`);
        return { queued: false, error };
    } finally {
        actionWidget.value = NORMAL_ACTION;
        node.setDirtyCanvas?.(true, true);
    }
}

export function visualStyleSelectionMessage(meta) {
    let text = "";
    for (const kind of ["color", "creator"]) {
        const block = meta?.[kind + "_style"];
        const keys = ["style_id", "resource_revision", "resource_sha256", "adapter_revision", ...(kind === "color" ? ["scope"] : [])];
        if (block && Object.hasOwn(block, "execution_mode")) {
            if (block.execution_mode !== "h3_experimental") continue;
            keys.push("execution_mode");
        }
        if (!block || typeof block !== "object" || Array.isArray(block) || Object.keys(block).length !== keys.length
            || !keys.every(k => typeof block[k] === "string")
            || !/^(?:00[1-9]|0[1-9][0-9]|1[0-9]{2}|200)$/.test(block.style_id)
            || block.resource_revision !== "1.0.0" || block.adapter_revision !== "1.0.0"
            || !/^[0-9a-f]{64}$/.test(block.resource_sha256)
            || (kind === "color" && !["color_only", "color_and_light"].includes(block.scope))) continue;
        text += "\n上次风格选择 / Previous " + kind + " selection: #" + block.style_id + " v" + block.resource_revision
            + (kind === "color" ? " · " + block.scope : "")
            + (block.execution_mode === "h3_experimental" ? " · H3强化试验 / H3 experimental (Seedance: ordinary On)" : "")
            + "。恢复原稿，不应用当前选择；记录不代表语义或成片效果验收。";
    }
    return text;
}

function visualMarkerSelectionMessage(meta) {
    const m = meta?.h3_visual_marker;
    if (m?.revision !== "1.0.0" || m.status !== "enhancer_reference_matched"
        || !Number.isInteger(m.picture) || m.picture < 1 || m.picture > 11
        || !Number.isInteger(m.marker_count) || m.marker_count < 2 || m.marker_count > 64
        || !Number.isInteger(m.relation_count) || m.relation_count < 1 || m.relation_count > 128
        || m.downstream_verified !== false || m.semantic_verified !== false) return "";
    return `\n上次 H3 空间标记 / Previous visual marker: v1.0.0 · Picture ${m.picture} · ${m.marker_count} markers · ${m.relation_count} relations。仅验证增强器附件，未认证下游绑定、角色语义或成片；恢复原稿，不套用今天的标记配置。`;
}

function cameraSelectionMessage(meta) {
    if (!["auto", "strong"].includes(meta?.combat_camera_mode)
        || !["follow", "prefer_continuous"].includes(meta?.combat_camera_continuity)
        || !["natural", "stylized"].includes(meta?.combat_camera_impact)) return "";
    const mode = { auto: "AUTO", strong: "强化 / Strong" }[meta?.combat_camera_mode];
    const continuity = { follow: "沿用原设定 / Follow", prefer_continuous: "偏好连续 / Prefer continuous" }[meta?.combat_camera_continuity];
    const impact = { natural: "写实 / Natural", stylized: "风格化 / Stylized" }[meta?.combat_camera_impact];
    if (!mode || !continuity || !impact || meta?.combat_camera_revision !== "1.0.0") return "";
    return `\n上次战斗运镜选择 / Previous camera selection: ${mode} · ${continuity} · ${impact}。恢复原稿，不按当前配置重新生成；选择记录不代表效果验收。`;
}

function emotionSelectionMessage(meta) {
    if (meta?.emotion_strategy !== "tudou_emotion" || meta?.emotion_revision !== "1.0.0") return "";
    return "\n上次情绪策略 / Previous emotion strategy: 土豆-情绪演绎 v1.0.0。恢复原稿，不按当前模式重新生成；选择记录不代表成片效果验收。";
}

function storyboardSelectionMessage(meta) {
    if (meta?.storyboard_strategy !== "v20_storyboard" || meta?.storyboard_revision !== "1.0.0") return "";
    return "\n上次分镜策略 / Previous storyboard strategy: 分镜强化（实验） v1.0.0。恢复原稿，不套用当前开关；仅记录方法，不代表分镜或成片已通过验收。";
}

function hybridSelectionMessage(meta) {
    if (meta?.h3_task !== "Hybrid" || meta?.h3_family !== "reference_six" || meta?.hybrid_revision !== "1.0.0"
        || !Number.isInteger(meta?.hybrid_picture_count) || meta.hybrid_picture_count < 1 || meta.hybrid_picture_count > 11
        || !Number.isInteger(meta?.hybrid_video_count) || meta.hybrid_video_count < 0 || meta.hybrid_video_count > 3) return "";
    return `\n原结果模式 / Original task: Hybrid · 六段参考格式 / Six fields · ${meta.hybrid_picture_count} images / ${meta.hybrid_video_count} videos。恢复原稿，不按当前模式重新生成；非成片效果验收。`;
}

function speechSelectionMessage(meta) {
    const speech = meta?.speech_reference;
    if (speech?.schema_version !== "t8-speech-reference/v1" || !["reference", "keep_dialogue"].includes(speech.purpose)
        || !Number.isInteger(speech.cue_count) || speech.cue_count < 0 || speech.cue_count > 10000) return "";
    return `\n原语音参考 / Original speech: ${speech.purpose === "keep_dialogue" ? "用户指派保留对白" : "仅参考理解"} · ${speech.cue_count} 条段级语句。恢复原稿，不重新识别，也不套用当前字幕或角色映射。`;
}
