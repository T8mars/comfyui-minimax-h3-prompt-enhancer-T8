"""Whole-film editorial contracts: deterministic planning, clock and delivery without network."""
import importlib
import json
from decimal import Decimal as D
from random import Random
from types import SimpleNamespace
import unittest

from test_directional_skills import h3

pkg = lambda name: importlib.import_module(h3.__package__ + "." + name)
c = pkg("kling45_contract")
story = pkg("kling45_story")
film = pkg("kling45_film")
node = pkg("kling45").Kling45PromptEnhancer
OFF = "T8 Offline"
TIMED = ("0–9秒：车轮掠过红线。\n9–25秒：小车失去动力。\n25–40秒：小孩跳下车，大声说“推一把！”\n"
         "40–58秒：父亲双手扶住后座，小车向前滑去。\n58–70秒：小孩回头朝父亲挥手。")


def sheet():
    return dict(duration=63, question="风停前，桥能合上吗？", answer="车从桥上驶过。",
                continuity="同一座铁桥，太阳在画左。",
                events=[
                    dict(id="a", start=0, end=7.25, action="船夫递出绳头。", result="绳落入手心。",
                         plant=["绳"], bridge="风声"),
                    dict(id="b", start=7.25, end=24, action="守桥人拉绳。", result="桥合上。",
                         after=["a"], pay=["绳"], bridge="铁轮声"),
                    dict(id="c", start=24, end=63, action="司机踩下油门。", result="车从桥上驶过。",
                         after=["b"])])


def prep(prompt, **fields):
    return c.prepare(dict(prompt=prompt, split_mode="story", **fields))[0]


def offline(prompt, **fields):
    result = node.execute(prompt=prompt, split_mode="story", api_mode=OFF, **fields)
    text, *more = result.result
    assert len(more) == 4
    return text, *map(json.loads, more)


