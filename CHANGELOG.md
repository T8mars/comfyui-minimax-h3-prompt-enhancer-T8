# Changelog

All notable changes to this project are documented here. Versions follow
Semantic Versioning and match the versions published to the Comfy Registry.

## [Unreleased]

## [2.1.0] - 2027-01-02

- Add long-form writing to the existing Kling 4.5 node. Choose the new story mode to turn a synopsis into connected segments, or use an event sheet or timed script to retain authored cuts. Single and regular segmented modes, node IDs, ports and saved widget order are unchanged.
- Add a story workbench for event handoffs, storyboards with film and segment timecodes, copying individual prompts, saving and reopening plans, and local shooting, editing, dialogue and mix checklist review. These are writing and review tools, not video or audio generation.
- Support optional Motion Director v1.91.0 and Story Director v1.0.0. Keep verified material local to GGUF and avoid duplicate planning when the packs overlap. Private packs and models are not distributed. Improve continuity checks for props, repeated actions and requested endings.
- Add two ComfyUI examples, a 70-second offline timed script and a 90-second local GGUF story, with previews and updated Chinese and English help.

## [2.0.1] - 2026-12-30

- Fix HappyWan workflow reloads when the prompt is linked or omitted from saved widget values. Fold unused director inputs without hiding connected ones, and keep local model and projector controls in sync with the active writing provider in Classic and Vue.
- Prevent duplicate HappyWan preview requests after reload and restore cached segments without regenerating them. Show unresolved shared providers as pending in Kling 4.5 preflight rather than implying a local run.
- Keep Kling 4.5 analysis independent of generation limits. Align cut times, full-width numbers and revised duration or shot instructions between the UI and backend. Avoid unnecessary continuity repairs for timing phrases and camera moves.

## [2.0.0] - 2026-12-30

- **Local GGUF migration for GitHub installations:** the node now runs only through the in-process `llama-cpp-python` binding. It no longer discovers or launches `llama-server`. If you relied on that server alone, install a compatible wheel in ComfyUI's Python environment, then fully restart ComfyUI. Cloud writers do not require this wheel.
- Add support for the optional, separately licensed Kling 4.5 director pack v1.89.0 (X02–X852). Upgrade a verified v1.56.0 installation with backup and rollback. Private material is not distributed; only local GGUF can read verified chapters.
- Improve Kling shot ordering, timing across cutaways, reactions, repeated impacts, transformation effects, reference roles and scoped edits. Show the actual chapter source and version in Inspect. Preserve node IDs, port order and saved widget values in Classic and Vue.

## [1.48.0] - 2026-12-28

- Add the independent **Kling 4.5 Prompt Enhancer (T8)** with local GGUF and cloud writers, offline storyboard formatting, and five outputs for the prompt, settings, media bindings, segments and diagnostics. The node does not submit video jobs.
- Support first/last frames, up to nine ordered reference images with roles, sampled video evidence, local audio beat analysis and targeted revisions that preserve unaffected shots.
- Separate delivered duration, prompt count, shots per prompt and total character budget. Plan cut points and keep windows, split longer sequences and switch saved segments without a new writing request.
- Include seven importable workflows, bilingual help, media inspection and Classic/Vue canvas support. Built-in writing rules work without the optional, separately licensed director and MV packs.

## [1.47.9] - 2026-12-27

- Fix H3 first-frame language corrections returned inside an editor envelope. Preserve shot numbering and quoted text, and keep local Qwen thinking controls, special tokens, and response handling compatible across Python runtimes.
- Refresh GGUF and projector discovery after directory changes even when timestamps are preserved. Respect restricted CPU affinity and handle Qwen4 loader options on supported wheels.
- Isolate result recovery across workflows and repeated subgraph instances. Keep YuE2 restore commands transient and use ComfyUI-aware routes for frontend actions.
- Improve HappyWan multi-shot timing and dense dance prompts, defer Qwen Image mode checks for linked inputs, and correct local MOSS page geometry and planning output.
- Keep candidate indices selectable, render lyric and caption sections as text, preserve source lyrics after empty edits, and retain input concepts when global planning fields are missing.
- Complete English and Chinese node metadata and help for all 41 nodes. Existing node IDs and workflow interfaces are unchanged.

## [1.47.8] - 2026-12-27

- Ship the local Qwen thinking fix from the 1.47.7 candidate with a compatibility correction for Python runtime instances without text-specific options. Keep YuE2 JSON schema forwarding intact on both Python paths.

## [1.47.7] - 2026-12-27 (candidate only)

- Fix text-only local Qwen3.8 and Qwen3.5 generations that still produced reasoning with Thinking off. On llama-cpp-python builds without native template options, apply the switch to the embedded GGUF template before generation. Use a zero reasoning budget only for an open reasoning prefill when the sampler supports both controls.
- Cover both in-process Python runtime paths. Preserve vision handling, explicit Thinking on, and the existing workflow controls. Add regression tests for native and older wheel signatures.

## [1.47.6] - 2026-12-21

- Fix MiniMax H3 video workflows that failed with "Unknown H3 recovery action" when a legacy workflow or hosted queue supplied 0, "0" or another non-restore value. These inputs now follow normal generation without requiring a workflow edit.
- Keep explicit restore requests cache-only, including when no saved result exists. Cover normal and Prompt Relay outputs with regression tests. No new controls or changes to node IDs, widget order or connections.

## [1.47.5] - 2026-12-20

- Fix excessive GPU memory pressure during local Qwen3.8 27B and Qwen4 GGUF loading in the in-process Python backends. Estimate the layer budget using available CUDA memory, model shards, projector size and the requested context. On supported Qwen4 builds, keep routed experts on the CPU when appropriate.
- Preserve the original Qwen3.5/3.8 9B loading path, context and output settings. Add placement diagnostics, regression tests and Chinese/English setup notes. No workflow, port or standalone llama-server changes.

## [1.47.4] - 2026-12-19

- Fix H3 video, H3 Image and shared provider workflow reloads when widgets are linked. Preserve local GGUF selections, Relay settings and token values across legacy and current layouts, without changing node IDs or socket order.
- Fix GGUF discovery after directory changes, Qwen4 projector selection, and model loading, reuse and cleanup after cancellation or failure.
- Keep newer results when requests overlap, clear stale restore actions on reload and prevent incomplete provider responses from being accepted as successful output.
- Correct Relay timing and shot parsing, preserve literal text and dialogue, and accept CPU BF16 reference images in H3 Image.

## [1.47.3] - 2026-12-13

- Fix the five historical compatibility checks that blocked the 1.47.2 Registry release. Pin the six reviewed H3 UI regions and continue comparing the rest of the source and workflows against their original baselines. Add a regression test for unexpected changes inside and outside those regions.
- Includes the 1.47.2 inline GGUF controls without further runtime or workflow changes.

## [1.47.2] - 2026-12-13

- Fix the MiniMax H3 video prompt enhancer's local GGUF controls. Selecting GGUF now shows the model and vision projector immediately below API mode. Expand the inline settings there instead of using a second switch at the node footer.
- Hide inactive Vue controls without adding disconnected sockets. Keep the 38-value workflow order and support existing 31-value workflows.
- Fix local output-token rounding in the H3 widget: 4096 now stays 4096 instead of snapping to 4352.

## [1.47.1] - 2026-12-13

- Explain HappyWan prompt count, part selection and shots per part in both READMEs and the wiring guide. Compare one 45-second prompt with three 15-second prompts for the same 60-shot plan. Documentation only; no runtime or workflow changes.

## [1.47.0] - 2026-12-13

- Place SHOTS and total prompt characters directly under duration. Split the optional total character target across prompts while preserving legacy per-part targets and saved order.
- Add HappyWan prompt count, separate shots per part (up to 99), and per-shot camera and action checks. Fixed-duration storyboards use contiguous timecodes. Adapt the default local GGUF output budget for long lists.
- Repair stale single-part selections on the canvas without reinterpreting the part number as a shot count. Explain invalid linked values before generation, and keep multi-part and cached selections available.
- Label expanding reference image, video and audio inputs, compact unused advanced inputs and keep existing workflow positions and node IDs.

## [1.46.1] - 2026-12-13

- Restore local GGUF and mmproj discovery when another extension overwrites ComfyUI's registered folders. The catalog reads only configured LLM and clip_vision paths, including extra startup YAML files, without re-registering unrelated folders.
- Keep existing Qwen4 pairing rules, node IDs, widget order and default model directories unchanged.

## [1.46.0] - 2026-12-12

- Add `HappyWanPromptEnhancerT8`, a prompt-only HappyWan node for text, references, keyframes, targeted edits and single-source extension. It returns one selected prompt plus settings, bindings, independent segments and a diagnostic report.
- Add optional local short-drama direction, writing-provider configuration, reference-aware checks, and canvas examples with the downstream video branches disabled. Running the enhancer does not submit a HappyWan video job.

## [1.45.0] - 2026-12-05

- Add `Qwen4GGUFChatT8`, a dedicated offline text and multimodal Qwen4 node.
  It selects only Qwen4 main weights and returns the raw answer and a run
  report, without requiring the Qwen Image 2.1 enhancer or a provider config.
  It accepts optional system and user prompts together as separate messages.
  Keep all 39 existing node registrations and their saved interfaces intact.

## [1.44.0] - 2026-12-05

- Discover GGUF projectors in the original `models/clip_vision` directories as
  well as existing LLM folders and ComfyUI-registered external roots. Expose
  same-name external assets with qualified identifiers instead of hiding them.
- Add independent OpenUncensored / AtomicChat AD Qwen4 asset pairing and
  architecture/projection-dimension checks. Shared `general.name` is not proof
  that their projectors are interchangeable.
- Use Qwen4's embedded template and native llama-cpp-python multimodal API in
  both runtime distributions; text-only requests do not load a projector.
  Keep existing node IDs, workflow fields, defaults and other providers intact.
  Reload warm runtimes when an asset at the same path changes.
- Preserve Qwen4's native reasoning-end control token and return only its
  completed final answer, rather than concatenating hidden-boundary reasoning
  with JSON or prompt text. Reject a thinking run without a completed answer.
- Fix Qwen Image's node-local Run and Restore buttons to queue connected
  T8 Show Text outputs instead of the non-output enhancer node. Add a prompt
  preview if needed and do not trigger downstream image generation.
- Preserve custom Qwen canvas height, reflect the effective shared provider in
  scan/status controls, and ignore stale cloud credential aliases on the offline
  Local Qwen route. Preserve exact integer token budgets in Qwen and Shared Config.
- Keep Qwen canvas status tied to the submitted settings, prevent duplicate
  node-button submissions while queued or running, isolate recovery by workflow,
  and restore without re-validating empty current prompt/reference inputs.
  Reuse rerouted text previews and reflect native bypassed shared-config routing.
- Unblock Qwen preview after a pending job was cleared, without allowing a
  duplicate live job or treating queue-read errors as cancellation. Mark
  results stale when a fixed seed changes during execution.
- Keep Qwen Image reference, prompt and settings sockets in their saved order
  during native clipboard paste and subgraph packing/unpacking, so image edits
  keep receiving the linked instruction instead of a fallback value.
- Mark a Qwen result as changed if a linked input outside its subgraph was
  edited during or after that result's execution. A later edit does not start
  another job or remove the previous output.
- Resolve the effective shared Qwen provider across subgraphs for canvas
  controls. If an OpenAI-compatible Base URL is supplied by a link, do not
  show capabilities for the unused widget URL.
- Place newly added Qwen text previews near the enhancer unless their boxes
  actually collide. Keep the exact typed integer for the image prompt length
  limit instead of snapping it to a multiple of 100.
- Reuse connected Qwen text previews inside native subgraphs or behind a
  bypassed text transform. Queue only the exact text preview targets, not an
  unrelated branch or a newly created duplicate.

## [1.43.1] - 2026-12-05

- Make Qwen Image 2.1's **Image edit** mode select the edit-instruction contract
  automatically, including old workflows saved with Classic or without a
  profile. Previously those workflows could produce a full image description
  and choose a new default canvas instead of preserving the requested edit.
- Show the edit status action whenever Image edit is selected. Preserve all
  input/output IDs, saved widget positions, text-to-image rules and providers.
