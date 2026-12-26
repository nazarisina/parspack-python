"""Step 5: Python parameter names, type expressions and request TypedDicts (DESIGN.md 5.4)."""

from __future__ import annotations

import keyword
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .ir import OpIR, ParamIR
from .load import GeneratorError
from .naming import sing

RULE_ARGS = {"rule_items"}
MAX_DEPTH = 6


def py_name(name: str) -> str:
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", s)
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_").lower()
    return s + "_" if keyword.iskeyword(s) else s


def pascal(text: str) -> str:
    parts = re.split(r"[^A-Za-z0-9]+", py_name(text))
    return "".join(p[:1].upper() + p[1:] for p in parts if p)


MODEL_SINGULAR = {"sizes": "size", "prizes": "prize", "addresses": "address", "statuses": "status"}


def model_sing(token: str) -> str:
    """Singular for model names: ``sing`` plus a few words its suffix rules get wrong."""
    return MODEL_SINGULAR.get(token, sing(token))


def entity_name(product: str, ns: str, naming: Dict[str, Any]) -> str:
    override = naming.get("models", {}).get(f"{product}.{ns}")
    if override:
        return str(override)
    if not ns:
        return pascal(product)
    return "".join(pascal(model_sing(t)) for t in ns.split("_"))


@dataclass
class TypedDictDef:
    name: str
    fields: List[Tuple[str, str, bool, str]]  # (key, type expr, required, description)
    doc: str = ""


@dataclass
class ParamTypes:
    """Collects the TypedDicts generated for request arguments of one types module."""

    typed_dicts: Dict[str, TypedDictDef] = field(default_factory=dict)
    uses_rule_item: bool = False


def _literal(values: Sequence[Any]) -> Optional[str]:
    parts = []
    for v in values:
        if isinstance(v, bool) or v is None or isinstance(v, float):
            return None
        if isinstance(v, (str, int)):
            parts.append(repr(v))
        else:
            return None
    if not parts:
        return None
    unique = list(dict.fromkeys(parts))
    return f"Literal[{', '.join(unique)}]"


SCALARS = {"string": "str", "integer": "int", "number": "float", "boolean": "bool"}


def _union(types: Sequence[str]) -> str:
    unique = list(dict.fromkeys(types))
    if "Any" in unique:
        return "Any"
    if len(unique) == 1:
        return unique[0]
    return f"Union[{', '.join(unique)}]"


def type_expr(
    schema: Any,
    *,
    name: str,
    out: ParamTypes,
    depth: int = 0,
    arg: str = "",
) -> str:
    """The Python type of a request argument schema (DESIGN.md section 5.4 table)."""
    if not isinstance(schema, dict):
        return "Any"
    if arg in RULE_ARGS:
        out.uses_rule_item = True
        return "Sequence[Sequence[RuleItem]]"
    if isinstance(schema.get("anyOf"), list) or isinstance(schema.get("oneOf"), list):
        variants = schema.get("anyOf") or schema.get("oneOf") or []
        return _union([type_expr(v, name=name, out=out, depth=depth, arg=arg) for v in variants])
    t = schema.get("type")
    if isinstance(t, list):
        members = [x for x in t if x != "null"]
        if not members:
            return "Any"
        return _union(
            [type_expr({**schema, "type": m}, name=name, out=out, depth=depth) for m in members]
        )
    if t in SCALARS:
        base = SCALARS[t]
        if isinstance(schema.get("enum"), list):
            lit = _literal(schema["enum"])
            if lit is not None:
                return f"Union[{lit}, {base}]"
        return base
    if t == "array":
        items = schema.get("items")
        if not isinstance(items, dict):
            return "Sequence[Any]"
        if items.get("type") == "object" or "properties" in items:
            inner = type_expr(items, name=name + "Item", out=out, depth=depth + 1)
            return f"Sequence[{inner}]"
        return f"Sequence[{type_expr(items, name=name + 'Item', out=out, depth=depth + 1)}]"
    if t == "object" or "properties" in schema:
        props = schema.get("properties")
        if not isinstance(props, dict) or not props or depth >= MAX_DEPTH:
            return "Dict[str, Any]"
        required = set(schema.get("required") or [])
        fields: List[Tuple[str, str, bool, str]] = []
        for key in props:
            sub = props[key]
            expr = type_expr(sub, name=name + pascal(key), out=out, depth=depth + 1, arg=key)
            desc = _clean(sub.get("description", "")) if isinstance(sub, dict) else ""
            fields.append((key, expr, key in required, desc))
        td = TypedDictDef(name, fields, _clean(schema.get("description", "")))
        existing = out.typed_dicts.get(name)
        if existing is not None and existing.fields != fields:
            raise GeneratorError(f"TypedDict name clash: {name}")
        out.typed_dicts[name] = td
        return name
    return "Any"


