import logging
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import wraps
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)


@dataclass
class AppError:
    message: str
    error_type: str
    details: str
    context: dict = field(default_factory=dict)
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class ErrorCollector:
    """Collect errors during batch work without stopping other operations."""

    def __init__(self):
        self.errors: list[AppError] = []

    def add(
        self,
        message: str,
        error: Exception,
        context: Optional[dict] = None,
    ):
        app_error = log_error(message, error, context)
        self.errors.append(app_error)
        return app_error

    def has_errors(self) -> bool:
        return bool(self.errors)

    def count(self) -> int:
        return len(self.errors)

    def summary(self) -> list[dict]:
        return [
            {
                "message": err.message,
                "error_type": err.error_type,
                "details": err.details,
                "context": err.context,
                "timestamp": err.timestamp,
            }
            for err in self.errors
        ]


def log_error(
    message: str,
    error: Exception,
    context: Optional[dict] = None,
) -> AppError:
    app_error = AppError(
        message=message,
        error_type=type(error).__name__,
        details=str(error),
        context=context or {},
    )

    context_text = f" | context={app_error.context}" if app_error.context else ""
    logger.error(
        "%s | type=%s | details=%s%s",
        message,
        app_error.error_type,
        app_error.details,
        context_text,
    )
    print(f"[ERROR] {message}: {app_error.error_type} - {app_error.details}{context_text}")

    return app_error


def safe_run(
    func: Callable,
    *args,
    default: Any = None,
    message: str = "Operation failed",
    context: Optional[dict] = None,
    collector: Optional[ErrorCollector] = None,
    **kwargs,
) -> Any:
    """Run a function and return default instead of raising on failure."""
    try:
        return func(*args, **kwargs)
    except Exception as error:
        if collector is not None:
            collector.add(message, error, context)
        else:
            log_error(message, error, context)
        return default


def safe_execute(
    default: Any = None,
    message: str = "Operation failed",
    context: Optional[dict] = None,
    use_collector: bool = False,
):
    """Decorator to safely run a function without breaking the app."""

    def decorator(func: Callable):
        @wraps(func)
        def wrapper(*args, **kwargs):
            collector = kwargs.pop("collector", None)
            try:
                return func(*args, **kwargs)
            except Exception as error:
                error_context = context or {}
                if collector is not None or use_collector:
                    active_collector = collector or ErrorCollector()
                    active_collector.add(message, error, error_context)
                    return default
                log_error(message, error, error_context)
                return default

        return wrapper

    return decorator


def format_traceback(error: Exception) -> str:
    return "".join(
        traceback.format_exception(type(error), error, error.__traceback__)
    )