- Add default/legacy-profile routing, original-canvas, linked-input and browser
  status regressions. A local Qwen3.5-9B two-case comparison confirmed explicit
  color/background edit directives and the original 4:3 canvas; downstream
  rendered-image quality was not evaluated.

## [1.43.0] - 2026-11-22

- Add the opt-in `兔子-舞蹈 / Dance` directional Skill to the existing MiniMax H3
  video and Seedance 2.0 prompt enhancers. Guide footwork, weight transfer,
  beat accents, formations and in-motion handoffs within each native format.
- Include two standalone workflows and usage examples. Preserve the existing
  node interfaces, saved widget order, case IDs and default Off behavior. No
  new duration cap, audio analysis, extra planning call or automatic clipping.

## [1.42.2] - 2026-11-16

- Honor explicit proxy environment settings and NO_PROXY on Seedance cloud
  media upload and chat requests. Keep legacy direct-first routing when no
  explicit environment proxy applies, plus the existing bounded retry budget.
  Only typed connection-establishment failures gain safe route fallback;
  ambiguous accepted POST/read/stream failures remain non-retryable.
  Preserve custom-provider and local Strata routing, TLS validation, node
  interfaces and workflow persistence. Add real loopback HTTPS/CONNECT checks.

## [1.42.1] - 2026-11-12

- Recheck the selected ComfyUI memory policy before reusing a warm local GGUF.
  Both standalone and in-process runtimes previously skipped the AUTO memory
  check on reuse after another workflow loaded video/image models. Keep the
  existing GGUF instance and honor the explicit Keep Comfy models policy.
  Regression coverage verifies both distributions without GPU inference; the
  exact hardware-specific stall reported in issue #25 still needs confirmation.

## [1.42.0] - 2026-11-11

- Show local GGUF model/projector selectors on the main H3 Image panel. Refresh
  after native combo value commits, so choosing Local takes effect immediately
  without connecting a prompt or opening Advanced.
- Add optional external width/height inputs that compute the target aspect ratio.
  Both positive values override manual ratio; 0/0 preserves old workflows. T2I
  uses the closest official ratio, Edit uses exact reduced W:H. Keep 22 saved
  widget fields and four outputs; connected dimensions hide the manual ratio row.

## [1.41.1] - 2026-11-11

- Preserve literal URL, JSON, braces and comment-like text from `T8 Prompt Text`
  by disabling the host's dynamic-prompt expansion. Its single STRING interface
  is unchanged; `{red|blue}` is now literal text rather than a random choice.
- Restore `auto` when an externally linked H3 Image ratio was saved as null and
  is later disconnected. Keep explicit blank literal ratios invalid.
- Bind H3 Image recovery slots to the root workflow UUID so the host's Duplicate
  action cannot make one workflow restore another's result. Same-workflow reload
  retains its owned slot; legacy unowned cache slots are invalidated once.

## [1.41.0] - 2026-11-11

- Add an independent MiniMax H3 Image prompt enhancer for text-to-image and
  ordered 1–16-image editing, with pinned official PE prompts, existing cloud/
  local GGUF/Strata providers, soft word targets, ratio controls, exact visible
  text, one bounded correction and last-success recovery. Include two preview
  workflows and original geometric references; preserve the old 38-node prefix.
- Preserve literal think tags inside complete JSON through cloud and both local
  runtimes. Keep ordinary text reasoning cleanup behavior unchanged.
- Close final HTTP/JSON chat responses on success and failure; reject corrupted
  H3 Image recovery reports with controlled errors and consistent statistics.
  Restore valid named/positional widget data when private state is malformed,
  split Unicode visible-text line breaks before generation, and label unknown
  shared providers as determined at execution time.

## [1.40.2] - 2026-11-10

- Remove H3's legacy 1000-word target ceiling from both the widget and runtime
  validation. Use the frontend's safe integer range to avoid the host's implicit
  2048 maximum. Preserve 0=auto, the existing nonzero minimum and approximate
  length semantics; model/context Token budgets still determine actual output.

## [1.40.1] - 2026-11-10

- Constrain local MOSS Fisher generation and correction to mutually exclusive
  native Caption/Layout JSON, with the requested canvas. Preserve the original
  creative request, node interface, correction budget and strict compiler checks.
- Include the selected output format and validation details in Fisher correction;
  report JSON syntax error locations without echoing draft content.

## [1.40.0] - 2026-11-03

- Apply the tested H3 color and creator execution hints with ordinary `On`.
  The existing experimental choice remains compatible and produces the same
  H3 request. No new node, widget, resource identity or extra style model call.
- Invalidate compiled-style caches once; preserve Off requests, Seedance
  prompts and historical result restoration. Update both helpers' guidance.
- Clarify that eligible surfaces with unspecified colors should receive a
  concrete selected color, while explicit color and reference locks prevail.
  A local 20-case comparison passed all enabled color and creator checks,
  including ten previous cases and ten previously unseen-output cases.
