"""Reconstruct pre-1.47.2 UI for historical byte comparisons only.

Each reviewed region must still match the shipped H3 GGUF fix, including
whitespace. The remaining bytes (notably widget order and serialization)
come from the live file. The pinned source is already fetched by both CI jobs.
"""
import hashlib
import subprocess


_H3 = "web/js/minimax_h3_prompt_enhancer.js"
_BASE = "25cc889b8d5d9edb9366995a6f0e5d09ceabae1f"
# Start (inclusive), end (exclusive), SHA-256 of the reviewed LF bytes.
_REGIONS = (
    (b'function setWidgetVisible(', b'function resizeNode(',
     "0a6a0990ba48f6f53e974eb2c1762b2fca5b0fbeaab724e90cc8cd5bb755785d"),
    (b'    node.t8UpdateMvPreset = update;', b'function addReferenceTemplateBehavior(',
     "8628e353824657b1581aeef05f61c9b31ab1601a675d3adc368f06d7bda5ff59"),
    (b'function addApiModeBehavior(', b'function addApiKeyWidget(',
     "846bc5f98d62824c564f5660d1865e6162e0324262ba9b2a599ab12714913083"),
    (b'            if (promptModeWidget && referenceTemplateWidget)', b'            if (creativePresetWidget && promptWidget)',
     "e2c782f0f2516dc5f8a97807779db47f9c8fa6ddb7df8e11117c7ed313c2ab8e"),
    (b'            addCaseTemplateUI(this,', b'            if (apiKeyWidget)',
     "cddd3819d1ac0b4206e2826fdf72521d842a9cbaffd78a79d6ee29511f053b0d"),
    (b'            addCompletionRecoveryButton(this,', b'            let queuing = false;',
     "62d4f51b5b6a3a48a82828fce9924da25cb5fb8db591dcefd093de44a01c14ab"),
)


def project_inline_gguf(current, git_root):
    previous = subprocess.check_output(["git", "show", f"{_BASE}:{_H3}"], cwd=git_root)
    previous = previous.replace(b"\r\n", b"\n")
    for start, end, expected in _REGIONS:
        if current.count(start) != 1 or current.count(end) != 1:
            raise AssertionError(f"Missing or ambiguous H3 UI boundary: {start!r}")
        left, right = current.index(start), current.index(end)
        if hashlib.sha256(current[left:right]).hexdigest() != expected:
            raise AssertionError(f"Unreviewed H3 UI change: {start!r}")
        prior = previous[previous.index(start):previous.index(end)]
        current = current[:left] + prior + current[right:]
    return current


def historical_bytes(root, git_root, path):
    data = (root / path).read_bytes().replace(b"\r\n", b"\n")
    return project_inline_gguf(data, git_root) if path == _H3 else data
