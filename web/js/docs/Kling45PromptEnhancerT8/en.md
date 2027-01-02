# Kling 4.5 Prompt Enhancer (T8)

Write who does what, where the shot ends and what must not change. Click **Enhance only** and connect output 1 to T8 Show Text. This node writes prompts. It does not submit, generate or edit a video.

Under **Advanced → Director**, leave the chapter blank for automatic selection or enter one or two IDs. Try X844 for a timer advancing during a cutaway or X849 for repeated strikes at the same point. The full X02–X852 range requires a matching local pack and local GGUF. Built-in rules cover a subset. Check the actual selection in **Inspect** after a run.

## Choose the meaning of the input

- **First / first + last / last** are time anchors. A last frame alone is a local ComfyUI host option, not a verified server capability.
- **Reference** uses 1–9 independent images simultaneously. Connect one at a time and assign roles, e.g. `image1: wardrobe only` and `image2: station layout`. Two references are not keyframes. The destination controls reference syntax, not the writer.
- **Analyze** returns observations and gaps, not generation prose. **Reconstruct** uses the evidence for a new draft. Video and audio are for analysis; audio rhythm is measured locally, not transcribed.
- **Revise** takes an original script with one timed shot per line, such as `Shot 02 (4–6s): She takes the cup.` Supply 4–6 or an exact unique excerpt. Replacements preserve the unedited text. Including the following shot is opt-in. The full revised draft is returned by default.

## Duration, shots and prompts

Outside story mode, duration 0 reads the brief or assumes 10 seconds. Shots 0 is automatic, 1 is continuous. A 45-second six-shot plan is **one** prompt. For 60 shots, set the control explicitly and describe the progression. Give the writer time for multiple blocks. The character target covers all prompts, not tokens, and is not a hard truncation point.

Above 45 seconds select `segments` or `story` explicitly. The shot count then applies per prompt; selected prompt is one-based. Select cached part reads a previous completed plan. Short deliveries have separate generation and delivery times: free crop, preserve first, preserve last, or retime picture to keep both ends. No automatic audio retiming.

For a timed script, paste one shot per line, for example `0–2s: The door opens.` followed by `2–7s: A bicycle rolls inside.`. Set duration and shots to 0 and leave cut points blank. Contiguous times starting at zero supply the duration and cuts. Explicit controls take priority. Dialogue is not a duration or an instruction to show text. Enter critical phrases verbatim, one per line, and specify when a line itself should be changed.

Read `report_json.warnings` for placement, repeated dialogue, unchanged edits or repeated handoffs. In analysis, measured sample intervals are not verified cuts. Model timing claims are kept separate from measured evidence. Check mode makes no corrective call; repair mode may add one writing request for the whole run.

## Story and film workspace

Choose **Output grouping → story** for a causal multi-part film. This is opt-in: single clips, music videos and revisions keep their regular modes.

- Example: 90 seconds, 3 prompts, 4 shots per prompt = **12 shots**. Duration means the entire runtime (90 s if unspecified), not each part. Limit: 3600 s, 100 parts of 1–45 s. In **Advanced → Framing & cuts**, `26,59` splits 90 s into 26 / 33 / 31 s.
- A synopsis needs a local or cloud writer. `Part 1: …` headings, one timed shot per line starting at zero or an event sheet skip planning. Keep a timed script's shot count at 0. Offline formats only. For shared identities, use references rather than repeating keyframes.
- Each planning batch inherits the previous exit state. Use “End on: …” to specify the last visible action. Check mode only flags possible drift. In repair mode a missing ending may be restored from same-language wording on a multi-shot final part; review the transition and sound.
- **Enhance only → Story / Inspect** opens the events, two-clock storyboard, standalone prompts, sound and local checklist tabs. Jump from an event to its part; the storyboard and prompt viewer keep the same browsing position. The storyboard export still includes all parts. Save or reopen a complete JSON for read-only inspection. Copy an edited event sheet to the prompt with automatic timing/counts to rewrite it. **Select cached part** changes output one without a new generation.
- Planning and scene writing can involve multiple paid writer requests. The local checks inspect annotations only and do not submit video, edit media, synthesize audio or validate playback.

## Writer and advanced controls

Local GGUF exposes the model and vision projector directly below the provider. Text alone does not need a projector. Shared provider settings override local controls. T8 Offline only formats an already authored script, one line per shot.

Use **Advanced** directly below the writer to switch sections: Director, Brief, Sound, Writer, Edit, and Framing & cuts. Connected sockets stay available when you switch sections. System instructions and user text can both be linked. The MV profile accepts BPM and first beat in seconds. For automatic cuts on a beat grid, supply BPM and request “cut to the beat”. Explicit cuts, timed scripts and revisions keep their timing. Audio estimates are not lyrics or proof of lip sync. Built-in direction works without private data. Optional verified notes stay with the local GGUF writer.

Cloud writing may cost money. Explicitly choose and authorize any images, sampled frames or original video (which may include sound). Multi-call writing and a single additional repair are separate opt-ins. Enhance only targets the text preview, unlike the global Run button. Copy and restore refer to an older completed draft. Process-local recovery can expire and does not transfer to a different workflow.

Inspect previews the current plan, not the last cached result. Check roles again after unplugging a middle reference. With seconds and shots set to zero you can state both in the brief, e.g. “45 seconds, 60 shots”.

Outputs 2–5 are JSON: settings, media bindings, timed shots and segments, and a diagnostic report. Inspect attachments, timing and downstream charges yourself. Text checks are not video validation.
