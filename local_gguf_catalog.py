from __future__ import annotations

import functools
import hashlib
import os
import re
import stat
import struct
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, BinaryIO


NODE_ROOT = Path(__file__).resolve().parent
MODEL_CATEGORY = "LLM"
MODEL_SUBDIRECTORY = Path("LLM")
PROJECTOR_CATEGORY = "clip_vision"
LEGACY_QWEN_SUBDIRECTORY = MODEL_SUBDIRECTORY / "Qwen3.8"
AUTO_MMPROJ = "AUTO（自动匹配）"
GGUF_SUFFIX = ".gguf"

_CATALOG_LOCK = threading.RLock()
_CATALOG_CACHE: tuple[
    float, tuple["GGUFModelInfo", ...], tuple[tuple[Path, bool], ...],
    dict[Path, tuple[object, ...] | None],
] | None = None
_CATALOG_TTL_SECONDS = 10.0
_MAX_METADATA_STRING_BYTES = 16 * 1024 * 1024
_MAX_ARRAY_ITEMS = 4_000_000


class GGUFMetadataError(RuntimeError):
    pass


@dataclass(frozen=True)
class GGUFModelInfo:
    identifier: str
    path: str
    filename: str
    size: int
    architecture: str = ""
    model_type: str = ""
    name: str = ""
    context_length: int = 0
    projector_type: str = ""
    has_vision_encoder: bool = False
    has_chat_template: bool = False
    metadata_readable: bool = False
    metadata_error: str = ""
    embedding_length: int = 0
    projection_dim: int = 0
    split_count: int = 0
    split_no: int = -1
    block_count: int = 0
    kv_bytes_per_token: int = 0

    @property
    def is_projector(self) -> bool:
        if self.model_type.casefold() == "mmproj" or self.architecture.casefold() == "clip":
            return True
        # A language model copied under a projector's filename is still a
        # language model. Preserve the name fallback for older sparse headers.
        if self.has_chat_template or self.embedding_length:
            return False
        return "mmproj" in self.filename.casefold()

    @property
    def is_model(self) -> bool:
        return not self.is_projector

    def as_public_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("path", None)
        payload.pop("split_count", None)
        payload.pop("split_no", None)
        payload.pop("block_count", None)
        payload.pop("kv_bytes_per_token", None)
        payload.update(
            is_projector=self.is_projector,
            text_capable=self.is_model,
        )
        return payload


def _models_root() -> Path:
    try:
        import folder_paths

        return Path(folder_paths.models_dir).resolve()
    except (ImportError, AttributeError):
        return (NODE_ROOT.parents[1] / "models").resolve()


def llm_model_directory() -> Path:
    return (_models_root() / MODEL_SUBDIRECTORY).resolve()


def legacy_qwen_model_directory() -> Path:
    return (_models_root() / LEGACY_QWEN_SUBDIRECTORY).resolve()


def _extra_path_configs(folder_paths: Any) -> list[Path]:
    """Only use ComfyUI's own startup files, never workflow-supplied paths."""
    module_file = getattr(folder_paths, "__file__", None)
    if not module_file:
        return []
    configs = [Path(module_file).resolve().with_name("extra_model_paths.yaml")]
    try:
        from comfy.cli_args import args
    except ImportError:
        return configs
    for group in getattr(args, "extra_model_paths_config", None) or ():
        configs.extend(Path(value).absolute() for value in group)
    return configs


@functools.lru_cache(maxsize=16)
def _configured_roots(config: Path, revision: tuple[int, ...]) -> tuple[tuple[str, Path, bool], ...]:
    # Cache by file identity and revision, not just the filename.
    import yaml

    try:
        data = yaml.safe_load(config.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError):
        return ()
    if not isinstance(data, dict):
        return ()
    entries = []
    for block in data.values():
        if not isinstance(block, dict):
            continue
        base = block.get("base_path", "")
        if not isinstance(base, str):
            continue
        base_dir = config.parent / os.path.expandvars(os.path.expanduser(base))
        for category in (MODEL_CATEGORY, PROJECTOR_CATEGORY):
            values = block.get(category)
            if not isinstance(values, str):
                continue
            for value in values.splitlines():
                if value.strip():
                    entries.append((category, base_dir / value, bool(block.get("is_default"))))
    return tuple(entries)


def _with_configured_roots(folder_paths: Any, category: str, roots: list[Path]) -> list[Path]:
    # Other extensions sometimes replace an entire category after ComfyUI has
    # loaded its YAML. Recover missing roots locally without replaying global
    # registration or changing the ordering of the surviving live paths.
    for config in _extra_path_configs(folder_paths):
        try:
            stat = config.stat()
            entries = _configured_roots(config, (stat.st_mtime_ns, stat.st_size, stat.st_dev,
                                                 stat.st_ino, stat.st_ctime_ns))
        except OSError:
            continue
        for key, path, is_default in entries:
            if key != category:
                continue
            try:
                path = path.resolve()
            except (OSError, RuntimeError, ValueError):
                continue
            if path not in roots:
                if is_default:
                    roots.insert(0, path)
                else:
                    roots.append(path)
    return roots


