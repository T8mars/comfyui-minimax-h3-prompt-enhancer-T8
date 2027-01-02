"""Clock, media roles, references and JSON contracts; no provider or network."""
import importlib
import json
import re
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from test_directional_skills import h3

pkg = lambda name: importlib.import_module(h3.__package__ + "." + name)
c = pkg("kling45_contract")
out = pkg("kling45_output")
media = pkg("kling45_media")
rules = pkg("kling45_rules")
director = pkg("kling45_director")
frame = np.zeros((1, 300, 480, 3), dtype=np.float32)
brief = "傍晚，风停下了，荷叶缓缓弹回水面。"


def plan(**args):
    return c.prepare({"prompt": brief, **args})[0]


class TestClock(unittest.TestCase):
    def test_analysis_describes_source_not_delivery(self):
        for prompt in ("分析60秒短片中150个镜头的镜头语言", "分析150个镜头的剪辑。"):
            t = plan(prompt=prompt, task_type="analyze", original_prompt="飞鸟掠过水面。")
            self.assertEqual(t["brief"], prompt)
            self.assertNotIn("assumed_10_seconds", t["warnings"])
            self.assertEqual(t["operation"], "analyze")
            with self.assertRaises(ValueError):
                plan(prompt=prompt)

    def test_negative_and_fullwidth_hints_preserve_the_source(self):
        for text in ("不拍15秒，改成8秒，三个镜头。",
                     "Not a 60 second film, make it 8 seconds, 3 shots.",
                     "８秒，３个镜头。她说“４５秒，６０镜”。"):
            t = plan(prompt=text)
            self.assertEqual(t["brief"], text)
            self.assertEqual((t["total"], len(t["parts"][0]["shots"])), (8, 3))
        t = plan(prompt="０–３秒：列车进站。\n３–８秒：站台牌写着Ａ３４。")
        self.assertEqual(t["script"], ["列车进站。", "站台牌写着Ａ３４。"])
        self.assertEqual(t["total"], 8)

    def test_cut_tokenization_matches_automatic_and_fixed_shots(self):
        for count in (0, 3):
            for raw in ("0 秒，2 秒；00:05.5 s，8 秒", "２ 秒，００：０５．５ 秒", "2 5.5", "2 seconds 5.5 秒钟"):
                t = plan(duration_seconds=8, cut_times=raw, shot_count=count)
                self.assertEqual([s["delivery"] for s in t["parts"][0]["shots"]],
                                 [[0, 2], [2, 5.5], [5.5, 8]])
        for raw, count in ((",,；", 1), ("2,2.0000001", 0), ("2,1", 3), ("00:60", 0), ("1 秒,5 秒", 2)):
            with self.assertRaises(ValueError):
                plan(duration_seconds=8, cut_times=raw, shot_count=count)

    def test_automatic_plan_ignores_instructions_inside_quotes_ranges_and_negations(self):
        for text, expected in (
            ("女人跳KPOP，45秒视频，60个镜头", (45, 60, "mv")),
            ("时长（秒）：45，镜头数量：六十，女舞者独舞。", (45, 60, "auto")),
            ("Duration (s): 12, SHOTS: 4, zoom out.", (12, 4, "auto")),
            ("K-pop dance, 45 seconds, 60 shots", (45, 60, "mv")),
            ("12秒，镜头数：4–8，按内容调整。", (12, 2, "auto")),
            ("她说“总秒数：30，镜头数：8”。不要二十秒。", (10, 2, "auto")),
            ("三十秒，八镜，舞者跳K-pop。", (30, 8, "mv")),
            ("A 12-second 4-shot video.", (12, 4, "auto")),
            ("不要一镜到底，改成五个镜头，15秒，前2秒停住。", (15, 5, "auto")),
            ("片长12秒，6镜，每镜一镜到底。", (12, 6, "auto")),
            ("A single take, 8 seconds. Avoid a music video.", (8, 1, "auto")),
            ("女主说“等45秒，给我60镜KPOP”。不要一镜到底。", (10, 2, "auto")),
            ("不拍MV。不是12个镜头。按第四拍落脚，2秒后回头。", (10, 2, "auto")),
            ("0–6秒：猫触碰玻璃。", (6, 1, "auto")),
            ("1、0-3秒：纸船入水。\n2、3–9秒：漂入桥下。", (9, 2, "auto")),
            ("1. [00:00–00:03] Cold.\n2. [00:03–00:09] Dawn.", (9, 2, "auto")),
        ):
            with self.subTest(text=text):
                t = plan(prompt=text)
                self.assertEqual((t["total"], len(t["parts"][0]["shots"]), t["profile"]), expected)
        self.assertEqual(plan(prompt="0-5 seconds: the train leaves.")["script"], ["the train leaves."])
        self.assertIsNone(c.line_stamp("0-3 shots of sand."))
        self.assertEqual(plan(prompt="女人跳KPOP", director_profile="subtle")["profile"], "subtle")

    def test_excerpt_in_clocked_script_keeps_original_numbers_time_and_neighbours(self):
        source = "0–3秒：站牌。\r\n3–8秒：他抬头。\r\n8–12秒：车来了。"
        args = dict(prompt="改成低头。", original_prompt=source, task_type="revise")
        for key, text in (("edit_excerpt","他抬头。"), ("edit_excerpt","3–8秒：他抬头。"),
                          ("edit_range","3-8"), ("prompt","修改3–8秒的表情。")):
            with self.subTest(text=text):
                t = plan(**{**args, key:text})
                self.assertEqual(t["total"], 12)
                self.assertEqual(t["revision"]["all_count"], 3)
                self.assertEqual(t["revision"]["original_numbers"], [2])
                shot, = t["parts"][0]["shots"]
                self.assertEqual((shot["delivery"], shot["original_number"]), ([3, 8], 2))
                new = out._render_revision({}, t, ["他低头。"], {"warnings":[]})
                self.assertEqual(new, source.replace("他抬头。","他低头。"))
        t = plan(**args, edit_excerpt="他抬头。", include_next_beat=True)
        self.assertEqual(t["revision"]["original_numbers"], [2,3])
        for text in ("把2-4只麻雀改成一只。", "Edit 2-4 shots.", "他说“改0-3秒”", "修改4-6秒和7-8秒。"):
            with self.assertRaises(ValueError):
                plan(**{**args, "prompt":text})
        with self.assertRaises(ValueError):
            plan(**args, edit_excerpt="抬头。\r\n8–12秒：车")
        with self.assertRaises(ValueError):
            plan(**args, edit_excerpt="他抬头。", duration_seconds=10)

    def test_rhythm_edits_use_the_track_clock_not_the_generation_minimum(self):
        opts = dict(prompt="舞者跳 KPOP，切点跟随乐句。", duration_seconds=45, shot_count=60, bpm=120)
        p = plan(**opts)["parts"][0]
        self.assertEqual(p["cut_alignment"], {"status":"beat_grid","cuts":59,"subdivision":1})
        cuts = [x["delivery"] for x in p["shots"]]
        self.assertEqual(len(cuts), 60)
        self.assertTrue(all(a < b and (float(b)*2).is_integer() for a,b in cuts))
        self.assertEqual((cuts[0][0], cuts[-1][1]), (0,45))
        self.assertEqual([b for _,b in cuts][:-1],[a for a,_ in cuts][1:])
        small = plan(prompt="按拍切镜", bpm=120, duration_seconds=2, target_channel="zzai",
                     keep="last", beat_offset=.25, shot_count=3)["parts"][0]
        self.assertEqual([s["delivery"][1] for s in small["shots"]], [.75,1.25,2])
        self.assertEqual([s["visible"][1] for s in small["shots"]], [2.75,3.25,4])
        multi = plan(prompt="cut to the beat", duration_seconds=63, split_mode="segments",
                     bpm=90, beat_offset=.15, shot_count=4)
        for part in multi["parts"]:
            for row in part["shots"][:-1]:
                index = (row["delivery"][1]+part["offset"]-.15)*1.5
                self.assertAlmostEqual(index, round(index), places=5)
        for text in ("别交叉，按拍落脚。", "不要卡点剪辑。", "她说“按拍切镜”。"):
            self.assertNotIn("cut_alignment",plan(prompt=text,bpm=120,shot_count=3)["parts"][0])
        self.assertIn("rhythm_needs_explicit_bpm", plan(prompt="卡点剪辑。")["warnings"])
        manual = plan(prompt="卡点剪辑。", bpm=120, cut_times="1.2,3.3")
        self.assertNotIn("cut_alignment", manual["parts"][0])
        self.assertEqual(manual["parts"][0]["shots"][1]["delivery"], [1.2,3.3])
        timed = "卡点剪辑。\n0–1.2秒：起步。\n1.2–6秒：收手。"
        self.assertEqual(plan(prompt=timed,bpm=120)["parts"][0]["shots"][0]["delivery"],[0,1.2])

    def test_writer_anchors_keep_offsets_after_gesture_and_palette_changes(self):
        opts = dict(task_type="reference", target_channel="api",
                    reference_images={"image1":frame}, image_roles="image1:只取车身的红色")
        for prompt, expected, kw in (
                ("小陈在关灯前收回手，留一盏灯。最后落回窗边的小椅子。", "落回窗边的小椅子", {}),
                ("用一张色卡确定跑车的颜色。最后滑进地库。", "滑进地库", opts)):
            t, loaded = c.prepare(dict(prompt=prompt, shot_count=3, **kw))
            p = t["parts"][0]
            report = dict(sound=media.sound({},t,loaded),media_evidence={})
            text = director.message({},t,p,p["shots"],report,"",last=True)
            prompt_data = json.loads(text.splitlines()[0].removeprefix("Scene data: "))
            self.assertNotEqual(prompt_data["brief"], prompt)
            self.assertEqual(prompt_data["write_now"][-1]["final_image"], expected)
            self.assertEqual(t["brief"], prompt)
            self.assertIn(f"「{expected}」", text)

    def test_landmark_is_not_a_withdrawal_and_later_actions_take_priority(self):
        for prompt in ("纸船在一双黄色雨靴前停住。","他在玻璃门前停下，随后推开门。",
                       "她在办公室前等人。"):
            t, loaded = c.prepare(dict(prompt=prompt,shot_count=1))
            p = t["parts"][0]
            text = director.message({},t,p,p["shots"],dict(sound=media.sound({},t,loaded),media_evidence={}),"",last=True)
            self.assertNotIn("撤回动作", text)
            self.assertEqual("这是空间终点" in text, "雨靴" in prompt)
        self.assertEqual(director.held_action("她在按下按钮前收住手。"), ("按下按钮", False))
        self.assertEqual(director.held_action("她在关灯前收回手，决定不关灯。"), ("关灯", True))
        self.assertEqual(director.held_action("她在关灯前收回手，随后关灯。"), ("关灯", False))

    def test_segment_heading_on_same_line_does_not_reveal_local_or_future_ending(self):
        brief = "全片两段，第一段：男孩上车，最后握住扶手。第二段：车开过天桥，她说“新年好”。"
        t, loaded = c.prepare(dict(prompt=brief, duration_seconds=60, split_mode="segments", shot_count=12))
        part = t["parts"][0]
        report = dict(sound=media.sound({}, t, loaded), media_evidence={})
        early = director.message({}, t, part, part["shots"][:6], report, "")
        later = director.message({}, t, part, part["shots"][6:], report, "两脚上了车")
        self.assertNotIn("握住扶手", early)
        self.assertIn('"final_image":"握住扶手"', later)
        for msg in (early,later):
            self.assertNotIn("车开过天桥", msg)
            self.assertNotIn("新年好", msg)
            self.assertIn("男孩上车", msg)

    def test_framing_return_does_not_force_an_actor_reversal_or_override_a_real_landing(self):
        for prompt, empty in [("旅人走进门，最后落回空旷的走廊。", True),
                              ("小球弹起，最后落回地面。", False), ("女子下班，最后回到公寓。", False)]:
            t, loaded = c.prepare(dict(prompt=prompt,shot_count=2))
            p = t["parts"][0]
            msg = director.message({},t,p,p["shots"],dict(sound=media.sound({},t,loaded),media_evidence={}),"",last=True)
            self.assertEqual("环境空镜" in msg,empty)
            self.assertEqual(t["brief"],prompt)
            if not empty:
                self.assertNotIn("不再入画",msg)
                self.assertIn(prompt,msg)

    def test_segment_approach_is_not_the_crossing_and_dance_cues_follow_the_brief(self):
        t = plan(prompt="第一段：她走到大门外。第二段：她走进院子，轻声说“下午好”。",
                 split_mode="segments",duration_seconds=60,shot_count=2)
        p = t["parts"][0]
        limit = director.approach_limit(t,p)
        self.assertIn("门外",limit)
        self.assertNotIn("院子",limit)
        self.assertNotIn("下午好",limit)
        self.assertEqual(director.approach_limit(t,t["parts"][1]),"")
        t = plan(prompt="第一段：他走到水边。第二段：他说“入水之前先测温”。",
                 split_mode="segments",duration_seconds=60,shot_count=2)
        self.assertEqual(director.approach_limit(t,t["parts"][0]),"")
        for verb, dry in (("他们把小舟抬到岸边", True), ("小舟漂到岸边", False)):
            t = plan(prompt=f"第一段：{verb}。第二段：渔网入水。", split_mode="segments", duration_seconds=60)
            self.assertEqual(bool(director.approach_limit(t,t["parts"][0])), dry)
        t = plan(prompt="她跳KPOP，侧滑、交叉步、转身，最后急停。",shot_count=5)
        self.assertEqual(director._beat_notes(t,t["parts"][0])[1:4],[["侧滑"],["交叉步"],["转身"]])

    def test_dense_trailing_batch_notes_are_not_visible_actions(self):
        t = plan(prompt="女舞者跳KPOP，12镜。")
        def parse(s):
            return out.parse_draft(json.dumps({"s001":{"action":s}}),t,1,keyed=["s001"])[0]["action"]
        self.assertEqual(parse("她向前跨出一大步，准备进入下一组动作。"),"她向前跨出一大步。")
        for s in ("她向前跨出一大步，准备进入下一组转身动作。","她说“继续向前跨出一大步，准备进入下一组动作。”"):
            self.assertEqual(parse(s),s)
        self.assertIn("camera_motion_review",pkg("kling45_continuity")._conflicts(t,"固定机位缓慢推向窗边。",""))
        self.assertIn("camera_motion_review", pkg("kling45_continuity")._conflicts(t,"固定机位跟随两船漂流方向。",""))
        self.assertNotIn("camera_motion_review",pkg("kling45_continuity")._conflicts(t,"固定机位，舞者缓慢移动。",""))

    def test_batch_handoff_only_exposes_previous_state_and_reserves_finale(self):
        t, loaded = c.prepare(dict(prompt="女舞者独自跳 KPOP，脚步逐渐加速，最后停在黑色地板中间。",
                                   bpm=120, duration_seconds=45, shot_count=60))
        part = t["parts"][0]
        report = dict(sound=media.sound({"bpm":120},t,loaded), media_evidence={})
        prev = "她沿对角线迅速冲刺，左膝高抬，身体惯性持续推向下一拍。"
        block = director.message({},t,part,part["shots"][6:12],report,prev)
        self.assertNotIn("黑色地板中间",block)
        self.assertNotIn("对角线迅速冲刺",block)
        self.assertIn("左膝高抬",block)
        self.assertIn("s007",block)
        final = director.message({},t,part,part["shots"][-6:],report,prev,last=True)
        self.assertIn("黑色地板中间",final)
        self.assertIn("final_image",final)
        self.assertIn("s060",final)
        rows = out.parse_draft(prev,t,1)
        flags = out.issues_for(t,part,rows,start=6,prior="低机位，"+prev)
        self.assertIn("replayed_action_review",flags)
        # The first shot of the next batch may have a new camera and action,
        # but still paste the previous motion clause directly into its tail.
        prior = "全景，左腿向前大跨步冲入新空间，身体前倾带动上身，惯性使右臂自然摆动至侧前方。"
        opening = "中景，右腿蹬地加速，身体重心随节奏下压后迅速弹起，惯性使右臂自然摆动至侧前方。"
        def replay(a, b, **overrides):
            return "replayed_action_review" in out.issues_for(
                {**t, **overrides},part,out.parse_draft(b,t,1),start=42,prior=a+"\n")
        self.assertTrue(replay(prior,opening))
        self.assertFalse(replay(prior,opening,quality="off"))
        self.assertFalse(replay(prior,opening,plain="副歌重复这组动作。"))
        self.assertFalse(replay(prior,opening,locked=["惯性使右臂自然摆动至侧前方"]))
        self.assertFalse(replay(prior,opening.replace("右臂","左臂")))
        for phrase in ("身体前倾","冷青色的练舞室里始终亮着三盏壁灯","“惯性使右臂自然摆动至侧前方”"):
            self.assertFalse(replay("中景，"+phrase+"。","远景，左脚落地，"+phrase+"。"))
        self.assertTrue(replay("Wide, her right arm swings forward with the momentum.",
                               "Closer, she springs up, her right arm swings forward with the momentum."))
        t = plan(prompt="第一段：男孩蹲下，将船放进河里。第二段：纸船穿过桥洞，消失在月光里。",
                 split_mode="segments",duration_seconds=64,shot_count=2)
        part = t["parts"][1]
        message = director.message({},t,part,part["shots"],report,"她拿出一个新瓶子。",last=True)
        self.assertNotIn("新瓶子",message)
        self.assertIn("将船放进河里",message)
        self.assertIn("消失在月光里",message)

    def test_writer_labels_restored_speech_and_focus_not_a_cut(self):
        t = plan(prompt="阿青轻声说“站台的风真大”。", shot_count=1)
        for quote in ("站台的风真大", "'站台的风真大'", "“站台的风真大”"):
            row, = out.parse_draft("镜头01（0–8秒）：阿青轻声说"+quote+"。", t, 1)
            self.assertEqual(row["action"], "阿青轻声说“站台的风真大”。")
        for content in ("站台的风真大，衣角飞扬。", "她说站台的风真大啊！"):
            self.assertEqual(out.parse_draft(content, t, 1)[0]["action"], content)
        with self.assertRaises(ValueError):
            out.parse_draft("0-3秒：靠近。\n3-6秒：抬头。", t, 1)
        t = plan(prompt="一镜到底。")
        for phrase, cut in (("不要切到人物正脸。",False), ("Do not cut to the street.",False),
                            ("焦点从双手切换至桌面。",False), ("画面切至街口。",True), ("硬切到正脸。",True)):
            rows = out.parse_draft(phrase,t,1)
            self.assertEqual("one_take_contains_cuts" in out.issues_for(t,t["parts"][0],rows),cut)

    def test_minima_and_delivery_windows(self):
        for channel, seconds, keep, raw, window, speed in (
            ("api", 1, "free", 3, [.5, 1.5], 1), ("zzai", 2, "last", 4, [2, 4], 1),
            ("vibex", 2, "last", 3, [1, 3], 1), ("web", 2, "first", 3, [0, 2], 1),
            ("comfy", 2, "both", 3, [0, 3], 1.5), ("web", 7.7, "free", 8, [.15, 7.85], 1),
            ("api", 45, "free", 45, [0, 45], 1), ("zzai", 3, "free", 4, [.5, 3.5], 1),
        ):
            with self.subTest(channel=channel, keep=keep, seconds=seconds):
                t = c.clock(seconds, channel, keep)
                self.assertEqual((t["duration"], t["keep_window"], t["picture_speed"]), (raw, window, speed))
                self.assertFalse(t["audio_retime"])
                self.assertEqual(t["review_sync"], speed != 1)
        self.assertEqual(c.clock(2, "api", "free", .875)["keep_window"], [.875, 2.875])
        for bad in (-.5, 1.2, float("nan")):
            with self.assertRaises(ValueError):
                c.clock(2, "api", "free", bad)
        with self.assertRaises(ValueError):
            c.clock(2, "api", "both", 0)

    def test_valid_schedules_property(self):
        for total in (1, 2, 3, 4, 7.7, 15, 45, 46, 90.5, 200):
            for n in (1, 6, 60, 120):
                for mode in ("free", "first", "last", "both"):
                    task = plan(duration_seconds=total, shot_count=n, split_mode="segments", keep=mode, total_chars=8801)
                    self.assertEqual(sum(p["target_chars"] for p in task["parts"]), 8801)
                    self.assertAlmostEqual(sum(p["timing"]["delivery_seconds"] for p in task["parts"]), total)
                    for part in task["parts"]:
                        table, t = part["shots"], part["timing"]
                        self.assertEqual(len(table), n)
                        self.assertLessEqual(t["duration"], 45)
                        for axis, a, b in (("generation", 0, t["duration"]),
                                           ("delivery", 0, t["delivery_seconds"]), ("visible", *t["keep_window"])):
                            self.assertEqual(table[0][axis][0], a)
                            self.assertEqual(table[-1][axis][1], b)
                            self.assertTrue(all(s[axis][0] < s[axis][1] for s in table))
                            self.assertTrue(all(x[axis][1] == y[axis][0] for x, y in zip(table, table[1:])))

    def test_prompt_counts_are_not_event_counts(self):
        for text, duration, count in [
            ("45秒60个镜头，女子跳舞", 45, 60), ("四十五秒，十二个镜头", 45, 12),
            ("6秒，3 cuts", 6, 4), ("2 shots, 7.7s", 7.7, 2), ("他喊“45秒！”，8秒一镜到底", 8, 1),
            ("不要一镜到底；4个镜头，时长15秒", 15, 4), ("她说‘别动；等我’，他看表。", 10, 2),
            ("第2镜门铃响起，第3秒停步，一镜到底", 10, 1), ("2秒后转身，时长：12秒，一镜到底", 12, 1),
        ]:
            with self.subTest(text=text):
                task = plan(prompt=text)
                self.assertEqual(task["total"], duration)
                self.assertEqual(len(task["parts"][0]["shots"]), count)
        task = plan(prompt="全片8秒 3镜", duration_seconds=5, shot_count=1)
        self.assertIn("duration_control_overrides_brief", task["warnings"])
        self.assertIn("shot_control_overrides_brief", task["warnings"])
        self.assertIn("assumed_10_seconds", plan()["warnings"])

    def test_cutaway_duration_is_not_runtime_or_an_override(self):
        brief = "水位正涨到第二道铜环，切到值班员皱眉的侧脸两秒，切回原来的玻璃柱，水位已经越过第五道铜环。"
        self.assertEqual(plan(prompt=brief)["total"], 10)
        def windows(text=brief, **v):
            task = plan(**dict({"prompt":text, "duration_seconds":8, "shot_count":3}, **v))
            self.assertNotIn("duration_control_overrides_brief", task["warnings"])
            return [s["delivery"] for s in task["parts"][0]["shots"]]
        self.assertEqual(windows(), [[0, 3], [3, 5], [5, 8]])
        self.assertEqual(windows("8秒，三镜，切到他皱眉1.5秒，再切回刻度。", duration_seconds=0)[1], [3.25, 4.75])
        self.assertEqual(windows("Cut to her face for 2 seconds, then cut back to the clock.")[1], [3, 5])
        self.assertEqual(windows(cut_times="1,6")[1], [1, 6])
        self.assertEqual(windows(brief+"按鼓点切镜。", bpm=120), windows("按鼓点切镜。", bpm=120))
        default = windows("普通三镜。")
        for text in ("她说“切到他两秒，切回门口”。", "不要切到她的脸两秒，切回原位。",
                     "切到他皱眉八秒，再切回。", "切到他皱眉两秒，切回。切到门口两秒，切回。"):
            with self.subTest(text=text):
                self.assertEqual(windows(text), default)
        self.assertIn("duration_control_overrides_brief", plan(prompt="全片12秒，"+brief, duration_seconds=8)["warnings"])

    def test_speech_and_held_beats_are_not_duration_controls(self):
        cases = [
            "她说'等我45秒；再来'，再关门。", "门外的人低声说“等我，45秒”。",
            "Don't cut away. He says 'It's 45 seconds.' Then his wrist relaxes.",
            "他停2秒，再推门。", "孩子在窗边等 2 秒，轮到她才抬手。",
            "不是5秒，不要一镜到底。", "不要前两镜，保留最后一镜。"
        ]
        for raw in cases:
            with self.subTest(raw=raw):
                t = plan(prompt=raw)
                self.assertEqual(t["total"], 10)
                self.assertEqual(len(t["parts"][0]["shots"]), 2)
        self.assertEqual(plan(prompt=cases[0])["locked"], ["等我45秒；再来"])
        self.assertEqual(plan(prompt=cases[2])["locked"], ["It's 45 seconds."])
        self.assertFalse(plan(prompt="海报标题‘降雨’，不要说‘重启’")["locked"])
        self.assertEqual(plan(prompt="女店员：“又见面了。”\nAlice: \"Not yet.\"")["locked"], ["又见面了。", "Not yet."])
        self.assertFalse(plan(prompt="标题：“车站”。")["locked"])
        self.assertFalse(plan(prompt="翻译她说的台词：‘雨停了’。")["locked"])
        self.assertIn("unbalanced_quotes_review", plan(prompt="她说'第一句")["warnings"])
        self.assertEqual(plan(prompt="夜景，等2秒之后再抬头，时长10秒，1镜头")["total"], 10)

    def test_script_markers_preserve_the_requested_boundaries_and_lines(self):
        raw = "镜头01（0–1.5秒）：孩子低头。\n镜头02（1.5–5秒）：她说‘再等两秒’。\n镜头03（5–11秒）：落叶入水。"
        t = plan(prompt=raw)
        self.assertEqual(t["total"], 11)
        self.assertEqual([x["delivery"] for x in t["parts"][0]["shots"]], [[0, 1.5], [1.5, 5], [5, 11]])
        self.assertEqual(t["script"], ["孩子低头。", "她说‘再等两秒’。", "落叶入水。"])
        self.assertEqual(t["row_locks"], [[], ["再等两秒"], []])
        manual = plan(prompt=raw, duration_seconds=8, shot_count=2)
        self.assertIn("controls_override_script_timeline", manual["warnings"])
        self.assertEqual(manual["script"], [])
        self.assertEqual(len(manual["parts"][0]["shots"]), 2)
        edited = plan(prompt=raw, cut_times="5")
        self.assertEqual([x["delivery"] for x in edited["parts"][0]["shots"]], [[0, 5], [5, 11]])
        for fake in ("他举起写着 2-4 的牌。", "2-4 apples on the table.", "她说‘0–5秒：关灯’。"):
            self.assertIsNone(c.line_stamp(fake))
        self.assertEqual(plan(prompt="Shot 1 [0-2s]: A.\nShot 2 [2-7.7s]: B.")["total"], 7.7)
        self.assertFalse(plan(prompt="0–1秒：张望。\n2–4秒：转身。")["script"])

    def test_action_cues_do_not_create_new_cuts_or_split_quoted_clauses(self):
        t = plan(prompt="水手听到‘收帆；转向，准备’，握紧绳索，船尾向左转。不要字幕。", shot_count=2)
        cues = director._beat_notes(t, t["parts"][0])
        self.assertEqual(len(cues), 2)
        self.assertIn("收帆；转向，准备", cues[0][0])
        self.assertNotIn("不要字幕", str(cues))
        self.assertIn("船尾向左转", str(cues[1]))
        single = plan(prompt=t["brief"], shot_count=1)
        self.assertEqual(director._beat_notes(single, single["parts"][0]), [])
        t = plan(prompt="他说‘桌下’，不许向左。")
        self.assertEqual(out._continuity_pins(t, "他说‘桌下’。"), [])

    def test_temporal_phrases_and_camera_moves_are_not_spatial_repair_targets(self):
        t = plan(prompt="上车前看表，下车后收伞。开门后放下书包，关窗前喝水。纸船出桥后，镜头前推，镜头后拉。")
        self.assertEqual(out._continuity_pins(t, "画面缓缓推进。"), [])
        t = plan(prompt="车后停着自行车，桥后有小屋，左手指向窗前。")
        self.assertEqual(out._continuity_pins(t, "车后有自行车。"), ["桥后", "左手", "窗前"])
        self.assertEqual(out._continuity_pins(plan(prompt="看向拉门后方的小窗。"), ""), ["门后"])

    def test_segment_scope_ignores_quoted_labels(self):
        t = plan(prompt="走到后台。第一段：推门，说‘铃响，第二段在后面’。第二段：跨过门槛。",
                 duration_seconds=60, split_mode="segments")
        s1, s2 = [director._material_scope(t, p) for p in t["parts"]]
        self.assertIn("推门", s1["this_part_only"])
        self.assertIn("铃响，第二段在后面", s1["this_part_only"])
        self.assertEqual(s2["this_part_only"], "跨过门槛。")
        self.assertEqual(s1["delivery_to"], s2["delivery_from"])
        self.assertFalse(s1["finale"])
        self.assertTrue(s2["finale"])

    def test_explicit_segments_boundaries(self):
        for bad in ({"duration_seconds": 46}, {"shot_count": 121}, {"duration_seconds": float("inf")},
                    {"duration_seconds": True}, {"duration_seconds": .5}, {"shot_count": 2.5},
                    {"duration_seconds": 46, "split_mode": "segments", "active_part": 3},
                    {"duration_seconds": 90, "split_mode": "segments", "first_frame": frame},
                    {"duration_seconds": 46, "split_mode": "segments", "prompt": "6镜"},
                    {"prompt": "121个镜头"}, {"duration_seconds": 46, "split_mode": "segments", "cut_times": "5"}):
            with self.subTest(bad=tuple(bad)), self.assertRaises(ValueError):
                plan(**bad)
        self.assertEqual(len(plan(prompt_count=3)["parts"]), 1)
        parts = plan(duration_seconds=46, split_mode="segments", shot_count=1)["parts"]
        self.assertEqual([s["offset"] for s in parts], [0, 23])

    def test_custom_delivery_cuts(self):
        p = plan(duration_seconds=2, cut_times="0,0.31;1,2", keep="both")["parts"][0]
        self.assertEqual(len(p["shots"]), 3)
        self.assertEqual(p["shots"][1]["generation"], [.465, 1.5])
        self.assertEqual(p["shots"][1]["delivery"], [.31, 1])
        for times in ("-1", "1,2,1", ";", "4,4", "00:60", "0,1,1,10", "3,55"):
            with self.subTest(times=times), self.assertRaises(ValueError):
                plan(cut_times=times)