class WholeFilmClock(unittest.TestCase):
    def test_batching_balances_the_last_window_and_keeps_the_exact_request_count(self):
        for budget in (768, 1024, 2048, 4096):
            width = max(1, min(10, (budget-430)//220))
            for n in range(1, 101):
                panels = film.blocks({"film": {"source": "writer", "count": n}},
                                     SimpleNamespace(max_tokens=budget))
                self.assertEqual(len(panels), (n+width-1)//width)
                self.assertEqual([p for panel in panels for p in panel], list(range(1, n+1)))
                self.assertTrue(1 <= len(panels[0]) <= len(panels[-1]) <= width)
                self.assertLessEqual(max(map(len, panels))-min(map(len, panels)), 1)

    def test_outline_continues_from_approved_state_not_the_source_opening(self):
        t = prep("一双红鞋在修补后被送到邻居脚上。结尾邻居走到最后一排站稳。", duration_seconds=240,
                 prompt_count=8, shot_count=2)
        report = dict(generation_calls=0, repair_calls=0, warnings=[], sound=dict(mode="native"))
        panels = film.blocks(t, SimpleNamespace(max_tokens=2048))
        self.assertEqual(panels, [[1, 2, 3, 4], [5, 6, 7, 8]])
        seen = []

        def request(text, schema, repair):
            data, _ = json.JSONDecoder().raw_decode(text.partition("Film data: ")[2])
            keys = set(schema["schema"]["required"])
            self.assertFalse(repair)
            marks = data["whole_film_landmarks"]
            self.assertIn("P07", marks)
            self.assertIn("P08", marks)
            if not seen:
                self.assertIn("P04", marks)
                self.assertIn("next_turn", keys)
                self.assertIn("本轮不是结局", text)
                row = dict(title="演出", question="能按时上场吗？", inventory="红鞋",
                           throughline="拆线→缝好→交接→上台", continuity="傍晚", opening="拆线", answer="上台",
                           next_turn="试穿后出门")
            else:
                self.assertNotIn("P04", marks)
                self.assertNotIn("next_turn", keys)
                self.assertNotIn("Plan ONE entire film", text)
                self.assertNotIn("opening", data["approved_arc"])
                self.assertNotIn("brief", data)
                self.assertEqual(data["source_for_facts_only"], t["brief"])
                self.assertEqual(data["continue_from"], dict(after="P04", state="第4段交接",
                                                              sound="脚步声", pending="试穿后出门"))
                self.assertEqual(data["allocate_now"], ["P05", "P06", "P07", "P08"])
                self.assertEqual(data["already_done"]["P03"], "第3段交接")
                row = {}
            seen.append(data)
            for k in data["allocate_now"]:
                row[k] = dict(action=k+"的新动作", result=f"第{int(k[1:])}段交接", bridge="脚步声", weight="medium")
            self.assertEqual(set(row), keys)
            return json.dumps(row, ensure_ascii=False)

        film.plan({}, t, report, panels, request)
        self.assertEqual(report["generation_calls"], 2)
        self.assertEqual(t["parts"][4]["beat"]["enter"], "第4段交接")
        self.assertEqual(t["film"]["answer"], "邻居走到最后一排站稳")
        self.assertNotIn("试穿后出门", repr(t["parts"]))
        self.assertFalse(film._milestones({"rewrite_mode": "faithful"}, t))
        long = prep("一段山谷传递火种的故事。", duration_seconds=3600, prompt_count=100)
        self.assertIn("P100", film._milestones({}, long))
        self.assertIn("P99", film._milestones({}, long))

    def test_weighted_water_fill_handles_saturated_bounds_and_round_off(self):
        rand = Random(302)
        for _ in range(200):
            n = rand.randint(1, 40)
            weights = [rand.choice([1, 3, 1000, 10000]) for _ in range(n)]
            total = D(rand.randint(n*1000, n*45000))/1000
            durations = story._allocate(total, weights, 1, 45)
            self.assertEqual(sum(durations), total)
            self.assertTrue(all(1 <= d <= 45 for d in durations))
            shots = story._allocate(6*n, durations, 1, 120, whole=True)
            self.assertEqual(sum(shots), 6*n)
            self.assertTrue(all(i == int(i) and i >= 1 for i in shots))
        self.assertEqual(story._allocate(90, [2, 3, 4], 1, 45), [20, 30, 40])

    def test_minute_and_part_hints_do_not_consume_dialogue_or_waits(self):
        for brief, total, count, n in [
                ("一分半，分成三段，每段4个镜头。", 90, 3, 4),
                ("2分钟15秒，拆为四段，每条6镜。", 135, 4, 6),
                ("2 minutes 12 seconds, 4 parts, 3 shots per part.", 132, 4, 3),
                ("三分之二的桥面在逆光里。等一分钟后，她说“只剩50秒”。", 90, 3, 0),
                ("全片７０秒，两人等2分钟后站起来。", 70, 3, 0)]:
            with self.subTest(brief=brief):
                t = prep(brief)
                self.assertEqual((t["total"], len(t["parts"]), t["film"]["shots_per_part"]), (total, count, n))
        t = prep("写一分半，分成3段，每段3镜。", duration_seconds=80, prompt_count=2, shot_count=5)
        self.assertEqual(t["total"], 80)
        self.assertEqual([len(p["shots"]) for p in t["parts"]], [5, 5])
        self.assertIn("duration_control_overrides_brief", t["warnings"])

    def test_auto_count_one_hour_no_tiny_tail_and_explicit_total_shots(self):
        t = prep("一整个小镇的夜晚，共 520 个镜头。", duration_seconds=3600, total_chars=50000)
        self.assertEqual(len(t["parts"]), 100)
        self.assertEqual(sum(len(p["shots"]) for p in t["parts"]), 520)
        self.assertEqual(sum(p["target_chars"] for p in t["parts"]), 50000)
        self.assertEqual(t["parts"][-1]["offset"], 3564)
        self.assertEqual(len(film.blocks(t, None)), 10)
        self.assertEqual(len(film.blocks(t, SimpleNamespace(max_tokens=1024))), 50)
        with self.assertRaisesRegex(ValueError, "768"):
            film.blocks(t, SimpleNamespace(max_tokens=512))

    def test_story_is_opt_in_and_bounded(self):
        self.assertNotIn("film", c.prepare(dict(prompt="第一段：开门。第二段：关门。"))[0])
        for extra in (dict(duration_seconds=90, prompt_count=1), dict(duration_seconds=2, prompt_count=3),
                      dict(active_part=4), dict(task_type="analyze"), dict(task_type="revise"),
                      dict(cut_times="0,46,90"), dict(cut_times="21,20"), dict(cut_times="22",prompt_count=4),
                      dict(cut_times=","), dict(duration_seconds=3601)):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                prep("关上门。", **extra)
        with self.assertRaisesRegex(ValueError, "每镜一行"):
            offline("只有故事梗概。")
        with self.assertRaises(ValueError):
            prep("第1段：空地。\n第3段：风声。")

    def test_inventory_checks_ignore_quoted_negations_or_user_supplied_spares(self):
        t = prep("他捡起一小段棉线。")
        self.assertTrue(story.check_inventory(t,"他从口袋掏出一卷棉线。"))
        self.assertFalse(story.check_inventory(t,"她说“还剩一卷棉线”。"))
        self.assertFalse(story.check_inventory(t,"他抓着一小段棉线。"))
        t = prep("他修理一双掉了鞋跟的红皮鞋。")
        self.assertFalse(story.check_inventory(t,"剩余的细线穿过红皮鞋鞋帮内侧。"))
        self.assertFalse(story.check_inventory(t,"他拿起另一只红皮鞋。"))
        self.assertFalse(story.check_inventory(t,"另一侧的红皮鞋一动不动。"))
        self.assertTrue(story.check_inventory(t,"他拿起另一双红皮鞋。"))
        self.assertTrue(story.check_inventory(t,"他从柜子里拿出备用的一双皮鞋。"))
        t = prep("他拿出一枚螺丝。工具盒里还有备用的螺丝。")
        self.assertFalse(story.check_inventory(t,"他取出备用螺丝。"))
        t = prep("他拿出一枚螺丝。", quality_mode="off")
        self.assertFalse(story.check_inventory(t,"他又取出另一枚螺丝。"))

    def test_enumerated_materials_never_become_replacements_or_a_dialogue_instruction(self):
        t = prep("桌上有旧线轴、白纸和皮针。他要让白纸派上用场。")
        self.assertEqual(t["film"]["fixed_props"], ["旧线轴", "白纸", "皮针"])
        self.assertTrue(story.changed_material(t, "他将白布从针下取出。"))
        self.assertFalse(story.changed_material(t, "他说“请给我白布”。"))
        self.assertFalse(story.changed_material(t, "白色纸张铺开，皮针横放其上。"))
        two = prep("桌上有白布与白纸，二者各有用处。")
        self.assertFalse(story.changed_material(two, "他取走白布。"))
        self.assertFalse(story.changed_material(prep("桌上有白纸与皮针。", quality_mode="off"), "白布"))
        self.assertFalse(story.changed_material(prep("他说“桌上有白纸和蓝布”。"), "白布"))

    def test_no_forced_translation_or_instruction_as_the_closing_action(self):
        for text, language, want in [
                ("她走到最后一排站稳", "中文", True),
                ("她走到最后一排站稳", "English", False),
                ("Two leaves drift apart", "English", True),
                ("Two leaves drift apart", "中文", False),
                ("请不要添加任何字幕", "中文", False),
                ("风停", "中文", False)]:
            t = prep("风吹过麦田。", output_language=language)
            t["film"]["end_on"] = text
            self.assertEqual(bool(story.final_action(t)), want)
        self.assertFalse(story.matches_ending("她走到最后一排站稳", "她在最后一排坐下"))
        self.assertTrue(story.matches_ending("她走到最后一排站稳", "走到最后一排后，她慢慢地站稳。"))
        self.assertTrue(story.matches_ending("Two leaves drift apart", "The leaves slowly drift apart."))
        self.assertFalse(story.matches_ending("Two leaves drift apart", "The leaves float together."))

    def test_heads_skip_planner_and_do_not_leak_future_lines(self):
        t = prep("全片60秒，夜景。\n第1段：女孩举起小旗。\n第2段：爷爷向她喊“红旗撤下！”", cut_times="24")
        self.assertEqual(film.blocks(t, None), [])
        self.assertEqual(t["film"]["source"], "headings")
        a, b = t["parts"]
        self.assertEqual(a["beat"]["locked"], [])
        self.assertEqual(b["beat"]["locked"], ["红旗撤下！"])
        self.assertEqual(b["beat"]["enter"], "女孩举起小旗。")
        self.assertEqual(b["offset"], 24)
        self.assertNotIn("红旗", story.scoped(t, a)["brief"])
        quoted = prep("第1段：“别停。”女孩站起来。第2段：父亲拍手。", locked_text="别停。")
        self.assertEqual(quoted["parts"][0]["beat"]["action"], "“别停。”女孩站起来。")
        self.assertEqual(quoted["parts"][0]["beat"]["locked"], ["别停。"])

    def test_timed_shots_reimport_exactly_including_dialogue_and_nonuniform_breaks(self):
        p, meta, _, result, report = offline(TIMED, active_part=2)
        self.assertEqual(report["generation_calls"], 0)
        self.assertEqual(report["film"]["whole_shots"], 5)
        self.assertEqual(report["film"]["part_lengths"], [40, 30])
        self.assertEqual(report["source_alignment"]["shots_with_verbatim_cues"], 1)
        self.assertTrue(report["source_alignment"]["script_clock"])
        self.assertNotIn("推一把", p)
        self.assertEqual(meta["offset"], 40)
        self.assertEqual(p, result["segments"][1]["prompt"])
        self.assertEqual(result["segments"][1]["shots"][0]["full_delivery"], [40, 58])
        sheet0 = result["film"]["turnsheet"]
        self.assertEqual([e["end"] for e in sheet0["events"]], [9, 25, 40, 58, 70])
        again = offline(json.dumps(sheet0, ensure_ascii=False), active_part=2)
        self.assertEqual(result["segments"], again[3]["segments"])
        self.assertEqual(again[0], p)
        self.assertEqual(again[3]["film"]["turnsheet"], sheet0)
        for fields in (dict(shot_count=2), dict(duration_seconds=69), dict(cut_times="35"), dict(prompt_count=1)):
            with self.assertRaises(ValueError):
                prep(TIMED, **fields)
        for text in ("0–50秒：跳。\n50–60秒：走。", "0–2秒：跳。\n3–5秒：跑。", "0–2秒：起。\n未标时码"):
            with self.assertRaises(ValueError):
                prep(text)

    def test_per_event_shot_budget_keeps_fixed_boundaries_and_identities(self):
        raw = json.dumps(sheet(), ensure_ascii=False)
        t = prep(raw, shot_count=5)
        a, b = t["parts"]
        self.assertEqual(len(a["shots"]), 5)
        self.assertEqual(b["offset"], 24)
        self.assertEqual(a["shots"][1]["delivery"][1], 7.25)
        self.assertEqual([x["event_id"] for x in a["beat"]["event_cues"]], ["a","a","b","b","b"])
        self.assertEqual(b["beat"]["enter"], "桥合上。")
        self.assertEqual(b["beat"]["audio_in"], "铁轮声")
        self.assertEqual(len(prep(raw, shot_count=1)["parts"]), 3)
        with self.assertRaises(ValueError):
            prep(raw, shot_count=1, prompt_count=2)
        values = offline(raw)
        film0 = values[3]["film"]
        self.assertEqual(values[3]["segments"][0]["shots"][0]["delivery"], [0, 7.25])
        self.assertEqual(film0["turnsheet"]["events"], sheet()["events"])
        self.assertEqual(film0["shooting"]["segments"][1]["depends_on"], ["P01"])
        self.assertEqual(film0["shooting"]["segments"][0]["takes"], [])
        self.assertFalse(film0["post"]["approval"] or film0["post"]["picture_locked"] or film0["post"]["submitted"])
        self.assertEqual(values[-1]["film"]["pending_payoffs"], [])

    def test_event_schema_rejects_backward_references_and_bad_clock_not_open_endings(self):
        for i, patch in [(0,dict(after=["b"])), (1,dict(start=7.5)), (2,dict(id="a")), (2,dict(end=68)),
                         (2,dict(pay=["绳"])), (1,dict(plant=["绳"])), (0,dict(pay=["绳"])), (1,dict(after="a")),
                         (1,dict(action="")), (2,dict(end=True))]:
            doc = sheet()
            doc["events"][i].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                prep(json.dumps(doc))
        with self.assertRaisesRegex(ValueError, "重复"):
            prep('{"duration":7,"events":[],"events":[]}')
        doc = sheet()
        doc["events"][1].pop("pay")
        doc["events"][2].pop("after")
        doc["events"][2]["result"] = doc["events"][1]["result"]
        doc["api_mode"] = "ignored"
        rep = offline(json.dumps(doc))[-1]
        self.assertEqual(rep["film"]["pending_payoffs"], ["绳"])
        self.assertEqual([i["check"] for i in rep["film"]["event_review"]], ["no_cause", "same_result"])
        self.assertEqual(rep["writing_model"], OFF)

    def test_tail_channel_and_silence_keep_both_clocks_and_no_bridges(self):
        doc = dict(duration=2.5, question="能坚持吗？", answer="脚没离地。",
                   events=[dict(id="a", start=0, end=2.5, action="人向前倾。", result="脚没离地。", bridge="风吹")])
        p, settings, _, plan, rep = offline(json.dumps(doc), target_channel="zzai", keep="last", sound_mode="silent")
        self.assertEqual(settings["duration"], 4)
        self.assertEqual(settings["keep_window"], [1.5, 4])
        self.assertEqual(plan["segments"][0]["story"]["handles"], [1.5, 0])
        self.assertNotIn("风吹", p)
        self.assertEqual(plan["segments"][0]["story"]["audio_out"], "")
        self.assertEqual(plan["film"]["post"]["voice_policy"], "silent")
        self.assertEqual(rep["film"]["first_pass_seconds"], 4)

    def test_authored_part_ownership_of_manual_lock_and_no_silent_timeline_override(self):
        t = prep("Part 1: She opens the gate.\nPart 2: He waves.", duration_seconds=55, locked_text="May 5")
        self.assertEqual([q["beat"]["locked"] for q in t["parts"]], [[], ["May 5"]])
        t = prep("车站风声。\n火车驶过。\n男孩挥手。", duration_seconds=80, api_mode=OFF, prompt_count=2)
        self.assertEqual([len(q["shots"]) for q in t["parts"]], [1, 2])
        self.assertEqual(t["film"]["source"], "offline")


if __name__ == "__main__":
    unittest.main()
