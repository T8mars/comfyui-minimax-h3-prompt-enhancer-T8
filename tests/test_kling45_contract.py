"""Clock, media roles, references and JSON contracts; no provider or network."""
import importlib
import json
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
        self.assertEqual(set(rules.INDEX), set(range(2, 523)))
        self.assertEqual(rules.select("", "x02，X522")[0], [2, 522])
        for bad in ("X01", "X523", "X04 X04", "X02 X04 X05", "../../SKILL.md"):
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
