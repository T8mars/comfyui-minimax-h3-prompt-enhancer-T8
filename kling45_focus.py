"""Optional, data-only author cues. No paths, expressions or regexes from a workflow.

This module is deliberately separate from the public writing rules. Only a
preinstalled, fingerprinted index is used, and only for a local writer. The
installer extracts literal pairs, not any Skill functions or test examples.
"""
from __future__ import annotations

from functools import lru_cache
import hashlib
import json
import re
import unicodedata
from pathlib import Path

ROUTE_FILE = "cue-pairs-v1.json"
ROUTE_DIGEST = "2717edd2b279e1ce319b2dff8e8ed2b4db51e9579ba4f7f470e659fa0f622746"
INPUT_DIGEST = "c3c218332e23d3ef828d688c7576ad3ffb331bc0a451edc8b9dc04720d804fef"


@lru_cache(maxsize=1)
def decode(data):
    if hashlib.sha256(data).hexdigest() != ROUTE_DIGEST:
        raise ValueError("Kling cue data version mismatch.")
    return tuple((kind, n, re.compile(a, re.I), re.compile(b, re.I))
                 for kind, n, a, b in json.loads(data))


def load(folder):
    path = Path(folder) / ROUTE_FILE
    if path.is_symlink() or path.parent.is_symlink() or not path.is_file() or path.stat().st_size > 200000:
        raise ValueError("No verified chapter cue data.")
    return decode(path.read_bytes())


# A request to translate, preserve, label or catalogue a shot is not a
# request to direct it. Don't let a quoted complaint drive chapter choice.
_META = re.compile(
    r"翻译|译成|译为|誊写|逐字|台词本|只(?:要|需)?(?:改字|检查错别字|排版|抄|复制|朗读|列出|整理|提取|校对|润色文字)"
    r"|备忘|标题|片名|海报|单张照片|静态图|文件名|改名|命名|定妆照|只(?:想)?问|什么意思"
    r"|\b(?:translate|translation|transcribe|title|caption|wording|proofread|spelling|filename|copy only|poster)\b", re.I)
_LOCK = re.compile(
    r"保留|不(?:要|许|用|必|需|想|可|再)(?:再|去)?(?:修|改|补|动|管|建议|分析|处理|推荐|调整|优化|写|给|加|做|拍|设计|重写)?"
    r"|原样|照旧|无须|无需|别(?:再|给|去|动|改|修|管|加|做|拍|写|补|分析|处理)|不改|不变|禁止|保持原|跳过"
    r"|没(?:有)?问题|已经(?:好|对|修|改|解决|通过)|修好了?|不用管|已(?:确认|通过|解决|验收)|没毛病|不用再|就好"
    r"|\b(?:unchanged|approved|already fixed|do not|don't|no need|preserve|skip|leave .{0,20} alone)\b", re.I)
_PIVOT = re.compile(
    r"只(?:要|需要|想)?(?:改|修|调|补|拍|写|强化|优化|处理)|改成|而是|(?:但是|不过|只剩|重点是|问题是|需要解决|实际要)"
    r"|\b(?:but|instead|only fix|only change)\b", re.I)
_PROBLEM = re.compile(
    r"卡|假|突|穿|错|僵|变|断|跳|漏|慢|快|掉|糊|乱|看不|没有|不[像对清自然]|修|改|怎么|如何|没[有看]|却|为什么"
    r"|\b(?:wrong|too|broken|fix|repair|why|how|not|cannot|stiff|lost)\b", re.I)
_RELATIONAL = {
    280: r"互动|同框|对视|接触|接过|传给|握手|碰|推拉|捏|拥抱|击中|擦过|相遇|递|拉住|牵|抱|挡|穿过|站在一起|影子|遮|interact|contact|hand|touch|together|meet",
    381: r"接缝|接不|首尾|衔接|重播|第一帧|最后一帧|跳|复位|顿|回到|起点|断|卡|对不上|不顺|突|接上|无缝|seam|first frame|last frame|jump|reset|hiccup|stutter",
}


