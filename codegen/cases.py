"""Step 9: the generated operation test cases and example bodies (DESIGN.md section 9.3).

The expected request of each case is computed here by a small, independent URL and body
builder. This module must not import ``parspack``: the independence is what makes the
operation tests a cross-check instead of a tautology.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

from .ir import NO_EXAMPLE, OpIR, ParamIR

SCALAR_DEFAULTS = {
    "string": "s",
    "integer": 1,
    "number": 1,
    "boolean": True,
    "array": [],
    "object": {},
}


def _value(p: ParamIR, gated: List[str]) -> Any:
    schema = p.schema or {}
    enum = schema.get("enum")
    if isinstance(enum, list):
        for v in enum:
            if str(v).lower() not in gated:
                return v
    t = schema.get("type")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), None)
    if t is None and "properties" in schema:
        t = "object"
    return SCALAR_DEFAULTS.get(str(t), "s")


def _path_value(p: ParamIR) -> Any:
    t = (p.schema or {}).get("type")
    if t == "integer":
        return 1
    return p.py_name.replace("_", "-") + "-1"


def _query_pairs(key: str, value: Any, out: List[Tuple[str, str]]) -> None:
    if value is None:
        return
    if isinstance(value, list):
        for item in value:
            _query_pairs(key + "[]", item, out)
    elif isinstance(value, dict):
        for k, v in value.items():
            _query_pairs(f"{key}[{k}]", v, out)
    elif isinstance(value, bool):
        out.append((key, "1" if value else "0"))
    else:
        out.append((key, str(value)))


def expected_request(op: OpIR, args: Dict[str, Any]) -> Dict[str, Any]:
    """The request the SDK must send for ``args`` (keyed by Python name)."""
    by_py = {p.py_name: p for p in op.params}
    path = op.path
    query: List[Tuple[str, str]] = []
    body: Dict[str, Any] = {}
    for name, value in args.items():
        p = by_py[name]
        if p.location == "path":
            path = path.replace("{" + p.wire + "}", quote(str(value), safe=""))
        elif p.location == "query":
            _query_pairs(p.wire, value, query)
        elif p.location == "body":
            body[p.wire] = value
    if op.method != "GET":
        by_name = {p.name: p for p in op.params}
        for mirror in op.cat.get("mirrors", []):
            src = by_name.get(mirror["path"])
            if src is None or src.py_name not in args or mirror["body"] in body:
                continue
            value = args[src.py_name]
            if (
                mirror.get("type") in ("integer", "number")
                and isinstance(value, str)
                and value.lstrip("-").isdigit()
            ):
                value = int(value)
            elif mirror.get("type") == "string" and isinstance(value, int):
                value = str(value)
            body[mirror["body"]] = value
    send_body = op.method in ("POST", "PUT", "PATCH") or (op.method == "DELETE" and bool(body))
    return {
        "method": op.method,
        "url": op.cat["server"].rstrip("/") + path,
        "query": [list(pair) for pair in query],
        "json": body if send_body else None,
    }


def returns_tag(op: OpIR, model: Optional[str]) -> str:
    kind = op.shape_kind
    if kind == "list":
        return f"page:{model or 'Any'}"
    if kind == "object":
        return f"model:{model}" if model else "any"
    if kind == "status":
        return "ack"
    if kind == "none":
        return "none"
    return "any"


def build_case(op: OpIR) -> Dict[str, Any]:
    gate = op.cat.get("argGate") or {}
    gated = [v.lower() for v in gate.get("destructive", []) + gate.get("billable", [])]
    args: Dict[str, Any] = {}
    optional_query = 0
    for p in op.params:
        if p.location == "path":
            args[p.py_name] = _path_value(p)
        elif p.location == "header":
            continue
        elif p.required:
            args[p.py_name] = _value(p, gated if p.name == gate.get("arg") else [])
        elif p.location == "query" and optional_query < 2:
            value = _value(p, gated if p.name == gate.get("arg") else [])
            if value == [] or value == {}:
                continue
            args[p.py_name] = value
            optional_query += 1
    cat = op.cat
    return {
        "id": op.id,
        "sdk_path": op.sdk_path,
        "product": op.product,
        "args": args,
        "expect": expected_request(op, args),
        "risk": {
            "read_only": bool(cat["readOnly"]),
            "destructive": bool(cat["destructive"]),
            "billable": bool(cat["billable"]),
        },
        "returns": returns_tag(op, op.return_model),
        "iter": op.has_iter,
        "deprecated": bool(cat.get("deprecated")),
        "text_body": op.success_media is not None and "json" not in op.success_media.lower(),
    }


def build_cases(ops: List[OpIR]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    cases = [build_case(op) for op in ops]
    examples: Dict[str, Any] = {}
    for op in ops:
        example = op.success_example
        if example is NO_EXAMPLE or op.success_status == "204" or op.shape_kind == "none":
            example = None
        examples[op.id] = example
    return cases, examples
