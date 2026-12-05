# Qwen4-35B-A3B 本地 GGUF

沿用现有“本地 GGUF”渠道和共享 Provider Config，不新增节点、字段或保存布局。
旧默认模型和云端渠道不变；第三方模型是否响应特定内容不属于兼容性承诺。

## 放置位置

- 主模型：`ComfyUI/models/LLM/` 或任意子目录，历史 `LLM/Qwen3.8/` 继续兼容。
- 视觉投影器：可与主模型同放 `LLM/`，也可放原有
  `ComfyUI/models/clip_vision/` 或其子目录。
- 外部目录：在 **ComfyUI 根目录**的 `extra_model_paths.yaml` 中注册 `LLM`；
  外部视觉专用目录可注册 `clip_vision`。无需复制权重到插件目录。

```yaml
my_local_gguf:
    LLM: |
        /your/models/OpenUncensored
        /your/models/AtomicChat-AD
    clip_vision: /your/models/vision-projectors
```

填自己的本机路径，完整重启 ComfyUI，再点击节点的“检查本地 Qwen 安装 / 扫描 GGUF”。
工作流保存相对条目标识，不保存这些绝对目录。视觉目录中的普通 CLIP safetensors
不进入 GGUF 下拉；视觉目录中的语言模型也不会被当成投影器。
同名外部资产不会被隐藏，冲突项使用不含绝对路径的 `@roots/…` 标识。
既有首根目录的标识保持兼容；更改注册根目录顺序后应重新确认同名资产选择。

## 两套来源不可按 general.name 合并

| 主模型文件 | AUTO 对应投影器文件 |
| --- | --- |
| `Qwen4-35B-A3B-Uncensored-Q4_K_M.gguf` | `mmproj-Qwen4-35B-A3B-Uncensored-BF16.gguf` |
| `Qwen4-35B-A3B-Uncensored-AD-Q4_K_M.gguf` | `mmproj-Qwen4-35B-A3B-BF16.gguf` |

这两份主模型实际架构均为 `qwen4exp`，且 `general.name` 相同。
AUTO 对已知资产名使用上述独立配对，再检查架构、模型规模和投影维度。
重命名后不再能靠已知资产名证明来源，建议显式选定对应投影器。
缺失或存在多个相同优先级的来源配对时明确失败，不静默改选另一套。
两者视觉 merger 的类型虽然是 `qwen3vl_merger`，语言模型并不是 Qwen3。

## 运行时与资源

- Qwen4 Python 路径要求带 Qwen4 支持的构建；本次接入使用
  [JamePeng llama-cpp-python 0.4.10](https://github.com/JamePeng/llama-cpp-python/releases/tag/v0.4.10-cu130-win-20261205)
  的原生 `mmproj_path` / 模型内置模板接口。不回退到 Qwen3 固定模板。
- Wheel 必须匹配 **ComfyUI 实际 Python、系统、CUDA**。节点运行时不自动安装或升级。
  旧构建会在加载前给出说明。GitHub 安装仅对 Qwen4 优先使用该 Python 后端；
  旧模型保留原来的 server → PATH → Python 回退顺序。Registry 使用同一 Qwen4 合同。
- 文字任务不加载 mmproj。视觉任务使用原生 Generic MTMD 和 GGUF 模板。
  thinking 关闭对应 `off`；旧界面的 `medium` 仅在 Qwen4 边界映射为 `high`，
  `low` / `xhigh` 保留原意。不改变其他模型的保存值或采样合同。
  原生解码默认隐藏 `</think>` 控制 token；Qwen4 适配器仅保留该边界，
  把思考与最终正文分开，避免两者粘连。没有完成最终答案时明确报错，
  不把截断的思考当作提示词。JSON 正文中的字面标签保留。
- 两个 Q4 主文件约 33.5 / 35.9 GiB，另有约 861 MiB 投影器、KV cache 和运行缓冲。
  A3B 不代表只需 3B 权重内存。16GB 显卡需 CPU/RAM offload，建议先用
  16K 上下文、2K 输出、关闭 thinking；更大上下文或多图会增加资源消耗。
- 沿用共享推理锁、驻留/执行后卸载和取消机制。切换模型、投影器、上下文或
  同路径权重被替换时重新加载，避免沿用旧实例。

## 图像编辑

Qwen Image 节点选“图像编辑”，连参考图并写明确编辑指令。
沿用 1.43.1 的编辑合同，即使旧工作流仍保存 Classic，也不会退化为整图反推。
画布顶栏“运行”会执行工作流。节点内“运行 Qwen Image 提示词优化”只执行其连接的
T8 Show Text 预览，不运行下游生图节点；没有提示词预览时会自动补一个。
恢复上次结果复用这条预览链路，不发起新的模型请求；清空当前提示词或断开参考图也能恢复历史结果。
复制工作流不会继承原工作流的恢复记录。子图使用主画布的运行入口。
接入共享 Provider Config 时，扫描和状态以实际共享模型为准；未连接时恢复节点自身设置。
本地模型可发现、能加载、能执行特定测试与下游实际出图质量，是不同验收层级。
测试范围和实测结果记录在本地 roadmap 与验收记录中，不宣称所有提示词普遍服从。
