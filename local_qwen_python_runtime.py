from __future__ import annotations

import atexit
import gc
import importlib.util
import inspect
import re
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    from .local_gguf_memory import placement_options
    from .provider_transport import strip_inline_reasoning
except ImportError:
    from local_gguf_memory import placement_options
    from provider_transport import strip_inline_reasoning

try:
    from .local_gguf_catalog import (
        AUTO_MMPROJ,
        GGUFMetadataError,
        catalog_public_payload,
        gguf_parts,
        is_gguf_entrypoint,
        known_asset_status,
        legacy_qwen_model_directory,
        llm_model_directory,
        model_info_for_path,
        model_options,
        projector_options,
        resolve_gguf_path,
        resolve_projector_path,
    )
except ImportError:
    from local_gguf_catalog import (
        AUTO_MMPROJ,
        GGUFMetadataError,
        catalog_public_payload,
        gguf_parts,
        is_gguf_entrypoint,
        known_asset_status,
        legacy_qwen_model_directory,
        llm_model_directory,
        model_info_for_path,
        model_options,
        projector_options,
        resolve_gguf_path,
        resolve_projector_path,
    )


try:
    from .local_qwen4_support import (
        is_qwen4, validate_python_runtime, configure_chat, configure_qwen3_text,
        template_arguments, asset_identity, final_answer,
    )
except ImportError:
    from local_qwen4_support import (
        is_qwen4, validate_python_runtime, configure_chat, configure_qwen3_text,
        template_arguments, asset_identity, final_answer,
    )


LLAMA_CPP_PYTHON_WHEELS_URL = "https://github.com/JamePeng/llama-cpp-python/releases"
DEFAULT_MODEL_FILENAME = "Qwen3.8-27B-Q4_K_M.gguf"
UNCENSORED_MODEL_FILENAME = "qwen3.8-27b-uncensored-fp8-q4_k_m.gguf"
HERETIC_9B_MODEL_FILENAME = "Qwen3.8-9B-heretic-uncensored.i1-Q6_K.gguf"
DEFAULT_MMPROJ_FILENAME = "mmproj-F16.gguf"
DEFAULT_MODEL_SIZE = 17_106_775_008
DEFAULT_MODEL_SHA256 = "7e78da5d7e3ae28d178121f58646953305f3e5bd3cb46f4a75584e8b6c6fe169"
UNCENSORED_MODEL_SIZE = 16_810_714_976
UNCENSORED_MODEL_SHA256 = "66bb238d41de38b11dd406d932d8fb97433d529022cef60f2f422b9221cae743"
HERETIC_9B_MODEL_SIZE = 7_359_260_416
HERETIC_9B_MODEL_SHA256 = "dfedf8412ee4a7f1200916783d224ebedb87044784434b75f4068b4b5e25f780"
DEFAULT_MMPROJ_SIZE = 927_607_488
DEFAULT_MMPROJ_SHA256 = "cbb841a9ee0636b2ec172f5bb8df2ea8dfeb01e90fe7c6126581d662a0b4e43e"
KNOWN_MODEL_FILES = {
    DEFAULT_MODEL_FILENAME: (DEFAULT_MODEL_SIZE, DEFAULT_MODEL_SHA256),
    UNCENSORED_MODEL_FILENAME: (UNCENSORED_MODEL_SIZE, UNCENSORED_MODEL_SHA256),
    HERETIC_9B_MODEL_FILENAME: (HERETIC_9B_MODEL_SIZE, HERETIC_9B_MODEL_SHA256),
}
LLAMA_SEED_MODULUS = 0xFFFFFFFF

LOCAL_UNLOAD_AFTER_RUN = "执行后卸载（推荐）"
LOCAL_KEEP_WARM = "保持驻留"
LOCAL_IDLE_TTL = "空闲10分钟后卸载"
LOCAL_UNLOAD_POLICIES = [LOCAL_UNLOAD_AFTER_RUN, LOCAL_KEEP_WARM, LOCAL_IDLE_TTL]
LOCAL_IDLE_TTL_SECONDS = 600

