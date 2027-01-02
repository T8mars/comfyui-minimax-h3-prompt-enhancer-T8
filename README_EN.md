<p align="right">
  <a href="./README.md">简体中文</a> | <strong>English</strong>
</p>

Version 1.42.2 fixes cloud proxy routing on selected container hosts; see [RunningHub and proxy routing](docs/cloud-network.md).
Explicit backend proxy settings and `NO_PROXY` are respected; hosts without proxy settings retain direct routing.

# ComfyUI MiniMax H3 / Seedance 2.0 / Music 3 / YuE2 Prompt Enhancer T8

## Kling 4.5 Prompt Enhancer (T8)

Find **Kling 4.5**, enter a brief, set delivered seconds and shots, select a writer and click **Enhance only**. Connect the first output to T8 Show Text. This is a writer, not a video submission node.

The existing node supports **Motion Director v1.91.0** (X02–X852) and **Story Director v1.0.0**. Private material is not bundled. [Install, upgrade or restore](docs/kling45.md)

- **Long form:** set **Output grouping → `story`**. A synopsis gets an event plan before the scene prompts; an existing timed script or event sheet skips planning. Inspect both clocks, copy each prompt, save or reopen the plan and check shooting or audio notes locally. No video or voice jobs.

- Keyframes define endpoints. References are 1–9 simultaneous image roles. Use sampled footage for analysis and local audio for rhythm. The Kling destination is independent of the writing provider.
- Seconds, shots and the total character target stay visible. With seconds and shots set to 0 and direction on Auto, “K-pop dance, 45 seconds, 60 shots” plans a single 60-shot MV prompt. Choose `segments` or `story` for plans over 45 seconds.
- **Inspect** shows the current plan and attached references. Recheck image roles after disconnecting a reference in the middle. Switching output segments or restoring an earlier draft reads cached writing, not the new inputs.
- Local GGUF is the default; model and projector follow the writer. Public installs use built-in direction. Verified private references stay local. Cloud writing may cost money; visual transfers and multi-call work require explicit choices. Verify bindings before generation.

[Guide and local pack](docs/kling45.md) · [Node help](web/js/docs/Kling45PromptEnhancerT8/en.md)

**Native workflows:** [Continuous](example_workflows/kling45_text_example.json) · [Keyframes](example_workflows/kling45_frames_example.json) · [Two references](example_workflows/kling45_reference_example.json) · [45s / 6 shots](example_workflows/kling45_laundry45_example.json) · [45s / 60-shot MV](example_workflows/kling45_mv60_example.json) · [4–6s revision](example_workflows/kling45_revise_example.json) · [60s split](example_workflows/kling45_segments_example.json) · [70 s timed script (offline)](example_workflows/kling45_story_example.json) · [90 s long story (GGUF)](example_workflows/kling45_longstory_example.json)

## Updated: concrete H3 color and creator execution with ordinary On (1.40.0)

Ordinary H3 **On** requests concrete palette placement and creator methods in the scene description. Unspecified or undetermined colors on eligible visible surfaces are completed from the selected palette; locked original colors, reference colors and materials remain protected. The legacy **On (H3 experimental)** choice stays compatible and uses the same instructions as ordinary On in this version. Both configs default Off. To stop applying a dimension, switch that config Off and generate again.

Search `T8 Color Style Config` or `T8 Creator Style Config`. Connect either to H3 / Seedance, browse the local catalog, select, then enable On. They combine independently, with 200 palette comparisons and 400 creator-method diagrams; no MOSS integration, image processing or duration cap. Creator methods are not a screenplay generator, and limited-source entries are labeled. Diagrams are not model outputs. [Guide](docs/visual-styles.md) · [Color→H3](example_workflows/visual_style_color_h3.json) · [Creator→Seedance](example_workflows/visual_style_creator_seedance20.json) · [Combined→H3](example_workflows/visual_style_combined_h3.json)

