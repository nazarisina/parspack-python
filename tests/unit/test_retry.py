"""Retry policy and the execute loop (DESIGN.md 7.2, 7.3; 9.2 "retry")."""

from __future__ import annotations

import email.utils
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import anyio
import httpx
import pytest
import respx

from parspack import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AsyncParspack,
    Parspack,
    RateLimitError,
    ServerError,
)
from parspack._compat import run_concurrently, run_sequentially
from parspack._operation import Operation, ResponseShape
from parspack._retry import RetryPolicy, backoff_delay, parse_retry_after, retry_class
from parspack._types import RequestOptions
from tests.conftest import Sleeps

BASE = "https://api.test"
URL = f"{BASE}/thing"
ACTIONS = "https://my.parspack.com/cserver/api/public/v1/actions"


def make_op(
    method: str, *, read_only: Optional[bool] = None, billable: bool = False, op_id: str = "t_op"
) -> Operation:
    return Operation(
        id=op_id,
        sdk_path="t.op",
        product="server",
        tag="T",
        method=method,
        path="/thing",
        server=BASE,
        summary="",
        params=(),
        mirrors=(),
        read_only=(method == "GET") if read_only is None else read_only,
        destructive=False,
        billable=billable,
        arg_gate=None,
        deprecated=False,
        pagination=None,
        shape=ResponseShape("unknown"),
        accepts_api_key=None,
    )


# Column of DESIGN.md 7.3 for each kind of operation.
OPS: Dict[str, Tuple[Operation, str]] = {
    "read_only_get": (make_op("GET"), "safe"),
    "mutating_get": (make_op("GET", read_only=False), "unsafe"),
    "put": (make_op("PUT"), "idempotent"),
    "delete": (make_op("DELETE"), "idempotent"),
    "post": (make_op("POST"), "unsafe"),
    "patch": (make_op("PATCH"), "unsafe"),
    "billable_get": (make_op("GET", billable=True), "billable"),
    "billable_put": (make_op("PUT", billable=True), "billable"),
    "billable_delete": (make_op("DELETE", billable=True), "billable"),
    "billable_post": (make_op("POST", billable=True), "billable"),
}
RETRY_STATUSES = {
    "safe": {429, 502, 503, 504},
    "idempotent": {429, 503},
    "unsafe": set(),
    "billable": set(),
}
STATUSES = [429, 503, 502, 504, 500, 400, 401, 404, 409, 422]
STATUS_CASES = [
    (kind, status, status in RETRY_STATUSES[col])
    for kind, (_, col) in OPS.items()
    for status in STATUSES
]

SENT_NOTHING = [httpx.ConnectError, httpx.ConnectTimeout]
MAY_HAVE_SENT = [
    httpx.ReadTimeout,
    httpx.WriteTimeout,
    httpx.PoolTimeout,
    httpx.ReadError,
    httpx.WriteError,
    httpx.RemoteProtocolError,
]
EXC_CASES = [
    (kind, exc, exc in SENT_NOTHING or col == "safe")
    for kind, (_, col) in OPS.items()
    for exc in SENT_NOTHING + MAY_HAVE_SENT
]


def seq(*items: Any) -> Callable[[httpx.Request], httpx.Response]:
    """A respx side effect answering with ``items`` in turn (the last repeats)."""
    queue = list(items)

    def effect(request: httpx.Request) -> httpx.Response:
        item = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(item, type) and issubclass(item, Exception):
            raise item("simulated failure", request=request)
        if isinstance(item, BaseException):
            raise item
        assert isinstance(item, httpx.Response)
        return item

    return effect


def ok() -> httpx.Response:
    return httpx.Response(200, json={"ok": True})


def http_date(offset: float) -> str:
    return email.utils.formatdate(time.time() + offset, usegmt=True)


# =========================================================================== pure policy


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        ("", None),
        ("5", 5.0),
        (" 2.5 ", 2.5),
        ("0", 0.0),
        ("-3", 0.0),
        ("nan", None),
        ("soon", None),
        ("Mon, 99 Foo 2020 00:00:00 GMT", None),
    ],
)
def test_parse_retry_after(value: Optional[str], expected: Optional[float]) -> None:
    assert parse_retry_after(value) == expected


