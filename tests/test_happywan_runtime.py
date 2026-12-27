"""Exercise the real HTTP transport against a local, deterministic chat server; never a paid video call."""
import importlib
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
import numpy as np

from test_directional_skills import h3

pkg=lambda mod: importlib.import_module(h3.__package__+"."+mod)
hw=pkg("happywan")
runtime=pkg("happywan_runtime")
contract=pkg("happywan_contract")
config=pkg("provider_config")

class HappyWanIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.calls=[]
        self.replies=["蓝杯立在石桌中央，窗帘轻晃。"]
        calls=self.calls; replies=self.replies
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                calls.append((self.path,json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                reply=replies.pop(0) if replies else "unexpected"
                content,reason=reply if isinstance(reply,tuple) else (reply,"stop")
                data=json.dumps({"id":"chat-test","choices":[{"message":{"role":"assistant","content":content},"finish_reason":reason}]}).encode()
                self.send_response(200); self.send_header("Content-Type","application/json")
                self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data)
            def log_message(self,*args): pass
        self.server=ThreadingHTTPServer(("127.0.0.1",0),Handler); self.thread=threading.Thread(target=self.server.serve_forever,daemon=True); self.thread.start()
        self.base=dict(prompt="蓝杯放在石桌上，固定镜头。",task_type="text",duration_seconds=5,api_mode=h3.OPENAI_API_MODE,
            api_key="placeholder",openai_base_url=f"http://127.0.0.1:{self.server.server_port}/v1",custom_model="local-contract",
            quality_mode="check",director_profile="basic",performance_mode=hw.PERFORMANCE_MODES[2])
    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(2)
    def use(self,**over):
        return hw.HappyWanPromptEnhancer.execute(**{**self.base,**over})
    def test_manual_prompt_count_drives_one_writer_call_and_segment_selection(self):
        self.replies[:]=[json.dumps({"segments":[
            {"prompt":"蓝杯立在石桌中央，窗帘轻晃。","handoff":"杯在桌上。"},
            {"prompt":"蓝杯在桌上，阳光落在杯沿。","handoff":"光照杯沿。"},
            {"prompt":"阳光下，蓝杯在桌上投下一道影子。"}]})]
        node=self.use(duration_seconds=12,prompt_count=3,active_part=2,shot_count=1,target_chars=150)
        self.assertEqual(len(self.calls),1)
        self.assertIn("Exactly 3 segment(s)",self.calls[0][1]["messages"][0]["content"])
        self.assertEqual(json.loads(node.result[1])["duration"],4)
        self.assertEqual(len(json.loads(node.result[3])["segments"]),3)
        self.assertIn("阳光落在杯沿",node.result[0])

    def test_structured_local_shot_list_budget_and_reference_binding(self):
        t=contract.prepare_task({"prompt":"女人跳KPOP，45秒视频，60个镜头","duration_seconds":45,
                                 "task_type":"reference"},{"image1":np.zeros((1,256,256,3))},{},{})
        segment=runtime.local_response_format(t)["schema"]["properties"]["segments"]["items"]
        shots=segment["properties"]["shots"]
        self.assertEqual(shots["type"],"object")
        self.assertEqual(list(shots["properties"]),list(t["dance_phrases"]))
        self.assertEqual([row["minItems"] for row in shots["properties"].values()],[10]*6)
        self.assertEqual([row["maxItems"] for row in shots["properties"].values()],[10]*6)
        entry=dict(summary="独舞。",binding="@Image1 参考人物。",setting="练习室，鼓点清晰。",
                   shots=[dict(camera="中景",action=f"舞者在第{i+1}拍收回右脚。") for i in range(60)],handoff="")
        for group in shots["properties"].values():
            self.assertEqual(group["items"]["required"],["camera","action"])
        result=contract.build_outputs(t,json.dumps({"segments":[entry]}))[0]
        self.assertIn("【参考素材绑定】@Image1",result)
        entry['binding']=""
        with self.assertRaisesRegex(contract.ContractError,"missing_shot_binding"):
            contract.build_outputs(t,json.dumps({"segments":[entry]}))

    def test_local_dance_six_phrases_one_provider_and_one_continuous_timeline(self):
        values=dict(prompt="女人跳KPOP，45秒视频，60个镜头。",shot_count=60,duration_seconds=45,
                    prompt_count=1,total_chars=3500,api_mode=runtime.LOCAL_QWEN_API_MODE,local_model="test.gguf")
        task=contract.prepare_task(values,{}, {}, {})
        phrases=list(task["dance_phrases"])
        responses=[]
        for index,name in enumerate(phrases):
            shots=[dict(camera="中景",action=f"舞者第{10*index+i+1}拍向外落地。") for i in range(10)]
            row={"shots":{name:shots}}
            if index==0:
                row.update(summary="独舞。",binding="",setting="灰色练习室，鼓点清晰。")
            if index==5:
                row["handoff"]="末拍定格。"
            responses.append(json.dumps({"segments":[row]},ensure_ascii=False))
        with patch.object(runtime,"LocalQwenProvider") as factory:
            complete=factory.return_value.__enter__.return_value.complete
            complete.side_effect=responses
            result=self.use(**values).result
            factory.assert_called_once()
            factory.return_value.__exit__.assert_called_once()
        self.assertEqual(complete.call_count,6)
        for i,call in enumerate(complete.call_args_list):
            self.assertIn(f"ONLY {phrases[i]}",call.args[0][0]["content"])
            self.assertIn("全片总字数包含六个乐句和时间码",call.args[0][1]["content"])
            self.assertEqual("FINAL phrase" in call.args[0][1]["content"], i==5)
            if i:
                self.assertIn("灰色练习室",call.args[0][1]["content"])
                self.assertIn(f"第{i*10}拍",call.args[0][1]["content"])
            schema=call.kwargs["response_format"]["schema"]
            fields=schema["properties"]["segments"]["items"]["properties"]
            self.assertEqual(list(fields["shots"]["properties"]),[phrases[i]])
            self.assertEqual(fields["shots"]["properties"][phrases[i]]["minItems"],10)
        lines=[line for line in result[0].splitlines() if line.startswith("镜头")]
        self.assertEqual(len(lines),60)
        self.assertIn("00:00.0",lines[0])
        self.assertIn("第1拍",lines[0])
        self.assertIn("00:45.0",lines[-1])
        self.assertIn("第60拍",lines[-1])
        self.assertEqual(len(json.loads(result[3])["segments"]),1)
        self.assertEqual(json.loads(result[4])["generation_calls"],6)
        with patch.object(runtime,"LocalQwenProvider") as factory:
            complete=factory.return_value.__enter__.return_value.complete
            complete.side_effect=[responses[0], responses[0]]
            with self.assertRaisesRegex(contract.ContractError,"invalid_local_dance_phrase"):
                self.use(**values)
            self.assertEqual(complete.call_count,2)
            factory.return_value.__exit__.assert_called_once()

    def test_local_dance_character_hint_accounts_for_elapsed_text_and_timecodes(self):
        task=contract.prepare_task(dict(prompt="KPOP dance",shot_count=60,total_chars=3500,duration_seconds=45),{},{},{})
        segment=dict(summary="独舞",binding="",setting="白色舞台",shots={"start":[dict(camera="中景",action="落地") for _ in range(10)]})
        short=runtime._phrase_length_hint(task,segment,10)
        self.assertIn("合计约 41",short)
        segment["shots"]["start"][0]["action"] = "步"*400
        self.assertIn("合计约 33",runtime._phrase_length_hint(task,segment,10))
        task["part_char_targets"]=[0]
        self.assertEqual(runtime._phrase_length_hint(task,segment,10),"")

    def test_local_dance_keeps_media_and_rejects_unsafe_or_duplicate_phrases(self):
        from unittest.mock import Mock
        task=contract.prepare_task({"prompt":"KPOP dance","shot_count":31,"duration_seconds":45,
                                    "task_type":"reference","postproduction":True},
                                   {"image1":np.zeros((1,256,256,3))},{},{})
        names=list(task["dance_phrases"])
        media={"type":"image_url","image_url":{"url":"fixture-only"}}
        messages=[{"role":"system","content":"rules"},
                  {"role":"user","content":[{"type":"text","text":"dance"},media]}]
        def run(provider):
            return runtime._local_dance(provider,messages,task,{},dict(seed=17),lambda k:k)
        def response(i,name):
            shots=[dict(camera="中景",action="迈步向左落地。")]*task["dance_phrases"][name]
            row={"shots":{name:shots}}
            obj={"segments":[row]}
            if i==0:
                row.update(summary="独舞",binding="@Image1 参考人物",setting="练习室")
            if i==5:
                row["handoff"]=""
                obj["postproduction"]={k:"测试" for k in ["joins","audio_continuity","cover_16_9","cover_4_3"]}
            return json.dumps(obj,ensure_ascii=False)
        replies=[response(i,name) for i,name in enumerate(names)]
        provider=Mock()
        provider.complete.side_effect=replies
        raw=run(provider)
        self.assertIn("postproduction",json.loads(raw))
        with self.assertRaisesRegex(contract.ContractError,"invalid_or_duplicate_shot"):
            contract.build_outputs(task,raw)
        for call in provider.complete.call_args_list:
            self.assertIs(call.args[0][1]["content"][1],media)
        self.assertEqual(messages[1]["content"][0]["text"],"dance")
        provider=Mock()
        provider.complete.return_value=replies[0].replace("练习室","Bearer "+"x"*24)
        with self.assertRaisesRegex(contract.ContractError,"credential"):
            run(provider)
        provider.complete.assert_called_once()

    def test_transport_roles_and_recovery(self):
        node=self.use(system_prompt="保持简体中文",recovery_slot="happywan:unit:scope-A")
        self.assertEqual(len(node.result),5)
        self.assertEqual(node.ui["t8_happywan_prompt"],[node.result[0]])
        self.assertEqual([m["role"] for m in self.calls[0][1]["messages"]],["system","user"])
        self.assertIn("保持简体中文",self.calls[0][1]["messages"][0]["content"])
        self.assertNotIn("保持简体中文",self.calls[0][1]["messages"][1]["content"])
        replay=self.use(recovery_slot="happywan:unit:scope-A",recovery_action="restore_last",task_type="edit")
        self.assertEqual(node.result,replay.result); self.assertEqual(len(self.calls),1)
        self.assertEqual(self.calls[0][0],"/v1/chat/completions")
        self.assertEqual(json.loads(node.result[4])["video_generation_calls"],0)
        with self.assertRaises(Exception): self.use(recovery_slot="happywan:unit:scope-B",recovery_action="restore_last")
    def test_connected_image_requires_permission_then_is_delivered(self):
        args=dict(task_type="reference",reference_images={"image4":np.zeros((1,256,256,3),dtype=np.float32)})
        with self.assertRaisesRegex(ValueError,"允许"): self.use(**args)
        self.assertEqual(self.calls,[])
        self.replies[:]=["以 @Image1 的主体为准，保持构图不动。"]
        node=self.use(**args,allow_cloud_media=True)
        parts=self.calls[0][1]["messages"][1]["content"]
        self.assertTrue(any(p["type"]=="image_url" for p in parts))
        binding=json.loads(node.result[2])["bindings"][0]
        self.assertEqual((binding["slot"],binding["ref"],binding["evidence"]),("image4","@Image1","image_observed"))
    def test_description_only_does_not_upload(self):
        self.replies[:]=["以 @Image1 为主体，保持构图。"]
        o=self.use(task_type="reference",reference_images={"image1":np.zeros((1,256,256,3))},media_policy="description_only",reference_context="一只蓝杯")
        self.assertIsInstance(self.calls[0][1]["messages"][1]["content"],str)
        self.assertEqual(json.loads(o.result[2])["bindings"][0]["evidence"],"user_described")
    def test_repair_once_never_silently_delivers_a_bad_lock(self):
        self.replies[:]=["画面只有路灯。","路灯下招牌写着「雨巷」。"]
        o=self.use(prompt="路灯下的招牌写着「雨巷」。",locked_text="雨巷",quality_mode="repair")
        self.assertIn("雨巷",o.result[0]); self.assertEqual(len(self.calls),2)
        self.assertEqual(json.loads(o.result[4])["repair_calls"],1)
        self.replies[:]=["错词","还是错词"]
        with self.assertRaises(contract.ContractError): self.use(locked_text="月光",quality_mode="repair")
        self.assertEqual(len(self.calls),4)
    def test_slots_lazy_and_readable_settings(self):
        self.assertEqual(hw.HappyWanPromptEnhancer.check_lazy_status(reference_images=({}, "reference_images")),[])
        self.assertEqual(hw.HappyWanPromptEnhancer.check_lazy_status(reference_images={"image3":(None,"reference_images.image3")}),["reference_images.image3"])
        self.assertEqual(hw.HappyWanPromptEnhancer.check_lazy_status(recovery_action="restore_last",source_video=None),[])
        self.assertEqual(hw.HappyWanPromptEnhancer.check_lazy_status(recovery_action="restore_last",prompt=None,api_key=None),[])
        self.assertEqual(hw.HappyWanPromptEnhancer.check_lazy_status(recovery_action="normal",prompt=None),["prompt"])
        self.assertEqual(hw.HappyWanPromptEnhancer.check_lazy_status(recovery_action="select_part",prompt=None,active_part=None),["active_part"])
        s=hw.HappyWanPromptEnhancer.define_schema()
        self.assertEqual(tuple(o.as_dict()["display_name"] for o in s.outputs),hw.OUTS)
    def test_select_second_segment_without_contacting_model(self):
        self.replies[:]=[json.dumps({"segments":[{"prompt":"甲推门。","handoff":"门打开。"},{"prompt":"甲站在门口。"}]})]
        args=dict(recovery_slot="happywan:unit:multi",duration_seconds=85)
        first=self.use(**args)
        second=self.use(**args,recovery_action="select_part",active_part=2)
        self.assertEqual((first.result[0],second.result[0]),("甲推门。","甲站在门口。"))
        self.assertEqual(json.loads(second.result[1])["duration"],45)
        self.assertEqual(json.loads(second.result[4])["selection_llm_calls"],0)
        queued=self.use(**args,active_part=2)
        self.assertEqual(second.result,queued.result)  # normal downstream queue must not buy a second text plan
        with self.assertRaisesRegex(ValueError,"共 2 段"):
            self.use(**args,recovery_action="select_part",active_part=3)
        self.assertEqual(len(self.calls),1)
        self.replies[:]=[json.dumps({"segments":[{"prompt":"云散。","handoff":"小雨停。"},{"prompt":"山在远方。"}]})]
        changed=self.use(**args,active_part=2,prompt="山雨将停，不切镜。")
        self.assertEqual(changed.result[0],"山在远方。")
        self.assertEqual(len(self.calls),2)
    def test_optional_quality_repair_never_replaces_good_initial_with_bad(self):
        args=dict(prompt="门上写着「雨巷」",shot_count=2)
        for quality in ("off","check"):
            self.replies[:]=["雨巷，镜头推进再拉远。"]
            result=self.use(**args,quality_mode=quality)
            warned="numbered_shot_boundaries_not_explicit:1" in json.loads(result.result[-1])["warnings"]
            self.assertEqual(warned,quality=="check")
        self.replies[:]=["雨巷，镜头推进再拉远。","另一个招牌。"]
        result=self.use(**args,quality_mode="repair")
        self.assertEqual(result.result[0],"雨巷，镜头推进再拉远。")
        self.assertEqual(json.loads(result.result[-1])["repair_outcome"],"kept_valid_initial")
        self.assertEqual(len(self.calls),4)
    def test_shared_override_local_disconnect_and_secrets(self):
        shared={"schema_version":config.PROVIDER_CONFIG_SCHEMA,"provider":config.PROVIDER_OPENAI,
                "custom_model":"shared-model","openai_base_url":self.base["openai_base_url"]}
        self.use(api_mode=runtime.LOCAL_QWEN_API_MODE,provider_config=shared)
        self.assertEqual(self.calls[-1][1]["model"],"shared-model")
        with self.assertRaisesRegex(ValueError,"credential-like"):
            self.use(prompt="sk-"+"z"*29)
        self.assertEqual(len(self.calls),1)
    def test_truncated_plain_text_is_not_a_complete_draft_or_retried(self):
        self.replies[:]=[("看起来像完整句子。","length")]
        with self.assertRaises(runtime.ChatCompletionTruncatedError):
            self.use(quality_mode="repair",recovery_slot="happywan:unit:truncated")
        with self.assertRaises(Exception):
            self.use(recovery_slot="happywan:unit:truncated",recovery_action="restore_last")
        self.assertEqual(len(self.calls),1)
    def test_cloud_media_budget_and_trim_fail_before_upload(self):
        class Trimmed:
            def get_active_trim_window(self): return 1,2
            def get_stream_source(self): raise AssertionError("must not read the untrimmed file")
        with self.assertRaisesRegex(h3.PromptEnhancerError,"Trimmed"):
            runtime.validate_cloud_media_budget([{"kind":"video","value":Trimmed()}],True)
        class LargeImage:
            shape=(7000,6000,3)
        with self.assertRaisesRegex(ValueError,"96 MiB"):
            runtime.validate_cloud_media_budget([{"kind":"image","value":LargeImage()}],False)
    def test_gguf_schema_constrains_json_without_inventing_content(self):
        fmt=runtime.local_response_format({"durations":[40,45],"postproduction":True})
        parts=fmt["schema"]["properties"]["segments"]
        self.assertEqual((fmt["type"],parts["minItems"],parts["maxItems"]),("json_object",2,2))
        self.assertIn("postproduction",fmt["schema"]["required"])
        self.assertEqual(parts["items"]["required"],["prompt","handoff"])
    def test_credential_like_generation_is_neither_published_nor_resent(self):
        self.replies[:]=["a model returned "+("ghp_"+"z"*25)]
        with self.assertRaisesRegex(contract.ContractError,"contains_credential"):
            self.use(quality_mode="repair")
        self.assertEqual(len(self.calls),1)