def _registered_model_roots() -> tuple[Path, ...]:
    default_root = llm_model_directory()
    roots: list[Path] = [default_root]
    try:
        import folder_paths

        if MODEL_CATEGORY not in folder_paths.folder_names_and_paths:
            folder_paths.folder_names_and_paths[MODEL_CATEGORY] = (
                [str(default_root)],
                {GGUF_SUFFIX},
            )
        else:
            paths, extensions = folder_paths.folder_names_and_paths[MODEL_CATEGORY]
            if str(default_root) not in paths:
                paths.append(str(default_root))
            if GGUF_SUFFIX not in extensions:
                # Do not mutate extension sets shared with unrelated model types.
                folder_paths.folder_names_and_paths[MODEL_CATEGORY] = (
                    paths, set(extensions).union({GGUF_SUFFIX})
                )
        roots = [Path(value).resolve() for value in folder_paths.get_folder_paths(MODEL_CATEGORY)]
        roots = _with_configured_roots(folder_paths, MODEL_CATEGORY, roots)
    except (ImportError, AttributeError, KeyError, TypeError, ValueError):
        pass
    result: list[Path] = []
    for root in roots:
        if root not in result:
            result.append(root)
    return tuple(result)


def _registered_projector_roots() -> tuple[Path, ...]:
    """Reuse ComfyUI's original vision folders, including extra_model_paths."""
    roots = [(_models_root() / PROJECTOR_CATEGORY).resolve()]
    try:
        import folder_paths

        if PROJECTOR_CATEGORY in folder_paths.folder_names_and_paths:
            roots.extend(Path(value).resolve() for value in folder_paths.get_folder_paths(PROJECTOR_CATEGORY))
        roots = _with_configured_roots(folder_paths, PROJECTOR_CATEGORY, roots)
    except (ImportError, AttributeError, KeyError, TypeError, ValueError):
        pass
    return tuple(dict.fromkeys(roots))


def _read_exact(handle: BinaryIO, size: int) -> bytes:
    data = handle.read(size)
    if len(data) != size:
        raise GGUFMetadataError("Unexpected end of GGUF metadata.")
    return data


def _unpack(handle: BinaryIO, layout: str) -> Any:
    size = struct.calcsize(layout)
    return struct.unpack(layout, _read_exact(handle, size))[0]


def _read_string(handle: BinaryIO, *, keep: bool) -> str:
    length = int(_unpack(handle, "<Q"))
    if length < 0 or length > _MAX_METADATA_STRING_BYTES:
        raise GGUFMetadataError("GGUF metadata string is unreasonably large.")
    data = _read_exact(handle, length)
    return data.decode("utf-8", errors="replace") if keep else ""


_SCALAR_LAYOUTS = {
    0: "<B",   # UINT8
    1: "<b",   # INT8
    2: "<H",   # UINT16
    3: "<h",   # INT16
    4: "<I",   # UINT32
    5: "<i",   # INT32
    6: "<f",   # FLOAT32
    7: "<?",   # BOOL
    10: "<Q",  # UINT64
    11: "<q",  # INT64
    12: "<d",  # FLOAT64
}


def _read_value(handle: BinaryIO, value_type: int, *, keep: bool) -> Any:
    if value_type in _SCALAR_LAYOUTS:
        value = _unpack(handle, _SCALAR_LAYOUTS[value_type])
        return value if keep else None
    if value_type == 8:  # STRING
        return _read_string(handle, keep=keep)
    if value_type == 9:  # ARRAY
        element_type = int(_unpack(handle, "<I"))
        length = int(_unpack(handle, "<Q"))
        if length < 0 or length > _MAX_ARRAY_ITEMS:
            raise GGUFMetadataError("GGUF metadata array is unreasonably large.")
        if element_type in _SCALAR_LAYOUTS and not keep:
            handle.seek(struct.calcsize(_SCALAR_LAYOUTS[element_type]) * length, os.SEEK_CUR)
            return None
        values = [_read_value(handle, element_type, keep=keep) for _ in range(length)]
        return values if keep else None
    raise GGUFMetadataError(f"Unsupported GGUF metadata value type: {value_type}.")