# Scope is resolved before matching. A brief may quote a failure and then
# ask only to count or copy words. Conversely, locking the soundtrack does
# not lock a separate request to fix where a hand makes contact.
_ONLY_TEXT = re.compile(
    r"(?:只(?:是|需要|要|需|想|帮我)?|仅(?:限|需)?|请)(?:帮我)?(?:统计(?:一下)?(?:字|词|字符|行)数|数(?:一下)?字数"
    r"|翻译|誊写|转写|抄写|朗读|校对|检查错别字|复制|排版|改(?:标点|错字)|提取台词|(?:给|想|写|取|拟|找)?(?:个|一个)?(?:片名|歌名|标题))"
    r"|\b(?:(?:just|only)\s+(?:count|transcribe|translate|copy|proofread)|(?:word count|title|translation)\s+only)\b", re.I)
_DISMISS = re.compile(
    r"已(?:经)?定稿|很满意|正是我想要|就是我想要|不用返工|(?:全部|整个|整段|直接)(?:删掉|删除|去掉|移除)|(?:^|,)(?:去掉|移除|删掉|删除).{1,24}(?:效果|声音|段落|桥段|镜头|设定|做法)$"
    r"|(?:^|,)(?:问的是|只想知道)|(?:怎么|适合)打印|费用|报价|多少钱"
    r"|\b(?:already approved|finalized|happy with|how much|pricing|remove this)\b", re.I)
_TARGET = re.compile(r"(?:只(?:想|需|要)?|仅|重点|主要)(?:改|补|修|调|解决|优化|处理)|\bonly (?:fix|change|adjust)\b", re.I)
_FAULT = re.compile(
    r"怎么|为何|为什么|不对|不清|不见|不出|不像|不自然|穿帮|穿模|忽然|突然|不连|太[慢快]|有点|丢了|闪一下"
    r"|断掉|出错|错位|出问题|跳变|看不|没[有看]|过早|过晚|\b(?:wrong|stiff|missing|broken|too|why|how)\b", re.I)
_SCOPED_LOCK = re.compile(
    r"(?:对白|台词|声音|音轨|配乐|原声|节拍|旁白|字幕|口型|人物|背景|环境|手部|衣服|发型|服装|结尾|脸|头发|颜色|开头|"
    r"色调|前段|后段|发色|脚步|构图|打光|光线|布景|道具|角色|机位|景别|角度|身份|画面|动作|镜头|场景|情绪|音乐|语气)"
    r"|\b(?:dialogue|music|audio|outfit|clothes|opening|ending|face|background|camera|props)\b", re.I)


def text_only(text):
    cleaned = unicodedata.normalize("NFKC", text)
    return bool(_ONLY_TEXT.search(cleaned) and not _TARGET.search(cleaned))


def editable_spans(text):
    """Restrict matching to the requested scope; never cross an unrelated scene boundary."""
    if len(text) > 12000 or text_only(text):
        return
    text = unicodedata.normalize("NFKC", text)
    for clause in re.split(r"[\n;。!?]|(?<!\d)\.(?!\d)", text):
        if not clause.strip():
            continue
        parts = _PIVOT.split(clause)
        if len(parts) > 1 and any(r.search(parts[0]) for r in (_META, _LOCK, _DISMISS)):
            clause = parts[-1]
        if _META.search(clause) or _DISMISS.search(clause):
            continue
        if _LOCK.search(clause):
            fragments = clause.split(",")
            if not any(_LOCK.search(f) and _SCOPED_LOCK.search(f) for f in fragments):
                continue
            for fragment in fragments:
                if (0 < len(fragment) <= 240 and not _LOCK.search(fragment)
                        and (_FAULT.search(fragment) or _TARGET.search(fragment))):
                    yield fragment
            continue
        if len(clause) <= 240:
            yield clause
        else:
            yield from (part for part in clause.split(",") if 0 < len(part) <= 240)


# Similar vocabulary can mean opposite instructions. Use the chosen action
# and the visible support or handoff, not the word "slide" or "back" alone.
_GLIDE = re.compile(
    r"(?:主动|有意|故意|刻意|编舞|舞步).{0,10}(?:滑步|滑行|滑出去|滑出|滑到)|(?:滑步|滑行).{0,8}编舞"
    r"|\b(?:deliberate(?:ly)?|intentional(?:ly)?|choreographed)\s+(?:slide|glide|sliding|gliding)\b", re.I)
