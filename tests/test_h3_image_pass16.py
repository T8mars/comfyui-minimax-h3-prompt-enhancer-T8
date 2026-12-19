"""H3 Image: CPU bfloat16 references must reach both provider encoders."""
import base64
import io
import json
import unittest
from unittest.mock import patch

from PIL import Image
import torch

from test_h3_image_node import Node, Session, Response, c, h, reply


class BFloat16References(unittest.TestCase):
    def test_mixed_reference_dtypes_keep_slot_order_pixels_and_cache(self):
        a = torch.zeros((1, 5, 7, 3), dtype=torch.bfloat16)
        a[..., 0] = 1
        a[..., 1] = 0.5
        b = torch.zeros((9, 4, 3), dtype=torch.float32)
        b[..., 2] = 1
        refs = {"reference_image_15": b, "reference_image_2": a}
        slot = "h3-bf16-edit-pass16"
        session = Session(Response(reply(c.EDIT, ratio="7:5")))
        with patch.object(h.requests, "Session", return_value=session):
            out = Node.execute(prompt="Keep the first composition.", task_type=c.EDIT, width=700, height=500,
                               api_mode=h.AI_WORKSHOP_API_MODE, api_key="test-placeholder",
                               reference_images=refs, recovery_slot=slot).result
            restored = Node.execute(recovery_action="restore_last", recovery_slot=slot).result
        self.assertEqual(restored[:3], out[:3])
        self.assertEqual(len(session.calls), 1)
        self.assertEqual([m["source_slot"] for m in json.loads(out[3])["image_map"]],
                         ["reference_image_2", "reference_image_15"])
        parts = session.calls[0][1]["json"]["messages"][0]["content"]
        for index, size, color in ((3, (7, 5), (255, 128, 0)), (5, (4, 9), (0, 0, 255))):
            encoded = parts[index]["image_url"]["url"].split(",", 1)[1]
            with Image.open(io.BytesIO(base64.b64decode(encoded))) as image:
                self.assertEqual((image.size, image.getpixel((0, 0))), (size, color))
        self.assertEqual(a.dtype, torch.bfloat16)
        self.assertEqual(a[0, 0, 0].tolist(), [1, 0.5, 0])

    def test_local_edit_serializes_unbatched_bfloat16_without_loading_model(self):
        image = torch.ones((7, 13, 4), dtype=torch.bfloat16, requires_grad=True)
        with patch.object(h, "LocalQwenProvider") as create:
            writer = create.return_value.__enter__.return_value
            writer.complete.return_value = reply(c.EDIT)
            out = Node.execute(prompt="Change sky color.", task_type=c.EDIT, api_mode=h.LOCAL_QWEN_API_MODE,
                               reference_images={"reference_image_1": image}).result
        writer.complete.assert_called_once()
        parts = writer.complete.call_args.args[0][0]["content"]
        self.assertTrue(parts[3]["image_url"]["url"].startswith("data:image/"))
        self.assertEqual(json.loads(out[3])["image_map"][0]["aspect_ratio"], "13:7")
        self.assertTrue(image.requires_grad)
