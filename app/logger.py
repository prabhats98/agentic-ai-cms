import logging
import logging.handlers
import os
import time
from contextlib import contextmanager
from typing import Any, Dict, Optional, Callable, TypeVar, Coroutine, Union, Awaitable


def get_logger(name: str = "agentic_contract_system") -> logging.Logger:
    """
    Central logger factory used across the backend.

    NOTE: We keep handler setup minimal here because most environments
    (Gunicorn/Uvicorn/Cloud Run/etc.) provide their own handlers.
    """
    logger = logging.getLogger(name)
    if not logger.handlers:
        formatter = logging.Formatter(
            '[%(asctime)s] %(levelname)s %(name)s: %(message)s'
        )

        # Console / stdout
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)

        # Optional rotating file log for offline analysis (AI/scripts, etc.).
        # Enabled ONLY when APP_LOG_TO_FILE is truthy, so you can turn it on
        # for local/dev and leave it off in GCP.
        app_log_to_file = os.getenv("APP_LOG_TO_FILE", "").lower()
        if app_log_to_file in {"1", "true", "yes"}:
            try:
                log_dir = os.getenv("APP_LOG_DIR") or os.path.join(
                    os.path.dirname(os.path.dirname(__file__)), "logs"
                )
                os.makedirs(log_dir, exist_ok=True)
                log_path = os.path.join(log_dir, "app.log")

                file_handler = logging.handlers.RotatingFileHandler(
                    log_path,
                    maxBytes=10 * 1024 * 1024,  # 10 MB
                    backupCount=5,
                    encoding="utf-8",
                )
                file_handler.setFormatter(formatter)
                logger.addHandler(file_handler)
            except Exception:
                # Never break the app if file logging fails; console logging is enough
                pass
    logger.setLevel(logging.INFO)
    return logger


T = TypeVar("T")


def _build_timing_fields(
    flow: str,
    step: str,
    start_ns: int,
    end_ns: int,
    status: str,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    duration_ms = (end_ns - start_ns) / 1_000_000.0
    fields: Dict[str, Any] = {
        "event": "timing",
        "flow": flow,
        "step": step,
        "status": status,
        "duration_ms": round(duration_ms, 3),
    }
    if extra:
        # Avoid mutating caller-provided dict
        for k, v in extra.items():
            if k not in fields:
                fields[k] = v
    return fields


@contextmanager
def time_step(
    flow: str,
    step: str,
    *,
    logger: Optional[logging.Logger] = None,
    level: int = logging.INFO,
    extra: Optional[Dict[str, Any]] = None,
):
    """
    Lightweight context manager for timing a block of code.

    Usage:
        with time_step("contract_workflow", "document_ai", logger=logger, extra={"contract_id": cid}):
            run_document_ai(...)

    This logs a single structured line with duration_ms and tags.
    """
    log = logger or get_logger("timing")
    start_ns = time.perf_counter_ns()
    try:
        yield
        end_ns = time.perf_counter_ns()
        fields = _build_timing_fields(flow, step, start_ns, end_ns, "OK", extra)
        log.log(level, "STEP_TIMING %s", fields)
    except Exception:
        end_ns = time.perf_counter_ns()
        fields = _build_timing_fields(flow, step, start_ns, end_ns, "ERROR", extra)
        log.log(level, "STEP_TIMING %s", fields)
        raise


def time_step_decor(
    flow: str,
    step: Optional[str] = None,
    *,
    level: int = logging.INFO,
):
    """
    Decorator variant for timing functions / methods.

    Works with both sync and async callables.

    Usage:
        @time_step_decor(flow="contract_workflow", step="validator")
        def execute_validator(...):
            ...

    The logger used is derived from the function's module name.
    """

    def decorator(func: Callable[..., Union[T, Awaitable[T]]]) -> Callable[..., Union[T, Awaitable[T]]]:
        step_name = step or func.__name__
        func_logger = get_logger(func.__module__)

        if asyncio.iscoroutinefunction(func):  # type: ignore[name-defined]

            async def async_wrapper(*args: Any, **kwargs: Any) -> T:  # type: ignore[override]
                start_ns = time.perf_counter_ns()
                try:
                    result = await func(*args, **kwargs)  # type: ignore[misc]
                    end_ns = time.perf_counter_ns()
                    fields = _build_timing_fields(flow, step_name, start_ns, end_ns, "OK", None)
                    func_logger.log(level, "STEP_TIMING %s", fields)
                    return result
                except Exception:
                    end_ns = time.perf_counter_ns()
                    fields = _build_timing_fields(flow, step_name, start_ns, end_ns, "ERROR", None)
                    func_logger.log(level, "STEP_TIMING %s", fields)
                    raise

            return async_wrapper

        else:

            def sync_wrapper(*args: Any, **kwargs: Any) -> T:  # type: ignore[override]
                start_ns = time.perf_counter_ns()
                try:
                    result = func(*args, **kwargs)
                    end_ns = time.perf_counter_ns()
                    fields = _build_timing_fields(flow, step_name, start_ns, end_ns, "OK", None)
                    func_logger.log(level, "STEP_TIMING %s", fields)
                    return result
                except Exception:
                    end_ns = time.perf_counter_ns()
                    fields = _build_timing_fields(flow, step_name, start_ns, end_ns, "ERROR", None)
                    func_logger.log(level, "STEP_TIMING %s", fields)
                    raise

            return sync_wrapper

    return decorator
