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
| [整片时间稿](../example_workflows/kling45_story_example.json) | 70 秒 5 镜，离线按 40 + 30 秒排版，默认预览第 2 条。 |
| [长故事](../example_workflows/kling45_longstory_example.json) | 90 秒梗概，使用自己的本地 GGUF 规划 3 条、每条 4 镜。 |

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

- 交付秒数和镜头数都填 0，导演选自动。输入“女人跳 KPOP，45 秒视频，60 个镜头”可规划一条 45 秒、60 镜 MV。常规模式时长不明确时按 10 秒并提示。也能读“时长（秒）：45，镜头数：60”。手填数值优先，镜数 1 为连续镜头。手填切点用逗号分隔，只填交付轴上的内部切点，例如 3 镜填 `2,5`，也可填 `00:02,00:05`。已填写的切点会留在主面板；返修或切换为多条前请清空。
- 生成时长取入口下限与交付时长向上取整的较大值。留窗采用左闭右开。2 秒保尾在真真按 4 秒生成，交付取 [2,4)。2 秒保双端在 3 秒生成轴下建议画面 1.5 倍速，音频不自动重定时。自由留窗允许在高级设置中指定起点。
- 单条交付 1–45 秒；更长请选 `segments` 或 `story`。按条分配时长与字数，总目标字数是全部正文的软目标，非模型 Token 数，优先保动作、锁定词、句尾。每条镜数 0–120；高密度会按同一时间表分批请求。缺镜或整镜重复不能算完成。
- 第一条就是第一段，不是第一镜。切段和恢复只读**旧方案**，不把当前新素材混入旧方案。缓存限本进程，过期、重启、工作流身份改变或正文过长时不可用。
- 重写强度影响写词采样；检查默认只发建议。选择 repair 最多另发一次修正请求；云端可能收费。传输失败和输出被截断不自动重试。明确互斥的素材、错误图号、缺失镜头和未经授权的画面不会送入下游。

## 长故事与整片工作台

在原可灵节点把 **输出方式** 改成 `story`。它与 `single`（单条）和 `segments`（常规分段）并列，不需要另接导演节点。默认仍是 `single`。整片模式不自动接管唱跳、原曲 MV、拆片或局部返修。

1. **创意、原稿或事件表**：梗概用本地 GGUF 或已配置的写词渠道。先规划目标、行动、交接物与收尾，再逐段写镜头。可写「90 秒，分成三段，每段 4 个镜头」，也可以直接填控件。手填的非零值优先。只排现成稿选 `T8 Offline`，每镜一行，不会把梗概伪装成完整故事。
2. **交付秒数**是整片长度，不是单段。0 优先读原稿，未写则按 90 秒。自动规划约每 30 秒一条，按事件负荷分配时长；每条 1–45 秒。**提示词条数**是分几条，**每条镜数**是各条有几镜，**当前输出段号**只控制第一路导出哪一条。全片最多 3600 秒、100 条、每条 120 镜。总目标字数是合计软目标。长稿需留足上下文、输出 Token 和推理时间。
3. **已分好段**：用 `第1段：…`、`第2段：…` 或 `Part 1: …` 顺序标出，跳过策划。全局说明放在第一个标题前。**已定时**：从 `0–9秒：…` 开始，每行一镜，连续到片尾；秒数和镜数设 0 保留时码。高级设置 → 画幅与切点 → **全片分段点**填 `26,59`，90 秒就拆成 26 / 33 / 31 秒，不切断定时镜头或事件。已有时间稿与控件冲突时先核对，不悄悄改稿。
4. **素材**：跨段共用的人物、场景、造型用有序多参并填写用途。首尾帧是单条端点，不把同一对端点重复套给每段。声音交接和台词窗口是文字建议，不代表实测嘴形。单条生成档位、裁取区间与交付秒数分开看，不能靠定格补秒。
5. 点击 **仅增强提示词 → 整片工作台 / Story**。先查事件因果、人物位置与物件去向，再查分镜和分段词。分镜同时显示全片交付时码与本段交付时码；下游只复制「分段词」，每条从本地时钟起算。从事件右侧直接跳到所在段的分镜或分段词；两页共用段号，上一段、下一段只浏览，不改变节点输出。分镜页按段显示，复制与导出保留全片。复核清单草稿在同一窗口切换页签时保留，关窗前请自行保存。**从上次方案切换段**只读缓存，不会根据新输入重写。重启前可保存 **整片方案 / All JSON**，以后从 **打开整片 JSON** 只读浏览；不会改接线、恢复槽或发出新请求。
6. **修改剧情**：复制或导出 `turnsheet.json`，编辑后粘到创意框，交付秒数、提示词条数、镜头数设 0，并清空自定义分段点。复用原事件边界，无需再策划。只想改一个镜头时使用 `single + revise`，避免重写全片。事件表不替代原有参考图、权限、写词设置或已生成的视频。

