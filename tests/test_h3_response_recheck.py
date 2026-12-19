"""Public H3 responses must be usable without leaking a model's response wrapper."""
import json
import unittest
from unittest.mock import patch

from test_nodes import FakeSession, PromptEnhancerTests as _Base, basic_output, nodes, torch


class H3NativeResponses(unittest.TestCase):
    run_enhancer = _Base.run_enhancer

    def fields(self, shots=1):
        return dict(item.split(": ", 1) for item in basic_output(shots=shots).split("\n\n"))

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
