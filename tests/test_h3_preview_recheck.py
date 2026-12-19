"""Batch catalog checks on the actual channel; no downloads or configured local library."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_seedance20 import SPEC, case_library_routes as routes

assets = sys.modules[f"{SPEC.name}.preview_asset_manager"]


class CatalogLoadTests(unittest.TestCase):
    def test_public_listing_uses_one_manifest_snapshot_not_one_per_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager = assets.PreviewAssetManager(Path(tmp), assets.BOOTSTRAP_CHANNEL)
            with (
                patch.object(routes, "preview_asset_manager", return_value=manager),
                patch.object(routes, "_runtime_records", return_value={}) as local,
                patch.object(routes, "_bundled_preview_records", return_value={}),
                patch.object(manager, "channel", wraps=manager.channel) as channel,
            ):
                catalog = routes.runtime_public_catalog()
                items = [p for t in catalog["templates"] for p in t["previews"]]
                self.assertEqual(len(items), len(routes._allowed_previews()))
                self.assertTrue(all(p["downloadable"] and not p["available"] for p in items))
                self.assertEqual(local.call_count, 1)
                self.assertLessEqual(channel.call_count, 2)

    def test_status_reads_channel_once_and_notices_deleted_cached_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager = assets.PreviewAssetManager(Path(tmp), assets.BOOTSTRAP_CHANNEL)
            allowed = routes._allowed_previews()
            entry = next(iter(manager.channel(allowed)["_preview_index"].values()))
            manager.files_root.mkdir(parents=True, exist_ok=True)
            path = manager.files_root / entry["file"]
            path.write_bytes(b"GIF89a" + bytes(entry["bytes"] - 6))
            with patch.object(manager, "channel", wraps=manager.channel) as channel:
                self.assertGreaterEqual(manager.status(allowed)["cached_count"], 1)
                self.assertEqual(channel.call_count, 1)
            self.assertIsNone(manager.cached_path(entry["case_id"], allowed, verify_hash=True))
            path.unlink()
            self.assertEqual(manager.status(allowed)["cached_count"], 0)