**跨批续写和末镜**：长故事会均摊到各批。上一批交接人物和物件的实际状态、声音与下一件未完成的事，下一批不从头复述。用「道具：线轴、白纸和皮针。」或「结尾：邻居走到歌队最后一排站稳。」明确关键物料和末镜。物料、数量与动作检查是文字提示，不等于理解了每个镜头。默认 `check` 只提示；`repair` 用完修正次数仍偏离明确的结尾时，可用同语种原句恢复多镜末段的最后一镜，并提示复核。不覆盖受保护的台词，不拿一句原文替换一镜到底。需精确控制每个事件时，用事件表或连续时间稿。

**调用次数**：一个未分段的 90 秒梗概，3 条 × 4 镜，常见为 1 次策划 + 3 次逐段写词；长表、大镜数或较小本地输出预算会分批。已有分段、时间稿、事件表不额外策划。云端多次写词和发送画面分别需要主动允许；`repair` 整次运行合计最多额外修正一次，可能计费。私有方法只给本地 GGUF，云端用内置方法。第 5 路 `report_json` 里 `generation_calls` 已含 `film.planning_calls`，修正次数另计。

### 可复用的事件表

例如把下面的 JSON 粘进创意输入。事件时间按最终成片秒数，`after` 只能指向前项；`plant` 和 `pay` 可选。同一伏笔先埋再收，未收项会提示人工判断，开放结局可以保留。定时稿和事件表最多 600 行。对于跨多个镜头的事件，段内可再分镜，不会挪动它前后的时点。

```json
{
  "duration": 53,
  "question": "她能赶上末班船吗？",
  "answer": "船回到岸边。",
  "events": [
    {"id":"A","start":0,"end":19,"action":"船离岸。信差摸到一支哨子。","result":"她举起哨子。","plant":["哨子"]},
    {"id":"B","start":19,"end":32,"action":"信差朝船尾吹哨。","result":"船夫回头。","after":["A"],"pay":["哨子"],"bridge":"短哨尾音"},
    {"id":"C","start":32,"end":53,"action":"船夫反推长篙。","result":"船舷靠岸。","after":["B"]}
  ]
}
```

### 拍摄与后期复核（本机、仅检查清单）

工作台可分别载入以下 JSON。文件只在当前浏览器面板中解析，不打开清单指向的媒体，也不写回工作流。离开页面前另存修改。**不负责上传、下单、剪视频、生成配音或宣称已实听验收**。

| 清单 | 检查内容 |
| --- | --- |
| `plan.json` | 首拍、前段依赖、条次与可剪时间窗。已有在途或未知订单不重复投递；标明缺口、保护项和修正原因后才建议补拍。 |
| `cut.json` | 等速直切的源帧和入出帧、锁画全长、保护区。首帧计入，末帧不计入。 |
| `voice.json` | 锁画后的整片台本：角色、授权标注、台词时间、禁人声窗。只有用户在清单中确认 `listened: true` 才提供听校 SRT。 |
| `mix.json` | 核查人声重叠、禁人声窗、淡入淡出与非对白轨 `speech_free` 确认；仍须对照实际素材实听。 |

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

公开包提供独立写作规则，并保存编号与来源校验清单，不包含私有 Skill 原文、脚本、案例库或测试语料。可用 **GitHub 完整检出**的安装工具，从已有授权、版本匹配的目录安装。可直接选择原版 ZIP、存放两个 ZIP 的目录，或已解压 Skill 文件夹的**共同父目录**。也可只安装一个。ZIP 文件名保持 `kling45-motion-director-v1.91.0.zip` 和 `direct-story-film-v1.0.0.zip`。安装器不下载资料，不运行 Skill 脚本。若有匹配的作者路由文件，仅从固定版本的字面量提取数据，校验后保存在忽略目录。

    python tools/install_kling45_pack.py "<parent directory>"

从原版 v1.56.0 或 v1.89.0 升级（先停止 ComfyUI；保留其他自定义资料及工作流备份）：

    python tools/install_kling45_pack.py "<parent directory>" --upgrade

