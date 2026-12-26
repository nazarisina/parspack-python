"""Building HTTP requests from an operation and its arguments (pure; DESIGN.md 7.1)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Tuple
from urllib.parse import quote, urlencode

from ._config import HEADER_SAFE, ClientConfig
from ._errors import InvalidRequestError
from ._logging import REDACTED, redact_body
from ._operation import Operation
from ._types import RequestOptions

__all__ = ["BuiltRequest", "PreparedRequest", "build_request", "encode_query", "quote_path_value"]

PROTECTED_HEADERS = ("authorization", "x-api-key")
NUMBER = re.compile(r"^-?\d+(\.\d+)?$")


@dataclass
class BuiltRequest:
    """Everything needed to send one request (credentials included: never log this)."""

    method: str
    url: str
    headers: Dict[str, str]
    json: Optional[Dict[str, Any]] = None
    has_body: bool = False
    secrets: List[str] = field(default_factory=list)
    auth_headers: Tuple[str, ...] = ()

    @property
    def content(self) -> Optional[bytes]:
        if not self.has_body:
            return None
        return json.dumps(self.json if self.json is not None else {}, ensure_ascii=False).encode()


@dataclass(frozen=True)
class PreparedRequest:
    """What a call would send, with credentials replaced by ``[REDACTED]``. Never sent."""

    operation_id: Optional[str]
    method: str
    url: str
    headers: Dict[str, str]
    json: Optional[Dict[str, Any]]
    risk: Dict[str, bool]

    @classmethod
    def from_built(
        cls, built: BuiltRequest, operation_id: Optional[str], risk: Dict[str, bool]
    ) -> PreparedRequest:
        headers = {}
        for name, value in built.headers.items():
            if name in built.auth_headers:
                value = f"Bearer {REDACTED}" if name.lower() == "authorization" else REDACTED
            headers[name] = value
        body = redact_body(built.json) if built.has_body else None
        if built.has_body and body is None:
            body = {}
        return cls(operation_id, built.method, built.url, headers, body, dict(risk))


def quote_path_value(name: str, value: Any) -> str:
    """One path segment: ``str`` or ``int`` only, stripped, percent-encoded (``/`` too)."""
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise InvalidRequestError(
            f'Path parameter "{name}" must be a string or an integer, got {type(value).__name__}'
        )
    text = str(value).strip()
    if text in ("", ".", ".."):
        raise InvalidRequestError(f'Invalid value for path parameter "{name}": {value!r}')
    return quote(text, safe="")


def _append_query(pairs: List[Tuple[str, str]], key: str, value: Any) -> None:
    if value is None:
        return
    if isinstance(value, (list, tuple)):
        for item in value:
            _append_query(pairs, f"{key}[]", item)
    elif isinstance(value, Mapping):
        for k, v in value.items():
            _append_query(pairs, f"{key}[{k}]", v)
    elif isinstance(value, bool):
        pairs.append((key, "1" if value else "0"))
    else:
        pairs.append((key, str(value)))


def encode_query(items: List[Tuple[str, Any]]) -> List[Tuple[str, str]]:
    """Laravel query encoding: ``k[]`` for lists, ``k[a][b]`` for dicts, booleans ``1``/``0``."""
    pairs: List[Tuple[str, str]] = []
    for key, value in items:
        _append_query(pairs, key, value)
    return pairs


def _coerce(value: Any, type_: Optional[str]) -> Any:
    if type_ in ("integer", "number") and isinstance(value, str) and NUMBER.match(value.strip()):
        text = value.strip()
        return float(text) if "." in text else int(text)
    if type_ == "string" and isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return value


def build_request(
    op: Operation,
    args: Mapping[str, Any],
    config: ClientConfig,
    options: Optional[RequestOptions] = None,
    *,
    with_credentials: bool = True,
) -> BuiltRequest:
    """Turn an operation and its arguments into a :class:`BuiltRequest`."""
    options = options or {}
    norm = op.normalize_args(args)

    missing = [p.py_name for p in op.params if p.required and p.name not in norm]
    missing = [
        name
        for name in missing
        if not (op.params_by_name[name].location == "header" and config.paas_namespace)
    ]
    if missing:
        raise InvalidRequestError(f"Missing required argument(s): {', '.join(missing)}")

    path = op.path
    query: List[Tuple[str, Any]] = []
    body: Dict[str, Any] = {}
    header_params: Dict[str, str] = {}
    lookup = op.params_by_name
    for name, value in norm.items():
        param = lookup.get(name)
        if param is None:
            if op.method == "GET":
                query.append((name, value))
            else:
                body[name] = value
            continue
        if param.location == "path":
            path = path.replace("{" + param.wire + "}", quote_path_value(param.py_name, value))
        elif param.location == "query":
            query.append((param.wire, value))
        elif param.location == "header":
            if isinstance(value, (dict, list)):
                raise InvalidRequestError(f'Header parameter "{param.py_name}" must be a string')
            text = str(value)
            if not HEADER_SAFE.match(text):
                raise InvalidRequestError(
                    f'Invalid value for header parameter "{param.py_name}": line breaks and '
                    "non-Latin characters are not allowed"
                )
            if text != "":
                header_params[param.wire] = text
        else:
            body[param.wire] = value

    for param in op.params:
        if (
            param.location == "header"
            and param.wire not in header_params
            and param.wire == "namespace"
            and config.paas_namespace
        ):
            header_params[param.wire] = config.paas_namespace

    if op.method != "GET":
        for mirror in op.mirrors:
            if mirror.path in norm and mirror.body not in body:
                body[mirror.body] = _coerce(norm[mirror.path], mirror.type)

    query.extend((options.get("extra_query") or {}).items())
    body.update(options.get("extra_body") or {})

    headers: Dict[str, str] = {
        "Accept": "application/json",
        "Accept-Language": config.lang,
        "User-Agent": config.user_agent,
    }
    headers.update(header_params)
    auth: Dict[str, str] = {}
    if with_credentials:
        auth = config.credentials(op.product, op.accepts_api_key)
    headers.update(auth)
    for name, value in (options.get("extra_headers") or {}).items():
        if name.lower() in PROTECTED_HEADERS:
            raise InvalidRequestError(
                f"extra_headers cannot set {name}; credentials come from the client configuration"
            )
        headers[name] = str(value)

    has_body = op.method != "GET" and (op.method != "DELETE" or len(body) > 0)
    if has_body:
        headers["Content-Type"] = "application/json"

    pairs = encode_query(query)
    url = config.base_url(op.product, op.server) + path
    if pairs:
        url += "?" + urlencode(pairs)
    secrets = [v.split(" ", 1)[1] if k == "Authorization" else v for k, v in auth.items()]
    return BuiltRequest(
        method=op.method,
        url=url,
        headers=headers,
        json=body if has_body else None,
        has_body=has_body,
        secrets=secrets + config.known_secrets(),
        auth_headers=tuple(auth),
    )
