"""Exception hierarchy and the mapping of HTTP responses to exceptions."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any, Dict, Iterable, List, Mapping, Optional, Union

import httpx

from ._logging import redact, redact_deep

if TYPE_CHECKING:
    from ._operation import Operation

__all__ = [
    "APIConnectionError",
    "APIError",
    "APITimeoutError",
    "ActionFailedError",
    "AmbiguousMatchError",
    "AuthenticationError",
    "BadRequestError",
    "ConfigError",
    "ConflictError",
    "InvalidRequestError",
    "LookupFailedError",
    "MissingTokenError",
    "NotFoundError",
    "ParspackError",
    "PartialFailureError",
    "PermissionDeniedError",
    "PlanLimitError",
    "RateLimitError",
    "ResponseValidationError",
    "SafetyError",
    "ServerError",
    "ValidationError",
    "WaitTimeoutError",
    "error_from_response",
    "normalize_validation_errors",
]


def _rebuild(
    cls: type[ParspackError], args: tuple[Any, ...], state: Dict[str, Any]
) -> ParspackError:
    err = cls.__new__(cls)
    err.args = args
    err.__dict__.update(state)
    return err


class ParspackError(Exception):
    """Base class of every exception raised by this SDK."""

    message: str

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message

    def __str__(self) -> str:
        return self.message

    def __reduce__(self) -> Any:
        state = {k: v for k, v in self.__dict__.items() if k not in ("__cause__", "__context__")}
        return (_rebuild, (type(self), self.args, state))


class ConfigError(ParspackError):
    """A bad client option, environment value or an unreadable CLI config file."""


class MissingTokenError(ConfigError):
    """No credentials are configured for the product of the operation."""


class InvalidRequestError(ParspackError, ValueError):
    """Bad arguments, detected before anything was sent."""


class SafetyError(ParspackError):
    """The call was blocked by a safety option; nothing was sent."""

    def __init__(
        self,
        message: str,
        *,
        operation_id: Optional[str] = None,
        sdk_path: Optional[str] = None,
        reason: str = "",
        risk: Optional[Mapping[str, bool]] = None,
    ) -> None:
        super().__init__(message)
        self.operation_id = operation_id
        self.sdk_path = sdk_path
        self.reason = reason
        self.risk: Dict[str, bool] = dict(risk or {})


class APIConnectionError(ParspackError):
    """No HTTP response was received (DNS, connection, TLS or transport failure)."""

    def __init__(
        self,
        message: str,
        *,
        operation_id: Optional[str] = None,
        method: Optional[str] = None,
        url: Optional[str] = None,
        attempts: int = 1,
    ) -> None:
        super().__init__(message)
        self.operation_id = operation_id
        self.method = method
        self.url = url
        self.attempts = attempts


class APITimeoutError(APIConnectionError):
    """The API did not answer in time."""


class APIError(ParspackError):
    """An HTTP response that is not 2xx."""

    def __init__(
        self,
        message: str,
        *,
        status: int,
        body: Any = None,
        code: Optional[Union[str, int]] = None,
        request_id: Optional[str] = None,
        hint: Optional[str] = None,
        operation_id: Optional[str] = None,
        sdk_path: Optional[str] = None,
        method: Optional[str] = None,
        url: Optional[str] = None,
        headers: Optional[httpx.Headers] = None,
        attempts: int = 1,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.body = body
        self.code = code
        self.request_id = request_id
        self.hint = hint
        self.operation_id = operation_id
        self.sdk_path = sdk_path
        self.method = method
        self.url = url
        self.headers = headers if headers is not None else httpx.Headers()
        self.attempts = attempts

    @property
    def status_code(self) -> int:
        """Alias of :attr:`status`."""
        return self.status

    def __str__(self) -> str:
        where = self.operation_id or (f"{self.method} {self.url}" if self.url else "request")
        text = f"{where}: HTTP {self.status} {self.message}".rstrip()
        if self.hint:
            text += f" ({self.hint})"
        return text


class BadRequestError(APIError):
    """HTTP 400."""


class AuthenticationError(APIError):
    """HTTP 401: missing, invalid or expired token, or an IP outside the token's allowlist."""


class PermissionDeniedError(APIError):
    """HTTP 403: the token lacks the route permission or the product is not active."""


class PlanLimitError(PermissionDeniedError):
    """HTTP 403 from CDN: the zone's plan does not include this feature."""


