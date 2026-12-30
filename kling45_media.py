"""Local evidence extraction. No raw audio is sent to an LLM or a video service."""
from __future__ import annotations

import math
from contextlib import suppress
from urllib.parse import urlsplit

import numpy as np

from .kling45_contract import field, number, seconds
from .local_qwen_media import SampledFrame, _balanced_chunks, _contact_sheet, _stream_source, _video_window


def onset_track(audio):
    """10ms RMS rises, robust local peak picking and conservative pulse estimate.

    Source channel energy is combined after squaring, so antiphase stereo isn't
    silently erased. The returned grid is not a lyric or a downbeat transcription.
    """
    if not isinstance(audio, dict):
        raise ValueError("Expected a Comfy AUDIO input.")
    rate = number(audio.get("sample_rate"), 8000, 384000, "sample_rate", integer=True)
    wave = audio.get("waveform")
    shape = getattr(wave, "shape", ())
    if len(shape) != 3 or shape[0] != 1 or not 1 <= shape[1] <= 16 or not 0 < shape[2] <= rate * 3600:
        raise ValueError("AUDIO 需要单条 [1, channels, samples] 音轨，最长一小时。")
    hop = round(rate/100)
    batch = hop*500
    levels = []
    for start in range(0, shape[-1], batch):
        segment = wave[0, :, start:start+batch]
        if hasattr(segment, "detach"):
            segment = segment.detach().float().cpu().numpy()
        segment = np.asarray(segment, dtype=np.float32)
        if not np.isfinite(segment).all():
            raise ValueError("AUDIO contains non-finite samples.")
        if segment.shape[-1] % hop:
            segment = np.pad(segment, ((0, 0), (0, hop-segment.shape[-1] % hop)))
        levels.append(np.sqrt(np.mean(segment.reshape(shape[1], -1, hop)**2, axis=(0, 2))))
    levels = np.concatenate(levels)
    scale = hop/rate
    result = {"type": "local_energy_onsets", "duration": round(shape[-1]/rate, 5), "step": scale,
              "onsets": [], "estimated_bpm": None, "pulse_confidence": 0, "transcription": False}
    if len(levels) < 3 or max(levels) < 1e-5:
        return result
    rise = np.maximum(0., np.diff(levels, prepend=0.))
    gate = max(np.median(rise)+2.5*np.median(np.abs(rise-np.median(rise))), 0.12*float(np.max(rise)))
    peaks = []
    for i in np.flatnonzero(rise > gate):
        if i and rise[i-1] > rise[i] or i+1 < len(rise) and rise[i+1] >= rise[i]:
            continue
        if peaks and (i-peaks[-1])*scale < .10:
            if rise[i] > rise[peaks[-1]]:
                peaks[-1] = int(i)
        else:
            peaks.append(int(i))
    result["onsets"] = [round(i*scale, 4) for i in peaks]
    if len(peaks) >= 4:
        diffs = np.diff(peaks)*scale
        period = float(np.median(diffs))
        regular = float(np.mean(np.abs(diffs-period) <= max(0.025, .07*period)))
        result["pulse_confidence"] = round(regular, 2)
        if regular >= .65 and .25 <= period <= 1.2:
            result["estimated_bpm"] = round(60/period, 2)
    return result


def sound(v, task, loaded):
    selected = number(v.get("bpm", 0), 0, 360, "bpm")
    offset = number(v.get("beat_offset", 0), 0, 3600, "beat_offset")
    audio = loaded.get("reference_audio")
    measured = None
    if audio is not None and v.get("measure_audio", True):
        measured = onset_track(audio)
    tempo = seconds(selected) if selected else (measured or {}).get("estimated_bpm")
    first = seconds(offset)
    if measured and measured["onsets"] and not offset and not selected:
        first = measured["onsets"][0]
    if measured:
        # Only short timing evidence, never samples or a full waveform.
        onsets = measured.pop("onsets")
        measured["onset_count"] = len(onsets)
        measured["onsets"] = [t for t in onsets if t < task["total"]][:96]
        measured["onsets_limited"] = len(onsets) > len(measured["onsets"])
    return {"mode": field(v, "sound_mode", "auto", ("auto", "silent", "native", "voiceover", "singing", "master")),
            "source": "user" if selected else "estimated" if tempo else "unspecified",
            "bpm": tempo, "beat_origin": first, "measured": measured, "raw_audio_sent": False,
            "review_half_double_tempo": bool(measured and measured["estimated_bpm"])}


