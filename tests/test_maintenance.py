import asyncio
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
HAPPYWAN_EXAMPLES = {
    "text": ("text", "HappyWanReferenceToVideoApi"),
    "image": ("first", "HappyWanImageToVideoApi"),
    "reference": ("reference", "HappyWanReferenceToVideoApi"),
    "edit": ("edit", "HappyWanVideoEditApi"),
    "extend": ("extend_forward", "HappyWanVideoExtendApi"),
    "drama85": ("text", None),
}


def load_tool(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


drift = load_tool("t8_check_upstream_skills", "check_upstream_skills.py")
case_update = load_tool("t8_update_case_library", "update_case_library.py")


class FakeResponse:
    status_code = 200

    def __init__(self, payload):
        self.payload = payload

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, shas, compare_statuses=("behind",)):
        self.shas = iter(shas)
        self.compare_statuses = iter(compare_statuses)
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if "/compare/" in url:
            return FakeResponse({"status": next(self.compare_statuses)})
        return FakeResponse([{"sha": next(self.shas)}])


class MaintenanceTests(unittest.TestCase):
    def test_case_update_budget_confirmation_reaches_repository_gate(self):
        with patch.object(case_update.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run:
            case_update._run_post_apply_gates(confirm_preview_budget=True)

        self.assertEqual(run.call_count, 2)
        for call in run.call_args_list:
            self.assertEqual(call.kwargs["env"]["T8_CONFIRM_PREVIEW_BUDGET"], "1")

    def test_upstream_drift_uses_path_scoped_commits(self):
        with tempfile.TemporaryDirectory() as temporary:
            sources = drift.SOURCES[:2]
            manifests = []
            for index, source in enumerate(sources):
                path = Path(temporary) / f"source-{index}.json"
                path.write_text(json.dumps({source["commit_field"]: f"sha-{index}"}), encoding="utf-8")
                manifests.append({**source, "manifest": path})
            session = FakeSession(["sha-0", "new-sha"])
            with patch.object(drift, "SOURCES", tuple(manifests)):
                result = drift.check_sources(session)
        self.assertEqual([item["drift"] for item in result], [False, True])
        self.assertEqual(len(session.calls), 3)
        commit_calls = [call for call in session.calls if "/commits" in call[0]]
        self.assertTrue(all(call[1]["params"]["path"].startswith("skills/") for call in commit_calls))

    def test_reviewed_descendant_snapshot_does_not_report_false_drift(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = drift.SOURCES[0]
            manifest = Path(temporary) / "source.json"
            manifest.write_text(json.dumps({source["commit_field"]: "reviewed-descendant"}), encoding="utf-8")
            session = FakeSession(["latest-path-change"], compare_statuses=("ahead",))
            with patch.object(drift, "SOURCES", ({**source, "manifest": manifest},)):
                result = drift.check_sources(session)
        self.assertFalse(result[0]["drift"])
        self.assertTrue(result[0]["pinned_contains_upstream"])

    def test_real_skill_manifests_expose_configured_commit_fields(self):
        self.assertEqual(len(drift.SOURCES), 11)
        self.assertEqual(
            {source["path"].removeprefix("skills/") for source in drift.SOURCES[2:-1]},
            set(drift.CREATIVE_H3_SKILLS),
        )
        for source in drift.SOURCES:
            with self.subTest(source=source["name"]):
                manifest = json.loads(source["manifest"].read_text(encoding="utf-8"))
                value = manifest[source["commit_field"]]
                self.assertRegex(value, r"^[0-9a-f]{40}$")

    def test_native_workflows_have_same_name_thumbnails(self):
        workflows = sorted((ROOT / "example_workflows").glob("*.json"))
        with patch.object(sys, "path", [str(ROOT / "tools"), *sys.path]):
            directional_examples = load_tool("t8_directional_examples", "build_directional_skill_workflows.py")
            quality_examples = load_tool("t8_quality_examples", "build_quality_workflows.py")
            camera_examples = load_tool("t8_combat_camera_examples", "build_combat_camera_workflows.py")
            hybrid_examples = load_tool("t8_hybrid_examples", "build_h3_hybrid_workflows.py")
            strata_examples = load_tool("t8_strata_examples", "build_strata_workflows.py")
            speech_examples = load_tool("t8_speech_examples", "build_speech_workflows.py")
            moss_examples = load_tool("t8_moss_examples", "build_moss_workflows.py")
            authoring_examples = load_tool("t8_moss_authoring_examples", "build_moss_authoring_workflows.py")
            storyboard_examples = load_tool("t8_storyboard_examples", "build_storyboard_workflows.py")
            marker_examples = load_tool("t8_marker_examples", "build_marker_workflows.py")
            visual_examples = load_tool("t8_visual_examples", "build_visual_style_workflows.py")
            h3_image_examples = load_tool("t8_h3_image_examples", "build_h3_image_workflows.py")
            kling_examples = load_tool("t8_kling45_examples", "kling45_canvas.py")
        STEMS = (*directional_examples.STEMS, *quality_examples.STEMS, *camera_examples.generate(), *hybrid_examples.STEMS, *strata_examples.STEMS, *speech_examples.STEMS, *moss_examples.STEMS, *authoring_examples.STEMS, *storyboard_examples.STEMS, *marker_examples.STEMS, *visual_examples.STEMS, *h3_image_examples.STEMS)
        happywan = {f"happywan_{name}_example" for name in HAPPYWAN_EXAMPLES}
        self.assertEqual(kling_examples.check(), 7)
        self.assertEqual(len(workflows), 21 + len(STEMS) + len(happywan) + len(kling_examples.STEMS))
        workflows = [p for p in workflows if p.stem not in happywan and p.stem not in kling_examples.STEMS]
        extra = [path for path in workflows if path.stem in STEMS]
        self.assertEqual({path.stem for path in extra}, set(STEMS))
        visual_examples.check()
        directional_examples.check()
        quality_examples.check()
        camera_examples.check()
        hybrid_examples.check()
        strata_examples.check()
        speech_examples.check()
        moss_examples.check()
        authoring_examples.check()
        storyboard_examples.check()
        marker_examples.check()
        h3_image_examples.check()
        for stem in marker_examples.STEMS:
            self.assertTrue((ROOT / "example_workflows" / (stem + ".jpg")).is_file())
        workflows = [path for path in workflows if path.stem not in STEMS]
        self.assertEqual(len(workflows), 21)  # The standalone Qwen4 example is additive.
        seen_types = set()
        for workflow in workflows:
            with self.subTest(workflow=workflow.name):
                self.assertTrue(workflow.with_suffix(".jpg").is_file())
                source = workflow.read_text(encoding="utf-8")
                self.assertNotRegex(source, r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{16,}")
                payload = json.loads(source)
                seen_types.update(node["type"] for node in payload["nodes"])
                for node in payload["nodes"]:
                    expected = {
                        "MiniMaxH3PromptEnhancerT8": (31, 22),
                        "Seedance20PromptEnhancerT8": (35, 26),
                        "MiniMaxMusic3PromptEnhancerT8": (38, 31),
                        "QwenImage21PromptEnhancerT8": (22, 11),
                        "Qwen4GGUFChatT8": (13, 1),
                    }.get(node["type"])
                    if expected:
                        count, model_index = expected
                        self.assertIn(len(node["widgets_values"]), (31, 35) if node["type"] == "MiniMaxH3PromptEnhancerT8" else (count,))
                        self.assertNotIn(node["widgets_values"][model_index], (None, "", "randomize"))
                    if node["type"] == "QwenImage21PromptEnhancerT8":
                        values = node["widgets_values"]
                        self.assertEqual(values[5], "贞贞平价小屋（推荐）")
                        self.assertEqual(values[9], 0)
                        self.assertEqual(values[10], "fixed")
                        self.assertEqual(values[11], "Qwen3.8-27B-Q4_K_M.gguf")
        self.assertTrue({
            "MiniMaxH3PromptEnhancerT8",
            "Seedance20PromptEnhancerT8",
            "MiniMaxMusic3PromptEnhancerT8",
            "QwenImage21PromptEnhancerT8",
            "Qwen4GGUFChatT8",
            "T8LLMProviderConfig",
            "T8PromptInspector",
            "T8PromptText",
            "T8ShowText",
            "T8FilmProjectRouter",
            "T8CharacterPerformanceBible",
            "T8CharacterPerformanceBibleStack",
            "T8CreativeDirector",
            "T8CreativeContextAssembler",
            "T8DirectedRevision",
            "T8LongFormPlanner",
            "T8ReferenceRoleMapper",
            "T8CreativeCandidateLab",
            "T8CreativeCandidateSelector",
            "T8StoryboardPack",
            "T8CreativeDNAMixer",
            "T8PersonalCreativePreset",
            "T8MusicCreativeLab",
            "T8CreativeVersionStack",
            "T8MusicVideoBeatSheet",
        }.issubset(seen_types))
        self.assertFalse({"CR Prompt Text", "easy showAnything"}.intersection(seen_types))

    def test_happywan_native_examples_connect_to_expected_consumer_and_have_thumbnails(self):
        from PIL import Image
        folder = ROOT / "example_workflows"
        self.assertEqual({p.stem for p in folder.glob("happywan*.json")},
                         {f"happywan_{key}_example" for key in HAPPYWAN_EXAMPLES})
        for key, (mode, downstream_type) in HAPPYWAN_EXAMPLES.items():
            with self.subTest(key=key):
                path = folder / f"happywan_{key}_example.json"
                with Image.open(path.with_suffix(".jpg")) as thumb:
                    self.assertEqual(thumb.format, "JPEG")
                    thumb.verify()
                text = path.read_text(encoding="utf-8")
                self.assertNotRegex(text, r"(?<![A-Za-z0-9])(?:sk-|ghp_|hf_)[A-Za-z0-9_-]{16,}")
                workflow = json.loads(text)
                nodes = workflow["nodes"]
                enhancer, = [n for n in nodes if n["type"] == "HappyWanPromptEnhancerT8"]
                values = enhancer["properties"]["t8_happywan_widgets_v1"]
                self.assertEqual(values["task_type"], mode)
                self.assertFalse(set(values) & {"api_key","recovery_slot","local_skill_path","official_skill_path"})
                self.assertEqual(values, enhancer["widgets_values_named"])
                links = {edge[0]:edge for edge in workflow["links"]}
                providers = [n for n in nodes if n["type"].startswith("HappyWan") and n["id"] != enhancer["id"]]
                def source(node, socket):
                    pin, = [p for p in node["inputs"] if p["name"] == socket]
                    return links[pin["link"]][1:3]
                brief, = [n for n in nodes if n["type"] == "T8PromptText"]
                self.assertEqual(source(enhancer, "prompt"), [brief["id"], 0])
                if downstream_type:
                    target, = providers
                    self.assertEqual(target["type"], downstream_type)
                    self.assertEqual(source(target, "model.prompt"), [enhancer["id"], 0])
                    if key in {"edit","extend","image","reference"}:
                        here, there = {"edit":("source_video","model.video"), "extend":("source_video","model.video"),
                                       "image":("first_frame","model.first_frame"),
                                       "reference":("reference_images.image1","model.reference_images.image1")}[key]
                        self.assertEqual(source(enhancer, here), source(target, there))
                else:
                    self.assertFalse(providers)
                    self.assertEqual(values["duration_seconds"],85)
                    self.assertEqual(values["director_profile"],"local_drama")

    def test_relay_help_workflow_downloads_are_static_and_match_sources(self):
        pairs = (
            (ROOT / "example_workflows" / "h3_prompt_relay_example.json",
             ROOT / "web/js/docs/workflows" / "h3_prompt_relay_example.json"),
            (ROOT / "docs/workflows" / "h3_prompt_relay_plan.json",
             ROOT / "web/js/docs/workflows" / "h3_prompt_relay_plan.json"),
        )
        for source, static in pairs:
            self.assertTrue(static.is_file())
            self.assertEqual(static.read_bytes(), source.read_bytes())
        guide = (ROOT / "web/js/docs/h3_prompt_relay.md").read_text(encoding="utf-8")
        self.assertIn("./workflows/h3_prompt_relay_example.json", guide)
        self.assertIn("./workflows/h3_prompt_relay_plan.json", guide)
        self.assertNotIn("../../../example_workflows", guide)

    def test_locales_and_node_docs_cover_all_v3_nodes(self):
        # Compare against the registered extension, not a second, easily
        # outdated list of node IDs. Hidden API fields are not user inputs.
        async def registered_nodes():
            extension = await package.comfy_entrypoint()
            return await extension.get_node_list()

        spec = importlib.util.spec_from_file_location(
            "t8_locale_test_package", ROOT / "__init__.py", submodule_search_locations=[str(ROOT)]
        )
        package = importlib.util.module_from_spec(spec)
        with patch.object(sys, "path", [str(ROOT.parents[1]), *sys.path]), patch.dict(sys.modules, {spec.name: package}):
            spec.loader.exec_module(package)
            classes = asyncio.run(registered_nodes())
            nodes = {node.GET_SCHEMA().node_id: node.GET_NODE_INFO_V1() for node in classes}
        self.assertEqual(len(nodes), len(classes), "Duplicate node IDs")
        self.assertTrue(nodes)
        for locale in ("en", "zh"):
            data = json.loads((ROOT / "locales" / locale / "nodeDefs.json").read_text(encoding="utf-8"))
            self.assertEqual(set(data), set(nodes))
            for node_id, info in nodes.items():
                with self.subTest(locale=locale, node=node_id):
                    entry = data[node_id]
                    self.assertTrue(entry["display_name"].strip())
                    inputs = {k for group in ("required", "optional") for k in info["input"].get(group, {})}
                    self.assertEqual(set(entry["inputs"]), inputs)
                    self.assertEqual(set(entry["outputs"]), {str(i) for i in range(len(info["output"]))})
                    for field in (*entry["inputs"].values(), *entry["outputs"].values()):
                        self.assertTrue(field["name"].strip())
                    help_file = ROOT / "web" / "js" / "docs" / node_id / f"{locale}.md"
                    self.assertTrue(help_file.read_text(encoding="utf-8").strip())


if __name__ == "__main__":
    unittest.main()
