# HappyWan 提示词增强器（T8）

节点 ID：`HappyWanPromptEnhancerT8`。它负责**写词**，不是 HappyWan 视频生成器。写词 LLM 和最终视频模型是两个选择：本地 Qwen4 等 GGUF 可以写提示词，`happywan` 和 `happywan-prime` 是下游的视频模型。只为检查提示词，不需要发起付费视频任务。

## 第一次使用：只跑文字

1. 在主画布搜索 **HappyWan**，把增强器的 **当前段提示词** 直接接到 **T8 显示文本**。也可以导入[文生示例](../example_workflows/happywan_text_example.json)；示例中的视频生成、保存节点默认禁用。
2. 选写词渠道。默认本地 GGUF，须先安装支持所选模型的运行时并放入模型权重；纯文字不需要视觉投影器。已有共享渠道配置时可接 **T8 LLM Provider Config**。使用云端 LLM 可能产生写词费用。
3. 输入「雨停后，摊主慢慢卷起遮雨布；固定机位，不加字幕」，任务选 `text`。点节点上的 **只运行提示词增强**，不要点整图运行。预检看当前接线；复制和上次诊断读取已有结果。上游若有外部生成节点或在不明确的子图中，先保存素材，在主画布用加载节点接入。
4. 确认需要出片后，才启用官方视频节点并接同一批素材。将**首输出**接到官方模型选项下的 **prompt**（必要时转为输入）。按下表核对视频节点本身的模式、时长和画幅；增强器不会自动配置、上传素材到或运行该视频节点。

## 选哪种任务，怎么接

| 场景 | 任务及输入 | 下游或示例 |
| --- | --- | --- |
| 一句话创意 | `text`，不接参考素材；用户指令不是要画在屏幕上的文字 | [文生](../example_workflows/happywan_text_example.json) → HappyWan Reference to Video，无参考输入 |
| 引用素材 | `reference`，图、视频、音频分组连接；用「素材用途 JSON」说明哪份用于身份、运镜或声音。只给素材时也要给出用途，不能指望节点猜任务 | [多参考](../example_workflows/happywan_reference_example.json) → HappyWan Reference to Video |
| 锁定开始或结束画面 | `first`、`last` 或 `first_last`，接首帧、尾帧或两者；不混用普通参考 | [关键帧](../example_workflows/happywan_image_example.json) → HappyWan Image to Video |
| 只改原片一处 | `edit`，单独接「编辑 / 延长源片」。例：**只把原片第 3–5 秒桌上的蓝杯换成白杯，保留机位、对白和环境声。** 只想改声音时，「授权修改的领域」填 `声音`，不要开放运镜、剧情或表演 | [编辑](../example_workflows/happywan_edit_example.json) → HappyWan Video Edit；画幅 adaptive、时长自动 |
| 往前或往后续写 | 接一段源片；要续演原片末尾或补写原片之前，在提示词中写清对应起点。所选时长指**新增片段**，不包含原片 | [延长](../example_workflows/happywan_extend_example.json) → HappyWan Video Extend；画幅 adaptive |
| 双向延长 / 两段补齐 / Remix | `extend_both`、`bridge`、`remix` 返回**创作方案**，不要直接当成官方单向延长请求。`bridge` 另接后段参考视频 | 先看报告与设置，手动拆分；RunningHub 格式同样不代表已提交或已验证可执行请求 |

延长方向按**原片时间轴**读：`extend_forward` 是末帧之后（`extension_direction: after_source`）；`extend_backward` 是首帧之前（`before_source`）。双向规划为 `both_ends`。该字段是设置 JSON 的阅读提示，不是要额外提交的 API 字段；请把方向写进下游正文。

参考图/视频示例请用自己的本地文件替换加载项；编辑/延长示例也可将附带的 [3 秒参考视频](../example_workflows/happywan-3s.mp4) 加载至 ComfyUI。不要把需要编辑的源片仅作为普通参考。

**编号按真实连接重排。** Comfy 目标使用 `@Image1`、`@Video1`、`@Audio1`，百炼目标使用「图1」「视频1」「音频1」。在编辑模式中源片占第一个视频编号。稀疏槽位（例如只接 `image3`）不等于第 3 张已连接图片；请以绑定 JSON 为准，在官方节点按相同顺序接线。若用户要求招牌逐字显示 `@Image1`，增强器保留原文，但官方下游可能仍把它解释为引用，导出前看报告。

素材用途以**本节点的逻辑槽名**为键，例如：

```json
{"image3":{"role":"只参考外套，不沿用背景"},"source_video":{"role":"原动作和环境音保持","source_window":[3,5],"target_window":[3,5]}}
```

此例只有在 `image3` 和 `source_video` 均已连接时有效。原片第 7–9 秒供观察，与成片第 0–2 秒要发生什么，是两件事。单次参考上限为 50 张图、10 个视频、10 个音频；视频与音频分别累计最多 45 秒。写词 LLM 的视觉预算可能低于下游上限。视频抽帧不等于听过声音，提交整段视频不等于查验每帧；音色参考、沿用原录音和 BGM 卡点应由用户分别指定。需转写证据可连接 **T8 Speech Reference**。不希望给云端传图时，选 `description_only` 并填「素材与角色说明」；传参考画面到云端需要显式允许。

**只改哪一段、哪个人、什么属性？** 例如 85 秒方案的第一段 40 秒、第二段 45 秒。写 `{"image3":{"part":2,"actor":"阿南","attribute":"外套","role":"只参考袖口","target_window":[40,43]}}`，表示仅在**第 2 段自身** 40–43 秒参考袖口，不是全剧的第 40–43 秒，也不改变阿南的脸。省略 `part` 就适用于每一段，因此同一数值范围须对每段都有效，与当前选段无关。`source_window` 始终相对原素材。没有时间码可以写 `"target_window":"听见第一声铃响后"`，不会被当作精确秒数。编辑智能时长以已知源片长度作可行性上界，不保证精确成片长度；普通智能时长只能检查模型上限。

