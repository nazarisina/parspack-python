"""Unofficial, typed Python SDK for the Parspack public APIs.

Not affiliated with, endorsed by, or supported by Parspack.

>>> from parspack import Parspack
>>> client = Parspack(token="...", read_only=True)  # doctest: +SKIP
"""

from types import MappingProxyType
from typing import Mapping

from ._async.client import AsyncParspack
from ._async.paginator import AsyncPaginator
from ._config import ClientConfig
from ._errors import (
    ActionFailedError,
    AmbiguousMatchError,
    APIConnectionError,
    APIError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    ConfigError,
    ConflictError,
    InvalidRequestError,
    LookupFailedError,
    MissingTokenError,
    NotFoundError,
    ParspackError,
    PartialFailureError,
    PermissionDeniedError,
    PlanLimitError,
    RateLimitError,
    ResponseValidationError,
    SafetyError,
    ServerError,
    ValidationError,
    WaitTimeoutError,
)
from ._generated.registry import OPERATIONS as _REGISTRY
from ._models import Ack
from ._operation import Operation
from ._pagination import Page
from ._request import PreparedRequest
from ._response import APIResponse
from ._sync.client import Parspack
from ._sync.paginator import Paginator
from ._types import RequestOptions
from ._version import __version__

OPERATIONS: Mapping[str, Operation] = MappingProxyType(_REGISTRY)
"""The operation catalog, read-only: operation id -> :class:`Operation`."""

__all__ = [
    "OPERATIONS",
    "APIConnectionError",
    "APIError",
    "APIResponse",
    "APITimeoutError",
    "Ack",
    "ActionFailedError",
    "AmbiguousMatchError",
    "AsyncPaginator",
    "AsyncParspack",
    "AuthenticationError",
    "BadRequestError",
    "ClientConfig",
    "ConfigError",
    "ConflictError",
    "InvalidRequestError",
    "LookupFailedError",
    "MissingTokenError",
    "NotFoundError",
    "Operation",
    "Page",
    "Paginator",
    "Parspack",
    "ParspackError",
    "PartialFailureError",
    "PermissionDeniedError",
    "PlanLimitError",
    "PreparedRequest",
    "RateLimitError",
    "RequestOptions",
    "ResponseValidationError",
    "SafetyError",
    "ServerError",
    "ValidationError",
    "WaitTimeoutError",
    "__version__",
]
