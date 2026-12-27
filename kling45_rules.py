"""Original, scene-level direction plus optional, pinned author notes.

Only a server owner can install a private pack. A workflow can select a chapter,
never a file, directory, URL or executable. No private material goes to a network
writer (including a loopback gateway that might forward requests).
"""
from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path

if __package__:
    from . import kling45_focus as focus
else:
    import kling45_focus as focus

ROOT = Path(__file__).resolve().parent
PACK = ROOT / "runtime" / "kling45"
SOURCES = json.loads((ROOT / "kling45_sources.json").read_text(encoding="utf-8"))
INDEX = {i: name for a, b, name in SOURCES[0]["chapters"] for i in range(a, b+1)}

# Two distinct clues on the same beat. These are small, original interventions,
# not prompts, character templates, or a copy of a chapter library.
# (chapter, symptom, context, advice)
RULES = (
    (442, r"刻意|故意|编舞|舞步|deliberate", r"滑行|滑步|滑出|glide", "主动滑行要有预选的落点，降低重心制动，不要当作失足补救。"),
    (242, r"鞋底|落脚|支撑脚|脚底|foot", r"漂移|打滑|后滑|滑动|drift|slide", "承重瞬间给脚下一个静止参照，让躯干越过它后再抬脚。"),
    (518, r"停车|刹车|急刹|brak", r"乘客|背包|身体|惯性|passenger", "先见车外参照停下，再让身体和松动物件依次收住，别让车再次启动。"),
    (444, r"绳|链条|缆线|rope", r"拉紧|绷直|牵引|扯|taut|pull", "松弛量先被收尽，受力端再开始动；参考物交代移动距离。"),
    (514, r"最后一|仅剩|唯一一|last piece", r"伸手|两人|同时拿|reach", "让两只手在同一物件旁先后停顿，再交代谁让出，别复制物件。"),
    (362, r"交给|递给|交接|换手|转手|handoff|hand over", r"手|钥匙|信封|杯|刀|伞|key|object", "追踪唯一一件道具。短暂共同接触，再松开原持有者，下一镜核对归属。"),
    (354, r"扶人|扶住|接住她|接住他|搀扶|catch (?:her|him)", r"站稳|倒|重量|身体|balance", "接应者先有稳定支撑，再移交对方的重量；先缓冲再站稳。"),
    (363, r"袖口|袖子|衣角|sleeve", r"拉|拽|扯|pull", "先读布料张力和皱褶方向，再见手臂反应，不能隔空挪动身体。"),
    (513, r"低头|手上|手里|看清|notic", r"抬眼|抬头|改主意|停下|look up", "一处能看清的细节打断当前动作，视线转移，决定改变，再看手中物怎样处理。"),
    (494, r"偷看|偷瞄|窥看|glance", r"撞见|发现了|被看见|caught", "被察觉前留出偷看的方向，察觉后让正在做的事露出一次失误。"),
    (364, r"认出|辨认|recogniz", r"回头|转身|转头|turn", "先用目光认出，再带动头和肩，不把反应放到看清之前。"),
    (272, r"沉默|无言|默不作声|silence", r"犹豫|改变|松手|决定|decide", "把沉默前后同一动作的差异拍出来，用行为代替内心解释。"),
    (252, r"对视|目光交汇|eye contact", r"视线|错位|越肩|反打|eyeline", "先定相对站位与目标高度，再安排视线匹配；反打保留两人的左右关系。"),
    (254, r"人群|全场|群像|crowd", r"反应|回头|发现|察觉|react", "最近的人先感知，信息沿视线传播，边缘保留尚未反应的人。"),
    (163, r"观众|viewer", r"角色还不|主角不知|他没发现|unaware", "让观众从人物视野以外先看到线索，人物要等到可感知的触发才有反应。"),
    (249, r"悬念|伏笔|揭晓|泄底|reveal", r"道具|线索|秘密|谜底|clue", "首次露面有日常用途，第二次才改变意义；提前检查镜面和声音是否泄底。"),
    (522, r"脚印|地面|地砖|footprint", r"隐身|看不见|画外|invisible", "用分次出现的地面变化指明方向和重量，不提前揭露画外主体。"),
    (521, r"灯光|路灯|灯泡|lights?", r"晚半拍|依次|延迟|delay", "给同一光源序列留一点时差，最后的明暗变化必须影响观看顺序。"),
    (519, r"水花|水珠|splash", r"溅起|来源|方向|落水|impact", "先给接触面，水滴沿冲量方向抛出，回落后有可见湿痕。"),
    (212, r"身体|人物|衣袖|人|body|person", r"化烟|化成烟|变成烟|烟化|into smoke", "让材质逐步离开原轮廓，露出后方固定物，烟沿先前动势走，不能只是遮挡。"),
    (369, r"化烟|烟化|化成烟|散成烟|smoke", r"留下|背包|道具|衣服|手里|object", "分别决定随身物是否转化；留下的东西要受重力影响，复原时核对位置。"),
    (246, r"画风|手绘|水墨|笔触|animation", r"切换|变成|过渡|转场|transition", "找一段两种媒介并存的轮廓，持续同一动作，换材质而不重新起势。"),
    (147, r"纸面|纸上|画里|画中|canvas", r"走出|越界|立体|现实|emerge", "用画面边缘作尺度参照，让质感过界时出现接触阴影与承重。"),
    (278, r"时停|时间静止|time freeze", r"移动|行走|保持|move", "分清被冻结的层与能动的层，给能动主体一条连续的轨迹。"),
    (277, r"闪电|远处|闪光|flash", r"雷声|爆响|声响|thunder", "分开可见闪光与远处声音的抵达，人物分别对线索和声响反应。"),
    (424, r"玻璃|橱窗|车窗|glass", r"反光|倒影|遮住|reflection", "交代玻璃面位置，让反射随角度变化而移动，保留关键动作的可见窗口。"),
    (450, r"爆光|强光|强闪|glare", r"看清|辨认|读清|visible", "让最高亮点偏离动作接触区，爆发前后都能辨认人物和方向。"),
    (403, r"先听见|声音先|声桥|sound bridge", r"进门|切到|下一镜|转场|cut", "声音可先入场，标清发声位置与空间变化，画面切换不重播声源起点。"),
    (408, r"画外|离开画面|出画|offscreen", r"说话|对白|台词|继续说|voice", "出画后保留说话人的声源方向与距离，不让镜内听者接过口型。"),
    (409, r"重拍|最后一拍|切分|卡点|downbeat", r"动作|击中|落脚|收势|hit|step", "允许起势早于目标拍，目标拍给动作触点，余势跨拍；不在每个鼓点切镜。"),
    (391, r"循环|无缝衔接|loop", r"发梢|马尾|衣摆|次级|hair|cloth", "检查首尾附属运动的相位和下一瞬方向，避免静止两帧遮掩跳动。"),
    (412, r"循环|loop", r"越来|逐圈|累积|漂移|drift", "选静态地标核对连续两圈的位置和角速度，避免每次循环多走一点。"),
    (355, r"固定机位|相机不动|locked camera", r"焦点|转移注意|虚实|focus", "让前后景动作接力改变注意点，不把固定镜头写成推拉移动。"),
    (356, r"一镜|长镜|one take", r"两人|换人|接力|跟另一个|handover", "在同一可见区域交接主体，摄影机不瞬移、不靠剪辑改朝向。"),
    (357, r"绕拍|环绕|orbit", r"另一边|越轴|方向|axis", "保持一处背景地标可辨，让机位在运动中连续越过轴线。"),
    (365, r"遮挡|遮住|擦镜|occlu", r"方向|连贯|露出|continu", "进遮挡前留下速度与位置参照，出遮挡时从预计位置继续，不重复起步。"),
    (368, r"损坏|破裂|碎裂|破损|broken", r"切镜|下一镜|换镜|恢复|cut", "跟踪一个不可逆的破损细节，换角度后仍在正确位置。"),
    (405, r"换机位|切镜|反打|cut", r"蓄力|动作重复|重新起|重放|repeat", "切口两侧各用动作的一段，后一镜承接剩余动量而非第二次蓄力。"),
    (250, r"格挡|出拳|过招|交锋|parry", r"反击|还手|回击|counter", "明确进攻方、受力方和重心转移，防守完成后再让另一方取得主动。"),
    (256, r"躲开|闪避|避开|dodge", r"身后|击中|打到|背景|behind", "擦过后让剩余轨迹指向一个明确落点，不凭空再发起一次攻击。"),
    (251, r"片尾|结尾|ending", r"收尾|掐断|定格|收势|abrupt", "最后的动作有自然减速与余波，留剪辑余量，不擅加定格。"),
)


