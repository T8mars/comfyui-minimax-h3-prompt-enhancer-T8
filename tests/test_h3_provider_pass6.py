"""Correcting an existing Qwen4 source pair must take effect inside the scan TTL."""
import unittest

import test_local_qwen4 as fixture


catalog = fixture.catalog


class CorrectedProjectorTests(unittest.TestCase):
    setUp = fixture.Qwen4CatalogTests.setUp

    def check_corrected_pair(self, model, projector, *, wrong_role):
        sibling = self.llm / projector
        shared = self.vision / projector
        fixture.write_gguf(self.llm / model)
        fixture.write_gguf(shared, projector=True)
        fixture.write_gguf(sibling, projector=not wrong_role, dim=2048 if wrong_role else 4096)
        original = catalog.scan_gguf_catalog(refresh=True)

        def auto():
            return catalog.resolve_projector_path(catalog.AUTO_MMPROJ, model_identifier=model)

        self.assertEqual(auto(), shared)
        self.assertIs(catalog.scan_gguf_catalog(), original, "unchanged incompatible copy triggered rescan")
        temp = self.base / "replacement.tmp"
        fixture.write_gguf(temp, projector=True)
        temp.replace(sibling)
        self.assertEqual(auto(), sibling)
        self.assertEqual(catalog.resolve_projector_path("clip_vision/" + projector,
                         model_identifier=model), shared, "explicit selection must stay explicit")
        catalog.scan_gguf_catalog(refresh=True)
        self.assertEqual(auto(), sibling)

    def test_replacing_wrong_dimension_with_correct_source_pair(self):
        self.check_corrected_pair(fixture.AD, fixture.AD_PROJ, wrong_role=False)

    def test_replacing_language_model_with_correct_source_pair(self):
        self.check_corrected_pair(fixture.OPEN, fixture.OPEN_PROJ, wrong_role=True)
