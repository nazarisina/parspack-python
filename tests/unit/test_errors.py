"""Error hierarchy and response-to-exception mapping (DESIGN.md 7.4; 9.2 "errors")."""

from __future__ import annotations

import pickle
from typing import Any, Callable, Dict, List, Optional, Type

import httpx
import pytest
import respx

import parspack
from parspack import (
    OPERATIONS,
    ActionFailedError,
    AmbiguousMatchError,
    APIConnectionError,
    APIError,
    APITimeoutError,
    AsyncParspack,
    AuthenticationError,
    BadRequestError,
    ConfigError,
    ConflictError,
    InvalidRequestError,
    LookupFailedError,
    MissingTokenError,
    NotFoundError,
    Parspack,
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
from parspack._errors import HINTS, error_from_response, normalize_validation_errors
from tests.conftest import TOKEN

SERVER_OP = OPERATIONS["server_list_all_vms"]
CDN_OP = OPERATIONS["cdn_index_firewall_rules"]
VMS = "https://my.parspack.com/cserver/api/public/v1/vms"


def make_error(
    status: int,
    body: Any = None,
    *,
    op: Any = SERVER_OP,
    headers: Optional[Dict[str, str]] = None,
    url: str = VMS + "?page=2",
    secrets: List[str] = (),  # type: ignore[assignment]
    reason: str = "",
    product: Optional[str] = None,
    retry_after: Optional[float] = None,
) -> APIError:
    return error_from_response(
        op,
        status=status,
        headers=httpx.Headers(headers or {}),
        body=body,
        method="GET",
        url=url,
        attempts=1,
        secrets=secrets,
        reason=reason,
        product=product,
        retry_after=retry_after,
    )


# --------------------------------------------------------------------------- hierarchy


@pytest.mark.parametrize(
    ("cls", "parent"),
    [
        (ConfigError, ParspackError),
        (MissingTokenError, ConfigError),
        (InvalidRequestError, ParspackError),
        (InvalidRequestError, ValueError),
        (SafetyError, ParspackError),
        (APIConnectionError, ParspackError),
        (APITimeoutError, APIConnectionError),
        (APIError, ParspackError),
        (BadRequestError, APIError),
        (AuthenticationError, APIError),
        (PermissionDeniedError, APIError),
        (PlanLimitError, PermissionDeniedError),
        (NotFoundError, APIError),
        (ConflictError, APIError),
        (ValidationError, APIError),
        (RateLimitError, APIError),
        (ServerError, APIError),
        (ResponseValidationError, ParspackError),
        (ActionFailedError, ParspackError),
        (WaitTimeoutError, ParspackError),
        (LookupFailedError, ParspackError),
        (AmbiguousMatchError, LookupFailedError),
        (PartialFailureError, ParspackError),
    ],
)
def test_hierarchy(cls: type, parent: type) -> None:
    assert issubclass(cls, parent)
    assert getattr(parspack, cls.__name__) is cls


def test_validation_error_is_not_pydantics() -> None:
    import pydantic

    assert not issubclass(ValidationError, pydantic.ValidationError)


# --------------------------------------------------------------------------- mapping table

MAPPING = [
    # (status, body, product, class, hint key)
    (400, {"message": "bad"}, "server", BadRequestError, "400"),
    (401, {"message": "Unauthenticated."}, "server", AuthenticationError, "401"),
    (
        403,
        {"success": False, "message": "service hasn't access to this action", "errors": []},
        "cdn",
        PlanLimitError,
        "plan",
    ),
    (403, {"message": "Forbidden"}, "server", PermissionDeniedError, "403"),
    (
        404,
        {"id": "not_found", "message": "The resource could not be found."},
        "server",
        NotFoundError,
        "404",
    ),
    (405, {"message": "Method Not Allowed"}, "server", APIError, "405"),
    (409, {"status": "error", "message": "An action is running"}, "hosting", ConflictError, "409"),
    (422, {"message": "Invalid", "errors": {"name": ["required"]}}, "cdn", ValidationError, "422"),
    (424, {"success": False, "message": "dns backend failed"}, "cdn", APIError, "424"),
    (429, {"message": "Too Many Attempts."}, "cdn", RateLimitError, "429"),
    (460, {"success": False, "message": "github", "data": []}, "paas", APIError, "460"),
    (500, {"message": "Server Error"}, "cdn", ServerError, "500"),
    (502, None, "server", ServerError, "5xx"),
    (503, None, "server", ServerError, "5xx"),
    (504, None, "server", ServerError, "5xx"),
    (507, None, "server", ServerError, "5xx"),
    (599, None, "server", ServerError, "5xx"),
    (418, {"message": "teapot"}, "server", APIError, None),
    (402, None, "server", APIError, None),
]


@pytest.mark.parametrize(("status", "body", "product", "cls", "hint"), MAPPING)
def test_mapping_rows(
    status: int, body: Any, product: str, cls: Type[APIError], hint: Optional[str]
) -> None:
    err = make_error(status, body, product=product)
    assert type(err) is cls
    assert err.status == status == err.status_code
    if hint is None:
        assert err.hint is None
    else:
        assert err.hint is not None
        assert err.hint.startswith(HINTS[hint])
    text = str(err)
    assert text.startswith(f"server_list_all_vms: HTTP {status} {err.message}")
    if err.hint:
        assert text.endswith(f" ({err.hint})")


@pytest.mark.parametrize("status", [200, 400, 403, 404, 422, 500])
def test_too_many_requests_body_wins_over_status(status: int) -> None:
    body = {"id": "too_many_requests", "message": "API Rate limit exceeded."}
    err = make_error(status, body)
    assert type(err) is RateLimitError
    assert err.hint == HINTS["429"]
    assert err.code == "too_many_requests"


@pytest.mark.parametrize("status", [301, 302, 307, 308])
def test_redirects(status: int) -> None:
    err = make_error(status, None, headers={"Location": "https://elsewhere.test/login"})
    assert type(err) is APIError
    assert err.hint == "Redirect to https://elsewhere.test/login not followed."
    assert make_error(status).hint == "Redirect to (no Location) not followed."


def test_redirect_location_is_scrubbed() -> None:
    err = make_error(302, None, headers={"Location": f"https://x.test/?t={TOKEN}"}, secrets=[TOKEN])
    assert TOKEN not in (err.hint or "")
    assert "[REDACTED]" in (err.hint or "")


# --------------------------------------------------------------------------- PlanLimitError


@pytest.mark.parametrize(
    ("message", "product", "cls"),
    [
        ("service hasn't access to this action", "cdn", PlanLimitError),
        ("Service HASNT access to this action", "cdn", PlanLimitError),
        ("service hasn't access to this action", "server", PermissionDeniedError),
        ("service hasn't access to this action", "paas", PermissionDeniedError),
        ("Token has not access to this action", "cdn", PermissionDeniedError),
        ("Forbidden", "cdn", PermissionDeniedError),
    ],
)
def test_plan_limit_only_for_cdn_and_message(
    message: str, product: str, cls: Type[APIError]
) -> None:
    err = make_error(403, {"success": False, "message": message}, op=None, product=product)
    assert type(err) is cls


def test_plan_limit_product_from_operation() -> None:
    body = {"success": False, "message": "service hasn't access to this action", "errors": []}
    assert type(make_error(403, body, op=CDN_OP)) is PlanLimitError
    assert type(make_error(403, body, op=SERVER_OP)) is PermissionDeniedError


# --------------------------------------------------------------------------- envelope families

FAMILIES = [
    # Family A (cserver)
    (
        {"id": "not_found", "message": "The resource you were accessing could not be found."},
        404,
        NotFoundError,
        "The resource you were accessing could not be found.",
        "not_found",
    ),
    # Family A (gateway)
    (
        {"success": False, "message": "Unauthenticated", "code": 401, "error_code": "AUTH_001"},
        401,
        AuthenticationError,
        "Unauthenticated",
        "AUTH_001",
    ),
    (
        {"success": False, "message": "Unauthenticated", "code": 401, "error_code": 1001},
        401,
        AuthenticationError,
        "Unauthenticated",
        1001,
    ),
    # Family B (CDN)
    (
        {"success": False, "message": "Zone not found", "errors": []},
        404,
        NotFoundError,
        "Zone not found",
        None,
    ),
    (
        {
            "message": "The given data was invalid.",
            "errors": {"domain": ["The domain field is required."]},
        },
        422,
        ValidationError,
        "The given data was invalid.",
        None,
    ),
    ({"message": "Server Error"}, 500, ServerError, "Server Error", None),
    # Family C (chost)
    (
        {"status": "error", "message": "Host not found", "code": "HOST_NOT_FOUND"},
        404,
        NotFoundError,
        "Host not found",
        "HOST_NOT_FOUND",
    ),
    (
        {
            "status": "error",
            "message": "Validation failed",
            "code": 422,
            "errors": {"domain": ["taken"]},
        },
        422,
        ValidationError,
        "Validation failed",
        None,
    ),
    # Family D (SSL)
    (
        {"message": "Order not found", "code": 404, "status": False, "response_code": "ORDER_404"},
        404,
        NotFoundError,
        "Order not found",
        "ORDER_404",
    ),
    (
        {"message": "Order not found", "code": 404, "status": False},
        404,
        NotFoundError,
        "Order not found",
        None,
    ),
    # Family E (PaaS)
    (
        {"success": False, "message": "Application not found", "data": []},
        404,
        NotFoundError,
        "Application not found",
        None,
    ),
    (
        {"success": False, "message": "Invalid", "errors": {"Error": "name is taken"}, "data": []},
        422,
        ValidationError,
        "Invalid",
        None,
    ),
]


@pytest.mark.parametrize(("body", "status", "cls", "message", "code"), FAMILIES)
def test_envelope_families(
    body: Any, status: int, cls: Type[APIError], message: str, code: Any
) -> None:
    err = make_error(status, body)
    assert type(err) is cls
    assert err.message == message
    assert err.code == code
    assert err.body == body


@pytest.mark.parametrize(
    ("body", "reason", "expected"),
    [
        ({"message": "  spaced  "}, "", "spaced"),
        ({"message": "", "error": "from error"}, "", "from error"),
        ({"error": {"message": "nested"}}, "", "nested"),
        ({"message": {"message": "nested message"}}, "", "nested message"),
        ({"message": 5}, "", "Not Found"),
        ({}, "Custom Reason", "Custom Reason"),
        ("plain text failure", "", "plain text failure"),
        ("<html><body>nginx</body></html>", "", "Not Found"),
        ("x" * 301, "", "Not Found"),
        (None, "", "Not Found"),
        ([1, 2], "", "Not Found"),
    ],
)
def test_message_extraction(body: Any, reason: str, expected: str) -> None:
    assert make_error(404, body, reason=reason).message == expected


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"id": "", "response_code": "R1"}, "R1"),
        ({"id": True, "code": "C"}, "C"),
        ({"code": 422}, None),
        ({"code": ""}, None),
        ({"id": 7}, 7),
        ("text", None),
    ],
)
def test_code_extraction_edge_cases(body: Any, expected: Any) -> None:
    assert make_error(400, body).code == expected


