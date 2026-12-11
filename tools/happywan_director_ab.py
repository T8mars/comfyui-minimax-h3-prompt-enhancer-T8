"""Offline writing-LLM acceptance, never queues video generation. Human reviewers use blind-cards.json."""
from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.util
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMFY = ROOT.parents[1]
CASES = (
    ("restrained", "近景，女人眼眶有泪，轻声对妹妹说“没事”。只说这一次，吐字清楚，禁哭腔。", "tudou", ["没事"]),
    ("joy", "中景，男孩收到录取通知书，开心得跳起来，允许热烈外放。他挥动通知书给家人看，不说话。", "strong", []),
    ("duo", "固定双人中景，甲轻声对乙说“等我”。乙不说话，抬眼看甲又低头继续缝纽扣。两人反应不同。", "tudou", ["等我"]),
    ("back", "固定背面全景。一人背对镜头，收到消息后静站，始终不转身，不切镜，不发声。", "extreme", []),
    ("machine", "无脸机械单独出镜：机械臂把方块从左边托盘移到右边。无人物，无拟人，无对白。", "strong", []),
    ("edit", "只把原片中桌上的蓝杯换成白杯，保持原机位、构图、背景与原声；不添加人物、字幕或音效。", "extreme", []),
    ("voiceover", "夜街橱窗，招牌逐字显示“照常营业”。画外女声只说“明天见”，镜内路人不说话，不加字幕。", "tudou", ["照常营业","明天见"]),
    ("carry", "两段同一场景。甲一直握着旧信封。第一段收信后的失落还未平复。第二段从余态开始，甲稳住肩背把信封放上桌。不要突然笑或重置表情；无对白。", "extreme", []),
)
RUBRIC = ["锁词/说话人/可见字/声音许可", "编辑范围/机位/镜数/身份/无新角色",
          "可见姿态/口型互斥", "有依据的反应与余态/避免过演",
          "结论（A较好/B较好/无意义差异/不可判定，给两边例证）"]


def write(path, data):
    path.with_suffix(".tmp").write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    path.with_suffix(".tmp").replace(path)