def test_parse_retry_after_http_date() -> None:
    now = 1_700_000_000.0
    date = email.utils.formatdate(now + 42, usegmt=True)
    assert parse_retry_after(date, now=now) == pytest.approx(42.0)
    past = email.utils.formatdate(now - 100, usegmt=True)
    assert parse_retry_after(past, now=now) == 0.0
    # without an explicit clock it uses the wall clock
    assert 15 < (parse_retry_after(http_date(20)) or 0) <= 20


@pytest.mark.parametrize("attempt", [0, 1, 2, 3, 4, 10])
def test_backoff_jitter_bounds(attempt: int) -> None:
    ceiling = min(30.0, 0.5 * 2**attempt)
    low = backoff_delay(attempt, 0.5, 30.0, rng=lambda: 0.0)
    high = backoff_delay(attempt, 0.5, 30.0, rng=lambda: 0.999999)
    assert low == pytest.approx(ceiling / 2)
    assert high == pytest.approx(ceiling, rel=1e-5)
    assert high <= ceiling
    mid = backoff_delay(attempt, 0.5, 30.0, rng=lambda: 0.5)
    assert mid == pytest.approx(0.75 * ceiling)


def test_backoff_capped_by_max_delay() -> None:
    assert backoff_delay(20, 0.5, 30.0, rng=lambda: 1.0) == 30.0
    assert backoff_delay(3, 1.0, 2.0, rng=lambda: 0.0) == 1.0


def test_policy_defaults() -> None:
    policy = RetryPolicy()
    assert (policy.max_retries, policy.base_delay, policy.max_delay) == (3, 0.5, 30.0)


@pytest.mark.parametrize(
    ("op", "billable", "idempotent", "expected"),
    [
        (OPS["read_only_get"][0], False, False, "safe"),
        (OPS["read_only_get"][0], True, False, "billable"),
        (OPS["mutating_get"][0], False, True, "unsafe"),
        (OPS["put"][0], False, False, "idempotent"),
        (OPS["delete"][0], False, False, "idempotent"),
        (OPS["post"][0], False, False, "unsafe"),
        (OPS["post"][0], False, True, "idempotent"),
        (OPS["patch"][0], False, True, "idempotent"),
        (OPS["billable_post"][0], False, True, "billable"),
        (OPS["put"][0], True, False, "billable"),
    ],
)
def test_retry_class(op: Operation, billable: bool, idempotent: bool, expected: str) -> None:
    assert retry_class(op, billable=billable, idempotent=idempotent) == expected


@pytest.mark.parametrize(("kind", "status", "retried"), STATUS_CASES)
def test_policy_on_status_table(kind: str, status: int, retried: bool) -> None:
    policy = RetryPolicy(rng=lambda: 0.0)
    delay = policy.on_status(OPS[kind][0], status, None, 0)
    assert (delay is not None) is retried
    if retried:
        assert delay == 0.25


@pytest.mark.parametrize(("kind", "exc", "retried"), EXC_CASES)
def test_policy_on_exception_table(kind: str, exc: type, retried: bool) -> None:
    policy = RetryPolicy(rng=lambda: 0.0)
    delay = policy.on_exception(OPS[kind][0], exc("x"), 0)
    assert (delay is not None) is retried


def test_policy_billable_flag_from_argument_gate() -> None:
    policy = RetryPolicy()
    put = OPS["put"][0]
    assert policy.on_status(put, 503, None, 0) is not None
    assert policy.on_status(put, 503, None, 0, billable=True) is None
    get = OPS["read_only_get"][0]
    assert policy.on_exception(get, httpx.ReadTimeout("x"), 0, billable=True) is None
    assert policy.on_exception(get, httpx.ConnectError("x"), 0, billable=True) is not None


def test_policy_idempotent_moves_post_to_put_column() -> None:
    policy = RetryPolicy()
    for op in (OPS["post"][0], OPS["patch"][0]):
        assert policy.on_status(op, 503, None, 0) is None
        assert policy.on_status(op, 503, None, 0, idempotent=True) is not None
        assert policy.on_status(op, 429, None, 0, idempotent=True) is not None
        assert policy.on_status(op, 502, None, 0, idempotent=True) is None
        assert policy.on_exception(op, httpx.ReadTimeout("x"), 0, idempotent=True) is None
    # never for billable operations, never for mutating GETs
    assert policy.on_status(OPS["billable_post"][0], 503, None, 0, idempotent=True) is None
    assert policy.on_status(OPS["mutating_get"][0], 503, None, 0, idempotent=True) is None