def shot_beats(sound_info, part, shots):
    """Map beat times into the exact same source windows as picture events."""
    if not sound_info["bpm"]:
        return []
    period = 60/sound_info["bpm"]
    origin = sound_info["beat_origin"]
    timing = part["timing"]
    a, b = timing["keep_window"]
    start = part["offset"] + shots[0]["delivery"][0]
    end = part["offset"] + shots[-1]["delivery"][1]
    k = max(0, math.ceil((start-origin)/period-1e-8))
    events = []
    while (t := origin+k*period) < end-1e-8:
        events.append({"beat": k+1, "delivery": round(t, 5),
                       "generation": round(a+(b-a)*(t-part["offset"])/timing["delivery_seconds"], 5)})
        k += 1
    return events


def _thumbnail(frame):
    w, h = frame.width, frame.height
    factor = min(1.0, 400/max(w, h))
    return frame.reformat(width=max(1, round(w*factor)), height=max(1, round(h*factor)),
                          format="rgb24").to_image()


def _sample_page(group):
    """Use actual pixels, not a dark filmstrip that small writers mistake for scenery."""
    from PIL import Image

    images = [f.image for f in group]
    n = len(images)
    w, h = images[0].size
    if any(image.size != (w,h) for image in images):
        # An adaptive stream can change aspect ratio mid-clip. Never stretch
        # or crop its contents just to make the filmstrip uniform.
        columns = min(3, math.ceil(math.sqrt(n)))
        return (np.asarray(_contact_sheet(group, "clip"), dtype=np.uint8)[None],
                dict(rows=math.ceil(n/columns), columns=columns, frames=n, annotated=True))
    # Use complete rows only (including prime sample counts) in chronological
    # order. Keep the old per-tile pixel budget and bound either dimension.
    columns = min((c for c in range(1,n+1) if n%c==0),
                  key=lambda c: abs(math.log((w*c)/(h*(n//c)))))
    rows = n//columns
    scale = min(1., math.sqrt(90000/(w*h)), 1200/(w*columns), 1200/(h*rows))
    if scale < 1:
        w, h = max(1,int(w*scale)), max(1,int(h*scale))
        images = [image.resize((w,h),Image.Resampling.LANCZOS) for image in images]
    tiles = np.stack([np.asarray(image,dtype=np.uint8) for image in images])
    sheet = tiles.reshape(rows,columns,h,w,3).transpose(0,2,1,3,4).reshape(1,rows*h,columns*w,3)
    return sheet, dict(rows=rows, columns=columns, frames=n, annotated=False)


def _sample_pages(sent, pages, individual):
    # Prefer independent, time-labelled views when the local context permits.
    # Adjacent *identical* samples can share one image; a later return to the
    # same frame after a change must remain a separate event in the sequence.
    if individual and pages > 1:
        runs = []
        previous = None
        for frame in sent:
            pixels = np.asarray(frame.image)
            if previous is None or not np.array_equal(previous, pixels):
                runs.append([])
            runs[-1].append(frame)
            previous = pixels
        if len(runs) <= pages:
            output = []
            for group in runs:
                page, layout = _sample_page(group[:1])
                layout["sample_times"] = [round(frame.timestamp,4) for frame in group]
                output.append((page,layout))
            return output
    return [_sample_page(group) for group in _balanced_chunks(sent, math.ceil(len(sent)/9))]


def sample_clip(video, fps, pages, *, individual=False):
    """Decode only the active timeline. Include the first and final valid frames.
    Use both sides of large sampled visual changes as *candidates*, not true cuts.
    """
    import av

    start, duration = _video_window(video)
    if duration > 300:
        raise ValueError("分析视频每次最多 300 秒，请先选定片段。")
    source = _stream_source(video)
    position = None
    if hasattr(source, "tell") and hasattr(source, "seek"):
        with suppress(OSError, ValueError):
            position = source.tell()
            source.seek(0)
    frames = []
    fallback = False
    last, last_time = None, None
    # Bounded memory even for a long high-frame-rate input.
    interval = max(1/float(number(fps, .25, 8, "video fps")), duration/180)
    target = 0
    try:
        with av.open(source) as reader:
            stream = next((s for s in reader.streams if s.type == "video"), None)
            if stream is None:
                raise ValueError("VIDEO input does not contain video frames.")
            # Media containers can start their PTS well after zero. Comfy trim
            # offsets are relative to the clip, not absolute stream timestamps.
            origin = float((stream.start_time or 0) * stream.time_base) if stream.time_base else 0
            if start > 3 and stream.time_base:
                with suppress(OSError, ValueError):
                    reader.seek(int((origin+start)/stream.time_base), stream=stream, backward=True)
            for index, frame in enumerate(reader.decode(stream)):
                if frame.time is None:
                    fallback = True
                    if not stream.average_rate:
                        raise ValueError("VIDEO 缺少可用时间信息。")
                    stamp = index / float(stream.average_rate)
                else:
                    stamp = float(frame.time)-origin
                t = stamp-start
                if t < -1e-6:
                    continue
                if t >= duration-1e-8:
                    break
                last, last_time = frame, max(0, t)
                if t+1e-6 >= target and len(frames) < 181:
                    frames.append(SampledFrame(last_time, _thumbnail(frame)))
                    target = t+interval-1e-6
            if last is not None and (not frames or last_time > frames[-1].timestamp+1e-6):
                frames.append(SampledFrame(last_time, _thumbnail(last)))
    finally:
        if position is not None:
            with suppress(OSError, ValueError):
                source.seek(position)
    if not frames:
        raise ValueError("视频区间未解出画面，请检查首尾与时间戳。")
    signatures = [np.asarray(f.image.resize((24, 14)), dtype=np.float32) for f in frames]
    diffs = [float(np.mean(np.abs(a-b))) for a, b in zip(signatures, signatures[1:])]
    # A short clip may change substantially on *every* sample. The median
    # alone would then put the detection threshold above even a full cut.
    threshold = min(96, max(27, 2.2 * float(np.median(diffs)))) if diffs else 27
    limit = min(len(frames), max(1, pages)*9)
    chosen = {0, len(frames)-1}
    changes = sorted((i for i,d in enumerate(diffs) if d>=threshold), key=lambda i: -diffs[i])
    for i in changes[:max(1, limit//4)]:
        chosen.update((i, i+1))
    while len(chosen) < limit:
        # Fill the largest unseen temporal gaps, not just the first few seconds.
        remaining = (i for i in range(len(frames)) if i not in chosen)
        chosen.add(max(remaining, key=lambda i: min(abs(frames[i].timestamp-frames[j].timestamp) for j in chosen)))
    # The reservation above controls frame selection, not which changes
    # can be reported. Count every strong adjacent pair actually provided.
    pairs = [[round(frames[j].timestamp, 4) for j in (i,i+1)]
             for i in changes if i in chosen and i+1 in chosen]
    sent = [frames[i] for i in sorted(chosen)]
    timestamps = [round(x.timestamp, 4) for x in sent]
    # Numeric anchors are derived from the thumbnail pixels, not a model's
    # interpretation of small timestamp labels. Do not imply continuous coverage.
    anchors = (set(timestamps) if len(sent)<=12 else
               {timestamps[0], timestamps[-1], *(v for pair in pairs[:6] for v in pair)})
    mean_rgb = [[t, *np.rint(np.asarray(f.image).mean(axis=(0, 1))).astype(int).tolist()]
                for t, f in zip(timestamps, sent) if t in anchors]
    pages_with_layout = _sample_pages(sent, pages, individual)
    sheets = [page for page, _ in pages_with_layout]
    report = {"start": round(start, 4), "duration": round(duration, 4), "time_source": "fps_fallback" if fallback else "PTS",
              "samples": timestamps, "possible_cut_intervals": sorted(pairs), "continuous_coverage": False,
              "sample_time_mean_rgb": mean_rgb, "sample_layout": [layout for _,layout in pages_with_layout],
              "largest_gap": round(max((b-a for a, b in zip(timestamps, timestamps[1:])), default=0), 5)}
    if all((np.ptp(np.asarray(f.image), axis=(0,1)) <= 3).all() for f in sent):
        report["spatially_uniform_samples"] = True
    return sheets, report


def assets_for(v, task, loaded, report, *, local, strata, offline, capacity):
    """Return a neutral plan. Every upload decision is resolved before encoding anything."""
    from . import nodes as host
    policy = field(v, "media_policy", "visual", ("visual", "description_only", "original_video"))
    use_visual = policy != "description_only" and not offline
    remote = not local and not offline
    if strata:
        from .strata_provider import require_strata_run
        remote = urlsplit(require_strata_run().settings.url).hostname not in ("localhost", "127.0.0.1", "::1")
    if (use_visual and remote and any(b["kind"] != "audio" for b in task["bindings"])
            and v.get("allow_cloud_media") is not True):
        raise ValueError("未授权发送画面。请选仅说明 / 本地 GGUF，或明确允许向当前云端写词渠道发送素材。")
    original = policy == "original_video" and "reference_video" in loaded and use_visual
    if original and (v["api_mode"] not in (host.AI_WORKSHOP_API_MODE, host.SEEDANCE_API_MODE)
                     or v.get("allow_cloud_media") is not True):
        raise ValueError("原片（可能含声）仅可显式授权给支持视频的写词渠道；其他请用抽帧。")
    evidence = report["media_evidence"]
    described = bool((v.get("reference_context") or "").strip())
    assets = []
    images = sum(b["kind"] == "image" for b in task["bindings"])
    for b in task["bindings"]:
        slot = b["slot"]
        if b["kind"] == "audio":
            evidence[slot] = "local_energy_only" if report["sound"]["measured"] else "unread"
            continue
        if not use_visual:
            evidence[slot] = "description_only" if described or b["role"] not in ("", slot) else "unread"
            continue
        clip = b["kind"] == "video"
        if clip and not original and not strata:
            sheets, metadata = sample_clip(loaded[slot], v.get("local_video_sample_fps", 2),
                                           max(1, min(5, capacity-images)), individual=local)
            report["video_samples"] = metadata
            evidence[slot] = "timestamped_samples_not_audio"
            for i, sheet in enumerate(sheets, 1):
                times = metadata["sample_layout"][i-1].get("sample_times")
                note = (f"one view at sample time(s) {times} s" if times else
                        "sampled frames in reading order, not a collage or border to draw")
                assets.append({"kind": "image", "label": f"reference_video page {i}/{len(sheets)}; "+note,
                               "role": "analysis", "value": sheet})
            continue
        evidence[slot] = ("original_video_with_possible_audio" if original else "strata_sampled_frames") if clip else "image"
        assets.append({"kind": b["kind"], "label": slot, "value": loaded[slot], "role": b["input_role"]})
    # The writer sees original_prompt only for analysis or revision. An old,
    # hidden script or audio timing alone cannot describe unseen footage.
    script = bool((v.get("original_prompt") or "").strip())
    if task["operation"] == "reconstruct" and not (assets or described):
        raise ValueError("拆片写词没有读到画面。请用抽帧，或在「参考素材说明」中写明可见内容。")
    if task["operation"] == "analyze" and not (assets or report["sound"]["measured"] or script or described):
        raise ValueError("分析需要可读取的画面、实测节拍、原稿或说明，不能仅凭未读取绑定推断内容。")
    if original:
        report["warnings"].append("writer_receives_original_video_with_possible_audio")
    if use_visual and assets:
        report["warnings"].append("writer_evidence_not_proof_of_understanding")
    if not use_visual and (images or "reference_video" in loaded):
        report["warnings"].append("no_visual_inspection")
    return assets