升级会核对旧版、打印备份目录；自定义或校验不符的旧目录不会被覆盖。需要撤回时，趁新版工具仍在，执行以下命令后重启。此命令只回退运动导演包，不覆盖独立故事或 MV 包。新插件仍兼容旧版资料；缺少整片章时用内置方法。

    python tools/install_kling45_pack.py --rollback "<backup directory printed above>"

- **direct-story-film v1.0.0**：长故事、分段交接、声音与后期复核。共享的整片导演方法优先使用独立包，只读一次，不重复规划。
- **kling45-motion-director v1.91.0**：X02–X852 共 851 章。可选本地索引有 786 组线索，并非每章都能自动命中。自动选择会检查动作顺序、否定与前后状态；线索冲突时宁可不指定章节。可以在“高级设置 → 导演接线与质检”手动指定 1–2 个不同编号，逗号隔开。内置版只支持有独立建议的编号。
- **举例**：切出看人物反应，再切回仍在运行的计时器，检查两次读数是否体现经过的时间（X844）；反复敲同一处，检查上一击的凹痕如何变化（X849）。如果计时器本来就暂停，不应强行推进读数。用“检查 / Inspect”查看上次实际使用的来源、版本和编号。
- `direct-kling45-mv` v0.4.0：可选的声画编排资料。
- 安装结果仅在本机 `runtime/kling45/`。不要上传该目录。云端不读取私有章文；诊断会列使用的来源、版本、章节或不可用状态。校验失败请使用匹配版本，不要把旧包改名冒充新版。共享或分发资料需另有授权。

## 输出顺序

| 端口 | 内容 |
| --- | --- |
| 1 `prompt` | 当前条可复制正文；analyze 为分析结果，changes 仅为局部替换。 |
| 2 `settings_json` | 入口、生成轴、交付轴、留窗、画幅和限制，非自动执行的 API 请求。 |
| 3 `bindings_json` | 端口、职责、下游序号、写词证据及分析用途。 |
| 4 `segments_json` | 全部条目和逐镜正文、切点、节拍、交接及显式状态线索。`story` 还包含 `film.turnsheet`、`film.shooting`、`film.post`。 |
| 5 `report_json` | 写词渠道、规则选择、写作与修正次数、约束检查、采样盲区及返修范围。 |

## Story mode in the existing node

Choose **Output grouping → story**. [90 s local writing](../example_workflows/kling45_longstory_example.json) plans one arc and writes three four-shot prompts. [70 s timed script](../example_workflows/kling45_story_example.json) needs no model and keeps all five shots. Set duration to the **whole** runtime. Zero reads the brief, defaulting to 90 s in story. Use 0 for automatic counts. Enter `26,59` as part breaks to split 90 s into 26 / 33 / 31. Limits: 1–45 s per prompt, 100 prompts, 120 shots per prompt, 3600 s total.

A synopsis needs planning plus scene calls. Numbered parts (`Part 1: …`), a continuous timestamped script and the exported event sheet skip planning. Each cloud call may cost money; multiple calls and remote media require separate permission. A repair is one extra request at most across the entire run. Offline formats existing lines only, one shot per line. Use ordered references, not the same keyframes for every part.

Open **Story / Inspect** to check the event sheet, global and local shot clocks, standalone prompts, sound and shooting notes. Save the complete JSON to reopen locally without queueing a model or changing the graph. A copied event sheet may be used as a new brief. Use **Select cached part** to switch the first output. Optional plan, cut, voice and mix checks validate user-supplied annotations, not rendered media, licensing, playback or intelligibility. No video, voice order or media upload is issued by this panel.

## English quick start

Use **Inspect** to check the current plan and reference roles. With both values set to zero, a brief like “45 seconds, 60 shots” supplies duration and count. A single timed line starting at zero also works. For automatic beat-aligned cuts, explicitly request “cut to the beat” and enter BPM. Existing timecodes, manual cuts and revisions take precedence. The cut grid is not a measurement of musical phrases. Switching segments reads the last completed draft, not a new generation.

Load the [single-shot example](../example_workflows/kling45_text_example.json) and select a local GGUF model. See [English node help](../web/js/docs/Kling45PromptEnhancerT8/en.md) for timing, references and revision. To install your authorized local notes, run the command above from a full checkout with an original ZIP, a directory with the versioned ZIPs, or a parent of the extracted folders. Files must match the pinned versions. No scripts from the pack run, nothing is downloaded, and private chapter text is never provided to a cloud writer. The first output is a prompt except in analysis or excerpt mode. Validate real bindings, service limits and charges before any downstream run.