# These need more than a word pair. The physical-intent check distinguishes
# support from another actor, support from the environment, and prop load.
_SUPPORT_HINTS = {
    436: "交代失足原因和脚下落空的方向，手碰到现实支点、身体减速以后，双脚才重新站稳。",
    452: "先让人失去有效支撑，再给出接住重量的接触处。写清谁屈膝承重、原来悬空的脚何时再次落地。",
    464: "同一人换手时，原手负重，另一手先扣紧再吃力。把手和物件的重心一起移过去，原手最后离开。",
}


def select(brief, requested="", *, uncertain=False):
    """One choice by default. Abstain on ambiguous, quoted or deliberately protected beats."""
    if requested.strip():
        ids = []
        for item in re.split(r"[\s,，、;；]+", requested.strip()):
            if not re.fullmatch(r"[Xx]?\d{1,3}", item) or int(item.lstrip("xX")) not in INDEX:
                raise ValueError("章节范围 X02–X522。")
            ids.append(int(item.lstrip("xX")))
        if len(ids) > 2 or len(ids) != len(set(ids)):
            raise ValueError("最多选两条不同的导演方法。")
        return ids, "explicit"
    if uncertain:
        return [], "unbalanced_quotes"
    if focus.text_only(brief):
        return [], "text_only_request"
    intent = focus.motion_intent(brief)
    if intent:
        return intent
    hits = set()
    for clause in re.split(r"[\n;；。！？!?]", brief):
        for span in re.split(r"[,，]", clause):
            if re.search(r"保留|照旧|不变|不需要|不要|不用|无需|不是|没(?:有|要)|不许|不改|禁止|仅翻译|只翻译|片名|标题|\b(no|never|not|keep|preserve|unchanged|title|translate)\b", span, re.I):
                continue
            for index, one, two, _ in RULES:
                for a in re.finditer(one, span, re.I):
                    if any((a.end() <= b.start() or b.end() <= a.start()) and abs(a.start()-b.start()) <= 64
                           for b in re.finditer(two, span, re.I)):
                        hits.add(index)
                        break
    if len(hits) == 1:
        return sorted(hits), "two_clues"
    return [], "ambiguous" if hits else "no_match"