## 导演、台词和多段短剧

- **普通创意**选 `basic`；只想借白模站位或运镜选 `clay`，不生成白模、场景或预演视频。**短剧**选 `local_drama`，指向自己有权使用的 v2.0 导演包（外层目录或内含 `SKILL.md` 的目录）。自定义目录须在服务端可信根内；可配置 `T8_HAPPYWAN_SKILL_ROOTS`、`T8_HAPPYWAN_DRAMA_SKILL` 后重启。若本地包缺失、文件版本不匹配或路径不可信，可改回 `basic`，而不是跳过核验。
- 官方 PE/白模指引采用独立编写的适配规则；可核对本地固定版本。用户的短剧 v2.0 **不是阿里官方 Skill**。不会自动安装、更新或执行 Skill 文件中的命令。已启用与因冲突暂停的层见报告。选了定向创作时，它优先于短剧、案例或模板；表演、角色圣经、空间、色彩等只在其授权范围内辅助。
- 普通人物先用 **AUTO**，现有反应需要组织可用**强化**，已有表演需要深度重组可用**极致**；**土豆-情绪演绎**是独立演法（如含笑但声线紧张），不是更高一档强度。固定表情、产品和空镜不必加戏。连接表演配置时以外部配置为准。不会把 H3 的发声标签当成 HappyWan 协议。
- 逐行写入「逐行锁定的原文」，保留对白、语言与标点。镜数设为 1 时不应多切镜头。中文对白的时长估算只作提示，不是 API 的统一语速限制，也不允许为了赶时长改锁词。
- 一个下游片段可指定 2–45 秒或 `-1` 智能时长。以 [85 秒短剧示例](../example_workflows/happywan_drama85_example.json) 为例：得到 40 秒＋45 秒两份正文，`active_part=2` 时首输出和设置对应第二段，第二段的时间轴从 0 开始。交接状态不是已生成的尾帧；获得真实尾帧后再接入。勾选剪辑/双封面方案只要文字建议，不运行 FFmpeg、出图或发布。

## 五路输出与检查

**云端素材权限**：本地 GGUF 不上传素材。选工坊或 Seedance 写词渠道并允许发送素材时，原视频文件及其内嵌音轨都可能被发送；不能确认可分享声音时，请选本地或 `description_only`。这与“成片保留音轨”是两个不同的开关。整段上传拒绝未另存的裁剪源；写词端单个视频上限 50 MiB，云端预检的整批图像像素与原视频字节预算 96 MiB，与下游视频模型的素材额度分开。

| 输出（顺序从 0 开始） | 用途 |
| --- | --- |
| 0 · `enhanced_prompt` | **当前段正文**；只有这路接官方视频节点的 prompt |
| 1 · `generation_settings_json` | 当前段的目标模型、任务、时长、画幅、音轨和方案状态；手动配置视频节点 |
| 2 · `media_bindings_json` | 素材槽与目标编号、用途、已知元数据及写词模型的接收方式；不替代实际图像/视频/音频线 |
| 3 · `segments_json` | 全部独立段、时长、交接及可选后期计划；不要将整份 JSON 当作单段正文 |
| 4 · `enhancement_report_json` | 查看写词渠道、素材证据、导演选择、质量警示及调用数；不用于出片 |

质量 `off` 不作可选写作建议，**仍检查**锁词、非法引用、格式等硬错误；`check` 只检查，不追加写词请求；`repair` 最多追加一次修复，可能产生一次额外 LLM 费用。恢复按钮读取此前完整结果，不重新生成；恢复不是按当前参数重写。输入不符合模式、分段选择越界、没有有效稿等错误不要当作成功结果。格式检查不等于观众会看到预期的表演，也不等于付费视频已生成。

**已有多段稿，不想重新写？** 调整「输出第几段」，点 **从上次结果切换段 / Select cached part**。它从该节点上次完整的分段稿中切出选段（内部动作 `select_part`），同步当前正文与设置，不提交写词或视频任务。若改了创意、素材或导演配置并希望新要求生效，应重新点「只运行提示词增强」，而不是切段。

**哪些能改，哪些不能？** 创意里的事实是语义约束，不是必须原样显示或朗读的台词。改写可调整镜头组织、措辞和气氛，但不应改变谁先取得道具、如何取得、各事件顺序、最后把什么交给谁。真正需要逐字逐标点保留的才放进「逐行锁定的原文」。对明显否定已给事件的文本可报错；关系可疑但不能确定时，报告会标出需要核对的事件序号，不能只凭缺了某个词就断言跑题。修复只针对报告的问题；若修复失败，最多保留已通过硬检查的原稿，不能把硬检查失败的稿当作可用结果。

## 来源

[HappyWan 官方提示词指南](https://help.aliyun.com/zh/model-studio/happywan-video-generation-prompt-guide) · [百炼 API 与素材约束](https://help.aliyun.com/zh/model-studio/happywan-video-generation-api-reference) · [官方 Skill 索引](https://www.happywan.cn/.well-known/agent-skills/index.json)（[中文 PE](https://www.happywan.cn/.well-known/agent-skills/happywan-pe/SKILL.md) / [白模](https://www.happywan.cn/.well-known/agent-skills/happywan-clay-render/SKILL.md)）· [Comfy 官方工作流](https://comfy.org/happywan)。
