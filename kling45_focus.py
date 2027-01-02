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

ROUTE_FILE = "cue-pairs-v2.json"
ROUTE_DIGEST = "e56e162e1c9a88c27a567457c2ccece9b3bb7388a0dbf2cb74992afc72dfebae"
INPUT_DIGEST = "fbfc0cc43f0916e9d4d5edff2a61c302cbbcc80d5a9ffbbe3cc02905d00ee788"
PREVIOUS_INPUT = "d8b7f7ebd8a7b2251e7722adc4ab53e9145baa9222c74a4725563ca5c01ea054"
_OLD_ROUTE = "2717edd2b279e1ce319b2dff8e8ed2b4db51e9579ba4f7f470e659fa0f622746"


@lru_cache(maxsize=2)
def decode(data, *, legacy=False):
    if hashlib.sha256(data).hexdigest() != (_OLD_ROUTE if legacy else ROUTE_DIGEST):
        raise ValueError("Kling cue data version mismatch.")
    return tuple((kind, n, *(re.compile(pattern or "", re.I) for pattern in patterns))
                 for kind, n, *patterns in json.loads(data))


def load(folder, *, legacy=False):
    path = Path(folder) / ("cue-pairs-v1.json" if legacy else ROUTE_FILE)
    if path.is_symlink() or path.parent.is_symlink() or not path.is_file() or path.stat().st_size > 400000:
        raise ValueError("No verified chapter cue data.")
    return decode(path.read_bytes(), legacy=legacy)


# A request to translate, preserve, label or catalogue a shot is not a
# request to direct it. Don't let a quoted complaint drive chapter choice.
_META = re.compile(
    r"存档|归档|(?:直接|原样)复制|预算|成本|库存|翻译|翻成|译成|译为|誊写|逐字|台词本|只(?:要|需)?(?:改字|检查错别字|排版|抄|复制|朗读|列出|整理|提取|校对|润色文字)"
    r"|备忘|标题|片名|海报|单张照片|静态图|文件名|改名|命名|定妆照|只(?:想)?问|什么意思"
    r"|\b(?:translate|translation|transcribe|title|caption|wording|proofread|spelling|filename|copy only|poster)\b", re.I)
_LOCK = re.compile(
    r"保留|不准|没打算|请别|不(?:要|许|用|必|需|想|可|再)(?:再|去)?(?:修|改|补|动|管|建议|分析|处理|推荐|调整|优化|写|给|加|做|拍|设计|重写)?"
    r"|原样|照旧|无须|无需|别(?:把|从|朝|变|换|放松|再|给|去|动|改|修|管|加|做|拍|写|补|分析|处理)|不改|不变|禁止|保持原|跳过(?=这|该|此|本|前|后|修|处理|检查|$)"
    r"|没(?:有)?问题|已经(?:好|对|修|改|解决|通过)|修好了?|不用管|已(?:确认|通过|解决|验收)|没毛病|不用再|就好"
    r"|\b(?:unchanged|approved|already fixed|do not|don't|no need|preserve|skip|leave .{0,20} alone)\b", re.I)
_PIVOT = re.compile(
    r"只(?:要|需要|想)?(?:改|修|调|补|拍|写|强化|优化|处理)|改成|而是|(?:但是|不过|只剩|重点是|问题是|需要解决|实际要)"
    r"|\b(?:but|instead|only fix|only change)\b", re.I)
_PROBLEM = re.compile(
    r"卡|假|突|穿|错|僵|变|断|跳|漏|慢|快|掉|糊|乱|看不|没有|不[像对清自然]|修|改|怎么|如何|没[有看]|却|为什么"
    r"|\b(?:wrong|too|broken|fix|repair|why|how|not|cannot|stiff|lost)\b", re.I)