LOCAL_RELEASE_COMFY_AUTO = "AUTO（显存不足时释放）"
LOCAL_KEEP_COMFY_MODELS = "不主动释放 ComfyUI 模型"
LOCAL_COMFY_MEMORY_POLICIES = [LOCAL_RELEASE_COMFY_AUTO, LOCAL_KEEP_COMFY_MODELS]

LOCAL_THINK_OFF = "关闭（推荐，速度优先）"
LOCAL_THINK_ON = "开启（质量优先）"
LOCAL_THINK_OPTIONS = [LOCAL_THINK_OFF, LOCAL_THINK_ON]
LOCAL_REASONING_OPTIONS = ["low", "medium", "xhigh"]


class LocalQwenRuntimeError(RuntimeError):
    pass


@dataclass(frozen=True)
class PythonRuntimeSpec:
    backend: str = "llama-cpp-python"
    version: str = "unknown"
    source: str = "ComfyUI Python environment"


def normalize_llama_seed(seed: int) -> int:
    return int(seed) % LLAMA_SEED_MODULUS


def _supports_keyword_argument(callback: Any, name: str) -> bool:
    """Return whether an inspectable callable accepts one keyword argument.

    Some third-party llama-cpp-python wheels expose an older or patched
    ``create_chat_completion`` signature.  Preserve the upstream option when
    it is supported, while avoiding a hard failure for strict signatures that
    omit it.  If the callable cannot be inspected, keep the upstream behavior.
    """
    try:
        parameters = inspect.signature(callback).parameters
    except (TypeError, ValueError):
        return True
    parameter = parameters.get(name)
    if parameter is not None:
        return parameter.kind is not inspect.Parameter.POSITIONAL_ONLY
    return any(
        item.kind is inspect.Parameter.VAR_KEYWORD
        for item in parameters.values()
    )


def _finalize_local_content(content: Any, *, think_mode: bool) -> str:
    if isinstance(content, list):
        content = "".join(
            str(part.get("text") or "")
            for part in content
            if isinstance(part, dict) and part.get("type") in (None, "text")
        )
    if not isinstance(content, str):
        return ""
    text = content.strip()
    if think_mode:
        return text
    return strip_inline_reasoning(text).strip()


def qwen_model_directory() -> Path:
    return legacy_qwen_model_directory()


def resolve_model_path(filename: str, *, label: str, required: bool = True) -> Path:
    raw = str(filename or "").strip()
    path = None
    if raw and "/" not in raw and "\\" not in raw and Path(raw).suffix.casefold() == ".gguf":
        legacy_candidate = (qwen_model_directory() / raw).resolve()
        if is_gguf_entrypoint(legacy_candidate):
            path = legacy_candidate
    try:
        if path is None:
            path = resolve_gguf_path(filename, label=label, required=required)
    except GGUFMetadataError as error:
        raise LocalQwenRuntimeError(str(error)) from error
    if required:
        info = model_info_for_path(path)
        if info is not None and info.is_projector:
            raise LocalQwenRuntimeError(f"Selected main model is an mmproj, not a language GGUF: {filename}")
    return path


def resolve_mmproj_path(selection: str, *, model_filename: str) -> Path:
    try:
        return resolve_projector_path(selection, model_identifier=model_filename)
    except GGUFMetadataError as error:
        raise LocalQwenRuntimeError(str(error)) from error


def list_gguf_models() -> list[str]:
    return model_options() or [DEFAULT_MODEL_FILENAME]


def list_mmproj_models() -> list[str]:
    values = projector_options()
    if len(values) == 1:
        values.append(DEFAULT_MMPROJ_FILENAME)
    return values