class NotFoundError(APIError):
    """HTTP 404."""


class ConflictError(APIError):
    """HTTP 409."""


class ValidationError(APIError):
    """HTTP 422 from the API, with the field errors in :attr:`errors`.

    Unrelated to ``pydantic.ValidationError``.
    """

    def __init__(self, message: str, **kwargs: Any) -> None:
        super().__init__(message, **kwargs)
        self.errors: Dict[str, List[str]] = normalize_validation_errors(self.body)


class RateLimitError(APIError):
    """HTTP 429 (or the cserver ``too_many_requests`` body)."""

    def __init__(self, message: str, *, retry_after: Optional[float] = None, **kwargs: Any) -> None:
        super().__init__(message, **kwargs)
        self.retry_after = retry_after


class ServerError(APIError):
    """HTTP 5xx."""


class ResponseValidationError(ParspackError):
    """``strict_models=True`` and a response did not fit its spec-derived model."""

    def __init__(self, message: str, *, operation_id: Optional[str] = None, errors: Any = None):
        super().__init__(message)
        self.operation_id = operation_id
        self.errors = errors


class ActionFailedError(ParspackError):
    """``wait_for_action``: the action ended in an error state."""

    def __init__(self, message: str, *, action: Any = None) -> None:
        super().__init__(message)
        self.action = action


class WaitTimeoutError(ParspackError):
    """``wait_for_action``: the action is still pending at the deadline."""

    def __init__(self, message: str, *, action: Any = None) -> None:
        super().__init__(message)
        self.action = action


class LookupFailedError(ParspackError):
    """``resolve_*``: nothing matched."""

    def __init__(self, message: str, *, candidates: Optional[List[Any]] = None) -> None:
        super().__init__(message)
        self.candidates: List[Any] = list(candidates or [])


class AmbiguousMatchError(LookupFailedError):
    """``resolve_*``: several resources matched; see :attr:`candidates`."""


class PartialFailureError(ParspackError):
    """``upsert_dns_record``: a step failed after at least one write succeeded."""

    def __init__(self, message: str, *, result: Any = None) -> None:
        super().__init__(message)
        self.result = result


# --------------------------------------------------------------------------- mapping

HINTS: Dict[str, str] = {
    "400": "Check argument names and types against the method signature.",
    "401": (
        "The token is missing, invalid or expired, or the request IP is not on the token's "
        "allowlist. Check PARSPACK_API_TOKEN or the profile; create a new token in the Parspack "
        'panel if needed. For CDN, "Token has not access to this action" means the token lacks '
        "this route's permission."
    ),
    "plan": (
        "Not available on this zone's CDN plan (common on the free plan for logs, ModSecurity and "
        "antivirus). Upgrade the plan; this is not a token problem."
    ),
    "403": (
        "The token lacks the permission for this route, the product is not active on this "
        "account, or the request IP is not on the allowlist."
    ),
    "404": (
        "An id in the path does not exist or belongs to another account. List the resources "
        "first, or use find_vm / find_zone."
    ),
    "405": (
        "The API does not accept this method on this path; the vendored spec may be out of date."
    ),
    "409": (
        "The resource is in a state that does not allow this (for example an action is still "
        "running). Wait and retry."
    ),
    "422": "Fix the listed fields.",
    "424": "The CDN DNS backend failed to apply the change. Retry later.",
    "429": "Rate limited. Wait `retry_after` seconds; avoid tight loops.",
    "460": "PaaS: GitHub is not authorised for this account. Connect GitHub in the panel.",
    "500": (
        "Server error. The request may be invalid in a way the API does not report; check the "
        "arguments, then retry later."
    ),
    "5xx": "The API is temporarily unavailable. Retry later.",
}

PLAN_LIMIT = re.compile(r"hasn'?t access to this action", re.IGNORECASE)
REQUEST_ID_HEADERS = ("x-request-id", "x-correlation-id", "request-id", "x-ray-id", "cf-ray")


def normalize_validation_errors(body: Any) -> Dict[str, List[str]]:
    """``errors`` of a 422 body as ``{field: [messages]}`` (DESIGN.md section 7.4)."""
    if not isinstance(body, dict):
        return {}
    errors = body.get("errors")
    if isinstance(errors, dict):
        out: Dict[str, List[str]] = {}
        for field, messages in errors.items():
            if isinstance(messages, list):
                out[str(field)] = [_message_text(m) for m in messages]
            else:
                out[str(field)] = [_message_text(messages)]
        return out
    if isinstance(errors, list) and errors:
        return {"_": [_message_text(m) for m in errors]}
    return {}


