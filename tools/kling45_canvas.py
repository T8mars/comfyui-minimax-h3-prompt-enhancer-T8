"""Native ComfyUI frontend workflow fixtures for the Kling 4.5 writing node.

--check is offline and has no optional dependencies. --url requires Playwright
and an *isolated loopback* ComfyUI with this checkout installed. It uses a
fresh browser profile and never queues any workflow or uploads media.
"""
from __future__ import annotations

import argparse
import json
import re
import uuid
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "example_workflows"
NODE = "Kling45PromptEnhancerT8"
STATE = "t8_kling45_widgets_v1"
CASES = {
    "text": ("一镜到底 · One take", "雨刚停，纸船顺着青石街边的水沟漂过落叶，在一双黄色雨靴前停住。始终贴着水面，不加文字。",
             dict(task_type="text", duration_seconds=8, shot_count=1, total_chars=175)),
    "frames": ("首尾帧 · Keyframes", "一面红色半透明幕布，蓝色背光沿布面从左向右推进，最后蓝色完全覆盖画面。固定机位，无文字。",
               dict(task_type="first_last", duration_seconds=6, shot_count=1, target_channel="comfy")),
    "reference": ("双图定色 · Two references", "用两张色卡分别确定两艘小纸船的颜色，保持红船在左、蓝船在右，平行漂过石桥的影子。",
                  dict(task_type="reference", duration_seconds=9, shot_count=2, target_channel="api",
                       image_roles="image1:只取左侧纸船的红色\nimage2:只取右侧纸船的蓝色")),
    "laundry45": ("45 秒六镜 · Six shots", "深夜洗衣店，店员在关灯前收回手，给迟到的人留一盏灯。大雨中一双白鞋跨进门，最后落回湿漉漉的门口。纪实，不露脸，无旁白，不加字。",
                  dict(task_type="text", duration_seconds=45, shot_count=6, total_chars=850, director_profile="subtle",
                       cut_times="6,13,21,28,38", sound_mode="native")),
    "mv60": ("45 秒六十镜 · Music video", "女舞者独自跳 KPOP，冷青色练舞室。脚步从慢到快，副歌加强转身和手臂动作，最后停在黑色地板中间。保持动作清晰，切点跟随乐句。",
             dict(task_type="text", duration_seconds=45, shot_count=60, total_chars=3500, director_profile="mv",
                  bpm=120, sound_mode="master", quality_mode="repair", beat_offset=0, seed=114)),
    "revise": ("只改第 4–6 秒 · Local revision", "只修正钥匙从女孩右手交给老人的过程。保留两侧镜头、原台词和环境，避免物体跳变。",
               dict(task_type="revise", duration_seconds=9, shot_count=0, edit_range="4–6",
                    original_prompt="0–4秒：女孩在车站长凳旁站定，轻声说“拿好”。\n4–6秒：钥匙突然到了老人手里。\n6–9秒：老人握住钥匙走向门口。",
                    locked_text="拿好", rewrite_mode="faithful")),
    "segments": ("两段交接 · Two-part plan", "全片两段。第一段：天还没亮，修船师傅推开木门，推一艘小艇到水边。第二段：沿着同一方向继续推船，船头入水，第一缕晨光落在水面。",
                 dict(task_type="text", duration_seconds=60, split_mode="segments", prompt_count=2, active_part=1,
                      shot_count=4, total_chars=900, sound_mode="native")),
    "story": ("整片时间稿 · Timed story",
              "0–9秒：信差托住随风摇摆的邮袋。\n9–25秒：桥面升起，最后一班船解缆。\n"
              "25–40秒：她从信袋抽出旧哨子，朝船尾吹响。\n40–58秒：听到哨声，船夫撑住桥墩，把船推回码头。\n"
              "58–70秒：信差把信递进等候的手，口袋里的哨子停住摇摆。",
              dict(task_type="text", duration_seconds=70, split_mode="story", shot_count=0, active_part=2,
                   prompt_count=0, target_channel="zzai", api_mode="T8 Offline")),
    "longstory": ("90 秒故事 · Story director",
                  "山村露天电影开场前，放映员发现唯一的胶片断了。雨越下越大，迟到的孩子攥着一小段透明胶带。"
                  "放映员得想办法让电影放下去，唯一能粘住胶片的就是孩子手里这一小段胶带。"
                  "结尾银幕亮起，光落回孩子摊开的空手心。写实克制，只听雨声、动作声与放映机声，无对白、旁白、字幕或配乐。",
                  dict(task_type="text", duration_seconds=90, split_mode="story", prompt_count=3, active_part=1,
                       shot_count=4, director_profile="subtle", quality_mode="repair")),
}
STEMS = tuple("kling45_"+case+"_example" for case in CASES)


def portable(workflow, case):
    """Use the receiver's models, projector, local paths and recovery identity."""
    graph = json.loads(json.dumps(workflow))
    graph["id"] = str(uuid.uuid5(uuid.NAMESPACE_URL, "urn:t8:kling45:1:"+case))
    graph["extra"] = {"ds": {"scale": .82, "offset": [40, 6]}}
    for n in graph["nodes"]:
        n["properties"] = {"Node name for S&R": n["type"]}
        n.pop("widgets_values_named", None)
        for port in [*n.get("inputs", []), *n.get("outputs", [])]:
            for attr in ("localized_name", "label"):
                port.pop(attr, None)
        if n["type"] == NODE:
            keep = dict(CASES[case][2])
            n["properties"][STATE] = keep
            n["widgets_values_named"] = dict(keep)
            n["widgets_values"] = []
        if n["type"] == "T8ShowText":
            n["widgets_values"] = []
    return graph