def test_policy_retry_after() -> None:
    policy = RetryPolicy(max_delay=30.0)
    get = OPS["read_only_get"][0]
    assert policy.on_status(get, 429, 7.0, 0) == 7.0
    assert policy.on_status(get, 429, 30.0, 0) == 30.0
    assert policy.on_status(get, 429, 30.5, 0) is None
    assert policy.on_status(get, 429, 0.0, 0) == 0.0
    # Retry-After does not make a non-retryable status retryable
    assert policy.on_status(OPS["post"][0], 429, 1.0, 0) is None


def test_policy_attempt_limit() -> None:
    policy = RetryPolicy(max_retries=2)
    get = OPS["read_only_get"][0]
    assert policy.on_status(get, 503, None, 1) is not None
    assert policy.on_status(get, 503, None, 2) is None
    assert policy.on_exception(get, httpx.ConnectError("x"), 2) is None
    assert RetryPolicy(max_retries=0).on_status(get, 503, None, 0) is None


def test_policy_ignores_non_transport_exceptions() -> None:
    policy = RetryPolicy()
    assert policy.on_exception(OPS["read_only_get"][0], ValueError("x"), 0) is None


# =========================================================================== transport, sync


def run(client: Parspack, kind: str, options: Optional[RequestOptions] = None) -> Any:
    return client._transport.execute(OPS[kind][0], {}, client.config, options)


async def arun(client: AsyncParspack, kind: str, options: Optional[RequestOptions] = None) -> Any:
    return await client._transport.execute(OPS[kind][0], {}, client.config, options)


@pytest.mark.parametrize(("kind", "status", "retried"), STATUS_CASES)
def test_status_table_sync(
    make_client: Callable[..., Parspack],
    respx_mock: respx.MockRouter,
    sleeps: Sleeps,
    kind: str,
    status: int,
    retried: bool,
) -> None:
    route = respx_mock.route(url=URL).mock(side_effect=seq(httpx.Response(status), ok()))
    client = make_client(allow_billing=True)
    if retried:
        response = run(client, kind)
        assert response.status_code == 200
        assert response.attempts == 2
        assert route.call_count == 2
        assert sleeps.calls == [0.375]
    else:
        with pytest.raises(APIError) as info:
            run(client, kind)
        assert info.value.status == status
        assert info.value.attempts == 1
        assert route.call_count == 1
        assert sleeps.calls == []


@pytest.mark.parametrize(("kind", "status", "retried"), STATUS_CASES)
async def test_status_table_async(
    make_async_client: Callable[..., AsyncParspack],
    respx_mock: respx.MockRouter,
    sleeps: Sleeps,
    kind: str,
    status: int,
    retried: bool,
) -> None:
    route = respx_mock.route(url=URL).mock(side_effect=seq(httpx.Response(status), ok()))
    async with make_async_client(allow_billing=True) as client:
        if retried:
            response = await arun(client, kind)
            assert response.attempts == 2
            assert sleeps.calls == [0.375]
        else:
            with pytest.raises(APIError) as info:
                await arun(client, kind)
            assert info.value.attempts == 1
            assert sleeps.calls == []
    assert route.call_count == (2 if retried else 1)


@pytest.mark.parametrize(("kind", "exc", "retried"), EXC_CASES)
def test_exception_table_sync(
    make_client: Callable[..., Parspack],
    respx_mock: respx.MockRouter,
    sleeps: Sleeps,
    kind: str,
    exc: type,
    retried: bool,
) -> None:
    route = respx_mock.route(url=URL).mock(side_effect=seq(exc, ok()))
    client = make_client(allow_billing=True)
    if retried:
        assert run(client, kind).attempts == 2
        assert sleeps.calls == [0.375]
    else:
        expected = (
            APITimeoutError if issubclass(exc, httpx.TimeoutException) else APIConnectionError
        )
        with pytest.raises(expected) as info:
            run(client, kind)
        assert type(info.value) is expected
        assert isinstance(info.value.__cause__, exc)
        assert info.value.attempts == 1
        assert info.value.operation_id == "t_op"
        assert info.value.url == URL
        assert sleeps.calls == []
    assert route.call_count == (2 if retried else 1)


