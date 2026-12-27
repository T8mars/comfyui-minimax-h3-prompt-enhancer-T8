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