_STUMBLE = re.compile(r"失足|踩空|脚下一滑|脚底一滑|滑倒|(?:意外|不慎|突然).{0,6}打滑|\b(?:slips? and falls?|loses? (?:her|his|their) footing|stumbles?)\b", re.I)
_SUPPORT = re.compile(r"撑住|接住|扶住|搀扶|托住|抓住|握住|拉住|承重|支点|\b(?:braces?|catches|grabs?|supports?)\b", re.I)
_SWITCH = re.compile(
    r"换手|(?:左手|右手).{0,5}(?:换|转|移|交|接|递).{0,5}(?:右手|左手)|\bswitch(?:es|ing)? hands\b", re.I)
_BRACE = re.compile(r"栏杆|扶手|门框|门把|栏板|手推车|墙|桌沿|台面|柜台|墙面|\b(?:rail(?:ing)?|wall|counter|doorframe)\b", re.I)
_HELP = re.compile(r"被.{0,10}(?:扶住|接住|托住)|扶住(?:他|她|对方|同伴)|\b(?:catch(?:es)?|holds?) (?:him|her|them)\b", re.I)
_LOAD = re.compile(r"承重|重量|受力|全重|吃力|提着|拎着|\b(?:weight|load)\b", re.I)
_PASS = re.compile(r"交给|递给|传给|递到.{0,5}手|交到.{0,5}手|\b(?:hands?|passes?) .{0,28} to\b", re.I)
_PROP = re.compile(r"钥匙|雨伞|信封|票根|手提箱|杯子|包裹|托盘|接过|\b(?:key|envelope|suitcase|ticket|parcel|cup)\b", re.I)


def motion_intent(brief):
    """Prefer a grounded physical intent to a competing incidental cue."""
    selected = set()
    for phrase in editable_spans(brief):
        # A negated description is not a second instruction.
        parts = [p for p in phrase.split(",") if not re.search(
            r"不是|并非|并未|未曾|不应|不能|不像|不要|避免|没(?:有)?(?:把.{0,12})?(?:交给|递给|换手|滑)|\b(?:not|avoid|without)\b", p, re.I)]
        text = ",".join(parts)
        if _GLIDE.search(text):
            selected.add(442)
        if _STUMBLE.search(text) and _SUPPORT.search(text):
            if not _LOAD.search(text) and _BRACE.search(text):
                selected.add(436)
            elif not _LOAD.search(text) and _HELP.search(text):
                selected.add(354)
            else:
                selected.add(452)
        if _PASS.search(text):
            if _PROP.search(text) and re.search(r"换手|接过|左手|右手|切镜|下一镜|\b(?:hand|cut|receives?)\b", text, re.I):
                selected.add(362)
        elif _SWITCH.search(text) and _LOAD.search(text):
            selected.add(464)
    if len(selected) > 1:
        return [], "ambiguous_motion"
    if selected:
        return sorted(selected), "physical_intent"
    return None


def recommend(brief, rules):
    intent = motion_intent(brief)
    if intent:
        return intent
    scores = {}
    for phrase in editable_spans(brief):
        # Both clues must apply to the same beat; overlapping matches of one
        # word don't constitute two clues. Primary relationship rules outrank
        # broad chapter themes. Resolve ties by abstaining, not list order.
        problem = bool(_PROBLEM.search(phrase))
        for kind, n, first, second in rules:
            if kind in ("CUES", "PAIRS", "CLARIFY"):
                continue
            if kind != "RELATIONS" and not problem:
                continue
            if not first.search(phrase) or not second.search(phrase):
                continue
            if n in _RELATIONAL and not re.search(_RELATIONAL[n], phrase, re.I):
                continue
            left, right = list(first.finditer(phrase))[:10], list(second.finditer(phrase))[:10]
            for a in left:
                for b in right:
                    if a.start() < b.end() and b.start() < a.end():
                        continue
                    gap = max(a.start(), b.start())-min(a.end(), b.end())
                    length = len(a[0])+len(b[0])
                    if gap > 42 or length < 3 or (length < 5 and not problem and kind != "RELATIONS"):
                        continue
                    score = (kind == "RELATIONS", length, -gap//5)
                    scores[n] = max(scores.get(n, ()), score)
    if not scores:
        return [], "no_match"
    best = max(scores.values())
    tied = [n for n, score in scores.items() if score == best]
    return (tied, "verified_pair") if len(tied) == 1 else ([], "ambiguous")