def _message_text(value: Any) -> str:
    if isinstance(value, dict) and "message" in value:
        return str(value["message"])
    return str(value)


def _api_message(body: Any, reason: str) -> str:
    if isinstance(body, dict):
        for key in ("message", "error"):
            value = body.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
            if isinstance(value, dict) and isinstance(value.get("message"), str):
                return str(value["message"])
    if isinstance(body, str) and body.strip() and len(body) <= 300 and "<" not in body:
        return body.strip()
    return reason


def _api_code(body: Any) -> Optional[Union[str, int]]:
    if not isinstance(body, dict):
        return None
    for key in ("id", "response_code", "error_code"):
        value = body.get(key)
        if isinstance(value, (str, int)) and not isinstance(value, bool) and value != "":
            return value
    code = body.get("code")
    if isinstance(code, str) and code:
        return code
    return None


def _request_id(headers: httpx.Headers) -> Optional[str]:
    for name in REQUEST_ID_HEADERS:
        value = headers.get(name)
        if value:
            return str(value)
    return None


def error_from_response(
    op: Optional[Operation],
    *,
    status: int,
    headers: httpx.Headers,
    body: Any,
    method: str,
    url: str,
    attempts: int,
    secrets: Iterable[str] = (),
    reason: str = "",
    product: Optional[str] = None,
    retry_after: Optional[float] = None,
) -> APIError:
    """Map a non-2xx response to the right :class:`APIError` subclass (first match wins)."""
    from ._retry import parse_retry_after

    secrets = list(secrets)
    body = redact_deep(body, secrets)
    url = redact(url.split("?", 1)[0], secrets)
    product = product or (op.product if op is not None else None)
    message = redact(_api_message(body, reason or httpx.codes.get_reason_phrase(status)), secrets)
    kwargs: Dict[str, Any] = {
        "status": status,
        "body": body,
        "code": _api_code(body),
        "request_id": _request_id(headers),
        "operation_id": op.id if op is not None else None,
        "sdk_path": op.sdk_path if op is not None else None,
        "method": method,
        "url": url,
        "headers": headers,
        "attempts": attempts,
    }
    if retry_after is None:
        retry_after = parse_retry_after(headers.get("retry-after"))

    cls: type[APIError] = APIError
    hint: Optional[str] = None
    if isinstance(body, dict) and body.get("id") == "too_many_requests":
        cls, hint = RateLimitError, HINTS["429"]
    elif status == 400:
        cls, hint = BadRequestError, HINTS["400"]
    elif status == 401:
        cls, hint = AuthenticationError, HINTS["401"]
    elif status == 403 and product == "cdn" and PLAN_LIMIT.search(message):
        cls, hint = PlanLimitError, HINTS["plan"]
    elif status == 403:
        cls, hint = PermissionDeniedError, HINTS["403"]
    elif status == 404:
        cls, hint = NotFoundError, HINTS["404"]
    elif status == 405:
        hint = HINTS["405"]
    elif status == 409:
        cls, hint = ConflictError, HINTS["409"]
    elif status == 422:
        cls, hint = ValidationError, HINTS["422"]
    elif status == 424:
        hint = HINTS["424"]
    elif status == 429:
        cls, hint = RateLimitError, HINTS["429"]
    elif status == 460:
        hint = HINTS["460"]
    elif 300 <= status < 400:
        location = headers.get("location")
        target = redact(location, secrets) if location else "(no Location)"
        hint = f"Redirect to {target} not followed."
    elif status == 500:
        cls, hint = ServerError, HINTS["500"]
    elif 500 <= status < 600:
        cls, hint = ServerError, HINTS["5xx"]

    if cls is ValidationError:
        fields = normalize_validation_errors(body)
        if fields:
            listed = "; ".join(f"{k}: {' '.join(v)}" for k, v in list(fields.items())[:10])
            hint = f"{hint} {redact(listed, secrets)}"
    if cls is RateLimitError:
        return RateLimitError(message, retry_after=retry_after, hint=hint, **kwargs)
    return cls(message, hint=hint, **kwargs)