def verified_file(folder, source, name):
    """Only fixed, pinned markdown. No scripts, recursive search, links or arbitrary workflow paths."""
    digest = source["files"].get(name)
    if not digest:
        raise ValueError("Unlisted Kling Skill file")
    root = Path(folder)
    path = root / name
    if (not re.fullmatch(r"(?:references/[\w-]+|SKILL)\.md", name)
            or root.is_symlink() or path.parent.is_symlink() or path.is_symlink()
            or not path.resolve().is_relative_to(root.resolve())
            or not path.is_file() or path.stat().st_size > 2_000_000):
        raise ValueError("Kling Skill file unavailable")
    data = path.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Kling Skill version mismatch")
    return data.decode("utf-8-sig")


@lru_cache(maxsize=64)
def _sections(text):
    heads = list(re.finditer(r"^##\s+X(\d+)(?!\d|[–—-])[^\n]*\n", text, re.M))
    result = {}
    for i, head in enumerate(heads):
        body = text[head.end():heads[i+1].start() if i+1 < len(heads) else None]
        lines = []
        for para in re.split(r"\n\s*\n", body.strip()):
            if lines and (para.startswith(("**", ">", "#", "---")) or len("".join(lines)) >= 240):
                break
            if not re.search(r"(?i)https?://|www\.|(?:^|\s)[A-Z]:[\\/]|[<>{}]", para):
                lines.append(re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", para).replace("*", "").strip())
        result[int(head[1])] = " ".join(lines)[:540]
    return result


def private_note(chapter, folder=None):
    path = (folder or PACK) / SOURCES[0]["name"]
    document = verified_file(path, SOURCES[0], INDEX[chapter])
    return _sections(document).get(chapter, "")


def resolve(brief, requested, choice, *, local, uncertain=False, mv=False):
    if choice not in ("auto", "builtin", "verified"):
        raise ValueError("Unknown Kling Skill mode")
    ids, reason = select(brief, requested, uncertain=uncertain)
    hints = {i: hint for i, _, _, hint in RULES}
    hints.update(_SUPPORT_HINTS)
    private = choice != "builtin" and local
    pack = PACK / SOURCES[0]["name"]
    report = {"engine": "t8-kling45/1", "source": "builtin", "chapter_count": len(INDEX),
              "method_count": len(hints), "selection": reason, "requested": [f"X{i:02d}" for i in ids],
              "used": [], "notes": [], "mv": "builtin" if mv else "off"}
    if choice == "verified" and not local:
        report["notes"].append("private_pack_local_only_builtin_selected")
    if private:
        try:
            verified_file(pack, SOURCES[0], "SKILL.md")
            report["pack_version"] = SOURCES[0]["version"]
        except (ValueError, OSError):
            if choice == "verified" or pack.exists():
                report["notes"].append("verified_skill_unavailable_using_builtin")
            private = False
    if private and reason != "explicit" and not uncertain:
        try:
            pairs = focus.load(pack)
        except (OSError, ValueError):
            report["notes"].append("no_verified_cue_index_builtin_selection")
        else:
            ids, reason = focus.recommend(brief, pairs)
            report.update(cue_pairs=len(pairs), selection=reason, requested=[f"X{i:02d}" for i in ids])
    lines = []
    for index in ids:
        note = ""
        if private:
            try:
                note = private_note(index)
            except (OSError, ValueError):
                report["notes"].append("selected_chapter_not_verified")
        if note:
            report["source"] = "verified_chapter"
        note = note or hints.get(index)
        if note:
            lines.append(note)
            report["used"].append(f"X{index:02d}")
        elif reason == "explicit":
            raise ValueError(f"X{index:02d} 需要已验证的本机作者包和本地 GGUF。可清空章节改用内置导演。")
    if private and mv:
        try:
            source = SOURCES[1]
            root = PACK / source["name"]
            verified_file(root, source, "SKILL.md")
            for doc in ("references/music.md", "references/coverage.md"):
                data = verified_file(root, source, doc)
                para = next((p for p in data.split("\n\n") if p and not p.startswith(("#", "[", ">", "~~~"))
                             and not re.search(r"https?://|(?:scripts|references)/", p)), "")
                if para:
                    lines.append(para[:300])
            report["mv"] = "verified_" + source["version"]
        except (ValueError, OSError):
            report["notes"].append("mv_verified_pack_unavailable")
    return lines, report
