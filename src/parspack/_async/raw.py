"""``client.raw``: requests to any path of a product API, still gated and authenticated."""

from __future__ import annotations

import re
from functools import cache
from typing import TYPE_CHECKING, Any, Dict, List, Mapping, Optional, Tuple, Union
from urllib.parse import urlencode

import httpx

from .._config import ClientConfig
from .._errors import InvalidRequestError, SafetyError
from .._generated.registry import OPERATIONS
from .._operation import Operation
from .._request import PROTECTED_HEADERS, BuiltRequest, encode_query
from .._response import APIResponse
from .._safety import denied_by, gate
from .._types import PRODUCTS, RequestOptions

if TYPE_CHECKING:
    from .client import AsyncParspack

__all__ = ["AsyncRawAPI", "match_operation", "resolve_target"]


@cache
def _templates(product: str) -> List[Tuple[str, re.Pattern[str], Operation]]:
    out = []
    for op in OPERATIONS.values():
        if op.product != product:
            continue
        rx = re.sub(r"\\\{[^}]+\\\}", "[^/]+", re.escape(op.path))
        out.append((op.method, re.compile(f"^{rx}/?$"), op))
    # Static paths first: "/vms/actions" beats "/vms/{id}".
    out.sort(key=lambda t: (t[2].path.count("{"), -len(t[2].path)))
    return out


def match_operation(product: str, method: str, path: str) -> Optional[Operation]:
    """The registry operation whose method and path template match, or ``None``."""
    for m, rx, op in _templates(product):
        if m == method and rx.match(path):
            return op
    return None


def default_server(product: str) -> str:
    for op in OPERATIONS.values():
        if op.product == product:
            return op.server
    raise InvalidRequestError(f"Unknown product {product!r}")  # pragma: no cover


def resolve_target(config: ClientConfig, path: str, product: Optional[str]) -> Tuple[str, str, str]:
    """``(product, base_url, path)`` for a raw call; refuses origins the client does not know."""
    if product is not None and product not in PRODUCTS:
        raise InvalidRequestError(f"Unknown product {product!r}. Valid: {', '.join(PRODUCTS)}")
    if re.match(r"^[a-z][a-z0-9+.-]*://", path, re.IGNORECASE):
        candidates = [product] if product else list(PRODUCTS)
        bases = sorted(
            ((p, config.base_url(p, default_server(p))) for p in candidates),
            key=lambda t: -len(t[1]),
        )
        for p, base in bases:
            if path == base or path.startswith(base + "/"):
                return p, base, path[len(base) :] or "/"
        raise InvalidRequestError(
            "client.raw only sends requests to the configured product base URLs "
            f"(the token is never sent to another origin): {httpx.URL(path).host or path!r}"
        )
    if product is None:
        raise InvalidRequestError("client.raw needs product=... for a relative path")
    if not path.startswith("/"):
        path = "/" + path
    return product, config.base_url(product, default_server(product)), path


def gate_raw(
    config: ClientConfig, product: str, method: str, path: str, args: Mapping[str, Any]
) -> Tuple[Optional[Operation], bool]:
    """Safety for a raw call. Returns the matched operation and whether the call is billable."""
    op = match_operation(product, method, path.split("?")[0])
    if op is not None:
        risk = gate(op, args, config)
        return op, risk["billable"]
    label = f"{method} {path}"

    def fail(reason: str, message: str) -> SafetyError:
        risk = {"read_only": method == "GET", "destructive": method == "DELETE", "billable": False}
        return SafetyError(message, reason=reason, risk=risk)

    if denied_by([product], config.deny_operations):  # pragma: no cover - ids never match
        raise fail("denied", f"{label} is denied and was not sent.")
    if product not in config.products:
        raise fail(
            "product_disabled",
            f'{label}: product "{product}" is not enabled on this client; it was not sent.',
        )
    if method != "GET" and config.read_only:
        raise fail("read_only", f"{label} was not sent: the client is read_only.")
    if method == "DELETE" and not config.allow_destructive:
        raise fail(
            "destructive",
            f"{label} is destructive and was not sent. Pass allow_destructive=True to the client, "
            "or use client.with_options(allow_destructive=True) for this call.",
        )
    return None, False