def _metadata_values(path: Path) -> dict[str, Any]:
    wanted = {
        "split.count",
        "split.no",
        "general.architecture",
        "general.type",
        "general.name",
        "tokenizer.chat_template",
        "clip.projector_type",
        "clip.has_vision_encoder",
        "clip.vision.projection_dim",
    }
    values: dict[str, Any] = {}
    with path.open("rb") as handle:
        if _read_exact(handle, 4) != b"GGUF":
            raise GGUFMetadataError("File does not start with the GGUF magic header.")
        version = int(_unpack(handle, "<I"))
        if version not in (2, 3):
            raise GGUFMetadataError(f"Unsupported GGUF version: {version}.")
        _tensor_count = int(_unpack(handle, "<Q"))
        kv_count = int(_unpack(handle, "<Q"))
        if kv_count < 0 or kv_count > 1_000_000:
            raise GGUFMetadataError("GGUF metadata entry count is invalid.")
        for _index in range(kv_count):
            key = _read_string(handle, keep=True)
            value_type = int(_unpack(handle, "<I"))
            keep = key in wanted or key.endswith((".context_length", ".embedding_length"))
            if value_type in (0, 1, 2, 3, 4, 5, 10, 11) and key.endswith((
                ".block_count", ".full_attention_interval", ".attention.head_count_kv",
                ".attention.key_length", ".attention.value_length",
            )):
                keep = True
            value = _read_value(handle, value_type, keep=keep)
            if keep:
                values[key] = value
    return values


def _has_gguf_magic(path: Path) -> bool:
    """Recognize extensionless GGUF blobs without trusting their filename.

    Some hosted ComfyUI installations deduplicate large models by exposing an
    extensionless UUID (often a relative symlink) under ``models/LLM``.  The
    lexical entry therefore has no ``.gguf`` suffix even though opening it
    reaches a valid GGUF file.  Reading four bytes keeps discovery cheap and
    prevents unrelated extensionless files from being offered as models.
    """

    try:
        with path.open("rb") as handle:
            return handle.read(4) == b"GGUF"
    except OSError:
        return False


def gguf_parts(path: Path) -> tuple[Path, ...]:
    """Use the canonical split layout only when confirmed by GGUF metadata."""
    if "-of-" not in path.name.casefold():
        return (path,)
    match = re.fullmatch(r"(.+)-([0-9]{5})(-of-)([0-9]{5})([.]gguf)", path.name, re.IGNORECASE)
    if not match:
        return (path,)
    try:
        first = _file_info(path, path.name)
        if first.split_count <= 1:
            return (path,)
        prefix, number, separator, total, suffix = match.groups()
        if first.split_no != 0 or number != "00001" or first.split_count != int(total):
            return ()
        parts = [path]
        for index in range(1, first.split_count):
            part = path.with_name(f"{prefix}-{index + 1:05d}{separator}{total}{suffix}")
            info = _file_info(part, part.name)
            if info.split_no != index or info.split_count != first.split_count:
                return ()
            parts.append(part)
        return tuple(parts)
    except OSError:
        return ()


def is_gguf_entrypoint(path: Path) -> bool:
    # Zero-byte placeholders are neither models nor usable vision projectors.
    try:
        info = path.stat()
    except OSError:
        return False
    return stat.S_ISREG(info.st_mode) and info.st_size > 0 and bool(gguf_parts(path))


def _is_supported_gguf_entry(path: Path) -> bool:
    """Return whether a lexical models/LLM entry is safe to expose.

    Normal ``*.gguf`` files retain the historical behavior.  A suffixless
    file or file symlink is accepted only when its resolved content carries
    the GGUF magic header.  Broken links, directories, and arbitrary UUID
    blobs are ignored.
    """

    if not is_gguf_entrypoint(path):
        return False
    suffix = path.suffix.casefold()
    if suffix == GGUF_SUFFIX:
        return True
    if suffix:
        return False
    return _has_gguf_magic(path)


def _file_info(path: Path, identifier: str) -> GGUFModelInfo:
    # A download manager can atomically replace a same-size file and restore
    # its timestamp. Include file identity without hashing model weights.
    stat = path.stat()
    if not stat.st_size:
        raise OSError("Empty GGUF file.")
    return _cached_model_info(str(path), identifier, stat.st_size, stat.st_mtime_ns,
                              stat.st_dev, stat.st_ino, stat.st_ctime_ns)