# --------------------------------------------------------------------------- ValidationError.errors


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"errors": {"name": ["required", 5]}}, {"name": ["required", "5"]}),
        ({"errors": {"name": "required"}}, {"name": ["required"]}),
        ({"errors": {"name": {"message": "too short"}}}, {"name": ["too short"]}),
        ({"errors": {"Error": "name is taken"}}, {"Error": ["name is taken"]}),
        ({"errors": {"name": [{"message": "m1"}, "m2"]}}, {"name": ["m1", "m2"]}),
        ({"errors": {1: "numeric key"}}, {"1": ["numeric key"]}),
        ({"errors": ["first", "second"]}, {"_": ["first", "second"]}),
        ({"errors": []}, {}),
        ({"errors": {}}, {}),
        ({"message": "no errors"}, {}),
        ({"errors": None}, {}),
        ({"errors": "a string"}, {}),
        ("not a dict", {}),
        (None, {}),
    ],
)
def test_validation_errors_forms(body: Any, expected: Dict[str, List[str]]) -> None:
    assert normalize_validation_errors(body) == expected
    err = make_error(422, body)
    assert isinstance(err, ValidationError)
    assert err.errors == expected


def test_validation_hint_lists_fields() -> None:
    err = make_error(
        422, {"message": "x", "errors": {"name": ["required"], "size": ["bad", "big"]}}
    )
    assert err.hint == "Fix the listed fields. name: required; size: bad big"
    assert make_error(422, {"message": "x"}).hint == "Fix the listed fields."


