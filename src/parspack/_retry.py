"""Retry policy: which failures are repeated, and after how long (DESIGN.md section 7.3)."""

from __future__ import annotations

import email.utils
import random
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

import httpx

from ._operation import Operation

__all__ = ["RetryPolicy", "backoff_delay", "parse_retry_after"]


def parse_retry_after(value: Optional[str], now: Optional[float] = None) -> Optional[float]:
    """``Retry-After`` in seconds (delta-seconds or an HTTP date), or ``None``."""
    if not value:
        return None
    text = value.strip()
    try:
        seconds = float(text)
    except ValueError:
        pass
    else:
        return max(0.0, seconds) if seconds == seconds else None  # NaN guard
    try:
        when = email.utils.parsedate_to_datetime(text)
    except (TypeError, ValueError, IndexError):
        return None
    if when is None:  # pragma: no cover - older Pythons returned None instead of raising
        return None
    current = time.time() if now is None else now
    return max(0.0, when.timestamp() - current)


def backoff_delay(
    attempt: int, base: float, max_delay: float, rng: Callable[[], float] = random.random
) -> float:
    """A random delay in ``[c/2, c]`` with ``c = min(max_delay, base * 2**attempt)``."""
    # 2.0, not 2: int ** int is typed Any (a negative exponent yields a float).
    ceiling = min(max_delay, base * (2.0**attempt))
    return ceiling / 2 + rng() * (ceiling / 2)


# The columns of the table in DESIGN.md section 7.3.
SAFE = "safe"  # side-effect-free GET
IDEMPOTENT = "idempotent"  # PUT, DELETE (and POST/PATCH with idempotent=True)
UNSAFE = "unsafe"  # POST, PATCH, mutating GET
BILLABLE = "billable"


def retry_class(op: Operation, *, billable: bool, idempotent: bool) -> str:
    if billable or op.billable:
        return BILLABLE
    if op.method == "GET":
        return SAFE if op.read_only else UNSAFE
    if op.method in ("PUT", "DELETE"):
        return IDEMPOTENT
    return IDEMPOTENT if idempotent else UNSAFE


@dataclass
class RetryPolicy:
    """Decides whether a failed attempt is repeated and how long to wait first."""

    max_retries: int = 3
    base_delay: float = 0.5
    max_delay: float = 30.0
    rng: Callable[[], float] = field(default=random.random)

    def backoff(self, attempt: int) -> float:
        return backoff_delay(attempt, self.base_delay, self.max_delay, self.rng)

    def on_status(
        self,
        op: Operation,
        status: int,
        retry_after: Optional[float],
        attempt: int,
        *,
        billable: bool = False,
        idempotent: bool = False,
    ) -> Optional[float]:
        """Seconds to wait before the next attempt, or ``None`` to stop."""
        if attempt >= self.max_retries:
            return None
        cls = retry_class(op, billable=billable, idempotent=idempotent)
        if status in (429, 503):
            ok = cls in (SAFE, IDEMPOTENT)
        elif status in (502, 504):
            ok = cls == SAFE
        else:
            ok = False
        if not ok:
            return None
        if retry_after is not None:
            return retry_after if retry_after <= self.max_delay else None
        return self.backoff(attempt)

    def on_exception(
        self,
        op: Operation,
        exc: BaseException,
        attempt: int,
        *,
        billable: bool = False,
        idempotent: bool = False,
    ) -> Optional[float]:
        """Seconds to wait after a transport failure, or ``None`` to stop."""
        if attempt >= self.max_retries:
            return None
        if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout)):
            return self.backoff(attempt)  # nothing was sent: always safe to repeat
        if isinstance(exc, httpx.TransportError):
            cls = retry_class(op, billable=billable, idempotent=idempotent)
            return self.backoff(attempt) if cls == SAFE else None
        return None