class TestRoles(unittest.TestCase):
    def test_same_pair_different_meanings(self):
        a = plan(first_frame=frame, last_frame=frame)
        self.assertEqual(a["mode"], "first_last")
        self.assertEqual([x["ref"] for x in a["bindings"]], ["@Image1", "@Image2"])
        self.assertNotIn("16:9", str(a["ratio"]))
        for dest, tags in [("api", ["@image_1", "@image_2"]), ("zzai", ["图1", "图2"]), ("vibex", ["@image_1", "@image_2"])]:
            b = plan(target_channel=dest, reference_images={"image4": frame, "image1": frame}, image_roles="image4:室内\nimage1:服装")
            self.assertEqual(b["mode"], "reference")
            self.assertEqual([x["ref"] for x in b["bindings"]], tags)
            self.assertEqual([x["role"] for x in b["bindings"]], ["服装", "室内"])
            self.assertTrue(all(x["input_role"] == "refer_image" for x in b["bindings"]))
        self.assertEqual(plan(last_frame=frame)["bindings"][0]["ref"], "@Image1")
        for target in ("api", "web", "vibex", "zzai"):
            with self.assertRaises(ValueError):
                plan(last_frame=frame, target_channel=target)

    def test_analysis_is_not_a_submission(self):
        job = plan(first_frame=frame, reference_images={"image3": frame}, analysis_only_images=True)
        self.assertEqual(job["mode"], "first")
        self.assertEqual([x["index"] for x in job["bindings"]], [1, None])
        a = plan(prompt="", task_type="analyze", first_frame=frame, reference_images={"image5": frame})
        self.assertTrue(all(not x["downstream"] for x in a["bindings"]))
        for bad in ({"task_type": "analyze"}, {"task_type": "reconstruct"},
                    {"task_type": "text", "first_frame": frame}, {"first_frame": frame, "reference_images": {"image1": frame}},
                    {"task_type": "first_last", "first_frame": frame}, {"first_frame": np.zeros((2, 6, 6, 3))}):
            with self.assertRaises(ValueError):
                plan(**bad)

    def test_stale_socket_labels_do_not_leak_into_text_or_silently_renumber(self):
        for label in ("image01:a", "图10:b", "@image_1:c", "图0:d"):
            with self.subTest(label=label), self.assertRaises(ValueError):
                plan(target_channel="api", reference_images={"image1": frame}, image_roles=label)
        for media in ({}, {"first_frame": frame}):
            current = plan(image_roles="image4:old role", **media)
            self.assertIn("unused_image_roles_no_reference_connected", current["warnings"])
            self.assertFalse(any("old role" in x["role"] for x in current["bindings"]))

    def test_count_duplicates_and_roles(self):
        kw = dict(target_channel="api", reference_images={"image1": frame, "image2": frame})
        with self.assertRaises(ValueError):
            plan(**kw)
        self.assertEqual(plan(**kw, task_type="reference")["mode"], "reference")
        for bad in ("image1:a\nimage1:b", '{"image1":"a","image1":"b"}', "image3:a", "image1:"):
            with self.assertRaises(ValueError):
                plan(**kw, image_roles=bad)
        for n in (1, 2, 9, 10):
            slots = {"image"+str(i+1): frame for i in range(n)}
            if n == 10:
                with self.assertRaises(ValueError):
                    plan(target_channel="api", task_type="reference", reference_images=slots)
            else:
                o = plan(target_channel="api", task_type="reference", reference_images=slots)
                self.assertEqual(len(o["bindings"]), n)
        for dest in ("web", "comfy"):
            with self.assertRaises(ValueError):
                plan(target_channel=dest, task_type="reference", reference_images={"image1": frame})

    def test_invalid_user_tags_and_protected_literals(self):
        p = plan(first_frame=frame)
        out.check_refs("@Image1 之后门打开。", p)
        out.check_refs("她小声说“@Audio1”，转身。", p)
        for invalid in ["@Image2", "@Image01", "@Image0", "@Image10", "@image_1", "@Video1", "@Audio1", "@图片1",
                        "A@Image1", "@Image1B", "她念出“@Image1”"]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                out.check_refs(invalid, p)
        ref = plan(target_channel="zzai", reference_images={"image7": frame})
        out.check_refs("图1提供布景。", ref)
        for bad in ["图2", "图01", "图0", "Image 10", "@Image1", "无任何图片"]:
            with self.assertRaises(ValueError):
                out.check_refs(bad, ref)

    def test_revise_verbatim_and_one_neighbour(self):
        original = "序言 {abc}\r\n镜头01（0–4秒）：母亲说“别动；等我”。\r\n镜头02（4–6秒）：手穿杯。 \r\n镜头03（6–9秒）：门合上。\r\n"
        p = plan(original_prompt=original, task_type="revise", edit_range="4–6", locked_text="别动；等我")
        ledger = {"warnings": []}
        result = out._render_revision({}, p, ["手指沿杯壁握拢。"], ledger)
        self.assertEqual(result, original.replace("手穿杯。", "手指沿杯壁握拢。"))
        self.assertEqual(ledger["revision"]["scope"], [[4, 6]])
        p = plan(original_prompt=original, task_type="revise", edit_range="4–6", include_next_beat=True)
        self.assertEqual(p["revision"]["intervals"], [[4, 6], [6, 9]])
        p = plan(original_prompt=original, task_type="revise", edit_excerpt="穿杯")
        self.assertEqual(out._render_revision({}, p, ["握住杯子"], {}), original.replace("穿杯", "握住杯子"))
        for bad in ({"edit_range": "6-4"}, {"edit_excerpt": "镜头"}, {"edit_range": "9–11"}, {"edit_excerpt": "不存在"},
                    {"edit_range": "0–4", "duration_seconds": 12}):
            with self.assertRaises(ValueError):
                plan(original_prompt=original, task_type="revise", **bad)


