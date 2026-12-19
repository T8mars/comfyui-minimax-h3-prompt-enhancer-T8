"""Catalog and runtime identities on temporary GGUF headers; no inference."""
import hashlib
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import test_local_qwen4 as fixture


catalog = fixture.catalog
write_gguf = fixture.write_gguf


def _saved_key(root, relative):
    # Reproduce the published identifier independently of the current helper.
    namespace = hashlib.sha256(os.path.normcase(str(root)).encode("utf-8")).hexdigest()[:12]
    return f"@roots/{namespace}/{relative}"


class CatalogRecheck(unittest.TestCase):
    setUp = fixture.Qwen4CatalogTests.setUp

    @staticmethod
    def resolve(identifier):
        return catalog.resolve_gguf_path(identifier, label="model")

    def replace(self, path, *, projector=False):
        original = path.stat()
        tmp = self.base / "replacement.tmp"
        write_gguf(tmp, projector=projector, dim=4096)
        os.utime(tmp, ns=(original.st_atime_ns, original.st_mtime_ns))
        os.replace(tmp, path)
        current = path.stat()
        self.assertEqual((original.st_size, original.st_mtime_ns), (current.st_size, current.st_mtime_ns))

    def test_legacy_name_and_direct_root_are_both_selectable(self):
        name = "same.gguf"
        old = self.llm / "Qwen3.8" / name
        new = self.llm / name
        write_gguf(new, name="direct")
        write_gguf(old, name="legacy")
        entries = catalog.scan_gguf_catalog(refresh=True)
        self.assertEqual(len(entries), 2)
        self.assertEqual(self.resolve(name), old)
        self.assertEqual(self.resolve(_saved_key(self.llm, name)), old)
        for entry in entries:
            self.assertEqual(self.resolve(entry.identifier), Path(entry.path))
            self.assertEqual(catalog.model_info_for(entry.identifier).name, entry.name)

    def test_external_first_three_way_collision_and_saved_key_after_unshadow(self):
        name = "same.gguf"
        paths = [self.llm / "Qwen3.8" / name, self.llm / name, self.external / name]
        for path in paths:
            write_gguf(path)
        sys.modules["folder_paths"].folder_names_and_paths["LLM"][0].reverse()
        entries = catalog.scan_gguf_catalog(refresh=True)
        keys = {Path(item.path): item.identifier for item in entries}
        self.assertEqual(set(keys), set(paths))
        self.assertEqual(keys[paths[0]], name)
        self.assertEqual(keys[paths[2]], _saved_key(self.external, name))
        for path, key in keys.items():
            self.assertEqual(self.resolve(key), path)
        paths[0].unlink()
        paths[2].unlink()
        catalog.scan_gguf_catalog(refresh=True)
        self.assertEqual(self.resolve(keys[paths[1]]), paths[1])
        with self.assertRaises(catalog.GGUFMetadataError):
            self.resolve(keys[paths[2]])

    def test_replacement_changes_runtime_identity_and_metadata_during_ttl(self):
        path = self.llm / "same.gguf"
        write_gguf(path)
        identity = fixture.support.asset_identity(path)
        catalog.scan_gguf_catalog(refresh=True)
        self.replace(path)
        self.assertNotEqual(fixture.support.asset_identity(path), identity)
        self.assertEqual(catalog.model_info_for(path.name).embedding_length, 4096)
        self.assertEqual(catalog.model_info_for_path(path).embedding_length, 4096)

    def test_refresh_keeps_metadata_cache_only_for_unchanged_files(self):
        path = self.llm / "same.gguf"
        write_gguf(path)
        with patch.object(catalog, "_metadata_values", wraps=catalog._metadata_values) as read:
            for _ in range(2):
                self.assertEqual(catalog.scan_gguf_catalog(refresh=True)[0].embedding_length, 2048)
                self.assertEqual(catalog.model_info_for_path(path).embedding_length, 2048)
            self.assertEqual(read.call_count, 1)
            self.replace(path)
            self.assertEqual(catalog.scan_gguf_catalog(refresh=True)[0].embedding_length, 4096)
            self.assertEqual(read.call_count, 2)

    def test_deleted_basename_does_not_return_nonexistent_model(self):
        path = self.llm / "gone.gguf"
        write_gguf(path)
        catalog.scan_gguf_catalog(refresh=True)
        path.unlink()
        with self.assertRaisesRegex(catalog.GGUFMetadataError, "Missing"):
            self.resolve(path.name)
        self.assertIsNone(catalog.model_info_for_path(path))

    def test_auto_rechecks_removed_projector_before_runtime(self):
        path = self.vision / fixture.AD_PROJ
        write_gguf(self.llm / fixture.AD)
        write_gguf(path, True)
        catalog.scan_gguf_catalog(refresh=True)
        path.unlink()
        with self.assertRaisesRegex(catalog.GGUFMetadataError, "No matching"):
            catalog.resolve_projector_path(catalog.AUTO_MMPROJ, model_identifier=fixture.AD)

    def test_auto_rechecks_same_size_replacement_before_runtime(self):
        path = self.vision / fixture.AD_PROJ
        write_gguf(self.llm / fixture.AD)
        write_gguf(path, True)
        catalog.scan_gguf_catalog(refresh=True)
        self.assertEqual(catalog.resolve_projector_path(catalog.AUTO_MMPROJ, model_identifier=fixture.AD), path)
        self.replace(path, projector=True)
        with self.assertRaisesRegex(catalog.GGUFMetadataError, "No matching"):
            catalog.resolve_projector_path(catalog.AUTO_MMPROJ, model_identifier=fixture.AD)
        with self.assertRaisesRegex(catalog.GGUFMetadataError, "dimension"):
            catalog.resolve_projector_path("clip_vision/" + fixture.AD_PROJ, model_identifier=fixture.AD)
