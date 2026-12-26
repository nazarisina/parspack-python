"""Step 2: the intermediate representation, one ``OpIR`` per operation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .load import Inputs

NO_EXAMPLE = object()


@dataclass
class ParamIR:
    name: str
    py_name: str
    wire: str
    location: str
    required: bool
    schema: Dict[str, Any]
    type_expr: str = "Any"
    description: str = ""


@dataclass
class OpIR:
    cat: Dict[str, Any]
    spec_op: Dict[str, Any]
    success_status: Optional[str]
    success_media: Optional[str]
    success_schema: Optional[Dict[str, Any]]
    success_example: Any
    # filled by later steps
    shape_kind: str = "unknown"
    shape_path: Tuple[str, ...] = ()
    namespace: str = ""
    method_name: str = ""
    name_rule: str = ""
    full_name: str = ""
    params: List[ParamIR] = field(default_factory=list)
    return_model: Optional[str] = None
    """Name of the payload model class (in this product), or ``None`` for ``Any``."""
    model_module: Optional[str] = None
    has_iter: bool = False

    @property
    def id(self) -> str:
        return str(self.cat["name"])

    @property
    def product(self) -> str:
        return str(self.cat["product"])

    @property
    def tag(self) -> str:
        return str(self.cat["tag"])

    @property
    def method(self) -> str:
        return str(self.cat["method"])

    @property
    def path(self) -> str:
        return str(self.cat["path"])

    @property
    def read_only(self) -> bool:
        return bool(self.cat["readOnly"])

    @property
    def sdk_path(self) -> str:
        attr = PRODUCT_ATTR[self.product]
        parts = [attr] + ([self.namespace] if self.namespace else []) + [self.method_name]
        return ".".join(parts)

    @property
    def is_list(self) -> bool:
        """List for naming: kind ``list`` and the path does not end with a parameter."""
        return self.shape_kind == "list" and not self.path.rstrip("/").endswith("}")


PRODUCT_ATTR = {
    "server": "server",
    "cdn": "cdn",
    "ssl": "ssl",
    "domain": "domains",
    "hosting": "hosting",
    "paas": "paas",
}


def _status_keys(responses: Dict[Any, Any]) -> List[str]:
    return [str(k) for k in responses]


def success_response(
    spec_op: Dict[str, Any],
) -> Tuple[Optional[str], Optional[str], Optional[Dict[str, Any]], Any]:
    """``(status, media type, schema, example)`` of the success response (core's rule)."""
    responses = {str(k): v for k, v in (spec_op.get("responses") or {}).items()}
    keys = _status_keys(responses)
    code: Optional[str] = next((c for c in ("200", "201", "202") if c in responses), None)
    if code is None:
        code = next((c for c in keys if len(c) == 3 and c.startswith("2")), None)
    if code is None:
        return None, None, None, NO_EXAMPLE
    if code == "204":
        return code, None, None, None
    content = (responses[code] or {}).get("content") or {}
    media_key = next((k for k in content if "json" in k.lower()), None) or next(iter(content), None)
    if media_key is None:
        return code, None, None, None
    media = content[media_key] or {}
    schema = media.get("schema")
    example = media.get("example", NO_EXAMPLE)
    if example is NO_EXAMPLE and media.get("examples"):
        first = next(iter(media["examples"].values()))
        example = (first or {}).get("value", NO_EXAMPLE)
    if example is NO_EXAMPLE and isinstance(schema, dict):
        first_schema = schema["oneOf"][0] if isinstance(schema.get("oneOf"), list) else schema
        if "example" in first_schema:
            example = first_schema["example"]
        else:
            example = skeleton(first_schema)
    return code, media_key, schema if isinstance(schema, dict) else None, example


def skeleton(schema: Any, depth: int = 0) -> Any:
    """Core's ``skeleton``: a small example-shaped value built from a schema."""
    s = schema if isinstance(schema, dict) else {}
    if "example" in s:
        return s["example"]
    parts = [s] + [p for p in s.get("allOf", []) if isinstance(p, dict)]
    props: Dict[str, Any] = {}
    for p in parts:
        props.update(p.get("properties") or {})
    if props and depth < 3:
        return {k: skeleton(v, depth + 1) for k, v in props.items()}
    if s.get("type") == "array" or "items" in s:
        return [skeleton(s["items"], depth + 1)] if depth < 3 and s.get("items") else []
    if s.get("type") == "object":
        return {}
    return None


def build_ir(inputs: Inputs) -> List[OpIR]:
    out: List[OpIR] = []
    for cat in inputs.catalog["operations"]:
        key = (cat["method"], cat["server"].rstrip("/") + cat["path"])
        spec_op = inputs.spec_ops[key]["op"]
        status, media, schema, example = success_response(spec_op)
        out.append(
            OpIR(
                cat=cat,
                spec_op=spec_op,
                success_status=status,
                success_media=media,
                success_schema=schema,
                success_example=example,
            )
        )
    return out
