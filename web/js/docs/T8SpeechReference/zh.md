# 语音与字幕参考

默认关闭。启用后只选一个来源。已有字幕时选「Provided text」，选对应格式并粘贴文本，
即可离线处理。用途选 `reference` 仅作参考，选 `keep_dialogue` 保留对白原文。
把 `speech_reference` 输出接给增强节点。

需要识别时选 AUDIO 或 VIDEO，并接对应媒体。此路径要求已有运行中的 Strata 服务，
且语音识别需有 CPU 保护。可用带时间的转录 JSON 或 SRT 核对时间范围与偏移。
本节点不会把字幕烧录到视频里。
