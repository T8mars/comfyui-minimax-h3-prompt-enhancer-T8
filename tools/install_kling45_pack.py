"""Install only verified author markdown and optional cue data into the local ignored runtime directory.

Run from a full checkout: python tools/install_kling45_pack.py <parent-of-author-folders> [--upgrade]
No downloads, execution of Skill scripts, credentials, or changes to a source Skill.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path
import stat
import sys
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kling45_rules import INDEX, PACK, PREVIOUS, SOURCES, private_note, verified_file  # noqa: E402

from kling45_focus import INPUT_DIGEST, PREVIOUS_INPUT, ROUTE_DIGEST, ROUTE_FILE, decode  # noqa: E402


def _cue_rows(data):
    """Read pinned literals only. Never import or evaluate a Skill program."""
    pairs = "RELATIONS TRACE PULSE EXTEND TOUCH FLUX FIELD ISSUES CONTRAST FOCUS CLARIFY".split()
    groups = (
        "_EVENT_RULES _OUTCOME _GESTURE _RECOVERY _CONSEQUENCE _LIMITED_EVENTS "
        "_CUE_TABLE _EXCHANGE_SPEC _CARRYOVER _TRACKS _FLOW _DYNAMICS _SEQUENCE _PROOFS _REACTIONS"
    ).split()
    tables = {}
    constants = {}
    for node in ast.parse(data).body:
        if isinstance(node, ast.AugAssign) and getattr(node.target, "id", "") == "_PROOFS":
            tables["_PROOFS"].extend(ast.literal_eval(node.value))
            continue
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        name = getattr(node.targets[0], "id", "")
        value = node.value
        if name in ("_SINGLE_VIEW", "_VIS_JOB"):
            constants[name] = ast.literal_eval(value.args[0])
        elif name in (*pairs, "CUES", "PAIRS"):
            tables[name] = ast.literal_eval(value)
        elif name in groups:
            if name in ("_GESTURE", "_RECOVERY", "_CONSEQUENCE"):
                value = value.generators[0].iter
            elif name == "_REACTIONS":
                value = value.args[0]
            if name in ("_SEQUENCE", "_PROOFS"):
                for item in value.elts:
                    item.elts = [
                        ast.Constant(constants[x.value.id])
                        if isinstance(x, ast.Attribute) and x.attr == "pattern" else x for x in item.elts
                    ]
            tables[name] = list(ast.literal_eval(value))
    rows = [[name, n, a, b] for name in pairs for n, a, b in tables[name]]
    for name in ("CUES", "PAIRS"):
        rows.extend([name, n, a, b] for n, (a, b) in tables[name].items())
    for name in groups:
        for n, *parts in tables[name]:
            # Only two or more positive anchors; never treat a guard as evidence.
            if name == "_REACTIONS":
                alternatives, veto = parts
                rows.extend(["REACTIONS", n, *group, veto] for group in alternatives)
            elif name == "_EXCHANGE_SPEC":
                anchors, _, veto = parts
                rows.append(["EXCHANGE", n, *anchors, veto])
            elif name in ("_EVENT_RULES", "_OUTCOME"):
                rows.append([name[1:], n, *parts[:-1]])  # trailing chapter IDs
            elif len(parts) >= 2:
                rows.append([name[1:], n, *parts])
    return rows


def _linked(path):
    """Reject symlinks and Windows directory junctions, including on Python 3.10."""
    try:
        return path.is_symlink() or bool(getattr(path.lstat(), "st_file_attributes", 0)
                                        & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    except FileNotFoundError:
        return False


def extract_pairs(folder):
    f = folder / "scripts" / "pick.py"
    if _linked(f.parent) or _linked(f):
        raise ValueError("Unexpected link in private cue source.")
    if not f.exists():
        return None
    if not f.is_file() or not f.resolve().is_relative_to(folder.resolve()) or f.stat().st_size > 800000:
        raise ValueError("Use the original local Skill checkout.")
    b = f.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(b).hexdigest() not in (INPUT_DIGEST, PREVIOUS_INPUT):
        raise ValueError("Wrong version of the optional author cue data.")
    data = json.dumps(_cue_rows(b), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    decode(data)
    return data


def _read_bundle(root, pack):
    if _linked(root) or _linked(root / "references"):
        raise ValueError("Use original, non-linked Skill directories.")
    return {key: verified_file(root, pack, key) for key in pack["files"]}


def _check_legacy(folder):
    # The 52 original chapter files are byte-identical in both releases.
    old = {name: SOURCES[0]["files"][name] for _, end, name in SOURCES[0]["chapters"] if end <= 522}
    old["SKILL.md"] = "d00b7a43a5639a36b6f4854b60bee10ee3e4dc86e8704bbc5d2bd3444c7c6a56"
    _read_bundle(folder, {"files": old})
    _check_inventory(folder, old, "cue-pairs-v1.json",
                     "2717edd2b279e1ce319b2dff8e8ed2b4db51e9579ba4f7f470e659fa0f622746")


def _check_inventory(folder, files, route, route_digest):
    # Only move pristine installer outputs; never relocate a user's own files.
    if ({p.name for p in folder.iterdir()} - {"SKILL.md", "references", route}
            or {f"references/{p.name}" for p in (folder / "references").iterdir()} != set(files) - {"SKILL.md"}):
        raise ValueError("Extra or missing private files. Preserve your changes and upgrade manually.")
    path = folder / route
    if _linked(path) or (path.exists() and (
            not path.is_file() or path.stat().st_size > 400000
            or hashlib.sha256(path.read_bytes()).hexdigest() != route_digest)):
        raise ValueError("Unexpected private cue index. Preserve your changes and upgrade manually.")


def publish_directory(prepared, target):
    # Windows indexers can momentarily hold a handle on a just-written file.
    # Retry only access/sharing failures, and never merge or replace a folder.
    for attempt in range(7):
        if target.exists() or _linked(target):
            raise FileExistsError("Private bundle appeared during installation.")
        try:
            prepared.rename(target)
            return
        except PermissionError as exc:
            if attempt == 6 or getattr(exc, "winerror", None) not in (5, 32, 33):
                raise
            time.sleep(.08 * 2**attempt)


def _swap(prepared, out, version):
    # One intact sibling backup per swap, on the same filesystem. Leave it
    # available even if recovery fails because another process created 'out'.
    backup = Path(tempfile.mkdtemp(dir=out.parent, prefix=f".previous-{version}-"))
    archived = backup / out.name
    publish_directory(out, archived)
    try:
        publish_directory(prepared, out)
    except BaseException:
        try:
            publish_directory(archived, out)
        except OSError as exc:
            raise RuntimeError(f"Could not restore automatically. Original preserved at: {backup}") from exc
        raise
    print(f"Preserved v{version} in {backup}")
    return backup


def _destination(destination):
    root = Path(destination).expanduser().absolute()
    if _linked(root) or _linked(root.parent):
        raise ValueError("Choose a real private runtime directory.")
    return root


def _prior_version(folder):
    try:
        _read_bundle(folder, PREVIOUS)
    except (ValueError, OSError):
        _check_legacy(folder)
        return "1.56.0"
    _check_inventory(folder, PREVIOUS["files"], ROUTE_FILE, ROUTE_DIGEST)
    return PREVIOUS["version"]


def _stage_zip(archive, destination):
    """Materialize only our manifest's fixed keys; no paths or code selected by a ZIP."""
    if _linked(archive) or archive.stat().st_size > 16 * 1024**2:
        raise ValueError("Supply the original author ZIP.")
    data = archive.read_bytes()
    digest = "sha256:" + hashlib.sha256(data).hexdigest()
    matches = [p for p in SOURCES if p["pin"] == digest]
    if len(matches) != 1:
        raise ValueError("Unrecognized author ZIP. Use the original release or a verified extracted folder.")
    pack = matches[0]
    folder = destination / pack["name"]
    with zipfile.ZipFile(archive) as bundle:
        keys = list(pack["files"])
        if pack["chapters"]:
            keys.append("scripts/pick.py")  # literal data only; never imported, executed or installed
        for key in keys:
            item = bundle.getinfo(pack["name"] + "/" + key)
            if item.file_size > 2_000_000:
                raise ValueError("Unexpected Skill file size.")
            target = folder / key
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(bundle.read(item))


