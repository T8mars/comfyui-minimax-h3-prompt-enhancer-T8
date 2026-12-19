"""H3 GGUF selection after model moves and lossless GGUF sharding."""
import struct
import unittest

import test_local_qwen4 as fixture


catalog = fixture.catalog


def split_pair(path, *, projector=False):
    for index in (1, 2):
        part = path.with_name(f"{path.stem}-{index:05d}-of-00002.gguf")
        fixture.write_gguf(part, projector)
        data = bytearray(part.read_bytes())
        struct.pack_into("<Q", data, 16, struct.unpack_from("<Q", data, 16)[0] + 2)
        for key, value in ((b"split.no", index - 1), (b"split.count", 2)):
            data += struct.pack("<Q", len(key)) + key + struct.pack("<IH", 2, value)
        part.write_bytes(data)
    return path.with_name(f"{path.stem}-00001-of-00002.gguf")


class SourcePairAndMoveTests(unittest.TestCase):
    setUp = fixture.Qwen4CatalogTests.setUp

    def test_split_main_never_auto_selects_other_distribution(self):
        main = split_pair(self.llm / fixture.AD)
        fixture.write_gguf(self.vision / fixture.OPEN_PROJ, True)
        payload = catalog.catalog_public_payload(refresh=True)
        self.assertFalse(payload["models"][0]["vision_capable"])
        with self.assertRaises(catalog.GGUFMetadataError):
            catalog.resolve_projector_path(catalog.AUTO_MMPROJ, model_identifier=main.name)

    def test_split_model_explicit_selection_still_validates_source(self):
        main = split_pair(self.llm / fixture.OPEN)
        fixture.write_gguf(self.vision / fixture.AD_PROJ, True)
        with self.assertRaises(catalog.GGUFMetadataError):
            catalog.resolve_projector_path("clip_vision/" + fixture.AD_PROJ, model_identifier=main.name)

    def test_matching_split_projector_can_be_auto_selected(self):
        fixture.write_gguf(self.llm / fixture.AD)
        expected = split_pair(self.vision / fixture.AD_PROJ, projector=True)
        fixture.write_gguf(self.vision / fixture.OPEN_PROJ, True)
        self.assertEqual(catalog.resolve_projector_path(catalog.AUTO_MMPROJ, model_identifier=fixture.AD), expected)

    def test_uppercase_architecture_preserves_source_pair_check(self):
        model = self.llm / fixture.OPEN
        fixture.write_gguf(model)
        model.write_bytes(model.read_bytes().replace(b"qwen4exp", b"QWEN4EXP"))
        fixture.write_gguf(self.vision / fixture.AD_PROJ, True)
        with self.assertRaises(catalog.GGUFMetadataError):
            catalog.resolve_projector_path("clip_vision/" + fixture.AD_PROJ, model_identifier=fixture.OPEN)

    def test_bare_workflow_name_still_resolves_after_move_during_ttl(self):
        model = self.llm / fixture.AD
        fixture.write_gguf(model)
        catalog.scan_gguf_catalog(refresh=True)
        moved = self.external / "nested" / model.name
        moved.parent.mkdir()
        model.replace(moved)
        self.assertEqual(catalog.resolve_gguf_path(model.name, label="model"), moved)

    def test_bare_workflow_name_must_not_guess_after_duplicate_added(self):
        first = self.llm / "first" / fixture.AD
        fixture.write_gguf(first)
        catalog.scan_gguf_catalog(refresh=True)
        fixture.write_gguf(self.external / "second" / fixture.AD)
        with self.assertRaisesRegex(catalog.GGUFMetadataError, "ambiguous"):
            catalog.resolve_gguf_path(first.name, label="model")
        self.assertEqual(catalog.resolve_gguf_path("first/" + first.name, label="model"), first)