_RELATIONAL = {
    296: r"弯|漂移|侧倾|横移|转向|偏移|压身|倾斜|尾迹|轨迹|甩尾|惯性|重心|lean|curve|bend|drift|trail|inertia|bank",
    528: r"气流|风|飘|动|掀|吹|飞|翻|扬|颤|震|卷|抖|flutter|breeze|blow|lift",
    532: r"三(?:张|图|幅|个)|[3三].{0,4}(?:张|图)|[图像][三3]|third|three|image ?3",
    534: r"替|帮|给|对方|别人|彼此|同伴|为[他她]|领.{0,6}(?:他|她)|help|partner|his collar|her collar",
    544: r"替|帮|给|对方|别人|彼此|同伴|为[他她]|重心|平衡|help|partner|balance",
    562: r"同一|一半|分界|左右|交界|同时|并存|一边|半边|同框|分屏|same|split|half",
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
    r"处理好了|记着就行|已经完成|已(?:经)?定稿|很满意|正是我想要|就是我想要|不用返工|(?:全部|整个|整段|直接)(?:删掉|删除|去掉|移除)|(?:^|,)(?:去掉|移除|删掉|删除).{1,24}(?:效果|声音|段落|桥段|镜头|设定|做法)$"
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


# Multi-stage cues must refer to the same action. Never join events across
# an explicit scene boundary, an unrelated instruction or an unrelated shot.
_NEW_SCENE = re.compile(r"另一个?场景|另(?:一|个)(?:段|幕|场)|换景|转场至|与此同时在|"
                        r"\b(?:elsewhere|next scene|in another scene|unrelated)\b", re.I)
_DENIED = re.compile(r"(?:没(?:有)?|并未|未能|不曾|无|(?<!能)不(?:再|能|会|准|应|要)?|别|禁止|避免|取消|无须|未曾|"
                     r"\b(?:never|not|avoid|no|without|don't))\s*(?:让|使|造成|出现|产生|再|还)?\s*$", re.I)
_TIME_LOCK = re.compile(
    r"重放|倒叙|闪回|定格|画面静止|暂停|时间(?:静止|凝固|停止)|时停|倒放|回放|重播|读数不变|停在原|同一时刻|原封不动|仍(?:然)?(?:相同|一样|是原|在原)|(?:和|与)(?:刚才|原来|之前|先前)一样|没(?:有)?继续|"
    r"\b(?:freeze|reverse|flashback|frozen|time freeze|pause[ds]?|rewind|replay|unchanged)\b", re.I)
_VETO = {
    381: r"伴奏|配乐|音轨|音乐|歌曲|歌的|旋律|歌词|声音|鼓点|\b(?:drum|music|sound|audio|song|track)\b",
    494: r"(?:没有?|未|不曾|无人|没人|没被).{0,3}(?:偷看|偷瞄|发现|察觉)|nobody|unnoticed",
    524: r"(?:没|不曾|并未|拒绝|未)(?:有|再)?回(?:头|眸)|never looks? back",
    526: r"去反光|消除反光|滤掉倒影|anti.glare",
    534: r"自己|衣架|架子|self",
    544: r"自己|自行|self",
    832: r"别让.{0,16}(?:流|穿|溢|漏)",
    833: r"(?:别让|不给).{0,6}(?:看见|看到|看清|知道)",
    840: r"(?:被|由)(?:别人|他人|同伴|旁人).{0,6}(?:接|抓|托)|(?:接|抓|托)住的是",
    842: r"(男孩|女生|女孩|男生|同伴|他|她).{0,8}(?:模仿|故意|学着).{0,14}(?:又是|还是|由)\1.{0,6}(?:先|带头)",
    843: r"(?:后方|身后|后排|后景|背景).{0,12}(?:才开始|才动|没动|未动|静止|已(?:经)?停|空无一人|没人|无人)|starts? only after",
    845: r"只有[一左右](?:边|侧)|同一(?:侧|边).{0,16}(?:又|回弹)|same side|"
         r"([左右]).{0,4}(?:沉|塌).{0,6}\1.{0,5}(?:回弹|回升)|(?:始终|一直)(?:平|没动)",
    846: r"(?:给|替|帮)(?:另外?一个人|旁人|第三人)|(?:摘|拂|取下|掸|拿走).{0,8}(?:自己|旁人|另一个人|第三人)|(?:his|her) own",
    847: r"(?:没|不|别|未|无).{0,8}(?:留|印|沾|痕)|毫无痕迹|[洁干]净如初|(?:no|without a) (?:trace|mark)",
    848: r"(?:相机|机位|摄影机|镜头).{0,6}(?:也停|同(?:时|步)停|不动|固定|锁死)|(?:不|别)(?:再)?回摆|locked camera|never .{0,14}back",
    849: r"平行时(?:间线|空)|不是同一|不在同一|不同(?:的)?(?:目标|物体|位置)|换(?:了|成)?另|复原|复位|每次.{0,6}(?:消失|恢复|重置)|(?:第?一[击下锤次]|首击).{0,2}(?:就|即|已经).{0,5}(?:穿|碎|破|断)|resets?|heals?",
    850: r"一次成功|一[次下]就|一直低头|代劳|扶着.{0,3}手|帮(?:他|她)(?:重新)?(?:扣|系|穿|插)|(?:朋友|同伴|别人|妹妹|哥哥|助手)把.{0,7}(?:插|扣|系)好|[未不没](?:有)?(?:再|重新)(?:试|扣|做)|first try succeeds",
    852: r"自然现象|正常现象|并非异常|只是惯性",
}


_PAUSED_RETURN = re.compile(r"(?:切回|回到原).{0,22}(?:没动|没变|停在刚刚|别继续|没有继续|不走|没往前)")


def time_locked(phrase):
    return any(not _DENIED.search(phrase[max(0, m.start()-10):m.start()])
               for m in _TIME_LOCK.finditer(phrase)) or bool(_PAUSED_RETURN.search(phrase))


def _blocked(n, phrase):
    if n == 844:
        return time_locked(phrase)
    if n == 381 and re.search(r"帧|画面|镜头|视频|video|frame|footage", phrase, re.I):
        return False
    return n in _VETO and bool(re.search(_VETO[n], phrase, re.I))


# Compact public fallbacks for visible transitions. Independent of the optional
# regex index; require ordered, separate evidence of the outcome, not a noun.
_EVENTS = (
    (583, r"接|碰到|抓", r"滑脱|弹开|脱手|没接稳", r"补接|重新接|又接|再接|接稳"),
    (593, r"脱手|没接住|接漏", r"另一个|队友|同伴|旁人", r"抢接|接住|接稳"),
    (594, r"没接住|失手|脱手", r"落地|掉在地上", r"滚远|弹走|滚停|滚了出去"),
    (595, r"撞墙|碰壁|撞到地面|撞上墙", r"反弹|弹回|弹起", r"接住|接稳|接球"),
    (596, r"滚向|滚过|滚来|滚动", r"脚尖|鞋底|脚背|鞋尖", r"截停|挡停|挡住|停住"),
    (696, r"歌词|词意|lyrics?", r"拍成|视觉化|化成|变成|turn into|visuali[sz]e", r"镜头|画面|意象|shots?|visuals?"),
    (843, r"前景|前排|前面|挡住|foreground", r"让开|移开|退开|让出|旁边一挪|steps? aside",
     r"身后|后排|后景|后方|后头|behind", r"已经|已|早就|早.{1,4}起来|一半|半圈|already|halfway"),
    (844, r"水位|读数|计时|倒数|进度条|沙漏|液面|器皿|countdown|timer|water level",
     r"切去|切[到向走]|转到|插入|给.{0,5}眼神|cut(?:s)? (?:away|to)", r"切回|再回[来到]|回到原|cut(?:s)? back|return to",
     r"已|继续|越过|格|刻度|读数|数字|还剩|降到|[少多].{1,3}秒|later|past|higher|lower|ticks?"),
    (846, r"手|胳膊|hand", r"伸向|伸到|探向|reaches?", r"缩肩|闭眼|后仰|躲|flinch",
     r"摘|拂|拿走|掸|取下|picks? off|removes?"),
    (847, r"散成|化成|化为|崩成|dissolves? into", r"纸屑|粒子|尘|烟|沙|墨|铁屑|dust|smoke|particles",
     r"留下|印出|沾上|烙下|leaves?|marks?", r"痕|印|纹|轮廓|污渍|trace|imprint|stain|mark"),
    (848, r"停下|停住|急停|骤停|刹住|stops?", r"摄影机|机位|镜头|相机|camera",
     r"继续|多走|滑过|冲过|越过|keeps? moving|overshoot"),
    (849, r"第?一[次锤击拳下]|首击|first (?:strike|hit|blow)", r"裂|凹痕|缺口|印记|crack|dent",
     r"第?二[次锤击拳下]|再[砸击敲]|second", r"旧|原|延伸|扩大|沿|加深|widen|deepen|extend|same crack"),
    (850, r"扣|插|拧|系|穿针|fasten", r"没|失败|落空|打滑|偏了|miss|fail",
     r"低头|看向|垂眼|看了|looks? down", r"再|重新|调整|对准|again|adjust"),
)
_EVENTS = tuple((n, tuple(re.compile(rx, re.I) for rx in steps)) for n, *steps in _EVENTS)


def _ordered(phrase, steps):
    pos = 0
    for step in steps:
        match = step.search(phrase, pos)
        if not match or (pos and match.start()-pos > 64):
            return False
        if _DENIED.search(phrase[max(0, match.start()-10):match.start()]):
            return False
        pos = match.end()
    return True


# Some pairs describe a visible effect but still match when the brief
# explicitly removes that effect. Don't turn a negative into a direction.
_ABSENT = re.compile(
    r"(?:没(?:有)?|并未|未能|无|别|不给).{0,5}(?:灰尘|尘埃|微尘|浮尘|雨丝|倒影|反光|"
    r"挠头|摸头发|整理刘海|撑住|托住|碰到第二|撞上第二|第二.{0,3}碰撞|找回|入画|揭示|"
    r"留下.{0,3}(?:痕|印|指纹)|回摆|解除|还原|继续走)|"
    r"(?:灰尘|尘埃|浮尘|倒影|反光).{0,3}(?:也|都)?没有|"
    r"\b(?:no|without(?: any)?) (?:dust|reflection|shadow|residue|trace|mark)\b", re.I)
_STATIC_RETURN = re.compile(
    r"(?:前景|前排).{0,20}(?:身后|后面|背后).{0,12}(?:没有人|没有在|仍在等待)|"
    r"(?:同一|同一个).{0,20}(?:每次.{0,7}消失|依然没断|没破)|"
    r"(?:镜头|相机|机位|摄影机)(?:也|同步|同时)停|"
    r"(?:首击|第一[下击次锤])就.{0,3}(?:碎|断|穿|破)|(?:别让|不给).{0,5}(?:看到|看见|看清)|"
    r"(?:不|没)跟错|雨(?:已经|早就)停|不是欲言又止")


def _scenes(brief):
    for span in editable_spans(brief):
        for phrase in _NEW_SCENE.split(span):
            if phrase.strip():
                yield phrase


_REMOVED = re.compile(
    r"取消|删掉|删除|剪掉|去掉|不(?:做|拍|写|加入|出现)|别(?:叫|留|拍|加)|"
    r"别让(?![^,]{0,10}(?:停|提前|过早))|"
    r"(?:台词|歌词|字幕)(?:内容)?(?:是|:)|只(?:核对|整理|校对)|"
    r"\b(?:keep it|no \w+ing|delete|cut out|do not show)\b", re.I)


def _excluded(phrase):
    return any(pattern.search(phrase) for pattern in (_ABSENT, _PAUSED_RETURN, _STATIC_RETURN, _REMOVED))


def event_intent(brief):
    hits = set()
    blocked = False
    usable = False
    for phrase in _scenes(brief):
        if _excluded(phrase):
            blocked = True
            continue
        usable = True
        for n, steps in _EVENTS:
            if _ordered(phrase, steps):
                if _blocked(n, phrase):
                    return [], "vetoed_event"
                hits.add(n)
    if hits:
        return (sorted(hits), "event_chain") if len(hits) == 1 else ([], "ambiguous_event")
    return ([], "vetoed_event") if blocked and not usable else None


# The optional tables use several schemas. A veto is never counted as
# positive evidence. Negative clauses should not be rescued by weaker pairs.
_GROUPS = {"EVENT_RULES", "OUTCOME", "GESTURE", "RECOVERY", "CONSEQUENCE", "LIMITED_EVENTS",
           "CUE_TABLE", "EXCHANGE", "CARRYOVER", "TRACKS", "FLOW", "DYNAMICS", "SEQUENCE",
           "PROOFS"}
_EXCHANGE_ORDER = {633: (0, 2), 634: (1, 2), 636: (0, 3), 637: (0, 2), 638: (1, 3),
                   640: (0, 3), 641: (1, 3), 642: (1, 3)}


def _match_event(phrase, kind, n, steps):
    if kind == "EXCHANGE":
        *steps, veto = steps
        if veto.pattern and veto.search(phrase):
            return False
    matches = []
    for step in steps:
        m = step.search(phrase)
        if not m or _DENIED.search(phrase[max(0, m.start()-10):m.start()]):
            return False
        matches.append(m)
    if len({m.span() for m in matches}) < 2:
        return False
    if n in _EXCHANGE_ORDER:
        a, b = _EXCHANGE_ORDER[n]
        if matches[a].start() >= matches[b].start():
            return False
    return True


def recommend(brief, rules):
    # A complete, ordered response is more informative than a single
    # gesture within it. A conflicting outcome cannot be rescued by a
    # weaker keyword match. A different, explicit scene stays independent.
    intent = event_intent(brief)
    if intent:
        return intent
    scenes = [p for p in _scenes(brief) if not _excluded(p)]
    if len(scenes) > 64:
        return [], "no_match"  # Avoid thousands of full-table scans on a pasted script.
    reactions = [(n, steps[:-1], steps[-1]) for kind, n, *steps in rules if kind == "REACTIONS"]
    hits = set()
    blocked = False
    for phrase in scenes:
        for n, steps, veto in reactions:
            if not _ordered(phrase, steps):
                continue
            if (veto.pattern and veto.search(phrase)) or _blocked(n, phrase):
                blocked = True
            else:
                hits.add(n)
    if hits:
        return (sorted(hits), "verified_event") if len(hits) == 1 else ([], "ambiguous_event")
    if blocked:
        return [], "vetoed_event"
    intent = motion_intent(brief)
    if intent:
        return intent
    scores = {}
    events = set()
    for phrase in scenes:
        # Both clues must apply to the same beat; overlapping matches of one
        # word don't constitute two clues. Primary relationship rules outrank
        # broad chapter themes. Resolve ties by abstaining, not list order.
        problem = bool(_PROBLEM.search(phrase))
        for kind, n, *steps in rules:
            if kind == "REACTIONS":
                continue
            if kind in _GROUPS:
                if _match_event(phrase, kind, n, steps):
                    events.add(n)
                continue
            first, second = steps
            if kind in ("CUES", "PAIRS", "CLARIFY"):
                continue
            if kind != "RELATIONS" and not problem:
                continue
            if not first.search(phrase) or not second.search(phrase):
                continue
            if _blocked(n, phrase) or (n in _RELATIONAL and not re.search(_RELATIONAL[n], phrase, re.I)):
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
    # Specific action chains supersede only their own prerequisite, not
    # arbitrary competing events from a second scene.
    for target, prerequisite in ((797, 649), (824, 599), (827, 563)):
        if target in events:
            events.discard(prerequisite)
    if events:
        return (sorted(events), "verified_event") if len(events) == 1 else ([], "ambiguous_event")
    if not scores:
        return [], "no_match"
    best = max(scores.values())
    tied = [n for n, score in scores.items() if score == best]
    return (tied, "verified_pair") if len(tied) == 1 else ([], "ambiguous")
