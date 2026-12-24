"""Structured logging with automatic secret redaction."""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable

_KEY_PATTERNS = (
    re.compile(r"gsk_[A-Za-z0-9_-]{12,}"),
    re.compile(r"sk_[A-Za-z0-9_-]{12,}"),
    re.compile(r"AIza[A-Za-z0-9_-]{20,}"),
    re.compile(r"AQ\.[A-Za-z0-9_.-]{20,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9_.-]{16,}", re.IGNORECASE),
)


class SecretRedactionFilter(logging.Filter):
    """Scrub known secret values and API key patterns from log records."""

    def __init__(self, secrets: Iterable[str] = ()) -> None:
        super().__init__()
        self._secrets = tuple(sorted({s for s in secrets if s and len(s) >= 6}, key=len, reverse=True))

    def _redact(self, text: str) -> str:
        result = text
        for secret in self._secrets:
            if secret in result:
                result = result.replace(secret, "[REDACTED]")
        for pattern in _KEY_PATTERNS:
            result = pattern.sub("[REDACTED]", result)
        return result

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
        except Exception:
            return True
        scrubbed = self._redact(rendered)
        if scrubbed != rendered:
            record.msg = scrubbed
            record.args = ()
        return True


def configure_logging(level: str = "INFO", secrets: Iterable[str] = ()) -> logging.Logger:
    """Configure root logger for Conversely AI agent with secret redaction."""
    log_level = getattr(logging, level.upper(), logging.INFO)
    root = logging.getLogger()
    root.setLevel(log_level)

    if not any(isinstance(f, SecretRedactionFilter) for f in root.filters):
        root.addFilter(SecretRedactionFilter(secrets))

    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter(
                fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )
        handler.addFilter(SecretRedactionFilter(secrets))
        root.addHandler(handler)
    else:
        for handler in root.handlers:
            if not any(isinstance(f, SecretRedactionFilter) for f in handler.filters):
                handler.addFilter(SecretRedactionFilter(secrets))

    return logging.getLogger("conversely_agent")
