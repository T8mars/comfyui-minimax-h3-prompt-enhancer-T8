import json
import unittest
from types import SimpleNamespace

from happywan_contract import ContractError, build_outputs, output_instruction, prepare_task, quality_feedback


def task(mode="text", *, images=None, videos=None, audios=None, first=None, last=None, source=None, **values):
    return prepare_task({"task_type":mode, "prompt":"窗边的猫抬头。", **values},
                        images or {}, videos or {}, audios or {}, first, last, source)


class Video:
    def __init__(self, duration=3., fps=24., dims=(420,240)):
        self.duration, self.fps, self.dims = duration, fps, dims

    def get_duration(self):
        return self.duration

    def get_frame_rate(self):
        return self.fps

    def get_dimensions(self):
        return self.dims


class HappyWanContractTests(unittest.TestCase):
    def test_explicit_prompt_count_is_separate_from_shots_and_length(self):
        plan = task(duration_seconds=13, prompt_count=3, active_part=2, shot_count=2, target_chars=140)
        self.assertEqual(plan["durations"], [5, 4, 4])
        self.assertEqual(plan["settings"]["duration"], 4)
        self.assertEqual(plan["fixed_shot_count"], 2)
        self.assertEqual(plan["target_chars"], 140)
        self.assertIn("Exactly 3 segment(s)", output_instruction(plan))
        self.assertEqual(task(prompt_count=3)["durations"], [-1, -1, -1])
        self.assertEqual(task(duration_seconds=85, prompt_count=0)["durations"], [40, 45])
        for duration, count in [(5, 3), (91, 2), (5, -1), (-1, 101)]:
            with self.assertRaisesRegex(ContractError, "prompt_count"):
                task(duration_seconds=duration, prompt_count=count)
        with self.assertRaisesRegex(ContractError, "edit_single_prompt"):
            task("edit", source=Video(), prompt="只修改杯子颜色，其他不变。", prompt_count=2)

    def test_dense_shots_from_brief_must_cover_the_full_duration(self):
        import re
        t=task(prompt="女人跳KPOP，45秒视频，60个镜头", duration_seconds=45, shot_count=0)
        self.assertEqual(t["fixed_shot_count"],60)
        self.assertIn("exactly 60 distinct shots", output_instruction(t))
        self.assertIn("0.7–0.8", output_instruction(t))
        self.assertIn("Seconds available per shot in each part, in order: 1.0, 0.8",
                      output_instruction(task(duration_seconds=9, prompt_count=2, shot_count=5)))
        self.assertNotIn("Seconds available per shot", output_instruction(task(duration_seconds=-1, shot_count=5)))
        with self.assertRaisesRegex(ContractError, "shot_count_mismatch"):
            build_outputs(t, "共60个镜头，第1–10镜：推近。第11–25镜：全身。最后5秒定格。")
        shots=[dict(camera="侧面中景", action=f"舞者第{i+1}拍移步，右肩下沉。") for i in range(60)]
        seg=dict(summary="舞者踩点。",setting="排练室，低音鼓点。",binding="",shots=shots,handoff="")
        def render():
            return build_outputs(t,json.dumps({"segments":[seg]}))[0]
        result=render()
        spans=re.findall(r"^镜头(\d+)：(\d+:\d+\.\d)–(\d+:\d+\.\d) ",result,re.M)
        self.assertEqual([int(v[0]) for v in spans],list(range(1,61)))
        self.assertEqual((spans[0][1],spans[-1][2]),("00:00.0","00:45.0"))
        self.assertTrue(all(a[2]==b[1] for a,b in zip(spans,spans[1:])))
        self.assertIn("【分镜设计】",result)
        self.assertIn("侧面中景，舞者第1拍移步", result)
        for key in ("camera", "action"):
            val=shots[1].pop(key)
            with self.assertRaisesRegex(ContractError,"expected_camera_and_action"):
                render()
            shots[1][key]=val
        shots[1]=shots[0]
        with self.assertRaisesRegex(ContractError,"duplicate_shot"):
            render()
        shots.pop()
        with self.assertRaisesRegex(ContractError,"shot_count_mismatch"):
            render()

    def test_dense_shots_respect_explicit_widget_and_do_not_parse_dialogue(self):
        self.assertEqual(task(prompt="写着「60个镜头」的书。")["fixed_shot_count"],0)
        self.assertEqual(task(prompt="这个动作分60个镜头",shot_count=4)["fixed_shot_count"],4)
        self.assertEqual(task(prompt="KPOP, 60 shots")["fixed_shot_count"],60)
        with self.assertRaisesRegex(ContractError,"shot_duration_too_short"):
            task(shot_count=21,duration_seconds=2)
        with self.assertRaisesRegex(ContractError,"shot_count_out_of_range"):
            task(shot_count=100,duration_seconds=45)

    def test_simple_five_strings_native_not_billable(self):
        t = task("auto", target_model="happywan-prime", video_seed=2147483647, seed=1)
        out = build_outputs(t, "猫抬头看向窗外。")
        self.assertEqual(len(out), 5)
        self.assertEqual(out[0], "猫抬头看向窗外。")
        for s in out[1:]:
            self.assertIn("schema_version", json.loads(s))
        self.assertEqual(json.loads(out[1])["video_seed"], 2147483647)
        self.assertNotIn("seed",json.loads(out[1]))
        self.assertFalse(json.loads(out[4])["downstream_video_submitted"])

    def test_total_prompt_length_is_shared_not_multiplied(self):
        t=task(duration_seconds=12,prompt_count=3,total_chars=1001,target_chars=700)
        self.assertEqual(t["part_char_targets"],[334,334,333])
        self.assertIn("1001 characters TOTAL",output_instruction(t))
        self.assertNotIn("700 characters per part",output_instruction(t))
        self.assertEqual(task(duration_seconds=85,target_chars=200)["part_char_targets"],[200,200])
        for v in [-1,1,25001]:
            with self.assertRaisesRegex(ContractError,"total_chars"):
                task(duration_seconds=12,prompt_count=3,total_chars=v)
        one=task(duration_seconds=45,total_chars=2800)
        text="窗边的猫抬头望向天空。"
        report=json.loads(build_outputs(one,text)[4])
        self.assertEqual((report["total_chars_target"],report["actual_prompt_chars"]),(2800,len(text)))

    def test_invalid_runtime_part_reports_correct_field_before_writing(self):
        with self.assertRaisesRegex(ContractError, "active_part_out_of_range.*1 段.*42 段.*每段镜数"):
            task(duration_seconds=45, active_part=42, shot_count=0)
        with self.assertRaisesRegex(ContractError, "Select part 1–2"):
            task(duration_seconds=85, active_part=3)

    def test_auto_split_and_current_part(self):
        self.assertEqual(task(duration_seconds="-1")["durations"],[-1])
        for total in [2,45,46,85,90,91,180,3600]:
            parts = task(duration_seconds=total)["durations"]
            self.assertEqual(sum(parts), total)
            self.assertTrue(all(2 <= d <= 45 for d in parts))
        t = task(duration_seconds=85, active_part=2)
        self.assertEqual(t["durations"],[40,45])
        self.assertIn("Exactly 2", output_instruction(t))
        raw = json.dumps({"segments":[{"prompt":"甲独自站在门边。","handoff":"杯在桌上。"},
                                       {"prompt":"甲站在门边，桌上留着杯子。"}]})
        out = build_outputs(t, raw)
        self.assertEqual(out[0], "甲站在门边，桌上留着杯子。")
        self.assertEqual(json.loads(out[1])["duration"],45)
        self.assertEqual(json.loads(out[3])["segments"][1]["starts_at"],0)
        with self.assertRaisesRegex(ContractError,"segment_count"):
            build_outputs(t,'{"segments":[{"prompt":"one"}]}')
        for bad in [1,0,-2,2.1,True]:
            with self.subTest(bad=bad), self.assertRaises(ContractError):
                task(duration_seconds=bad)
        with self.assertRaisesRegex(ContractError,"active_part"):
            task(duration_seconds=5,active_part=2)

    def test_sparse_typed_refs_and_quoted_literal(self):
        t = task("reference", images={"image3":object(),"image4":None,"image8":object()}, audios={"audio1":object()},
                 locked_text="@Image3", media_roles_json='{"image8":{"role":"衣服","source_window":[1,2],"target_window":"开头"}}')
        self.assertEqual([(r["slot"],r["ref"]) for r in t["bindings"]],
                         [("image3","@Image1"),("image8","@Image2"),("audio1","@Audio1")])
        out=build_outputs(t,'以图2的衣服为准，招牌上写着“@Image3”，按音频1节奏剪辑。')
        self.assertEqual(out[0],'以@Image2的衣服为准，招牌上写着“@Image3”，按@Audio1节奏剪辑。')
        self.assertIn("quoted_reference_token_may_be_reinterpreted_by_official_downstream",json.loads(out[4])["warnings"])
        with self.assertRaisesRegex(ContractError,"unbound_reference"):
            build_outputs(t,"招牌写“@Image3”。背后参照图4。")
        with self.assertRaisesRegex(ContractError,"disconnected"):
            task("reference",images={"image2":object()},media_roles_json='{"image1":"人物"}')
        t=task("reference",videos={"video2":Video()},target_channel="bailian")
        self.assertEqual(build_outputs(t,"@Video1 只提供运镜。")[0],"视频1 只提供运镜。")

    def test_media_only_needs_intent(self):
        with self.assertRaisesRegex(ContractError,"prompt_or"):
            task("reference",images={"image1":object()},prompt="")
        t=task("reference",images={"image1":object()},prompt="",media_roles_json='{"image1":"商品居中展示"}')
        self.assertEqual(t["mode"],"reference")
        with self.assertRaisesRegex(ContractError, "prompt_or"):
            task("edit",source=Video(),prompt="")

    def test_scoped_actor_attribute_and_per_part_target_windows(self):
        images={"image3":object()}
        def plan(entry):
            return task("reference",images=images,duration_seconds=85,media_roles_json=json.dumps({"image3":entry}))
        t=plan({"role":"衣服","part":2,"actor":"阿南","attribute":"外套","source_window":"转身露出袖口时","target_window":[39,45]})
        b=t["bindings"][0]
        self.assertEqual((b["part"],b["actor"],b["attribute"],b["target_window_scope"]),(2,"阿南","外套","specified_part_local"))
        self.assertEqual(b["source_window"],"转身露出袖口时")
        for entry in ({"part":1,"target_window":[39,45]},{"target_window":[39,45]},{"part":3},{"part":0},{"part":True},
                      {"part":"2"},{"actor":3},{"attribute":" "}):
            with self.subTest(entry=entry),self.assertRaises(ContractError):
                plan(entry)
        self.assertEqual(plan({"target_window":[0,40]})["bindings"][0]["target_window_scope"],"all_parts_local")
        with self.assertRaisesRegex(ContractError,"outside_assigned_part"):
            build_outputs(t,json.dumps({"segments":[{"prompt":"参照图1的袖口。"},{"prompt":"阿南走出。"}]}))
        good=build_outputs(t,json.dumps({"segments":[{"prompt":"阿南到场。","handoff":"外套未变"},{"prompt":"参照图1的外套。"}]}))
        self.assertEqual(json.loads(good[2])["bindings"][0]["target_window"],[39,45])

    def test_auto_window_bounds_event_text_and_extension_direction(self):
        source=Video(12)
        def edit(window):
            return task("edit",source=source,media_roles_json={"source_video":{"target_window":window}})
        self.assertEqual(edit([11,12])["settings"]["duration"],-1)
        with self.assertRaisesRegex(ContractError,"target_window_exceeds"):
            edit([11,12.2])
        self.assertEqual(edit("听见第一声铃响后")["bindings"][0]["target_window"],"听见第一声铃响后")
        with self.assertRaisesRegex(ContractError,"target_window_exceeds"):
            task("reference",images={"image1":object()},duration_seconds=-1,media_roles_json={"image1":{"target_window":[0,46]}})
        for channel in ("comfy","bailian","runninghub"):
            for mode,relation in (("extend_forward","after_source"),("extend_backward","before_source"),("extend_both","both_ends")):
                with self.subTest(channel=channel,mode=mode):
                    t=task(mode,source=source,target_channel=channel)
                    inp="从结尾续写。" if mode=="extend_forward" else "描写源片之前的动作。" if mode=="extend_backward" else "规划前后片段。"
                    s=json.loads(build_outputs(t,inp)[1])
                    self.assertEqual(s["extension_direction"],relation)
                    self.assertEqual(s["duration_scope"],"source_plus_new_parts" if mode=="extend_both" else "new_part_only")

    def test_keyframe_exclusivity_auto_and_missing_frames(self):
        for mode,first,last in [("first",object(),None),("last",None,object()),("first_last",object(),object())]:
            t=task("auto",first=first,last=last,prompt="")
            self.assertEqual((t["mode"],t["settings"]["reference_task_type"]), (mode,"auto"))
            self.assertTrue(all(b["ref"] in {"first_frame","last_frame"} for b in t["bindings"]))
        with self.assertRaisesRegex(ContractError,"keyframe"):
            task("last",first=object())
        with self.assertRaisesRegex(ContractError,"mutually"):
            task("first",first=object(),images={"image1":object()})

    def test_source_edit_and_scope(self):
        t=task("edit",source=Video(), videos={"video3":Video()},duration_seconds=30,ratio="9:16",
               prompt="只换音色，其他保持不变。")
        self.assertEqual([b["ref"] for b in t["bindings"]], ["@Video1","@Video2"])
        self.assertEqual((t["settings"]["ratio"],t["settings"]["duration"]),("adaptive",-1))
        self.assertEqual(build_outputs(t,"只替换视频1的音色，其余保持不变。")[0],"只替换@Video1的音色，其余保持不变。")
        for bad in ("@Video1中有一名演员。", "@Video1：替换音色，并切到特写。"):
            with self.subTest(bad=bad), self.assertRaises(ContractError):
                build_outputs(t,bad)

    def test_extensions_and_plan_only(self):
        for mode in ("extend_forward","extend_backward","extend_both"):
            t=task(mode,source=Video())
            self.assertEqual(t["settings"]["ratio"],"adaptive")
            self.assertEqual(t["settings"]["plan_only"],mode=="extend_both")
            with self.assertRaisesRegex(ContractError,"single_source"):
                task(mode,source=Video(),audios={"audio1":object()})
        with self.assertRaisesRegex(ContractError,"second_video"):
            task("bridge",source=Video())
        t=task("bridge",source=Video(),videos={"video1":Video()})
        self.assertTrue(t["settings"]["plan_only"])
        self.assertIsNone(t["settings"]["reference_task_type"])
        self.assertTrue(task(target_channel="runninghub")["settings"]["plan_only"])

    def test_boundaries_and_known_media_metadata(self):
        images = {f"image{i}":object() for i in range(1,51)}
        t=task("reference", images=images)
        self.assertEqual(len(t["bindings"]),50)
        with self.assertRaisesRegex(ContractError,"too_many"):
            task("reference",images={**images,"image51":object()})
        for v in (Video(46), Video(1), Video(3,23),Video(3,24,(239,240)),Video(3,24,(3000,240))):
            with self.assertRaises(ContractError):
                task("edit",source=v)
        with self.assertRaisesRegex(ContractError,"total_duration"):
            task("edit",source=Video(44),videos={"video1":Video(2)})
        with self.assertRaisesRegex(ContractError,"too_many"):
            task("edit",source=Video(),videos={f"video{i}":Video() for i in range(1,11)})
        audio={"sample_rate":48000,"waveform":SimpleNamespace(shape=(1,2,48000*23))}
        with self.assertRaisesRegex(ContractError,"total_duration"):
            task("reference",audios={"audio1":audio,"audio2":audio})
        with self.assertRaisesRegex(ContractError,"one_BHWC"):
            task("reference",images={"image1":SimpleNamespace(shape=(2,240,240,3))})

    def test_literal_lock_speaker_protocol_and_novel_speech(self):
        t=task(prompt="小安说：「不要回头！」，招牌写“45秒”。",constraints="固定机位")
        good="小安说：「不要回头！」，店内门牌写“45秒”。"
        self.assertEqual(build_outputs(t,good)[0],good)
        for bad in ("小安说：「不要回头」，门牌写“45秒”。",good.replace("小安","小李"),
                    "<d>[Chinese]hello</d> "+good):
            with self.assertRaises(ContractError):
                build_outputs(t,bad)
        with self.assertRaisesRegex(ContractError,"unrequested_spoken"):
            build_outputs(task(prompt="场景无对白。"),"小安说：「走！」")

    def test_speaker_is_not_delivery_modifier_or_addressee(self):
        t=task(prompt="固定双人中景，甲轻声对乙说“等我”。乙不说话，抬眼看甲又低头继续缝纽扣。两人反应不同。")
        for good in ("甲面向乙，嘴唇轻动，用轻柔语气说「等我」。乙听到后不说话。",
                     "甲面朝乙，目光恳切而柔和，嘴唇微启轻声说「等我」。乙低头缝纽扣。",
                     "甲对着乙低声说「等我」。",
                     "甲说「等我」。"):
            with self.subTest(good=good):
                self.assertEqual(quality_feedback(t,good),())
        for ambiguous in ("用轻柔语气说「等我」。","她低声说「等我」。","暗自忐忑地说「等我」。"):
            self.assertEqual(quality_feedback(t,ambiguous),("check_speaker_alignment",))
        for wrong in ("乙对甲说「等我」。","甲看向乙，乙低声说「等我」。"):
            with self.assertRaisesRegex(ContractError,"explicit_speaker_changed"):
                quality_feedback(t,wrong)
        e=task(prompt='Alice quietly says to Bob, "Wait here".')
        self.assertEqual(quality_feedback(e,'Alice said, "Wait here".'),())
        with self.assertRaisesRegex(ContractError,"explicit_speaker_changed"):
            build_outputs(e,'Bob says to Alice, "Wait here".')

    def test_repeated_line_can_have_multiple_authorized_speakers(self):
        t=task(prompt="甲说「好」。乙低声说「好」。")
        for out in ("甲低声对乙说「好」。乙对甲说「好」。","甲和乙齐声说「好」。"):
            self.assertEqual(quality_feedback(t,out),())
        with self.assertRaisesRegex(ContractError,"explicit_speaker_changed"):
            build_outputs(t,"丙说「好」。")

    def test_response_caps_fences_deliverables_redaction(self):
        t=task()
        self.assertEqual(len(build_outputs(t,"猫"*25000)[0]),25000)
        with self.assertRaisesRegex(ContractError,"25000"):
            build_outputs(t,"猫"*25001)
        for bad in ('{broken', '{"prompt":"not segments"}', '{"segments":[],"segments":[]}'):
            with self.subTest(bad=bad), self.assertRaises(ContractError):
                build_outputs(t,bad)
        t=task("reference", images={"image1":object()}, include_delivery_plan=True)
        raw='{"segments":[{"prompt":"图1的发型保持一致。"}],"postproduction":{"cover":"无剧透双比例方案"}}'
        out=build_outputs(t,raw,{"api_key":"not-public","media_evidence":{"image1":"image_observed"},
                                 "service":"https://example.invalid/?sig=secret"})
        report=json.loads(out[-1])
        self.assertNotIn("api_key",report)
        self.assertEqual(report["service"],"[redacted]")
        self.assertEqual(json.loads(out[2])["bindings"][0]["evidence"],"image_observed")
        self.assertIn("postproduction",json.loads(out[3]))
        self.assertNotIn("postproduction",json.loads(build_outputs(task(),"cat")[3]))

    def test_quality_01_hard_gate_never_disabled_by_off(self):
        for mode in ("off","check","repair"):
            t=task(quality_mode=mode,locked_text="原样！")
            with self.subTest(mode=mode), self.assertRaisesRegex(ContractError,"locked_text"):
                quality_feedback(t,"原样。")
            with self.assertRaises(ContractError):
                build_outputs(t,"原样。")
            self.assertEqual(quality_feedback(t,"原样！"),())

    def test_quality_02_advisory_not_automatic_rejection(self):
        for mode in ("off","check","repair"):
            t=task(quality_mode=mode)
            raw="画幅：9:16，窗边的猫抬头。"
            out=build_outputs(t,raw)
            self.assertEqual(raw,out[0])
            expected=[] if mode=="off" else ["move_global_specs_outside_prompt:1"]
            self.assertEqual(list(quality_feedback(t,raw)),expected)
            self.assertEqual(json.loads(out[4])["warnings"],expected)

    def test_two_shots_request_camera_and_action_with_exact_timing(self):
        plan = task(prompt="列车缓缓驶过石桥。", duration_seconds=10, shot_count=2, total_chars=220)
        self.assertIn("exactly 2 distinct shots", output_instruction(plan))
        segment = {
            "summary": "列车驶过石桥。", "setting": "雨后清晨，水面泛起细纹。",
            "shots": [
                {"camera": "远景", "action": "蓝色列车从雾中驶来。"},
                {"camera": "固定机位", "action": "车尾驶出画面，水中倒影散开。"},
            ],
        }
        result = build_outputs(plan, json.dumps({"segments": [segment]}, ensure_ascii=False))
        self.assertIn("镜头01：00:00.0–00:05.0", result[0])
        self.assertIn("镜头02：00:05.0–00:10.0", result[0])
        self.assertEqual(json.loads(result[4])["shots_per_part"], 2)
        segment["shots"].pop()
        segment["prompt"] = "列车驶上桥。"  # do not hide an invalid structured response
        with self.assertRaisesRegex(ContractError, "shot_count_mismatch"):
            build_outputs(plan, json.dumps({"segments": [segment]}))

    def test_two_shots_keeps_legacy_prose_without_claiming_generated_times(self):
        plan = task(shot_count=2, duration_seconds=10)
        text = "镜头一：列车驶上石桥。镜头二：水面映出桥影。"
        for old in (text, json.dumps({"segments": [{"prompt": text}]})):
            result = build_outputs(plan, old)
            self.assertEqual(result[0], text)
            self.assertNotIn("timing_policy", json.loads(result[4]))
        self.assertFalse(task("edit", source=Video(), prompt="背景改成雨天。", shot_count=2)["shot_list"])
        self.assertFalse(task(shot_count=1)["shot_list"])
        with self.assertRaisesRegex(ContractError, "shot_count_mismatch"):
            build_outputs(task(shot_count=3), text)

    def test_quality_03_shot_count_and_cut_scope(self):
        t=task(shot_count=2)
        good="镜头一：从门边看桌面。\n镜头二：杯中水晃动。"
        self.assertEqual(quality_feedback(t,good),())
        self.assertIn("numbered_shot_boundaries_not_explicit:1",quality_feedback(t,"门打开，桌上的水杯晃动。"))
        with self.assertRaisesRegex(ContractError,"numbered_shots"):
            build_outputs(t,good+"\n镜头三：灯熄灭。")
        with self.assertRaisesRegex(ContractError,"cut_violates"):
            build_outputs(task(shot_count=1),"切到特写。")
        self.assertEqual(quality_feedback(task(shot_count=1),"不要切到特写。"),())

    def test_quality_04_target_vs_source_windows(self):
        t=task(duration_seconds=6)
        self.assertEqual(quality_feedback(t,"00:00.0–00:06.0（全景）借源片7–9秒的落杯动作。"),())
        with self.assertRaisesRegex(ContractError,"target_timeline"):
            build_outputs(t,"00:00–00:07（动作）。")
        self.assertEqual(quality_feedback(task(duration_seconds=-1),"00:02–00:07（动作）。"),())
        with self.assertRaisesRegex(ContractError,"target_timeline"):
            quality_feedback(t,"00:04–00:03（倒置时窗）。")

    def test_quality_05_local_edit_scope_and_negative_directions(self):
        t=task("edit",source=Video(12),prompt="只换音色：原片7–9秒，其他不动。")
        self.assertEqual(quality_feedback(t,"只换@Video1的第7–9秒音色，不要改变构图。"),())
        self.assertIn("source_edit_locator_missing:1",quality_feedback(t,"只换@Video1的音色。"))
        with self.assertRaisesRegex(ContractError,"edit_time_outside"):
            quality_feedback(t,"替换@Video1的第3–7秒音色。")
        with self.assertRaisesRegex(ContractError,"visual_change"):
            quality_feedback(t,"替换@Video1的第7–9秒音色，并改变构图。")

    def test_quality_06_sound_and_offscreen_not_lip_source(self):
        with self.assertRaisesRegex(ContractError,"silence"):
            quality_feedback(task(audio=False),"加入配乐。")
        self.assertEqual(quality_feedback(task(audio=False),"不加入配乐。"),())
        t=task(prompt="只用旁白说：「走吧。」画中人不开口。")
        self.assertEqual(quality_feedback(t,"旁白说：「走吧。」角色闭口。"),())
        with self.assertRaisesRegex(ContractError,"lip_sync"):
            build_outputs(t,"旁白说：「走吧。」人物对口型。")

    def test_quality_07_handoff_and_requested_optional_plans(self):
        t=task(duration_seconds=85,include_delivery_plan=True)
        raw=json.dumps({"segments":[{"prompt":"人站在门边。"},{"prompt":"00:01–00:02（全景）人仍站在门边。"}]},ensure_ascii=False)
        self.assertEqual(set(quality_feedback(t,raw)),{"missing_handoff_for_next_part:1","start_independent_part_at_zero:2","requested_postproduction_not_returned"})
        data=json.loads(raw)
        data["segments"][0]["handoff"]="门边原位，杯在桌上。"
        data["segments"][1]["prompt"]="00:00–00:02（全景）人站在门边，杯在桌上。"
        data["postproduction"]={"joins":"核对杯子位置","covers":"16:9 和 4:3 采用开场悬念"}
        self.assertEqual(quality_feedback(t,json.dumps(data)),())

    def test_quality_08_video_submitted_not_frame_inspection_or_audio(self):
        t=task("reference",videos={"video1":Video()})
        out=build_outputs(t,"视频1仅提供镜头轨迹。",{"media_evidence":{"video1":"video_submitted"}})
        self.assertEqual(json.loads(out[2])["bindings"][0]["evidence"],"video_submitted")
        self.assertNotIn("audio_observed",out[2])
        self.assertEqual(quality_feedback(t,"视频1仅提供镜头轨迹。"),())

    def test_story_ledger_holds_origin_event_order_and_final_object_not_words(self):
        brief="一个雨夜，店员捡到钥匙，先找到与钥匙对应的旧锁，最后把钥匙交还失主。"
        t=task(prompt=brief,duration_seconds=85)
        self.assertEqual([b["order"] for b in t["story_beats"]],[1,2,3])
        self.assertEqual(t["locked_text"],[])
        def bundle(a,b):
            return json.dumps({"segments":[{"prompt":a,"handoff":"保留现场位置"},{"prompt":b}]},ensure_ascii=False)
        drift=bundle("年轻女人掌心有一把铜钥匙。店员接过钥匙，转身试锁。", "女人低头看着手中那把钥匙。店员拿起铜锁，将锁轻轻放入老人手心。")
        advisory=quality_feedback(t,drift)
        self.assertTrue(any("beat1:expected_finding_observed_receiving" in x for x in advisory))
        self.assertTrue(any("final_handoff_object_not_supported:beat3" in x for x in advisory))
        self.assertTrue(build_outputs(t,drift)[0])  # human review/Repair, not false certainty
        equivalent=bundle("雨水汇在柜台脚边。值班人弯腰拾起一枚黄铜钥匙，试开许久，铁柜底的旧挂锁终于应声弹开。",
                          "来认领的人在柜台前伸出手；值班人把钥匙轻轻放进对方掌心。")
        self.assertEqual(quality_feedback(t,equivalent),())
        self.assertNotIn(brief,build_outputs(t,equivalent)[0])

    def test_story_guards_generalize_no_role_guessing(self):
        t=task(prompt="邮差借到地图，先沿街核对门牌，最后把地图递给馆员。")
        self.assertTrue(any("expected_borrowing_observed_purchasing" in w for w in quality_feedback(t,"邮差买下地图，核对门牌，把地图递给馆员。")))
        self.assertTrue(any("final_recipient_changed" in w for w in quality_feedback(t,"邮差借来地图，沿街核对门牌。把地图递给邮差。")))
        self.assertEqual(quality_feedback(t,"邮差向邻居借用地图，顺着巷口编号走。在图书室，他将地图递进工作人员手里。"),())
        denied="邮差从未借到地图，核对门牌后，将地图交给馆员。"
        with self.assertRaisesRegex(ContractError,"explicit_absolute_denial"):
            build_outputs(t,denied)
        self.assertEqual(quality_feedback(t,"旁人误以为「邮差从未借到地图」。邮差借到地图，核对门牌，把地图还给馆员。"),())
        self.assertEqual(quality_feedback(t,"邮差听旁人猜测小林从未借到地图，核对门牌后，将地图交给馆员。"),())
        en=task(prompt="The courier bought a compass, then inspected the path, finally returned the compass to the guide.")
        self.assertTrue(any("expected_purchasing_observed_borrowing" in w for w in quality_feedback(en,"The courier borrowed the compass. After checking the path, he handed the compass back to the guide.")))
        reordered=task(prompt="先轻敲蓝门三次，然后沿着地面红线前行，最后拉开深绿抽屉。")
        self.assertIn("story_explicit_event_order_reversed:check_event_order_across_parts",quality_feedback(reordered,"拉开深绿抽屉。沿着地面红线前行。轻敲蓝门三次。"))
        simple=task(prompt="静物近景，保持摆放。")
        self.assertEqual(simple["story_beats"],[])

    def test_assigned_part_is_user_data_and_early_action_only_advisory(self):
        t=task(prompt="第一段等候。第二段把徽章放进柜子。",duration_seconds=50)
        self.assertEqual([(b["part"],b["event"]) for b in t["story_beats"]],[(1,"等候"),(2,"把徽章放进柜子")])
        self.assertIn("explicitly named addressee",output_instruction(t))
        def bundle(first,second="她收好胸针。"):
            return json.dumps({"segments":[{"prompt":first,"handoff":"在门口等候。"},{"prompt":second}]},ensure_ascii=False)
        early=bundle("维修工把徽章放进柜子。")
        self.assertEqual(quality_feedback(t,early),("story_action_completed_before_assigned_part:beat2:expected_part2_observed_part1",))
        self.assertIn("徽章",build_outputs(t,early)[0])
        for first in ("她差一点把徽章放进柜子。","她尚未把徽章放进柜子。","待完成：把徽章放进柜子。","她将要把徽章放进柜子。","把徽章放进柜子的动作只完成了一半。","把徽章放进柜子之前，她收回了手。","她把徽章放进衣袋。","她把纸条放进柜子。","她说「把徽章放进柜子」。"):
            with self.subTest(first=first):
                self.assertFalse(quality_feedback(t,bundle(first)))
        repeat=task(prompt="第一段把徽章放进柜子。第二段把徽章放进柜子。",duration_seconds=50)
        self.assertFalse(quality_feedback(repeat,early))
        en=task(prompt="Part 1: wait here. Part 2: hand the parcel to the courier.",duration_seconds=50)
        self.assertTrue(quality_feedback(en,bundle("She handed the parcel to the courier.")))
        self.assertFalse(quality_feedback(en,bundle("She almost handed the parcel to the courier.")))
        self.assertEqual(task(prompt="读出「第一段，等候。第二段，把徽章放进柜子」。")["story_beats"],[])

    def test_unrequested_bilingual_gloss_is_language_scoped_advisory_not_rewriting(self):
        t=task(output_language="中文")
        body="她追上前方一个撑伞的 elderly 老人。"
        warning="target_language_check_unrequested_english_gloss:part1:elderly"
        self.assertEqual(quality_feedback(t,body),(warning,))
        self.assertEqual(build_outputs(t,body)[0],body)
        for fields in ({"output_language":"English"},{"output_language":"中文","quality_mode":"off"},
                       {"output_language":"中文","system_prompt":"Keep the term elderly."},
                       {"output_language":"中文","locked_text":"elderly"}):
            self.assertFalse(quality_feedback(task(**fields),body))
        for kept in ("镜头用 bokeh 背景虚化；以 24fps 拍摄。","招牌写着「elderly 老人」。",
                     "她名叫 elderly 老人。","Elderly 老人站在窗边。","她戴着 young-model 徽章。"):
            with self.subTest(kept=kept):
                self.assertFalse(quality_feedback(t,kept))


if __name__ == "__main__":
    unittest.main()