@functools.lru_cache(maxsize=512)
def _cached_model_info(path_value: str, identifier: str, size: int, mtime_ns: int,
                       device: int, inode: int, ctime_ns: int) -> GGUFModelInfo:
    del mtime_ns, device, inode, ctime_ns
    path = Path(path_value)
    try:
        values = _metadata_values(path)
        architecture = str(values.get("general.architecture") or "")
        context_keys = [key for key in values if key.endswith(".context_length")]
        context_length = int(values.get(f"{architecture}.context_length") or 0)
        if not context_length and context_keys:
            context_length = int(values.get(context_keys[0]) or 0)
        blocks = values.get(f"{architecture}.block_count", 0)
        if not 1 <= blocks <= 1024:
            blocks = 0
        interval = max(1, values.get(f"{architecture}.full_attention_interval", 1))
        heads = values.get(f"{architecture}.attention.head_count_kv", 0)
        key_width = values.get(f"{architecture}.attention.key_length", 0)
        value_width = values.get(f"{architecture}.attention.value_length", key_width)
        # Two bytes per K or V element. Hybrid models only cache full attention
        # on every Nth layer. Round up to allow for tails and auxiliary blocks.
        attention_layers = (blocks + interval - 1) // interval
        kv_bytes = 2 * heads * (key_width + value_width) * attention_layers
        return GGUFModelInfo(
            identifier=identifier,
            path=str(path),
            block_count=blocks,
            kv_bytes_per_token=kv_bytes if kv_bytes > 0 else 65536,
            # Keep the lexical models/LLM name.  The resolved target can be an
            # opaque UUID in a deduplicated store, while the symlink name can
            # still carry useful model/mmproj hints.
            filename=Path(identifier).name,
            size=size,
            architecture=architecture,
            model_type=str(values.get("general.type") or ""),
            name=str(values.get("general.name") or ""),
            context_length=context_length,
            embedding_length=int(values.get(f"{architecture}.embedding_length") or 0),
            projection_dim=int(values.get("clip.vision.projection_dim") or 0),
            projector_type=str(values.get("clip.projector_type") or ""),
            has_vision_encoder=bool(values.get("clip.has_vision_encoder", False)),
            has_chat_template=bool(str(values.get("tokenizer.chat_template") or "").strip()),
            metadata_readable=True,
            split_count=int(values.get("split.count", 0)),
            split_no=int(values.get("split.no", -1)),
        )
    except (OSError, ValueError, TypeError, GGUFMetadataError) as error:
        return GGUFModelInfo(
            identifier=identifier,
            path=str(path),
            filename=Path(identifier).name,
            size=size,
            metadata_error=str(error),
        )


def _identifier_for(path: Path, root: Path) -> str:
    relative = path.relative_to(root).as_posix()
    # The original node stored only the filename for models placed in the
    # historical Qwen3.8 folder. Keep that exact workflow value valid.
    if root == llm_model_directory() and path.parent == legacy_qwen_model_directory():
        return path.name
    return relative


def _root_namespace(root: Path, *, direct: bool = False) -> str:
    # Preserve all published root keys. When both LLM/foo and Qwen3.8/foo
    # exist, the old default-root key already names the legacy file.
    key = os.path.normcase(str(root))
    if direct:
        key = "direct:" + key
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]


def _catalog_stamp(path: Path) -> tuple[object, ...] | None:
    try:
        info = path.stat()
    except OSError:
        return None
    if stat.S_ISDIR(info.st_mode):
        # Rapid additions on Windows and timestamp-preserving sync can
        # leave a directory's mtime unchanged. Compare direct names too:
        # an extra mmproj must invalidate AUTO even in an empty subfolder.
        try:
            with os.scandir(path) as entries:
                names = frozenset(entry.name for entry in entries)
        except OSError:
            names = None
        return info.st_dev, info.st_ino, info.st_mtime_ns, names
    # Downloads may complete in-place under a .gguf or extensionless
    # filename. Watch candidates before they have a usable GGUF header.
    if stat.S_ISREG(info.st_mode) and path.suffix.casefold() in ("", GGUF_SUFFIX):
        return info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns, info.st_size
    return None


