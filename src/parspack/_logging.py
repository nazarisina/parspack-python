"""The ``parspack`` logger and redaction of credentials and secret-looking fields."""

from __future__ import annotations

import logging
import re
from typing import Any, Iterable

__all__ = ["REDACTED", "logger", "redact", "redact_body", "redact_deep"]

logger = logging.getLogger("parspack")
logger.addHandler(logging.NullHandler())

REDACTED = "[REDACTED]"

#: Keys whose values are credentials in logged request bodies.
SECRET_KEY = re.compile(r"pass(word|wd|phrase)?$|secret|token|private_?key|api_?key", re.IGNORECASE)


def redact(text: str, secrets: Iterable[str]) -> str:
    """Replace every secret of 4 or more characters in ``text`` by ``[REDACTED]``."""
    for secret in sorted({s for s in secrets if s and len(s) >= 4}, key=len, reverse=True):
        text = text.replace(secret, REDACTED)
    return text


def redact_body(value: Any) -> Any:
    """A copy of a JSON value whose secret-looking scalar fields are ``[REDACTED]``."""
    if isinstance(value, list):
        return [redact_body(v) for v in value]
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            secret = (
                isinstance(k, str)
                and SECRET_KEY.search(k) is not None
                and v is not None
                and v != ""
                and not isinstance(v, (dict, list))
            )
            out[k] = REDACTED if secret else redact_body(v)
        return out
    return value


def redact_deep(value: Any, secrets: Iterable[str]) -> Any:
    """A copy of a decoded body with every credential removed from keys and strings."""
    secrets = [s for s in secrets if s and len(s) >= 4]
    if not secrets:
        return value
    return _redact_deep(value, secrets)


def _redact_deep(value: Any, secrets: list[str]) -> Any:
    if isinstance(value, str):
        return redact(value, secrets)
    if isinstance(value, list):
        return [_redact_deep(v, secrets) for v in value]
    if isinstance(value, dict):
        return {
            (redact(k, secrets) if isinstance(k, str) else k): _redact_deep(v, secrets)
            for k, v in value.items()
        }
    return value