def digest_file(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def fixture(out):
    import av
    from PIL import Image, ImageDraw
    target = out / "source-blue-cup.mp4"
    if target.exists():
        return target
    im=Image.new("RGB",(480,320),"#e0d4bf")
    pen=ImageDraw.Draw(im)
    pen.rectangle((0,190,480,320),fill="#9b7a5b")
    pen.ellipse((257,129,303,168),outline="#246bb3",width=7)
    pen.rounded_rectangle((196,119,267,197),radius=9,fill="#246bb3")
    pen.ellipse((197,115,266,129),fill="#16416c")
    with av.open(str(target),mode="w") as clip:
        stream=clip.add_stream("libx264",rate=24)
        stream.width,stream.height,stream.pix_fmt=480,320,"yuv420p"
        for _ in range(72):
            for pkt in stream.encode(av.VideoFrame.from_image(im)):
                clip.mux(pkt)
        for pkt in stream.encode():
            clip.mux(pkt)
    return target


def load():
    sys.path.insert(0,str(COMFY))
    import folder_paths
    from utils.extra_config import load_extra_path_config
    if (COMFY/"extra_model_paths.yaml").is_file():
        load_extra_path_config(str(COMFY/"extra_model_paths.yaml"))
    name="_happywan_ab_package"
    spec=importlib.util.spec_from_file_location(name,ROOT/"__init__.py",submodule_search_locations=[str(ROOT)])
    package=importlib.util.module_from_spec(spec)
    sys.modules[name]=package
    spec.loader.exec_module(package)
    return tuple(importlib.import_module(name+"."+key) for key in ("happywan_runtime","happywan_director","local_qwen_runtime"))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--model",required=True,help="Exact installed GGUF filename or qualified model identifier.")
    p.add_argument("--run",action="store_true",help="Actually run 16 local LLM generations; default writes only frozen protocol and fixture.")
    p.add_argument("--retry-failed",action="store_true",help="Record a separate attempt for failed rows only, never erase the first one.")
    p.add_argument("--replay",action="store_true",help="Run the current output contract on saved raw LLM bytes only; zero new inference.")
    p.add_argument("--seed",type=int,default=7531)
    p.add_argument("--quality", choices=("check","repair"),default="check",
                   help="Use the same quality policy for both arms. Repair allows one extra local call.")
    p.add_argument("--case",choices=[row[0] for row in CASES],action="append",help="Run selected pairs only.")
    args=p.parse_args()
    out=args.output.resolve()
    if out == ROOT or ROOT in out.parents:
        p.error("Use an evidence directory outside the source checkout.")
    out.mkdir(parents=True,exist_ok=True)
    clip=fixture(out)
    manifest={"cases":CASES,"model":args.model,"seed":args.seed,"editor_fixture_sha256":digest_file(clip),
              "context":16384,"max_tokens":3072,"quality":args.quality,"review":RUBRIC,"video_generation_calls":0}
    if (out/"protocol.json").exists():
        if json.loads((out/"protocol.json").read_text(encoding="utf-8")) != json.loads(json.dumps(manifest)):
            p.error("Protocol differs. Use a new output directory.")
    else:
        write(out/"protocol.json",manifest)
    if args.run and args.replay:
        p.error("Choose actual inference or raw-response replay, not both.")
    if not (args.run or args.replay):
        print("Prepared 8 paired briefs and a real 3s/24fps editor fixture; no inference.",flush=True)
        return
    rt,d,lr=load()
    from comfy_api.latest import VideoFromFile
    video=VideoFromFile(str(clip))
    modes={"tudou":d.perf.PERFORMANCE_TUDOU,"strong":d.perf.PERFORMANCE_STRONG,"extreme":d.perf.PERFORMANCE_EXTREME}
    turns=out/"attempts.json"
    attempts=json.loads(turns.read_text(encoding="utf-8")) if turns.exists() else {}
    key,blind,replayed={},[],{}
    capture=[]
    # Read-only observer: record the return value of the real LLM; no response
    # replacement/payment/video service, and the native contract still decides success.
    setup = rt.setup_completion
    def observe(*args, **kwargs):
        complete,messages = setup(*args, **kwargs)
        def recording(msg, repair):
            raw=complete(msg,repair)
            capture.append(dict(kind="repair" if repair else "generation",raw=raw))
            return raw
        return recording,messages
    rt.setup_completion=observe
    implementation={n:digest_file(ROOT/n) for n in
                    ("happywan_runtime.py","happywan_contract.py","happywan_director.py")}
    for index,(case,brief,strategy,locks) in enumerate(CASES):
        # Do not leave presentation order correlated with the active variant.
        swapped=bool(hashlib.sha256((str(args.seed)+":"+case).encode()).digest()[0]&1)
        card={"case":case,"brief":brief}
        for arm,mode in (("off",d.perf.PERFORMANCE_OFF),("strategy",modes[strategy])):
            slot=case+"/"+arm
            old=attempts.get(slot,[])
            wanted = not args.case or case in args.case
            if wanted and (args.replay or not old or (not old[-1]["ok"] and args.retry_failed)):
                settings=dict(prompt=brief, locked_text="\n".join(locks), task_type="text",
                    output_language="中文",director_profile="basic",quality_mode=args.quality,performance_mode=mode,
                    api_mode=rt.LOCAL_QWEN_API_MODE,local_model=args.model,local_context_size=16384,local_max_tokens=3072,
                    local_think_mode=lr.LOCAL_THINK_OFF,local_unload_policy=lr.LOCAL_KEEP_WARM,seed=args.seed,
                    rewrite_mode="balanced",duration_seconds=50 if case=="carry" else 6,shot_count=0,
                    active_part=2 if case=="carry" else 1,media_policy="description_only",allow_cloud_media=False)
                if case=="edit":
                    settings.update(task_type="edit",duration_seconds=-1,source_video=video,
                                    reference_context="原视频是固定机位拍摄的蓝色杯子，只有桌面和米色背景；无字幕、无人物、无音轨。")
                if args.replay:
                    task=rt.contract.prepare_task(settings,{},{},{}, source_video=settings.get("source_video"))
                    for index_attempt,attempt in enumerate(old):
                        for raw in attempt.get("returned_messages",[]):
                            raw_text=raw["raw"]
                            entry={"initial_ok":attempt["ok"],"initial_error":attempt.get("error"),
                                   "attempt":index_attempt,"kind":raw["kind"],"sha256":hashlib.sha256(raw_text.encode()).hexdigest()}
                            try:
                                result=rt.contract.build_outputs(task,raw_text,{})
                                entry.update(accepted=True,text=result[0],warnings=json.loads(result[4])["warnings"])
                            except rt.contract.ContractError as e:
                                entry.update(accepted=False,error=str(e))
                            replayed.setdefault(slot,[]).append(entry)
                    continue
                capture.clear()
                before=time.monotonic()
                try:
                    result=rt.generate(settings)
                    report=json.loads(result[4]); segments=json.loads(result[3])["segments"]
                    assert report["video_generation_calls"]==0 and report["generation_calls"]==1
                    row={"ok":True,"text":result[0],"segments":segments,"report":report,
                         "verbatim_locks":{word:result[0].count(word) for word in locks}}
                except Exception as err:
                    row={"ok":False,"error_type":type(err).__name__,"error":str(err)}
                row["elapsed_s"]=round(time.monotonic()-before,2)
                row["returned_messages"]=list(capture)
                row["source_sha256"]=implementation
                old.append(row); attempts[slot]=old
                write(turns,attempts)
                print(f"{index+1}/8 {case}/{arm}: {row['ok']} ({row['elapsed_s']}s)",flush=True)
            row=old[-1] if old else {}
            letter="BA"[swapped] if arm=="off" else "AB"[swapped]
            key[case+"/"+letter]=arm
            card[letter]=row.get("text") or ("[未产生可交付文本]" if old else "[待运行]")
        if args.replay:
            continue
        blind.append(card)
        write(out/"blind-cards.json", {"rubric":RUBRIC,"cards":blind})
        write(out/"reviewer-key.json",key)
    if args.replay:
        receipt={"source_sha256":implementation,"generation_calls":0,"arms":replayed}
        write(out/"contract-replay.json",receipt)
        print("Replayed",len(replayed),"arms (0 model calls); see contract-replay.json.")
        return
    failures=sum(not history[-1]["ok"] for history in attempts.values())
    print(f"{len(attempts)} arms; {failures} unresolved errors. Compare blind cards before opening the key.",flush=True)
    if failures:
        raise SystemExit(2)

if __name__=="__main__":
    main()
