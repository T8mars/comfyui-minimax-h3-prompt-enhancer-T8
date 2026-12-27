"""Install only verified author markdown into the local ignored runtime directory.

Run from a full checkout: python tools/install_kling45_pack.py <parent-of-two-author-folders>
No downloads, execution of Skill scripts, credentials, or changes to a source Skill.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kling45_rules import INDEX, PACK, SOURCES, private_note, verified_file  # noqa: E402

from kling45_focus import INPUT_DIGEST, ROUTE_FILE, decode  # noqa: E402


def extract_pairs(folder):
    """Read pinned constants with ast.literal_eval; never import or run a Skill."""
    f = folder / "scripts" / "pick.py"
    if not f.is_file():
        return None
    if f.is_symlink() or f.parent.is_symlink() or not f.resolve().is_relative_to(folder.resolve()) or f.stat().st_size > 400000:
        raise ValueError("Use the original local Skill checkout.")
    b = f.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(b).hexdigest() != INPUT_DIGEST:
        raise ValueError("Wrong version of the optional author cue data.")
    names = "RELATIONS TRACE PULSE EXTEND TOUCH FLUX FIELD ISSUES CONTRAST FOCUS CLARIFY".split()
    values = {}
    for node in ast.parse(b).body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        name = getattr(node.targets[0], "id", "")
        if name in (*names, "CUES", "PAIRS"):
            values[name] = ast.literal_eval(node.value)
    pairs = [[name, n, a, c] for name in names for n, a, c in values[name]]
    for name in ("CUES", "PAIRS"):
        pairs.extend([name, n, a, c] for n, (a, c) in values[name].items())
    data = json.dumps(pairs, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    decode(data)
    return data


def publish_directory(prepared, target):
    # Windows indexers can momentarily hold a handle on a just-written file.
    # Retry only access/sharing failures, and never merge or replace a folder.
    for attempt in range(7):
        if target.exists() or target.is_symlink():
            raise FileExistsError("Private bundle appeared during installation.")
        try:
            prepared.rename(target)
            return
        except PermissionError as exc:
            if attempt == 6 or getattr(exc, "winerror", None) not in (5, 32, 33):
                raise
            time.sleep(.08 * 2**attempt)


def install(source, destination=PACK):
    source = Path(source).expanduser().resolve()
    destination = Path(destination)
    if destination.is_symlink() or destination.parent.is_symlink():
        raise ValueError("Choose a real private runtime directory.")
    bundles = [s for s in SOURCES if (source/s["name"]).is_dir()]
    if not bundles:
        raise ValueError("Point to the parent folder containing kling45-motion-director or direct-kling45-mv.")
    validated = {}
    cues = None
    for pack in bundles:
        name = pack["name"]
        validated[name] = {key: verified_file(source/name, pack, key) for key in pack["files"]}
        if pack["chapters"] and not all(private_note(i, source) for i in INDEX):
            raise ValueError("Missing chapter text")
        if pack["chapters"]:
            cues = extract_pairs(source/name)
        out = destination/name
        if out.exists() or out.is_symlink():
            # Never silently replace a user's installation, even when it is incomplete.
            for key in pack["files"]:
                verified_file(out, pack, key)
    destination.mkdir(exist_ok=True, parents=True)
    for pack in bundles:
        name = pack["name"]
        out = destination/name
        if not out.exists():
            temp = Path(tempfile.mkdtemp(dir=destination, prefix=".verified-"))
            try:
                for key, text in validated[name].items():
                    p = temp/key
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(text.encode("utf-8"))
                    verified_file(temp, pack, key)
                publish_directory(temp, out)
            finally:
                if temp.exists():
                    shutil.rmtree(temp)
        if pack["chapters"] and cues is not None:
            target = out / ROUTE_FILE
            if target.is_symlink():
                raise ValueError("Unexpected link in private runtime directory.")
            if not target.exists():
                with target.open("xb") as f:
                    f.write(cues)
            print("Verified local cue pairs:", len(decode(target.read_bytes())))
        for key in validated[name]:
            verified_file(out, pack, key)
        print(f"{name} v{pack['version']}: {len(pack['files'])} verified local files")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    install(parser.parse_args().source)
