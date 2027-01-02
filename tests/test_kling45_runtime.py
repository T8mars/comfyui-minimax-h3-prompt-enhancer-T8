"""Verify the V3 node using a loopback writer, true JPEG/video conversion and mocked GPU lifecycle."""
from io import BytesIO
import importlib
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from uuid import uuid4

import numpy as np

from test_directional_skills import h3

module = lambda name: importlib.import_module(h3.__package__ + "." + name)
k = module("kling45")
runtime = module("kling45_runtime")
provider = module("provider_config")
node = k.Kling45PromptEnhancer
image = np.ones((1, 320, 512, 3), np.float32)*.3


def shots(*rows):
    return json.dumps({"shots": [{"action": text, "camera": "近景", "sound": ""} for text in rows]}, ensure_ascii=False)


def unpack(result):
    p, *others = result.result
    return (p, *(json.loads(x) for x in others))


class Loopback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                cls.calls.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                body = cls.replies.pop(0) if cls.replies else ""
                if isinstance(body, int):
                    self.send_error(body)
                    return
                answer, state = body if isinstance(body, tuple) else (body, "stop")
                raw = json.dumps({"id":"chat-test", "choices":[{"message":{"role":"assistant", "content":answer},
                                                              "finish_reason":state}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *_):
                pass

        cls.calls, cls.replies = [], []
        cls.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.loop = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.loop.start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()
        cls.loop.join(3)

    def setUp(self):
        self.calls.clear()
        self.replies.clear()
        self.slot = "kl45-"+uuid4().hex
        self.args = dict(prompt="风吹过门口，纸袋沿石阶滚落。", duration_seconds=6, shot_count=1, seed=77,
                         api_mode=h3.OPENAI_API_MODE, api_key="loopback-test-only", custom_model="test-writer",
                         openai_base_url=f"http://127.0.0.1:{self.http.server_port}/v1", recovery_slot=self.slot)

    def run_node(self, **more):
        return unpack(node.execute(**{**self.args, **more}))

    @staticmethod
    def outline():
        return json.dumps(dict(
            title="风里", question="她赶得上吗？", opening="年轻人站在站台边。",
            answer="司机接过旗。", continuity="雪夜，同一站台。", inventory="女孩手中的旗子。",
            throughline="女孩交旗，司机接旗。",
            P01=dict(action="年轻人举起湿旗。", result="旗面朝右展开。", weight="short", bridge="风声"),
            P02=dict(action="她递出旗子，司机说“收到”。", result="旗柄被司机接住。", weight="long", bridge="铁轮声")
        ), ensure_ascii=False)

    def test_story_planning_is_explicit_cloud_scoped_and_recoverable(self):
        arg = dict(split_mode="story", duration_seconds=60, prompt_count=2, shot_count=1,
                   prompt="她冒雪送旗，司机说“收到”。不要旁白。", skill_mode="verified")
        for val in (False, 1, "true"):
            with self.assertRaisesRegex(ValueError, "策划"):
                self.run_node(**arg, allow_multiple_calls=val)
        with self.assertRaises(ValueError):
            self.run_node(**arg, allow_multiple_calls=True, reference_images={"image1":image})
        with self.assertRaisesRegex(ValueError, "不同段"):
            self.run_node(**arg, allow_multiple_calls=True, first_frame=image)
        self.assertFalse(self.calls)
        self.replies.extend([self.outline(), "年轻人举起旗，旗面朝右展开。", "司机接过旗子，说“收到”。"])
        first = self.run_node(**arg, allow_multiple_calls=True)
        again = self.run_node(**arg, allow_multiple_calls=True, active_part=2)
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(again[4]["selection_llm_calls"], 0)
        self.assertNotIn("收到", first[0])
        self.assertIn("收到", again[0])
        meta = first[-1]
        self.assertEqual(meta["generation_calls"], 3)
        self.assertEqual(meta["film"]["planning_calls"], 1)
        self.assertEqual(meta["film"]["part_lengths"], [20,40])
        self.assertEqual(meta["video_generation_calls"], 0)
        self.assertEqual(meta["director"]["film_methods"], {"turns":"builtin","production":"builtin"})
        outline, scene1, scene2 = [x[1]["messages"] for x in self.calls]
        self.assertIn("story editor", outline[0]["content"])
        self.assertNotIn("Write a scene", outline[0]["content"])
        self.assertIn("收到", str(outline))
        self.assertNotIn("收到", str(scene1))
        self.assertIn("不要旁白", str(scene1))
        self.assertIn("旗面朝右展开", str(scene2))
        self.assertIn("风声", str(scene2))
        self.assertNotIn("throughline", str(scene2))
        self.assertEqual(first[3]["film"]["turnsheet"]["answer"], "旗柄被司机接住。")
        self.assertEqual(first[3]["segments"][1]["story"]["enter"], first[3]["segments"][0]["story"]["exit"])
        self.assertTrue(all(x[0].endswith("/chat/completions") for x in self.calls))

    def test_story_single_supply_and_author_ending_outrank_the_plan(self):
        arg = dict(prompt="她举起唯一的一张红旗。结尾司机把旗挂在车门边。", split_mode="story", prompt_count=2,
                   shot_count=1, duration_seconds=60, allow_multiple_calls=True, quality_mode="repair")
        good = self.outline().replace("司机说“收到”。", "司机接过。")
        extra = good.replace("她递出旗子", "她递出另一张红旗")
        self.replies.extend([extra,good,shots("年轻人用力举起一张红旗。"),shots("司机把旗挂在车门边。")])
        _,_,_,plan,rep = self.run_node(**arg)
        self.assertEqual(len(self.calls),4)
        self.assertEqual(rep["repair_calls"],1)
        self.assertEqual(rep["repair_reasons"],["story_inventory_review"])
        self.assertEqual(rep["repair_outcome"],"corrected")
        self.assertEqual(plan["film"]["turnsheet"]["answer"],"司机把旗挂在车门边")
        self.assertNotIn("车门边",str(self.calls[2]))
        self.assertIn("车门边",str(self.calls[3]))
        self.assertNotIn("另一张红旗",str(self.calls[3]))

    def test_story_writer_cannot_lose_the_actual_ending_after_spending_the_repair(self):
        arg = dict(prompt="她举起唯一的一张红旗。结尾司机把旗挂在车门边。", split_mode="story", prompt_count=2,
                   shot_count=2, duration_seconds=60, allow_multiple_calls=True, active_part=2, quality_mode="repair")
        good = self.outline().replace("司机说“收到”。", "司机接过。")
        extra = good.replace("她递出旗子", "她递出另一张红旗")
        self.replies.extend([extra, good, shots("年轻人用力举起一张红旗。", "红旗迎风展开。"),
                             shots("司机接旗后转身朝车门走去。", "他把旗子扔进河里。")])
        prompt, _, _, plan, rep = self.run_node(**arg)
        self.assertEqual(len(self.calls), 4)
        self.assertEqual(rep["repair_calls"], 1)
        self.assertIn("story_author_ending_restored", rep["warnings"])
        self.assertIn("司机把旗挂在车门边", prompt)
        self.assertNotIn("扔进河里", prompt)
        self.assertEqual(prompt, plan["segments"][-1]["prompt"])
        self.assertEqual(plan["segments"][-1]["shots"][-1]["action"], plan["film"]["turnsheet"]["answer"])

    def test_story_check_only_flags_a_different_result_without_an_extra_call(self):
        arg = dict(prompt="年轻人递旗。结尾司机把旗挂在车门边。", split_mode="story", prompt_count=2,
                   shot_count=1, duration_seconds=60, allow_multiple_calls=True, active_part=2, quality_mode="check")
        good = self.outline().replace("司机说“收到”。", "司机接过。")
        self.replies.extend([good, shots("年轻人举旗。"), shots("他转身将旗子放在座椅上。")])
        prompt, _, _, _, rep = self.run_node(**arg)
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(rep["repair_calls"], 0)
        self.assertIn("story_ending_review", rep["warnings"])
        self.assertIn("座椅", prompt)

    def test_story_incomplete_outline_cannot_replace_an_existing_plan(self):
        self.replies.append("树枝弯下。")
        prev = self.run_node()
        arg = dict(split_mode="story", prompt_count=2, duration_seconds=58, allow_multiple_calls=True)
        bad = json.loads(self.outline())
        bad["P02"] = bad["P01"]
        self.replies.extend(['{"P01":{}}', json.dumps(bad)])
        with self.assertRaisesRegex(ValueError,"重复"):
            self.run_node(**arg, quality_mode="repair")
        self.assertEqual(len(self.calls), 3)
        saved = self.run_node(recovery_action="restore_last")
        self.assertEqual(prev[0], saved[0])
        self.assertEqual(len(self.calls), 3)

    def test_story_repair_budget_is_shared_by_the_whole_outline_and_all_shots(self):
        self.replies.extend(["{}", self.outline(), "{}", shots("不能用的第二次修正。")])
        with self.assertRaises(Exception):
            self.run_node(split_mode="story", quality_mode="repair", prompt_count=2, duration_seconds=60,
                          allow_multiple_calls=True)
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(len(self.replies), 1)

    def test_story_user_timeline_skips_outline_and_preserves_per_shot_context(self):
        arg = dict(prompt="0–12秒：她按住车门。\n12–26秒：他抬手。\n26–52秒：他轻声说“走吧”。",
                   duration_seconds=0, shot_count=0, split_mode="story", allow_multiple_calls=True)
        self.replies.extend([shots("她按住车门。", "他慢慢抬手。"), shots("他轻声说“走吧”。")])
        first = self.run_node(**arg)
        self.assertEqual(first[-1]["film"]["planning_calls"], 0)
        self.assertEqual(first[-1]["film"]["part_lengths"], [26,26])
        self.assertEqual(len(self.calls), 2)
        self.assertNotIn("走吧", str(self.calls[0]))
        self.assertIn("走吧", str(self.calls[1]))
        self.assertIn("script_event", str(self.calls[0]))
        self.assertNotIn("车门", str(self.calls[1]))
        self.assertEqual(first[3]["film"]["post"]["dialogue_windows"][0]["window"], [26,52])

    def test_story_single_authored_event_does_not_need_cloud_plan_consent(self):
        event = dict(id="a",start=0,end=6,action="风吹门。",result="门打开。")
        sheet = dict(duration=6,question="开了吗？",answer="开了。",events=[event])
        self.replies.extend([shots("风推开门。")])
        _,_,_,_,rep = self.run_node(split_mode="story",prompt=json.dumps(sheet,ensure_ascii=False))
        self.assertEqual(rep["film"]["planning_calls"], 0)
        self.assertEqual(len(self.calls), 1)
        self.assertIn("event_id", str(self.calls[0]))

    def test_shared_writer_system_and_user_are_separate(self):
        config = {"schema_version": provider.PROVIDER_CONFIG_SCHEMA, "provider": provider.PROVIDER_OPENAI,
                  "custom_model": "shared-writer", "openai_base_url": self.args["openai_base_url"]}
        self.replies.append(shots("纸袋越过门槛停在水洼前。"))
        prompt, meta, bindings, plan, rep = self.run_node(api_mode=runtime.LOCAL_QWEN_API_MODE,
            provider_config=config, system_prompt="只拍膝盖以下", skill_mode="verified")
        self.assertEqual(len(self.calls), 1)
        path, request = self.calls[0]
        self.assertTrue(path.endswith("/chat/completions"))
        self.assertEqual(request["model"], "shared-writer")
        self.assertIn("只拍膝盖以下", request["messages"][0]["content"])
        self.assertIn(self.args["prompt"], request["messages"][1]["content"])
        self.assertEqual(prompt, plan["segments"][0]["prompt"])
        self.assertEqual(meta["shot_count"], 1)
        self.assertFalse(bindings["bindings"])
        self.assertEqual(rep["director"]["source"], "builtin")
        self.assertEqual(rep["video_generation_calls"], 0)
        self.assertNotIn(self.args["api_key"], str((prompt, meta, bindings, plan, rep)))
        self.assertNotIn(self.args["openai_base_url"], str(rep))

    def test_automatic_direction_distinguishes_exclusions_and_occlusion(self):
        # Describing a prohibited effect is not permission to add that effect.
        brief = "不要特效，不要变身，禁止打斗，不要循环。烟雾遮住她，风吹散后她仍立在原处。"
        self.replies.append(shots("薄烟掠过，她的外套轮廓渐隐；薄烟移开时她仍站在原处。"))
        data = self.run_node(prompt=brief)
        self.assertTrue({"material", "kinetics", "loop"}.isdisjoint(data[4]["director"]["active"]))
        sent = self.calls[-1][1]["messages"][-1]["content"]
        self.assertIn(brief, sent)
        self.assertIn("遮挡只改变可见范围", sent)
        self.assertNotIn("雨滴", sent)
        self.assertEqual(len(self.calls), 1)

        self.replies.append(shots("纸片在掌心化成一片叶子，落在掌纹之间。"))
        positive = self.run_node(prompt="不要打斗。纸片在她手里化成一片叶子。")
        self.assertIn("material", positive[4]["director"]["active"])
        self.assertNotIn("kinetics", positive[4]["director"]["active"])

    def test_timed_listener_cue_remains_local_to_the_listeners_own_row(self):
        brief = "0–2秒：甲说“镜头过冲，特效遮住她。”\n2–4秒：乙听完才放下笔。"
        for off in (False, True):
            self.replies.append(shots("甲说“镜头过冲，特效遮住她。”", "乙听完才放下笔。"))
            options = {"performance_mode": module("performance_director").PERFORMANCE_OFF} if off else {}
            data = self.run_node(prompt=brief, duration_seconds=0, shot_count=0, **options)
            sent = self.calls[-1][1]["messages"][-1]["content"]
            self.assertEqual("第2镜：听者" in sent, not off)
            self.assertNotIn("主体与机位分开", sent)
            self.assertNotIn("material", data[4]["director"]["active"])
            self.assertEqual(data[0].count("镜头过冲，特效遮住她。"), 1)
            self.assertEqual(data[4]["generation_calls"], 1)
            self.assertEqual(data[4]["repair_calls"], 0)

    def test_motion_phases_do_not_spend_the_first_strike_on_a_setup(self):
        d = module("kling45_director")
        for chapter, line, expected in (
            ("X849", "同一块石板，第一锤留下浅痕，第二锤从裂口慢慢扩大，第三锤击穿。", "第一击必须在本镜落下"),
            ("X844", "计时器开始走，切到女孩的脸，切回原位，计时器已走过两格。", "只拍反应者"),
            ("X847", "手臂散成彩沙，露出窗框，细沙落在地面留下划痕。", "主语自身发生形变"),
        ):
            values = dict(prompt=line, duration_seconds=8, shot_count=3)
            task, loaded = runtime.contract.prepare(values)
            part = task["parts"][0]
            report = dict(sound=module("kling45_media").sound(values, task, loaded),
                          director={"used": [chapter]}, media_evidence={})
            message = d.message(values, task, part, part["shots"], report, "", last=True)
            self.assertIn(expected, message)
            if chapter == "X849":
                a, b, c = d._beat_notes(task, part)
                for row, keyword in zip((a, b, c), ("第一锤", "第二锤", "第三锤")):
                    self.assertIn(keyword, row[0])
                self.assertIn("石板", a[0])
            report["director"]["used"] = []
            self.assertNotIn(expected, d.message(values, task, part, part["shots"], report, "", last=True))
        self.assertEqual(d._numbered_beats("", "第一次，第三次，第四次", 3), [])

    def test_camera_and_surface_continuity_preserve_authored_scope(self):
        d = module("kling45_director")
        values = dict(prompt="0–2秒：人在边线停下，机位过冲后回正。\n2–5秒：第二击使原有裂纹扩大。",
                      duration_seconds=0, shot_count=0)
        task, loaded = runtime.contract.prepare(values)
        part = task["parts"][0]
        report = dict(sound=module("kling45_media").sound(values, task, loaded), media_evidence={})
        first, last = [d.message(values, task, part, [s], report, "", last=i == 1)
                       for i, s in enumerate(part["shots"])]
        self.assertIn("主体与机位分开", first)
        self.assertNotIn("旧损伤", first)
        self.assertIn("第2镜：让旧损伤", last)
        self.assertNotIn("主体与机位分开", last)
        self.assertNotIn("机位过冲", last)
        for text, expected in (("Cut back to the pendulum.", True), ("Flashback. Cut back to the pendulum.", False),
                               ("Do not cut back to the pendulum.", False), ("Only show a title: “Cut back to it.”", False),
                               ("Hold on the existing crack.", False), ("The existing crack widens.", True)):
            t = {**task, "plain": text, "language": "English"}
            payload = dict(brief=text, write_now=[dict(id=1)])
            self.assertEqual(bool(d._edge_notes(t, payload, report)), expected)
            for op in ("analyze", "reconstruct"):
                self.assertFalse(d._edge_notes({**t, "operation": op}, payload, report))

    def test_batch_handoff_continues_unfinished_movement_without_an_extra_call(self):
        d = module("kling45_director")
        values = dict(prompt="舞者跳起，落地后前倾。", shot_count=12, duration_seconds=12)
        task, loaded = runtime.contract.prepare(values)
        part = task["parts"][0]
        report = dict(sound=module("kling45_media").sound(values, task, loaded), media_evidence={})
        text = d.message(values, task, part, part["shots"][6:], report, "右腿还在上抬。", last=True)
        self.assertIn("右腿还在上抬", text)
        self.assertIn("未完成的动作从中途续上", text)
        self.assertNotIn("上个动作已结束", text)
        self.assertNotIn("上一镜所述动作已经完成", text)
        self.assertIn("s007", text)

    def test_none_deferred_and_recovery_lazy(self):
        self.assertIs(node.validate_inputs(prompt=None, task_type="text"), True)
        self.assertIsNot(node.validate_inputs(prompt="", task_type="text"), True)
        self.assertIs(node.validate_inputs(prompt="", task_type="analyze"), True)
        self.assertEqual(node.check_lazy_status(recovery_action="restore_last", prompt=None, first_frame=None), [])
        self.assertEqual(node.check_lazy_status(recovery_action="select_part", original_prompt=None, active_part=None),
                         ["active_part"])
        self.assertEqual(node.check_lazy_status(conditional=(None, "pin"), prompt="fixed",
                                                reference_images={"image1": None}), ["pin", "reference_images.image1"])
        with self.assertRaises(ValueError):
            self.run_node(prompt=" ")
        with self.assertRaises(ValueError):
            self.run_node(recovery_action="retry_with_unknown_action")
        self.assertFalse(self.calls)
        for action in (0, "0", None, "", "normal"):
            self.replies.append("纸袋飘远。")
            self.assertEqual(self.run_node(recovery_action=action)[0], "纸袋飘远。")

    def test_media_consent_precedes_writer(self):
        for consent in (False, "false", 1):
            with self.assertRaises(ValueError):
                self.run_node(first_frame=image, allow_cloud_media=consent)
        self.assertFalse(self.calls)
        self.replies.append(shots("纸袋翻过石阶。"))
        result = self.run_node(first_frame=image, allow_cloud_media=True)
        self.assertIn("@Image1", result[0])
        self.assertEqual(result[2]["bindings"][0]["writer_evidence"], "image")
        body = self.calls[0][1]["messages"][-1]["content"]
        self.assertTrue(any(p["type"] == "image_url" for p in body))
        self.assertNotIn("base64,", str(result))
        self.replies.append("纸袋穿过树影。")
        result = self.run_node(first_frame=image, media_policy="description_only", reference_context="纸袋在下方")
        self.assertNotIn("base64,", str(self.calls[1]))
        self.assertIn("no_visual_inspection", result[-1]["warnings"])

    def test_unread_video_cannot_be_reconstructed_from_a_stale_hidden_script(self):
        args = dict(task_type="reconstruct", reference_video=object(), media_policy="description_only",
                    original_prompt="上次返修的文字与当前素材无关。")
        for notes in ("", "  "):
            with self.assertRaisesRegex(ValueError,"没有读到画面"):
                self.run_node(**args, reference_context=notes)
        self.assertEqual(self.calls,[])
        self.replies.append(shots("雨水落入池塘。"))
        result = self.run_node(**args, reference_context="一滴雨落下。")
        self.assertIn("no_visual_inspection",result[-1]["warnings"])
        self.assertEqual(len(self.calls),1)
        self.assertNotIn(args["original_prompt"],str(self.calls[0]))
        self.assertIn("一滴雨落下。",str(self.calls[0]))

    def test_reference_attributes_not_objects_and_optional_repair(self):
        prompt = "用两张色卡分别确定两辆车的颜色，保持左红右蓝，并排驶入隧道。"
        args = dict(prompt=prompt, task_type="reference", target_channel="api",
                    media_policy="description_only", reference_images={"image1":image, "image2":image},
                    image_roles="image1:只取左车的红色\nimage2:只取右车的蓝色")
        self.replies.extend([shots("一只手举起色卡，两辆车停住。"), shots("红车在左，蓝车在右，同向驶入隧道。")])
        prompt_out, _, refs, _, report = self.run_node(**args, quality_mode="repair")
        self.assertEqual([r["role"] for r in refs["bindings"]], ["只取左车的红色","只取右车的蓝色"])
        self.assertEqual(report["repair_reasons"], ["reference_as_prop_review"])
        self.assertEqual(report["repair_calls"], 1)
        self.assertEqual(len(self.calls), 2)
        self.assertNotIn("色卡", prompt_out)
        instruction = self.calls[0][1]["messages"][1]["content"]
        self.assertNotIn("用两张色卡", instruction)
        self.assertIn("两辆车", instruction)
        self.assertNotIn("一只手举起", self.calls[1][1]["messages"][1]["content"])
        self.replies.append(shots("摄影师举起色卡。"))
        result = self.run_node(**{**args, "prompt":"摄影师举起色卡。"})
        self.assertIn("举起色卡", result[0])
        self.assertNotIn("reference_as_prop_review", result[-1]["warnings"])

    def test_interrupted_action_check_preserves_later_intent(self):
        prompt = "女子在关灯前收回右手，给正在阅读的孩子留一盏灯。最后落回书页。"
        self.replies.extend([shots("女子按下开关，灯光熄灭。"), shots("手悬在开关前收回。灯光持续照亮书页。")])
        result = self.run_node(prompt=prompt, quality_mode="repair")
        self.assertIn("interrupted_action_review", result[-1]["repair_reasons"])
        self.assertEqual(result[-1]["repair_outcome"],"corrected")
        self.assertEqual(len(self.calls),2)
        self.assertIn("书页",result[0])
        self.assertIn('"final_image":"落回书页"', self.calls[0][1]["messages"][1]["content"])
        for text in ("她说“在关灯前收回手”，随后关灯。", "他在关灯前收回手，随后决定关灯。"):
            self.replies.append(shots("她说“在关灯前收回手”。灯光熄灭。" if "她说" in text else "灯光熄灭。"))
            self.assertNotIn("interrupted_action_review", self.run_node(prompt=text)[-1]["warnings"])

    def test_clocked_excerpt_round_trip_and_exact_dialogue(self):
        source = "0–3秒：站牌摇晃。\n3–8秒：她抬头等车。\n8–12秒：车灯亮了。"
        self.replies.append("镜头02（3–8秒）：她低下头。")
        result = self.run_node(prompt="改为低头。", task_type="revise", original_prompt=source,
                               duration_seconds=0,shot_count=0,edit_excerpt="她抬头等车。")
        self.assertEqual(result[0],source.replace("她抬头等车。","她低下头。"))
        self.assertEqual((result[1]["delivery_seconds"],result[1]["shot_count"]),(12,3))
        self.assertEqual(result[-1]["revision"]["original_shots"],[2])
        self.assertEqual(result[3]["segments"][0]["shots"][0]["original_number"],2)
        self.replies.append(shots("镜头1（0–3秒）：她轻声说请慢走。", "镜头2（3–5秒）：她挥手。"))
        result = self.run_node(prompt="0–3秒：她说“请慢走”。\n3–5秒：她挥手。",duration_seconds=0,shot_count=0)
        self.assertIn("“请慢走”",result[0])
        self.assertEqual(result[0].count("镜头"),2)

    def test_opt_in_music_cuts_and_original_labels_share_a_clock(self):
        self.replies.append(shots("舞者起势。", "演员转身。", "舞者收脚。"))
        result = self.run_node(prompt="女人跳KPOP，按拍切镜。", duration_seconds=2, shot_count=3,
                               bpm=120, beat_offset=.25, target_channel="zzai", keep="last")
        self.assertEqual(result[-1]["director_profile"],"mv")
        self.assertEqual(result[-1]["source_alignment"]["cut_alignment"][0]["cuts"],2)
        self.assertEqual([r["delivery"] for r in result[3]["segments"][0]["shots"]],
                         [[0,.75],[.75,1.25],[1.25,2]])
        self.assertIn("2.75",result[0])
        self.assertEqual(result[-1]["video_generation_calls"],0)

    def test_reference_order_native_labels_and_counts(self):
        for ch, tags in (("api", ("@image_1", "@image_2")), ("zzai", ("图1", "图2")), ("vibex", ("@image_1", "@image_2"))):
            self.replies.append(shots("纸袋离开台面。", "橘色倒影滑过水洼。"))
            result = self.run_node(task_type="reference", target_channel=ch, shot_count=2,
                reference_images={"image2":image, "image5":image}, image_roles="image5:布景\nimage2:外观",
                media_policy="description_only")
            self.assertIn(tags[0]+" 外观", result[0])
            self.assertIn(tags[1]+" 布景", result[0])
            self.assertEqual([b["index"] for b in result[2]["bindings"]], [1, 2])
            self.assertEqual(result[1]["mode"], "reference")
            if ch == "api":
                self.assertEqual(result[1]["prompt_mode"], "director")
            if ch == "zzai":
                self.assertEqual(result[1]["generation_type"], "reference")

    def test_timeout_or_truncation_never_replaces_previous_result(self):
        self.replies.append("纸袋穿过树影。")
        old = self.run_node()
        for body in (("半截", "length"), 504):
            self.replies.append(body)
            n = len(self.calls)
            with self.assertRaises(Exception):
                self.run_node(quality_mode="repair")
            self.assertEqual(len(self.calls), n+1)
            restored = self.run_node(recovery_action="restore_last", prompt="", first_frame=image)
            self.assertEqual(restored[0], old[0])
            self.assertTrue(restored[4]["recovered"])
            self.assertEqual(restored[4]["selection_llm_calls"], 0)
            self.assertEqual(len(self.calls), n+1)
        with self.assertRaises(Exception):
            self.run_node(recovery_slot="kl-other-"+uuid4().hex, recovery_action="restore_last")

    def test_single_explicit_repair_then_stop(self):
        self.replies.extend([shots("天空。"), shots("落叶。", "水面动了。")])
        p, settings, _, _, report = self.run_node(shot_count=2, quality_mode="repair")
        self.assertEqual(report["generation_calls"], 1)
        self.assertEqual(report["repair_calls"], 1)
        self.assertEqual(report["repair_outcome"], "corrected")
        self.assertEqual(settings["shot_count"], 2)
        self.assertEqual(len(self.calls), 2)
        self.assertIn("镜头02", p)
        self.replies.extend([shots("寂静。"), shots("仍然寂静。")])
        with self.assertRaises(ValueError):
            self.run_node(shot_count=2, quality_mode="repair")
        self.assertEqual(len(self.calls), 4)

    def test_no_speculative_cloud_batch_or_video_call(self):
        cfg = dict(split_mode="segments", prompt_count=2, duration_seconds=60)
        with self.assertRaises(ValueError):
            self.run_node(**cfg)
        self.assertFalse(self.calls)
        cfg["allow_multiple_calls"] = True
        self.replies.extend(["树叶从枝头脱落。", "树叶沉入水中。"])
        first = self.run_node(**cfg)
        second = self.run_node(**cfg, active_part=2)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(first[0], "树叶从枝头脱落。")
        self.assertEqual(second[0], "树叶沉入水中。")
        self.assertEqual(second[4]["selection_llm_calls"], 0)
        self.assertIn("树叶从枝头脱落", str(self.calls[1]))
        another = self.run_node(prompt="", active_part=2, recovery_action="select_part")
        self.assertEqual(another[0], second[0])
        self.assertEqual(len(self.calls), 2)
        with self.assertRaises(ValueError):
            self.run_node(active_part=3, recovery_action="select_part")

    def test_revision_removes_neighbour_echo_and_repairs_unchanged_target(self):
        original = "窗边有一只玻璃瓶。瓶盖消失。小猫从瓶后经过。"
        self.replies.extend(["瓶盖消失。", "窗边有一只玻璃瓶，手指拧开瓶盖并提起，小猫从瓶后经过。"])
        result = self.run_node(task_type="revise", edit_excerpt="瓶盖消失。", original_prompt=original,
                               quality_mode="repair")
        self.assertEqual(result[0], "窗边有一只玻璃瓶。手指拧开瓶盖并提起。小猫从瓶后经过。")
        self.assertEqual(result[4]["repair_reasons"], ["revision_unchanged"])
        self.assertIn("extracted_target_only_from_edit", result[4]["warnings"])
        self.assertEqual(len(self.calls), 2)

    def test_handoff_not_replayed_and_no_future_dialogue_in_part_one(self):
        self.replies.extend([shots("她打开雨伞。"), shots("她打开雨伞。"), shots("她走进雨中。")])
        result = self.run_node(prompt="第一段：她打开雨伞。第二段：她走进雨中。",
                               split_mode="segments", duration_seconds=60, quality_mode="repair",
                               allow_multiple_calls=True)
        self.assertNotIn("走进雨中", str(self.calls[0]))
        self.assertIn("repeated_handoff_review", result[4]["repair_reasons"])
        self.assertIn("走进雨中", result[3]["segments"][1]["prompt"])
        self.assertEqual(len(self.calls), 3)

    def test_revise_only_selected_edit(self):
        original = "0–4秒：她持杯走到柜台。\n4–6秒：杯子变没。\n6–9秒：杯子已放稳。"
        self.replies.extend([json.dumps({"shots":[{"text":"手指松开杯柄。"}]}),
                             json.dumps({"shots":[{"text":"杯底贴住柜台。"}]})])
        args = dict(task_type="revise", original_prompt=original, edit_range="4-6",
                    shot_count=0, duration_seconds=0, locked_text="杯子已放稳。")
        data = self.run_node(**args)
        self.assertEqual(data[0], original.replace("杯子变没。", "手指松开杯柄。"))
        self.assertEqual(len(data[-1]["revision"]["changed_spans"]), 1)
        self.assertEqual(self.run_node(**args, revision_output="changes")[0], "杯底贴住柜台。")

    def test_analysis_never_masquerades_as_prompt(self):
        self.replies.append('{"observations":"落叶","limits":"未听原声","suggestions":"补风声"}')
        result = self.run_node(task_type="analyze", original_prompt="秋日，风吹动落叶。")
        self.assertEqual(result[1]["output_kind"], "analysis")
        self.assertEqual(result[3]["segments"][0]["shots"], [])
        self.assertIn("未听原声", result[0])
        self.assertEqual(result[4]["analysis"]["observations"], "落叶")
        self.assertIn("建议: 补风声", result[0])
        for prompt, advice in (("只分析色彩。",False), ("只分析色彩，另给出调色建议。",True),
                               ("观察光线，不要提建议。",False), ("Only analyze the lighting.",False),
                               ("只分析画面，不要给创意建议。",False), ("No creative suggestions.",False),
                               ("Report observations and offer suggestions.",True)):
            self.replies.append('{"observations":"落叶","limits":"未听原声","suggestions":"补风声"}')
            response = self.run_node(task_type="analyze", prompt=prompt, original_prompt="秋日，风吹动落叶。")
            self.assertEqual("补风声" in response[0], advice)
            self.assertEqual(set(response[-1]["analysis"]),{"observations","limits","suggestions"})
            self.assertEqual(bool(response[-1]["analysis"]["suggestions"]),advice)
        self.replies.append('{"observations":"天色变暗","limits":"未听原声"}')
        only = self.run_node(task_type="analyze",prompt="只分析明暗",original_prompt="夜幕降临。")
        self.assertIn("天色变暗",only[0])
        self.assertNotIn("建议:",only[0])

    def test_locked_dialogue_and_forbidden_cut(self):
        self.replies.extend(["她转身离去。", "她说“再见”。硬切到屋顶。", "她小声说“再见”。"])
        for _ in range(2):
            with self.assertRaises(ValueError):
                self.run_node(locked_text="再见")
        self.assertIn("再见", self.run_node(locked_text="再见")[0])

    def test_duplicated_utterance_removed_only_if_it_is_a_whole_redundant_sound_cue(self):
        draft = json.dumps({"shots": [{"action": "她说‘请进’，手推开门。", "sound": "她说‘请进’。"}]})
        self.replies.extend([draft, draft])
        once = self.run_node(prompt="她说‘请进’，手推开门。")
        self.assertEqual(once[0].count("请进"), 1)
        twice = self.run_node(prompt="她说‘请进’，重复两遍，手推开门。")
        self.assertEqual(twice[0].count("请进"), 2)
        self.replies.append(json.dumps({"shots": [{"action": "她说‘请进’。", "sound": "门锁轻响，随后是清晰的女声‘请进’，树叶沙沙作响。"}]}))
        merged = self.run_node(prompt="她说‘请进’，推门。")[0]
        self.assertEqual(merged.count("请进"), 1)
        self.assertIn("门锁轻响，树叶沙沙作响。", merged)

    def test_temporal_after_does_not_spend_a_repair_call(self):
        self.replies.append(shots("纸船穿出桥洞阴影，阳光照亮水面。"))
        result = self.run_node(prompt="纸船出桥后阳光落在水面。", quality_mode="repair",
                               duration_seconds=6, shot_count=1)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(result[-1]["repair_calls"], 0)
        self.assertNotIn("spatial_cue_review", result[-1]["warnings"])

    def test_review_is_advisory_and_repair_cannot_send_more_than_once(self):
        brief = "她在窗前说‘不要动’，随即把信放到桌下。"
        draft = json.dumps({"shots": [{"camera": "", "action": "窗前她说‘不要动’，信搁在桌上。", "sound": "窗外雨声未停，伴随一声‘不要动’。"}]})
        self.replies.extend([draft, draft, "她在窗前说‘不要动’，随即弯腰把信封放到桌下。"])
        result = self.run_node(prompt=brief, quality_mode="check")
        self.assertEqual(len(self.calls), 1)
        self.assertIn("repeated_dialogue_review", result[-1]["warnings"])
        self.assertIn("spatial_cue_review", result[-1]["warnings"])
        fixed = self.run_node(prompt=brief, quality_mode="repair")
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(fixed[0].count("不要动"), 1)
        self.assertIn("桌下", fixed[0])
        self.assertEqual(fixed[-1]["repair_outcome"], "corrected")
        self.assertNotIn("spatial_cue_review", fixed[-1]["warnings"])

    def test_revision_preserves_separate_dialogue_without_another_writer_call(self):
        self.replies.extend(["她的手先托住书底，随后合上封面。", "她把书移到书架上。"])
        original = "0–2秒：母亲轻声说“等一等”，书凭空合上。\n2–6秒：书跳到书架上，母亲说“现在好了”。"
        settings = dict(prompt="只修书的运动，保留台词。", original_prompt=original, task_type="revise", shot_count=0)
        first = self.run_node(**settings, edit_range="0-2", quality_mode="repair")
        self.assertEqual(first[0], original.replace("书凭空合上。", "她的手先托住书底，随后合上封面。"))
        self.assertEqual(first[-1]["repair_calls"], 0)
        self.assertIn("restored_original_dialogue_at_same_edge", first[-1]["warnings"])
        tail = self.run_node(**settings, edit_range="2-6")
        self.assertEqual(tail[0], original.replace("书跳到书架上", "她把书移到书架上"))
        self.assertEqual(len(self.calls), 2)

    def test_same_word_elsewhere_cannot_replace_missing_original_speech(self):
        original = "0–2秒：男孩说‘等等’。\n2–4秒：女孩说‘等等’，转身。\n4–6秒：他们离开。"
        args = dict(task_type="revise", edit_range="2-4", original_prompt=original, shot_count=0,
                    prompt="只修转身动作，台词不变。")
        self.replies.extend(["女孩说‘回家’，转身。", "女孩说‘等等’，左脚支撑着转身。"])
        result = self.run_node(**args, quality_mode="repair")
        self.assertEqual(result[0].count("等等"), 2)
        self.assertEqual(result[4]["repair_calls"], 1)
        self.assertIn("missing_locked_text", result[4]["repair_reasons"])
        self.assertIn("verbatim_in_this_shot", str(self.calls[0]))
        args["prompt"] = "改台词：让她改口说‘算了’，其他不变。"
        self.replies.append("女孩说‘算了’，转身。")
        self.assertEqual(self.run_node(**args)[0], original.replace("女孩说‘等等’", "女孩说‘算了’"))

    def test_timed_script_completes_only_an_empty_matching_speech_cue_without_retry(self):
        raw = "镜头01（0–3秒）：阿青轻声说“站台的风真大”。\n镜头02（3–8秒）：她用右手压住橙色的票根，抬头等车。"
        opts = dict(prompt=raw, duration_seconds=0, shot_count=0, total_chars=175, quality_mode="check")
        cue = "中景，阿青独自站在站台上，风掀起衣角和发丝，她嘴唇微动，轻声说"
        tail = "近景，她用右手压住橙色的票根防止被风吹走，抬起头目光投向前方轨道"
        self.replies.append(shots(cue,tail))
        text, _, _, _, report = self.run_node(**opts)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(report["repair_calls"],0)
        self.assertEqual(report["restored_script_dialogue_shots"],[1])
        self.assertIn("restored_empty_script_dialogue",report["warnings"])
        self.assertEqual(text.count("站台的风真大"),1)
        self.assertIn("轻声说“站台的风真大”。", text.splitlines()[0])
        self.assertIn(tail,text.splitlines()[1])
        # The same fixture on the installed 0.4.10 wheel omits "独自"
        # and places the reporting verb directly after the mouth movement.
        native = "中景，阿青站在站台上，风掀起她的衣角和发丝，嘴唇微动轻声说"
        self.replies.append(shots(native, tail))
        answer = self.run_node(**opts)
        self.assertIn(native+"“站台的风真大”。", answer[0])
        self.assertEqual(answer[-1]["restored_script_dialogue_shots"],[1])
        self.assertEqual(answer[-1]["generation_calls"],1)
        self.assertEqual(answer[-1]["repair_calls"],0)
        for a, b in ((cue+"“快看”。",tail), ("别人轻声说",tail), ("阿青没有轻声说",tail),
                     ("中景，阿青和小陈同框，嘴唇微动轻声说",tail),
                     ("中景，阿青站在站台上，另一位女子嘴唇微动轻声说",tail),
                     ("中景，阿青站在站台上，转向身旁的人，嘴唇微动轻声说",tail),
                     ("中景，阿青站在站台上，小红看着阿明，嘴唇微动轻声说",tail),
                     ("中景，阿青站在老陈右侧，嘴唇微动轻声说",tail),
                     ("阿青独自站在门前，阿红走来，轻声说",tail),
                     ("阿青独自看海，不愿开口，轻声说",tail),
                     ("阿青低头看鞋。",tail), (cue,tail+"，她说“站台的风真大”。"),
                     ("阿青和小陈同框，小陈轻声说",tail)):
            self.replies.append(shots(a,b))
            with self.assertRaisesRegex(ValueError,"漏写|放错"):
                self.run_node(**opts)

    def test_script_positions_do_not_move_and_offline_does_not_duplicate_labels(self):
        raw = "0-2秒：老人说‘来了’。\n2-7秒：门合上。"
        options = dict(prompt=raw, duration_seconds=0, shot_count=0)
        before = self.run_node(**options, api_mode="T8 Offline")
        self.assertFalse(self.calls)
        self.assertIn("镜头01（0–2秒）：老人说‘来了’。", before[0])
        self.assertEqual(before[0].count("0-2秒"), 0)
        self.replies.extend([shots("老人凝望。", "老人说‘来了’，门合上。"), shots("老人说‘来了’。", "门合上。")])
        done = self.run_node(**options, quality_mode="repair")
        self.assertEqual(done[1]["shot_count"], 2)
        self.assertIn("script_event", str(self.calls[0]))
        self.assertEqual(done[4]["repair_calls"], 1)
        self.assertIn("来了", done[0].splitlines()[0])
        self.assertNotIn("来了", done[0].splitlines()[-1])

    def test_offline_no_fallback(self):
        data = self.run_node(api_mode="T8 Offline", prompt="台词 {不替换}。\n灯光熄灭。", shot_count=2)
        self.assertFalse(self.calls)
        self.assertIn("{不替换}", data[0])
        self.assertEqual(data[4]["generation_calls"], 0)
        with self.assertRaisesRegex(ValueError, "排版"):
            self.run_node(api_mode="T8 Offline", task_type="revise", original_prompt="门打开。", edit_excerpt="门")
        with self.assertRaises(ValueError):
            self.run_node(api_mode="T8 Offline", shot_count=2, prompt="一行。")
        self.assertFalse(self.calls)

    def test_advisory_state_checks_do_not_rewrite_the_script(self):
        lines = ["甲右手握住钥匙向右走，随后把钥匙交给乙。", "乙右手持钥匙向右。", "甲左手握住钥匙向左走。"]
        data = self.run_node(api_mode="T8 Offline", prompt="\n".join(lines), shot_count=3)
        found = [kind for item in data[4]["continuity"]["findings"] for kind in item["check"]]
        self.assertIn("prop_owner_reappears", found)
        self.assertIn("prop_hand_change_without_transfer", found)
        self.assertIn("screen_direction_reversal_review", found)
        self.assertEqual(data[3]["segments"][0]["cut_count"], 2)
        for line in lines:
            self.assertIn(line, data[0])
        data = self.run_node(api_mode="T8 Offline", prompt="右手拎箱向右行进。\n转身换手，左手拎箱向左回到起点，无缝循环。", shot_count=2)
        self.assertEqual([item["check"] for item in data[4]["continuity"]["findings"]], [["loop_direction_mismatch"]])
        self.assertEqual(self.calls, [])

    def test_short_form_anchor_and_audio_delivery_same_clock(self):
        self.replies.append("水滴落入湖面。")
        p, s, _, plan, _ = self.run_node(duration_seconds=2, target_channel="zzai", keep="last", bpm=120)
        self.assertIn("2至4秒", p)
        self.assertNotIn("裁取", p)
        self.assertEqual(s["keep_window"], [2, 4])
        self.assertEqual(plan["segments"][0]["shots"][0]["beat_grid"][-1]["generation"], 3.5)

    def test_local_chunking_uses_one_context_and_stable_ids(self):
        class Writer:
            def __init__(self, settings, vision):
                events.append((settings.model_filename, vision))

            def __enter__(self):
                return self

            def __exit__(self, *errors):
                events.append("unload")

            def complete(self, msgs, **opts):
                keys = opts["response_format"]["schema"]["required"]
                events.append(keys)
                selfcheck.assertTrue(opts["require_complete"])
                selfcheck.assertNotIn("loopback-test-only", str(msgs))
                selfcheck.assertLessEqual(opts["max_tokens"], 2048)
                return json.dumps({k: {"camera": "侧面", "action": f"演员移动至舞台标记 {int(k[1:])}。", "sound": ""}
                                   for k in reversed(keys)})
        events, selfcheck = [], self
        with patch.object(runtime, "LocalQwenProvider", Writer), patch.object(runtime.host, "_provider_config",
                side_effect=AssertionError("local path requested cloud credentials")):
            p, s, _, timeline, report = self.run_node(api_mode=runtime.LOCAL_QWEN_API_MODE, local_model="test.gguf",
                shot_count=60, duration_seconds=45, total_chars=3500, local_context_size=16384, local_max_tokens=2048)
        self.assertFalse(self.calls)
        self.assertEqual(events[0], ("test.gguf", False))
        self.assertEqual(events[-1], "unload")
        self.assertEqual(len(events)-2, report["generation_calls"])
        self.assertEqual([i for row in events[1:-1] for i in row], ["s%03d" % i for i in range(1, 61)])
        self.assertEqual(s["shot_count"], 60)
        self.assertEqual(p.count("镜头"), 60)
        self.assertIn("舞台标记 60", p.splitlines()[-1])
        self.assertEqual(len(timeline["segments"][0]["shots"]), 60)


class VideoEvidence(unittest.TestCase):
    def test_short_video_measures_both_changes_and_never_paints_labels_or_padding(self):
        import av
        stream = BytesIO()
        with av.open(stream, "w", format="mp4") as output:
            track = output.add_stream("mpeg4", rate=2)
            track.width, track.height, track.pix_fmt = 128, 96, "yuv420p"
            for color in range(3):
                image = np.zeros((96, 128, 3), np.uint8)
                image[:, :, color] = 255
                for _ in range(2):
                    for packet in track.encode(av.VideoFrame.from_ndarray(image, format="rgb24")):
                        output.mux(packet)
            for packet in track.encode(None):
                output.mux(packet)
        stream.seek(13)

        class Clip:
            def get_active_trim_window(self):
                return 0, 3

            def get_stream_source(self):
                return stream

            def get_duration(self):
                return 3

        for fps, times, intervals in [(2,[0,.5,1,1.5,2,2.5],[[.5,1],[1.5,2]]),
                                      (1,[0,1,2,2.5],[[0,1],[1,2]])]:
            sheets, info = runtime.media.sample_clip(Clip(),fps,1)
            self.assertEqual(stream.tell(),13)
            self.assertEqual(info["samples"],times)
            self.assertEqual(info["possible_cut_intervals"],intervals)
            self.assertEqual([x[0] for x in info["sample_time_mean_rgb"]],times)
            self.assertEqual(len(sheets),1)
            height, width = sheets[0].shape[1:3]
            layout = info["sample_layout"][0]
            self.assertEqual(layout["rows"] * layout["columns"],len(times))
            self.assertEqual(height * width,128*96*len(times))
            # Compression may turn 255 into 253: tolerate that, but not
            # artificial dark gutters or white timestamp labels.
            self.assertTrue(np.all(sheets[0].max(axis=-1) >= 240))
            self.assertTrue(np.all(np.sort(sheets[0],axis=-1)[...,1] < 10))

        # A short sequence fits the local visual budget without any grid.
        single, info = runtime.media.sample_clip(Clip(),2,3,individual=True)
        self.assertEqual(len(single),3)
        self.assertTrue(info["spatially_uniform_samples"])
        self.assertEqual([x["sample_times"] for x in info["sample_layout"]],[[0,.5],[1,1.5],[2,2.5]])
        self.assertEqual([int(np.argmax(img[0,0,0])) for img in single],[0,1,2])
        base = dict(operation="reconstruct",script=[],locked=[])
        for plain, wanted in (("依次重建三个镜头，每镜只写主体的颜色和位置。",True),
                              ("Only describe the shapes in each view.",True),
                              ("先只写颜色，然后镜头跟拍她的动作。",False),
                              ("Only describe the camera motion.",False),
                              ("将拍摄素材改成动作片。",False)):
            self.assertEqual(runtime.director._states_only(dict(base,plain=plain)),wanted)
        cues = [{}, {}, {}]
        shots = [{"delivery":[i,i+1]} for i in range(3)]
        self.assertTrue(runtime.director._map_views(cues,shots,info,0,3))
        self.assertEqual([c["video_pages"] for c in cues],[[1],[2],[3]])
        # Use delivery offsets, not generated or padded time. A requested
        # retime is not a license to pretend the source and cut align.
        cues = [{}]
        self.assertTrue(runtime.director._map_views(cues,shots[:1],info,2,3))
        self.assertEqual(cues,[{"video_pages":[3]}])
        for unavailable in ({"duration":3}, {**info,"duration":6}):
            cues = [{}]
            self.assertFalse(runtime.director._map_views(cues,shots[:1],unavailable,0,3))
            self.assertEqual(cues,[{}])
        compact, _ = runtime.media.sample_clip(Clip(),2,2,individual=True)
        self.assertLessEqual(len(compact),2)

    def test_analysis_does_not_present_transition_inferences_as_observations(self):
        for observed, keep in (("画面由亮转暗。变化发生在固定的时间间隔内，没有渐变或混合过渡。","画面由亮转暗。"),
                               ("The samples differ. A hard cut occurs at regular intervals.","The samples differ.")):
            diag = {"warnings":[]}
            result = runtime.output._sampled_analysis(
                dict(observations=observed, limits="看不到精确过渡。", suggestions="考虑使用硬切。"),diag,True)
            self.assertEqual(result["observations"],keep)
            self.assertEqual(result["limits"],"看不到精确过渡。")
            self.assertEqual(result["suggestions"],"考虑使用硬切。")
            self.assertEqual(diag["unverified_model_timing"]["observations"],observed)
        for original, visible in (
            ("画面初始为纯红色，随后瞬间切换至纯绿色，最后变为纯蓝色。","画面初始为纯红色，随后切换至纯绿色，最后变为纯蓝色。"),
            ("Red immediately changes to green.","Red changes to green."),
            ("背景变蓝。随后发生瞬时跳变。","背景变蓝。"),
        ):
            report = {"warnings":[]}
            view = runtime.output._sampled_analysis(
                dict(observations=original, limits="观察不完整。", suggestions=""),report,True)
            self.assertEqual(view["observations"],visible)
            self.assertEqual(report["unverified_model_timing"]["observations"],original)
        for limit, zh in (("无",True), ("未发现明显盲区。",True), ("No limitations.",False)):
            report = {"warnings":[]}
            view = runtime.output._sampled_analysis(
                dict(observations="Red square.", limits=limit, suggestions=""),report,zh)
            self.assertIn("采样间隔" if zh else "between samples",view["limits"])
            self.assertEqual(report["unverified_model_timing"]["limits"],limit)

    def test_active_window_has_real_samples_and_gap_warning(self):
        import av
        stream = BytesIO()
        with av.open(stream, "w", format="mp4") as output:
            track = output.add_stream("mpeg4", rate=10)
            track.width, track.height, track.pix_fmt = 128, 96, "yuv420p"
            for i in range(40):
                array = np.full((96, 128, 3), int(i >= 20)*230, np.uint8)
                for packet in track.encode(av.VideoFrame.from_ndarray(array, format="rgb24")):
                    output.mux(packet)
            for packet in track.encode(None):
                output.mux(packet)
        stream.seek(31)

        class Clip:
            def get_active_trim_window(self):
                return .5, 3

            def get_stream_source(self):
                return stream

            def get_duration(self):
                return 4

        sheets, evidence = runtime.media.sample_clip(Clip(), 4, 1)
        self.assertEqual(stream.tell(), 31)
        self.assertEqual(evidence["time_source"], "PTS")
        self.assertFalse(evidence["continuous_coverage"])
        self.assertAlmostEqual(evidence["samples"][0], 0)
        self.assertAlmostEqual(evidence["samples"][-1], 2.9)
        self.assertTrue(any(a < 1.5 <= b for a, b in evidence["possible_cut_intervals"]))
        self.assertGreater(evidence["largest_gap"], 0)
        self.assertEqual(sheets[0].shape[0], 1)
        anchors = evidence["sample_time_mean_rgb"]
        self.assertLess(max(anchors[0][1:]), 8)
        self.assertGreater(min(anchors[-1][1:]), 220)
        self.assertIn("未逐帧核对", runtime.output._observation_header(evidence, True))
        self.assertIn("平均 RGB", runtime.output._observation_header(evidence, True))
        diag = {"warnings": []}
        view = runtime.output._sampled_analysis(
            {"observations": "1.25秒时立刻变白。从1.25s开始持续曝光。观察到00:04黑屏。画面从暗转亮。", "limits": "看不到精确过渡。", "suggestions": "保留半秒。"},
            diag, True)
        self.assertEqual(view["observations"], "画面从暗转亮。")
        self.assertIn("1.25秒", diag["unverified_model_timing"]["observations"])
        self.assertIn("no verified cut times", runtime.output._observation_header(evidence, False))
