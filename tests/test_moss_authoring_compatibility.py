"""Freeze the 1.36 node prefix and existing examples, with only MOSS opt-in edits."""
from creative_planner_baseline_projection import allow_global_text_fixes
from visual_style_baseline_projection import project_style_ast
from h3_length_baseline_projection import allow_h3_target_ceiling_fix
from qwen_edit_baseline_projection import allow_qwen_image_edit_mode_fix
import ast
import asyncio
from pathlib import Path
import subprocess
import sys
import unittest

from test_directional_skills import GIT_ROOT, ROOT, h3

BASELINE = "e299574ec30df483411ffb9c79dd7138d19d57a6"


def frozen(name):
    return subprocess.check_output(["git", "show", BASELINE + ":" + name], cwd=GIT_ROOT)


class AuthoringCompatibility(unittest.TestCase):
    def test_old_registration_is_exact_prefix_and_other_node_sources_are_frozen(self):
        package = sys.modules[h3.__package__]
        old_ast = ast.parse(frozen("__init__.py"))
        old_class = next(node for node in old_ast.body if isinstance(node, ast.ClassDef) and node.name == "T8PromptEnhancerExtension")
        namespace = dict(vars(package))
        exec(compile(ast.Module(body=[old_class], type_ignores=[]), "frozen-registration", "exec"), namespace)
        previous = asyncio.run(namespace["T8PromptEnhancerExtension"]().get_node_list())
        current = asyncio.run(asyncio.run(package.comfy_entrypoint()).get_node_list())
        self.assertEqual(len(previous), 34)
        self.assertEqual(current[:34], previous)
        self.assertEqual([cls.define_schema().node_id for cls in current[34:36]], ["MOSSAuthoringDirectorT8", "MOSSAuthoringPageT8"])
        for cls in previous:
            module = sys.modules[cls.__module__]
            path = Path(module.__file__).resolve()
            name = path.relative_to(ROOT).as_posix()
            if name == "moss_image.py": continue  # explicit schema/message gates in test_moss_authoring
            if name in ("nodes.py", "seedance20.py"):
                expected = allow_h3_target_ceiling_fix(frozen(name)) if name == "nodes.py" else frozen(name)
                self.assertEqual(ast.dump(project_style_ast(path.read_text(encoding="utf-8"))), ast.dump(ast.parse(expected)), name)
            elif name == "speech_reference.py":
                # Allow only the audited ComfyUI component-layout fix. Every
                # other byte of this pre-existing node remains frozen.
                old_layout = ('        layouts = ({"_VideoFromComponents__components"}, {"_VideoFromComponents__components", "_VideoFromComponents__bit_depth"}, {"_VideoFromComponents__components", "_VideoFromComponents__bit_depth", "_VideoFromComponents__color_space"})\n'
                              '        if set(state) not in layouts:\n')
                new_layout = '        if set(state) not in video_adapter.COMPONENT_STATE_LAYOUTS:\n'
                previous_source = frozen(name).decode("utf-8").replace("\r\n", "\n")
                self.assertEqual(previous_source.count(old_layout), 1)
                self.assertEqual(path.read_text(encoding="utf-8"), previous_source.replace(old_layout, new_layout, 1), name)
            elif name == "text_utilities.py":
                # Raw STRING sources must not let the host strip URL comments
                # or expand JSON braces. Only this single widget flag changes.
                old = frozen(name).decode("utf-8").replace("\r\n", "\n")
                self.assertEqual(old.count("dynamic_prompts=True,"), 1)
                self.assertEqual(path.read_text(encoding="utf-8"), old.replace("dynamic_prompts=True,", "dynamic_prompts=False,", 1), name)
            elif name == "creative_suite.py":
                self.assertEqual(path.read_bytes().replace(b"\r\n", b"\n"), allow_global_text_fixes(frozen(name)), name)
            elif name == "qwen_image21.py":
                self.assertEqual(path.read_bytes().replace(b"\r\n", b"\n"),
                                 allow_qwen_image_edit_mode_fix(frozen(name)), name)
            elif name == "provider_config.py":
                # Allow only the two independently tested native Local Qwen
                # regressions; everything else still compares byte for byte.
                original = frozen(name).replace(b"\r\n", b"\n")
                pairs = (
                    (
                        b'    # Existing connected/saved api_key remains authoritative.  The alias is\n'
                        b'    # only resolved at execution time and is never copied into a workflow.\n'
                        b'    if not str(result.get("api_key") or "").strip():\n',
                        b'    # Existing connected/saved api_key remains authoritative for cloud routes.\n'
                        b'    # A retained cloud alias must not block an offline Local Qwen run after a\n'
                        b'    # switch from cloud; leave it saved so switching back still works.\n'
                        b'    if provider != PROVIDER_LOCAL and not str(result.get("api_key") or "").strip():\n',
                    ),
                    (
                        b'                    min=256,\n'
                        b'                    max=MAX_OUTPUT_TOKENS,\n'
                        b'                    step=1024,\n',
                        b'                    min=256,\n'
                        b'                    max=MAX_OUTPUT_TOKENS,\n'
                        b'                    # The native INT widget rounds steps from min=256, which\n'
                        b'                    # would turn a common valid budget such as 2048 into 2304.\n'
                        b'                    step=1,\n',
                    ),
                )
                for old, new in pairs:
                    self.assertEqual(original.count(old), 1)
                    original = original.replace(old, new, 1)
                self.assertEqual(path.read_bytes().replace(b"\r\n", b"\n"), original, name)
            else:
                self.assertEqual(path.read_bytes().replace(b"\r\n", b"\n"), frozen(name).replace(b"\r\n", b"\n"), name)

    def test_every_published_workflow_keeps_its_original_bytes(self):
        names = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", BASELINE, "example_workflows"], cwd=GIT_ROOT).decode().splitlines()
        for name in names:
            if name.endswith(".json"):
                # Existing git text policy may check out CRLF. Preserve the
                # actual JSON bytes modulo that pre-existing newline policy.
                self.assertEqual((ROOT / name).read_bytes().replace(b"\r\n", b"\n"), frozen(name).replace(b"\r\n", b"\n"), name)
        for filename in ("verify.yml", "publish_action.yml"):
            self.assertIn(BASELINE, (ROOT / ".github/workflows" / filename).read_text(encoding="utf-8"))


if __name__ == "__main__": unittest.main()