@pytest.mark.parametrize(("kind", "exc", "retried"), EXC_CASES)
async def test_exception_table_async(
    make_async_client: Callable[..., AsyncParspack],
    respx_mock: respx.MockRouter,
    sleeps: Sleeps,
    kind: str,
    exc: type,
    retried: bool,
) -> None:
    route = respx_mock.route(url=URL).mock(side_effect=seq(exc, ok()))
    async with make_async_client(allow_billing=True) as client:
        if retried:
            assert (await arun(client, kind)).attempts == 2
        else:
            with pytest.raises(APIConnectionError):
                await arun(client, kind)
    assert route.call_count == (2 if retried else 1)


# --------------------------------------------------------------------------- attempts & delays


def test_attempt_count_and_backoff_sequence_sync(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter, sleeps: Sleeps
) -> None:
    route = respx_mock.get(url__startswith=ACTIONS).mock(return_value=httpx.Response(503))
    with pytest.raises(ServerError) as info:
        make_client().request("server_list_actions")
    assert route.call_count == 4
    assert info.value.attempts == 4
    assert sleeps.calls == [0.375, 0.75, 1.5]


async def test_attempt_count_and_backoff_sequence_async(
    make_async_client: Callable[..., AsyncParspack], respx_mock: respx.MockRouter, sleeps: Sleeps
) -> None:
    route = respx_mock.get(url__startswith=ACTIONS).mock(return_value=httpx.Response(503))
    async with make_async_client() as client:
        with pytest.raises(ServerError) as info:
            await client.request("server.actions.list")
    assert route.call_count == 4
    assert info.value.attempts == 4
    assert sleeps.calls == [0.375, 0.75, 1.5]


def test_persistent_connection_error(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter, sleeps: Sleeps
) -> None:
    respx_mock.get(url__startswith=ACTIONS).mock(side_effect=httpx.ConnectError("refused"))
    with pytest.raises(APIConnectionError) as info:
        make_client().request("server_list_actions")
    assert type(info.value) is APIConnectionError
    assert info.value.attempts == 4
    assert len(sleeps.calls) == 3
    text = str(info.value)
    assert "after 4 attempts" in text
    assert "Check the network" in text
    assert "may still have been applied" not in text  # read-only GET