def scan_gguf_catalog(*, refresh: bool = False) -> tuple[GGUFModelInfo, ...]:
    global _CATALOG_CACHE
    now = time.monotonic()
    with _CATALOG_LOCK:
        # Removed or reordered roots change the meaning of aliases and AUTO
        # immediately. Keep the directory walk cached only for the same roots.
        roots = (tuple((root, False) for root in _registered_model_roots())
                 + tuple((root, True) for root in _registered_projector_roots()))
        if (not refresh and _CATALOG_CACHE and now - _CATALOG_CACHE[0] < _CATALOG_TTL_SECONDS
                and roots == _CATALOG_CACHE[2]
                and all(_catalog_stamp(p) == stamp for p, stamp in _CATALOG_CACHE[3].items())):
            # A queued workflow must not keep offering a now-incomplete set.
            cached = _CATALOG_CACHE[1]
            if all(gguf_parts(Path(item.path)) for item in cached if item.split_count > 1):
                return cached
        entries: dict[str, GGUFModelInfo] = {}
        seen_paths: set[Path] = set()
        # A newly installed second source pair can make AUTO ambiguous even
        # while every old file exists. Watch directory entries (including
        # empty subfolders) without re-reading model metadata on a cache hit.
        stamps = {root: _catalog_stamp(root) for root, _ in roots}
        # Both runtimes resolve bare filenames from Qwen3.8 first. Reserve
        # those identifiers regardless of rglob order and root priority.
        default, legacy = llm_model_directory(), legacy_qwen_model_directory()
        try:
            legacy_names = {os.path.normcase(p.name) for p in legacy.iterdir()
                            if _is_supported_gguf_entry(p)} if (default, False) in roots else set()
        except OSError:
            legacy_names = set()
        for root, projector_only in roots:
            if not root.is_dir():
                continue
            try:
                paths = root.rglob("*")
                for path in paths:
                    candidate = _is_supported_gguf_entry(path)
                    stamp = _catalog_stamp(path)
                    # Keep a missing stamp for an unresolved model symlink.
                    # Its external target can appear without touching this tree.
                    if stamp is not None or path.suffix.casefold() in ("", GGUF_SUFFIX):
                        stamps[path] = stamp
                    if not candidate:
                        continue
                    resolved = path.resolve()
                    if resolved in seen_paths:
                        continue
                    # Keep the user-facing identifier anchored to the lexical
                    # models/LLM path, while allowing the file itself to be a
                    # symlink into a mounted model store.  Path traversal is
                    # still blocked when identifiers are resolved for use.
                    identifier = _identifier_for(path, root)
                    if projector_only:
                        identifier = f"{PROJECTOR_CATEGORY}/{identifier}"
                    # Keep historical first-root identifiers, but expose other
                    # assets too instead of silently hiding a same-name model.
                    reserved = (path.parent != legacy and "/" not in identifier
                                and os.path.normcase(identifier) in legacy_names)
                    if os.path.normcase(identifier) in entries or reserved:
                        namespace = _root_namespace(root, direct=reserved and root == default)
                        identifier = f"@roots/{namespace}/{identifier}"
                    try:
                        info = _file_info(resolved, identifier)
                    except OSError:
                        # A single disappearing file must not hide its siblings.
                        continue
                    if projector_only and not info.is_projector:
                        continue
                    entries[os.path.normcase(identifier)] = info
                    seen_paths.add(resolved)
            except OSError:
                continue
        catalog = tuple(sorted(entries.values(), key=lambda item: item.identifier.casefold()))
        _CATALOG_CACHE = (now, catalog, roots, stamps)
        return catalog


def _safe_identifier(value: str, *, label: str) -> str:
    identifier = str(value or "").strip().replace("\\", "/")
    if not identifier:
        raise GGUFMetadataError(f"{label} is empty.")
    path = Path(identifier)
    suffix = path.suffix.casefold()
    if path.is_absolute() or ".." in path.parts or suffix not in {"", GGUF_SUFFIX}:
        raise GGUFMetadataError(
            f"{label} must be a relative GGUF file or verified suffixless GGUF entry "
            "inside registered LLM or clip_vision folders."
        )
    return Path(*path.parts).as_posix()


def _formerly_shadowed_path(identifier: str, catalog: tuple[GGUFModelInfo, ...]) -> Path | None:
    # Old workflows may have saved @roots keys for files that now own a
    # plain identifier. Only accept a match already in the scanned catalog.
    parts = identifier.split("/", 2)
    if len(parts) != 3:
        return None
    _, namespace, relative = parts
    namespace = os.path.normcase(namespace)
    default = llm_model_directory()
    candidates = []
    if "/" not in relative and namespace == _root_namespace(default):
        candidates.append(legacy_qwen_model_directory() / relative)
    if namespace == _root_namespace(default, direct=True):
        candidates.append(default / relative)
    candidates.extend(root / relative for root in _registered_model_roots()
                      if _root_namespace(root) == namespace)
    if "/" in relative and os.path.normcase(relative.partition("/")[0]) == PROJECTOR_CATEGORY:
        candidates.extend(root / relative.split("/", 1)[1] for root in _registered_projector_roots()
                          if _root_namespace(root) == namespace)
    scanned = {Path(item.path) for item in catalog}
    for entry in candidates:
        if _is_supported_gguf_entry(entry) and entry.resolve() in scanned:
            return entry.resolve()
    return None