This version keeps the earlier experimental execution instructions and adds the open-color clarification. Off and Seedance generation text are unchanged; no new fields or separate style requests are added. Validation covers palette and method execution in prompt text, while previews remain teaching illustrations. [Validation progress, model settings and historical limitations](docs/visual-styles.md#style-validation) are maintained in the guide.

## New: H3 visual marker authoring (experimental)

`T8H3SpatialMarkerCanvas` now provides upload, actor/target drawing, move/resize, descriptions/actions, undo/redo and local preview. No handwritten JSON or audio plugin is required. [Standalone Ref2VA](example_workflows/h3_spatial_canvas_ref2va.json) / [Hybrid](example_workflows/h3_spatial_canvas_hybrid.json); the previous helper and examples remain compatible.

H3 also has an independent, default-Off **T8H3VisualMarkerConfig / Visual Marker Config** entry.
It reads the existing audio plugin's MarkerPlan and matches the actual marked reference image; neither reference project needs modification.
Normal Ref2VA/Hybrid extra references only, no duration cap or extra planner. This is soft prompt guidance, not a trajectory/removal guarantee.
Click **📖 空间标记：示例与接线 / Examples** on the spatial helper for the wiring diagram,
companion reference PNG and two ready-wired JSON downloads. Save your current graph, import a sample,
upload the PNG, configure your enhancer provider and switch the sample from Off to On.
[Marker wiring and limits](docs/h3-visual-marker.md) · [Ref2VA](example_workflows/h3_visual_marker_ref2va.json) / [Hybrid](example_workflows/h3_visual_marker_hybrid.json).

## New: experimental storyboard direction

The independent `T8 Storyboard Director Config` connects to H3 / Seedance only, default Off. It cooperates with existing directors and acting, with **no duration cap, truncation or automatic splitting**, and no separate planning request. None/Off retains old behavior. No MOSS integration; benefit remains unverified. [Guide and evaluation](docs/storyboard-director.md) · [H3 pair](example_workflows/storyboard_director_h3_comparison.json) / [Seedance pair](example_workflows/storyboard_director_seedance20_comparison.json).

## New: optional speech/subtitle reference

The default-Off **T8 Speech Reference** helper reuses provided text/subtitles offline, or transcribes AUDIO/file-VIDEO through an already running CPU-guarded Strata. H3/Seedance append one optional socket. Semantic reference is distinct from explicitly mapped, verbatim dialogue. Original providers/workflows and service lifecycle are retained. [Guide, privacy and correction costs](docs/speech-reference.md) · [H3](example_workflows/speech_reference_h3.json) / [Seedance](example_workflows/speech_reference_seedance20.json).

## New: MOSS Image prompt authoring

The independent **MOSS Image Prompt Enhancer T8** creates native Caption or Layout drafts. A pinned official compiler converts pixel boxes locally. Fixed canvas dimensions, exact visible-copy locks and up to ten expanded reference images work with the existing cloud/GGUF/running-Strata providers. References inform the enhancement LLM; this is **not native MOSS image editing**.

T8 accepts 8-pixel canvas multiples in 16–16384, including 1256×1672, without rounding generation, Layout or restored dimensions. Upstream sources stay unchanged; the compatibility adapter validates and centers boxes against the real canvas. Downstream latent nodes may align dimensions independently.

Compile-only is offline. At most one additional correction is allowed; a hard-valid first draft survives a failed optional correction. Hard-invalid drafts stop downstream execution and remain available for explicit inspection. The native 4096-token budget is unmeasured, not guaranteed by a character count. [Guide and examples](docs/moss-image.md). Existing nodes/workflows are unchanged.

The main node now exposes the existing description-character limit and appends an opt-in profile: default `Classic`, `Fisher`, or `Comic`. The original 27 saved fields and six outputs retain their positions; old workflows remain Classic. The limit is a soft Unicode description count, not Tokens, and never truncates a draft. Automatic Chinese Fisher expansion prefers roughly 1500–2500 Han characters unless an explicit short/length constraint overrides it. Main-node Comic still produces one image in one descriptive language.

For collections, search **MOSS Authoring Director T8** and connect **T8 LLM Provider Config** for generation. Comic plans up to 16 pages, then produces English/Chinese sources sharing geometry. Fisher defaults to one independent unit per reference; only explicit `fusion` combines references into one image. At most ten expanded references are accepted. Connect Director `bundle_json` to **MOSS Authoring Page T8**, select a 1-based page and language, and wire Page outputs 0/1/2 to positive prompt/width/height. Never wire a bundle, report or source JSON directly to positive. [Wiring, revisions and costs](docs/moss-image.md#整册与多参考图director--page). These independently adapted creative rules are separate from H3/Seedance storyboard configuration; structural checks do not certify translations or rendered images.

Start with [zero-model CPU page selection](example_workflows/moss_authoring_cpu_page.json), [two-page bilingual Comic](example_workflows/moss_authoring_comic_two_pages.json), [two independent references](example_workflows/moss_authoring_fisher_independent.json) / [explicit fusion](example_workflows/moss_authoring_fisher_fusion.json), or [fixed-layout page-two revision](example_workflows/moss_authoring_fixed_layout_revision.json). For either two-reference lesson, upload `example_workflows/moss_authoring_fisher_independent.jpg` and `moss_authoring_fisher_fusion.jpg` into its two LoadImage nodes first; examples never write ComfyUI input automatically. The CPU example uses hand-authored teaching data, not model calls or rendered-quality evidence.

## New: existing Strata service bridge

Select **Strata 本地服务（桥接）** to use an already running Strata service. The default is `http://127.0.0.1:8080` **from the ComfyUI backend**, not the browser. No cloud API key or separate Strata plugin is needed. Connect **T8 LLM Provider Config → Strata** for advanced address/model/thinking/sampling settings; shared configuration takes precedence.

The original chat bridge supports text, images and sampled visual video, without listening to audio. The separate optional speech helper supplies transcribed text, not native chat audio. Original prompt formats, quality checks, outputs and API/GGUF workflows are retained. The bridge never starts, stops, switches or unloads the service model. [Usage and troubleshooting](docs/strata-bridge.md).

## New: H3 Hybrid keyframes + references

Select **Hybrid** in the existing H3 task combo. Connect first and/or last frame,
plus at least one additional reference image/video. Keyframes anchor the target
boundaries; other assets supply requested identity, appearance or motion evidence.
Hybrid uses H3's six reference fields and the existing four cloud/local providers
and Prompt Relay. The five old modes, T2VA default, 38 saved fields and old workflows
are unchanged. Each Hybrid image slot must contain one image; up to nine extra
images plus two keyframes and three videos. There is no enhancer-imposed video
duration cap. No audio track is analyzed; use the H3 audio plugin for audio Hybrid.
Text checks are not pixel or rendered-video acceptance.

[Guide and limits](docs/h3-hybrid.md) · [First + image](example_workflows/h3_hybrid_first_image.json) /
[Last + image](example_workflows/h3_hybrid_last_image.json) /
[First/last + video](example_workflows/h3_hybrid_first_last_video.json).

## New: optional quality workflow and causal creation

**Optional Combat Camera Config:** connect the new utility node to the H3 or Seedance
enhancer's `combat_camera_config` socket. AUTO/Strong, continuity preference and
Natural/Stylized impact support existing action without inventing combat. It can coexist
with Performance Director. Unconnected/Off preserves old behavior; no extra planning
request. [Guide and validation limits](docs/combat-camera.md) ·
[H3 example](example_workflows/combat_camera_h3.json) / [Seedance example](example_workflows/combat_camera_seedance20.json).

The existing H3/Seedance nodes offer **Check, one bounded quality correction, and Causal creation**. Off/Original preserve old workflows and valid native outputs; confirmed H3 vocal-format errors are automatically corrected for free. No extra form or wiring is required. Node guidance and redacted diagnostics show failures and correction counts. Model corrections may cost one additional logical request; failures retain the complete draft. Text contracts do not prove complex semantics, physics or rendered video quality.

[Bilingual guide and cost boundaries](docs/h3-quality-creation.md) · [Check example](example_workflows/h3_seedance_quality_check_example.json) · [Causal + repair example](example_workflows/h3_seedance_causal_creation_example.json)

## New: H3 / Seedance directional creation Skills

**兔子-舞蹈 / Dance** adds grounded footwork, visible beat accents and motion handoffs through the existing selector in both video enhancers. Off by default; it adds no duration limit, audio analysis or workflow fields. [Guide](docs/directional-skills.md#兔子-舞蹈--dance) · Examples: [H3](example_workflows/directional_rabbit_dance_h3.json) / [Seedance](example_workflows/directional_rabbit_dance_seedance20.json).

**Jojocodex-Wushu combat** adds body drive, contact/evasion, support and next-action continuity, including unfinished movement across cuts. Select it in either existing enhancer; native formats and all cloud/local providers remain unchanged. No forced three-shot plan, injury, winner or LoRA. Off remains default and historical workflows are preserved. [Scope](docs/directional-skills.md#jojocodex-武术打斗--wushu-combat) · Standalone examples: [H3](example_workflows/directional_wushu_combat_h3.json) / [Seedance](example_workflows/directional_wushu_combat_seedance20.json). Engineering regressions are not live LLM or rendered-video acceptance for this Skill.

**Zhenzhen POV** is a seventh independent method for readable viewpoint ownership, viewer participation, reception and consequences. It keeps the existing cloud/local providers, language, duration and native formats. The credit does not select an identity or provider; no LoRA, fixed batch or video workflow is added. Off remains the default. [Usage and limits](docs/directional-skills.md#贞贞-pov剧情导演--zhenzhen-pov) · Standalone examples: [H3](example_workflows/directional_zhenzhen_pov_h3.json) / [Seedance](example_workflows/directional_zhenzhen_pov_seedance20.json).

Two independent choices ship together: **Dramatic scene — relationship & subtext** and **Situational drama — expectations & payoff**, alongside the four existing methods below. No new node/wiring, mandatory conflict, reversal, gag or reaction. Supplied dialogue stays exact by default; explicit requests may authorize missing lines, with LOCK/no-extra-speech taking priority. Character Bible is optional. They retain all existing providers and native H3/Seedance output contracts and add no planning/scoring call; existing corrections/retries may still cost extra. [Bilingual scope and help](docs/directional-skills.md#戏剧场面与情境戏剧--dramatic-and-situational-scenes) · Dramatic: [H3](example_workflows/directional_drama_scene_h3.json) / [Seedance](example_workflows/directional_drama_scene_seedance20.json) · Situational: [H3](example_workflows/directional_situational_drama_h3.json) / [Seedance](example_workflows/directional_situational_drama_seedance20.json). [Pinned non-official adaptation and rights notice](directional_skills/SCREENWRITING-NOTICE.md); no book/script excerpts bundled. Off remains default and all legacy methods retain their published behavior.

The existing H3 and Seedance 2.0 enhancers offer four independent, opt-in methods: **Fisher-Continuous combat, 土豆-High-density combat, 兔子-Cinematic gunfight, and Ning · Drama & Action**. Author prefixes change display names only; stable IDs and historical unprefixed labels remain compatible. Ning directs attention around meaningful information, permitted reactions, and changes in force or distance, including dialogue leading into action. It supports authorized original writing while keeping exact supplied words and scene constraints. [Ning workflow](example_workflows/directional_ning_wenwu_comparison.json). Off remains the default. These non-official creative methods retain each platform's native format, providers and outputs without extra wiring. While enabled, they pause old case/manual-template choreography and optional H3 scene presets for the current request; saved choices resume when switched off. Continuous combat resolves AUTO to one shot and rejects an explicit count above one before paid calls.

[Concise bilingual guide](docs/directional-skills.md) · Side-by-side cloud examples: [Fisher-Continuous combat](example_workflows/directional_continuous_combat_comparison.json) / [土豆-High-density combat](example_workflows/directional_high_density_combat_comparison.json) / [兔子-Cinematic gunfight](example_workflows/directional_cinematic_gunfight_comparison.json) / [Ning Drama & Action](example_workflows/directional_ning_wenwu_comparison.json). Keys are blank. Running the full graph invokes both text enhancers; the Skill itself adds no planning or scoring call, while existing repairs/retries may still run.

## New: H3 Prompt Relay authoring

The existing H3 enhancer has an opt-in Relay mode: global prompt, event prompts, seconds ranges, aligned frame count and a validation report. Normal mode and the original first output keep their purpose. Existing cloud/local providers remain available; text authoring does not load a video model or activate downstream attention routing.

[Bilingual guide and wiring](web/js/docs/h3_prompt_relay.md) · [8-second cloud workflow](example_workflows/h3_prompt_relay_example.json)

## New: YuE2 music prompt and lyrics creation

The independent **YuE2 Music Prompt & Lyrics Enhancer (T8)** writes original lyrics,
preserves supplied lyrics exactly, edits a selected section, restyles a song, and
validates optional native ABC or removes chords while preserving both melodies.
Outputs: `style`, `lyrics`, `abc`, official request JSON, and a creation report.
This is text preparation, not audio generation; no music weights are downloaded.

Use the existing cloud/OpenAI-compatible/local GGUF providers and shared provider
config. Defaults are Chinese lyrics with English style descriptions, independently
controlled. Advanced fields are collapsed, with examples, help and completed-result
recovery. Existing core nodes and workflows remain unchanged.

[Guide and call costs](web/js/docs/yue2_music.md) · [Cloud creation](example_workflows/yue2_cloud_creation_example.json) · [Preserve lyrics](example_workflows/yue2_preserve_lyrics_example.json) · [Local GGUF](example_workflows/yue2_local_qwen_example.json) · [ABC melody](example_workflows/yue2_abc_melody_example.json)

## New: independent lyric and arrangement planners

Two independent text-only planning nodes are included: **T8 Lyric Writer** returns lyrics plus a versioned `lyric_plan_json`; **T8 Arrangement Planner** returns section, tempo, meter, key, instrumentation, and energy-curve data as `arrangement_plan_json`. They do not generate audio, ABC, or MIDI. Both reuse the YuE2 provider family, shared config, local GGUF runtime, and existing model defaults. With their plan sockets disconnected, Music 3 and YuE2 follow the original workflow behavior unchanged.

A lyric plan can feed Music 3 or YuE2. An arrangement plan is projected only through a small allow-list of music fields; external Skill markup or free-form text is never injected wholesale into a Caption. Plans use `t8-lyric-plan/v1` and `t8-arrangement-plan/v1`, with schema, size, and credential-leak checks before connection. Text review is not an audible-music or audio-render acceptance test.

## HappyWan Prompt Enhancer (1.47.1)

**45 seconds, 60 shots:** select `reference`, connect Ref image 1, and set total seconds to 45, prompt count to 1, SHOTS per part to 60, total prompt characters to a target such as 3500 (0: auto), and part to export to 1. **The part number is not a shot count.** For 2–99 shots in non-edit plans, each cut has a camera description and action, plus timestamps for fixed durations. Reference image, video and audio inputs expand as you connect them. For a single dance segment of 30 or more shots, local GGUF writes six phrases in one model session and assembles a continuous timeline. This adds no cloud calls.

**Want three 15-second prompts for the same 45 seconds and 60 shots?** Set **Prompt count** to 3 and **SHOTS per part** to 20. Set **Part to export** to 2 to send only the second part to **Current part prompt**. **Segments JSON** contains all three parts. These are consecutive parts, not alternative drafts.

Search the canvas for **HappyWan Prompt Enhancer (T8)**. Enter a brief, connect the first output to **T8 Show Text**, then click **Enhance only**. This writes the prompt without submitting a HappyWan video job. The default writer is local GGUF; choosing a cloud LLM may incur **text-generation** charges.

For an edit, connect the source clip, select `edit`, and specify the change and what must stay: “From 3–5 s, change the blue cup to white. Keep the framing, dialogue and ambience.” For a longer story, enter the total duration and select the part to export. When ready to render, connect **Current part prompt** to the official node’s **prompt**, wire the same media separately, and set the parameters there. The other four outputs are JSON for inspection, not video prompts.

[Setup and wiring guide](docs/HAPPYWAN.md) · [Text example](example_workflows/happywan_text_example.json) · [Edit example](example_workflows/happywan_edit_example.json) · [85-second two-part example](example_workflows/happywan_drama85_example.json)

## Standalone local Qwen4 multimodal node

**v1.46.1 path fix:** Local GGUF nodes recover missing `LLM` and `clip_vision` roots from ComfyUI's `extra_model_paths.yaml` and `--extra-model-paths-config` files if another extension overwrites them. If installed, update [ComfyUI-llama-cpp_T8](https://github.com/T8mars/ComfyUI-llama-cpp_T8) to v1.3.2 or later too. Restart ComfyUI, refresh the browser and reselect the model. AUTO projector matching works without moving or linking the weights.

Use **Qwen4 GGUF Local Multimodal (T8)** for direct local Qwen4 chat, image understanding, or sampled video analysis. It returns answer text and a run report without applying the Qwen Image 2.1 enhancer template. Existing LLM-powered enhancers continue to support Qwen4 via their Local GGUF selector or shared `T8 LLM Provider Config`, with their original contracts intact.

**System and user prompts can be used together.** Set **User prompt** on the node and the optional **System prompt** under **Advanced**. Both accept upstream `STRING` links and are passed as separate `system` and `user` messages. A blank system prompt sends no system message.

[Qwen4 setup and compatibility](docs/LOCAL_QWEN4.md) · [Standalone example workflow](example_workflows/qwen4_gguf_chat_example.json)

## New: Qwen Image 2.1 prompt enhancement

The independent **Qwen Image 2.1 Prompt Enhancer** supports text-to-image and one to ten ordered reference images. Text-to-image retains the frozen English description contract. Selecting **Image edit** automatically uses edit instructions, including old workflows saved with Classic; no second hidden switch is needed. It clarifies the requested operation, preserves untargeted content by reference, separates descriptive language from exact lettering, and identifies multiple sources with `<imageN>`. Chinese edit briefs normally get Chinese prose; English/other briefs get English. Four outputs, 23 saved fields and existing providers remain compatible. The nonserializable status action shows the last result and marks it stale after configuration changes.

The default provider is ZhenZhen Affordable AI Shop, model `qwen/qwen3.8-flash-next`. Cloud budget remains 8192 tokens including reasoning unless shared config sets `max_tokens`/`max_completion_tokens`. There is at most one logical format/length repair total; a failed repair retains a valid complete first draft with warnings, not a third generation. Edit-aware can follow original image dimensions: 1080×1590 resolves to `36:53`, never a nearest preset or silent crop; verify downstream support. A fixed UI ratio wins. Transparency requests prompt semantics only. Request JSON is metadata, not a render API body. Classic has historical live-cloud evidence; new local code/browser regressions are not live API A/B, RunningHub publishing/reload, or rendered-image quality acceptance. For dedicated PE models use the separate [Qwen Prompt Rewrite nodes](https://github.com/T8mars/Comfyui-Qwen-Image-Prompt-Rewrite-T8); there is no duplicated PE bridge here.

[Qwen Image guide](web/js/docs/qwen_image21.md) · [Text-to-image workflow](example_workflows/qwen_image21_text_example.json) · [Multi-image edit workflow](example_workflows/qwen_image21_edit_example.json)

Without an existing ABC score, full/melody now use the selected LLM to compose one
(a T8 extension, not the YuE2 model planner). Full includes melody and chord symbols;
melody is chord-free. Existing scores take priority. Advanced settings retain the
Downstream option for an empty ABC output and native YuE2 planning. Composition adds
one call, plus at most one structural repair call.

> **ABC model guidance: local 9B LLMs may produce invalid ABC formatting or measure timing.** Prefer an API, or try a larger-parameter model. Both local 9B full/melody tests failed score validation. Recorded API tests passed, but this does not guarantee other APIs or larger models; larger models were not tested in this round. Failed ABC does not block style, lyrics or request JSON: the rejected score is omitted and the reason is shown. See the [test evidence](web/js/docs/yue2_abc_acceptance.md).

Optional review scores evaluate text, not audible music. YuE2 `full / melody / off`
select score planning, not LLM reasoning strength. Target duration is advisory.

A ComfyUI node suite for improving MiniMax H3 and Seedance 2.0 video prompts, preparing Qwen Image 2.1 image prompts, and preparing MiniMax Music 3 and YuE2 music text. The H3 and Seedance nodes accept text plus real ComfyUI `IMAGE` and `VIDEO` inputs. Qwen Image 2.1 accepts text plus up to ten ordered images; Music 3 and YuE2 keep their own text contracts.

All five core nodes can use ZhenZhen Affordable AI Shop, ZhenZhen AI Workshop, a user-supplied OpenAI-compatible endpoint, or a local llama.cpp-compatible GGUF model. Provider transport and error handling are shared, while the prompt contracts remain isolated for each target model.

> The repository homepage intentionally remains Chinese through [`README.md`](./README.md). Use the language switch above to move between the Chinese and English guides.

## Service entry points

| Service | Best for | Open |
| --- | --- | --- |
| ZhenZhen Affordable AI Shop (Mainland China) | Mainland users and domestic models | [Get an API key](https://api.seedance.nz/sign-up?aff=5f4w) |
| ZhenZhen AI Workshop (International) | International users and overseas models | [Create an account](https://ai.t8star.org/register?aff=dP7j) |
| RunningHub China | More hosted AI applications in Mainland China | [Open RunningHub China](https://www.runninghub.cn/user-center/1819214514410942465/webapp?inviteCode=rh-v1121) |
| RunningHub International | International models and applications | [Open RunningHub International](https://www.runninghub.ai/user-center/1907375370302308353/webapp?inviteCode=rh-v1121) |

## Core nodes

| Node | Purpose | Main modes |
| --- | --- | --- |
| `MiniMax H3 Prompt Enhancer (Cloud / Local GGUF)` | Generate MiniMax H3 prompts | T2VA, I2VA, FL2VA, L2VA, Ref2VA, Hybrid |
| `Seedance 2.0 Prompt Enhancer (Cloud / Local GGUF)` | Generate Seedance 2.0 prompts | Text-to-video, first frame, first/last frame, multimodal reference, edit, extend, track completion, combined tasks |
| `MiniMax Music 3 Prompt & Lyrics Enhancer (T8)` | Prepare Music 3 lyrics and captions | AUTO, new lyrics, preserve, scoped rewrite, instrumental |
| `YuE2 音乐提示词与歌词创作（T8）` | Prepare native YuE2 style and lyrics | Original lyrics, preserve/restyle, section edits, instrumental, optional ABC preparation |
| `Qwen Image 2.1 Prompt Enhancer` | Prepare image-generation prompts | Text-to-image, one-to-ten image editing, ratios, transparent RGBA |
| `Qwen4 GGUF Local Multimodal (T8)` | Direct local Qwen4 inference | Text, four images, sampled video, answer and run report |

This project does not currently provide a Seedance 2.5 prompt node. It does not call video or music generation, polling, preview, or download APIs.

## Highlights

- Cloud providers can analyze text, images, and complete video inputs for H3 and Seedance 2.0. Music 3 is deliberately text-only.
- Local GGUF mode recursively discovers models under `ComfyUI/models/LLM`, supports matched GGUF projectors in LLM or the original `models/clip_vision` folders and ComfyUI-registered external roots, and requires no API key. See [Qwen4 pairing and runtime requirements](docs/LOCAL_QWEN4.md).
- Supports first frame, last frame, first-and-last-frame, multiple reference images, and multiple reference videos.
- Includes the pinned official MiniMax H3 core prompt-writing Skill and all eight optional official scene Skills.
- Includes the complete pinned MiniMax Music 3 `music-caption-rewriter` snapshot: 18 family indexes and 1,000 templates with progressive disclosure.
- Includes 652 released T8 case records consolidated into 305 stable selectors, including 347 evidence variants, plus two independent community Skills. All 307 non-official selectors include Chinese names, concise suggested inputs, structural anchors, and lightweight GIF previews.
- Chinese and English prompt output.
- H3 `description_word_target`: `0` selects automatic length; nonzero targets start at 80 and can exceed the former 1000 limit (for example, 1500, 2000 or 5000). The target is approximate, and actual output still depends on the model and Token budget.
- `strict`, `balanced`, and `creative` rewrite levels.
- `AUTO` or fixed 1–20 shot control.
- Optional user-template fusion with user intent and observable media facts taking priority.
- ComfyUI seed controls: `fixed`, `randomize`, `increment`, and `decrement`.
- In-node API-key entry, masked display, workflow save, clear, and registration links; standard `STRING` API-key connections remain supported.
- OpenAI-compatible Base URL and model ID persist in the workflow and do not need to be re-entered on every run. API keys remain separate.
- Native progress reporting, memory-only redacted diagnostics, provider capability preflight, local prompt inspection, and a no-resubmit recovery button on all three core enhancers.
- Optional `T8 Performance Director Config` adds observable acting structure with `AUTO / Strong / Off / Extreme`, plus opt-in **Tudou emotion direction** (`土豆-情绪演绎（声画协同）`). The fifth option separates emotion from intensity/volume, carries preceding-state residue and coordinates each line, lip motion and visible cues. It is not a higher intensity tier, adds no planning/scoring call, and preserves exact words, sound permissions and native H3/Seedance/Relay contracts. Existing character Bibles and independent Skills remain usable. See [method and evidence boundaries](./docs/EMOTION_PERFORMANCE.md); text quality is not rendered performance evidence.
- A searchable T8 template browser with categories, search, favorites, recent items, lazy GIF previews, deterministic Top-3 recommendations, and comparison.

## T8 Creative Director suite

The [Tudou real-API report](./docs/EMOTION_API_ACCEPTANCE.md) retains failures
and separates the initial 48-slot A/B from revised follow-ups. It does not show
a universal advantage over Extreme. H3 now automatically normalizes fullwidth
speaker IDs, safely bound missing IDs and explicit language-tag aliases, even
with Quality Off, on local/API paths. This free step preserves actual words.
Ambiguous multiple voices retain the complete draft and a diagnostic rather
than guessed identities; optional Quality Repair still allows at most one paid
correction. See [vocal-format fix and evidence](./docs/H3_VOCAL_PROTOCOL_FIX.md).

The suite adds planning, exploration, revision, and delivery helpers without replacing the three core enhancers. Existing core node IDs, serialized widget order, defaults, and outputs remain unchanged.

| Node | LLM calls | Purpose |
| --- | ---: | --- |
| `T8 Film Project Router` | 0 | Maintain stages, authoritative inputs, revisions, world contracts, and downstream invalidation caused by upstream changes |
| `T8 Character Performance Bible` | 0 | Compile objective, obstacle, tactics, physical inertia, voice, and listening behavior into a lightweight contract capped at three observable cue channels per beat |
| `T8 Character Performance Bible Stack` | 0 | Combine 1–8 independent character contracts, reject duplicate IDs, and keep each character's objective, tactic, and cues separate in multi-character shots |
| `T8 Creative Director` | 0 | Shared story, identity, world, visual, motion, and sound brief with `LOCK / EVOLVE / AUTO` policies |
| `T8 Creative Context Assembler` | 0 | Compile the brief, reference map, Creative DNA, and personal preset into a `STRING` for existing nodes |
| `T8 Directed Revision` | 1 | Apply only the requested delta and return a local diff |
| `T8 Long-form Planner` | 1 | Split any positive duration into H3/Seedance segments with continuity, world-rule, knowledge-state, and stale-stage checks |
| `T8 Reference Role Mapper` | 1 | Analyze only directly connected user images/videos and assign identity, costume, scene, motion, camera, style, and exclusion roles |
| `T8 Creative Candidate Lab` / `T8 Candidate Selector` | 1 / 0 | Generate 2–4 structurally distinct directions and select one locally |
| `T8 Storyboard Pack` | 1 | Global prompt, shot JSON, keyframes, transitions/sound, media bindings, performance IR, and causality/value/necessity/setup-payoff audit |
| `T8 Creative DNA Mixer` | 0 | Blend structure/camera/payoff mechanics from up to three non-official T8 cases without using preview media |
| `T8 Personal Creative Preset` | 0 | Store user-owned text rules inside the workflow only |
| `T8 Music Creative Lab` | 1 | Lyrics/caption candidates, scoped lyric revision, titles, and soft CJK singability text checks |
| `T8 Creative Version Stack` | 0 | Select or roll back among up to eight prompt, lyric, or caption versions |
| `T8 Music-to-Video Beat Sheet` | 1 | Convert text lyrics/captions and user-known timing facts into H3/Seedance directing constraints |

LLM-backed helpers default to Seedance NZ. Connect `T8 LLM Provider Config` to use AI Workshop, an OpenAI-compatible endpoint, or local GGUF instead. Each execution represents one logical generation request. Seedance NZ may make up to six bounded transport attempts only for the safe gateway set 500/502/503/504/520–530; authentication, balance, rate-limit, and ambiguous read-timeout failures are not blindly repeated. A non-empty unstructured provider response is preserved and reported with `structured_response=false` instead of being rejected.

The seven candidate scores are deterministic local text heuristics, not model self-scores or objective artistic judgments, and they never reject a non-empty candidate. Storyboard keyframe and transition/sound tables are derived locally from the returned shot contract to avoid duplicated paid output. On 2026-08-28 the real `bytedance/doubao-seed-evolving` endpoint passed redacted binary-contract checks for candidates, directed revision, long-form planning, a four-shot storyboard, image role mapping, Chinese lyric candidates, and a five-event MV beat sheet. That acceptance score is not a subjective art-quality score.

For Router continuations, blank authoritative fields inherit. Enter `[CLEAR_INHERITED]` (or `[清空继承]`) in one field to delete only that inherited value while other blank fields continue to inherit. Router, Long-form, and Storyboard status cards follow the ComfyUI locale and grow with wrapped diagnostics. Long-form and Storyboard default to compatibility warning so existing workflows retain their behavior; select the recommended strict contract policy to stop downstream execution with ComfyUI's native blocker while preserving the card and JSON `validation_errors`. These local checks do not add an LLM call.

On 2026-08-30, six real paired text A/B groups covered causality/value shift, setup/payoff, tactic progression, silent acting, world-rule/permanent-cost continuity, and knowledge-gap/downstream invalidation. With identical cases and seeds on Seedance NZ `qwen/qwen3.6-flash`, the former contract averaged 44 and the final enhanced contract averaged 100; all six enhanced groups were non-regressive. These are deterministic JSON-shape, literal-anchor, ordering, cue-budget, and state-field checks, not subjective artistic scores. The final retest reused six matching paid baselines and issued six new enhanced requests. Two earlier `bytedance/doubao-seed-evolving` enhanced trials returned HTTP 524, were excluded from scoring, and stored no response text. See the redacted [`film_workflow_paid_ab_2026-08-30.json`](./tests/fixtures/film_workflow_paid_ab_2026-08-30.json) report and the reproducible [`film_workflow_ab_benchmark.py`](./film_workflow_ab_benchmark.py) runner. New reports record repository version/commit, model ID, parameter and seed policies, and contract hashes. `--model` supports separate cloud-model reruns and baseline reuse requires an exact model/contract match. Local-Qwen parameter delivery is covered by local regression tests, but is not presented as real cross-model quality evidence until an actual local run is recorded.

For final H3 / Seedance render acceptance, [`film_workflow_render_acceptance.py`](./film_workflow_render_acceptance.py) consumes a real-video manifest and records hashes, ffprobe duration/stream evidence, and a named five-axis human review. It neither generates nor stores video/credentials and never treats a perfect text-contract score as a perfect rendered film.

Only media connected directly to Reference Role Mapper is analyzed. Bundled official/T8 GIFs and case-source videos are never model references. Local video mode uses timestamped visual samples and does not analyze audio. The Beat Sheet node has no AUDIO input and never claims to hear a song or detect BPM.

## Installation

> **Update recommendation: prefer GitHub.** When a new Registry version is under review, `Pending`, or `Flagged`, ComfyUI-Manager may silently fall back to an older `Active` release. Installation can appear successful while new nodes, features, and urgent fixes remain unavailable. Fully restart ComfyUI after updating, refresh the browser with `Ctrl+F5`, and never keep duplicate copies of this node pack under `custom_nodes`.

### GitHub installation / update (recommended)

For a first installation, run this inside the ComfyUI `custom_nodes` directory:

```bash
git clone https://github.com/T8mars/comfyui-minimax-h3-prompt-enhancer-T8.git
```

For an existing Git clone, run this inside the plug-in directory:

```bash
git pull --ff-only
```

If the previous copy came from Manager or a ZIP, close ComfyUI, move the old plug-in directory out of `custom_nodes`, and then clone into the single canonical directory. Do not keep the old and new directories together.

Expected layout:

```text
ComfyUI/
└─ custom_nodes/
   └─ comfyui-minimax-h3-prompt-enhancer-T8/
```

### ComfyUI-Manager / Registry

Search for:

```text
MiniMax H3 / Seedance 2.0 / Music 3 Prompt Enhancer (T8)
```

Or install with Comfy CLI:

```bash
comfy node install minimax-h3-seedance-music3-prompt-enhancer-t8
```

The Registry package contains the node runtime code, pinned official Skills, the non-official case library, eight official GIFs, and a small preview-channel manifest. The 654 T8 GIFs are not embedded in the Registry ZIP. When a user opens a T8 case, the node downloads only its small release shard and caches it under `ComfyUI/user/t8_prompt_enhancer/preview_assets`. The package still excludes API keys, tests, source delivery batches, the standalone `llama-server` runtime, install/download scripts, and GGUF weights. Both GitHub and Manager installations use the active ComfyUI Python environment for GGUF inference. The GitHub checkout also includes an optional model download and wheel verification script.

All 662 official/T8 previews remain available. The main repository retains the eight official GIFs and the previous 377 T8 GIFs as an offline baseline; all 654 T8 previews, including new additions, are updated through the versioned [`comfyui-minimax-h3-prompt-enhancer-T8-assets`](https://github.com/T8mars/comfyui-minimax-h3-prompt-enhancer-T8-assets) release channel. Shards, individual GIFs, catalog identities, and source hashes are verified before cache installation. Offline or failed preview downloads never stop prompt enhancement.

Restart ComfyUI after installation. If the frontend still shows an older node layout, refresh the browser with `Ctrl+F5`.

## Quick start: MiniMax H3

1. Add `MiniMax H3 Prompt Enhancer (Cloud / Local GGUF)`.
2. Enter a basic idea in the video concept/prompt field.
3. Select the generation type, duration, shot count, rewrite mode, output language, core Skill protocol, and optional official or T8 template. The H3 duration field accepts any positive whole number of seconds; the node imposes no maximum, although downstream generators may still do so.
4. Connect the images or videos required by I2VA, FL2VA, L2VA, Ref2VA or Hybrid.
5. Supply the selected cloud provider's API key, or choose local GGUF mode without a key. Starting in v1.47.2, the model and vision projector (AUTO supported) appear directly below **API mode**. Expand **GGUF 高级设置 / Advanced** there to change context, output tokens and other local settings. If the old layout persists after updating, press Ctrl + F5.
6. Click the run button at the bottom of the node.
7. Read the final `STRING` from `enhanced_prompt`.

H3 generation types:

| Mode | Meaning | Required media |
| --- | --- | --- |
| `T2VA` | Text-to-audio-video prompt | None |
| `I2VA` | Develop forward from a first frame | `first_frame` |
| `FL2VA` | Design motion between first and last frames | `first_frame` and `last_frame` |
| `L2VA` | Build a plausible lead-in that resolves at the last frame | `last_frame` |
| `Ref2VA` | Reference-based generation or editing | At least one reference image or video |
| `Hybrid` | Keyframe boundaries + visual references | First and/or last frame, plus an additional reference image/video |

Import [`example_workflows/minimax_h3_prompt_enhancer_example.json`](./example_workflows/minimax_h3_prompt_enhancer_example.json) for a ready-to-use cloud example.

## Quick start: Seedance 2.0

1. Add `Seedance 2.0 Prompt Enhancer (Cloud / Local GGUF)`.
2. Enter the video concept. Task intent, organization, duration, and shot count can remain `AUTO` initially. Seedance duration also accepts any positive whole number of seconds, with no node-imposed maximum; downstream generator limits still apply.
3. Connect the required first frame, last frame, reference images, or reference videos.
4. Choose official Chinese references such as `@图片N/@视频N` or Seedance.nz English references such as `@Image N/@Video N`.
5. Optionally select a T8 case or community Skill to transfer causal structure, rhythm, camera grammar, and transitions without copying its subject matter.
6. Supply a cloud API key or select local GGUF mode.
7. Connect `enhanced_prompt` to the prompt input of the downstream Seedance 2.0 video node.

Task intentions:

| Mode | Purpose | Media rule |
| --- | --- | --- |
| `AUTO` | Infer from intent and connected media | Used when the task is unambiguous |
| `T2V` | Text-to-video | No media |
| `I2V` | First-frame image-to-video | `first_frame` only |
| `FL-I2V` | First/last-frame transition | `first_frame` and `last_frame` |
| Multimodal reference | Reuse identity, motion, camera, style, or other observable traits | At least one reference asset |
| Video edit | Add, remove, or change content in an existing video | At least one reference video |
| Video extend | Extend a video forward or backward | Exactly one reference video |
| Track completion | Generate a bridge between clips | Two or three reference videos |
| Combined task | Reference one asset while editing another | An edited video plus at least one other asset |

Simple requests use one compact paragraph. Complex requests use consecutive shot events. Fixed shot counts are generation constraints sent to the LLM, not local response-validation rules.

Import [`example_workflows/seedance20_prompt_enhancer_example.json`](./example_workflows/seedance20_prompt_enhancer_example.json) for a cloud example.

## Quick start: MiniMax Music 3

1. Add `MiniMax Music 3 Prompt & Lyrics Enhancer (T8)`.
2. Describe genre, theme, mood, use case, vocal direction, and arrangement development.
3. Choose `AUTO`, generate new lyrics, strictly preserve lyrics, scoped lyric rewrite, or instrumental.
4. Use the full official mode for official routing and progressive reference selection, or the fast core mode for the three-section caption contract only.
5. Supply a cloud API key or choose local GGUF mode.
6. Send `lyrics` to Music 3 `input` and `music_caption` to Music 3 `instructions`, or parse `music3_payload_json` directly.

Outputs:

```text
lyrics
music_caption
music3_payload_json = {"input": lyrics, "instructions": music_caption}
enhancement_report_json
```

The official Skill generates this ordered caption contract, normally in English:

```text
### Global Metadata
### Vocal Details
### Arrangement
```

Lyrics and captions are intentionally isolated. Lyric generation and scoped rewriting are clearly marked T8 extensions; strict preserve mode passes the original lyrics through byte-for-byte. The lyric-language setting controls only `lyrics` and does not change the language of `music_caption`.

Import [`example_workflows/music3_prompt_lyrics_enhancer_example.json`](./example_workflows/music3_prompt_lyrics_enhancer_example.json).

## Example workflows

| Workflow | Purpose |
| --- | --- |
| [`minimax_h3_prompt_enhancer_example.json`](./example_workflows/minimax_h3_prompt_enhancer_example.json) | H3 cloud example |
| [`seedance20_prompt_enhancer_example.json`](./example_workflows/seedance20_prompt_enhancer_example.json) | Seedance 2.0 cloud example |
| [`music3_prompt_lyrics_enhancer_example.json`](./example_workflows/music3_prompt_lyrics_enhancer_example.json) | Music 3 cloud example |
| [`basic_workflow_multi_task_connections.json`](./example_workflows/basic_workflow_multi_task_connections.json) | One shared provider configuration connected to all three core nodes |
| [`minimax_h3_local_qwen_example.json`](./example_workflows/minimax_h3_local_qwen_example.json) | H3 with local Qwen and shared provider configuration |
| [`seedance20_local_qwen_example.json`](./example_workflows/seedance20_local_qwen_example.json) | Seedance 2.0 with local Qwen and shared provider configuration |
| [`music3_local_qwen_example.json`](./example_workflows/music3_local_qwen_example.json) | Music 3 with local Qwen and no visual projector |
| [`prompt_inspector_local_qwen_example.json`](./example_workflows/prompt_inspector_local_qwen_example.json) | Local H3 enhancement followed by local structural inspection |
| [`text_utilities_example.json`](./example_workflows/text_utilities_example.json) | Built-in `T8 Prompt Text` to `T8 Show Text` STRING workflow |
| [`creative_direction_revision_example.json`](./example_workflows/creative_direction_revision_example.json) | Creative Director → Candidate Lab → selection → directed revision |
| [`creative_longform_storyboard_example.json`](./example_workflows/creative_longform_storyboard_example.json) | Film state, a character-performance bible, and one creative brief drive long-form segmentation and storyboard audit |
| [`creative_music_video_suite_example.json`](./example_workflows/creative_music_video_suite_example.json) | Music candidates, version selection, and H3/Seedance 2.0 beat-sheet direction |
| [`creative_reference_dna_preset_example.json`](./example_workflows/creative_reference_dna_preset_example.json) | Reference roles, T8 Creative DNA, and a personal preset assembled into a legacy-compatible STRING context |

All 13 bundled workflows omit API keys and use only nodes included in this repository.

## Official Skills and T8 templates

MiniMax's nine H3 Skills consist of one always-on core writing Skill and eight optional scene Skills. The core Skill defines shared fields, timelines, speaker labels, media roles, and sound contracts; it is not a visual preset and cannot be disabled.

The eight optional scene Skills cover minimalist product ads, 3D animation shorts, brand promos, music-video typography, co-op game intros, paper-collage explainers, papercraft stop-motion explainers, and live-action/hand-drawn fusion. The node adapts the prompt-writing constraints that fit a single H3 prompt. It does not claim to run MiniMax Hub agents, canvas tools, asset generation, approval, editing, or delivery workflows.

T8 non-official cases and community Skills are maintained separately from all official Skills. When a T8 non-official selector and an optional official scene Skill are both selected, the T8 selector takes precedence and the optional official scene Skill is temporarily inactive. The always-on H3 core Skill remains active. Clearing the T8 selector restores the saved official scene selection without changing workflow wiring.

Preview GIFs are human-interface previews only. They are never attached to or sent as model reference material. Both video nodes expose a non-serialized **Manage / update T8 dynamic previews** button with smart on-demand (default), full auto, and manual modes, plus check, install, repair, and clear actions. Settings live in the ComfyUI user directory and do not alter workflow JSON, node IDs, inputs, outputs, API keys, or prompt execution.

## Rewrite modes

| Mode | Temperature | Behavior |
| --- | ---: | --- |
| `strict` | `0.2` | Preserve intent and media facts; add only necessary structure and continuity |
| `balanced` | `0.7` | Add reasonable shots, lighting, motion, ambience, sound, and rhythm while preserving the brief |
| `creative` | `1.2` | Expand visual direction, camera design, action transitions, sound layers, and music direction |

These temperatures are product defaults, not provider recommendations.

## Providers

### ZhenZhen Affordable AI Shop

The fixed service root is:

```text
https://api.seedance.nz
```

The visual model is fixed to `bytedance/doubao-seed-evolving`. Connect any `STRING` output to the API-key socket, enter a key inside the node, or set `SEEDANCE_API_KEY`. A connected value takes priority.

The Seedance.nz transport tries an explicit direct route first, then uses the environment proxy only for a bounded retry after a confirmed pre-connection SSL/ConnectTimeout failure. Authentication, balance, rate-limit, ProxyError, read-timeout, mid-stream disconnect, and user-defined OpenAI-compatible failures are not blindly retried when that could duplicate a paid request. Seedance chat responses are streamed into an in-memory checkpoint. SSE is always decoded from raw bytes as UTF-8 instead of trusting a missing or incorrect gateway charset, and a complete finish marker is returned even if the proxy drops the final connection close. A 2026-09-01 live acceptance captured a `text/event-stream` response that Requests classified as `ISO-8859-1`; after the fix, one request produced 228 Chinese characters, zero replacement characters, and an exact zero-request restore. Music 3 official reference selection keeps its larger bounded HTTP-gateway retry budget because at least one official reference is required in full official mode.

Each core node exposes **Restore last cloud result (no regeneration)**. It reads only a complete result retained in the current ComfyUI process for that exact node, never calls the provider, expires after one hour, and is cleared on restart. Partial streams are not presented as final output. If the provider completed but zero response bytes reached ComfyUI, safe recovery is impossible: a 2026-09-01 live probe confirmed that the current endpoint produces and charges distinct completions for repeated requests carrying the same `Idempotency-Key`, and exposes no working completion-ID lookup endpoint. The node therefore reports that limitation instead of silently issuing another paid generation.

### ZhenZhen AI Workshop

The fixed chat endpoint is:

```text
https://ai.t8star.org/v1/chat/completions
```

The default model is `gemini-3.5-flash`. Select Custom to enter another complete model ID. H3 and Seedance require a model that actually understands images and videos; Music 3 requires text Chat Completions only. Images and complete videos are sent as Base64 Data URLs using the representation verified against this gateway.

Use `T8STAR_API_KEY` when the node key is empty.

### OpenAI-compatible provider

Only one Base URL and one model ID are required. The Base URL may be a service root, a versioned root such as `/v1` or `/api/v3`, or a complete `/chat/completions` URL. The node normalizes the final chat endpoint.

- Images are always encoded as PNG Base64 Data URLs in the same Chat Completions request.
- Connected videos without a material URL are sampled in timeline order and sent as up to nine timestamped JPEG `image_url` parts. This supports image-only vision endpoints such as llama.cpp and never analyzes audio.
- Optional HTTP(S) video material URLs are passed through as `video_url` in connection order and should be used only when the provider explicitly supports that content part.
- There is no second upload URL.
- The provider and selected model must actually support the multimodal content parts used by H3 or Seedance.
- Base URL and model ID are saved in the current workflow and restored across runs and API-mode switches. API keys are not stored in this compatibility state.

Environment fallbacks are `OPENAI_API_KEY` and `OPENAI_BASE_URL`.

## Shared provider configuration and helper nodes

The repository also includes:

- `T8 LLM Provider Config`
- `T8 Performance Director Config`
- `T8 Prompt Inspector`
- `T8 Prompt Text`
- `T8 Show Text`

The green shared-provider socket is not a `STRING` socket. Add `T8 LLM Provider Config` and connect its provider-config output to the matching optional input on a core node. Normal API-key `STRING` wiring remains separate and retains priority.

When connected, the shared node controls provider, model, Base URL, local GGUF settings, temperature policy, and allowlisted extra parameters. Disconnecting it immediately restores each core node's own saved settings. Local credential aliases can keep real keys in the ComfyUI user directory while workflows store only an alias.

`T8 Prompt Inspector` is local and non-blocking. It preserves the original text, reports reproducible structural warnings plus non-scoring performance advisories, does not call an LLM, and does not judge creative quality.

### Performance Director Config

Connect the `T8 Performance Director Config` Custom Type output to H3, Seedance 2.0, or `T8 Storyboard Pack`. The config node itself makes no request; it controls the performance-directing section in the next enhancer request.

- `AUTO` is the default and applies only when the text or connected media actually contains a person/character, emotion, dialogue, reaction, or acting intent. Landscape, product, typography, and music-only requests skip it.
- `Strong` explicitly organizes acting as trigger → reception → one primary response → settled/end state.
- `Off` injects no performance-directing rule and restores the original compiler path.
- `Extreme` is appended after the original three options to keep their order stable. It treats even an already enhanced prompt as an editable draft and materially rewrites performance timing, causality, and beat order while preserving character facts, media identity, exact dialogue, duration/shot count, and the target model's native format. Adjective-only or synonym-only edits do not satisfy this mode, and non-character requests never receive invented actors or plot events.

The guidance converts abstract emotion into observable gaze, eyelid, breath, shoulder/neck, hand, or posture cues and establishes camera side plus a concrete gaze target before facial direction. Each trigger, reception, response, or settle beat keeps at most three high-signal cue channels per character instead of stacking an action checklist. A large state change may use a motivated eye/head movement, foreground/action occlusion, or cut, but a transformation the user explicitly requires to remain continuously visible is never hidden. It never invents dialogue and keeps incompatible swallowing or mouth-closing beats outside the speaking span.

AUTO, Strong, and Extreme also lock user-named body parts, product components, colors, left/right relations, and quoted text: for example, “the pupil turns gold” may not become “the iris turns gold.” User-fixed duration/count, verbatim dialogue, media roles, official Skills, hard constraints, and LOCK anchors always win. To audit an enhanced result, connect the original request to Prompt Inspector's optional `source_prompt` socket; the comparison is fully local, warns without rewriting, and adds no request.

H3 and Seedance use separate compilers. Seedance never receives H3 fields, tags, speaker IDs, millisecond timing, or frame-grid notation. Storyboard adds optional per-shot `dramatic_trigger`, `reception_beat`, `primary_performance_beat`, `observable_cues`, `gaze_target`, `speech_span`, `state_transition_strategy`, and `performance_risks`; non-performance shots keep empty values rather than invented emotion.

This feature was informed by the community-maintained [`phileiny/h3-storyboard-skill`](https://github.com/phileiny/h3-storyboard-skill) at pinned commit `ab65851f599435a1ff94ea4931949bd7bcaf069b`. It is not an official MiniMax Skill or a proven cross-model law. Exact source hashes, license, evidence scope, and prohibited overclaims are in [`research_sources/h3-storyboard-skill.lock.json`](./research_sources/h3-storyboard-skill.lock.json) and [`research_sources/NOTICE.md`](./research_sources/NOTICE.md).

Maintainers can create a deterministic offline 200-render paired A/B manifest. Every row starts as `pending`; the tool does not generate video or count missing evidence as success:

```bash
python tools/verify_research_source.py
python tools/performance_benchmark.py init --output performance-benchmark.json
python tools/performance_benchmark.py validate performance-benchmark.json
python tools/performance_benchmark.py summarize performance-benchmark.json
```

The report enters an observation state only after immutable model metadata, paired artifact hashes, registered metrics, and blind reviews are supplied. Full-frame PSNR is not accepted as facial acting quality.

## Local GGUF / llama.cpp

Local mode is the fourth mutually exclusive provider and requires no API key, Base URL, or cloud model ID. The node recursively scans:

```text
ComfyUI/models/LLM/
```

Subdirectories are supported. The scanner reads lightweight GGUF metadata, separates main models from `mmproj` projectors, preserves legacy filenames, and recommends a compatible visual projector. File symlinks may point outside this directory, use relative targets, or resolve to extensionless UUID blobs; the link entry itself may also be an extensionless UUID. A suffixless entry is listed only when its content has the GGUF magic header, so unrelated UUID files, directories, and broken links remain excluded. Workflows keep the relative entry under `models/LLM` and resolve it only at execution time, so a hosted platform does not need to expose its absolute backing-store path. Restart ComfyUI or use the local Qwen rescan button after changing links. Discovery means the file can be offered to llama.cpp; it does not mean every third-party model has passed this project's quality suite.

`Local tokens per generation (including thinking)` is the shared generation ceiling for reasoning and the final artifact. The former 8192 ceiling was a conservative project guardrail, not a Qwen or llama.cpp limit. New nodes and bundled examples default to `16384`, and users may set `256–61440`; existing workflows retain their saved value and can be raised manually. Prompt text and every explicitly connected image/video are preserved first. When the configured ceiling would crowd out valid reference media, the node automatically lowers the effective ceiling for that run instead of misreporting that Ref2VA accepts only one image. If the context cannot hold all media plus the minimum 256-token output, the error reports the approximate required context; increase `local_context_size` from `32768` to `65536`, shorten the prompt/template, or lower the video sampling rate. Larger contexts consume more RAM/VRAM.

GitHub and Registry installations use **only** the in-process `llama-cpp-python` binding. There is no bundled server lookup, PATH search, subprocess or fallback. If you previously used only a standalone server, install a matching wheel in the Python interpreter that runs ComfyUI. Existing services and files are left alone. Cloud providers and the explicit Strata bridge do not require the wheel. Existing GGUF model paths, projector choices and workflow inputs are unchanged.

If the active ComfyUI Python environment has no usable `llama-cpp-python`, all three core nodes now include a **Get prebuilt llama-cpp-python Wheel** button linking to [JamePeng releases](https://github.com/JamePeng/llama-cpp-python/releases). Choose a wheel that matches the actual ComfyUI Python ABI, operating system, and CUDA version, then install it with ComfyUI's Python rather than the system Python:

```powershell
& "path\to\ComfyUI\python.exe" -m pip install "path\to\llama_cpp_python-....whl"
```

This is an optional third-party binary source. The node never downloads or installs a wheel silently. Fully restart ComfyUI after installation and use **Check local Qwen installation / rescan GGUF** to verify the imported native runtime. Choose the CPU or CUDA build appropriate for your hardware.

From the GitHub checkout, `--runtime` checks the binding only. The node never installs a wheel or downloads weights during execution. Use `--model` to fetch and verify selected model files explicitly. Running the helper with no flags also downloads the default model.

```powershell
& "path\to\ComfyUI\python.exe" install_local_qwen.py --dry-run
& "path\to\ComfyUI\python.exe" install_local_qwen.py --runtime
& "path\to\ComfyUI\python.exe" install_local_qwen.py --model --model-variant official
& "path\to\ComfyUI\python.exe" install_local_qwen.py --model --model-variant uncensored
& "path\to\ComfyUI\python.exe" install_local_qwen.py --model --model-variant heretic-9b
& "path\to\ComfyUI\python.exe" install_local_qwen.py --model --model-variant all
```

Pinned installer assets:

| Asset | File | Approximate size |
| --- | --- | ---: |
| Default model | `Qwen3.8-27B-Q4_K_M.gguf` | 15.93 GiB |
| Optional third-party model | `qwen3.8-27b-uncensored-fp8-q4_k_m.gguf` | 15.66 GiB |
| Optional compact third-party model | `Qwen3.8-9B-heretic-uncensored.i1-Q6_K.gguf` | 6.85 GiB |
| Visual projector | `mmproj-F16.gguf` | 0.86 GiB |

`heretic-9b` installs only the pinned text model because its upstream repository does not publish a matching mmproj. It works directly for Music 3 and text-only H3/Seedance requests; image or sampled-video use requires a separately supplied compatible 9B projector, selected through AUTO matching or explicitly by the user. The existing 27B default remains unchanged for workflow compatibility. More generally, H3 and Seedance require a compatible `mmproj` whenever images or sampled video frames are connected. Music 3 is text-only and never loads a visual projector. Local video analysis uses timestamped sampled frames in an ordered contact sheet; it analyzes visible sequence only and never claims to read or transcribe the original audio track.

For both local GGUF and cloud inference, the selected output language is repeated as a final authoritative instruction after all embedded Skills and examples. This applies to H3, Seedance 2.0, and Music 3 Structured Caption prose. Only after a complete response has arrived, if the result is an obvious dominant-language mismatch, the node performs one low-temperature language-only correction; conforming output adds no extra call, and an ambiguous network state never triggers this follow-up. Required protocol fields, timestamps, reference labels, and exact user dialogue, lyrics, brand/UI copy, and visible text remain unchanged. H3's strict all-English official profile still intentionally overrides the Chinese selector.

The compact 9B Q6_K model passed a real llama.cpp compatibility run with 12/12 deterministic checks: exact text token, image OCR/shapes/colors, early/late sampled-video codes, motion directions, temporal order, media counts, and the no-audio-analysis boundary. The visual run used a separately supplied `mmproj-Qwen3.5-9B-Uncensored-HauhauCS-Aggressive-BF16.gguf`; this installer does not download or distribute that projector. The redacted report is [`tests/fixtures/local_qwen_heretic_9b_compatibility_2026-08-25.json`](./tests/fixtures/local_qwen_heretic_9b_compatibility_2026-08-25.json).

**Slow local enhancement on a 16 GB card?** The in-process llama-cpp-python backend estimates the GPU layer budget from available CUDA memory, GGUF size, projector and context. When the model exceeds that budget, it keeps part of Qwen3.8 on the CPU or, on supported Qwen4 builds, offloads routed experts first. Look for [T8 GGUF] in the console. The node does not silently shorten context or output limits. For shorter requests try 16384 context, 2048 output and thinking off. Allow more context for long prompts or multiple images. Restart ComfyUI after updating to release previously cached models.

Actual speed depends on your card, available RAM, build and context. The in-process manager serializes local requests; cancellation may wait for a synchronous model call to return. No local GGUF port or service token is needed.

When alternating GGUF and video/image workflows, the AUTO memory policy rechecks ComfyUI memory before each local task, including reuse of a warm GGUF. The explicit Keep Comfy models policy still prevents automatic release. ComfyUI's free-memory action does not itself unload this node's warm GGUF; prefer the default unload-after-run policy when alternating large models. Version 1.42.1 fixes a missing memory check on warm reuse. The complete hardware-specific stall reported in issue #25 has not been reproduced on the same GPU and model.

See [`THIRD_PARTY_NOTICES.md`](./THIRD_PARTY_NOTICES.md) for pinned revisions, hashes, licenses, and attribution.

## API-key security

- A connected API-key `STRING` takes priority over the in-node value.
- Masking prevents casual display on the canvas; it is not encryption.
- Clicking Save to Workflow stores the key in workflow JSON. Click Clear before sharing a workflow.
- Prefer environment variables or local credential aliases for shared workflows.
- Examples and tests contain no real API keys.
- The node does not write keys, request bodies, provider URLs, media URLs, or response bodies to logs.

Recent execution diagnostics are memory-only and redacted. They include node class, provider name, result, stage durations, attempt count when available, media count, cache status, and error category. They disappear when ComfyUI exits.

## Media handling

- Cloud images use PNG. Seedance.nz uploads them; AI Workshop and OpenAI-compatible mode inline them as Base64 Data URLs.
- Cloud video uses the native ComfyUI `VIDEO` stream. Seedance NZ uploads complete bytes and AI Workshop inlines complete bytes using its verified protocol. OpenAI-compatible mode sends timestamped sampled frames by default, or passes through an explicitly supplied HTTP(S) video URL.
- Local GGUF mode samples frames at real timestamps and respects the active crop window. It does not upload original video bytes or analyze audio.
- Supported containers include MP4, AVI, MOV, and MKV, up to 50 MB per file.
- H3 Ref2VA accepts up to nine images, three videos, and twelve total reference assets. Neither the H3 nor Seedance 2.0 enhancer imposes a per-video or total reference duration cap, or a two-second minimum; duration metadata must be valid and positive. Provider upload limits and model context/memory budgets still apply, as do any limits of downstream video-generation services.

## Output and error behavior

H3 and Seedance return:

```text
enhanced_prompt: STRING
```

Non-empty upstream content is returned even if it misses a requested word count, shot count, Markdown style, time-code shape, or provider `finish_reason`. H3 performs a local field reorder only when every expected field is present exactly once and only the order is wrong. If fields are missing, duplicated, unrecognized, or already ordered, the upstream text is preserved. Seedance has no fixed H3 field contract and passes non-empty content through without structural rejection.

The node still reports genuine failures such as invalid credentials, insufficient balance, network/timeout/rate-limit/provider errors, media encoding or upload failure, malformed JSON, empty response content, missing or damaged local GGUF/mmproj/runtime files, context-budget overflow, and local inference crashes. Proxy/read/stream failures explicitly state that upstream completion may be ambiguous and direct users to the memory-only recovery button; they are never mislabeled as content moderation failures.

Music 3 uses soft post-generation checks for caption order, lyric leakage, instrumental/vocal conflicts, selected-reference overlap, timeline omissions, and token budget. Non-empty useful results are not discarded merely because a soft target was missed.

## Testing

Run the deterministic test suite from the directory above the ComfyUI root:

```powershell
.\python\python.exe -m unittest discover -s ComfyUI\custom_nodes\comfyui-minimax-h3-prompt-enhancer-T8\tests -v
```

Release verification:

```powershell
.\python\python.exe ComfyUI\custom_nodes\comfyui-minimax-h3-prompt-enhancer-T8\tools\verify_repository.py
.\python\python.exe ComfyUI\custom_nodes\comfyui-minimax-h3-prompt-enhancer-T8\tools\release.py --check-prepush
```

The deterministic suite uses mocked providers, local media fixtures, and pinned Skill resources. Release verification also evaluates the effective `.comfyignore` archive, rejects known Registry YARA tripwires in shipped Python, and enforces the 90 MiB GIF budget that leaves room below the Registry 100 MB ZIP ceiling. It does not upload assets, call paid APIs, or incur charges. Live smoke scripts require an explicit confirmation flag and may incur provider costs. Large local-model quality tests load approximately 18 GB of weights and should only be run when that resource use is intentional.

## Community and resources

| Resource | Link |
| --- | --- |
| Bilibili | [T8 on Bilibili](https://space.bilibili.com/385085361) |
| YouTube | [T8star-Aix](https://www.youtube.com/@T8star-Aix/) |
| API | [Get a ZhenZhen API key](https://api.seedance.nz/sign-up?aff=5f4w) |
| Online AI applications | [RunningHub profile and applications](https://www.runninghub.ai/zh-cn/user-center/1907375370302308353/userPost?inviteCode=rh-v1121) |
| ComfyUI package | [Quark Drive](https://pan.quark.cn/s/264edb7e36bd) |
| Model package | [Quark Drive](https://pan.quark.cn/s/c9c267081fbf) |
| Hugging Face | [t8star](https://huggingface.co/t8star) |
| Local Skills and integration package | [T8 MiniMax and Seedance local Skills](https://github.com/T8mars/minimax-h3-prompt-skill-T8) |

## References

- [MiniMax H3 base prompt-writing guide](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md)
- [MiniMax H3 full reference-mode guide](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/docs/VIDEO_PROMPT_WRITING_GUIDE_ref_en.md)
- [Pinned MiniMax H3 creative Skills snapshot](https://github.com/MiniMax-AI/MiniMax-H3/tree/743d51e83329cbae6c7694f1c7b89576e7c25e07/skills)
- [Pinned MiniMax H3 core prompt-writing Skill](https://github.com/MiniMax-AI/MiniMax-H3/blob/d21241f0a4b3acbb34c97dae47fa417b7065e438/skills/h3-prompt-writing/SKILL.md)
- [Seedance API documentation](https://api.seedance.nz/docs/llms.txt)
- [Seedance 2.0 official model page](https://seed.bytedance.com/en/seedance2_0)
- [Seedance 2.0 official Prompt Optimizer Skill](https://arkdocs.tos-cn-beijing.volces.com/files/video-generation/SKILL.md)
- [MiniMax Music 3 official repository](https://github.com/MiniMax-AI/MiniMax-Music3)
- [Pinned MiniMax Music 3 caption-rewriter Skill](https://github.com/MiniMax-AI/MiniMax-Music3/tree/91410fb657c007ae57c60df8240f5ece5be089c7/skills/music-caption-rewriter)
- [Qwen3.8-27B GGUF](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF)
- [llama.cpp](https://github.com/ggml-org/llama.cpp)

## Disclaimer

This is a third-party ComfyUI custom-node project. It is not affiliated with or endorsed by MiniMax, ByteDance, Seedance, or ComfyUI. Provider capabilities, pricing, and availability may change. Users are responsible for securing appropriate identity and content rights for human reference media and for following the policies of downstream services.