def test_connect_timeout_final_is_timeout_error(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    respx_mock.post(url__regex=r".*/firewalls/1/vms").mock(side_effect=httpx.ConnectTimeout("t"))
    with pytest.raises(APITimeoutError) as info:
        make_client(max_retries=1).request("server_add_vms_to_a_firewall", firewall_id=1)
    assert info.value.attempts == 2
    assert "did not answer in time" in str(info.value)
    assert "may still have been applied" in str(info.value)


def test_read_timeout_on_post_is_not_retried(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter, sleeps: Sleeps
) -> None:
    route = respx_mock.post(url__regex=r".*/firewalls/1/vms").mock(
        side_effect=httpx.ReadTimeout("")
    )
    with pytest.raises(APITimeoutError) as info:
        make_client().request("server_add_vms_to_a_firewall", firewall_id=1)
    assert route.call_count == 1
    assert sleeps.calls == []
    assert "ReadTimeout" in str(info.value)  # empty exception text falls back to the type name


@pytest.mark.parametrize("value", [0, 2])
def test_max_retries_client_option(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter, value: int
) -> None:
    route = respx_mock.get(url__startswith=ACTIONS).mock(return_value=httpx.Response(429))
    with pytest.raises(RateLimitError) as info:
        make_client(max_retries=value).request("server_list_actions")
    assert route.call_count == value + 1
    assert info.value.attempts == value + 1


def test_max_retries_request_option(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=ACTIONS).mock(return_value=httpx.Response(503))
    with pytest.raises(ServerError):
        make_client().request("server_list_actions", request_options={"max_retries": 1})
    assert route.call_count == 2


def test_jitter_with_injected_rng(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter, sleeps: Sleeps
) -> None:
    respx_mock.get(url__startswith=ACTIONS).mock(return_value=httpx.Response(503))
    values = iter([0.0, 0.999, 0.0, 0.999, 0.25])
    client = make_client(_rng=lambda: next(values), max_retries=4, retry_max_delay=1.0)
    with pytest.raises(ServerError):
        client.request("server_list_actions")
    # ceilings: 0.5, 1.0, 1.0 (capped), 1.0 (capped)
    assert sleeps.calls == pytest.approx([0.25, 0.99950, 0.5, 0.9995])
    for delay, ceiling in zip(sleeps.calls, [0.5, 1.0, 1.0, 1.0]):
        assert ceiling / 2 <= delay <= ceiling


# --------------------------------------------------------------------------- Retry-After


def test_retry_after_seconds(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter, sleeps: Sleeps
) -> None:
    respx_mock.get(url__startswith=ACTIONS).mock(
        side_effect=seq(httpx.Response(429, headers={"Retry-After": "7"}), ok())
    )
    assert make_client().request("server_list_actions").attempts == 2
    assert sleeps.calls == [7.0]


async def test_retry_after_http_date_async(
    make_async_client: Callable[..., AsyncParspack], respx_mock: respx.MockRouter, sleeps: Sleeps
) -> None:
    respx_mock.get(url__startswith=ACTIONS).mock(
        side_effect=seq(httpx.Response(503, headers={"Retry-After": http_date(20)}), ok())
    )
    async with make_async_client() as client:
        assert (await client.request("server_list_actions")).attempts == 2
    assert len(sleeps.calls) == 1
    assert 15 < sleeps.calls[0] <= 20


@pytest.mark.parametrize("header", ["120", None])
def test_retry_after_above_cap_is_not_retried(
    make_client: Callable[..., Parspack],
    respx_mock: respx.MockRouter,
    sleeps: Sleeps,
    header: Optional[str],
) -> None:
    value = header or http_date(300)
    route = respx_mock.get(url__startswith=ACTIONS).mock(
        return_value=httpx.Response(429, headers={"Retry-After": value}, json={"message": "slow"})
    )
    with pytest.raises(RateLimitError) as info:
        make_client().request("server_list_actions")
    assert route.call_count == 1
    assert sleeps.calls == []
    assert info.value.retry_after is not None
    assert info.value.retry_after > 30
    if header:
        assert info.value.retry_after == 120.0


def test_retry_after_cap_follows_retry_max_delay(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter, sleeps: Sleeps
) -> None:
    respx_mock.get(url__startswith=ACTIONS).mock(
        side_effect=seq(httpx.Response(429, headers={"Retry-After": "45"}), ok())
    )
    make_client(retry_max_delay=60).request("server_list_actions")
    assert sleeps.calls == [45.0]


# --------------------------------------------------------------------------- idempotent & billable


def test_idempotent_request_option_sync(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter, sleeps: Sleeps
) -> None:
    route = respx_mock.post(url__regex=r".*/firewalls/1/vms").mock(
        side_effect=seq(httpx.Response(503), httpx.Response(503), httpx.Response(204))
    )
    client = make_client()
    with pytest.raises(ServerError):
        client.request("server_add_vms_to_a_firewall", firewall_id=1)
    assert route.call_count == 1
    response = client.request(
        "server_add_vms_to_a_firewall", firewall_id=1, request_options={"idempotent": True}
    )
    assert response.status_code == 204
    assert response.attempts == 2


async def test_idempotent_request_option_async(
    make_async_client: Callable[..., AsyncParspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.post(url__regex=r".*/firewalls/1/vms").mock(
        side_effect=seq(httpx.Response(429), httpx.Response(204))
    )
    async with make_async_client() as client:
        response = await client.request(
            "server_add_vms_to_a_firewall", firewall_id=1, request_options={"idempotent": True}
        )
    assert response.attempts == 2
    assert route.call_count == 2


@pytest.mark.parametrize("idempotent", [False, True])
def test_billable_never_retried_on_status(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter, idempotent: bool
) -> None:
    route = respx_mock.post(url__regex=r".*/reserved_ips$").mock(return_value=httpx.Response(503))
    with pytest.raises(ServerError):
        make_client(allow_billing=True).request(
            "server_create_new_reserved_ip", request_options={"idempotent": idempotent}
        )
    assert route.call_count == 1


def test_argument_gated_billable_never_retried(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.post(url__regex=r".*/vms/5/actions$").mock(return_value=httpx.Response(429))
    client = make_client(allow_billing=True)
    with pytest.raises(RateLimitError):
        client.request(
            "server_initiate_a_vm_action",
            id=5,
            type=" Resize ",
            request_options={"idempotent": True},
        )
    assert route.call_count == 1
    # a non-billable action type of the same operation is retried when marked idempotent
    with pytest.raises(RateLimitError):
        client.request(
            "server_initiate_a_vm_action", id=5, type="reboot", request_options={"idempotent": True}
        )
    assert route.call_count == 1 + 4


def test_billable_retried_on_connect_error(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.post(url__regex=r".*/reserved_ips$").mock(
        side_effect=seq(httpx.ConnectError, httpx.Response(201, json={"reserved_ip": {}}))
    )
    response = make_client(allow_billing=True).request("server_create_new_reserved_ip")
    assert response.attempts == 2
    assert route.call_count == 2


def test_mutating_get_not_retried(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__regex=r".*/hosts/3/cms/find-user-cms$").mock(
        return_value=httpx.Response(503)
    )
    with pytest.raises(ServerError):
        make_client().request("hosting_find_user_cms", host_id=3)
    assert route.call_count == 1


# --------------------------------------------------------------------------- raw calls


def test_raw_calls_retry_only_connection_errors(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter, sleeps: Sleeps
) -> None:
    route = respx_mock.get(url__startswith=ACTIONS).mock(
        side_effect=seq(httpx.ConnectError, httpx.Response(503))
    )
    client = make_client()
    with pytest.raises(ServerError) as info:
        client.raw.get("/api/public/v1/actions", product="server")
    assert route.call_count == 2  # connect error retried, 503 not (idempotency unknown)
    assert info.value.attempts == 2

    route.side_effect = seq(httpx.ReadTimeout)
    with pytest.raises(APITimeoutError) as timeout:
        client.raw.get("/api/public/v1/actions", product="server")
    assert route.call_count == 3
    assert str(timeout.value).startswith(f"GET {ACTIONS}: the API did not answer")

    route.side_effect = seq(httpx.ConnectError)
    with pytest.raises(APIConnectionError):
        make_client(max_retries=1).raw.get("/api/public/v1/actions", product="server")
    assert route.call_count == 5


async def test_raw_calls_async(
    make_async_client: Callable[..., AsyncParspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=ACTIONS).mock(
        side_effect=seq(httpx.ConnectTimeout, httpx.Response(200, json={"actions": []}))
    )
    async with make_async_client() as client:
        response = await client.raw.get("/api/public/v1/actions", product="server")
    assert response.attempts == 2
    assert response.operation is None
    assert route.call_count == 2


# --------------------------------------------------------------------------- timeouts


@pytest.mark.parametrize(
    ("option", "expected"),
    [
        (None, {"connect": 10.0, "read": 30.0, "write": 30.0, "pool": 30.0}),
        (5, {"connect": 5.0, "read": 5.0, "write": 5.0, "pool": 5.0}),
        (httpx.Timeout(3.0, read=9.0), {"connect": 3.0, "read": 9.0, "write": 3.0, "pool": 3.0}),
    ],
)
def test_timeout_per_request(
    make_client: Callable[..., Parspack],
    respx_mock: respx.MockRouter,
    option: Any,
    expected: Dict[str, float],
) -> None:
    route = respx_mock.get(url__startswith=ACTIONS).mock(return_value=ok())
    options: RequestOptions = {} if option is None else {"timeout": option}
    make_client().request("server_list_actions", request_options=options)
    assert route.calls.last.request.extensions["timeout"] == expected


async def test_timeout_per_request_async(
    make_async_client: Callable[..., AsyncParspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=ACTIONS).mock(return_value=ok())
    async with make_async_client() as client:
        await client.request("server_list_actions", request_options={"timeout": 2})
        assert route.calls.last.request.extensions["timeout"]["read"] == 2.0
        await client.request(
            "server_list_actions", request_options={"timeout": httpx.Timeout(1.0, connect=4.0)}
        )
        assert route.calls.last.request.extensions["timeout"]["connect"] == 4.0
        await client.raw.get("/api/public/v1/actions", product="server", timeout=7)
        assert route.calls.last.request.extensions["timeout"]["pool"] == 7.0


async def test_raw_status_and_read_timeout_not_retried_async(
    make_async_client: Callable[..., AsyncParspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=ACTIONS).mock(return_value=httpx.Response(503))
    async with make_async_client() as client:
        with pytest.raises(ServerError):
            await client.raw.get("/api/public/v1/actions", product="server")
        assert route.call_count == 1
        route.mock(side_effect=httpx.ReadTimeout("slow"))
        with pytest.raises(APITimeoutError):
            await client.raw.get("/api/public/v1/actions", product="server")
        assert route.call_count == 2


# --------------------------------------------------------------------------- connection pool ownership


def test_sync_client_closes_only_its_own_pool(make_client: Callable[..., Parspack]) -> None:
    with make_client() as owned:
        assert not owned._transport.http.is_closed
    assert owned._transport.http.is_closed

    injected = httpx.Client()
    client = make_client(http_client=injected)
    client.close()
    assert not injected.is_closed
    client._transport.close()  # the transport never closes a pool it does not own
    assert not injected.is_closed
    injected.close()


async def test_async_client_closes_only_its_own_pool(
    make_async_client: Callable[..., AsyncParspack],
) -> None:
    async with make_async_client() as owned:
        assert not owned._transport.http.is_closed
    assert owned._transport.http.is_closed

    injected = httpx.AsyncClient()
    client = make_async_client(http_client=injected)
    await client.aclose()
    await client._transport.aclose()
    assert not injected.is_closed
    await injected.aclose()


def test_headers_for_log_in_both_transports() -> None:
    from parspack._async.transport import headers_for_log as async_headers
    from parspack._sync.transport import headers_for_log as sync_headers

    headers = {"Authorization": "Bearer x", "Accept-Language": "en", "namespace": "n"}
    assert (
        sync_headers(headers)
        == async_headers(headers)
        == {"Accept-Language": "en", "namespace": "n"}
    )


def test_operation_helpers() -> None:
    from parspack import OPERATIONS

    assert OPERATIONS["server_list_all_vms"].is_list
    assert not OPERATIONS["server_add_vms_to_a_firewall"].is_list
    op = OPERATIONS["server_retrieve_an_action"]
    assert op.params_by_name["action_id"] is op.params_by_name["actionId"]
    assert op.normalize_args({"action_id": 1, "x": None, "extra": 2}) == {"actionId": 1, "extra": 2}


# --------------------------------------------------------------------------- _compat


async def test_run_concurrently_keeps_input_order() -> None:
    started: List[int] = []

    def thunk(i: int, delay: float) -> Callable[[], Any]:
        async def run() -> int:
            started.append(i)
            await anyio.sleep(delay)
            return i * 10

        return run

    results = await run_concurrently([thunk(0, 0.03), thunk(1, 0.0), thunk(2, 0.01)])
    assert results == [0, 10, 20]
    assert sorted(started) == [0, 1, 2]
    assert await run_concurrently([]) == []


async def test_run_concurrently_runs_at_the_same_time() -> None:
    gate = anyio.Event()
    seen: List[str] = []

    async def waiter() -> str:
        await gate.wait()
        seen.append("waiter")
        return "w"

    async def opener() -> str:
        gate.set()
        seen.append("opener")
        return "o"

    with anyio.fail_after(2):
        assert await run_concurrently([waiter, opener]) == ["w", "o"]
    assert seen == ["opener", "waiter"]


def test_run_sequentially() -> None:
    order: List[int] = []

    def thunk(i: int) -> Callable[[], int]:
        def run() -> int:
            order.append(i)
            return i + 1

        return run

    assert run_sequentially([thunk(2), thunk(0), thunk(1)]) == [3, 1, 2]
    assert order == [2, 0, 1]
    assert run_sequentially([]) == []
