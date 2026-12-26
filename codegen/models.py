"""Step 6: collect, name, merge and type the response models (DESIGN.md section 5.5)."""

from __future__ import annotations

import keyword
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import pydantic

from .ir import NO_EXAMPLE, OpIR
from .load import GeneratorError
from .params import entity_name, model_sing, pascal, py_name
from .shapes import merge_one_of, payload_schema

ANY: Dict[str, Any] = {"x-any": True}
SCALAR_TYPES = ("string", "integer", "number", "boolean")
RESERVED_FIELD_NAMES = (
    set(dir(pydantic.BaseModel))
    | set(dir(type(pydantic.BaseModel)))
    | {
        "Any",
        "Dict",
        "List",
        "Optional",
        "Union",
        "Field",
        "Literal",
        "ParspackModel",
        "RuleItem",
        "str",
        "int",
        "float",
        "bool",
        "dict",
        "list",
        "copy",
        "json",
        "schema",
        "validate",
        "construct",
        "fields",
    }
)
FLOAT_WORDS = ("price", "cost", "amount", "usage")


# ----------------------------------------------------------------------- merging


def _kind(s: Any) -> str:
    if not isinstance(s, dict):
        return "unknown"
    if s.get("x-any"):
        return "any"
    s = merge_one_of(s)
    t = s.get("type")
    if isinstance(t, list):
        members = [x for x in t if x != "null"]
        if len(members) == 1:
            t = members[0]
        elif members:
            return "union"
        else:
            return "unknown"
    if t == "object" or (t is None and isinstance(s.get("properties"), dict)):
        return "object"
    if t == "array":
        return "array"
    if t in SCALAR_TYPES:
        return str(t)
    return "unknown"


def _scalar_set(s: Dict[str, Any]) -> Set[str]:
    k = _kind(s)
    if k in SCALAR_TYPES:
        return {k}
    if k == "union":
        return {x for x in merge_one_of(s)["type"] if x != "null"}
    return set()


def _value_fits(kind: str, value: Any) -> bool:
    if kind == "string":
        return isinstance(value, (str, int, float)) and not isinstance(value, bool)
    if kind == "integer":
        if isinstance(value, bool):
            return True
        if isinstance(value, int):
            return True
        return isinstance(value, float) and value.is_integer()
    if kind == "number":
        return isinstance(value, (int, float))
    if kind == "boolean":
        return isinstance(value, bool) or value in (0, 1)
    return False


def fit_example(schema: Any, value: Any) -> Any:
    """Widen ``schema`` wherever the spec's own example contradicts it.

    The spec occasionally documents a field as a string while its example holds an
    object (for instance ``value_detail`` on CDN firewall rules). The example is the
    better witness of what the API sends, so the conflicting node becomes ``Any``.
    """
    if value is None:
        return schema
    kind = _kind(schema)
    if kind in ("unknown", "any"):
        return schema
    if kind == "object":
        if not isinstance(value, dict):
            return ANY
        node = merge_one_of(schema)
        props = node.get("properties")
        if not isinstance(props, dict):
            return schema
        new_props = dict(props)
        changed = False
        for key, sub in props.items():
            if key in value:
                fitted = fit_example(sub, value[key])
                if fitted is not sub:
                    new_props[key] = fitted
                    changed = True
        if not changed:
            return schema
        out = dict(node)
        out["properties"] = new_props
        return out
    if kind == "array":
        if not isinstance(value, list):
            return ANY
        node = merge_one_of(schema)
        items = node.get("items")
        fitted_items = items
        for element in value:
            fitted_items = fit_example(fitted_items, element)
        if fitted_items is items:
            return schema
        out = dict(node)
        out["items"] = fitted_items
        return out
    if kind == "union":
        members = {x for x in merge_one_of(schema)["type"] if x != "null"}
        return schema if any(_value_fits(m, value) for m in members) else ANY
    return schema if _value_fits(kind, value) else ANY


