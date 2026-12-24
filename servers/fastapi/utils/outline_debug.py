"""Opt-in diagnostics for Standard-mode outline generation.

Set ``PRESENTON_OUTLINE_DEBUG=1`` to log provider routing, request parameter
names, finish reason, response lengths and parse/validation outcomes. Raw
prompt and model response text is logged only when the separate
``PRESENTON_OUTLINE_DEBUG_RAW=1`` switch is enabled and is always truncated and
redacted. API keys, Authorization headers and cookies are never logged.
"""

import logging
import os
import re
from typing import Any

from utils.safe_logging import safe_log

_TRUTHY_VALUES = {"1", "true", "yes", "on"}
_SECRET_PATTERNS = (
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+"),
    re.compile(
        r"(?i)((?:api[_-]?key|authorization|cookie|token|secret)[\"'\s:=]+)[^\s\"',}]+"
    ),
    re.compile(r"\bsk-[A-Za-z0-9_-]{6,}\b"),
)


def _flag_enabled(name: str) -> bool:
    return (os.getenv(name) or "").strip().lower() in _TRUTHY_VALUES


def is_outline_debug_enabled() -> bool:
    return _flag_enabled("PRESENTON_OUTLINE_DEBUG")


def is_outline_raw_debug_enabled() -> bool:
    return is_outline_debug_enabled() and _flag_enabled("PRESENTON_OUTLINE_DEBUG_RAW")


def redact_outline_debug_text(text: Any, *, max_chars: int = 2000) -> str:
    value = str(text or "")
    for pattern in _SECRET_PATTERNS:
        if pattern.groups:
            value = pattern.sub(lambda match: f"{match.group(1)}[redacted]", value)
        else:
            value = pattern.sub("[redacted]", value)
    if len(value) > max_chars:
        value = f"{value[:max_chars]}... [truncated {len(value) - max_chars} chars]"
    return value


def log_outline_debug(logger: logging.Logger, event: str, **fields: Any) -> None:
    if not is_outline_debug_enabled():
        return
    parts = [f"event={event}"]
    for key, value in fields.items():
        if value is None:
            continue
        parts.append(f"{key}={value!r}")
    safe_log(logger, logging.INFO, "OUTLINE_DEBUG %s", " ".join(parts))


def log_outline_raw(
    logger: logging.Logger,
    label: str,
    text: Any,
    *,
    max_chars: int = 4000,
) -> None:
    if not is_outline_raw_debug_enabled():
        return
    safe_log(
        logger,
        logging.INFO,
        "OUTLINE_DEBUG_RAW %s=%s",
        label,
        redact_outline_debug_text(text, max_chars=max_chars),
    )