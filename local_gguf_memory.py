"""Conservative single-GPU placement for the in-process llama.cpp backends."""
from __future__ import annotations

import inspect
import logging
import os
import sys
from pathlib import Path
from typing import Any

if __package__:
    from .local_gguf_catalog import GGUFModelInfo, gguf_parts
else:
    from local_gguf_catalog import GGUFModelInfo, gguf_parts


_MIB = 1024**2
# CUDA workspaces, vision prefill, recurrent state and desktop headroom.
# These are in addition to the projector weights and the requested KV cache.
_RESERVE = 3328 * _MIB
_LOG = logging.getLogger(__name__)


def _free_vram() -> int | None:
    # Query the active CUDA allocator after Comfy's optional unload. Do not
    # start CUDA on a CPU host, or count PyTorch's reserved cache as reusable
    # by a different allocator. llama.cpp's default main_gpu is device 0.
    cuda = getattr(sys.modules.get("torch"), "cuda", None)
    try:
        if cuda is not None and cuda.is_initialized():
            free, total = cuda.mem_get_info(0)
            if not (0 <= free <= total and total > 0):
                return None
            # On WDDM the CUDA process budget can exceed the dedicated
            # memory left by other applications. NVML is optional in torch.
            used = getattr(cuda, "device_memory_used", None)
            if callable(used):
                try:
                    free = min(free, max(0, total - used(0)))
                except Exception as exc:
                    if isinstance(exc, MemoryError) or type(exc).__name__ == "OutOfMemoryError":
                        raise
                    _LOG.debug("Driver memory counters unavailable: %s", exc)
            return int(free)
    except (AttributeError, OSError, RuntimeError, ValueError, TypeError) as exc:
        if type(exc).__name__ == "OutOfMemoryError":
            raise
        _LOG.debug("CUDA free memory unavailable: %s", exc)
    return None


def _size(path: Path) -> int:
    return sum(part.stat().st_size for part in gguf_parts(path))


def _mmap_options(parameters: Any, *, qwen4: bool) -> dict[str, Any]:
    # 0.4.12 rejects use_mmap even with **kwargs. If a wheel advertises
    # load_mode but not its enum, leave its default rather than guessing.
    if "load_mode" in parameters:
        modes = getattr(sys.modules.get("llama_cpp"), "llama_load_mode", None)
        mmap = getattr(modes, "LLAMA_LOAD_MODE_MMAP", None)
        return {"load_mode": mmap} if mmap is not None else {}
    legacy_kwargs = qwen4 and hasattr(parameters, "values") and any(
        getattr(param, "kind", None) is inspect.Parameter.VAR_KEYWORD for param in parameters.values()
    )
    return {"use_mmap": True} if "use_mmap" in parameters or legacy_kwargs else {}


def _allowed_cpu_count() -> int | None:
    """Read this process' affinity, without changing it or requiring psutil."""
    if hasattr(os, "sched_getaffinity"):
        try:
            return len(os.sched_getaffinity(0))
        except (OSError, NotImplementedError):
            return None
    try:
        import psutil
    except (ImportError, OSError):
        return None
    try:
        return len(psutil.Process().cpu_affinity())
    except (AttributeError, NotImplementedError, OSError, psutil.Error):
        return None


def _thread_options(parameters: Any) -> dict[str, int]:
    # Some wheels size their thread pools from the whole machine even when
    # the launcher pins Comfy to a subset. Leave native defaults alone otherwise.
    if "n_threads" not in parameters and "n_threads_batch" not in parameters:
        return {}
    total = os.cpu_count()
    allowed = _allowed_cpu_count()
    if not total or not allowed or not 0 < allowed < total:
        return {}
    bounded = {"n_threads": max(1, allowed // 2), "n_threads_batch": allowed}
    return {name: value for name, value in bounded.items() if name in parameters}


def placement_options(
    model: Path, info: GGUFModelInfo | None, mmproj: Path | None, context: int,
    parameters: Any,
) -> dict[str, Any]:
    """Keep Qwen4 mmap independent of whether GPU offloading is needed."""
    blocks = getattr(info, "block_count", 0)
    qwen4 = getattr(info, "architecture", "") == "qwen4exp"
    defaults = _thread_options(parameters)
    if qwen4:
        defaults.update(_mmap_options(parameters, qwen4=True))
    if not blocks or info.architecture not in ("qwen35", "qwen4exp"):
        return defaults
    # The shallow Qwen3.5/3.8 9B variants fit the original path on 16 GiB.
    # Do not pessimize them based on transient desktop memory pressure.
    if info.architecture == "qwen35" and blocks <= 40:
        return defaults
    free = _free_vram()
    if free is None:
        return defaults
    try:
        weights = _size(model)
        vision = _size(mmproj) if mmproj else 0
    except OSError:
        return defaults  # Preserve the loader's missing-file diagnostic.
    cache = info.kv_bytes_per_token * context
    budget = max(0, free - _RESERVE - vision - cache)
    if weights <= budget:
        return defaults

    # Use the entire file (all shards), including embeddings, as an upper
    # estimate instead of treating an MoE's *active* parameters as its size.
    layers = blocks * budget // weights
    options = {"n_gpu_layers": layers}
    if (info.architecture == "qwen4exp" and "n_cpu_moe" in parameters
            and budget >= 5120 * _MIB):
        # The two tested 35B Q4s need room for shared tensors in addition to
        # routed experts. Below a 5 GiB weights budget split whole layers.
        # The first N blocks' routed expert weights stay on the host.
        options.update(n_gpu_layers=blocks + 1, n_cpu_moe=blocks - layers)
    options.update(defaults)
    if not qwen4:
        options.update(_mmap_options(parameters, qwen4=False))

    _LOG.info(
        "[T8 GGUF] %s CUDA0 free=%d MiB, weights=%d MiB, mmproj=%d MiB, "
        "ctx=%d KV estimate=%d MiB, n_gpu_layers=%d, n_cpu_moe=%d",
        info.architecture, free // _MIB, weights // _MIB, vision // _MIB,
        context, cache // _MIB, options["n_gpu_layers"], options.get("n_cpu_moe", 0),
    )
    return options
