"""Exercise the real native Comfy frontend on an owned local server.

Requires the optional Playwright development dependency and a local Chrome.
Only the example builder writes into the checkout. No paid video is requested.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import uuid
import contextlib
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "example_workflows"
CASES = ("text", "image", "reference", "edit", "extend", "drama85")


@contextlib.contextmanager
def local_replay(path, fixture_writer=False):
    if path is None and not fixture_writer:
        yield {"url":None, "calls":0}
        return
    sample=None
    if path:
        record=json.loads(Path(path).read_text(encoding="utf-8"))
        sample=next(x["run"]["segments"] for x in record if x.get("run", {}).get("report", {}).get("segment_count")==2)
    state = {"calls":0}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass
        def do_POST(self):
            if self.path!="/v1/chat/completions" or self.headers.get("Authorization")!="Bearer offline-test-placeholder":
                self.send_error(403);return
            request=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if request.get("model")!="t8-happywan-offline-replay":
                self.send_error(400);return
            state["calls"]+=1
            answer=sample
            if fixture_writer:
                # The transport appends an out-of-band textual media-evidence note.
                payload,_=json.JSONDecoder().raw_decode(request["messages"][1]["content"])
                refs=payload["bindings"]
                if payload["mode"]=="reference" and [b["slot"] for b in refs]==["image1","image3"]:
                    prompt=f'参考 {refs[0]["ref"]} 的主体与 {refs[1]["ref"]} 的场景，镜头缓慢靠近，然后停稳。'
                elif payload["mode"]=="extend_forward" and [b["slot"] for b in refs]==["source_video"]:
                    prompt=f'从 {refs[0]["ref"]} 的末帧向后续写：保持主体与空间位置，镜头缓慢拉远后停住。'
                else:
                    self.send_error(422);return
                answer={"segments":[{"prompt":prompt,"handoff":""}]}
            txt=json.dumps(answer,ensure_ascii=False)
            chunks=[{"choices":[{"delta":{"content":txt},"finish_reason":None}]},{"choices":[{"delta":{},"finish_reason":"stop"}]}]
            if request.get("stream"):
                body=("".join("data: "+json.dumps(x,ensure_ascii=False)+"\n\n" for x in chunks)+"data: [DONE]\n\n").encode()
                content_type="text/event-stream"
            else:
                body=json.dumps({"choices":[{"message":{"role":"assistant","content":txt},"finish_reason":"stop"}]},ensure_ascii=False).encode()
                content_type="application/json"
            self.send_response(200);self.send_header("Content-Type",content_type);self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
        th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
        state["url"]=f"http://127.0.0.1:{server.server_port}/v1"
        try: yield state
        finally: server.shutdown();th.join()


def portable(workflow, case):
    workflow = json.loads(json.dumps(workflow, ensure_ascii=False))
    workflow["id"] = str(uuid.uuid5(uuid.NAMESPACE_URL, "urn:t8:happywan:1:" + case))
    # Do not copy the author's workspace metadata. Supply an intentional
    # readably zoomed camera; otherwise native Import can fit at 0.43 and
    # LiteGraph culls *all* labels even though the graph is correct.
    workflow["extra"]={"ds":{"scale":0.73 if case=="drama85" else 0.66,"offset":[65,36]}}
    for n in workflow["nodes"]:
        props = n.get("properties", {})
        # Saved examples must start with a new owner/slot per installation, have
        # no user's local model identifier, credentials, private paths or previews.
        if n["type"] == "HappyWanPromptEnhancerT8":
            state = props["t8_happywan_widgets_v1"]
            keep = {k: v for k, v in state.items() if k in
                    {"task_type", "director_profile", "duration_seconds", "active_part",
                     "include_delivery_plan", "media_policy", "target_chars"}}
            n["widgets_values"] = []
            n["widgets_values_named"] = keep
            n["properties"] = {"Node name for S&R": n["type"], "t8_happywan_widgets_v1": dict(keep)}
        elif n["type"] == "T8ShowText":
            n["widgets_values"] = []
        elif n["type"] in {"LoadImage", "LoadVideo"}:
            n["title"] = "选择自己的参考图片 / Choose an image" if n["type"] == "LoadImage" else "选择自己的源视频 / Choose a video"
        for k in ("localized_name",):
            for pin in [*n.get("inputs", []), *n.get("outputs", [])]:
                pin.pop(k, None)
    return workflow


def main():
    from playwright.sync_api import sync_playwright
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--url", required=True)
    p.add_argument("--evidence", required=True, type=Path)
    p.add_argument("--write-examples", action="store_true")
    p.add_argument("--case", choices=CASES, action="append")
    p.add_argument("--audit", action="store_true", help="Exercise Standard/Prime switching, Advanced layout and named state without submitting jobs.")
    p.add_argument("--run", action="store_true", help="Run only the local GGUF enhancer through the native canvas preview")
    p.add_argument("--restore", action="store_true", help="After a normal run, test the native restore button and compare the original five outputs")
    p.add_argument("--replay-from", type=Path, help="Play back a recorded two-part answer via a local fixture instead of running the GGUF")
    p.add_argument("--fixture-writer",action="store_true",help="Use a loopback-only deterministic writer for sparse references and forward extension, not model quality.")
    p.add_argument("--observe-media",action="store_true",help="On local GGUF QA only, opt into frame observation instead of the example's description-only default")
    p.add_argument("--select", action="store_true", help="For drama85, use the native cached-part selector and inspect part 2")
    p.add_argument("--browser", default=os.getenv("CHROME_BIN") or shutil.which("google-chrome") or r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    args = p.parse_args()
    if urlsplit(args.url).hostname not in {"127.0.0.1", "::1", "localhost"}:
        p.error("Use an owned loopback ComfyUI test instance.")
    args.evidence.mkdir(parents=True, exist_ok=True)
    helper = Path(__file__).with_name("happywan_canvas_fixture.js").read_text(encoding="utf-8")
    if args.replay_from and (not args.run or args.case!=["drama85"]):p.error("Replay requires --run --case drama85")
    if args.fixture_writer and (args.replay_from or not args.run or not args.case or set(args.case)-{"reference","extend"}):
        p.error("--fixture-writer applies to --run with explicit reference/extend cases only")
    if args.observe_media and (not args.run or args.fixture_writer or args.replay_from):p.error("--observe-media requires real local GGUF")
    with local_replay(args.replay_from,args.fixture_writer) as fixture, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.browser, headless=True,
                                     args=["--disable-gpu", "--disable-dev-shm-usage", "--disable-background-timer-throttling", "--disable-renderer-backgrounding"])
        page = browser.new_page(viewport={"width": 1720, "height": 1250}, device_scale_factor=1)
        page.context.grant_permissions(["clipboard-read","clipboard-write"],origin=args.url)
        page.on("pageerror", lambda e: print("Browser:", str(e)[:300], file=sys.stderr))
        page.goto(args.url, wait_until="domcontentloaded")
        page.wait_for_function("!!globalThis.LiteGraph?.registered_node_types?.HappyWanPromptEnhancerT8 && !document.getElementById('splash-loader')", timeout=90000)
        results = []
        for case in args.case or CASES:
            path = EXAMPLES / f"happywan_{case}_example.json"
            if args.write_examples:
                result = page.evaluate(helper, {"kind": case})
                example = portable(result["workflow"], case)
                # Validate the sanitized portable file *before* publishing it.
            else:
                example = json.loads(path.read_text(encoding="utf-8"))
            reopened = page.evaluate(helper, {"kind": case, "mode": "audit" if args.audit else "load", "graph": example})
            if args.write_examples:
                path.write_text(json.dumps(example, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            reopened.pop("workflow")
            print(case, reopened["task"], reopened["consumer"], "native reload + compiled link OK", flush=True)
            if args.run:
                test = Path(__file__).with_name("happywan_canvas_execute.js").read_text(encoding="utf-8")
                start_calls=fixture["calls"]
                def invoke(stage):
                    return page.evaluate(test,{"stage":stage,"kind":case,"replayUrl":fixture["url"],"sparseFixture":args.fixture_writer,"observeMedia":args.observe_media})
                ctx = invoke("prepare")
                # Physically activate the widget in the native canvas.
                page.mouse.click(ctx["x"], ctx["y"])
                page.wait_for_function("globalThis.t8HappyWanTest?.error || globalThis.t8HappyWanTest?.finished", timeout=600000)
                run = page.evaluate(test, {"stage": "result", "kind": case})
                reopened["run"] = run
                if not run["prompt"] or not run["safeTargets"]:
                    raise RuntimeError(f"Native queue failed for {case}: {run}")
                if args.observe_media and case in {"image","reference","edit","extend"}:
                    states=run["report"]["media_evidence"]
                    expected={"reference":{"image1":"image_observed"},"image":{"first_frame":"image_observed"},
                        "edit":{"source_video":"video_frames_sampled"},"extend":{"source_video":"video_frames_sampled"}}[case]
                    assert states==expected and run["report"]["visual_parts"]>=1 and not run["report"]["video_generation_calls"]
                if args.restore:
                    ctx = invoke("restore")
                    page.mouse.click(ctx["x"], ctx["y"])
                    page.wait_for_function("globalThis.t8HappyWanTest?.error || globalThis.t8HappyWanTest?.finished", timeout=90000)
                    restored = page.evaluate(test, {"stage": "result", "kind": case})
                    if restored != run:
                        raise RuntimeError("Recovery returned different outputs or different target isolation")
                    reopened["restored_five_original_outputs"] = True
                if args.select and case=="drama85":
                    ctx = invoke("select")
                    page.mouse.click(ctx["x"], ctx["y"])
                    page.wait_for_function("globalThis.t8HappyWanTest?.error || globalThis.t8HappyWanTest?.finished", timeout=90000)
                    part = page.evaluate(test, {"stage": "result", "kind": case})
                    if part["prompt"] == run["prompt"] or not part["safeTargets"] or part["settings"].get("duration")!=45:
                        raise RuntimeError(f"Cached segment selection mismatch: {part['settings']}")
                    reopened["cached_part_2"] = part
                reopened["result_actions"]=invoke("read_actions")
                if fixture["url"]:
                    assert fixture["calls"]-start_calls==1, "Restore/selection unexpectedly requested another completion"
                    reopened["replay_transport_calls"]=fixture["calls"]-start_calls
                    if args.fixture_writer:
                        binds=run["bindings"]["bindings"]
                        expected=[("image1",1),("image3",2)] if case=="reference" else [("source_video",1)]
                        assert [(b["slot"],b["index"]) for b in binds]==expected
                        assert run["report"]["video_generation_calls"]==0
                        reopened["transport"]="loopback deterministic writer; no actual model inference or video generation"
            page.screenshot(path=str(args.evidence / f"{case}.png"))
            results.append(reopened)
            (args.evidence / "canvas-results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        browser.close()


if __name__ == "__main__":
    main()
