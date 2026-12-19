"""Reconstruct pre-1.47.2 UI for historical byte comparisons only.

Pin only the approved GGUF layout, provider/Relay callbacks and recovery
ownership hooks and H3 text preview, including whitespace. Keep all other bytes, particularly
the 38-field widget order, from the live file. The pinned source is already fetched by both CI jobs.
"""
import hashlib
import subprocess


_H3 = "web/js/minimax_h3_prompt_enhancer.js"
_BASE = "25cc889b8d5d9edb9366995a6f0e5d09ceabae1f"
# Start (inclusive), end (exclusive), SHA-256 of the reviewed LF bytes.
_REGIONS = (
    (b'    bindOpenAIProviderPersistence,', b'    expandNamedWidgetValues,',
     "9bf0ca18ce9a381db131cd5aefa1c793d1663c337d5825534070aa8d201abbe5"),
    (b'import { addCompletionRecoveryButton }', b'import { addDirectionalSkillUI,',
     "28654992a40a7f31d47e9441730553e270400757508000dbf1005a8efd71b218"),
    (b'const NODE_ID =', b'const SIGN_UP_URL =',
     "aae00a0afe6f4095826cb1aab0021fbfbab4f72d1abb6123d99666343f8236e4"),
    (b'function setWidgetVisible(', b'function resizeNode(',
     "f59bdd535cb6dd5cd70b86bc1bf7c93161d7c8da9bb15856bc268a4f8cd26959"),
    (b'    node.t8UpdateMvPreset = update;', b'function addReferenceTemplateBehavior(',
     "fd351b68c053e34ef5cfc3315064a24f5facb00e9159c6971bb243e38347fb20"),
    (b'function addApiModeBehavior(', b'function addApiKeyWidget(',
     "3a61915214b78e47c1325385c9967a29024c249410e77a59e4b1f0cb8cbeb950"),
    (b'    input.type = "password";', b'    node.t8UpdateApiKeyPlaceholder = updatePlaceholder;',
     "c58c49b124213c6ca4131f751d9ff20450214da1766d1aa90cf7653e9b5f673f"),
    (b'export function configureRelayWidgets(', b'    async beforeRegisterNodeDef(nodeType, nodeData) {',
     "fb87cb861857e0dd0ebba3afbbea508b1bdd7a7b50b61eb7ac24dd3cb582e720"),
    (b'            if (promptModeWidget && referenceTemplateWidget)', b'            if (creativePresetWidget && promptWidget)',
     "e2c782f0f2516dc5f8a97807779db47f9c8fa6ddb7df8e11117c7ed313c2ab8e"),
    (b'            addCaseTemplateUI(this,', b'            if (apiKeyWidget)',
     "cddd3819d1ac0b4206e2826fdf72521d842a9cbaffd78a79d6ee29511f053b0d"),
    (b'            diagnosticsWidget.serializeValue = () => undefined;', b'            let queuing = false;',
     "95074cc3d962dff04c8da94c16aabc0d670a0befd34d4d4557a4a4d00dd811e0"),
    (b'            let queuing = false;', b'            const signUpWidget =',
     "fb1a0d50365c8baef562418439e4e38439735fb434c4d67c96aa87e639b212a3"),
    (b'            this.t8UpdateApiMode?.();\n            resizeNode(this);', b'        nodeType.prototype.onConfigure = function () {',
     "654c5be5f7aa4d849e9bc6e4d1bb5ad3334e1d1984c2233266e54f0f9a952d08"),
    (b'            const hadLegacyUploadUrl =', b'                && [16, 17, 19, 21].includes(serialized.widgets_values.length))',
     "a827c81cfb03b06eedd4fd1ef37e8ce745b412d88ee54ccb2116cb032d860214"),
    (b'            // Missing-model detection runs', b'                this.t8RestoreCaseTemplate?.(',
     "7ed37bc0ee903d7bcb42072984c69dc31a92ef8e9580729f544a0904bdbde276"),
    (b'            originalOnSerialize?.apply(this, arguments);', b'            serialized.widgets_values = serializeNamedWidgetValues(',
     "488c6aca56f69b75285f5a4dc8e6d3373b1d6106dc3528c2ba2a625b35ee3df0"),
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
