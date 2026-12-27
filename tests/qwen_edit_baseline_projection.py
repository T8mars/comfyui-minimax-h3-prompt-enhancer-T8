"""Allow only reviewed Qwen Image routing and native canvas control changes."""


def allow_qwen_image_edit_mode_fix(source):
    if isinstance(source, bytes):
        source = source.decode("utf-8")
    source = source.replace("\r\n", "\n")
    replacements = (
        ("def _validate_mode(prompt: str, input_mode: str,",
         "def _validate_mode(prompt: str, input_mode: str | None,"),
        ("    if input_mode not in INPUT_MODES:",
         "    # ComfyUI also validates linked COMBO values as None. Defer only\n"
         "    # mode-specific checks; execute() validates the resolved string and media.\n"
         "    if input_mode is not None and input_mode not in INPUT_MODES:"),
        ('"Classic is workflow-compatible; the optional T8 edit rules change only requested content. "',
         '"Image edit prioritizes the requested changes and preserves the rest of the reference. "'),
        ('tooltip="默认经典兼容，旧工作流不变。编辑专用只改指定部分，多图说明来源，中文需求默认中文；仅图像编辑生效。"',
         'tooltip="图像编辑自动采用编辑专用规则，只改指定部分并保留其他内容。本字段保留旧工作流值，不再作为编辑任务的第二开关；文生图规则不变。"'),
        ('min=256, max=MAX_OUTPUT_TOKENS, step=1024, optional=True, advanced=True)',
         'min=256, max=MAX_OUTPUT_TOKENS, step=1, optional=True, advanced=True)'),
        ('max=MAX_PROMPT_CHARS,\n                    step=100,',
         'max=MAX_PROMPT_CHARS,\n                    step=1,'),
        ("if input_mode == INPUT_MODE_EDIT and rewrite_profile == edit.EDIT_PROFILE:",
         "if input_mode == INPUT_MODE_EDIT:"),
        ('rewrite_profile=edit.LEGACY_PROFILE, **kwargs):\n        if rewrite_profile not in',
         'rewrite_profile=edit.LEGACY_PROFILE, recovery_action=RECOVERY_ACTION_NORMAL, **kwargs):\n'
         '        if recovery_action == RECOVERY_ACTION_RESTORE:\n'
         '            # Recovery reads a prior four-string checkpoint, not current inputs.\n'
         '            return True\n'
         '        if rewrite_profile not in'),
        ('    @classmethod\n    @strata_execution\n    def execute(',
         '    @classmethod\n    def fingerprint_inputs(cls, recovery_action=RECOVERY_ACTION_NORMAL, **kwargs):\n'
         '        # A second restore may refer to a newer checkpoint with identical widgets.\n'
         '        return float("NaN") if recovery_action == RECOVERY_ACTION_RESTORE else False\n\n'
         '    @classmethod\n    @strata_execution\n    def execute('),
        ("        edit_mode = input_mode == INPUT_MODE_EDIT and rewrite_profile == edit.EDIT_PROFILE",
         "        # Image edit is an explicit user task, including in historical Classic workflows.\n"
         "        # Keep rewrite_profile as a saved compatibility field, not a second task switch.\n"
         "        edit_mode = input_mode == INPUT_MODE_EDIT"),
    )
    for before, after in replacements:
        if source.count(before) != 1:
            raise AssertionError(f"Historical Qwen edit clause changed: {before}")
        source = source.replace(before, after, 1)
    return source.encode("utf-8")