- Evaluate visible palette application and concrete creator methods separately
  from dialogue, character-count and other model errors. A fixed single-seed
  run with the installed 27B completed 200 paired T2VA text scenarios:
  190/200 (95%) confirmed both dimensions, excluding all five failures and
  five uncertain cases. Keep the cohorts separate: known regressions 001–010
  passed 10/10, first unseen-output cases 011–020 passed 10/10, and direct
  production continuation 021–200 passed 170/180. Palette checks confirmed
  197/200; creator-method checks confirmed 193/200. Generic or retained methods
  do not prove distinctive director signatures or improvement over Off.
  [Full results and limitations](docs/visual-styles.md#style-validation) retain
  every non-pass. Rendered video, repeated success per director and actual
  reference-image Ref2VA effects are not established.

## [1.39.0] - 2026-11-02

- Add an explicit `On (H3 experimental)` choice to the existing color and
  creator config modes. It adds execution and source-preservation hints to
  H3's existing request; ordinary On/Off requests and widget order stay intact.
  Seedance treats this choice as ordinary On. No additional style model call.
- Keep experimental color and creator hints independently selectable; preserve
  offscreen speech authorization, native vocal grammar, exact surface scope,
  camera locks and the boundary between visual descriptions and sound sources.
  Record the experimental selection in result recovery metadata.
- Eight paired local GGUF cases completed through the actual H3 pipeline.
  Some vocal-format results improved, but colors and methods still went missing;
  unwanted sounds and camera ambiguity remained. This is an opt-in experiment,
  not stable all-200 style adherence or a demonstrated rendered-video benefit.

## [1.38.4] - 2026-11-02

- Fix quoted source dialogue followed by visual instructions being misread as
  an additional utterance, which could prevent safe single-speaker numbering
  and report visual prose as missing speech.
- Preserve a later unquoted speaker on the same line and colons inside an
  accepted utterance. Add Chinese and English parsing regressions and a default
  pipeline check that preserves dialogue and visual text without a model call.
- Color and creator-style experiments remain under review; this patch does not
  establish stable combined-style adherence or rendered-video improvements.

## [1.38.3] - 2026-11-02

- Fix Strata video sampling and speech-reference input on current ComfyUI:
  recognize the official component object's new encoding-only chroma-subsampling
  field without materializing or re-encoding the source video.
- Share the exact audited component layouts across both readers and the sampler.
  Preserve old layouts, alpha, timestamps and existing audio; continue rejecting
  unknown structures and visual HDR input that has not been converted to sRGB.
- Add regressions for current encoding metadata, offline no-audio handling,
  audio-window fidelity and unsupported layouts; correct the old-host fixture
  to remove both newer encoding fields.

## [1.38.2] - 2026-11-02

- Clarify how enabled color and creator references apply alongside performance
  direction while preserving explicit scene, identity, dialogue and camera locks.
  Keep style application within the existing generation request.
- Add neutral hue and gray-lightness descriptions, retain both existing method
  translations, and clarify permitted editing versus continuous-shot constraints.
  Keep palette values, resource identities and workflow interfaces unchanged.
- Limit language repair to translating the existing result; do not use it to add
  missing style content. Version instruction caches independently of resource
  configurations so normal generation can use the revised rules.
- Add request, cache, scope and compatibility regressions, and document 102 real
  local GGUF calls. Withdraw tested reminder and weight-priority candidates that
  broke hard constraints; combined-style adherence remains unproven.

## [1.38.1] - 2026-10-25

- Expand the existing style browser with local neutral/colored scene comparisons
  for 200 palettes and 400 mapped camera, composition and timing illustrations
  for 200 creator references. Dynamic methods support manual playback/scrubbing;
  static compositions keep playback disabled.
- Keep illustration controls outside node serialization and generation prompts.
  Bind preview metadata to existing resource hashes and allow validated style
  selection when an illustration is unavailable. Stop animation on close,
  selection changes, hidden pages or stale owners, and support narrow windows.
- Preserve node interfaces, style configurations and generation rules. Label
  illustrations as teaching diagrams; actual model outputs remain untested.

## [1.38.0] - 2026-10-25

- Add independent, default-Off color and creator presentation configuration
  inputs to H3 and Seedance 2.0, with local catalog browsing, finite resource
  identities, cache fingerprints and historical recovery metadata.
- Preserve existing workflow fields, outputs, target protocols and correction
  budgets. Color references are not LUTs; creator methods are not screenplay
  generation. Model compliance and rendered benefits remain unverified.
- Include 200 color references and 200 creator records, with explicit limited-source
  labels, three independent workflows and bilingual help. Selecting a creator
  never implicitly selects its colors or changes existing story facts.
- Reject oversized numeric shares and malformed origins with bounded validation
  errors. Clarify English non-addition rules so they do not prohibit existing facts.
- Close stale style browsers when a pending resource request fails after the
  workflow changes; late failures cannot close a newly opened browser.

## [1.37.1] - 2026-10-23

- Fix the old-workflow fingerprint test on Linux: compare frozen Git LF bytes
  after accounting only for CRLF checkout conversion. Retain content/formatting
  drift checks. No node code, schemas or existing workflow files change.

## [1.37.0] - 2026-10-23

- Expose the existing MOSS description-character setting without moving its
  saved position. Append a default-Classic authoring profile; preserve old
  27-field workflows, six outputs, native compiler and cached-result behavior.
- Add independently adapted, opt-in single-image Fisher/Comic guidance and soft
  Unicode-length diagnostics. Automatic Chinese Fisher prefers a useful long
  expansion; explicit short/language/length constraints win. Complete drafts are
  never truncated, and character counts do not guarantee the MOSS token budget.
- Add independent `MOSSAuthoringDirectorT8` and zero-inference
  `MOSSAuthoringPageT8`. Comic plans up to 16 pages and generates paired
  English/Chinese captions with shared geometry. Fisher uses one independent
  unit per reference by default, or one explicitly fused unit; at most ten
  expanded references are accepted. Generation requires shared provider config.
- Add typed, explicitly scoped revisions, exact visible-copy preservation,
  unchanged unselected units, zero-edit/last-good recovery without generation,
  and bounded same-origin, read-only failed-draft inspection. A failed partial
  is not a complete/selectable collection and cannot overwrite last-good state.
- Bound each authoring stage to one optional correction; do not automatically
  resubmit failed network requests. Preserve existing transport, local-model and
  Strata ownership/security boundaries. Only Page's positive output goes to the
  image encoder; collection/source/report outputs remain authoring metadata.
- Add bilingual node help and practical workflow guidance. Geometry and JSON
  validation are not translation-semantic, aesthetic or rendered-image
  acceptance; no real-LLM quality benefit is claimed.

## [1.36.0] - 2026-10-19

- Fix `T8ShowText` previews disappearing after workflow switches or history
  output restoration. Resolve root/subgraph-scoped IDs without mixing results;
  keep the node interface and nonserialized preview unchanged. Copy the raw
  result (including CRLF), fall back when Clipboard API is unavailable/denied,
  and reset rapid-copy feedback safely without overlapping pending requests.
- Add independent `T8H3SpatialMarkerCanvas`: upload a still image, draw/move/resize
  actor and target boxes, edit descriptions/colors/actions, undo/redo, preview
  actual CPU-rendered pixels and apply/save without writing JSON or installing
  the audio plugin. Old node schemas and workflows remain unchanged.
- Bind editor previews to source RGB, preserve connected-field ownership and
  five named saved fields. Preview stays same-origin/local and never queues or
  calls a model. Add two standalone Ref2VA/Hybrid examples and manual-canvas help.

## [1.35.0] - 2026-10-19

- Add default-Off `T8H3VisualMarkerConfig` for Normal H3 Ref2VA / Hybrid extra
  references. Read the existing v1 MarkerPlan without importing or modifying the
  audio plugin; match actual reference pixels and freeze the request image.
- Preserve H3's 38 saved fields, six outputs and old None/Off behavior; other
  model node implementations and existing workflows remain unchanged. No added
  duration cap, automatic splitting, standalone planner or active Relay support.
- Carry structured evidence through existing correction paths, protect only
  user-authored literals (not JSON syntax), and show finite historical metadata
  on recovery. Attachment matching does not authenticate downstream binding,
  semantic identity, marker removal or rendered-video benefit.
- Add independent examples, bilingual help, source lock, producer interoperability,
  owned CPU queue/browser contracts and minimum/current Comfy package gates.
- Add a non-serializing spatial-helper tutorial button with a wiring diagram,
  downloadable companion PNG and both ready-wired Ref2VA / Hybrid JSON examples.
- Keep marker literals separate from main speech counts/order; exclude explicit
  prohibited examples, allow exact missing words in existing corrections, and
  recheck them after speech correction without weakening original literal locks.
- Verification after 20 cross-review rounds: 1097 Python tests (1093 passed,
  four opt-in skips), 95 frontend tests, 13 owned CPU queue scenarios and five
  browser-exported graphs queued successfully. Current/minimum candidate packages
  load 33 nodes without the audio plugin or live-source fallback. Actual LLM
  compliance and rendered-video benefit remain unverified.

## [1.34.0] - 2026-10-18

- Add an independent, default-Off experimental storyboard configuration for H3
  and Seedance. Preserve old workflow inputs, 38 saved widget values, native
  outputs, existing directors and acting; do not integrate with MOSS. No added
  duration cap, automatic splitting or separate planning request.
- Retain the selected method through existing cloud/local/Strata correction and
  recovery paths. Require explicit activation during language repair, prevent
  duplicate speech evidence, and distinguish single-shot from multi-shot locks.
- Add bilingual help, same-input Off/On examples, finite provenance metadata and
  offline A/B planning/blinding with complete pairs, integer counts and shared
  review criteria. Model compliance and rendered benefit remain unverified.
- Verification after 20 cross-review rounds: 1063 Python tests (1061 passed,
  two existing opt-in skips), 93 frontend tests, real Chrome contracts and 11
  isolated CPU Comfy queue cases. Native reload preserves all 38 saved values;
  current and minimum ComfyUI 0.33 candidate packages load all 32 nodes without
  live-source fallback. No paid inference or rendered-video evaluation.

## [1.33.0] - 2026-10-17

- Add independent MOSS Image prompt authoring with pinned official Caption/Layout
  compilation, five existing provider routes, optional image context, exact-copy
  locks, fixed canvas outputs, bounded correction and offline compile-only.
  Original 30 node schemas/workflows remain unchanged. Add typed last-good recovery,
  explicit failed-draft inspection, named widget persistence and bilingual help.
  Cross-review fixes linked-input blank space/labels and reload layout on native
  Comfy, copy-lock edge cases, safe failure retention, Strata hard-error handling
  and pre-load GGUF capacity checks. Existing node modules remain unchanged.
  Accept 8-pixel canvas multiples without rounding, including 1256x1672, across
  generation, Layout compilation, widget persistence and typed recovery. Keep
  pinned upstream sources unchanged and surface downstream canvas alignment.

- Import `batch-2026-10-15-03`: 17 new case selectors and two evidence variants;
  exclude one explicitly closed duplicate video. Inventory now contains 652
  source cases, 305 case selectors, two community Skills and 654 T8 previews.
- Update dynamic-preview channel `2026.10.16.1` with 16 verified shards while
  keeping the bundled offline GIF baseline and existing workflow IDs unchanged.
- Verification: 1030 Python tests (1028 passed, two existing opt-in skips),
  92 frontend tests, actual Chrome contracts, current/minimum ComfyUI 0.33
  isolated 31-node loading, and secret/package checks. All 17 published preview
  assets match local SHA-256 hashes; the Registry package keeps eight official
  GIFs and excludes all T8 GIFs.

## [1.32.1] - 2026-10-15

- Import completion addendum `batch-2026-10-15-02` without double-counting its
  original increment: 15 new case selectors and five evidence variants, totaling
  633 source cases, 288 case selectors, two community Skills and 635 previews.
  Refresh historical timestamp-correction provenance without changing old
  selector names or creative rules; distribute dynamic assets `2026.10.15.1`.
- Keep the 377-GIF offline baseline unchanged and distribute all 635 T8 previews
  through 16 independently verified dynamic shards rather than the Registry ZIP.
- Verification: 972 Python tests (970 passed, two opt-in skips), 73 frontend
  tests, Chrome contracts, 30-node isolated package loading and an offline
  production-manager installation of all 635 previews; no paid model calls.

## [1.32.0] - 2026-10-14

### Added

- Add the default-Off T8 Speech Reference helper: reuse reviewed text,
  SRT/VTT/JSON offline, or transcribe AUDIO/file VIDEO through an existing
  Strata CPU-guarded ASR service. Automatic transcription requires an updated
  Strata service advertising the atomic CPU guard; this plugin never changes
  its devices, downloads models or controls its lifecycle.
- Append an optional lazy speech-reference socket to H3 and Seedance. Keep
  semantic reference distinct from explicitly role-mapped, exact-word dialogue;
  preserve API/GGUF/visual-Strata defaults, old widget arrays and workflows.
- Add bounded active-output checking, at most one extra speech correction,
  finite diagnostics and original-result recovery without re-transcription.
  Include bilingual help, two independent workflows and measured acceptance
  reports distinguishing real inference, historical replay and test doubles.

### Fixed

- Preserve partial/review flags, subtitle cue IDs, selected-source behavior,
  source clocks and manual offsets. Reject ambiguous/malformed subtitles and
  bound structured input and decompressed read-only probe bodies.
- Correct vocal occurrence/authorization, descriptive-language separation,
  Relay dialogue placement and cancellation propagation. Restore helper values
  by validated names with positional fallback; keep UI actions nonserializable.
- Verification: 971 Python tests (969 passed, two opt-in skips), 73 frontend
  tests, Chrome contracts and isolated 30-node candidate loading on current
  and minimum-supported ComfyUI sources. No rendered-media quality claim.

## [1.31.1] - 2026-10-13

### Fixed

- Keep case-insensitive HTTPS Strata URLs on TLS and reject explicit port zero.
  Reject malformed settings, oversized numeric values and malformed upstream
  response/capability containers with safe, classified errors.
- Cache Strata clients only after acquiring their service lock; preserve
  cancellation, bounded deadlines and the no-blind-POST-retry policy.
- Distinguish a connected but unloaded Strata service from a failed connection
  in the read-only probe. Show manual loading and unavailable vision accurately.
- Resolve shared Strata configuration through Reroute nodes and refresh distant
  consumers after connection changes without altering saved widget order/values.
- Reject known invalid/oversized image tensors before CPU float conversion.
- Keep the lyric writer's Preserve mode entirely deterministic under Strata:
  return the original lyrics and report without requiring service metadata.

## [1.31.0] - 2026-10-13

- Add an opt-in existing Strata protocol-1 service bridge across video, image,
  music and creative text nodes, with independent settings/credentials,
  bounded image/video input and cancellation, read-only status, no POST retry
  and no service lifecycle control. Keep old API/GGUF defaults and workflows.
- Append advanced shared config fields with synchronous named reload for old
  16/new 27-value layouts. Preserve source roles, actual video PTS/trim/list
  clocks and endpoint samples; disclose sampling gaps and no audio analysis.
- Retain minimum ComfyUI 0.33 file/component video layouts and pin the frozen
  provider baseline in both CI workflows instead of comparing against HEAD.

## [1.30.0] - 2026-10-06

### Added

- Append Hybrid to the existing H3 task choices: first and/or last keyframe plus
  additional visual references, with ordered roles and the six-field reference
  format. Preserve the five existing choices/default, 38 saved widget fields,
  sockets, output types, execution signature and historical examples.
- Extend existing quality inspection, bounded repair, language correction,
  Prompt Relay and cached-result provenance to Hybrid without adding planning
  requests. Preflight unusable media before replacing a paid checkpoint.
- Add three standalone Hybrid examples, bilingual guidance and regression
  coverage for cloud/local transport, frozen legacy messages and real frontend
  configure/serialize hooks. Real API A/B evidence is evaluated separately from
  structural contracts; no rendered H3 or real GGUF inference claim is made.
- Verification: 788 Python tests (786 passed, two skipped), 54 frontend tests,
  Chrome contracts and isolated 29-node candidate loading passed. All 24 real
  A/B initial requests returned complete Chinese text without correction or
  retry; captured replay and semantic limitations are documented in
  `docs/H3_HYBRID_ACCEPTANCE_2026-10-06.md`. Fetch the frozen 1.29.2 baseline in
  both shallow-checkout CI workflows; preserve evidence bytes through Git.

## [1.29.2] - 2026-10-05

### Fixed

- Remove the historical 2–15-second per-reference and 15-second combined video
  duration guards from H3 Ref2VA and Seedance 2.0 enhancement, for cloud and
  local GGUF paths. Preserve valid positive duration metadata, trim safety,
  reference counts, file-format/upload limits and workflow contracts. Update
  bilingual help to distinguish enhancer behavior from downstream service limits.
- Verification: 769 Python tests (767 passed, two skipped), 51 frontend tests,
  Chrome contracts and repository/secret gates passed. Duration regressions use
  real 32-second CPU video decoding and fake provider responses, not live inference.

## [1.29.1] - 2026-10-04

### Fixed

- Preserve the original bytes of hashed API evidence in Git instead of applying
  LF conversion. The 1.29.0 Git blobs reproduced four evidence-hash failures
  despite passing Windows working-tree tests. Keep observations, recorded hashes
  and runtime code unchanged; add actual Git index/checkout round-trip coverage
  with both `core.autocrlf` settings. No node or workflow contract change.

## [1.29.0] - 2026-10-04

### Added

- Optional `土豆-情绪演绎（声画协同）` appended to performance director modes;
  keep all four prior values, default, schema, ports, serializers and outputs.
  Coordinate emotion quality/intensity, carryover and per-line voice/body cues
  inside existing H3, Seedance, Relay and compact storyboard contracts.
- Preserve the opt-in method during bounded language/quality repairs and retain
  atomic strategy provenance in recovery without regenerating stored results.
  Independently worded source adaptation and bilingual node help; no automatic
  LoRA triggers, reference deletion or added planning/scoring provider calls.
- Frozen-release compatibility tests and opt-in 48-result real API observation
  runner. Local transport tests and text evaluation do not establish video gains.

### Verification

- Record the initial 48-slot A/B and separate 8/4-result native/quality
  follow-ups, including failures; no universal superiority or rendered gain
  claimed. See `docs/EMOTION_API_ACCEPTANCE.md`; follow-up vocal-format evidence
  is tracked separately from those historical observations.
- Fetch the frozen 1.28.2 compatibility baseline in both CI workflows; regression
  checks prevent a release-only missing-baseline failure.

### Fixed

- Automatically normalize H3 fullwidth speaker IDs, safely bound missing IDs
  and explicit vocal-language aliases on local/API output paths, including
  Quality Off and Relay native prompts. No extra provider call, dialogue change,
  guessed multi-speaker ownership or Seedance protocol change. Preserve existing
  IDs, literal text, metadata and Relay execution/timing/weights; cache the final
  normalized result for no-rebill restoration.

## [1.28.2] - 2026-10-01

### Fixed

- Fix a live-reproduced Edit-aware transparency false rejection for normal
  Chinese wording such as `透明背景RGBA图像`; keep opaque/negated backgrounds
  rejected. Classic's frozen output validator remains unchanged.
- When neither answer passes validation but a JSON description is parseable,
  return that description instead of a raw JSON envelope on either profile.
  Keep the draft flagged and do not invent a model canvas or source-follow
  decision. For Edit-aware, an explicit UI/brief ratio remains usable.
- Measure the actual draft length even on unchecked fallback outputs, so a
  failed correction cannot incorrectly report an over-limit draft as in-limit.
- Restate JSON escaping, canonical source tags, canvas/lettering separation and
  combined constraints in Edit-aware's single correction. No third generation,
  provider transport changes, new sockets, widget shifts or output-index changes.

### Verification

- Real API A/B runner uses actual production node/upload/chat/recovery paths,
  stores no credentials or signed URLs, preserves failed observations and
  resumes only completed arms with identical runtime contracts and inputs.
  See `docs/QWEN_EDIT_LIVE_AB.md` for results and unverified boundaries.

## [1.28.1] - 2026-10-01

### Fixed

- Fetch the pinned 1.27.1 Qwen compatibility baseline in both CI workflows.
  The 1.28.0 release gate fetched it correctly, but the separate minimum/latest
  ComfyUI matrix did not; its logs confirmed `git show` failed before the three
  frozen comparisons could run. Add a regression checking both workflow fetch
  commands. No runtime contract, widgets, outputs or provider behavior changed.

## [1.28.0] - 2026-10-01

### Added

- Add optional advanced T8 Edit-aware rules to Qwen Image 2.1; Classic remains
  the default and text-to-image retains the original frozen contract. Clarify
  requested edits, preserve untargeted content by reference, distinguish prose
  language from lettering, and map up to ten sources/batch members numerically.
- Resolve a canvas follow decision using original image dimensions without
  nearest-preset conversion or silent cropping. Keep the four output ports;
  opt-in request/report v2 records decisions and original dimensions. UI status
  shows structural checks only and becomes stale on widget/socket changes.
- Append a versioned 23rd serialized profile field after the frozen 22-field
  prefix. Keep old layouts, bundled examples and recovery strings compatible;
  users opt in through advanced settings. Document independent provenance and the
  separate dedicated PE project, without a new PE loader or dependency.

### Fixed

- Unify format/length handling into at most one logical repair on cloud/local
  routes. Invalid length repairs no longer cause an unreported third generation;
  preserve the best complete valid first draft when repair fails, with warnings.
- Do not expose unclosed thinking blocks as edit prompts, or private provider
  repair errors in report JSON. Parse strict JSON safely with escaped lettering.
- Remove a second deferred Qwen value restore that could overwrite a user's
  selection immediately after workflow loading. Deferred work now updates UI
  only; status/actions never serialize or cumulatively enlarge the node.

### Verification scope

- Frozen 1.27.1 schema/input/output and Classic-contract comparisons, provider
  routing/recovery tests and actual-extension local Chrome save/reload tests.
  These do not claim live API A/B, RunningHub production or rendered-image
  artistic-quality acceptance for the new rules.

## [1.27.1] - 2026-10-01

### Fixed

- Restore H3, Seedance and Music widget values synchronously on workflow load,
  before a missing-model scan can inspect a transiently misplaced GGUF value
  (#20). Keep deferred UI refreshes and legacy template/upload exclusions.
- Migrate the Qwen Image Desktop layout with an extra API-key slot between
  Base URL and seed, including corrupted native named widget metadata (#21).
  Save consistent positional and named widget values across the four custom
  serializers; exclude Qwen action/key slots from its canonical 22 fields.
- Add pre-animation-frame regression checks and a sanitized reproduction of
  the reporter's exported workflow. Preserve backend schemas, output indices,
  widget field order and existing examples; no provider or model changes.

## [1.27.0] - 2026-09-30

### Added

- Add independent **Jojocodex-Wushu combat** to the existing H3 and Seedance
  directional selector. Adapt body drive, support, response, graded feedback
  and unfinished-action continuity without importing source formats, fixed
  shots, forced injuries/winners, LoRA triggers or sampling defaults.
- Preserve native modes, providers, language, media roles, first/last anchors,
  camera/acting constraints, original timing and Relay semantics. Keep old
  choices/messages/resources/workflows frozen and all widget/socket positions.
- Retain the selection through existing local/cloud budgeting, bounded repairs
  and recovery metadata. Add pinned provenance/rights notice, 20-round review
  summary, two blank-key Check-only examples and compatibility/browser/package
  regressions. These checks are not live LLM or rendered-video acceptance.

## [1.26.1] - 2026-09-30

### Fixed

- Split a long Combat Camera prompt literal into readable adjacent source
  literals after Registry 1.26.0 flagged its semicolon density as
  `python_minified_code`. Preserve the exact runtime instruction and all node,
  API, widget and workflow behavior; add exact-text and release-gate regressions.
- Guard shipped Python lines against the observed five-semicolon scan pattern,
  including prose literals. This conservative local gate is not a substitute
  for the Registry's full security scan or an assertion of Active status.

## [1.26.0] - 2026-09-30

### Added

- Add optional Combat Camera Config to H3 and Seedance 2.0, with conditional
  action-path guidance, continuity and impact settings. Preserve native formats,
  all existing widget/socket positions and exact unconnected/Off messages.
- Retain camera settings through local/cloud budgeting, language/Relay/quality
  corrections and recovery provenance; add two blank-key standalone examples.
  Engineering regressions do not claim live LLM or rendered-video quality.

### Fixed

- Real Combat Camera A/B exposed fullwidth cut commas in both H3 arms. Normalize
  only located shot-timecode punctuation in complete native outputs, preserving
  timestamps, speech and visible literals without another model request.
- Tighten active camera guidance around clothing versus added equipment,
  eye-owned POV with visible hands, and explicit duration retention. Semantic
  compliance still depends on the model; text A/B is not rendered-video proof.

## [1.25.0] - 2026-09-28

### Added

- Add the opt-in Zhenzhen POV directing Skill to the existing H3 and Seedance
  enhancers, including conditional dialogue authorization, native-format repair
  protection, recovery provenance, bilingual help and two standalone examples.
  Adapt methods from the user-supplied v1.5.9 snapshot without its private
  identity assets, production workflow, fixed batches or LoRA triggers.
- Preserve all existing Skill behavior, widget order, defaults and workflows;
  separate authoring capabilities from the screenwriting source family.

## [1.24.6] - 2026-09-27

### Fixed

- Discover and load GGUF main models and mmproj projectors exposed through
  relative file symlinks whose entry or backing blob is an extensionless UUID;
  validate suffixless entries by GGUF magic and continue to ignore unrelated
  blobs, directories, and broken links.

## [1.24.5] - 2026-09-23

### Added

- Import the September 22 handoff's 13 new T8 case selectors and seven
  evidence variants for both H3 and Seedance 2.0, bringing the catalog to 613
  source cases and 275 non-official choices without changing workflow fields.
- Publish dynamic preview channel `2026.09.22.1` with all 615 T8 case and
  community-Skill previews in 16 SHA-256-pinned external shards; the Registry
  package continues to exclude these dynamic GIF assets.

## [1.24.4] - 2026-09-22

### Fixed

- Wait for the frontend harness's explicit pass/fail state through Chromium
  DevTools instead of accepting an early headless DOM snapshot. This keeps the
  Linux CI browser gate deterministic while retaining screenshot coverage.

## [1.24.3] - 2026-09-22

### Fixed

- Keep real Qwen workflow JSON validation in the Python repository gate so
  Linux headless Chromium cannot capture the browser harness mid-fetch under
  virtual time; retain browser coverage of widget migration and reloading.

## [1.24.2] - 2026-09-22

### Fixed

- Restore Qwen Image 2.1 workflow widgets by name across legacy API-key slots,
  linked prompts, seed controls, recovery fields, and host-added button values;
  ship both example workflows in the stable 22-value order.
- Defer validation of unresolved upstream STRING prompts until execution in
  Qwen Image 2.1 and both independent music-planning nodes, while still
  rejecting an actual empty prompt before a provider request.
- Clarify that local GGUF mode needs no API Key, migrate the misleading old
  example title, and record widget compatibility checks for future nodes.

## [1.24.1] - 2026-09-21

### Added

- Import 20 new T8 case selectors from the September 21 handoff for both H3
  and Seedance 2.0, bringing the case catalog to 593 source cases and 262
  non-official selectors without changing existing workflow contracts.
- Update the verified dynamic preview channel to 595 T8 GIFs while retaining
  the 377-GIF bundled offline baseline and eight official GIFs.

## [1.24.0] - 2026-09-21

### Added

- Add H3-style Qwen Image 2.1 node actions for provider capability checks,
  redacted diagnostics, direct execution, local GGUF setup, and usage help.
- Add provider-aware API Key signup links for ZhenZhen Affordable AI Shop and
  AI Workshop; hide signup in local and OpenAI-compatible modes without changing
  existing workflow inputs or outputs.

## [1.23.7] - 2026-09-20

### Fixed

- Accept a Qwen Image cloud response when a proxy closes the stream after a
  complete, schema-valid JSON body but before the final SSE marker, without
  blindly resubmitting a potentially billed request.
- Add an in-memory recovery button to Qwen Image 2.1 and keep incomplete
  checkpoints non-recoverable so truncated prompts are never emitted.

## [1.23.6] - 2026-09-20

### Fixed

- Defer Qwen Image 2.1 reference-image validation until linked upstream IMAGE
  sockets have produced their tensors, while retaining strict 1–10 image checks
  during execution and compatibility with legacy flat socket names.

## [1.23.4] - 2026-09-20

### Fixed

- Preserve Qwen Image 2.1 reference images when older or migrated ComfyUI
  workflows deliver Autogrow sockets as flat keyword inputs.

## [1.23.3] - 2026-09-20

### Fixed

- Correct the registration and native-workflow compatibility assertions for
  the expanded music-planner node list.

## [1.23.2] - 2026-09-20

### Fixed

- Update node locale/docs and compatibility assertions for the two public music
  planning nodes so the full ComfyUI test matrix recognizes their registration.

## [1.23.1] - 2026-09-20

### Fixed

- Complete the Registry release metadata for the lyric and arrangement planning
  nodes introduced in 1.23.0; no node contract or default provider changes.

## [1.23.0] - 2026-09-20

### Added

- Added independent T8 Lyric Writer and Arrangement Planner nodes with
  versioned, credential-checked text plan contracts.
- Added optional lyric and arrangement plan inputs to Music 3 and YuE2 while
  preserving disconnected legacy workflows, provider choices and defaults.
- Added bilingual documentation and focused contract tests.

## [1.22.0] - 2026-09-20

### Added

- Added the independent `Qwen Image 2.1 Prompt Enhancer` for text-to-image and
  one-to-ten-image editing. It bundles a hash-verified Image Prompt Rewriting
  Expert Skill, returns English prompt prose plus a separate aspect ratio, and
  supports bounded length, transparent RGBA, shared cloud/OpenAI/local GGUF
  providers, bilingual node help and two native example workflows.
- The default ZhenZhen route uses `qwen/qwen3.8-flash-next` and an 8192-token
  completion budget (including reasoning) unless shared provider settings
  explicitly supply `max_tokens` or `max_completion_tokens`.

### Validation and limitations

- Qwen Image contract, provider capability and repository maintenance suites
  pass 21 targeted tests. The authorized default ZhenZhen route was also tested
  live with 0/1/3/10 distinct image parts, fixed and automatic ratios,
  transparent RGBA, and one bounded correction; image counts and strict JSON
  contracts matched. AI Workshop, OpenAI-compatible and local GGUF paths remain
  environment-dependent and are not represented as live provider quality claims.

## [1.21.2] - 2026-09-19

### Fixed

- Raise the bounded Chrome DOM-capture timeout and virtual-time budget for
  asynchronous frontend contracts, preventing slower CI runners from ending
  at the initial `RUNNING` marker before module imports complete.

## [1.21.1] - 2026-09-19

### Fixed

- Make frozen-baseline compatibility tests resolve the source checkout in CI
  after the node is copied into ComfyUI, and fetch the published 1.20.0
  baseline for the Registry verification job.
- Give asynchronous browser contracts a larger bounded virtual-time window on
  slower Python 3.12 runners, without changing the frontend contract.

## [1.21.0] - 2026-09-19

### Added

- Added two opt-in independent drama Skills to the existing H3 and Seedance
  2.0 selectors: `drama_scene` (relationships and subtext) and
  `situational_drama` (situation, setup and consequence). Existing Skills,
  Off/default behavior, node IDs, sockets, outputs and workflow field order
  remain compatible.
- Added four standalone bilingual H3/Seedance example workflows and pinned
  source/license notices for the independently bounded T8 adaptations.

### Fixed

- New drama-only authoring and quality-correction guards preserve locked or
  supplied dialogue, restrict newly authored lines to explicit user scope,
  keep native H3/Seedance speech grammar, and use a closed sound whitelist.
- New correction acceptance protection prevents restoring one missing source
  line from deleting or rewriting another authorized generated line.
- Recovery provenance, cache signatures, frontend guidance and release checks
  recognize both new Skills without changing legacy requests.

### Validation and limitations

- 618 Python tests: 616 passed and 2 optional downstream Relay parser tests
  skipped; 38 frontend tests and real-browser contracts passed. A CPU-isolated
  candidate Registry archive loaded all 25 nodes, retained 8 official GIFs and
  included no T8 GIFs, GGUF files or roadmap state.
- Serial API acceptance used the catalog-confirmed `zhenzhen/gm-3.8-flash`
  model: 68 slots, 62 usable drafts and 6 recorded failures. Results are
  exploratory text evidence, not a universal quality win rate or rendered
  video acceptance; model compliance limits remain documented.

## [1.20.0] - 2026-09-18

### Added

- Opt-in `Ning · Drama & Action / 宁版-文武双全` as a fourth independent
  directional Skill in the existing H3 and Seedance 2.0 enhancers. Independently
  adapted methods guide information reception, readable force/distance and
  motivated camera attention while keeping each platform's native grammar.
- Bilingual guidance, source attribution and a parallel cloud example workflow.
  The new example explicitly selects the existing Repair mode; choosing Ning
  alone does not change quality, performance or causal settings. Off remains default.
- User-requested author prefixes: Fisher-Continuous combat, 土豆-High-density
  combat and 兔子-Cinematic gunfight. IDs and directing resources are unchanged;
  both enhancers accept historical unprefixed labels and save the original IDs.

### Fixed

- Blinded review tooling keeps two distinct candidate IDs when Off/On produce
  identical text and rejects mismatched baseline settings or source facts.
- Shallow CI fetches both frozen compatibility baselines for regression checks;
  recovery provenance and Registry package checks recognize the new Skill.

### Validation and limitations

- 598 CPU tests: 596 passed, 2 optional downstream Relay parser tests skipped;
  36 frontend tests and real-browser contract/performance gates passed. Published
  Off/legacy Skill requests, resources, outputs and widget layouts remain unchanged.
- 52 real API results and 54 HTTP calls include exploratory revisions and
  corrections. In the final same-configuration 32-draft comparison, Ning had
  13/16 explicit text passes and 3 failures; Off had 8 passes, 7 failures and one
  prop/scenery boundary. These small, repeated samples are not a universal win rate.
- Narrow gains appeared in action direction and executable spatial detail.
  Added ambient sound, omitted waits/duration and ordinary English in Chinese
  descriptions remain model-compliance limits despite complete inputs. A clean
  format check does not guarantee semantics or rendered-video quality.
- Ning's local GGUF route has transport-double regression coverage, not real
  local inference or video-quality acceptance. No model or credential is bundled.

## [1.19.0] - 2026-09-17

- Optional, append-only H3/Seedance quality checks and at most one logical quality/language correction; precise protocol edits preserve protected original text. Failed/rejected corrections retain a complete draft and final recovery output.
- H3 mode-aware schema, alignment, timeline, descriptive-language, exact vocal/visible-text, reference and audio-layer checking. Inspector stays read-only; unknown semantics/physics/video quality remain unverified.
- Opt-in causal action/state inheritance within the original request, keeping H3/Seedance grammars separate. Fixed-size bilingual status guidance and two checked example workflows; old widget positions and Off requests preserved.
- Relay's format and quality/language budgets are distinct; cleanup failure is reported separately without discarding a successful draft. Real API acceptance is exploratory, not a rendered-quality guarantee.

### Validation and limitations

- 40 real first generations and 7 corrections returned successful chat responses;
  12 real PNG uploads exercised first/last-frame input. Saved-draft correction
  rechecks resolved the six measurable problem drafts without hiding prior failures.
- 588 CPU tests: 586 passed, 2 optional downstream Relay parser tests skipped;
  34 frontend tests and real-browser contracts passed. Existing workflow layouts,
  outputs and Off request paths have compatibility regression coverage.
- Twelve sealed, deidentified creative reviews did not establish a stable causal
  improvement. Causal remains opt-in and experimental; Original remains default.
  Source/ownership semantics, physical feasibility and rendered quality still need
  review. A clean protocol check is not a creative-quality guarantee.

## [1.18.0] - 2026-09-17

### Added

- Three independently adapted, opt-in T8 directional creation Skills in both
  existing H3 and Seedance 2.0 enhancers: continuous combat, high-density
  exchanges and fictional cinematic gunfight direction. Platform-native
  formatting, provider channels, media roles and existing outputs remain.
- Bilingual selector guidance and three parallel H3/Seedance example workflows.
  Append-only optional storage preserves historical widget layouts; Off is default.
- Recovery provenance identifies the original Skill instead of implying that
  restoring a saved draft regenerates it with the currently selected Skill.

### Fixed

- H3 Inspector now distinguishes native base/reference field layouts and target
  cut timing from retention metadata and quoted dialogue/visible text. It checks
  speaker IDs and English vocal-language tags without rewriting the prompt.
- Directional resource/count/ID validation happens before media/paid requests
  or overwriting the previous recoverable result. Known IDs require strings.
- Fixed-height directional help reserves its full footprint in modern DOM
  widgets; switching Skills does not accumulate extra widgets or node height.
- Fetch the exact frozen compatibility baseline in shallow CI checkouts, without
  requiring the full GIF history or skipping legacy-request comparisons.

### Validation scope

- API text evidence is the creative acceptance basis. Local 9B verifies wiring,
  parameter forwarding and unloading, not the standard for creative quality.
  Execution/structure checks do not establish downstream rendered-video quality.

### Known limitations

- Real API samples can still localize H3 speaker/cut-header punctuation or omit
  an explicitly requested wait interval. Check native protocol, exact dialogue,
  ownership and ending; successful generation or a total score is not acceptance.
  Directional Skills remain opt-in and Off preserves the original behavior.

## [1.17.2] - 2026-09-14

### Changed

- Import `batch-2026-09-13-01`: 19 evidence variants for 15 existing
  templates. The library now contains 573 source cases, 240 stable case
  selectors and 333 evidence variants, plus two community Skills (242
  non-official choices).
- Update dynamic previews to channel `2026.09.13.1`, covering all 575 T8 GIFs
  in 16 release shards. Keep the frozen 377-GIF local baseline and eight
  official previews; no new GIFs enter the node repository or Registry ZIP.
- Preserve template IDs, labels, prompt contracts and existing workflows while
  refreshing bilingual inventory documentation and exact-count regressions.

## [1.17.1] - 2026-09-13

### Fixed

- Prompt Relay language checks now parse JSON escapes and validate global,
  per-event and native fields independently, so one long field cannot hide an
  English section when Chinese output was selected.
- Relay applies at most one structural and one language correction in either
  order, revalidates after each correction and fails closed if either bounded
  correction still leaves an invalid result.
- The in-node Relay guide now serves both workflow downloads from the plugin's
  actual ComfyUI static directory instead of linking to repository-root paths
  that returned HTTP 404.

## [1.17.0] - 2026-09-13

### Added

- Opt-in Prompt Relay authoring in the existing H3 enhancer: global prompt,
  per-event prompts, decimal-seconds ranges, aligned frame count and a static
  report. Normal mode, original output slot zero and prior widget positions remain.
- Deterministic 24 FPS timing, five-frame event minimum, up to 32 events,
  explicit timing or weighted allocation, and ending-state alignment padding.
- Existing cloud/local media and provider settings remain shared. One bounded
  Relay format correction and full six-output recovery are supported; recovery
  never resubmits a paid request.
- Bilingual wiring guide, a text-only cloud tutorial and an optional downstream
  Relay Plan adapter. No video generation, sampler changes or cache deletion.

### Validation

- Seedance cloud smoke covers specified and automatic timelines, exact result
  recovery and multi-image reference input. Parser checks use the actual local
  execution project's pure timeline functions without importing GPU components.
- Native schema, historical workflow prefixes, frontend controls and repository
  safety gates are covered by regression tests. This is text/format validation,
  not rendered-video or local-model quality certification.

## [1.16.2] - 2026-09-12

### Changed

- Import `batch-2026-09-12-01`: 19 evidence variants for 17 existing templates.
  The library now contains 554 source cases, 240 stable case selectors and
  314 evidence variants, plus two community Skills (242 non-official choices).
- Update dynamic previews to channel `2026.09.12.1`, covering all 556 T8 GIFs
  in 16 release shards. Retain the frozen local GIF baseline and eight official
  previews; no new GIFs enter the node repository or Registry package.
- Preserve template IDs, names, prompt contracts and existing workflows; update
  bilingual inventory documentation and exact-count regression checks.

## [1.16.1] - 2026-09-11

### Fixed

- Return valid YuE2 style, lyrics and request JSON when ABC composition or validation
  fails. Omit rejected scores, show an explicit partial-success warning and retain
  recovery without another LLM call; user cancellation still stops execution.
- Normalize generated voice display labels and section comments without changing
  notes or rhythm. Restore blank ABC-source fields in older workflows without
  changing explicit downstream-planning choices.
- Document real local 9B ABC format/timing failures in full and melody tests, and
  recommend an API or trying a larger model without promising valid scores. Show
  the warning in the node and bilingual guides; keep node outputs and layout stable.

## [1.16.0] - 2026-09-11

### Added

- Compose YuE2 full/melody ABC through the selected cloud or local LLM when no
  existing score is supplied. Retain explicit downstream-only planning as an option.
- Include recorded full/melody cloud acceptance evidence and regression fixtures;
  keep score validation separate from audio quality claims.

### Fixed

- Populate YuE2 ABC output for full/melody with no supplied score by composing through
  the selected cloud/local LLM. Validate native voices, measure timing, mode and section
  coverage, with at most one repair; include the same ABC in the native request JSON.
- Preserve original lyrics and existing ABC, keep off score-free, and retain the former
  downstream YuE2 planner as an explicit option. Explain T8 score provenance and added
  request costs in bilingual help; keep existing widget positions and node outputs.

## [1.15.2] - 2026-09-11

### Fixed

- Keep the unmodified upstream YuE2 audio-runtime tutorial on GitHub, outside the
  Registry package. Registry 1.15.1 flagged its Markdown environment/file-reading
  examples; the text-only node never executes them. Retain all prompt/ABC rules,
  licensing and hash verification, allowing only this documented tutorial omission.
- Extend package checks to catch the observed scanner patterns in documentation
  as well as Python, and test creation from a Registry-trimmed source snapshot.

## [1.15.1] - 2026-09-11

### Fixed

- Bound headless Chrome DOM/screenshot capture before the outer process deadline.
  The 1.15.0 release runner twice timed out despite the same commit passing both
  compatibility jobs. Keep all browser assertions and require explicit PASS;
  do not treat a timed-out or unfinished test as a successful release.

## [1.15.0] - 2026-09-11

### Added

- Add the independent YuE2 music prompt and lyrics creator with existing cloud,
  OpenAI-compatible and local GGUF providers. Output native `style`, `lyrics`,
  optional ABC, request JSON and a creation report without generating audio.
- Support original lyrics, exact preservation/restyling, selected-section edits,
  instrumental briefs and optional text review. Keep lyric/style languages separate.
- Pin the official YuE2 Skill contract and attributed Apache-2.0 ABC helper;
  explicitly remove chord symbols while checking both melodic voices.
- Include four standalone workflows, bilingual help, collapsed advanced controls,
  saved provider settings and recovery of the last complete five-output result.

### Fixed

- Opt YuE2 into explicit local JSON schemas and completion-limit checks, including
  the Registry's Python runtime. Existing nodes retain their prior default behavior.

## [1.14.6] - 2026-09-10

### Changed

- Import `batch-2026-09-09-01` as 20 evidence variants for 15 existing case
  selectors. The non-official library now contains 535 source cases, 240 case
  selectors, 295 evidence variants, and two standalone community Skills (242
  selectors total), without adding duplicate dropdown choices or changing an
  existing selector's identity or semantics.
- Prepare the human-only dynamic-preview inventory for all 537 T8 previews
  while keeping the main repository's frozen 377-GIF offline baseline unchanged.

## [1.14.5] - 2026-09-08

### Changed

- Import `batch-2026-09-08-01` as three new stable selectors and 17 evidence
  variants. The non-official library now contains 515 source cases, 240 case
  selectors, 275 evidence variants, and two standalone community Skills (242
  selectors total), without removing, renaming, or semantically changing an
  existing selector.
- Prepare the human-only dynamic-preview inventory for all 517 T8 previews
  while keeping the main repository's frozen 377-GIF offline baseline unchanged.

## [1.14.4] - 2026-09-06

### Fixed

- Convert connected inline videos to ordered, timestamped JPEG `image_url`
  samples for generic OpenAI-compatible H3 and Seedance 2.0 requests, avoiding
  `HTTP 400 unsupported content[].type` from image-only llama.cpp/Qwen vision
  endpoints. Explicit HTTP(S) video URLs remain an opt-in `video_url` path for
  providers that advertise that capability.
- Stop before any provider request when a connected video cannot be sampled,
  rather than silently retrying the same known-incompatible inline `video_url`
  representation. H3 and Seedance 2.0 now share regression coverage for the
  sampled path and the configured sampling rate.

## [1.14.3] - 2026-09-06

### Changed

- Import `batch-2026-09-04-01` as three new stable selectors and 17 evidence
  variants. The non-official library now contains 495 source cases, 237 case
  selectors, 258 evidence variants, and two standalone community Skills (239
  selectors total), without removing, renaming, or semantically changing an
  existing selector.
- Prepare the human-only dynamic-preview inventory for all 497 T8 previews
  while keeping the main repository's frozen 377-GIF offline baseline unchanged.

## [1.14.2] - 2026-09-04

### Fixed

- Preserve every explicitly connected local-GGUF reference image/video before
  reserving the configured output ceiling, so default 32K-context Ref2VA runs
  no longer reject two images as a one-image limit. The effective per-run
  generation ceiling now contracts only when necessary, while genuinely
  insufficient contexts report the estimated requirement and corrective
  options.

## [1.14.1] - 2026-09-03

### Changed

- Import `batch-2026-09-03-01` as six new stable selectors and 14 evidence
  variants. The non-official library now contains 475 source cases, 234 case
  selectors, 241 evidence variants, and two standalone community Skills (236
  selectors total), without removing, renaming, or semantically changing an
  existing selector.
- Prepare the human-only dynamic-preview inventory for all 477 T8 previews
  while keeping the main repository's frozen 377-GIF offline baseline unchanged.

## [1.14.0] - 2026-09-03

### Changed

- Raise the local GGUF per-generation default from 4096 to 16384 tokens and
  expand the user-configurable ceiling from 8192 to 61440 for H3, Seedance
  2.0, Music 3, and the shared provider node. Thinking and final output share
  this budget; the existing context/input safety validation remains enforced.
- Update bundled workflows and frontend defaults to 16384 without rewriting
  the values serialized in users' existing workflows.

## [1.13.1] - 2026-09-02

### Changed

- Import `batch-2026-09-02-01` as seven new stable selectors and 13 evidence
  variants. The non-official library now contains 455 source cases, 228 case
  selectors, 227 evidence variants, and two standalone community Skills (230
  selectors total), without removing, renaming, or semantically changing an
  existing selector.
- Prepare the human-only dynamic-preview inventory for all 457 T8 previews
  while keeping the main repository's frozen 377-GIF offline baseline unchanged.

### Fixed

- Fully collapse T8 and official template detail DOM widgets when a user
  switches a selected template back to `None`: clear ComfyUI's cached and
  assigned heights, release removed GIF callbacks, and prevent stale deferred
  resize requests from extending MiniMax H3 or Seedance 2.0 nodes.
- Cap long template detail cards at a scrollable 620-pixel viewport so unusually
  verbose templates cannot create runaway node heights.

### Verified

- Validate the immutable delivery manifest, every declared file size and
  SHA-256, inventory closure, adapter readiness, source-batch identities, and
  the absence of selector removals, renames, or Creative DNA drift.
- Add a real-browser regression that performs 12 consecutive
  `template -> None` cycles and checks one stable expanded height, exact return
  to the original collapsed height, cleared DOM content, and no cached height.

## [1.13.0] - 2026-09-02

### Added

- Add an opt-in `极致（深度表演重构）` Performance Director mode for H3,
  Seedance 2.0, and Storyboard planning. Existing `AUTO / 强化 / 关闭`
  values and behavior remain unchanged for saved workflows.
- Treat already enhanced prompts as editable drafts in Extreme mode and require
  material improvements to acting causality, timing, or observable performance
  instead of adjective-only or synonym-only edits, while preserving exact
  dialogue, facts, media roles, duration, shot count, and native output format.

### Verified

- Add regression coverage for mode serialization, H3/Seedance compiler
  isolation, existing-draft rewrite rules, fixed shot counts, and exact-dialogue
  preservation.
- Complete a paid same-input A/B check against the Seedance chat route: Off and
  Extreme retained all three shots and exact dialogue, while the Extreme result
  produced a materially distinct ordered performance pass.

## [1.12.4] - 2026-09-02

### Fixed

- Stop T8 and official template detail cards from feeding ComfyUI's assigned
  inline DOM height back into their intrinsic content measurement. Previously,
  selecting a template and repeatedly restoring workflow tabs could serialize
  H3 or Seedance nodes at heights above 8,000 pixels.
- Recover already-oversized saved nodes on their next template-detail layout
  pass without changing node IDs, widget values, or workflow connections.

### Verified

- Add a real-browser regression that starts from the reported 8,267-pixel
  saved height, verifies recovery to intrinsic content height, and proves
  repeated workflow restoration remains idempotent.

## [1.12.3] - 2026-09-02

### Changed

- Make the Character Performance Bible's three required fields explicit and
  move its five acting-detail fields behind a non-serialized advanced toggle
  that starts collapsed.
- Add a locale-aware usage card explaining prompt/bible scope and the correct
  green output connection, without changing node IDs, output contracts, or
  saved values.

### Verified

- Add schema, minimal-execution, localization, and real-browser coverage for
  required/optional fields, expand/collapse behavior, help-card placement, and
  non-serialization.

## [1.12.2] - 2026-09-02

### Changed

- Add concise Chinese/English guidance and practical acting examples to every
  multiline field in the T8 Character Performance Bible node, while keeping
  all field IDs, order, empty defaults, outputs, and saved-workflow behavior
  unchanged.
- Update the Chinese and English node labels and bundled help pages to explain
  that the examples are non-persistent placeholders and never enter the output
  performance contract or JSON.

## [1.12.1] - 2026-09-02

### Changed

- Import `batch-2026-09-01-02` as seven new stable selectors and 13 evidence
  variants, while reconciling 20 earlier evidence variants present in the
  authoritative cumulative snapshot. The non-official library now contains
  435 source cases, 221 case selectors, 214 evidence variants, and two
  standalone community Skills (223 selectors total), with no duplicate
  dropdown entries.
- Advance the human-only dynamic-preview channel to `2026.09.01.1`, covering
  all 437 T8 previews in 16 hash-pinned shards while keeping the main
  repository's 377-GIF offline baseline unchanged.
- Let the maintainer preview bundler explicitly validate an oversized bundle
  for the external sharded Release channel, while retaining the hard 90 MiB
  rejection for any bundle intended for the node/Registry package.

## [1.12.0] - 2026-09-01

### Added

- Add a memory-only `Restore previous cloud result` action to the MiniMax H3,
  Seedance 2.0, and MiniMax Music 3 core nodes. A restore reads the last fully
  completed response for that node slot without submitting another paid request.
- Add a same-origin, read-only recovery status endpoint plus bounded in-memory
  checkpoints with one-hour expiry, fixed record/character limits, and no API
  key, source prompt, image, or video data in status responses.

### Changed

- Route Seedance-compatible cloud requests to the direct API endpoint first,
  stream responses into recovery checkpoints, and attach a unique idempotency
  key and client request ID to each logical call.
- Apply the requested output-language contract consistently to cloud and local
  H3, Seedance, and Music generation. A fully received response that is clearly
  in the wrong language may receive one low-temperature language-only repair;
  ambiguous network failures are never repaired or blindly resubmitted.

### Fixed

- Decode streamed SSE bytes explicitly as UTF-8 so Chinese output is not
  corrupted when an upstream `text/event-stream` response is mislabeled as
  ISO-8859-1.
- Stop retrying proxy errors, read timeouts, and mid-stream disconnects when the
  upstream may already be generating. Partial or zero-byte checkpoints are
  never exposed as successful recovered results.
- Preserve the published 31/35/38-widget contracts and existing workflows while
  assigning copied nodes independent recovery slots.

## [1.11.1] - 2026-08-31

### Changed

- Import `batch-2026-08-31-01` as one new stable selector,
  `晨间收获闭环｜人物巡园、连续采摘与动物回应`, plus 19 evidence variants attached to existing
  mechanisms. The non-official library now contains 395 source cases, 214 case
  selectors, 181 evidence variants, and two standalone community Skills (216
  selectors total); no existing selector is removed, renamed, or semantically
  changed.
- Advance the human-only dynamic-preview channel to `2026.08.31.1`, covering
  all 397 T8 previews in 16 hash-pinned shards. The main node repository keeps
  its existing 377-GIF offline baseline while future preview growth ships only
  through the separately versioned resource package.

## [1.11.0] - 2026-08-30

### Added

- Add a local-only Film Project Router for authoritative-input isolation, revision tracking,
  transitive downstream invalidation, world rules, costs/limits, knowledge gaps, and continuity anchors.
- Add a local-only Character Performance Bible, a 1–8 character Stack, and connection-only
  H3/Seedance/Storyboard inputs; each character beat is limited to one primary tactic and at most
  three observable cue channels.
- Add deterministic Storyboard causality, before/after value, scene-necessity, and setup/payoff
  coverage reporting without presenting it as an objective creative-quality score.
- Add Long-form per-segment world-rule checks, knowledge state, and stale downstream status.
- Add a resumable, credential-safe six-group paid A/B runner and a redacted evidence fixture;
  the final enhanced contract scored 100 versus a 44 baseline average on deterministic checks.
- Add reproducibility metadata/model-specific baseline hashes and an actual-render acceptance
  harness for MiniMax H3 / Seedance 2.0 video evidence plus named human scoring.

### Changed

- Extend the bundled long-form/storyboard workflow with Film Project Router and Character
  Performance Bible connections while preserving the original 31/35/38 core widget contracts.
- Enforce exact Storyboard/Long-form top-level JSON schemas, report received keys when providers
  rename the contract, preserve required literal anchors, and keep setup/payoff labels identical.
- Let Film Project Router accept the previous state by direct connection, inherit blank authoritative
  fields, selectively clear one inherited field with an explicit marker, and display invalidated
  downstream stages directly on the node.
- Display Long-form and Storyboard contract validity, item counts, and compact error codes directly
  on each node without adding an LLM request or changing existing outputs.
- Make Router, Long-form, and Storyboard status cards follow the ComfyUI locale and grow to fit
  wrapped diagnostics instead of clipping them at a fixed height.
- Add an appended, compatibility-safe contract-failure policy to Long-form and Storyboard: warning
  preserves prior behavior, while strict mode uses ComfyUI's native blocker after local validation.

### Fixed

- Preserve decimal timing facts such as `1.5秒后` instead of stripping them as numbered-list prefixes.
- Reject incomplete/extra Long-form and Storyboard contracts, wrong shot counts, broken timelines,
  cue-budget overflow, missing literal anchors, duplicate character IDs, and malformed prior revisions
  with explicit diagnostic codes instead of reporting structured success.
- Prevent blank continuation fields from becoming impossible to delete: `[清空继承]` and
  `[CLEAR_INHERITED]` now clear the selected Router field while other blank fields still inherit.
- Prevent invalid non-empty Long-form or Storyboard contracts from silently reaching downstream
  nodes when the user enables strict failure handling; UI and JSON diagnostics remain available.

## [1.10.0] - 2026-08-30

### Added

- Add `T8 Performance Director Config` with conditional `AUTO`, explicit
  `Strong`, and exact `Off` modes for H3, Seedance 2.0, and Storyboard Pack.
- Add additive per-shot performance IR covering trigger, reception, primary
  performance beat, observable cues, gaze target, speech span, transition
  strategy, and advisory risks.
- Add pinned community-research provenance plus a deterministic 200-render
  offline A/B manifest and evidence summarizer that never counts missing
  results or full-frame PSNR as facial-acting success.

### Changed

- Give H3 and Seedance separate native performance-directing compilers, with
  fixed shot counts, exact dialogue, media roles, official contracts, hard
  constraints, and LOCK anchors taking priority.
- Preserve detected body-part, product-component, color, direction, and quoted
  semantic anchors; keep continuously visible transformations visible; and
  enforce a maximum of three observable cue channels per character per beat.
- Extend Prompt Inspector with non-scoring performance advisories and a
  deterministic warning for H3 serialization leaking into Seedance prompts.
- Add an optional source-prompt socket to Prompt Inspector for deterministic
  exact-text, protected-term, and neighboring-part drift checks without
  rewriting the enhanced prompt or making another LLM request.

## [1.9.12] - 2026-08-30

### Changed

- Import the `batch-2026-08-30-01` cumulative snapshot as 40 human-only
  evidence variants attached to existing T8 selectors. Twenty records are the
  explicit current delivery and twenty close the prior cumulative gap; no
  selector is added, removed, renamed, duplicated, or semantically changed.
  The non-official library now contains 375 source cases, 213 case selectors,
  162 evidence variants, and two standalone community Skills (215 selectors
  total), with 377 T8 preview GIFs.
- Advance the external dynamic-preview asset channel to `2026.08.30.1` with 16
  deterministic, hash-pinned shards covering all 377 T8 previews. Full GitHub
  clones retain the complete GIF bundle while Registry installs fetch the
  matching human-only assets on demand.

## [1.9.11] - 2026-08-30

### Fixed

- Close only the topmost dynamic-preview asset manager when users press
  `Escape` over the T8 template browser. The manager now intercepts the key at
  the modal boundary, removes its listener on dismissal, and leaves the
  underlying template browser available until a subsequent `Escape`.

## [1.9.10] - 2026-08-30

### Fixed

- Keep the configured `presence_penalty` when the active
  `llama-cpp-python` chat-completion signature supports it, while omitting the
  optional keyword for older or patched strict signatures that reject it.
  Both the Registry in-process runtime and the GitHub standalone fallback now
  preserve local H3, Seedance, and Music 3 inference across those Wheel APIs.

## [1.9.9] - 2026-08-30

### Added

- Show a high-visibility `管理 / 更新动态预览` reminder and action inside both
  the non-official template dropdown preview and the full T8 template browser.

### Fixed

- Keep only one dynamic-preview resource manager open when users activate the
  update action repeatedly, instead of stacking modal overlays.

## [1.9.8] - 2026-08-29

### Fixed

- Remove inline `<think>...</think>` reasoning traces from shared cloud chat
  responses before they reach H3, Seedance, Music 3, or Creative Suite outputs;
  reasoning-only responses now fail as empty instead of leaking private traces.
- Discover GGUF files that are symlinked from `models/LLM` into external or
  mounted model storage while retaining safe relative workflow identifiers.
- Fall back through every discovered local runtime when a preferred
  `llama-server` cannot start, including an existing `llama-cpp-python`
  installation in the active ComfyUI environment.
- Reject AUTO model/mmproj matches when their known visual families conflict,
  while retaining family-compatible Gemma and Qwen projectors.

## [1.9.7] - 2026-08-29

### Fixed

- Restore Registry and GitHub-clone in-process `llama-cpp-python` inference by
  sending the supported `presence_penalty` argument, with a strict-signature
  regression test for both runtime implementations.
- Stop the H3 secure API-key DOM widget from scheduling a new canvas redraw
  during every draw, preventing severe canvas lag on affected ComfyUI builds.
- Include effective provider request options in Music 3 stage-cache keys so
  changes such as `top_p` or temperature policy cannot reuse stale output.
- Reject known model/mmproj parameter-scale mismatches even when only one
  projector is installed, instead of auto-selecting an incompatible projector.
- Reject IMAGE batches on first-frame and last-frame ports with an actionable
  error instead of silently discarding every image after the first.
- Keep the Seedance upload route's documented 50 MB limit while allowing local
  GGUF, T8 AI Workshop, and OpenAI-compatible inline video paths to use their
  provider-specific limits.
- Normalize string-form H3 duration and word-target values before prompt
  formatting, and preserve deep local GGUF paths in shared provider configs
  without silent 256-character truncation.

## [1.9.6] - 2026-08-29

### Changed

- Import `batch-2026-08-29-01` as 20 human-only evidence variants attached to
  19 existing T8 selectors, without creating duplicate dropdown entries. The
  non-official library now contains 335 source cases, 213 case selectors, 122
  evidence variants, and two standalone community Skills (215 selectors total),
  with 337 T8 preview GIFs.
- Advance the external preview asset channel to `2026.08.29.2` with 16
  deterministic, hash-pinned shards covering all 337 previews.

## [1.9.5] - 2026-08-29

### Fixed

- Make the selected local-GGUF output language authoritative for MiniMax H3,
  Seedance 2.0, and Music 3 Structured Captions. A final language lock now
  follows embedded Skills/examples, and an obvious dominant-language mismatch
  receives one low-temperature local correction without rejecting non-empty
  output or altering protected dialogue, lyrics, labels, and protocol tokens.
- Describe Chinese Music 3 Caption length targets as Chinese characters (or an
  automatic Chinese-appropriate length) instead of English words.

## [1.9.4] - 2026-08-29

### Changed

- Import `batch-2026-08-28-02` as 20 human-only evidence variants attached to
  19 existing T8 selectors, without creating duplicate dropdown entries. The
  non-official library now contains 315 source cases, 213 case selectors, 102
  evidence variants, and two standalone community Skills (215 selectors total),
  with 317 T8 preview GIFs.
- Advance the external preview channel to `2026.08.29.1` with 16 verified
  release shards. Re-encode all 317 T8 previews at 2 fps, 160 px, and 32 colors,
  reducing the full GitHub preview bundle to 72.28 MB while keeping every GIF.
- Make preview-profile changes explicit in the case updater and prevent encoded
  GIF reuse when the requested profile differs from the existing manifest.

## [1.9.3] - 2026-08-28

### Fixed

- Remove a Registry network-rule signature literal from the packaged release
  notes after the 1.9.2 status evidence showed that only the Markdown wording,
  not executable code, triggered the scan.
- Extend the deterministic Registry gate to inspect every packaged text file
  for that signature so documentation cannot reintroduce the false positive.

## [1.9.2] - 2026-08-28

### Fixed

- Replace the preview downloader's dedicated asynchronous HTTP client with the
  repository's existing audited Requests transport, executed off the ComfyUI
  event loop. This preserves HTTPS host allowlisting, redirect validation,
  streaming size limits, SHA-256 verification, and bounded retries while
  removing the exact Registry YARA finding that flagged versions 1.9.0 and
  1.9.1 as `python_network_operations`.

## [1.9.1] - 2026-08-28

### Changed

- Import `batch-2026-08-28-01` as 20 human-only evidence variants attached to
  existing T8 selectors, without creating duplicate dropdown entries. The
  non-official library now contains 295 source cases, 213 case selectors, 82
  evidence variants, and two standalone community Skills (215 selectors total),
  with 297 T8 preview GIFs.
- Advance the external preview asset channel to `2026.08.28.2` with 16
  deterministic, hash-pinned shards covering the complete 297-preview catalog.

## [1.9.0] - 2026-08-28

### Added

- Add a separate, versioned T8 preview asset channel with 16 deterministic
  GitHub Release shards, catalog/source identity pinning, SHA-256 verification,
  safe ZIP extraction, atomic content-addressed caching, and bounded retries.
- Add non-serialized preview management controls to the H3 and Seedance nodes:
  smart on-demand, full-auto, and manual modes plus check, install, repair, and
  clear actions. Preview state is stored only under the ComfyUI user directory.

### Changed

- Keep all 277 T8 GIFs in full GitHub clones for existing users while excluding
  them from the Registry archive. Registry installs retain the selector manifest
  and bootstrap channel, then download only the requested preview shard.
- Reduce the expected Registry archive surface to about 8.5 MiB uncompressed,
  leaving substantial room for future nodes, Skills, cases, and code updates.

### Compatibility

- Preserve all public node IDs, inputs, outputs, widget serialization order,
  selector values, workflows, and prompt behavior. Preview download failures are
  isolated from LLM execution, and preview media can never become model input.

## [1.8.2] - 2026-08-28

### Fixed

- Replace the Registry runtime shim's dynamic `importlib.import_module()` calls
  with ordinary static imports. This preserves the GitHub standalone-runtime
  preference and Registry `llama-cpp-python` fallback without triggering the
  Registry scanner's import-evasion rule.
- Extend the deterministic Registry-package gate to reject future dynamic
  import regressions before publication.

## [1.8.1] - 2026-08-28

### Fixed

- Split the Registry-safe in-process `llama-cpp-python` runtime from the full
  GitHub standalone `llama-server` launcher. Manager installs retain local
  text/vision GGUF inference when a matching Wheel is installed, while full
  GitHub clones preserve the original pinned-runtime and PATH fallback order.
- Add `.comfyignore` packaging and a deterministic scanner-tripwire gate so
  development smoke tests, download/bootstrap tools, direct connection probes,
  environment-default helpers, and external-process launchers cannot make a
  future Registry version `Flagged`.
- Preserve optional environment defaults and credential connection testing in
  full GitHub installs while keeping the Registry package's cloud prompt
  execution, credential storage, official Skills, cases, and previews intact.

## [1.8.0] - 2026-08-28

### Added

- Add a backward-compatible T8 Creative Director suite with 13 independent
  helper nodes for creative briefs, LOCK/EVOLVE/AUTO policy, directed revision,
  long-form H3/Seedance planning, reference-role mapping, multi-direction
  ideation, storyboard delivery, T8 Creative DNA mixing, workflow-local user
  presets, music ideation, version selection, and text-evidence MV beat sheets.
- Add four native example workflows with matching thumbnails, bilingual node
  documentation/localization, and a paid live quality smoke test whose reports
  contain only redacted contract metrics.
- Add a non-serialized prebuilt `llama-cpp-python` Wheel link to all three core
  nodes, plus bilingual installation guidance for users without a local
  llama.cpp runtime.

### Changed

- Add bounded creative-suite output budgets and six-attempt retry handling for
  safe Seedance gateway statuses. Candidate scores are deterministic local text
  heuristics, while storyboard keyframe and transition tables are derived
  locally from the shot contract to avoid duplicate paid generation.
- Re-encode all 285 bundled official/T8 human-preview GIFs at 2 fps, 180 px,
  and 32 colors without removing any preview, and enforce a 90 MiB raw-preview
  ceiling so the complete release remains below the Registry 100 MB ZIP limit.

### Fixed

- Hide all upstream 5xx response bodies from ComfyUI error reports while still
  reporting provider, operation, status, and retry exhaustion.
- Keep MiniMax H3 and Seedance validators open to future ComfyUI Autogrow
  group-level keyword fields in addition to the explicit `reference_images`
  and `reference_videos` compatibility fix. This prevents validation-time
  crashes before execution while leaving declared execution inputs unchanged.
- Align release gates with the actual Comfy Registry package-size scanner;
  versions 1.7.0 through 1.7.8 passed GitHub Actions but were later flagged for
  exceeding 100 MB, which caused Manager reinstalls to fall back to 1.6.0.

## [1.7.8] - 2026-08-27

### Fixed

- Apply the reviewed bundled-preview budget acknowledgement to both ComfyUI
  compatibility jobs, keeping the independent verification workflow aligned
  with the Registry release workflow.

## [1.7.7] - 2026-08-27

### Fixed

- Accept the `reference_images` and `reference_videos` Autogrow groups in the
  MiniMax H3 and Seedance 2.0 custom validators, preventing recent ComfyUI
  development builds from rejecting Ref2VA/reference-media workflows before
  node execution.

## [1.7.6] - 2026-08-27

### Fixed

- Pass the reviewed T8 GIF budget acknowledgement into the GitHub release
  verification step now that the complete 277-preview package is above the
  confirmation threshold but remains below the hard repository limit.

## [1.7.5] - 2026-08-27

### Changed

- Import `batch-2026-08-27-01` as 15 human-only evidence variants attached to
  nine existing T8 selectors, without creating duplicate dropdown entries. The
  non-official library now contains 275 source cases, 213 case selectors, 62
  evidence variants, and two standalone community Skills (215 selectors total),
  with 277 bundled preview GIFs.
- Accept evidence handoffs that bind `duplicate_of` directly to the stable
  `template_id`, while retaining strict same-template validation and backwards
  compatibility with source-case and evidence-chain bindings.

## [1.7.4] - 2026-08-26

### Fixed

- Allow saved local GGUF model and projector selections to survive ComfyUI's
  schema validation when files differ between machines, so cloud and
  OpenAI-compatible modes are no longer blocked by unused stale local values.
- Enforce the local non-thinking setting at llama-server startup when the
  runtime supports it, pass the matching template setting, and remove leaked
  `<think>` traces from returned text as a defensive fallback for third-party
  Qwen chat templates. The llama-cpp-python fallback also applies supported
  load-time template settings.

## [1.7.3] - 2026-08-26

### Changed

- Import `batch-2026-08-26-02`: add one stable dual-model T8 case selector
  with one bundled human-only GIF preview. The non-official library now
  contains 260 source cases, 213 case selectors, 47 evidence variants, and
  two standalone community Skills (215 selectors total). Official MiniMax
  Skills and model-reference media boundaries remain unchanged.

## [1.7.2] - 2026-08-26

### Changed

- Import `batch-2026-08-26-01`: add 10 stable T8 case selectors and merge 10
  same-mechanism evidence variants without duplicate dropdown entries. The
  non-official library now contains 259 source cases, 212 case selectors, 47
  evidence variants, and two standalone community Skills (214 selectors total),
  with 261 bundled human-only GIF previews. The official nine MiniMax Skills
  remain unchanged and preview/source media stays disconnected from LLM inputs.

## [1.7.1] - 2026-08-26

### Fixed

- Wrap the template-browser category controls into a responsive grid so
  Chinese labels remain inside the panel instead of overflowing or requiring
  a horizontal scrollbar.
- Refresh the non-official case library with the owner-confirmed distribution
  contract: all 239 released cases include handoff media, while source media
  remains disconnected from model reference inputs by default.

## [1.7.0] - 2026-08-26

### Changed

- Remove the 30-second prompt-duration ceiling from the MiniMax H3 and
  Seedance 2.0 enhancers. H3 now accepts any positive integer duration;
  Seedance accepts `AUTO` or a user-entered positive integer while preserving
  existing saved workflow values. Downstream video-model limits remain
  independent of this prompt-planning setting.

## [1.6.0] - 2026-08-25

### Added

- Add a pinned `heretic-9b` installer variant and verified-model recognition
  for `Qwen3.8-9B-heretic-uncensored.i1-Q6_K.gguf`, while retaining the
  existing 27B default and all saved workflow values.
- Prefer parameter-scale-compatible visual projectors during AUTO matching so
  a same-folder 27B mmproj is never silently selected for a 9B model.

## [1.5.5] - 2026-08-25

### Changed

- Import `batch-2026-08-25-04`: add 14 stable T8 case selectors and merge
  six evidence variants without creating duplicate dropdown entries; the
  non-official library now contains 239 source cases, 202 case selectors,
  37 evidence variants, and two standalone community Skills.

## [1.5.4] - 2026-08-25

### Changed

- Add one author-approved human-only GIF evidence variant to
  `t8-case-hand-bounded-local-medium-window-v1` without creating a duplicate
  selector; the non-official library now contains 219 source cases, 188 case
  selectors, 31 evidence variants, and two standalone community Skills.

## [1.5.3] - 2026-08-25

### Added

- Add a comprehensive English README with installation, provider, local GGUF,
  workflow, Skill, security, media, and troubleshooting guidance.
- Add explicit Chinese/English language switches while keeping `README.md` as
  the default Chinese GitHub landing page.

## [1.5.2] - 2026-08-25

### Added

- Add the non-official `时尚密度复位｜身份锁定、拼贴回顾与英雄主标` and
  `手势边界换媒｜局部窗口、多形态验真与回归` selectors for MiniMax H3 and
  Seedance 2.0, including bundled human-only GIF previews and editable examples.

### Changed

- Validate case-library and community-Skill inventory against each immutable
  delivery's declared counts instead of requiring a source-code count edit for
  every daily cumulative handoff.

## [1.5.1] - 2026-08-24

### Fixed

- Make the local-runtime readiness test independent of a developer machine's
  private runtime configuration so the minimum supported Linux ComfyUI release
  gate verifies the same runtime contract as Windows installations.

## [1.5.0] - 2026-08-24

### Added

- Discover text models and vision projectors recursively below
  `ComfyUI/models/LLM`, classify lightweight GGUF metadata, preserve legacy
  Qwen3.8 filenames, and auto-pair compatible mmproj files.
- Reuse an existing `llama-cpp-python` installation when the private bundled
  `llama-server` runtime is absent; also recognize `llama-server` on `PATH`.
- Show the actual model directory, discovered model/projector counts, runtime
  source/version, selected-model capability, and verification tier in all local
  status controls, with one-click directory copy and live dropdown refresh.

### Changed

- Generalize the local provider label beyond the two pinned Qwen3.8 files while
  keeping the former label as a workflow-compatible execution alias.
- New visual selections default to metadata-based mmproj AUTO matching; saved
  explicit projectors and all existing widget layouts remain valid.

## [1.4.3] - 2026-08-24

### Fixed

- Persist OpenAI-compatible Base URL and model ID across runs, API-mode
  switches, and workflow reloads for all three core nodes, including the
  unblurred DOM-input edge case; API keys remain excluded from this state.

## [1.4.2] - 2026-08-24

### Fixed

- Made a selected T8 non-official case/community template take precedence over
  all eight optional MiniMax official scene Skills, including `AUTO`, while
  keeping the always-on H3 core writing Skill active.
- Preserved the saved official scene-Skill value so existing workflows require
  no reconnection and automatically restore it after the T8 template is cleared.
- Added an explicit inactive label and hid the official preset detail card while
  a T8 template is active, avoiding conflicting UI guidance.

## [1.4.1] - 2026-08-24

### Fixed

- Corrected Seedance 2.0 widget serialization to follow ComfyUI V3's
  required-before-optional runtime order, so bundled workflows no longer send
  `randomize` to the integer `custom_length_target` input. Existing 1.4.0
  workflows are migrated by stable widget name when reopened.

## [1.4.0] - 2026-08-24

### Fixed

- Expanded legacy H3, Seedance 2.0, and Music 3 widget arrays before ComfyUI
  validates appended local-Qwen combo fields, preventing `randomize` or `null`
  from being interpreted as a GGUF model name.
- Rebuilt all four existing example workflows with the current 31/35/38 widget
  contracts.

### Added

- Added the author-authorized `指尖控制｜四向同拍全身响应` T8 selector for
  both MiniMax H3 and Seedance 2.0, with one bundled human-only lightweight GIF.
  The source video and direct-final example prompts are not bundled or sent to
  the LLM.
- Added dependency-free `T8 Prompt Text` and `T8 Show Text` STRING utility nodes,
  including a read-only result preview, copy action, localization, node
  documentation, and a dedicated example workflow.
- Added native output viewers to generated local-Qwen and multi-task workflows,
  so results can be inspected without EasyUse or Comfyroll.
- Added dedicated local Qwen3.8-27B workflows for H3, Seedance 2.0, and Music 3,
  plus a local H3-to-Prompt-Inspector workflow. Every local example includes a
  preconnected `T8 LLM Provider Config` node and a matching thumbnail.

## [1.3.0] - 2026-08-24

### Added

- Added optional shared LLM provider configuration for all three enhancer nodes,
  including explicit/automatic temperature handling, allowlisted request options,
  local Qwen settings, and workflow-safe local credential aliases.
- Added deterministic provider capability preflight, copyable redacted diagnostics,
  a local non-blocking Prompt Inspector, and local Top-3 template recommendation
  with two-to-three-template comparison.
- Added real-browser layout/performance contracts and a standard case-library
  delivery gate with immutable manifest checks, stable-ID diffs, preview staging,
  budget confirmation, rollback, tests, and machine-readable reports.

### Changed

- Preview bundles now use content-addressed GIF assets so multiple evidence
  variants may safely share identical encoded bytes. New previews have a 2 MiB
  per-file cap and the package uses 150/165/180 MiB warning/confirmation/hard gates.
- Hidden OpenAI model and Base URL values are restored and serialized by stable
  widget name across mode switches and workflow reloads.

### Compatibility

- The original three node IDs remain first in registration order, their output
  names/order remain unchanged, and their 31/35/38 serialized widget contracts
  are frozen. The shared provider socket is optional and adds no widget value.
- With no shared config connected, provider, model, temperature, retry, media,
  prompt, cache, and non-empty-output behavior follow the 1.2.0 path.

## [1.2.0] - 2026-08-24

### Added

- Expanded the bundled non-official library to 185 case selectors and two
  standalone community Skills, with 30 evidence variants and no pending cases.
- Added the approved August 21–23 case-library deliveries through stable IDs,
  Chinese labels, editable recommended inputs, mechanism anchors, dual H3 and
  Seedance 2.0 guidance, and bundled human-only GIF previews.

### Changed

- Accepted strictly traceable same-template evidence-variant chains while
  continuing to reject missing parents, cross-template bindings, and cycles.
- Re-encoded all 217 T8 previews at 3 fps, 224 px maximum width, and 40 colors,
  keeping all 225 official/T8 GIFs within the 180 MiB repository budget.
- Refined secret-pattern tests so ordinary identifiers containing
  `risk-release` are not mistaken for API keys.

### Verified

- All 177 unit and compatibility tests pass.
- The cumulative inventory closes at 215 source cases, 185 case selectors,
  30 evidence variants, two community Skills, and 187 non-official selectors.
- Preview files remain human-interface-only and are never connected or sent as
  model or LLM reference material.

## [1.1.2] - 2026-08-21

- Reused ComfyUI's initialized device-management module so Music 3 execution
  remains testable in CPU-only environments without triggering a CUDA probe.
- Made the local Music 3 provider contract test independent of GGUF files
  installed on the developer machine.

## [1.1.1] - 2026-08-21

- Added the Python 3.10 `tomli` fallback used by release verification.
- Deferred ComfyUI device-state imports until Music 3 execution so CPU-only
  metadata and CI environments can import the node package safely.

## [1.1.0] - 2026-08-21

### Added

- Release verification, semantic-version tooling, compatibility checks, and
  guarded Registry publishing.
- Native ComfyUI workflow templates, localized node documentation, and
  Chinese/English node-definition localization.
- Searchable T8 template browser with categories, favorites, recent choices,
  GIF previews, and backward-compatible selector values.
- Redacted execution progress and diagnostics shared across cloud and local
  providers.

### Changed

- Synced the pinned MiniMax H3 core prompt-writing Skill after an explicit
  upstream diff review and added deterministic source manifests. The weekly
  read-only drift check covers the H3 core, all eight official creative Skills,
  and the Music 3 caption rewriter.
- Advanced the eight creative-Skill provenance markers after reviewing the
  upstream compatibility-only change, and documented that this node adapts
  prompt-writing constraints without claiming to execute Hub-native workflows.
- Reduced bundled GIF cost while keeping every official and T8 preview in the
  installable package, and deferred menu decoding during rapid pointer travel.
- Consolidated provider request, retry, response, and diagnostic behavior
  without changing the three public node IDs or their existing outputs.

### Verified

- Existing workflow migrations and all three nodes remain compatible with the
  published 1.0.x workflows.
- Both supported Qwen3.8 GGUF variants are covered by contract and media
  compatibility checks. The optional Uncensored Q4_K_M variant additionally
  passed the complete five-case release-quality suite at 100/100, including
  deterministic seeds, Chinese Music 3 lyrics, official Skill use, and ordered
  image/video evidence for H3 and Seedance 2.0. Reports remain redacted and
  reproducible.

## [1.0.2] - 2026-08-20

- Enforced release identity and Registry versioning rules.

## [1.0.1] - 2026-08-20

- Completed Comfy Registry package metadata.

## [1.0.0] - 2026-08-20

- Initial Comfy Registry release of the MiniMax H3, Seedance 2.0, and MiniMax
  Music 3 prompt-enhancer suite.
