"""The operation catalog types: what the registry knows about each API operation."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
from typing import Any, Dict, Mapping, Optional, Tuple

__all__ = ["ArgGate", "Mirror", "Operation", "Pagination", "Param", "ResponseShape"]


@dataclass(frozen=True)
class Param:
    """One request parameter of an operation."""

    name: str
    """The catalog argument name (``adminPassword``)."""
    py_name: str
    """The Python keyword (``admin_password``)."""
    wire: str
    """The name on the wire: path placeholder, query key, header or JSON body key."""
    location: str
    """``path``, ``query``, ``header`` or ``body``."""
    required: bool


@dataclass(frozen=True)
class Mirror:
    """A JSON body key that repeats a path parameter and is filled from it."""

    body: str
    path: str
    type: Optional[str] = None


@dataclass(frozen=True)
class ArgGate:
    """An argument whose value makes a call destructive or billable."""

    arg: str
    destructive: Tuple[str, ...] = ()
    billable: Tuple[str, ...] = ()


@dataclass(frozen=True)
class Pagination:
    """The page and page-size query arguments of a declared paginated list."""

    page: str
    per_page: Optional[str] = None


@dataclass(frozen=True)
class ResponseShape:
    """Where the payload of a successful response is (DESIGN.md section 4.4)."""

    kind: str
    """``list``, ``object``, ``status``, ``none`` or ``unknown``."""
    path: Tuple[str, ...] = ()
    """Keys to follow from the decoded body to the payload."""


@dataclass(frozen=True)
class Operation:
    """One API operation of the merged spec."""

    id: str
    sdk_path: str
    product: str
    tag: str
    method: str
    path: str
    server: str
    summary: str
    params: Tuple[Param, ...]
    mirrors: Tuple[Mirror, ...]
    read_only: bool
    destructive: bool
    billable: bool
    arg_gate: Optional[ArgGate]
    deprecated: bool
    pagination: Optional[Pagination]
    shape: ResponseShape
    accepts_api_key: Optional[str]
    model: Optional[str] = field(default=None, compare=False)
    """``"<module under parspack.types>:<Class>"`` of the payload model, when there is one."""

    @cached_property
    def params_by_name(self) -> Dict[str, Param]:
        """Parameters by Python name and by catalog name."""
        out: Dict[str, Param] = {}
        for p in self.params:
            out[p.name] = p
            out[p.py_name] = p
        return out

    @property
    def is_list(self) -> bool:
        return self.shape.kind == "list"

    def normalize_args(self, args: Mapping[str, Any]) -> Dict[str, Any]:
        """Arguments keyed by catalog name; ``None`` values dropped; undeclared keys kept."""
        out: Dict[str, Any] = {}
        lookup = self.params_by_name
        for key, value in args.items():
            if value is None:
                continue
            param = lookup.get(key)
            out[param.name if param is not None else key] = value
        return out