class TestDirector(unittest.TestCase):
    def test_beat_grid_and_evidence(self):
        task = plan(duration_seconds=2, keep="last", target_channel="zzai")
        p = task["parts"][0]
        snd = media.sound({"bpm": 120}, task, {})
        events = media.shot_beats(snd, p, p["shots"])
        self.assertEqual(events[3], {"beat": 4, "delivery": 1.5, "generation": 3.5})
        self.assertEqual(len(events), 4)
        self.assertEqual(snd["source"], "user")
        self.assertIsNone(media.sound({}, task, {})["bpm"])
        wave = np.zeros((1, 2, 8000*5), np.float32)
        for i in range(800, 8000*5, 4000):
            wave[0, 0, i:i+160] = .55
            wave[0, 1, i:i+160] = -.55
        info = media.onset_track({"waveform": wave, "sample_rate": 8000})
        self.assertAlmostEqual(info["estimated_bpm"], 120, delta=1)
        self.assertIsNone(media.onset_track({"waveform": wave*0, "sample_rate": 8000})["estimated_bpm"])
        with self.assertRaises(ValueError):
            media.onset_track({"waveform": wave+np.nan, "sample_rate": 8000})

    def test_hard_length_budget(self):
        for ch in ("zzai", "api"):
            job = plan(target_channel=ch)
            out._limits("A"*26000+"甲"*11000, job)
            with self.assertRaises(ValueError):
                out._limits("A"*26001+"甲"*11000, job)

    def test_output_hygiene_and_counts(self):
        task = plan()
        for raw in ('{"shots":[{"action":"..."}]}', '[]', '{"shots":["a"],"shots":["b"]}',
                    "overall_soundscape: abc", "第1-10镜 女子跳舞", '{"shots":[{"action":false}]}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                out.parse_draft(raw, task, 1)
        self.assertEqual(out.parse_draft('<think>draft</think>小船前行。', task, 1)[0]["action"], "小船前行。")
        ids = ["s005", "s006"]
        parsed = out.parse_draft('{"s006":"乙","s005":"甲"}', task, 2, keyed=ids)
        self.assertEqual([r["action"] for r in parsed], ["甲", "乙"])
        with self.assertRaises(ValueError):
            out.parse_draft('{"s006":"乙","s003":"甲"}', task, 2, keyed=ids)

    def test_physical_intent_precedes_incidental_words_and_respects_manual_choice(self):
        for text, code in (
            ("舞者主动滑步，鞋底摩擦地面，到灯圈边缘停下。", 442),
            ("演员在薄冰上意外打滑，右手抓住栏杆才停住。", 436),
            ("演员踩空，护士从左侧扶住他。", 354),
            ("她脚下一滑，同伴抓住她的手腕接住重量。", 452),
            ("他把旅行箱从右手换到左手，表现接手时的重量。", 464),
            ("店员把钥匙从右手换到左手交给客人，下一镜又回到了店员手上。", 362),
            ("An intentional glide towards the edge of the stage.", 442),
        ):
            with self.subTest(text=text):
                self.assertEqual(rules.focus.recommend(text, ())[0], [code])
                lines, report = rules.resolve(text, "", "builtin", local=False)
                self.assertTrue(lines)
                self.assertEqual(report["used"], [f"X{code}"])
                self.assertEqual(rules.select(text, "X02")[0], [2])
        self.assertEqual(rules.select("鞋底落地后还在向后漂移。")[0], [242])
        self.assertEqual(rules.select("主动滑步。意外打滑，伸手撑住墙壁。")[0], [])
        self.assertIsNone(rules.focus.motion_intent("保留主动滑步。只修桌上的杯子。"))

    def test_explicit_non_directing_tasks_and_scoped_locks(self):
        import re
        hint = (("RELATIONS", 14, re.compile("手指"), re.compile("触点")),)
        choose = lambda text: rules.focus.recommend(text, hint)[0]
        self.assertEqual(choose("手指和触点错位；只统计字符数。"), [])
        self.assertEqual(choose("手指和触点错位，原样保留。"), [])
        self.assertEqual(choose("手指和触点错位，台词不变。"), [14])
        self.assertEqual(choose("手指和触点已经定稿。"), [])
        self.assertEqual(choose("只修手指。不要更改触点。"), [])
        self.assertEqual(choose("手指接近触点。Just count the words."), [])
        self.assertFalse(rules.select("编舞要求主动滑步；仅需翻译。")[0])
        self.assertEqual(rules.select("只需翻译。", "X02")[0], [2])

    def test_pinned_local_chapter_catalog_and_abstention(self):
        self.assertEqual(set(rules.INDEX), set(range(2, 853)))
        self.assertEqual(rules.select("", "x02，X522")[0], [2, 522])
        self.assertEqual(rules.select("", "Ｘ５２３、Ｘ８５２")[0], [523, 852])
        for bad in ("X01", "X853", "X04 X04", "X02 X04 X05", "../../SKILL.md"):
            with self.assertRaises(ValueError):
                rules.select("", bad)
        self.assertEqual(rules.select("不要主动编舞滑步")[0], [])
        self.assertEqual(rules.select("故意滑步", uncertain=True)[0], [])
        self.assertEqual(rules.select("编舞要求主动滑步")[0], [442])
        with tempfile.TemporaryDirectory() as tmp, patch.object(rules, "PACK", Path(tmp)):
            self.assertEqual(rules.resolve("", "", "auto", local=True)[1]["source"], "builtin")
            with self.assertRaises(ValueError):
                rules.private_note(22)
            with self.assertRaises(ValueError):
                rules.focus.decode(b"[]")
            with patch.object(rules, "verified_file", side_effect=AssertionError("network cannot read private pack")):
                self.assertEqual(rules.resolve("", "", "verified", local=False)[1]["source"], "builtin")
            with self.assertRaises(ValueError):
                rules.verified_file(Path(tmp), rules.SOURCES[0], "../unlisted.md")

    def test_director_follows_ordered_changes_not_a_keyword(self):
        cases = (
            ("水位接近银线，切到他的手，再切回尺子，水已越过刻度。", [844]),
            ("A timer runs, cut to a close-up, then cut back two ticks later.", [844]),
            ("第一锤砸出浅裂，第二锤让旧裂口延伸。", [849]),
            ("她化成尘埃，落在桌面留下黑色印痕。", [847]),
            ("前景人群移开，后排乐手已经奏完最后一拍。", [843]),
            ("请删掉舞者骤停，摄影机继续滑动的整段。", []),
            ("别让人化为雾气，留下污痕。", []),
            ("舞者骤停，摄影机继续向前滑半步。", [848]),
            ("水位涨到白线，切到他的手，再切回刻度，读数和原来一样。", []),
            ("计时器暂停，切到他的手，再切回，数字没变。", []),
            ("第一锤造成裂纹，另一个场景第二锤让旧伤加深。", []),
            ("她化成尘，木桌上没有留下印记。", []),
            ("仅翻译：舞者骤停，摄影机继续向前滑半步。", []),
            ("她化成烟，留下痕迹。舞者骤停，摄影机继续前移。", []),
        )
        for line, expected in cases:
            with self.subTest(line=line):
                self.assertEqual(rules.select(line)[0], expected)
        self.assertTrue(rules.focus.time_locked("计时器暂停，切回仍然停在原读数。"))
        self.assertFalse(rules.focus.time_locked("不要暂停计时器。"))
        self.assertFalse(rules.select(cases[0][0], uncertain=True)[0])

    def test_verified_event_priority_order_veto_and_ambiguity(self):
        def row(group, n, *patterns):
            return group, n, *map(re.compile, patterns)
        def recommend(text, *rows):
            return rules.focus.recommend(text, rows)[0]
        event = row("REACTIONS", 840, "靠近", "相遇", "离开", "失败")
        weak = row("PROOFS", 786, "靠近", "相遇")
        other = row("REACTIONS", 841, "靠近", "相遇", "离开", "")
        self.assertEqual(recommend("靠近，相遇，离开", weak, event), [840])
        self.assertEqual(recommend("离开，相遇，靠近", event), [])
        self.assertEqual(recommend("靠近，相遇，离开失败", weak, event), [])
        self.assertEqual(recommend("靠近，相遇，离开", event, other), [])
        exchange = row("EXCHANGE", 633, "递出", "麦克风", "握稳", "反悔")
        self.assertEqual(recommend("递出麦克风，搭档握稳", exchange), [633])
        self.assertEqual(recommend("握稳麦克风，再递出", exchange), [])
        self.assertEqual(recommend("递出麦克风，搭档握稳，但又反悔", exchange), [])

    def test_verified_method_discards_examples_and_cross_references(self):
        text = ("## X845 · Test\n观察支点。另见X123。\n\n**可见过程**：先受力，再松开。\n\n"
                "**局部改写**：不可照抄的例句。\n\n**不宜套用**：未接触时不用。\n\n"
                "## X846 · Other\n隔壁章节。\n")
        note = rules._sections(text)[845]
        self.assertIn("先受力", note)
        self.assertIn("未接触", note)
        for token in ("隔壁", "例句", "X123"):
            self.assertNotIn(token, note)
        with patch.object(rules, "verified_file", side_effect=AssertionError("private pack read")):
            lines, report = rules.resolve("", "X844,X852", "verified", local=False)
            self.assertEqual(report["used"], ["X844", "X852"])
            self.assertEqual(len(lines), 2)
            self.assertNotIn("pack_version", report)

    def test_189_bundle_uses_existing_chapters_without_claiming_new_production_files(self):
        def read(folder, source, name):
            if name == "SKILL.md" and source is not rules.PREVIOUS:
                raise ValueError("different version")
            return "## X852 · 回切\n保留前镜的动作痕迹。\n"
        with patch.object(rules, "verified_file", side_effect=read):
            _, report = rules.resolve("", "X852", "auto", local=True)
            self.assertEqual(report["pack_version"], "1.89.0")
            self.assertIn("legacy_pack_upgrade_available", report["notes"])
            methods, sources = rules.film_methods("auto", local=True, story=True, sound="native")
            self.assertEqual((methods, sources), ([], {"turns":"builtin","production":"builtin"}))

    def test_film_chapters_read_one_authorized_copy_and_never_on_cloud(self):
        calls = []
        def read(folder, source, name):
            calls.append((source["name"], name))
            return "\n".join(f"{source['name']} {Path(name).stem} line {i}" for i in range(60))
        with patch.object(rules, "verified_file", side_effect=read):
            for local, choice in ((False,"verified"),(False,"auto"),(True,"builtin")):
                self.assertFalse(rules.film_methods(choice, local=local, story=True, sound="native")[0])
            self.assertFalse(calls)
            notes, sources = rules.film_methods("auto", local=True, story=True, sound="voiceover")
            self.assertEqual(sources, {"turns":"kling45-motion-director/1.91.0", "production":"direct-story-film/1.0.0"})
            self.assertEqual(len(notes), len(set(notes)))
            self.assertIn(("direct-story-film","references/seed-audio.md"), calls)
            self.assertNotIn(("kling45-motion-director","references/story-production.md"), calls)

        def no_standalone(folder, source, name):
            if source["name"] == "direct-story-film":
                raise ValueError("unverified")
            return read(folder, source, name)
        with patch.object(rules, "verified_file", side_effect=no_standalone):
            _, sources = rules.film_methods("verified", local=True, story=True, sound="native")
            self.assertEqual(sources["production"], "kling45-motion-director/1.91.0")

    def test_legacy_pack_can_still_use_its_original_chapters(self):
        def read(folder, source, name):
            if name == "SKILL.md" and source is not rules._LEGACY:
                raise ValueError("not upgraded")
            return "## X362 · Test\n旧版动作。\n"
        with patch.object(rules, "verified_file", side_effect=read):
            lines, report = rules.resolve("", "X362", "auto", local=True)
            self.assertEqual(lines, ["旧版动作。"])
            self.assertEqual(report["pack_version"], "1.56.0")
            self.assertEqual(report["chapter_count"], 521)
            self.assertIn("legacy_pack_upgrade_available", report["notes"])

    def test_invalid_text_and_no_gate_on_literal_content(self):
        for s in ("R:\\path\\capture.png", "https://example.test/a?access_token=onlyatest", "data:audio/mp3;base64,AAA", "x\0"):
            with self.assertRaises(ValueError):
                plan(prompt=s)
        text = "橱窗写着 {literal}。https://example.test/?q=a#fragment"
        self.assertEqual(plan(prompt=text)["brief"], text)

    def test_long_plan_preserves_every_shot(self):
        task = plan(prompt="45秒60个镜头", total_chars=3500)
        part = task["parts"][0]
        self.assertEqual(len(part["shots"]), 60)
        self.assertIn("rapid_cuts_review_legibility", task["warnings"])
        self.assertEqual(part["shots"][-1]["delivery"][-1], 45)
        batch = part["shots"][10:16]
        shape = director.format_for(task, 6, keyed=[director.shot_key(s) for s in batch])
        self.assertEqual(shape["schema"]["required"], ["s%03d" % n for n in range(11, 17)])
        self.assertEqual(len(set(director._purpose(task, part, s) for s in batch)), 6)