def test_validation_hint_lists_at_most_ten_fields() -> None:
    errors = {f"f{i}": ["bad"] for i in range(15)}
    hint = make_error(422, {"errors": errors}).hint or ""
    assert "f9: bad" in hint
    assert "f10" not in hint


# --------------------------------------------------------------------------- request_id, retry_after


@pytest.mark.parametrize(
    "header", ["x-request-id", "x-correlation-id", "request-id", "x-ray-id", "cf-ray"]
)
def test_request_id_headers(header: str) -> None:
    assert make_error(500, headers={header: "abc-123"}).request_id == "abc-123"


def test_request_id_header_priority_and_absence() -> None:
    err = make_error(500, headers={"cf-ray": "ray", "x-request-id": "req", "request-id": ""})
    assert err.request_id == "req"
    assert make_error(500, headers={"request-id": ""}).request_id is None
    assert make_error(500).request_id is None


def test_rate_limit_retry_after() -> None:
    assert make_error(429, headers={"Retry-After": "12"}).retry_after == 12.0  # type: ignore[attr-defined]
    assert make_error(429).retry_after is None  # type: ignore[attr-defined]
    explicit = make_error(429, headers={"Retry-After": "12"}, retry_after=3.0)
    assert explicit.retry_after == 3.0  # type: ignore[attr-defined]