def resolve_gguf_path(identifier: str, *, label: str, required: bool = True) -> Path:
    safe = _safe_identifier(identifier, label=label)
    # Vision/collision identifiers are virtual relative names, never OS paths.
    category = os.path.normcase(safe.partition("/")[0])
    if "/" in safe and category in (PROJECTOR_CATEGORY, "@roots"):
        # A saved virtual selection can be installed after the UI's first scan.
        # Retry a required miss once, without bypassing registration or aliases.
        for refresh in ((False, True) if required else (False,)):
            catalog = scan_gguf_catalog(refresh=refresh)
            for item in catalog:
                if Path(item.identifier) == Path(safe) and _is_supported_gguf_entry(Path(item.path)):
                    return Path(item.path)
            if category == "@roots":
                previous = _formerly_shadowed_path(safe, catalog)
                if previous is not None:
                    return previous
        if required:
            raise GGUFMetadataError(f"Missing {label}: {safe}. Rescan the registered model folders.")
        return llm_model_directory() / safe
    roots = _registered_model_roots()
    legacy_root = legacy_qwen_model_directory()
    candidates: list[Path] = []
    if "/" not in safe:
        candidates.append(legacy_root / safe)
    candidates.extend(root / Path(safe) for root in roots)
    for candidate in candidates:
        # Validate the lexical entry before resolving it.  This preserves the
        # fact that an extensionless UUID entry is a verified model link while
        # still returning the canonical target path to llama.cpp.  Relative
        # symlink targets are resolved by pathlib against the link's parent.
        if _is_supported_gguf_entry(candidate):
            return candidate.resolve()
    if "/" not in safe:
        # Only legacy bare-name fallbacks search the directory tree. A
        # move or a new duplicate can invalidate even a unique cached match.
        catalog = scan_gguf_catalog(refresh=required)
        matches = [
            Path(item.path)
            for item in catalog
            if item.filename.casefold() == safe.casefold() and is_gguf_entrypoint(Path(item.path))
        ]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            choices = ", ".join(item.identifier for item in catalog if Path(item.path) in matches)
            raise GGUFMetadataError(
                f"{label} filename is ambiguous. Select its relative path instead: {choices}"
            )
    fallback = candidates[0] if candidates else llm_model_directory() / safe
    if required:
        raise GGUFMetadataError(f"Missing {label}: {fallback}.")
    return fallback


def model_info_for(identifier: str) -> GGUFModelInfo | None:
    try:
        path = resolve_gguf_path(identifier, label="local GGUF", required=False)
    except GGUFMetadataError:
        return None
    if not path.is_file():
        return None
    return _current_info(path, identifier)


def _current_info(path: Path, fallback: str) -> GGUFModelInfo | None:
    # Reuse lexical GGUF names, but not metadata from a replaced file during
    # the catalog TTL. A normal hit costs a stat, not another metadata read.
    item = next((entry for entry in scan_gguf_catalog() if Path(entry.path) == path), None)
    if item is None and not _is_supported_gguf_entry(path):
        return None
    try:
        return _file_info(path, item.identifier if item is not None else fallback)
    except OSError:
        return None


def model_info_for_path(path: Path) -> GGUFModelInfo | None:
    resolved = Path(path).resolve()
    return _current_info(resolved, resolved.name)


def model_options() -> list[str]:
    values = [item.identifier for item in scan_gguf_catalog() if item.is_model]
    return values


def projector_options() -> list[str]:
    values = [item.identifier for item in scan_gguf_catalog() if item.is_projector]
    return [AUTO_MMPROJ, *values]


def _normalized_name(value: str) -> str:
    return "".join(character for character in value.casefold() if character.isalnum())


def _filename_tokens(value: str) -> set[str]:
    normalized = value.casefold().replace(".gguf", "")
    for separator in ("-", "_", "."):
        normalized = normalized.replace(separator, " ")
    ignored = {
        "mmproj", "f16", "f32", "bf16", "q8", "q8_0", "q4", "q4_k_m",
        "q6", "q6_k", "q3", "q3_k_s", "gguf", "fp8",
    }
    return {token for token in normalized.split() if token and token not in ignored}


def _parameter_scale(*values: str) -> str:
    for value in values:
        match = re.search(r"(?<![a-z0-9])(\d+(?:\.\d+)?)\s*b(?![a-z0-9])", value.casefold())
        if match:
            token = match.group(1)
            if "." in token:
                token = token.rstrip("0").rstrip(".")
            return token + "b"
    return ""


def _vision_family(*values: str) -> str:
    # Values are ordered from strongest metadata to weakest filename hints.
    # Return on the first recognized source so a descriptive filename cannot
    # override an authoritative architecture or projector type.
    for value in values:
        normalized = str(value or "").casefold()
        compact = "".join(character for character in normalized if character.isalnum())
        if "qwen4" in compact:
            return "qwen4"
        if "gemma4" in compact:
            return "gemma4"
        if "gemma3" in compact:
            return "gemma3"
        if "qwen3" in compact:
            return "qwen3"
        if "qwen2" in compact:
            return "qwen2"
    return ""


# These two distributions share general.name but ship distinct projectors.
# Use the published asset names, not personal absolute paths or display labels.
_QWEN4_PROJECTOR_PAIRS = {
    "qwen4-35b-a3b-uncensored-q4_k_m.gguf": "mmproj-qwen4-35b-a3b-uncensored-bf16.gguf",
    "qwen4-35b-a3b-uncensored-ad-q4_k_m.gguf": "mmproj-qwen4-35b-a3b-bf16.gguf",
}


