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

    def test_new_copy_is_not_hidden_by_an_unchanged_directory_mtime(self):
        projector = self.populate()
        sub = self.external / "existing"
        sub.mkdir()
        catalog.scan_gguf_catalog(refresh=True)
        before = sub.stat()
        fixture.write_gguf(sub / "nested.v1" / fixture.AD_PROJ, True)
        os.utime(sub, ns=(before.st_atime_ns, before.st_mtime_ns))
        with self.assertRaisesRegex(catalog.GGUFMetadataError, "ambiguous"):
            catalog.resolve_projector_path(catalog.AUTO_MMPROJ, model_identifier=fixture.AD)
        self.assertEqual(catalog.resolve_projector_path(
            "clip_vision/" + projector.name, model_identifier=fixture.AD), projector)

    def test_unavailable_model_path_becomes_readable_inside_ttl(self):
        # Simulate a temporary mount failure even where symlink creation
        # is unavailable (e.g. a standard Windows account).
        from unittest.mock import patch
        asset = self.llm / "mirror.gguf"
        fixture.write_gguf(asset)
        original = type(asset).stat

        def unmounted(path, *args, **kwargs):
            if path == asset:
                raise FileNotFoundError("volume unavailable")
            return original(path, *args, **kwargs)

        with patch.object(type(asset), "stat", unmounted):
            catalog.scan_gguf_catalog(refresh=True)
            self.assertEqual(catalog.model_options(), [])
        self.assertEqual(catalog.model_options(), [asset.name])

    def test_finished_suffixless_download_invalidates_empty_catalog(self):
        asset = self.llm / "model-blob"
        asset.touch()
        catalog.scan_gguf_catalog(refresh=True)
        self.assertEqual(catalog.model_options(), [])
        fixture.write_gguf(asset)
        self.assertEqual(catalog.model_options(), [asset.name])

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