# --------------------------------------------------------------------------- attributes & redaction


def test_attributes() -> None:
    headers = {"x-request-id": "r1", "content-type": "application/json"}
    err = make_error(404, {"id": "not_found", "message": "gone"}, headers=headers)
    assert err.operation_id == "server_list_all_vms"
    assert err.sdk_path == "server.vms.list"
    assert err.method == "GET"
    assert err.url == VMS  # no query string
    assert isinstance(err.headers, httpx.Headers)
    assert err.headers["x-request-id"] == "r1"
    assert err.attempts == 1


def test_without_operation_uses_method_and_url() -> None:
    err = make_error(404, None, op=None)
    assert err.operation_id is None and err.sdk_path is None
    assert str(err).startswith(f"GET {VMS}: HTTP 404 Not Found")


def test_str_without_url_or_hint() -> None:
    err = APIError("boom", status=418)
    assert str(err) == "request: HTTP 418 boom"
    assert isinstance(err.headers, httpx.Headers)
    assert APIError("", status=418).__str__() == "request: HTTP 418"


def test_credentials_scrubbed_from_body_message_and_url() -> None:
    body = {"message": f"bad token {TOKEN}", "echo": {TOKEN: [f"Bearer {TOKEN}"]}}
    err = make_error(401, body, url=f"{VMS}/{TOKEN}?q={TOKEN}", secrets=[TOKEN])
    everything = repr(err.body) + err.message + (err.url or "") + str(err)
    assert TOKEN not in everything
    assert "[REDACTED]" in err.message
    assert err.url == f"{VMS}/[REDACTED]"


def test_exceptions_pickle_without_the_token() -> None:
    body = {"message": f"invalid {TOKEN}", "errors": {"token": [TOKEN]}}
    err = make_error(
        422, body, headers={"x-request-id": "r"}, url=f"{VMS}?t={TOKEN}", secrets=[TOKEN]
    )
    data = pickle.dumps(err)
    assert TOKEN.encode() not in data
    clone = pickle.loads(data)  # noqa: S301
    assert type(clone) is ValidationError
    assert clone.status == 422
    assert clone.errors == err.errors
    assert clone.request_id == "r"
    assert clone.headers["x-request-id"] == "r"
    assert str(clone) == str(err)