def _source_filename(info: GGUFModelInfo) -> str:
    # Compare distribution names without changing the workflow or runtime
    # path. Never strip a shard-looking suffix on metadata alone or name alone.
    filename = info.filename.casefold()
    if info.split_no == 0 and info.split_count > 1:
        suffix = f"-00001-of-{info.split_count:05d}.gguf"
        if filename.endswith(suffix):
            return filename.removesuffix(suffix) + ".gguf"
    return filename


def _source_projector(model: GGUFModelInfo) -> str | None:
    if model.architecture.casefold() == "qwen4exp":
        return _QWEN4_PROJECTOR_PAIRS.get(_source_filename(model))
    return None


def _projector_family(projector: GGUFModelInfo) -> str:
    # Qwen4 reuses the qwen3vl merger; this is not a Qwen3 language model.
    if "qwen3vl" in projector.projector_type.casefold():
        if _vision_family(projector.name, projector.filename) == "qwen4":
            return "qwen4"
    return _vision_family(projector.projector_type, projector.name, projector.filename)


def _projector_compatible(model: GGUFModelInfo, projector: GGUFModelInfo) -> bool:
    family = _vision_family(model.architecture, model.name, model.filename)
    projector_family = _projector_family(projector)
    if family and projector_family and family != projector_family:
        return False
    if model.embedding_length and projector.projection_dim:
        if model.embedding_length != projector.projection_dim:
            return False
    model_scale = _parameter_scale(model.name, model.filename)
    projector_scale = _parameter_scale(projector.name, projector.filename)
    return not (model_scale and projector_scale and model_scale != projector_scale)


def recommended_projector(model_identifier: str) -> GGUFModelInfo | None:
    model = model_info_for(model_identifier)
    if model is None or model.is_projector:
        return None
    catalog = scan_gguf_catalog()
    projector = _recommended_for(model, catalog)
    if projector and _source_projector(model):
        # A new or corrected source pair outranks the shared copy. Compare
        # metadata, not just path membership, before invalidating the scan.
        sibling = Path(model.path).with_name(projector.filename)
        if sibling != Path(projector.path) and is_gguf_entrypoint(sibling):
            current = model_info_for_path(sibling)
            if current is not None and current not in catalog:
                return _recommended_for(model, scan_gguf_catalog(refresh=True))
    return projector


def _recommended_for(model: GGUFModelInfo, catalog: tuple[GGUFModelInfo, ...]) -> GGUFModelInfo | None:
    projectors = [item for item in catalog if item.is_projector and _projector_compatible(model, item)]
    expected = _source_projector(model)
    if expected:
        matches = [item for item in projectors if _source_filename(item) == expected]
        siblings = [item for item in matches if Path(item.path).parent == Path(model.path).parent]
        matches = siblings or matches
        # A missing or ambiguous source pair must never select the other build.
        return matches[0] if len(matches) == 1 else None
    if model.architecture.casefold() == "qwen4exp":
        siblings = [item for item in projectors if Path(item.path).parent == Path(model.path).parent]
        if len(siblings) == 1:
            return siblings[0]
        if len(projectors) > 1:
            # Renamed Qwen4 derivatives can share identical general.name.
            # Name similarity alone cannot establish a distribution's source.
            return None
    if not projectors:
        return None
    model_name = _normalized_name(model.name)
    model_parent = Path(model.path).parent
    model_scale = _parameter_scale(model.name, model.filename)
    model_family = _vision_family(model.architecture, model.name, model.filename)
    compatible_projectors: list[GGUFModelInfo] = []
    for projector in projectors:
        projector_family = _projector_family(projector)
        if model_family and projector_family and model_family != projector_family:
            continue
        projector_scale = _parameter_scale(projector.name, projector.filename)
        if model_scale and projector_scale and model_scale != projector_scale:
            continue
        compatible_projectors.append(projector)
    projectors = compatible_projectors
    if not projectors:
        return None

    def score(projector: GGUFModelInfo) -> tuple[int, str]:
        value = 0
        projector_name = _normalized_name(projector.name)
        if model_name and projector_name and model_name == projector_name:
            value += 100
        if Path(projector.path).parent == model_parent:
            value += 40
        projector_scale = _parameter_scale(projector.name, projector.filename)
        if model_scale and projector_scale:
            # A same-directory projector is not enough: a 27B projector must
            # never be auto-selected for a 9B model. Matching parameter scale
            # is a much stronger compatibility signal than folder placement.
            value += 60 if model_scale == projector_scale else -120
        if model.architecture.casefold() == "qwen35" and "qwen3vl" in projector.projector_type.casefold():
            value += 25
        projector_family = _projector_family(projector)
        if model_family and projector_family == model_family:
            value += 80
        if projector.has_vision_encoder:
            value += 5
        model_tokens = _filename_tokens(model.filename)
        projector_tokens = _filename_tokens(projector.filename)
        if model_tokens and projector_tokens:
            overlap = len(model_tokens & projector_tokens) / len(model_tokens | projector_tokens)
            value += round(overlap * 30)
        return value, projector.identifier.casefold()

    ranked = sorted(projectors, key=lambda item: (-score(item)[0], score(item)[1]))
    best = ranked[0]
    best_score = score(best)[0]
    if model.architecture == "qwen4exp" and len(ranked) > 1 and score(ranked[1])[0] == best_score:
        return None
    if best_score >= 40:
        return best
    if len(projectors) == 1:
        projector_scale = _parameter_scale(best.name, best.filename)
        if model_scale and projector_scale and model_scale != projector_scale:
            return None
        return best
    return None


