# Third-party notices

## MiniMax official Skill resources

- `official_skills/h3-prompt-writing/` is pinned to MiniMax-AI/MiniMax-H3
  commit `d21241f0a4b3acbb34c97dae47fa417b7065e438`. Exact file and tree hashes
  are recorded in `official_skills/H3_SOURCE.json`.
- `official_skills/music-caption-rewriter/` is pinned to
  MiniMax-AI/MiniMax-Music3 commit
  `91410fb657c007ae57c60df8240f5ece5be089c7`. Its complete provenance is
  recorded in `official_skills/SOURCE.json`.
- The eight MiniMax-H3 creative prompt profiles and their human-facing preview
  assets are reviewed at MiniMax-AI/MiniMax-H3 commit
  `743d51e83329cbae6c7694f1c7b89576e7c25e07`. Upstream declares the complete
  Skills compatible with MiniMax Hub agent/canvas/hub tools; this project only
  adapts their prompt-writing constraints and does not port the full workflows.
  Preview hashes and encoding provenance are recorded in
  `web/js/assets/official-previews/manifest.json`.

Those official materials remain copyright MiniMax-AI and are not relicensed by
the T8 project license. They are bundled solely to implement the corresponding
official prompt-writing contracts with deterministic provenance.

## Qwen Image edit-rule research

The optional T8 Edit-aware contract (`resources/qwen-image-edit-t8.md`) is
independently written for general-language-model prompt enhancement, after
reviewing QwenLM/Qwen-Image-2.1's edit prompt at commit
`6627d87c6433151463ec4b48b8945a24fcf16a35`. The full official edit prompt,
dedicated PE model weights, loader and canvas/sampler bridge are not bundled by
this feature. Provenance and the local resource checksum are recorded in
`research_sources/qwen-image-edit-t8.json`.

Upstream's [Qwen Research License](https://github.com/QwenLM/Qwen-Image-2.1/blob/6627d87c6433151463ec4b48b8945a24fcf16a35/LICENSE)
retains its restrictions and notices for upstream materials; this project does
not relicense them or represent independent T8 wording as permission to use
upstream PE weights commercially. Review applicable terms separately when using
that dedicated runtime. The pre-existing Classic Skill resource remains
unchanged by this feature.

## Local Qwen provider

The optional local provider installs and runs third-party components that are not
included in this Git repository:

- `Qwen3.8-27B-Q4_K_M.gguf` and `mmproj-F16.gguf` are downloaded from
  `unsloth/Qwen3.8-27B-GGUF` at the pinned revision recorded in
  `install_local_qwen.py`. The model repository declares Apache License 2.0.
- The optional `qwen3.8-27b-uncensored-fp8-q4_k_m.gguf` is downloaded from
  `theresa00l/Qwen3.8-27B-Uncensored-FP8-Q4_K_M-GGUF` at pinned revision
  `5bdf224e6f9b1e18c7598fea63e238e014ee8e3e`. Its LFS SHA256 is
  `66bb238d41de38b11dd406d932d8fb97433d529022cef60f2f422b9221cae743`.
  The repository declares Apache License 2.0 and identifies
  `orcarouter/Qwen3.8-27B-Uncensored-FP8` as the quantized source model. This
  third-party variant remains opt-in and does not replace the default model.
- The optional `Qwen3.8-9B-heretic-uncensored.i1-Q6_K.gguf` is downloaded from
  `mradermacher/Qwen3.8-9B-heretic-uncensored-i1-GGUF` at pinned revision
  `e3ab55e2befeb35fcf5bfebd0874afcbb8372593`. Its LFS SHA256 is
  `dfedf8412ee4a7f1200916783d224ebedb87044784434b75f4068b4b5e25f780`.
  The repository identifies `rohit267/Qwen3.8-9B-heretic-uncensored` as the
  source model and does not declare a license in its model card. The T8 project
  therefore provides an opt-in pinned download definition only; it does not
  bundle, redistribute, or relicense the model. The repository publishes no
  matching mmproj, so this installer variant is text-only unless the user
  separately supplies and selects a compatible 9B projector.
- Local GGUF inference uses the user's in-process `llama-cpp-python` binding.
  The plugin does not install a standalone runtime. The underlying `llama.cpp`
  project is licensed under the MIT License by the llama.cpp contributors.
- Users without a compatible Python binding may optionally open
  `https://github.com/JamePeng/llama-cpp-python/releases` and manually select a
  prebuilt wheel matching their ComfyUI Python, operating system, and CUDA
  runtime. The T8 project links to this third-party binary source but does not
  bundle, mirror, silently install, or attest every wheel asset.
