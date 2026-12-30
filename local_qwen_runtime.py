"""Use one in-process llama-cpp-python backend for GitHub and Registry installs."""

import sys

if __package__:
    from . import local_qwen_python_runtime as _runtime
else:
    import local_qwen_python_runtime as _runtime

# Preserve a single manager, lock, timer, and exception type across import styles.
sys.modules[__name__] = _runtime
