"""GGUF aliases and catalog cache changes without weights or model loading."""
import os
import unittest

import test_local_qwen4 as fixture


catalog = fixture.catalog


class LiveCatalogTests(unittest.TestCase):
    setUp = fixture.Qwen4CatalogTests.setUp

    def populate(self):
        fixture.write_gguf(self.llm / fixture.AD)
        projector = self.vision / fixture.AD_PROJ
        fixture.write_gguf(projector, True)
        return projector

    def test_saved_windows_projector_alias_uses_native_case_rules(self):
        projector = self.populate()
        alias = "clip_vision/" + fixture.AD_PROJ.lower()
        if os.path.normcase("A") == "a":
            for path in (alias, alias.upper().replace("/", "\\")):
                with self.subTest(path=path):
                    self.assertEqual(catalog.resolve_projector_path(path, model_identifier=fixture.AD), projector)
        else:
            with self.assertRaises(catalog.GGUFMetadataError):
                catalog.resolve_projector_path(alias, model_identifier=fixture.AD)

    def test_new_copy_requires_explicit_choice_inside_ttl(self):
        projector = self.populate()
        sub = self.external / "existing"
        sub.mkdir()
        catalog.scan_gguf_catalog(refresh=True)
        self.assertEqual(catalog.resolve_projector_path(catalog.AUTO_MMPROJ, model_identifier=fixture.AD), projector)
        fixture.write_gguf(sub / fixture.AD_PROJ, True)
        with self.assertRaisesRegex(catalog.GGUFMetadataError, "ambiguous"):
            catalog.resolve_projector_path(catalog.AUTO_MMPROJ, model_identifier=fixture.AD)
        self.assertEqual(catalog.resolve_projector_path("clip_vision/" + fixture.AD_PROJ,
                         model_identifier=fixture.AD), projector)

    def test_projector_menu_and_recommendation_follow_move_inside_ttl(self):
        projector = self.populate()
        catalog.scan_gguf_catalog(refresh=True)
        moved = self.external / projector.name
        projector.replace(moved)
        self.assertEqual(catalog.projector_options(), [catalog.AUTO_MMPROJ, projector.name])
        self.assertEqual(catalog.recommended_projector(fixture.AD).path, str(moved))

    def test_nested_model_move_and_delete_update_model_menu(self):
        old = self.llm / "nested" / fixture.AD
        fixture.write_gguf(old)
        entries = catalog.scan_gguf_catalog(refresh=True)
        self.assertIs(catalog.scan_gguf_catalog(), entries)
        moved = self.llm / "nested" / "renamed.gguf"
        old.replace(moved)
        self.assertEqual(catalog.model_options(), ["nested/renamed.gguf"])
        moved.unlink()
        self.assertEqual(catalog.model_options(), [])