def resolve_projector_path(selection: str, *, model_identifier: str) -> Path:
    value = str(selection or "").strip()
    if not value or value == AUTO_MMPROJ:
        projector = recommended_projector(model_identifier)
        if projector is None or model_info_for_path(Path(projector.path)) != projector:
            # Re-evaluate once if the expected asset vanished or changed
            # since the last UI scan; never hand a stale path to the runtime.
            scan_gguf_catalog(refresh=True)
            projector = recommended_projector(model_identifier)
        if projector is None or not is_gguf_entrypoint(Path(projector.path)):
            raise GGUFMetadataError(
                "No matching vision projector was found. Put the model's mmproj GGUF in "
                f"{llm_model_directory()}, a registered clip_vision folder, or select it explicitly. "
                "Missing or ambiguous source pairs are not interchangeable."
            )
        return Path(projector.path)
    path = resolve_gguf_path(value, label="local vision projector")
    info = model_info_for(value)
    if info is not None and info.metadata_readable and not info.is_projector:
        raise GGUFMetadataError(f"Selected vision projector is a model GGUF, not an mmproj: {value}")
    model = model_info_for(model_identifier)
    if model is not None and info is not None and not _projector_compatible(model, info):
        raise GGUFMetadataError("Selected model/mmproj architecture, parameter scale or projection dimension conflicts.")
    expected = _source_projector(model) if model else None
    selected = _source_filename(info) if info else None
    if expected and selected in _QWEN4_PROJECTOR_PAIRS.values() and selected != expected:
        raise GGUFMetadataError("Selected Qwen4 mmproj belongs to the other distribution; select this model's source pair.")
    return path


def known_asset_status(
    catalog: dict[str, Any], legacy: Path, known: dict[str, tuple[int, str]],
    projector_name: str, projector_size: int,
) -> tuple[dict[str, bool], bool]:
    """Inspect each copy independently. A status check never selects a bare name."""
    def present(group: str, name: str, size: int) -> bool:
        if any(item["filename"].casefold() == name.casefold() and item["size"] == size
               for item in catalog.get(group, [])):
            return True
        # Keep support for a legacy installation outside the registered catalog.
        try:
            path = legacy / name
            return path.is_file() and path.stat().st_size == size
        except OSError:
            return False

    installed = {name: present("models", name, size) for name, (size, _) in known.items()}
    expected = {name.casefold(): size for name, (size, _) in known.items()}
    for item in catalog.get("models", []):
        if expected.get(item["filename"].casefold()) == item["size"]:
            item["verification_tier"] = "project_tested_pinned_size_match"
        elif item.get("metadata_readable"):
            item["verification_tier"] = "runtime_supported_unverified"
        else:
            item["verification_tier"] = "discovered_unverified"
    return installed, present("projectors", projector_name, projector_size)


def catalog_public_payload(*, refresh: bool = False) -> dict[str, Any]:
    catalog = scan_gguf_catalog(refresh=refresh)
    models = [item for item in catalog if item.is_model]
    projectors = [item for item in catalog if item.is_projector]
    model_payload: list[dict[str, Any]] = []
    for item in models:
        data = item.as_public_dict()
        projector = _recommended_for(item, catalog)
        data["recommended_projector"] = projector.identifier if projector else ""
        data["vision_capable"] = projector is not None
        model_payload.append(data)
    return {
        "model_directory": str(llm_model_directory()),
        "projector_directories": [str(root) for root in _registered_projector_roots()],
        "model_count": len(models),
        "projector_count": len(projectors),
        "models": model_payload,
        "projectors": [item.as_public_dict() for item in projectors],
        "model_options": [item.identifier for item in models],
        "projector_options": [AUTO_MMPROJ, *(item.identifier for item in projectors)],
    }


__all__ = [
    "AUTO_MMPROJ",
    "GGUFMetadataError",
    "GGUFModelInfo",
    "catalog_public_payload",
    "legacy_qwen_model_directory",
    "llm_model_directory",
    "model_info_for",
    "model_info_for_path",
    "model_options",
    "projector_options",
    "recommended_projector",
    "resolve_gguf_path",
    "resolve_projector_path",
    "scan_gguf_catalog",
]