- Historical attribution: earlier releases used a SHA256-pinned copy of
  `chflame163/ComfyUI_Qwen_H3_Prompt/install_runtime.py` at commit
  `f8ea17991ea39111ef2b2ebdf6ccb631e21e0300`. That project is licensed under the
  MIT License. Previously downloaded files in the ignored local
  `runtime/` directory are not loaded or removed by the current GGUF backend.

The GGUF files, llama.cpp binaries, caches, machine-specific configuration and
user content are intentionally excluded from this repository.

## Community performance-directing research

### Tudou emotion directing methods

`emotion_performance.py` independently selects and restates methods from the
user-provided `tudou-single-h3` and actor-performance reference: emotion quality
versus intensity, state carryover, per-line delivery and voice/body coordination.
No license file was supplied. Full source prose, examples, vocal-tag glossary
and LoRA triggers are not redistributed; attribution is not a claim of permission
or endorsement. Source hashes and excluded platform policies are recorded in
`research_sources/tudou-emotion.lock.json`. This opt-in method is non-official
and does not certify LLM compliance, local model capability or rendered emotion.

### Ning drama/action directing methods

`directional_skills/ning_wenwu/` independently restates user-supplied Ning
directing methods for information reception, motivated camera attention and
readable action feedback. The source bundle SHA256 is
`bb75451a04c7ea741acc246d62902432c5b02d0faf0b213334edcf4c5c938c26`.
This is a non-official adaptation; no source Skill text, templates or examples
are redistributed, and no upstream public license is inferred from local delivery.
The method does not change either platform's native prompt format or certify
camera feasibility or rendered video quality.

The optional performance-directing rules were informed by the independently
maintained `phileiny/h3-storyboard-skill` repository at commit
`ab65851f599435a1ff94ea4931949bd7bcaf069b`, licensed under the MIT License.
No source Skill text, examples, images, or videos are redistributed. The T8
implementation is independently written and treats the source observations as
narrow experimental evidence, not as an official MiniMax Skill or a universal
model guarantee. Exact source hashes, evidence scope, limitations, and
prohibited overclaims are recorded under `research_sources/`.
# YuE2 Music Skill and native ABC helper

The `official_skills/yue2-music/` snapshot and `yue2_abc.py` derive from
multimodal-art-projection/YuE at commit
`92a73cc7652fcc1f937855e4b765e0a0edd7ff2e`, `skills/yue2-music/`.
Copyright (c) 2026 the YuE2 authors. Licensed under Apache License 2.0; the full
license is included in `official_skills/yue2-music/LICENSE`.
T8's adaptation removes the ABC helper's CLI/file operations and retains its
native parser, reports, chord stripping and symbolic invariants. No model weights
are distributed or downloaded by the new node. Their separate licenses do not
change the license of this text adapter.

## MOSS Image prompt-enhancer Skill and compiler

`moss_vendor/` pins OpenMOSS/MOSS-Image commit
`c1355e6b1986dfe8fba3c0455783a05899212342`, including the original Skill,
Layout reference and compiler. These files retain their upstream Apache-2.0
license, reproduced in `moss_vendor/LICENSE`; T8's project license does not
replace it. Provenance and per-file hashes are in `moss_vendor/source.json`.
The unchanged upstream test is development-only, excluded from Registry ZIPs.
T8 converts the agent/file workflow into an in-memory chat contract and invokes
only the local compiler. No MOSS weights, rendering service, tool execution or
automatic downloads are bundled. See `moss_vendor/NOTICE.md`.

The T8 runtime additionally accepts 8-pixel canvas multiples. For non-16-aligned
Layouts it validates the unchanged official schema using a temporary envelope,
then rechecks and centers each box on the real canvas with the official box
function. It does not modify or re-sign the upstream compiler, round the user's
dimensions or permit boxes in the envelope's padding.

## MiniMax H3 Image prompt expansion resources

`h3_image_vendor/` contains unchanged text from MiniMaxAI/MiniMax-H3-Image-PE
commit `35603d4b63949afa12cb098227fffefedf081afa` and MiniMaxAI/MiniMax-H3-Image
commit `622d674eade1bdc87b7aac3a6fbee2b0fa99e28c`. Raw byte hashes and provenance
are recorded in `h3_image_vendor/source.json`. These resources retain the
[MiniMax-H3-Image Community License Agreement](h3_image_vendor/LICENSE),
including its additional terms; the project's license does not replace it.
The original README identifies Edit PE as a prompt-only release under development.
T8's separate adapter adds provider integration, soft word targets and validation;
no model weights or upstream executable scripts are bundled or downloaded.

MiniMax-H3-Image is licensed under the MiniMax-H3-Image Community License Agreement, Copyright © 2026 MiniMax. All Rights Reserved.
