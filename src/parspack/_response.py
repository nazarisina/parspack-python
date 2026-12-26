"""Decoded responses, envelope unwrapping and list extraction (DESIGN.md section 7.5)."""

from __future__ import annotations

import importlib
import json
from typing import TYPE_CHECKING, Any, List, Optional, Sequence, Type

import httpx

from ._models import Ack, parse_lenient
from ._operation import Operation

if TYPE_CHECKING:
    from pydantic import BaseModel

    from ._pagination import Page

__all__ = [
    "ENVELOPE_KEYS",
    "APIResponse",
    "ack_from_body",
    "decode_body",
    "extract_list",
    "follow",
    "list_items",
    "object_payload",
    "resolve_model",
    "unwrap",
]

ENVELOPE_KEYS = frozenset(
    {"success", "status", "message", "code", "links", "meta", "errors", "error_code"}
)
_MISSING = object()


def decode_body(content: bytes) -> Any:
    """Empty → ``None``; JSON (whatever the content type) → decoded; otherwise the text."""
    if not content or not content.strip():
        return None
    text = content.decode("utf-8", errors="replace")
    try:
        return json.loads(text)
    except ValueError:
        return text


def unwrap(body: Any) -> Any:
    """The payload of an envelope (the CLI's rule)."""
    if not isinstance(body, dict):
        return body
    data = body.get("data")
    if isinstance(data, (dict, list)):
        return data
    payload = [k for k in body if k not in ENVELOPE_KEYS]
    if len(payload) == 1 and isinstance(body[payload[0]], (dict, list)):
        return body[payload[0]]
    return body


def extract_list(body: Any) -> Optional[List[Any]]:
    """The main list in a body (core's rule), or ``None``."""
    if isinstance(body, list):
        return body
    if not isinstance(body, dict):
        return None
    data = body.get("data")
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        if isinstance(data.get("data"), list):
            return list(data["data"])
        arrays = [k for k, v in data.items() if isinstance(v, list)]
        if len(arrays) == 1:
            return list(data[arrays[0]])
    arrays = [k for k, v in body.items() if isinstance(v, list) and k not in ("errors", "links")]
    if len(arrays) == 1:
        return list(body[arrays[0]])
    return None


def follow(body: Any, path: Sequence[str]) -> Any:
    """Follow ``path`` from ``body``; ``_MISSING`` when a segment is absent."""
    value = body
    for key in path:
        if not isinstance(value, dict) or key not in value:
            return _MISSING
        value = value[key]
    return value


def object_payload(body: Any, path: Sequence[str]) -> Any:
    if not path:
        return body
    value = follow(body, path)
    return unwrap(body) if value is _MISSING else value


def list_items(body: Any, path: Sequence[str]) -> List[Any]:
    value = follow(body, path) if path else body
    if isinstance(value, list):
        return value
    found = extract_list(body)
    return found if found is not None else []


def ack_from_body(body: Any) -> Ack:
    """An :class:`Ack` from a status-message envelope."""
    if not isinstance(body, dict):
        return Ack(ok=True, data=body, raw=body)
    ok = True
    if "success" in body:
        ok = body["success"] is True or body["success"] in ("true", 1, "1")
    elif "status" in body:
        status = body["status"]
        if isinstance(status, bool):
            ok = status
        elif isinstance(status, str):
            ok = status.lower() not in ("error", "failed", "fail", "failure")
    message = body.get("message")
    code = body.get("code")
    extra = any(k not in ENVELOPE_KEYS for k in body)
    return Ack(
        ok=ok,
        message=message if isinstance(message, str) else None,
        code=code if isinstance(code, (str, int)) and not isinstance(code, bool) else None,
        data=unwrap(body) if extra else None,
        raw=body,
    )


def resolve_model(ref: Optional[str]) -> Optional[Type[BaseModel]]:
    """Import ``"<module under parspack.types>:<Class>"``."""
    if not ref:
        return None
    module, _, name = ref.partition(":")
    mod = importlib.import_module(f"parspack.types.{module}")
    cls: Type[BaseModel] = getattr(mod, name)
    return cls


class APIResponse:
    """A successful HTTP response of an operation (or a raw call)."""

    def __init__(
        self,
        *,
        status_code: int,
        headers: httpx.Headers,
        body: Any,
        operation: Optional[Operation],
        attempts: int,
        elapsed: float,
        url: str,
        method: str,
        strict_models: bool = False,
    ) -> None:
        self.status_code = status_code
        self.headers = headers
        self.operation = operation
        self.attempts = attempts
        self.elapsed = elapsed
        """Seconds spent on the final attempt."""
        self.url = url
        self.method = method
        self._body = body
        self._strict = strict_models

    @property
    def request_id(self) -> Optional[str]:
        from ._errors import REQUEST_ID_HEADERS

        for name in REQUEST_ID_HEADERS:
            value = self.headers.get(name)
            if value:
                return str(value)
        return None

    def json(self) -> Any:
        """The decoded body, envelope included (``None`` when empty, text when not JSON)."""
        return self._body

    @property
    def data(self) -> Any:
        """The unwrapped payload: the operation's shape path, else the generic rule."""
        op = self.operation
        if op is None:
            return unwrap(self._body)
        kind = op.shape.kind
        if kind == "list":
            return list_items(self._body, op.shape.path)
        if kind == "object":
            return object_payload(self._body, op.shape.path)
        return unwrap(self._body)

    def parse(self) -> Any:
        """What the typed method would return for this response."""
        op = self.operation
        if op is None:
            return unwrap(self._body)
        return convert(op, self, resolve_model(op.model), self._strict)

    def __repr__(self) -> str:
        name = self.operation.id if self.operation else f"{self.method} {self.url}"
        return f"<APIResponse {name} HTTP {self.status_code}>"


def convert(
    op: Operation, response: APIResponse, model: Optional[Type[BaseModel]], strict: bool
) -> Any:
    """The typed return value for a response, by the operation's shape."""
    body = response.json()
    kind = op.shape.kind
    if kind == "none":
        return None
    if kind == "status":
        return ack_from_body(body)
    if kind == "unknown":
        return unwrap(body)
    if kind == "list":
        return make_page(op, response, model, strict)
    payload = object_payload(body, op.shape.path)
    if model is None:
        return payload
    return parse_lenient(model, payload, strict=strict, where=op.id)


def make_page(
    op: Operation, response: APIResponse, model: Optional[Type[BaseModel]], strict: bool
) -> Page[Any]:
    from ._pagination import Page, page_info

    body = response.json()
    items = list_items(body, op.shape.path)
    if model is not None:
        items = [parse_lenient(model, item, strict=strict, where=op.id) for item in items]
    info = page_info(body)
    return Page(items=items, info=info, raw=body, response=response)