def load_python_runtime_spec() -> PythonRuntimeSpec:
    if importlib.util.find_spec("llama_cpp") is None:
        raise LocalQwenRuntimeError(
            "llama-cpp-python is not installed in the active ComfyUI Python environment. "
            f"Optional prebuilt wheels: {LLAMA_CPP_PYTHON_WHEELS_URL}."
        )
    try:
        import llama_cpp
    except (ImportError, OSError) as error:
        raise LocalQwenRuntimeError(
            "llama-cpp-python was found but could not load its native library. "
            f"{type(error).__name__}: {error}"
        ) from error
    return PythonRuntimeSpec(version=str(getattr(llama_cpp, "__version__", "unknown")))


def available_runtime_specs() -> tuple[list[PythonRuntimeSpec], list[str]]:
    try:
        return [load_python_runtime_spec()], []
    except LocalQwenRuntimeError as error:
        return [], [str(error)]


def select_runtime_spec() -> PythonRuntimeSpec:
    specs, warnings = available_runtime_specs()
    if specs:
        return specs[0]
    details = " ".join(warnings)
    raise LocalQwenRuntimeError(
        "No usable in-process local llama.cpp runtime was found. Install llama-cpp-python in the "
        "active ComfyUI Python environment and fully restart ComfyUI. "
        f"Optional prebuilt wheels: {LLAMA_CPP_PYTHON_WHEELS_URL}. {details}"
    )


def runtime_status(*, refresh: bool = False) -> dict[str, Any]:
    catalog = catalog_public_payload(refresh=refresh)
    model_status, mmproj_installed = known_asset_status(
        catalog, qwen_model_directory(), KNOWN_MODEL_FILES, DEFAULT_MMPROJ_FILENAME, DEFAULT_MMPROJ_SIZE
    )
    specs, warnings = available_runtime_specs()
    any_model_installed = any(model_status.values())
    result: dict[str, Any] = {
        "runtime_installed": bool(specs),
        "model_installed": bool(model_status.get(DEFAULT_MODEL_FILENAME)),
        "uncensored_model_installed": bool(model_status.get(UNCENSORED_MODEL_FILENAME)),
        "heretic_9b_model_installed": bool(model_status.get(HERETIC_9B_MODEL_FILENAME)),
        "available_verified_models": [
            filename for filename, installed in model_status.items() if installed
        ],
        "mmproj_installed": mmproj_installed,
        **catalog,
        "legacy_model_directory": str(qwen_model_directory()),
        "llama_cpp_python_wheels_url": LLAMA_CPP_PYTHON_WHEELS_URL,
        "runtime_distribution": "registry_in_process",
    }
    if specs:
        result.update(
            backend=specs[0].backend,
            runtime_source=specs[0].source,
            runtime_backends=[
                {
                    "backend": item.backend,
                    "source": item.source,
                    "version": item.version,
                }
                for item in specs
            ],
        )
    if warnings:
        result["runtime_warnings"] = warnings
    discovered_models = int(catalog.get("model_count") or 0)
    discovered_projectors = int(catalog.get("projector_count") or 0)
    result["text_ready"] = bool(result["runtime_installed"] and (discovered_models or any_model_installed))
    result["vision_ready"] = bool(
        result["text_ready"]
        and (
            (mmproj_installed and any_model_installed)
            or (
                discovered_projectors
                and any(item.get("vision_capable") for item in catalog.get("models", []))
            )
        )
    )
    return result


def _throw_if_interrupted() -> None:
    # Importing Comfy's device manager itself initializes CUDA. Only consult
    # an active host, never start one to poll for cancellation.
    check = getattr(sys.modules.get("comfy.model_management"), "throw_exception_if_processing_interrupted", None)
    if callable(check):
        check()


