"""The safety gate: deny list, products, read-only, destructive, billable (DESIGN.md 7.7)."""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any, Dict, Mapping, Optional, Sequence

from ._config import ClientConfig
from ._errors import SafetyError
from ._operation import Operation

__all__ = ["call_risk", "denied_by", "gate", "glob_to_regex"]


@lru_cache(maxsize=512)
def glob_to_regex(pattern: str) -> re.Pattern[str]:
    """A glob (``*`` any run, ``?`` one character) as an anchored, case-insensitive regex."""
    body = "".join(
        ".*" if ch == "*" else "." if ch == "?" else re.escape(ch) for ch in pattern.lower()
    )
    return re.compile(f"^{body}$", re.IGNORECASE)


def denied_by(names: Sequence[str], patterns: Sequence[str]) -> Optional[str]:
    """The first pattern that matches any of ``names``, or ``None``."""
    for pattern in patterns:
        rx = glob_to_regex(pattern)
        if any(rx.match(n) for n in names if n):
            return pattern
    return None


def call_risk(op: Operation, args: Mapping[str, Any]) -> Dict[str, bool]:
    """The operation's flags plus those of a gated argument value used by this call."""
    destructive = op.destructive
    billable = op.billable
    gate_def = op.arg_gate
    if gate_def is not None:
        value = _arg(op, args, gate_def.arg)
        if value is not None and not isinstance(value, (dict, list)):
            v = str(value).strip().lower()
            if v in gate_def.destructive:
                destructive = True
            if v in gate_def.billable:
                billable = True
    return {"read_only": op.read_only, "destructive": destructive, "billable": billable}


def _arg(op: Operation, args: Mapping[str, Any], name: str) -> Any:
    if name in args:
        return args[name]
    param = op.params_by_name.get(name)
    if param is not None:
        for key in (param.name, param.py_name):
            if key in args:
                return args[key]
    return None


def _advice(option: str) -> str:
    return (
        f"Pass {option}=True to the client, or use client.with_options({option}=True) "
        "for this call."
    )


def gate(op: Operation, args: Mapping[str, Any], config: ClientConfig) -> Dict[str, bool]:
    """Raise :class:`SafetyError` when the configuration does not allow this call.

    Returns the call's risk when it is allowed.
    """
    risk = call_risk(op, args)

    def fail(reason: str, message: str) -> SafetyError:
        return SafetyError(
            message, operation_id=op.id, sdk_path=op.sdk_path, reason=reason, risk=risk
        )

    pattern = denied_by([op.id, op.sdk_path], config.deny_operations)
    if pattern is not None:
        raise fail(
            "denied",
            f'{op.id} is denied by deny_operations (matches "{pattern}") and was not sent.',
        )
    if op.product not in config.products:
        raise fail(
            "product_disabled",
            f'{op.id} belongs to product "{op.product}", which is not enabled on this client '
            f"(products={list(config.products)}); it was not sent.",
        )
    if config.read_only and not op.read_only:
        what = "has side effects despite being a GET" if op.method == "GET" else "is not read-only"
        raise fail(
            "read_only",
            f"{op.id} {what} and was not sent: the client is read_only. Create a client with "
            "read_only=False (and unset PARSPACK_READ_ONLY) to allow writes.",
        )
    gated = ""
    if op.arg_gate is not None:
        value = _arg(op, args, op.arg_gate.arg)
        gated = f" ({op.arg_gate.arg}={value!r})" if value is not None else ""
    if risk["destructive"] and not config.allow_destructive:
        raise fail(
            "destructive",
            f"{op.id}{gated if not op.destructive else ''} is destructive and was not sent. "
            + _advice("allow_destructive"),
        )
    if risk["billable"] and not config.allow_billing:
        raise fail(
            "billable",
            f"{op.id}{gated if not op.billable else ''} is billable (spends money) and was not "
            "sent. " + _advice("allow_billing"),
        )
    return risk