def payload_examples(op: OpIR) -> List[Any]:
    """The success example navigated along the shape path (each item for lists)."""
    node: Any = op.success_example
    if node is NO_EXAMPLE:
        return []
    for key in op.shape_path:
        if not isinstance(node, dict) or key not in node:
            return []
        node = node[key]
    if op.shape_kind == "list":
        return list(node) if isinstance(node, list) else []
    return [node]


def merge_schemas(a: Any, b: Any) -> Any:
    """The merge rule: union of properties; int+float -> float; str+int -> Union; else Any."""
    ka, kb = _kind(a), _kind(b)
    if ka == "unknown":
        return b if kb != "unknown" else (a if isinstance(a, dict) else b)
    if kb == "unknown":
        return a
    if ka == "any" or kb == "any":
        return ANY
    a = merge_one_of(a)
    b = merge_one_of(b)
    if ka == "object" and kb == "object":
        props: Dict[str, Any] = dict(a.get("properties") or {})
        for key, value in (b.get("properties") or {}).items():
            props[key] = merge_schemas(props[key], value) if key in props else value
        out = {k: v for k, v in a.items() if k not in ("properties", "example")}
        out["type"] = "object"
        out["properties"] = props
        return out
    if ka == "array" and kb == "array":
        ia, ib = a.get("items"), b.get("items")
        if ia is None or ib is None:
            items = ia if ib is None else ib
        else:
            items = merge_schemas(ia, ib)
        out = {k: v for k, v in a.items() if k not in ("items", "example")}
        out["type"] = "array"
        if items is not None:
            out["items"] = items
        return out
    sa, sb = _scalar_set(a), _scalar_set(b)
    if sa and sb:
        union = sa | sb
        if union == {"integer", "number"}:
            union = {"number"}
        if "number" in union and "integer" in union:
            union.discard("integer")
        if len(union) == 1:
            return {**a, "type": next(iter(union))}
        order = ["string", "integer", "number", "boolean"]
        return {"type": [t for t in order if t in union], "description": a.get("description")}
    return ANY


# ----------------------------------------------------------------------- definitions


@dataclass
class FieldDef:
    name: str
    wire: str
    type_expr: str
    description: str = ""

    @property
    def aliased(self) -> bool:
        return self.name != self.wire


@dataclass
class ModelDef:
    name: str
    product: str
    module: str
    schema: Dict[str, Any]
    fields: List[FieldDef] = field(default_factory=list)
    deps: Set[str] = field(default_factory=set)
    description: str = ""
    uses_rule_item: bool = False


def _is_map(props: Dict[str, Any]) -> bool:
    return bool(props) and all(re.fullmatch(r"\d+", str(k)) for k in props)


def _clean(text: Any) -> str:
    if not isinstance(text, str):
        return ""
    return re.sub(r"\s+", " ", text).strip()


def _description(schema: Dict[str, Any]) -> str:
    desc = _clean(schema.get("description", ""))
    enum = schema.get("enum")
    if isinstance(enum, list) and enum:
        seen = ", ".join(str(v) for v in enum[:12])
        desc = f"{desc} Seen values: {seen}.".strip()
    if len(desc) > 300:
        desc = desc[:297].rstrip() + "..."
    return desc


def candidate_name(op: OpIR, naming: Dict[str, Any]) -> str:
    entity = entity_name(op.product, op.namespace, naming)
    m = op.method_name
    if m in ("list", "get", "create", "update"):
        return entity
    if op.method == "GET":
        rest = re.sub(r"^(list_|get_)", "", m)
        tokens = rest.split("_")
        if op.shape_kind == "list":
            tokens[-1] = model_sing(tokens[-1])
        return entity + "".join(pascal(t) for t in tokens)
    return entity + pascal(m) + "Result"