def _release_comfy_models_if_needed(policy: str) -> None:
    if policy != LOCAL_RELEASE_COMFY_AUTO:
        return
    model_management = sys.modules.get("comfy.model_management")
    if model_management is None:
        return
    try:
        free_memory = int(model_management.get_free_memory())
    except (ImportError, AttributeError, RuntimeError, TypeError, ValueError, MemoryError) as error:
        # A device OOM is not an unsupported probe. Avoid importing torch
        # here: the active host owns device initialization.
        if isinstance(error, MemoryError) or type(error).__name__ == "OutOfMemoryError":
            raise LocalQwenRuntimeError(
                "ComfyUI ran out of memory before GGUF inference. Free memory before retrying."
            ) from error
        return
    if free_memory < 22 * 1024**3:
        try:
            model_management.unload_all_models()
            model_management.soft_empty_cache()
        except (AttributeError, RuntimeError, TypeError, ValueError) as error:
            # Do not start a second large allocation after a known unload failure.
            raise LocalQwenRuntimeError(
                "ComfyUI could not release memory before GGUF inference. "
                "Check the video workflow and free memory before retrying."
            ) from error


class LlamaPythonRuntime:
    def __init__(
        self,
        *,
        model: Path,
        mmproj: Path | None,
        context_size: int,
        spec: PythonRuntimeSpec,
        think_mode: bool,
    ):
        self.model = model
        self.mmproj = mmproj
        self.context_size = int(context_size)
        self.spec = spec
        self.think_mode = bool(think_mode)
        self.llm: Any = None
        self.chat_handler: Any = None
        self._text_options: dict[str, Any] = {}
        self._stop_lock = threading.RLock()

    @property
    def is_running(self) -> bool:
        return self.llm is not None

    def _handler_class(self, architecture: str) -> tuple[type[Any], dict[str, Any]]:
        try:
            from llama_cpp import llama_chat_format
        except (ImportError, OSError) as error:
            raise LocalQwenRuntimeError("llama-cpp-python chat handlers could not be loaded.") from error
        normalized = architecture.casefold().replace("-", "").replace("_", "")
        candidates: list[tuple[str, dict[str, Any]]] = []
        if normalized == "qwen35":
            candidates.append(("Qwen35ChatHandler", {"enable_thinking": self.think_mode}))
        elif "qwen3" in normalized:
            candidates.append(("Qwen3VLChatHandler", {"force_reasoning": self.think_mode}))
        elif "qwen2" in normalized:
            candidates.append(("Qwen25VLChatHandler", {}))
        elif "gemma3" in normalized:
            candidates.append(("Gemma3ChatHandler", {}))
        elif "gemma4" in normalized:
            candidates.append(("Gemma4ChatHandler", {}))
        candidates.append(("MTMDChatHandler", {}))
        for name, options in candidates:
            handler = getattr(llama_chat_format, name, None)
            if handler is not None:
                return handler, options
        raise LocalQwenRuntimeError(
            "The installed llama-cpp-python build has no compatible multimodal chat handler. "
            "Install a newer matching wheel."
        )

    def start(self, timeout: float = 240.0) -> None:
        del timeout
        try:
            from llama_cpp import Llama
        except (ImportError, OSError) as error:
            raise LocalQwenRuntimeError(
                "llama-cpp-python could not be imported from the active ComfyUI Python environment."
            ) from error
        model_info = model_info_for_path(self.model)
        self._qwen4 = is_qwen4(model_info)
        if self._qwen4:
            from llama_cpp import __version__
            try:
                validate_python_runtime(Llama, __version__, model_info)
            except (TypeError, ValueError) as error:
                raise LocalQwenRuntimeError(str(error)) from error
        try:
            llama_parameters = inspect.signature(Llama).parameters
        except (TypeError, ValueError):
            llama_parameters = {}
        placement = placement_options(
            self.model, model_info, self.mmproj, self.context_size, llama_parameters,
        )
        handler = None
        if self.mmproj is not None and not self._qwen4:
            architecture = model_info.architecture if model_info else ""
            handler_class, handler_options = self._handler_class(architecture)
            try:
                handler = handler_class(
                    clip_model_path=str(self.mmproj),
                    verbose=False,
                    use_gpu=placement.get("n_gpu_layers") != 0,
                    image_min_tokens=1024,
                    image_max_tokens=1024,
                    **handler_options,
                )
            except (TypeError, ValueError, RuntimeError, OSError) as error:
                raise LocalQwenRuntimeError(
                    "llama-cpp-python could not initialize the selected model/mmproj pair. "
                    f"{type(error).__name__}: {error}"
                ) from error
        try:
            self.chat_handler = handler
            llama_options: dict[str, Any] = {
                "model_path": str(self.model),
                "chat_handler": handler,
                "n_gpu_layers": -1,
                "n_ctx": self.context_size,
                "verbose": False,
            }
            llama_options.update(placement)
            if "chat_template_kwargs" in llama_parameters:
                llama_options["chat_template_kwargs"] = {
                    "enable_thinking": self.think_mode,
                    "preserve_thinking": False,
                }
            if self._qwen4:
                if "load_mode" not in placement:
                    llama_options["use_mmap"] = True
                if self.mmproj is not None:
                    llama_options["mmproj_path"] = str(self.mmproj)
                    llama_options["chat_handler_kwargs"] = {
                        "verbose": False, "use_gpu": placement.get("n_gpu_layers") != 0,
                        "image_min_tokens": 1024, "image_max_tokens": 1024,
                    }
            self.llm = Llama(**llama_options)
            if self._qwen4:
                configure_chat(self.llm, self.think_mode)
                self.chat_handler = self.llm.chat_handler
            elif self.mmproj is None and not self.think_mode and "chat_template_kwargs" not in llama_parameters:
                self._text_options = configure_qwen3_text(self.llm)
        except (TypeError, ValueError, RuntimeError, OSError) as error:
            self.stop()
            raise LocalQwenRuntimeError(
                "llama-cpp-python failed to load the selected GGUF. "
                f"{type(error).__name__}: {error}"
            ) from error

    def stop(self) -> None:
        with self._stop_lock:
            llm = self.llm
            handler = self.chat_handler
            self.llm = None
            self.chat_handler = None
            try:
                if llm is not None:
                    llm.close()
            except (AttributeError, RuntimeError, OSError, ValueError):
                pass
            finally:
                # The vision stack may still own GPU buffers after a failed close.
                try:
                    exit_stack = getattr(handler, "_exit_stack", None)
                    if exit_stack is not None:
                        exit_stack.close()
                except (AttributeError, RuntimeError, OSError, ValueError):
                    pass
                finally:
                    gc.collect()

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        seed: int,
        max_tokens: int,
        temperature: float,
        think_mode: bool,
        reasoning_effort: str,
        response_format: dict[str, Any] | None = None,
    ) -> tuple[str, dict[str, Any]]:
        if self.llm is None:
            raise LocalQwenRuntimeError("llama-cpp-python model is not loaded.")
        if bool(think_mode) != self.think_mode and self.mmproj is not None:
            raise LocalQwenRuntimeError(
                "The active llama-cpp-python vision handler was loaded with a different thinking mode."
            )
        if getattr(self, "_qwen4", False):
            try:
                configure_chat(self.llm, think_mode, reasoning_effort)
            except (TypeError, ValueError) as error:
                raise LocalQwenRuntimeError(str(error)) from error
        options: dict[str, Any] = {
            "messages": messages,
            "seed": normalize_llama_seed(seed),
            "max_tokens": int(max_tokens),
            "temperature": 1.0 if think_mode else float(temperature),
            "stream": False,
            "top_p": 0.95 if think_mode else 0.8,
            "top_k": 20,
            "min_p": 0.0,
            "repeat_penalty": 1.0,
            "presence_penalty": 0.0 if think_mode else 1.5,
        }
        if not think_mode and self.mmproj is None:
            options.update(getattr(self, "_text_options", {}))
        if response_format is not None:
            options["response_format"] = response_format
        if not _supports_keyword_argument(self.llm.create_chat_completion, "presence_penalty"):
            options.pop("presence_penalty")
        try:
            result = self.llm.create_chat_completion(**options)
        except (TypeError, ValueError, RuntimeError, OSError) as error:
            raise LocalQwenRuntimeError(
                "llama-cpp-python inference failed. "
                f"{type(error).__name__}: {error}"
            ) from error
        try:
            content = result["choices"][0]["message"].get("content") or ""
        except (KeyError, IndexError, TypeError, AttributeError) as error:
            raise LocalQwenRuntimeError(
                "llama-cpp-python response is missing choices[0].message.content."
            ) from error
        content = _finalize_local_content(content, think_mode=think_mode)
        if getattr(self, "_qwen4", False):
            try:
                content = final_answer(content, think_mode=think_mode,
                    separated=result["choices"][0]["message"].get("reasoning_content") is not None)
            except ValueError as error:
                raise LocalQwenRuntimeError(str(error)) from error
        if not content:
            raise LocalQwenRuntimeError(
                "The local GGUF returned no final answer. Disable thinking or increase max output tokens."
            )
        return content, {**(result.get("usage") or {}), "finish_reason": result["choices"][0].get("finish_reason")}