def rollback(backup, destination=PACK):
    """Restore a pristine, locally backed up motion pack. Other Skills are untouched."""
    root = _destination(destination)
    backup = Path(backup).expanduser().absolute()
    if (_linked(backup) or backup.parent.resolve() != root.resolve()
            or not backup.name.startswith((".previous-1.56.0-", ".previous-1.89.0-"))):
        raise ValueError("Choose a v1.56.0 or v1.89.0 backup directory printed by --upgrade.")
    pack = SOURCES[0]
    out = root / pack["name"]
    restored = _prior_version(backup / out.name)
    if not backup.name.startswith(f".previous-{restored}-"):
        raise ValueError("Backup version mismatch.")
    _read_bundle(out, pack)
    _check_inventory(out, pack["files"], ROUTE_FILE, ROUTE_DIGEST)
    saved = _swap(backup / out.name, out, pack["version"])
    print(f"Restored v{restored}. Fully restart ComfyUI.")
    return saved


def install(source, destination=PACK, *, upgrade=False):
    source = Path(source).expanduser().absolute()
    if _linked(source):
        raise ValueError("Select the original Skill folder or ZIP.")
    if source.is_file() or (source.is_dir() and not any((source/p["name"]).is_dir() for p in SOURCES)):
        archives = [source] if source.is_file() else [
            z for p in SOURCES for z in [source / (p["name"]+"-v"+p["version"]+".zip")] if z.is_file()]
        if archives:
            with tempfile.TemporaryDirectory(prefix="t8-kling-") as td:
                for archive in archives:
                    _stage_zip(archive, Path(td))
                return install(Path(td), destination, upgrade=upgrade)
    source = source.resolve()
    destination = _destination(destination)
    bundles = [s for s in SOURCES if (source/s["name"]).is_dir()]
    if not bundles:
        raise ValueError("Choose an original Skill ZIP or the directory containing the ZIPs or extracted Skills.")
    validated = {}
    cues = None
    legacy = None
    for pack in bundles:
        name = pack["name"]
        validated[name] = _read_bundle(source/name, pack)
        if pack["chapters"]:
            if not all(private_note(i, source) for i in INDEX):
                raise ValueError("Missing chapter text")
            cues = extract_pairs(source/name)
        out = destination/name
        if out.exists() or _linked(out):
            try:
                _read_bundle(out, pack)
            except (ValueError, OSError):
                if not pack["chapters"]:
                    raise
                if not upgrade:
                    raise ValueError("Existing Skill differs. Use --upgrade for a pristine v1.56.0 or v1.89.0 install.") from None
                legacy = _prior_version(out)
            else:
                if pack["chapters"]:
                    _check_inventory(out, pack["files"], ROUTE_FILE, ROUTE_DIGEST)
    destination.mkdir(exist_ok=True, parents=True)
    backup = None
    for pack in bundles:
        name = pack["name"]
        out = destination/name
        upgrading = legacy and bool(pack["chapters"])
        if not out.exists() or upgrading:
            with tempfile.TemporaryDirectory(dir=destination, prefix=".verified-") as td:
                temp = Path(td) / name
                for key, text in validated[name].items():
                    p = temp/key
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(text.encode("utf-8"))
                    verified_file(temp, pack, key)
                if pack["chapters"] and cues is not None:
                    (temp / ROUTE_FILE).write_bytes(cues)
                    decode((temp / ROUTE_FILE).read_bytes())
                if upgrading:
                    if _prior_version(out) != legacy:
                        raise ValueError("Installation changed during upgrade.")
                    backup = _swap(temp, out, legacy)
                else:
                    publish_directory(temp, out)
        _read_bundle(out, pack)
        if pack["chapters"]:
            target = out / ROUTE_FILE
            _check_inventory(out, pack["files"], ROUTE_FILE, ROUTE_DIGEST)
            if not target.exists() and cues is not None:
                # A previous Markdown-only install may be completed in place.
                with target.open("xb") as f:
                    f.write(cues)
            if target.is_file():
                print("Verified local cue groups:", len(decode(target.read_bytes())))
            else:
                print("Markdown only: no optional cue index; automatic selection uses built-in rules.")
        print(f"{name} v{pack['version']}: {len(pack['files'])} verified local files")
    return backup


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--upgrade", action="store_true", help="Back up and replace an unmodified v1.56.0 or v1.89.0 pack.")
    mode.add_argument("--rollback", metavar="BACKUP", type=Path, help="Restore a backup printed by --upgrade.")
    args = parser.parse_args()
    if (args.source is None) == (args.rollback is None):
        parser.error("Specify either a Skill parent directory or --rollback BACKUP.")
    try:
        if args.rollback:
            rollback(args.rollback)
        else:
            install(args.source, upgrade=args.upgrade)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f"Installation stopped: {exc}\n")
