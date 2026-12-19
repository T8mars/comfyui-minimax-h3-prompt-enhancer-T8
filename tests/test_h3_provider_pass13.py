"""In-place GGUF updates in simulated registered roots; no weights or network."""
import os
import unittest
from unittest.mock import patch

import test_local_qwen4 as fixture


catalog = fixture.catalog


class InPlaceChanges(unittest.TestCase):
    setUp = fixture.Qwen4CatalogTests.setUp

    def test_correcting_non_sibling_makes_auto_ambiguous(self):
        fixture.write_gguf(self.llm / fixture.AD)
        shared = self.vision / fixture.AD_PROJ
        other = self.external / fixture.AD_PROJ
        fixture.write_gguf(shared, True)
        fixture.write_gguf(other, True, dim=4096)
        catalog.scan_gguf_catalog(refresh=True)
        self.assertEqual(catalog.resolve_projector_path(catalog.AUTO_MMPROJ, model_identifier=fixture.AD), shared)
        previous = other.stat()
        fixture.write_gguf(other, True, dim=2048)
        os.utime(other, ns=(previous.st_atime_ns, previous.st_mtime_ns + 2_000_000_000))
        with self.assertRaisesRegex(catalog.GGUFMetadataError, "ambiguous"):
            catalog.resolve_projector_path(catalog.AUTO_MMPROJ, model_identifier=fixture.AD)
        self.assertEqual(catalog.resolve_projector_path("clip_vision/" + shared.name, model_identifier=fixture.AD),
                         shared)

    def test_placeholder_finishes_and_projector_is_truncated(self):
        model, projector = self.llm / fixture.AD, self.vision / fixture.AD_PROJ
        model.touch()
        fixture.write_gguf(projector, True)
        catalog.scan_gguf_catalog(refresh=True)
        self.assertEqual(catalog.model_options(), [])
        fixture.write_gguf(model)
        self.assertEqual(catalog.model_options(), [model.name])
        self.assertTrue(catalog.catalog_public_payload()["models"][0]["vision_capable"])
        projector.write_bytes(b"")
        self.assertEqual(catalog.projector_options(), [catalog.AUTO_MMPROJ])
        self.assertFalse(catalog.catalog_public_payload()["models"][0]["vision_capable"])

    def test_changed_role_appears_in_the_correct_menu(self):
        asset = self.llm / "current.gguf"
        fixture.write_gguf(asset)
        catalog.scan_gguf_catalog(refresh=True)
        self.assertEqual(catalog.model_options(), [asset.name])
        fixture.write_gguf(asset, True)
        self.assertEqual(catalog.model_options(), [])
        self.assertEqual(catalog.projector_options(), [catalog.AUTO_MMPROJ, asset.name])

    def test_stable_cache_ignores_non_gguf_contents(self):
        log = self.external / "download.log"
        log.write_bytes(b"start")
        fixture.write_gguf(self.llm / fixture.AD)
        original = catalog.scan_gguf_catalog(refresh=True)
        log.write_bytes(b"finished")
        with patch.object(catalog, "_metadata_values", side_effect=AssertionError("re-read metadata")), \
                patch.object(catalog.Path, "rglob", side_effect=AssertionError("repeated tree walk")):
            self.assertIs(catalog.scan_gguf_catalog(), original)