class LocalQwenManager:
    def __init__(self):
        self._run_lock = threading.Lock()
        self._lifecycle_lock = threading.RLock()
        self._inference_lock = threading.Lock()
        self._runtime: LlamaPythonRuntime | None = None
        self._key: tuple[Any, ...] | None = None
        self._idle_timer: threading.Timer | None = None
        self._idle_epoch = 0

    def begin_run(
        self,
        *,
        model: Path,
        mmproj: Path | None,
        context_size: int,
        comfy_memory_policy: str,
        think_mode: bool = False,
    ) -> LlamaPythonRuntime:
        while not self._run_lock.acquire(timeout=0.25):
            _throw_if_interrupted()
        try:
            # The uncontended path may already be cancelled before model load.
            _throw_if_interrupted()
            return self.acquire(
                model=model,
                mmproj=mmproj,
                context_size=context_size,
                comfy_memory_policy=comfy_memory_policy,
                think_mode=think_mode,
            )
        except BaseException:
            try:
                # The one-shot idle callback may have lost the race for the
                # run lock before discovery failed or cancellation arrived.
                if self._idle_timer is not None:
                    self.release()
            finally:
                self._run_lock.release()
            raise

    def end_run(self, unload_policy: str, *, force: bool = False) -> None:
        try:
            if force:
                self.release()
            else:
                self.finish(unload_policy)
        finally:
            self._run_lock.release()

    def _cancel_timer(self) -> None:
        self._idle_epoch += 1
        timer = self._idle_timer
        self._idle_timer = None
        if timer is not None:
            timer.cancel()

    def acquire(
        self,
        *,
        model: Path,
        mmproj: Path | None,
        context_size: int,
        comfy_memory_policy: str,
        think_mode: bool = False,
    ) -> LlamaPythonRuntime:
        # Paths were resolved before waiting for the run lock.
        if not gguf_parts(model) or (mmproj is not None and not gguf_parts(mmproj)):
            raise LocalQwenRuntimeError("GGUF split is incomplete. Restore all parts and select the first file.")
        spec = select_runtime_spec()
        key = (
            asset_identity(model),
            asset_identity(mmproj) if mmproj else None,
            int(context_size),
            bool(think_mode),
            spec.version,
        )
        with self._lifecycle_lock:
            self._cancel_timer()
            if self._runtime is not None and self._key == key and self._runtime.is_running:
                # Reusing GGUF must still honor the current Comfy memory policy.
                try:
                    _release_comfy_models_if_needed(comfy_memory_policy)
                    _throw_if_interrupted()
                except BaseException:
                    self.release()
                    raise
                return self._runtime
            self.release()
            _release_comfy_models_if_needed(comfy_memory_policy)
            _throw_if_interrupted()
            runtime = LlamaPythonRuntime(
                model=model,
                mmproj=mmproj,
                context_size=context_size,
                spec=spec,
                think_mode=think_mode,
            )
            try:
                runtime.start()
                _throw_if_interrupted()
            except BaseException:
                runtime.stop()
                raise
            self._runtime = runtime
            self._key = key
            return runtime

    def complete(self, runtime: LlamaPythonRuntime, **kwargs: Any) -> tuple[str, dict[str, Any]]:
        with self._inference_lock:
            _throw_if_interrupted()
            if runtime is not self._runtime or not runtime.is_running:
                raise LocalQwenRuntimeError("Local GGUF runtime changed before the request could run.")
            result = runtime.chat(**kwargs)
            _throw_if_interrupted()
            return result

    def finish(self, unload_policy: str) -> None:
        if unload_policy == LOCAL_UNLOAD_AFTER_RUN:
            self.release()
            return
        if unload_policy == LOCAL_IDLE_TTL:
            with self._lifecycle_lock:
                self._cancel_timer()
                epoch = self._idle_epoch

                def release_if_still_idle() -> None:
                    if not self._run_lock.acquire(blocking=False):
                        return
                    try:
                        with self._lifecycle_lock:
                            if epoch != self._idle_epoch or self._idle_timer is not timer:
                                return
                            self._idle_timer = None
                            self._idle_epoch += 1
                            runtime = self._runtime
                            self._runtime = None
                            self._key = None
                            if runtime is not None:
                                runtime.stop()
                    finally:
                        self._run_lock.release()

                timer = threading.Timer(LOCAL_IDLE_TTL_SECONDS, release_if_still_idle)
                timer.daemon = True
                self._idle_timer = timer
                try:
                    timer.start()
                except (RuntimeError, OSError):
                    # No timer thread means no later chance to unload.
                    self.release()
            return
        if unload_policy != LOCAL_KEEP_WARM:
            raise LocalQwenRuntimeError(f"Unsupported local unload policy: {unload_policy}")

    def release(self) -> None:
        with self._lifecycle_lock:
            self._cancel_timer()
            runtime = self._runtime
            self._runtime = None
            self._key = None
            if runtime is not None:
                runtime.stop()


