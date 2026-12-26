"""Small shared types: request options, product ids, JSON aliases."""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Union

import httpx
from typing_extensions import Literal, TypedDict

__all__ = ["JSON", "PRODUCTS", "PRODUCT_NAMES", "JSONObject", "Product", "RequestOptions"]

Product = Literal["server", "cdn", "ssl", "domain", "hosting", "paas"]

#: Catalog product ids, in display order.
PRODUCTS: tuple[str, ...] = ("server", "cdn", "ssl", "domain", "hosting", "paas")

#: Display name of each product (the spec's ``x-tagGroups`` name).
PRODUCT_NAMES: Dict[str, str] = {
    "server": "Cloud Server",
    "cdn": "CDN",
    "ssl": "SSL",
    "domain": "Domains",
    "hosting": "Hosting",
    "paas": "PaaS",
}

JSON = Union[Dict[str, Any], List[Any], str, int, float, bool, None]
JSONObject = Dict[str, Any]


class RequestOptions(TypedDict, total=False):
    """Per-call options accepted by every method as ``request_options=``."""

    timeout: Union[float, httpx.Timeout]
    """Timeout for this call (seconds or an ``httpx.Timeout``)."""
    max_retries: int
    """Retries for this call, overriding the client's ``max_retries``."""
    extra_headers: Mapping[str, str]
    """Additional headers. ``Authorization`` and ``x-api-key`` cannot be overridden."""
    extra_query: Mapping[str, Any]
    """Additional query parameters (Laravel encoding)."""
    extra_body: Mapping[str, Any]
    """Additional JSON body keys, sent as-is (use this to send an explicit ``null``)."""
    idempotent: bool
    """``True`` lets a POST or PATCH be retried like a PUT. The caller vouches for it.
    Never applies to billable operations."""