class AsyncRawAPI:
    """Requests to arbitrary paths of a product API (``client.raw``).

    Uses the product's base URL and credentials, the safety gate (by matching the path against
    the operation catalog) and error mapping. Retries only on connection errors.
    """

    def __init__(self, client: AsyncParspack) -> None:
        self._client = client

    async def request(
        self,
        method: str,
        path: str,
        *,
        product: Optional[str] = None,
        params: Optional[Mapping[str, Any]] = None,
        json: Any = None,
        headers: Optional[Mapping[str, str]] = None,
        timeout: Union[float, httpx.Timeout, None] = None,
    ) -> APIResponse:
        config = self._client.config
        method = method.upper()
        if json is not None and not isinstance(json, dict):
            raise InvalidRequestError("client.raw json= must be a JSON object (dict)")
        product, base, rel = resolve_target(config, path, product)
        args: Dict[str, Any] = dict(params or {})
        if isinstance(json, Mapping):
            args.update(json)
        op, billable = gate_raw(config, product, method, rel, args)

        all_headers: Dict[str, str] = {
            "Accept": "application/json",
            "Accept-Language": config.lang,
            "User-Agent": config.user_agent,
        }
        auth = config.credentials(product, "x-api-key" if product == "paas" else None)
        all_headers.update(auth)
        for name, value in (headers or {}).items():
            if name.lower() in PROTECTED_HEADERS:
                raise InvalidRequestError(f"headers cannot set {name}")
            all_headers[name] = str(value)
        has_body = json is not None or method in ("POST", "PUT", "PATCH")
        if has_body:
            all_headers["Content-Type"] = "application/json"
        url = base + rel
        pairs = encode_query(list((params or {}).items()))
        if pairs:
            url += ("&" if "?" in url else "?") + urlencode(pairs)
        secrets = [v.split(" ", 1)[1] if k == "Authorization" else v for k, v in auth.items()]
        built = BuiltRequest(
            method=method,
            url=url,
            headers=all_headers,
            json=json if isinstance(json, dict) else {},
            has_body=has_body,
            secrets=secrets + config.known_secrets(),
            auth_headers=tuple(auth),
        )
        options: RequestOptions = {}
        if timeout is not None:
            options["timeout"] = timeout
        return await self._client._transport.send(
            built,
            config=config,
            options=options,
            op=op,
            billable=billable,
            raw=True,
            product=product,
        )

    async def get(
        self,
        path: str,
        *,
        product: Optional[str] = None,
        params: Optional[Mapping[str, Any]] = None,
        headers: Optional[Mapping[str, str]] = None,
        timeout: Union[float, httpx.Timeout, None] = None,
    ) -> APIResponse:
        return await self.request(
            "GET", path, product=product, params=params, headers=headers, timeout=timeout
        )

    async def post(
        self,
        path: str,
        *,
        product: Optional[str] = None,
        params: Optional[Mapping[str, Any]] = None,
        json: Any = None,
        headers: Optional[Mapping[str, str]] = None,
        timeout: Union[float, httpx.Timeout, None] = None,
    ) -> APIResponse:
        return await self.request(
            "POST",
            path,
            product=product,
            params=params,
            json=json,
            headers=headers,
            timeout=timeout,
        )

    async def put(
        self,
        path: str,
        *,
        product: Optional[str] = None,
        params: Optional[Mapping[str, Any]] = None,
        json: Any = None,
        headers: Optional[Mapping[str, str]] = None,
        timeout: Union[float, httpx.Timeout, None] = None,
    ) -> APIResponse:
        return await self.request(
            "PUT",
            path,
            product=product,
            params=params,
            json=json,
            headers=headers,
            timeout=timeout,
        )

    async def patch(
        self,
        path: str,
        *,
        product: Optional[str] = None,
        params: Optional[Mapping[str, Any]] = None,
        json: Any = None,
        headers: Optional[Mapping[str, str]] = None,
        timeout: Union[float, httpx.Timeout, None] = None,
    ) -> APIResponse:
        return await self.request(
            "PATCH",
            path,
            product=product,
            params=params,
            json=json,
            headers=headers,
            timeout=timeout,
        )

    async def delete(
        self,
        path: str,
        *,
        product: Optional[str] = None,
        params: Optional[Mapping[str, Any]] = None,
        json: Any = None,
        headers: Optional[Mapping[str, str]] = None,
        timeout: Union[float, httpx.Timeout, None] = None,
    ) -> APIResponse:
        return await self.request(
            "DELETE",
            path,
            product=product,
            params=params,
            json=json,
            headers=headers,
            timeout=timeout,
        )
