# 可灵 4.5 写词工作流 / Kling 4.5 prompt workflows

**节点 ID：** `Kling45PromptEnhancerT8`，分类 `T8/Kling`。这是独立写词节点，不是用 H3 模板换名。采用 T8star 视觉运动导演与声画编排方法；服务端能力、写作建议和实际成片是三回事。它不接管下游账号、视频生成、付费重试或剪片。

## 从哪里开始

完整重启 ComfyUI 并强制刷新前端。在节点搜索可灵 4.5 或 Kling 4.5。先用下面的示例，连接第一路到 T8 显示文本。**仅增强提示词**要求主画布上的节点已启用；找不到安全的文本预览时会新建一个。ComfyUI 顶部的全图运行仍可能执行其他节点。

| 导入示例 | 操作和预期 |
| --- | --- |
| [文生单镜](../example_workflows/kling45_text_example.json) | 8 秒，低机位连续跟纸船到雨靴前，不切镜。 |
| [首尾帧](../example_workflows/kling45_frames_example.json) | 用首尾两张色卡演示换光，两图是时间端点。换成自己的图后改写动作。 |
| [多参图](../example_workflows/kling45_reference_example.json) | 两张色卡同时约束两只船。把多参1、2换成自己的图，并同步改用途。 |
| [45 秒六镜](../example_workflows/kling45_laundry45_example.json) | 洗衣店留灯。交付轴切点 6、13、21、28、38，合计 45 秒。 |
| [45 秒 60 镜 MV](../example_workflows/kling45_mv60_example.json) | 120 BPM 为输入假设。高密度写词分批进行，镜头平均仅 0.75 秒，须检查可辨性。 |
| [局部返修](../example_workflows/kling45_revise_example.json) | 修改 4–6 秒的钥匙交接，其他行由程序原样拼回。 |
| [分段](../example_workflows/kling45_segments_example.json) | 60 秒两段，**每条 4 镜**。用“从上次方案切换段”读取另一条，而不是重跑整个工作流。 |

示例只带文字预览。图例用 ComfyUI 的纯色图，方便测试接线，不依赖外部媒体。示例不锁死本机 GGUF 文件名，不保存私有章节、API Key、上次结果或缓存身份。导入后选自己的写词模型。

## 先做四个选择

1. **目标入口**决定提示词、建议时长与引用语法。下表为该节点采用的写作约定，不能视为所有平台实时可用性的保证。
2. **任务**：auto 按接线判断；text、first、first_last、last、reference 显式选创作方式；reconstruct 用参考材料重新创作；revise 局改；analyze 只拆解。需要图的任务不静默变成纯文。
3. **素材职责**：首尾只能定开始、结束。多参图按连接顺序逐路指定身份、服装、物件、布景或风格。选择“参考图仅分析”后，多参图可辅助写作，但不占下游图号。多图批次先拆成独立图片。端口删改、素材换序后要重看角色表。
4. **写词渠道**：选择本地 GGUF、共享配置、已配置的云模型或 Strata。目标入口与写词提供方无绑定关系。T8 Offline 仅排版已有逐镜文稿，镜数须匹配非空行数，无需模型，不能拆片和局改，不在模型出错时偷偷回退。

| 目标 | 模式 | 单条生成时长 | 使用要点 |
| --- | --- | --- | --- |
| comfy | 文、首、首尾、仅尾 | 3–45 整秒 | 双帧 `@Image1`、`@Image2`；仅尾为 `@Image1`，只确认宿主规则，未验证服务端。 |
| web | 文、首、首尾 | 3–45 整秒 | 首尾写成时间关系，不伪造额外槽位。 |
| api | 文、首、首尾或独立多参 | 3–45 整秒 | 参考 ID 如 `@image_1`，与首尾互斥；默认 director，不承诺 precision 权限。 |
| zzai | 文、首、首尾或多参 | 4–45 整秒 | 多参为“图1”或“Image 1”；帧模式不指定比例。 |
| vibex | 多参写作约定 | 3–45 整秒 | 使用 `@image_1` 等并在目标端核对实际条目。其他任务不能当成已验证的绑定。 |

点 **素材预检 / Inspect** 核对当前接线、上游可用的缩略图、每张图的用途和预计引用。这里不执行上游，也不上传图片；缓存缩略图可能滞后。例：只接 image1 和 image4 时，API 入口的 image4 预计对应 `@image_2`，但用途框仍写 `image4:布景`。切回纯文字后，已断开的参考图用途不会继续参与写词。断开中间的接线可能使其余图片前移，重新核对用途后再运行。实际编号以本次 `bindings_json` 为准。预检估算当前输入，不等于上次成功的结果。上游值尚不可用时以实际执行为准。

视频与音轨只为写作提供证据，不伪造可灵端附件。原片模式可能包含原声；本地 GGUF、OpenAI 兼容和 Strata 请选 `visual` 抽帧。切换写词渠道后可以先点预检，不会自动打开外发授权。指令、台词与画面文字不是一回事。多参示例的用途可以写成：

    image1:服装剪裁和颜色；不改变角色身份
    image2:玻璃门、柜台和人物的相对位置

