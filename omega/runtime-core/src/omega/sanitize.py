from __future__ import annotations
import re
from typing import Any

_SECRET_KEY = re.compile(r"(?i)(api[_-]?key|token|password|secret|private[_-]?key|authorization|credential)")
_SECRET_VALUE = re.compile(r"(?i)(Bearer\s+[A-Za-z0-9._~+/=-]+|sk-[A-Za-z0-9_-]{12,}|\d{5,}:[A-Za-z0-9_-]{20,})")


def sanitize(value: Any, *, key: str = "") -> Any:
    if _SECRET_KEY.search(str(key)):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {str(k): sanitize(v, key=str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize(v) for v in value]
    if isinstance(value, str):
        return _SECRET_VALUE.sub("[REDACTED]", value)
    return value


def sanitize_json(value: Any) -> Any:
    return sanitize(value)
