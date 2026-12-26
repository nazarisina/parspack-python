"""Step 3: the response shape of every operation (DESIGN.md section 4.4)."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from .ir import OpIR
from .load import GeneratorError

GRAMMAR: List[Tuple[re.Pattern[str], str, Optional[int]]] = [
    (re.compile(r"^a list under `(.+?)`( \(paginated\))?$"), "list", 1),
    (re.compile(r"^a JSON array$"), "list", None),
    (re.compile(r"^an object under `data` \("), "object", -1),
    (re.compile(r"^`(\w+)` \("), "object", 1),
    (re.compile(r"^an object \("), "object", None),
    (re.compile(r"^a status message$"), "status", None),
    (re.compile(r"^no content$"), "none", None),
]


def parse_returns(returns: Optional[str]) -> Tuple[str, Tuple[str, ...]]:
    """``(kind, path)`` from the catalog's ``returns`` phrase."""
    if returns is None:
        return "unknown", ()
    for rx, kind, group in GRAMMAR:
        m = rx.match(returns)
        if m is None:
            continue
        if group == -1:
            return kind, ("data",)
        if group is None:
            return kind, ()
        return kind, tuple(m.group(group).split("."))
    raise GeneratorError(
        f"unknown `returns` form: {returns!r} (a new grammar form needs a decision)"
    )


def apply_shapes(ops: List[OpIR], overrides: Dict[str, Any]) -> None:
    by_id = {o.id: o for o in ops}
    for op in ops:
        op.shape_kind, op.shape_path = parse_returns(op.cat.get("returns"))
    responses = overrides.get("responses", {})
    stale = sorted(k for k in responses if k not in by_id)
    if stale:
        raise GeneratorError(
            f"overrides.toml [responses]: unknown operation(s): {', '.join(stale)}"
        )
    for name in sorted(responses):
        spec = responses[name]
        op = by_id[name]
        if "like" in spec:
            other = by_id.get(spec["like"])
            if other is None:
                raise GeneratorError(
                    f"overrides.toml [responses] {name}: unknown like={spec['like']}"
                )
            op.shape_kind, op.shape_path = other.shape_kind, other.shape_path
            op.success_schema = other.success_schema
            op.success_example = other.success_example
            op.success_media = other.success_media
            op.success_status = other.success_status
        else:
            kind = spec.get("kind")
            if kind not in ("list", "object", "status", "none", "unknown"):
                raise GeneratorError(f"overrides.toml [responses] {name}: bad kind {kind!r}")
            op.shape_kind = kind
            path = spec.get("path", "")
            op.shape_path = tuple(path.split(".")) if path else ()


def merge_one_of(schema: Any) -> Any:
    """Replace ``oneOf`` by the merge of its variants (recursively at this level)."""
    from .models import merge_schemas

    if isinstance(schema, dict) and isinstance(schema.get("oneOf"), list):
        merged: Any = None
        for variant in schema["oneOf"]:
            merged = variant if merged is None else merge_schemas(merged, variant)
        rest = {k: v for k, v in schema.items() if k != "oneOf"}
        if isinstance(merged, dict):
            rest = {**rest, **merged}
        return rest
    return schema


def payload_schema(op: OpIR) -> Optional[Dict[str, Any]]:
    """The success schema navigated along the shape path (``items`` for lists)."""
    if op.shape_kind not in ("list", "object"):
        return None
    node: Any = merge_one_of(op.success_schema)
    for key in op.shape_path:
        if not isinstance(node, dict):
            return None
        props = node.get("properties")
        if not isinstance(props, dict) or key not in props:
            return None
        node = merge_one_of(props[key])
    if op.shape_kind == "list":
        if not isinstance(node, dict):
            return None
        node = merge_one_of(node.get("items"))
    if not isinstance(node, dict):
        return None
    return node