class ModelBuilder:
    """Per-product registry of merged model schemas, expanded into class definitions."""

    def __init__(self, naming: Dict[str, Any], overrides: Dict[str, Any]) -> None:
        self.naming = naming
        self.overrides = overrides
        self.schemas: Dict[Tuple[str, str], Dict[str, Any]] = {}
        self.modules: Dict[Tuple[str, str], str] = {}
        self.order: List[Tuple[str, str]] = []
        self.models: Dict[Tuple[str, str], ModelDef] = {}

    # -- collection

    def register(self, product: str, name: str, schema: Dict[str, Any], module: str) -> bool:
        key = (product, name)
        if key in self.schemas:
            merged = merge_schemas(self.schemas[key], schema)
            changed = bool(merged != self.schemas[key])
            self.schemas[key] = merged
            return changed
        self.schemas[key] = schema
        self.modules[key] = module
        self.order.append(key)
        return True

    def collect(self, ops: Sequence[OpIR]) -> None:
        for op in ops:
            op.return_model = None
            op.model_module = None
            schema = payload_schema(op)
            if schema is None or _kind(schema) != "object":
                continue
            props = schema.get("properties")
            if not isinstance(props, dict) or not props or _is_map(props):
                continue
            for example in payload_examples(op):
                if isinstance(example, dict):
                    schema = fit_example(schema, example)
            name = candidate_name(op, self.naming)
            self.register(op.product, name, schema, op.namespace)
            op.return_model = name

    # -- typing

    def _shared(self, product: str, wire: str) -> Optional[str]:
        expr = self.overrides.get("shared", {}).get(f"{product}.{wire}")
        return str(expr) if expr else None

    def type_of(
        self, product: str, parent: str, prop: str, schema: Any, module: str, children: List[str]
    ) -> str:
        """The annotation (without Optional) of a field; registers child models."""
        kind = _kind(schema)
        lname = prop.lower()
        idish = lname == "id" or lname.endswith("_id") or lname.endswith("uuid")
        floaty = any(w in lname for w in FLOAT_WORDS)
        if kind in ("integer", "number") and floaty:
            return "float"
        if idish and kind in ("string", "integer"):
            return "Union[str, int]"
        if kind == "string":
            return "str"
        if kind == "integer":
            return "int"
        if kind == "number":
            return "float"
        if kind == "boolean":
            return "bool"
        if kind == "union":
            members = [x for x in merge_one_of(schema)["type"] if x != "null"]
            if idish and set(members) <= {"string", "integer"}:
                return "Union[str, int]"
            if floaty and set(members) <= {"integer", "number"}:
                return "float"
            mapped = {"string": "str", "integer": "int", "number": "float", "boolean": "bool"}
            exprs = list(dict.fromkeys(mapped[m] for m in members if m in mapped))
            return exprs[0] if len(exprs) == 1 else f"Union[{', '.join(exprs)}]"
        if kind == "object":
            s = merge_one_of(schema)
            props = s.get("properties") or {}
            if not props:
                return "Dict[str, Any]"
            if _is_map(props):
                value: Any = None
                for v in props.values():
                    value = v if value is None else merge_schemas(value, v)
                inner = self.type_of(product, parent, prop + "_value", value, module, children)
                return f"Dict[str, {inner}]"
            child = parent + pascal(prop)
            self.register_child(product, child, s, module, children)
            return child
        if kind == "array":
            s = merge_one_of(schema)
            items = s.get("items")
            if not isinstance(items, dict):
                return "List[Any]"
            ik = _kind(items)
            if ik == "object":
                it = merge_one_of(items)
                iprops = it.get("properties") or {}
                if not iprops:
                    return "List[Dict[str, Any]]"
                if _is_map(iprops):
                    return "List[Dict[str, Any]]"
                tokens = py_name(prop).split("_")
                tokens[-1] = model_sing(tokens[-1])
                child = parent + "".join(pascal(t) for t in tokens if t)
                self.register_child(product, child, it, module, children)
                return f"List[{child}]"
            inner = self.type_of(product, parent, prop, items, module, children)
            return f"List[{inner}]"
        return "Any"

    def register_child(
        self, product: str, name: str, schema: Dict[str, Any], module: str, children: List[str]
    ) -> None:
        if self.register(product, name, schema, module) or (product, name) not in self.models:
            children.append(name)

    def expand(self) -> None:
        queue: List[Tuple[str, str]] = list(self.order)
        done: Dict[Tuple[str, str], Dict[str, Any]] = {}
        while queue:
            key = queue.pop(0)
            schema = self.schemas[key]
            if done.get(key) == schema:
                continue
            done[key] = schema
            product, name = key
            module = self.modules[key]
            children: List[str] = []
            self.models[key] = self._define(product, name, schema, module, children)
            for child in children:
                queue.append((product, child))
        self._apply_field_overrides()

    def _define(
        self, product: str, name: str, schema: Dict[str, Any], module: str, children: List[str]
    ) -> ModelDef:
        props: Dict[str, Any] = merge_one_of(schema).get("properties") or {}
        model = ModelDef(
            name, product, module, schema, description=_clean(schema.get("description"))
        )
        used: Set[str] = set()
        for wire, sub in props.items():
            fname = self._field_name(str(wire), used)
            used.add(fname)
            shared = self._shared(product, str(wire))
            if shared is not None:
                expr = shared
                model.uses_rule_item = model.uses_rule_item or "RuleItem" in shared
            else:
                expr = self.type_of(product, name, str(wire), sub, module, children)
            desc = _description(sub) if isinstance(sub, dict) else ""
            model.fields.append(FieldDef(fname, str(wire), expr, desc))
        return model

    @staticmethod
    def _field_name(wire: str, used: Set[str]) -> str:
        name = wire
        if (
            not name.isidentifier()
            or keyword.iskeyword(name)
            or name.startswith("model_")
            or name.startswith("_")
            or name in RESERVED_FIELD_NAMES
        ):
            name = py_name(wire)
            if not name or not name.isidentifier():
                name = "f_" + re.sub(r"\W", "_", name or "field")
            if name in RESERVED_FIELD_NAMES or keyword.iskeyword(name) or name.startswith("model_"):
                name = name + "_"
        while name in used:
            name = name + "_"
        return name

    def _apply_field_overrides(self) -> None:
        for key, expr in self.overrides.get("fields", {}).items():
            parts = key.split(".")
            if len(parts) != 3:
                raise GeneratorError(f"overrides.toml [fields]: bad key {key!r}")
            product, model, fname = parts
            mdef = self.models.get((product, model))
            if mdef is None:
                raise GeneratorError(f"overrides.toml [fields]: unknown model {product}.{model}")
            for f in mdef.fields:
                if f.wire == fname or f.name == fname:
                    f.type_expr = str(expr)
                    break
            else:
                raise GeneratorError(f"overrides.toml [fields]: unknown field {key}")
        for key in self.overrides.get("shared", {}):
            product, _, wire = key.partition(".")
            if not any(
                f.wire == wire
                for (p, _), m in self.models.items()
                if p == product
                for f in m.fields
            ):
                raise GeneratorError(f"overrides.toml [shared]: no field {key}")

    # -- results

    def finalize(self) -> Dict[str, Dict[str, List[ModelDef]]]:
        """``product -> module -> [ModelDef]`` in definition order (dependencies first)."""
        names_by_product: Dict[str, Set[str]] = defaultdict(set)
        for product, name in self.models:
            names_by_product[product].add(name)
        for (product, _name), model in self.models.items():
            known = names_by_product[product]
            for f in model.fields:
                for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", f.type_expr):
                    if token in known and token != model.name:
                        model.deps.add(token)
        out: Dict[str, Dict[str, List[ModelDef]]] = defaultdict(lambda: defaultdict(list))
        for product in sorted(names_by_product):
            emitted: Set[str] = set()

            def visit(
                name: str,
                stack: Tuple[str, ...],
                product: str = product,
                emitted: Set[str] = emitted,
            ) -> None:
                if name in emitted:
                    return
                if name in stack:
                    raise GeneratorError(f"model cycle: {' -> '.join((*stack, name))}")
                model = self.models[(product, name)]
                for dep in sorted(model.deps):
                    visit(dep, (*stack, name))
                emitted.add(name)
                out[product][model.module].append(model)

            for key in self.order:
                if key[0] == product:
                    visit(key[1], ())
            for p, name in sorted(self.models):
                if p == product:
                    visit(name, ())
        return out

    def module_of(self, product: str, name: str) -> str:
        return self.modules[(product, name)]