## 时间、镜头、预算

- 交付秒数和镜头数都填 0，导演选自动。输入“女人跳 KPOP，45 秒视频，60 个镜头”可规划一条 45 秒、60 镜 MV。时长不明确时按 10 秒并提示。也能读“时长（秒）：45，镜头数：60”。手填数值优先，镜数 1 为连续镜头。手填切点用逗号分隔，只填交付轴上的内部切点，例如 3 镜填 `2,5`，也可填 `00:02,00:05`。已填写的切点会留在主面板；返修或切换为多条前请清空。
- 生成时长取入口下限与交付时长向上取整的较大值。留窗采用左闭右开。2 秒保尾在真真按 4 秒生成，交付取 [2,4)。2 秒保双端在 3 秒生成轴下建议画面 1.5 倍速，音频不自动重定时。自由留窗允许在高级设置中指定起点。
- 单条交付 1–45 秒；更长请选 segments。按条分配时长与字数，总目标字数是全部正文的软目标，非模型 Token 数，优先保动作、锁定词、句尾。每条镜数 0–120；高密度会按同一时间表分批请求。缺镜或整镜重复不能算完成。
- 第一条就是第一段，不是第一镜。切段和恢复只读**旧方案**，不把当前新素材混入旧方案。缓存限本进程，过期、重启、工作流身份改变或正文过长时不可用。
- 重写强度影响写词采样；检查默认只发建议。选择 repair 最多另发一次修正请求；云端可能收费。传输失败和输出被截断不自动重试。明确互斥的素材、错误图号、缺失镜头和未经授权的画面不会送入下游。

## 已有分镜怎么用

要按现有切点扩写，把连续时间码和动作一起粘贴到「创意」，每镜一行。交付秒数、镜头数填 0，切点留空。例如：

    0–2秒：小舟贴近码头，船头抬起。
    2–7秒：岸上的人拉住缆绳，船身逐渐平稳。
    7–9秒：船夫说“慢一点”，松开撑杆。

这会得到一条 9 秒、3 镜的正文，切点为 2 和 7 秒。只有一行如“0–6秒：小猫从窗台跳下。”也按 6 秒单镜处理。时间表须从零开始、首尾连续；不完整时请明确填写时长和切点。手填控件优先。逗号和分号不是剪辑指令；「停 2 秒」和对白中的时间不是片长。T8 Offline 也能整理已有逐镜稿，不会用它替代失败的写词模型。

- 需要保字时，最稳妥的是在高级设置的逐字保留框中每行填一句。节点也会识别明确说出的引号台词和常见说话人标签。插入或调整台词时，请明确写“改台词”；改动作默认保留原话。如果原句开头或结尾有一段独立台词，而模型只返回了动作，节点会在原位置拼回那段台词，并标记 `restored_original_dialogue_at_same_edge`。如果返回的台词有冲突，不会擅自拼接。
- 扩写完整时间码原稿时，若模型写到“阿青轻声说”就停了，且本镜只有一句原话、说话人吻合、其他镜头也没有这句，节点可以直接把原句补回，不额外调用模型。报告会列出 `restored_script_dialogue_shots`。已有不同对白、无法确定说话人、静音或原话跑到另一镜时不会自动补。
- 拆片按片段内时间列采样证据，平均 RGB 不是某个物体的颜色。候选区间只说明相邻样本差异较大。写词模型推测的秒数与转场会单列在报告的 `unverified_model_timing`，不要当成实测剪点。分析模式明确写「只分析颜色，不要建议」时，正文只列观察与盲区。
- 预检中可查看参考视频是抽帧、请求原片还是仅用说明，以及独立音频是否开启本地节拍测量。运行后再点预检，可核对上次实际抽帧数、最大间隔、候选区间数量与音频测量结果。独立 AUDIO 不发送原音频，不代表视频原片没有声音。
- `check` 不会为了纠错多问一次模型。选 `repair` 时，整次执行最多追加一次写词请求，云端可能收费。请留意 `report_json.warnings`：`spatial_cue_review` 表示位置或左右手需要复核，`repeated_dialogue_review` 表示台词可能重复，`repeated_handoff_review` 提示跨段重复，`revision_unchanged` 表示返修没有实质改动。检查基于文字，不证明成片还原。

## 导演、复盘与素材隐私