LOCAL_QWEN_MANAGER = LocalQwenManager()
atexit.register(LOCAL_QWEN_MANAGER.release)


__all__ = [
    "AUTO_MMPROJ",
    "DEFAULT_MMPROJ_FILENAME",
    "DEFAULT_MODEL_FILENAME",
    "HERETIC_9B_MODEL_FILENAME",
    "HERETIC_9B_MODEL_SHA256",
    "HERETIC_9B_MODEL_SIZE",
    "KNOWN_MODEL_FILES",
    "LLAMA_CPP_PYTHON_WHEELS_URL",
    "UNCENSORED_MODEL_FILENAME",
    "UNCENSORED_MODEL_SHA256",
    "UNCENSORED_MODEL_SIZE",
    "LOCAL_COMFY_MEMORY_POLICIES",
    "LOCAL_IDLE_TTL",
    "LOCAL_KEEP_COMFY_MODELS",
    "LOCAL_KEEP_WARM",
    "LOCAL_QWEN_MANAGER",
    "LOCAL_REASONING_OPTIONS",
    "LOCAL_RELEASE_COMFY_AUTO",
    "LOCAL_THINK_OFF",
    "LOCAL_THINK_ON",
    "LOCAL_THINK_OPTIONS",
    "LOCAL_UNLOAD_AFTER_RUN",
    "LOCAL_UNLOAD_POLICIES",
    "LocalQwenRuntimeError",
    "LlamaPythonRuntime",
    "PythonRuntimeSpec",
    "available_runtime_specs",
    "catalog_public_payload",
    "llm_model_directory",
    "list_gguf_models",
    "list_mmproj_models",
    "normalize_llama_seed",
    "qwen_model_directory",
    "resolve_mmproj_path",
    "resolve_model_path",
    "runtime_status",
    "select_runtime_spec",
]
