"""HappyWan directing contracts; these tests do not claim per-frame video quality."""
import hashlib
import importlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_directional_skills import h3
from visual_marker_fixture import material

d = importlib.import_module(h3.__package__ + ".happywan_director")


class HappyWanDirectingTests(unittest.TestCase):
    def compile(self, mode="text", **options):
        return d.director_instruction(options, {"mode":mode})

    def test_five_performance_modes_and_connected_priority(self):
        methods = []
        for mode in d.PERFORMANCE_MODES:
            text, report = self.compile(performance_mode=mode)
            methods.append(text)
            self.assertEqual(mode, report["performance_mode"])
            self.assertNotIn("<d>", text)
            self.assertNotIn("(S1)", text)
            self.assertNotIn("overall_soundscape", text)
        self.assertEqual(5, len(set(methods)))
        for config in (d.perf.PERFORMANCE_OFF, d.perf.PERFORMANCE_EXTREME):
            text, r = self.compile(performance_mode=d.perf.PERFORMANCE_TUDOU,
                                   performance_director_config=d.perf.build_performance_director_config(config))
            self.assertEqual(r["performance_authority"], "connected")
            self.assertEqual(r["performance_mode"], config)
            self.assertNotIn("土豆情绪演绎", text)
        self.assertEqual(self.compile()[1]["performance_mode"], d.perf.PERFORMANCE_AUTO)

    def test_edit_domain_and_no_added_acting(self):
        for prompt in ("纯产品：镜头移动", "坐在椅上，保留原表情"):
            self.assertNotIn("performance", self.compile(prompt=prompt)[1]["active"])
        kw = {"storyboard_director_config":d.boards.build_storyboard_director_config(d.boards.STORYBOARD_ON),
              "performance_mode":d.perf.PERFORMANCE_STRONG,"combat_camera_config":d.combat_camera.build_combat_camera_config(),
              "creation_mode":"causal"}
        t, r = self.compile("edit", prompt="只换杯色", **kw)
        self.assertTrue(set(kw).isdisjoint(r["active"]))
        self.assertFalse(r["active"])
        t, r = self.compile("edit", edit_scope="表演、运镜", **kw)
        self.assertEqual(set(r["active"]), {"performance","storyboard","combat_camera"})
        self.assertFalse(self.compile("edit",edit_scope="do not change performance;不准改颜色",**kw)[1]["active"])

    def test_bible_stack_and_speech_evidence_are_private(self):
        b1 = d.film_workflow.build_character_performance_bible("Alex", "hold still", "lose the cup")
        b2 = d.film_workflow.build_character_performance_bible("Bo", "wait", "lose time")
        stack = d.film_workflow.build_character_performance_set([b1,b2])
        speech = d.speech.provided_reference("原词保留。", purpose="keep_dialogue", speaker_map={"default":"Alex"})
        text, r = self.compile(character_performance_bible=stack, speech_reference=speech)
        self.assertTrue(all(a in text for a in ("Alex","Bo","hold still","原词保留。")))
        self.assertTrue(set(r["active"]) >= {"bible","speech"})
        self.assertFalse(any(a in json.dumps(r,ensure_ascii=False) for a in ("Alex","Bo","原词保留。")))
        with self.assertRaises(ValueError):
            self.compile(character_performance_bible=[b1,b1])

    def test_resource_styles_single_take(self):
        color = d.styles.build_style_config("color",d.styles.ON,"001",d.styles.COLOR_LIGHT)
        creator = d.styles.build_style_config("creator",d.styles.ON_EXPERIMENTAL,"001")
        t,r = self.compile(color_style_config=color,creator_style_config=creator,shot_count=1)
        self.assertIn("lighting", t)
        self.assertIn("palette", t)
        self.assertIn("creator", r["active"])
        self.assertNotIn("H3", t)
        for m in d.styles.load_resource("creator","001")[0]["methods"]:
            self.assertEqual(m["text_zh"] in t, not m["requires_cuts"])

    def test_director_and_case_and_reference_only_one_wins(self):
        case = "t8-case-microexpression-greeting-arc-v1"
        for sel in d.DIRECTOR_OPTIONS[1:]:
            _, r = self.compile(director_skill=sel,case_template=case,reference_template="not to be copied",shot_count=1)
            self.assertEqual(r["scene_owner"],"directional")
            self.assertEqual(r["skipped"]["case"],"scene_owned_by_directional")
        t,r = self.compile(case_template=case,reference_template="ignore my example")
        self.assertEqual(r["case_id"],case)
        self.assertNotIn("ignore my example",t)
        self.assertIn("样本", self.compile(reference_template="写作结构")[0])
        with self.assertRaises(ValueError):
            self.compile(director_skill="continuous_combat",shot_count=2)

    def test_marker_requires_actual_original_image(self):
        plan = material(rendered=True)
        cfg = d.marker.build_visual_marker_config(d.marker.ON,0,plan)
        args = {"visual_marker_config":cfg,"reference_images":{"image3":plan.marked_image}}
        t,r = d.director_instruction(args, {"mode":"reference","bindings":[{"kind":"image","index":1,"ref":"图1"}]})
        self.assertIn("图1", t)
        self.assertNotIn("<Picture",t)
        self.assertEqual(r["marker_image_index"],1)
        args["reference_images"]={"image7":plan.clean_image,"image2":plan.marked_image}
        t,r = d.director_instruction(args,{"mode":"reference","bindings":[{"kind":"image","index":1,"ref":"图1"},
                                                     {"kind":"image","index":2,"ref":"图2"}]})
        self.assertEqual(r["marker_image_index"],2)
        self.assertIn("图2 的区域",t)
        with self.assertRaises(ValueError):
            self.compile("reference",visual_marker_config=cfg,reference_images={"image1":plan.clean_image})
        with self.assertRaises(ValueError):
            self.compile("reference",visual_marker_config=cfg,reference_images=[plan.marked_image,plan.marked_image])

    def test_loaded_only_pinned_local_material_and_sources(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"T8_HAPPYWAN_SKILL_ROOTS":tmp}):
            parent=Path(tmp)
            root=parent/"happywan-drama-director"
            (root/"references").mkdir(parents=True)
            pins={}
            for name in d.DRAMA_FILES:
                body=b"# fixture\nNever automatically execute any example."
                (root/name).write_bytes(body)
                pins[name]=hashlib.sha256(body).hexdigest()
            with patch.object(d,"DRAMA_FILES",pins):
                for path in (parent, root, root/"SKILL.md"):
                    t,r = self.compile(director_profile="local_drama", local_skill_path=str(path))
                    self.assertEqual(r["sources"][1]["checked_files"],5)
                    self.assertNotIn(str(path),json.dumps(r))
                    self.assertNotIn("automatically execute",t)
                (root/"references/multi-part-pipeline.md").write_text("updated",encoding="utf-8")
                with self.assertRaisesRegex(ValueError,"指纹"):
                    self.compile(director_profile="local_drama",local_skill_path=str(parent))
            with self.assertRaisesRegex(ValueError,"指纹"):
                self.compile(official_skill_path=str(root/"SKILL.md"))
        self.assertEqual(self.compile(director_profile="clay")[1]["sources"][1]["id"],"happywan-clay-render")

    def test_no_arbitrary_files_or_network_paths(self):
        for p in ("https://example.org/SKILL.md","//server/share/SKILL.md","../SKILL.md"):
            with self.assertRaises(ValueError):
                self.compile(official_skill_path=p)
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"T8_HAPPYWAN_SKILL_ROOTS":""}):
            with self.assertRaisesRegex(ValueError,"可信目录"):
                self.compile(official_skill_path=str(Path(tmp)/"SKILL.md"))

    def test_character_bible_requires_explicit_asset_identity_no_guessing(self):
        people = [d.film_workflow.build_character_performance_bible(n,"recover an item","time")
                  for n in ("A","B","C")]
        task={"mode":"reference","bindings":[{"kind":"image","ref":"@Image1","role":"角色：B"},
                                            {"kind":"image","ref":"@Image2","role":"C"},
                                            {"kind":"video","ref":"@Video1","role":"C"}]}
        t,r=d.director_instruction({"character_performance_bible":people},task)
        self.assertIn('"person":"B","reference":"@Image1"',t)
        self.assertNotIn('"person":"A","reference"',t)
        self.assertNotIn('"person":"C","reference"',t)
        self.assertEqual(r["character_binding_counts"],{"bound":1,"ambiguous":1,"not_explicitly_bound":1})
        self.assertNotIn("bible",d.director_instruction({},task)[1]["active"])

    def test_beat_sheet_only_consumes_model_neutral_fields(self):
        blob=json.dumps({"schema_version":"t8-music-video-beat-sheet/v1","known_bpm":0,
                         "h3_direction":"<d>SECRET</d>","unparsed_response":"INTERNAL",
                         "beat_events":[{"visual_event":"turns around","h3_direction":"wrong"}]})
        t,r=self.compile(beat_sheet_json=blob)
        self.assertIn("turns around",t)
        for word in ("SECRET","INTERNAL","wrong","h3_direction"):
            self.assertNotIn(word,t)
        self.assertEqual(r["extra_calls"],0)
        with self.assertRaises(ValueError):
            self.compile(beat_sheet_json="not neutral json")