def check(folder=EXAMPLES):
    if {p.stem for p in folder.glob("kling45*.json")} != set(STEMS):
        raise ValueError("Missing or unexpected Kling 4.5 native examples")
    for case, stem in zip(CASES, STEMS):
        raw = (folder/(stem+".json")).read_text("utf8")
        if re.search(r"(?i)(?:[a-z]:[\\/]{2}|\.gguf|Bearer |t8_completion_|api_key=|data:image/)", raw):
            raise ValueError("Non-portable workflow: "+stem)
        graph = json.loads(raw)
        rows = graph["nodes"]
        if any(n["type"] not in {NODE, "T8PromptText", "T8ShowText", "EmptyImage"} or n.get("mode") for n in rows):
            raise ValueError("The writing examples must not contain paid, disabled, or unrecognized nodes.")
        by_id = {str(n["id"]): n for n in rows}
        n, = [n for n in rows if n["type"] == NODE]
        p, = [n for n in rows if n["type"] == "T8PromptText"]
        sink, = [n for n in rows if n["type"] == "T8ShowText"]
        if p["widgets_values"][0] != CASES[case][1] or n["properties"][STATE] != CASES[case][2]:
            raise ValueError("Fixture inputs changed: "+stem)
        if n["widgets_values_named"] != n["properties"][STATE] or n["widgets_values"] or len(n["outputs"]) != 5:
            raise ValueError("Invalid portable settings for "+stem)
        sources = {}
        for i, src, port, dst, target, kind in graph["links"]:
            start, end = by_id[str(src)], by_id[str(dst)]
            inp = end["inputs"][target]
            if inp["link"] != i or i not in start["outputs"][port]["links"] or kind != inp["type"]:
                raise ValueError("Broken link: "+stem)
            sources[inp["name"]] = start["type"], port
        expected = {"prompt": ("T8PromptText", 0), "text": (NODE, 0)}
        if case in ("frames", "reference"):
            pins = ("first_frame", "last_frame") if case == "frames" else ("reference_images.image1", "reference_images.image2")
            expected.update({pin: ("EmptyImage", 0) for pin in pins})
        if sources != expected or len(graph["links"]) != len(expected):
            raise ValueError("Incorrect endpoints or preview link: "+stem)
        if not (folder/(stem+".jpg")).read_bytes().startswith(b"\xff\xd8\xff"):
            raise ValueError("Missing native screenshot: "+stem)
    return len(STEMS)


def capture(page, folder, case):
    js = Path(__file__).with_name("kling45_canvas_fixture.js").read_text("utf8")
    title, brief, settings = CASES[case]
    setup = dict(case=case, title=title, brief=brief, settings=settings)
    original = page.evaluate(js, setup)
    graph = portable(original, case)
    for _ in range(2):
        current = page.evaluate(js, {**setup, "reload": graph})
        graph = portable(current, case)
    stem = "kling45_"+case+"_example"
    (folder/(stem+".json")).write_text(json.dumps(graph, ensure_ascii=False, indent=2)+"\n", encoding="utf8")
    height = 710 if settings.get("split_mode") == "story" else 929
    page.screenshot(path=str(folder/(stem+".jpg")), type="jpeg", quality=90,
                    clip=dict(x=76, y=90, width=1430, height=height))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    p.add_argument("--url", help="Temporary test server, not your normal working instance")
    p.add_argument("--output", type=Path, default=EXAMPLES)
    p.add_argument("--chrome")
    args = p.parse_args()
    if args.url and not args.check:
        u = urlsplit(args.url)
        if u.scheme != "http" or u.hostname not in ("127.0.0.1", "::1") or u.username or u.password or u.query or u.fragment or u.path not in ("", "/"):
            p.error("Use a plain isolated loopback origin")
        from playwright.sync_api import sync_playwright
        base = args.url.rstrip("/")
        args.output.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, executable_path=args.chrome)
            try:
                page = browser.new_page(viewport={"width": 1600, "height": 1160}, device_scale_factor=1)
                page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base+"/") and not (
                    r.request.method == "POST" and r.request.url.endswith("/prompt")) else r.abort())
                errors = []
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.goto(base, wait_until="domcontentloaded")
                page.wait_for_function("!!globalThis.LiteGraph?.registered_node_types?.Kling45PromptEnhancerT8 && !document.getElementById('splash-loader')", timeout=90000)
                page.wait_for_timeout(1000)
                page.keyboard.press("Escape")
                for case in CASES:
                    capture(page, args.output, case)
                    print("Reloaded twice:", case, flush=True)
                if errors:
                    raise RuntimeError(errors)
            finally:
                browser.close()
    print(f"{check(args.output)} Kling 4.5 native text-preview workflows OK")


if __name__ == "__main__":
    main()