def _clean(text: Any) -> str:
    if not isinstance(text, str):
        return ""
    return re.sub(r"\s+", " ", text).strip()


def build_params(
    op: OpIR, naming: Dict[str, Any], overrides: Dict[str, Any], out: ParamTypes
) -> None:
    schema = op.cat.get("inputSchema", {})
    props = schema.get("properties", {})
    prefix = entity_name(op.product, op.namespace, naming) + pascal(op.method_name)
    params: List[ParamIR] = []
    seen: Dict[str, str] = {}
    param_overrides = overrides.get("params", {})
    for p in op.cat["params"]:
        name = p["name"]
        pn = py_name(name)
        if pn in ("self", "request_options"):
            raise GeneratorError(f"{op.id}: parameter {name} clashes with {pn}")
        if pn in seen:
            raise GeneratorError(f"{op.id}: parameters {seen[pn]} and {name} both map to {pn}")
        seen[pn] = name
        sub = props.get(name, {})
        override = param_overrides.get(f"{op.id}.{pn}") or param_overrides.get(f"{op.id}.{name}")
        if override:
            expr = str(override)
        elif p["in"] == "path":
            t = sub.get("type") if isinstance(sub, dict) else None
            if t == "string" and (pn == "id" or pn.endswith("_id")):
                expr = "Union[str, int]"
            else:
                expr = type_expr(sub, name=prefix + pascal(pn), out=out, arg=name)
        else:
            expr = type_expr(sub, name=prefix + pascal(pn), out=out, arg=name)
        desc = _clean(sub.get("description", "")) if isinstance(sub, dict) else ""
        params.append(
            ParamIR(
                name=name,
                py_name=pn,
                wire=p["wire"],
                location=p["in"],
                required=bool(p["required"]),
                schema=sub if isinstance(sub, dict) else {},
                type_expr=expr,
                description=desc,
            )
        )
    stale = [
        k
        for k in param_overrides
        if k.split(".")[0] == op.id
        and k.split(".", 1)[1] not in seen
        and k.split(".", 1)[1] not in seen.values()
    ]
    if stale:
        raise GeneratorError(f"overrides.toml [params]: unknown argument(s) {stale}")
    order = re.findall(r"\{([^}]+)\}", op.path)
    path_params = sorted(
        (p for p in params if p.location == "path"),
        key=lambda p: order.index(p.wire) if p.wire in order else len(order),
    )
    required = [p for p in params if p.location in ("query", "body") and p.required]
    optional = [p for p in params if p.location in ("query", "body") and not p.required]
    headers = [p for p in params if p.location == "header"]
    op.params = path_params + required + optional + headers


def check_param_overrides(ops: Sequence[OpIR], overrides: Dict[str, Any]) -> None:
    ids = {o.id for o in ops}
    stale = [k for k in overrides.get("params", {}) if k.split(".")[0] not in ids]
    if stale:
        raise GeneratorError(f"overrides.toml [params]: unknown operation(s) {stale}")