- **高级设置**按用途分成六组，切换时保留已连接的接口。模型和投影器紧跟本地写词渠道，不需要到节点底部找。**导演接线与质检**里可选写作规则及检查方式；**画幅与切点**里调整画幅、裁取和手动切点。
- **高级设置 → 创作约束**：追加系统要求、硬性限制、逐字保留（每行一项）和素材说明。可同时给系统提示与用户创意。另可接角色、表演、分镜、战斗运镜、色彩、创作者风格、语音证据。关闭表演时不主动增加情绪戏。
- **MV**：填写 BPM、首拍秒数及乐句说明，或输入单条 Comfy AUDIO。仅从本地能量变化估计速度，注意半速/倍速及首拍误差；不做语音识别。120 BPM，首拍 0 秒，第四拍起点是 1.5 秒。母带原速不变。若需要按拍剪辑，请手填 BPM 并写明“按拍切镜”或“切点跟随乐句”。只在自动排镜时尝试把内部切点移到节拍或细分拍，避免镜头过短。仅写“按拍落脚”不会改切点；不根据测得的速度擅自重剪原稿。检查报告的 `source_alignment.cut_alignment`，它不是对原曲乐句的识别。
- **拆片**：读取活动片段，抽帧覆盖首尾和候选变化，报告列采样时刻、最大盲区。画面证据不等于听过原声，单帧不证明连续动作。**返修**：原稿逐镜标时间，给出区间或唯一连续原句之一。时间区间作用于所有相交镜头，允许联动下一镜需另开；切点不变。输出 changes 只含替换内容，不能误当整稿。
- **本地**：主模型在 ComfyUI 已配置的 LLM 路径；视觉投影器在同模型目录或 clip_vision 路径。先试 16k 上下文 / 2k 输出 / 关闭思考，按模型和机器调整。只写文字不加载投影器；图片或抽帧需匹配对应版本。缺失时可主动选择 `description_only` 并填写素材说明，不会假装看过。拆片时仅有旧的返修原稿不能代替素材说明。
- **外发**：仅在明确允许时向所选云端写词模型发送图或抽帧。只有支持的渠道可显式选择原片，可能含声。音轨节拍在本机计算。云端写词会收到创意与相关文本，请勿输入凭据、签名链接或隐私信息。不要把密钥写入会随工作流保存的普通文本节点。

## 自有授权资料 / Optional local author data

公开包提供独立写作规则，并保存编号与来源校验清单，不包含私有 Skill 原文、脚本、案例库或测试语料。可用 **GitHub 完整检出**的安装工具，从已有授权、版本匹配的目录安装。输入是两个 Skill 文件夹的**共同父目录**，也可以只安装一个。安装器不下载资料，不运行 Skill 脚本。若有匹配的作者路由文件，仅从固定版本的字面量提取数据，校验后保存在忽略目录。

    python tools/install_kling45_pack.py "<parent directory>"

从原版 v1.56.0 升级（先停止 ComfyUI；保留其他自定义资料及工作流备份）：

    python tools/install_kling45_pack.py "<parent directory>" --upgrade

升级会核对旧版、打印备份目录；自定义或校验不符的旧目录不会被覆盖。需要撤回时，趁新版工具仍在，执行以下命令后重启。新插件也可读取原版 v1.56.0，但旧版资料不含后续新增章节。

    python tools/install_kling45_pack.py --rollback "<backup directory printed above>"

- **kling45-motion-director v1.89.0**：X02–X852 共 851 章。可选本地索引有 786 组线索，并非每章都能自动命中。自动选择会检查动作顺序、否定与前后状态；线索冲突时宁可不指定章节。可以在“高级设置 → 导演接线与质检”手动指定 1–2 个不同编号，逗号隔开。内置版只支持有独立建议的编号。
- **举例**：切出看人物反应，再切回仍在运行的计时器，检查两次读数是否体现经过的时间（X844）；反复敲同一处，检查上一击的凹痕如何变化（X849）。如果计时器本来就暂停，不应强行推进读数。用“检查 / Inspect”查看上次实际使用的来源、版本和编号。
- `direct-kling45-mv` v0.4.0：可选的声画编排资料。
- 安装结果仅在本机 `runtime/kling45/`。不要上传该目录。云端不读取私有章文；诊断会列使用的来源、版本、章节或不可用状态。校验失败请使用匹配版本，不要把旧包改名冒充新版。共享或分发资料需另有授权。

## 输出顺序

| 端口 | 内容 |
| --- | --- |
| 1 `prompt` | 当前条可复制正文；analyze 为分析结果，changes 仅为局部替换。 |
| 2 `settings_json` | 入口、生成轴、交付轴、留窗、画幅和限制，非自动执行的 API 请求。 |
| 3 `bindings_json` | 端口、职责、下游序号、写词证据及分析用途。 |
| 4 `segments_json` | 全部条目和逐镜正文、切点、节拍、交接及显式状态线索。 |
| 5 `report_json` | 写词渠道、规则选择、写作与修正次数、约束检查、采样盲区及返修范围。 |

## English quick start

Use **Inspect** to check the current plan and reference roles. With both values set to zero, a brief like “45 seconds, 60 shots” supplies duration and count. A single timed line starting at zero also works. For automatic beat-aligned cuts, explicitly request “cut to the beat” and enter BPM. Existing timecodes, manual cuts and revisions take precedence. The cut grid is not a measurement of musical phrases. Switching segments reads the last completed draft, not a new generation.

Load the [single-shot example](../example_workflows/kling45_text_example.json) and select a local GGUF model. See [English node help](../web/js/docs/Kling45PromptEnhancerT8/en.md) for timing, references and revision. To install your authorized local notes, run the command above from a full checkout with the parent of the two named folders. Files must match the pinned versions. No scripts from the pack run, nothing is downloaded, and private chapter text is never provided to a cloud writer. The first output is a prompt except in analysis or excerpt mode. Validate real bindings, service limits and charges before any downstream run.