@pytest.mark.parametrize(
    "err",
    [
        RateLimitError("slow", status=429, retry_after=5.0, hint="h"),
        SafetyError(
            "blocked",
            operation_id="x",
            sdk_path="a.b",
            reason="destructive",
            risk={"destructive": True},
        ),
        APITimeoutError("late", operation_id="x", method="GET", url="https://a.test", attempts=3),
        ActionFailedError("failed", action={"id": 1}),
        WaitTimeoutError("pending", action={"id": 2}),
        AmbiguousMatchError("two", candidates=["a", "b"]),
        PartialFailureError("half", result={"steps": [1]}),
        ResponseValidationError("bad", operation_id="x", errors=[{"loc": ["a"]}]),
        MissingTokenError("no token"),
        InvalidRequestError("bad arg"),
    ],
)
def test_every_exception_pickles(err: ParspackError) -> None:
    clone = pickle.loads(pickle.dumps(err))  # noqa: S301
    assert type(clone) is type(err)
    assert str(clone) == str(err)
    assert clone.__dict__.keys() == err.__dict__.keys()
    for key, value in err.__dict__.items():
        if not isinstance(value, httpx.Headers):
            assert getattr(clone, key) == value


def test_pickle_drops_the_cause() -> None:
    cause = make_error(500, {"message": "x"})
    try:
        try:
            raise cause
        except APIError as exc:
            raise PartialFailureError("half", result={"steps": []}) from exc
    except PartialFailureError as err:
        clone = pickle.loads(pickle.dumps(err))  # noqa: S301
    assert clone.result == {"steps": []}
    assert clone.__cause__ is None


def test_constructors_defaults() -> None:
    assert SafetyError("x").risk == {}
    assert LookupFailedError("x").candidates == []
    assert APIConnectionError("x").attempts == 1
    assert ActionFailedError("x").action is None
    assert ParspackError("plain").message == "plain"


# --------------------------------------------------------------------------- through the clients


def test_error_through_sync_client(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__startswith=VMS).mock(
        return_value=httpx.Response(
            404,
            json={"id": "not_found", "message": f"no vm for {TOKEN}"},
            headers={"x-request-id": "req-9"},
        )
    )
    with pytest.raises(NotFoundError) as info:
        make_client().server.vms.list(per_page=5)
    err = info.value
    assert err.operation_id == "server_list_all_vms"
    assert err.sdk_path == "server.vms.list"
    assert err.url == VMS
    assert err.request_id == "req-9"
    assert err.code == "not_found"
    assert err.attempts == 1
    assert TOKEN not in str(err) and TOKEN not in repr(err.body)
    assert TOKEN.encode() not in pickle.dumps(err)


async def test_error_through_async_client(
    make_async_client: Callable[..., AsyncParspack], respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__regex=r".*/zones/z1/firewalls/access-management.*").mock(
        return_value=httpx.Response(
            403, json={"success": False, "message": "service hasn't access to this action"}
        )
    )
    async with make_async_client() as client:
        with pytest.raises(PlanLimitError) as info:
            await client.request("cdn_index_firewall_rules", zone_uuid="z1")
    assert info.value.hint == HINTS["plan"]
    assert info.value.status == 403


def test_text_and_empty_error_bodies(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=VMS)
    route.mock(return_value=httpx.Response(400, text="Bad things happened"))
    with pytest.raises(BadRequestError) as info:
        make_client().request("server_list_all_vms")
    assert info.value.body == "Bad things happened"
    assert info.value.message == "Bad things happened"

    route.mock(return_value=httpx.Response(401))
    with pytest.raises(AuthenticationError) as auth:
        make_client().request("server_list_all_vms")
    assert auth.value.body is None
    assert auth.value.message == "Unauthorized"


def test_redirect_through_client_is_not_followed(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=VMS).mock(
        return_value=httpx.Response(302, headers={"Location": "https://login.test/"})
    )
    with pytest.raises(APIError) as info:
        make_client().request("server_list_all_vms")
    assert info.value.status == 302
    assert "https://login.test/" in (info.value.hint or "")
    assert route.call_count == 1
