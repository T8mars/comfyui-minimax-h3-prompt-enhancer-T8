"""Public H3 responses must be usable without leaking a model's response wrapper."""
import json
import unittest
from unittest.mock import patch

from test_nodes import FakeSession, PromptEnhancerTests as _Base, basic_output, nodes, torch


class H3NativeResponses(unittest.TestCase):
    run_enhancer = _Base.run_enhancer

    def fields(self, shots=1):
        return dict(item.split(": ", 1) for item in basic_output(shots=shots).split("\n\n"))

    @staticmethod
    def editor_example():
        # Qwen3.5-9B sometimes responds to the language editor with the
        # editor's own two keys instead of the three native prompt fields.
        first = "For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced."
        body = "integrated_multimodal_description: "
        tail = "\n\noverall_soundscape: N/A\n\nnon_diegetic_music: N/A"
        primary = first + "\n\n" + body + (
            "[Shot 1] The camera remains still on a white canvas. A red circle on the left "
            "moves slowly upward as a blue square on the right remains completely still. "
            "Neither the ambient lighting nor the background changes during this sequence."
        ) + tail
        corrected = "对于目标视频，在 0.00 秒处，<Picture 1>（来自 [镜头 1]）被完整引用。\n\n" + body + (
            "[镜头 1] 白色画布，固定机位。左侧红色圆形缓慢上移，右侧蓝色正方形始终静止。"
            "环境光与背景保持不变。"
        ) + tail
        return primary, {"target_descriptive_language": "简体中文", "draft_to_correct": corrected}

    def test_i2va_language_editor_returns_native_fields_and_uses_only_one_correction(self):
        primary, edited = self.editor_example()
        with patch.object(nodes, "_request_completion", side_effect=[primary, json.dumps(edited, ensure_ascii=False)]) as send:
            out = self.run_enhancer(FakeSession(""), task_type="I2VA", output_language="中文",
                                    first_frame=torch.zeros((1, 2, 2, 3)))
        self.assertEqual(send.call_count, 2)
        self.assertEqual(out.split("\n\n")[0], primary.split("\n\n")[0])
        self.assertIn("integrated_multimodal_description: [Shot 1] 白色画布", out)
        self.assertNotIn("draft_to_correct", out)
        self.assertTrue(out.endswith("non_diegetic_music: N/A"))

    def test_language_editor_keeps_literal_labels_and_accepts_english_target(self):
        primary, edited = self.editor_example()
        edited["draft_to_correct"] = edited["draft_to_correct"].replace("固定机位", '标牌上写着"保留[镜头 9]"')
        native = nodes.native_h3_response(json.dumps(edited), "I2VA", 5, language_repair=(primary, "中文"))
        self.assertIn('"保留[镜头 9]"', native)
        english = {"target_descriptive_language": "English", "draft_to_correct": primary}
        self.assertEqual(nodes.native_h3_response(json.dumps(english), "I2VA", 5,
                                                  language_repair=(native, "English")), primary)

    def test_language_editor_rejects_unrelated_envelopes_and_ambiguous_shots(self):
        primary, edited = self.editor_example()
        corrected = edited["draft_to_correct"]
        for repair, payload in [
            (None, edited),
            ((primary, "English"), edited),
            ((primary, "中文"), {**edited, "other": "not an editor result"}),
            ((primary, "中文"), {**edited, "draft_to_correct": None}),
            (("not a draft", "中文"), edited),
            *[((primary, "中文"), {**edited, "draft_to_correct": text}) for text in (
                corrected.replace("[镜头 1] 白色", "[镜头 2] 白色"),
                corrected.replace("<Picture 1>", "<Picture 2>"),
                "Here is the result:\n" + corrected,
                corrected.split("\n\nnon_diegetic_music")[0],
                corrected + "\n\noverall_soundscape: conflicting",
                corrected.replace("白色画布", "<think>analysis</think>白色画布"),
            )],
        ]:
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                nodes.native_h3_response(json.dumps(payload), "I2VA", 5, language_repair=repair)

    def test_complete_field_object_and_fence_return_native_not_json(self):
        raw = json.dumps(dict(reversed(list(self.fields().items()))))
        for text in (raw, "```json\n" + raw + "\n```", "```JSON " + raw + "```"):
            session = FakeSession(text)
            self.assertEqual(self.run_enhancer(session), basic_output())
            self.assertEqual(len(session.chat_requests), 1)

    def test_missing_open_think_tag_never_triggers_translation_of_analysis(self):
        for answer in (basic_output(), json.dumps(self.fields())):
            session = FakeSession("模型内部草稿" * 50 + "</think>\n" + answer)
            self.assertEqual(self.run_enhancer(session), basic_output())
            self.assertEqual(len(session.chat_requests), 1)

    def test_disallow_ambiguous_incomplete_and_duplicate_json(self):
        good = json.dumps(self.fields())
        bad = ('{"overall_soundscape":"private"}', good[:-1]+',"overall_soundscape":"duplicate"}',
               good[:-1]+',"analysis":"private"}', '```json\n'+good[:-1]+'\n```',
               'private</think>\nnot a prompt', "private</think>\n")
        for text in bad:
            session = FakeSession(text)
            with self.subTest(text=text[:14]):
                with self.assertRaises(nodes.PromptEnhancerError) as error:
                    self.run_enhancer(session)
                self.assertNotIn("private", str(error.exception))
                self.assertEqual(len(session.chat_requests), 1)

    def test_json_literals_remain_literal(self):
        fields = self.fields()
        literal = ' A sign reads "<think>keep</think> {123}".'
        fields[nodes.BASIC_FIELDS[0]] += literal
        result = self.run_enhancer(FakeSession(json.dumps(fields)))
        self.assertEqual(result, basic_output().replace("daylight.", "daylight." + literal))

    def test_keyframe_alignment_uses_actual_shot_but_not_visible_shot_label(self):
        frame = torch.zeros((1, 2, 2, 3))
        for task, media in (("I2VA", dict(first_frame=frame)), ("L2VA", dict(last_frame=frame)),
                            ("FL2VA", dict(first_frame=frame, last_frame=frame))):
            fields = self.fields(2)
            fields[nodes.BASIC_FIELDS[0]] += ' The sign reads "[Shot 90]".'
            session = FakeSession(json.dumps(fields))
            expected = basic_output(task_type=task, shots=2).replace('pavement.', 'pavement. The sign reads "[Shot 90]".')
            self.assertEqual(self.run_enhancer(session, task_type=task, shot_count="2", **media), expected)
            self.assertEqual(len(session.chat_requests), 1)

    def test_six_field_reference_response_keeps_order(self):
        obj = {name: "A cyclist riding across the street." for name in reversed(nodes.REFERENCE_FIELDS)}
        frame = torch.zeros((1, 2, 2, 3))
        out = self.run_enhancer(FakeSession(json.dumps(obj)), task_type="Ref2VA",
                                reference_images={"reference_image_0": frame})
        self.assertEqual(out, "\n\n".join(f"{k}: {obj[k]}" for k in nodes.REFERENCE_FIELDS))

    def test_response_is_native_before_quality_checks(self):
        with patch.object(nodes, "h3_quality_result", wraps=nodes.h3_quality_result) as quality:
            result = self.run_enhancer(FakeSession(json.dumps(self.fields())))
        self.assertEqual(quality.call_args.args[0], basic_output())
        self.assertEqual(result, basic_output())

    def test_native_plain_text_and_literal_closing_tag_unchanged(self):
        text = basic_output().replace("daylight.", 'daylight. The screen shows "</think>".')
        self.assertEqual(self.run_enhancer(FakeSession(text)), text)


del _Base
