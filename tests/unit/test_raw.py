"""``client.raw`` (DESIGN.md 6.4, 9.2 "raw")."""

from __future__ import annotations

import json
from typing import Any, Callable

import httpx
import pytest
import respx

from parspack import (
    APIConnectionError,
    APIError,
    AsyncParspack,
    InvalidRequestError,
    Parspack,
    SafetyError,
)
from parspack._async.raw import match_operation, resolve_target
from parspack._config import resolve_config
from tests.conftest import TOKEN

SERVER = "https://my.parspack.com/cserver"
CDN = "https://my.parspack.com/cdnapi"
PAAS = "https://my.parspack.com/api/paas"


def ok(json_body: Any = None) -> httpx.Response:
    return httpx.Response(200, json=json_body if json_body is not None else {"ok": True})


# ----------------------------------------------------------------------- origin


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.example/api/public/v1/sizes",
        "https://my.parspack.com.evil.example/cserver/api",
        "https://my.parspack.com:8443/cserver/api",
        "http://my.parspack.com/cserver/api",
        "ftp://my.parspack.com/cserver",
    ],
)
def test_unknown_origin_refused(
    url: str, respx_mock: respx.MockRouter, make_client: Callable[..., Parspack]
) -> None:
    client = make_client()
    with pytest.raises(InvalidRequestError, match="never sent to another origin"):
        client.raw.get(url)
    assert respx_mock.calls.call_count == 0


def test_absolute_url_selects_product(
    respx_mock: respx.MockRouter, make_client: Callable[..., Parspack]
) -> None:
    route = respx_mock.get(f"{SERVER}/api/public/v1/sizes").mock(return_value=ok())
    client = make_client(product_tokens={"cdn": "cdn-token-xyz"})
    response = client.raw.get(f"{SERVER}/api/public/v1/sizes")
    assert response.status_code == 200
    assert response.operation is None
    assert route.calls.last.request.headers["authorization"] == f"Bearer {TOKEN}"
    cdn_route = respx_mock.get(f"{CDN}/x").mock(return_value=ok())
    client.raw.get(f"{CDN}/x")
    assert cdn_route.calls.last.request.headers["authorization"] == "Bearer cdn-token-xyz"


def test_absolute_url_must_match_given_product(make_client: Callable[..., Parspack]) -> None:
    with pytest.raises(InvalidRequestError):
        make_client().raw.get(f"{CDN}/x", product="server")


def test_base_url_override(
    respx_mock: respx.MockRouter, make_client: Callable[..., Parspack]
) -> None:
    route = respx_mock.get("http://localhost:9000/srv/ping").mock(return_value=ok())
    client = make_client(base_urls={"server": "http://localhost:9000/srv/"})
    client.raw.get("http://localhost:9000/srv/ping")
    client.raw.get("ping", product="server")
    assert route.call_count == 2
    # The default server URL now falls under the domain product's base (my.parspack.com).
    assert resolve_target(client.config, f"{SERVER}/x", None)[0] == "domain"
    only_server = make_client(base_urls={"server": "http://localhost:9000/srv"}, products=None)
    with pytest.raises(InvalidRequestError):
        only_server.raw.get(f"{SERVER}/x", product="server")


def test_resolve_target() -> None:
    config = resolve_config(token="t", environ={})
    assert resolve_target(config, SERVER, None) == ("server", SERVER, "/")
    assert resolve_target(config, "x/y", "cdn") == ("cdn", CDN, "/x/y")
    assert resolve_target(config, f"{PAAS}/v", None) == ("paas", PAAS, "/v")
    # Longest base wins; my.parspack.com itself is the domain product's base.
    domain = "https://my.parspack.com"
    assert resolve_target(config, f"{domain}/cserverX", None) == ("domain", domain, "/cserverX")
    with pytest.raises(InvalidRequestError, match="needs product="):
        resolve_target(config, "/x", None)
    with pytest.raises(InvalidRequestError, match="Unknown product"):
        resolve_target(config, "/x", "nope")


def test_json_must_be_object(make_client: Callable[..., Parspack]) -> None:
    with pytest.raises(InvalidRequestError, match="JSON object"):
        make_client().raw.post("/x", product="cdn", json=[1, 2])


# ----------------------------------------------------------------------- classification


def test_match_operation() -> None:
    assert match_operation("server", "POST", "/api/public/v1/vms").id == "server_create_a_new_vm"
    assert match_operation("server", "GET", "/api/public/v1/vms/").id == "server_list_all_vms"
    assert match_operation("server", "GET", "/api/public/v1/vms/abc").id == (
        "server_retrieve_an_existing_vm"
    )
    assert match_operation("server", "DELETE", "/api/public/v1/vms/abc").id == (
        "server_destroy_an_existing_vm"
    )
    assert match_operation("cdn", "POST", "/api/public/v1/vms") is None
    assert match_operation("server", "GET", "/nothing/here") is None


def test_billable_post_blocked(
    respx_mock: respx.MockRouter, make_client: Callable[..., Parspack]
) -> None:
    client = make_client()
    with pytest.raises(SafetyError) as info:
        client.raw.post("/api/public/v1/vms", product="server", json={"region": "r"})
    assert info.value.reason == "billable"
    assert info.value.operation_id == "server_create_a_new_vm"
    assert respx_mock.calls.call_count == 0


def test_matched_operation_uses_argument_gate(
    respx_mock: respx.MockRouter, make_client: Callable[..., Parspack]
) -> None:
    route = respx_mock.post(f"{SERVER}/api/public/v1/vms/1/actions").mock(return_value=ok())
    client = make_client()
    with pytest.raises(SafetyError) as info:
        client.raw.post("/api/public/v1/vms/1/actions", product="server", json={"type": "Rebuild"})
    assert info.value.reason == "destructive"
    with pytest.raises(SafetyError):
        client.raw.post(
            "/api/public/v1/vms/1/actions", product="server", params={"type": "snapshot"}
        )
    client.raw.post("/api/public/v1/vms/1/actions", product="server", json={"type": "reboot"})
    assert route.call_count == 1


def test_matched_operation_deny_list(make_client: Callable[..., Parspack]) -> None:
    client = make_client(deny_operations=["server.vms.*"])
    with pytest.raises(SafetyError) as info:
        client.raw.get("/api/public/v1/vms", product="server")
    assert info.value.reason == "denied"


def test_unknown_delete_needs_allow_destructive(
    respx_mock: respx.MockRouter, make_client: Callable[..., Parspack]
) -> None:
    route = respx_mock.delete(f"{CDN}/unknown/thing").mock(return_value=httpx.Response(204))
    with pytest.raises(SafetyError) as info:
        make_client().raw.delete("/unknown/thing", product="cdn")
    assert info.value.reason == "destructive"
    assert info.value.operation_id is None
    assert info.value.risk == {"read_only": False, "destructive": True, "billable": False}
    assert "allow_destructive=True" in str(info.value)
    assert route.call_count == 0
    response = make_client(allow_destructive=True).raw.delete("/unknown/thing", product="cdn")
    assert response.status_code == 204
    assert route.calls.last.request.content == b""


def test_unknown_write_allowed_by_default(
    respx_mock: respx.MockRouter, make_client: Callable[..., Parspack]
) -> None:
    route = respx_mock.route(host="my.parspack.com").mock(return_value=ok())
    client = make_client()
    client.raw.post("/unknown", product="cdn")
    client.raw.put("/unknown", product="cdn", json={"a": 1})
    client.raw.patch("/unknown", product="cdn", json={"b": None})
    requests = [c.request for c in route.calls]
    assert [r.method for r in requests] == ["POST", "PUT", "PATCH"]
    assert json.loads(requests[0].content) == {}
    assert json.loads(requests[1].content) == {"a": 1}
    assert json.loads(requests[2].content) == {"b": None}
    assert all(r.headers["content-type"] == "application/json" for r in requests)


def test_read_only(respx_mock: respx.MockRouter, make_client: Callable[..., Parspack]) -> None:
    route = respx_mock.route(host="my.parspack.com").mock(return_value=ok())
    client = make_client(read_only=True, allow_destructive=True)
    client.raw.get("/unknown", product="cdn")
    client.raw.get("/api/public/v1/vms", product="server")
    for call in (
        lambda: client.raw.post("/unknown", product="cdn"),
        lambda: client.raw.delete("/unknown", product="cdn"),
        lambda: client.raw.post("/api/public/v1/ssh_keys", product="server"),
    ):
        with pytest.raises(SafetyError) as info:
            call()
        assert info.value.reason == "read_only"
    assert route.call_count == 2


def test_product_disabled(
    respx_mock: respx.MockRouter, make_client: Callable[..., Parspack]
) -> None:
    client = make_client(products=["server"])
    with pytest.raises(SafetyError) as info:
        client.raw.get("/unknown", product="cdn")
    assert info.value.reason == "product_disabled"
    with pytest.raises(SafetyError) as info:
        client.raw.get("/external/api/v1/zones", product="cdn")
    assert info.value.reason == "product_disabled"
    assert respx_mock.calls.call_count == 0


# ----------------------------------------------------------------------- request building


def test_headers_params_and_credentials(
    respx_mock: respx.MockRouter, make_client: Callable[..., Parspack]
) -> None:
    route = respx_mock.route(host="my.parspack.com").mock(return_value=ok())
    client = make_client(lang="fa", paas_api_key="paas-key-abcdef")
    client.raw.get(
        "/v?x=1",
        product="paas",
        params={"tags": ["a", "b"], "on": True, "skip": None},
        headers={"X-Trace": 5},  # type: ignore[dict-item]
        timeout=3,
    )
    request = route.calls.last.request
    assert request.headers["x-api-key"] == "paas-key-abcdef"
    assert "authorization" not in request.headers
    assert request.headers["accept"] == "application/json"
    assert request.headers["accept-language"] == "fa"
    assert request.headers["x-trace"] == "5"
    assert "parspack-python/" in request.headers["user-agent"]
    assert "content-type" not in request.headers
    assert request.content == b""
    assert list(request.url.params.multi_items()) == [
        ("x", "1"),
        ("tags[]", "a"),
        ("tags[]", "b"),
        ("on", "1"),
    ]


@pytest.mark.parametrize("name", ["Authorization", "x-api-key", "X-API-KEY"])
def test_protected_headers(name: str, make_client: Callable[..., Parspack]) -> None:
    with pytest.raises(InvalidRequestError, match="cannot set"):
        make_client().raw.get("/x", product="cdn", headers={name: "v"})


def test_missing_credentials(
    respx_mock: respx.MockRouter, make_client: Callable[..., Parspack]
) -> None:
    from parspack import MissingTokenError

    with pytest.raises(MissingTokenError):
        make_client(token=None, trust_env=False).raw.get("/x", product="cdn")
    assert respx_mock.calls.call_count == 0


def test_no_retry_on_status(
    respx_mock: respx.MockRouter, make_client: Callable[..., Parspack]
) -> None:
    route = respx_mock.get(f"{CDN}/flaky").mock(
        return_value=httpx.Response(503, json={"message": "down"})
    )
    with pytest.raises(APIError) as info:
        make_client().raw.get("/flaky", product="cdn")
    assert info.value.status == 503
    assert route.call_count == 1
    # Even a matched read-only operation is not retried through raw.
    listed = respx_mock.get(f"{SERVER}/api/public/v1/vms").mock(return_value=httpx.Response(503))
    with pytest.raises(APIError):
        make_client().raw.get("/api/public/v1/vms", product="server")
    assert listed.call_count == 1


def test_retry_on_connection_error(
    respx_mock: respx.MockRouter, make_client: Callable[..., Parspack], sleeps: Any
) -> None:
    route = respx_mock.post(f"{CDN}/x").mock(
        side_effect=[httpx.ConnectError("refused"), ok({"done": 1})]
    )
    response = make_client().raw.post("/x", product="cdn", json={"a": 1})
    assert response.json() == {"done": 1}
    assert response.attempts == 2
    assert route.call_count == 2
    assert len(sleeps.calls) == 1


def test_no_retry_on_read_error(
    respx_mock: respx.MockRouter, make_client: Callable[..., Parspack]
) -> None:
    route = respx_mock.get(f"{CDN}/x").mock(side_effect=httpx.ReadError("reset"))
    with pytest.raises(APIConnectionError):
        make_client().raw.get("/x", product="cdn")
    assert route.call_count == 1


def test_connection_retries_exhausted(
    respx_mock: respx.MockRouter, make_client: Callable[..., Parspack]
) -> None:
    route = respx_mock.get(f"{CDN}/x").mock(side_effect=httpx.ConnectError("refused"))
    with pytest.raises(APIConnectionError) as info:
        make_client(max_retries=2).raw.get("/x", product="cdn")
    assert route.call_count == 3
    assert TOKEN not in str(info.value)


# ----------------------------------------------------------------------- async


async def test_async_raw_methods(
    respx_mock: respx.MockRouter, make_async_client: Callable[..., AsyncParspack]
) -> None:
    route = respx_mock.route(host="my.parspack.com").mock(return_value=ok())
    async with make_async_client(allow_destructive=True) as client:
        assert client.raw is client.raw
        await client.raw.get("/a", product="cdn", params={"p": 1})
        await client.raw.post("/a", product="cdn", json={"x": 1})
        await client.raw.put("/a", product="cdn", headers={"X-Req": "7"})
        await client.raw.patch("/a", product="cdn")
        await client.raw.delete("/a", product="cdn", json={"y": 2})
        response = await client.raw.request("get", f"{CDN}/b")
        assert response.operation is None
        with pytest.raises(SafetyError):
            await client.raw.post("/api/public/v1/vms", product="server")
        with pytest.raises(InvalidRequestError):
            await client.raw.get("https://evil.example/")
    methods = [c.request.method for c in route.calls]
    assert methods == ["GET", "POST", "PUT", "PATCH", "DELETE", "GET"]
    assert json.loads(route.calls[4].request.content) == {"y": 2}
    assert route.calls[2].request.headers["x-req"] == "7"
    assert route.calls[0].request.url.params["p"] == "1"


async def test_async_raw_connection_retry(
    respx_mock: respx.MockRouter, make_async_client: Callable[..., AsyncParspack]
) -> None:
    route = respx_mock.get(f"{CDN}/x").mock(side_effect=[httpx.ConnectTimeout("t"), ok()])
    async with make_async_client() as client:
        response = await client.raw.get("/x", product="cdn")
    assert response.attempts == 2
    assert route.call_count == 2


def test_sync_raw_request_method(
    respx_mock: respx.MockRouter, make_client: Callable[..., Parspack]
) -> None:
    route = respx_mock.route(host="my.parspack.com").mock(return_value=ok())
    client = make_client()
    assert client.raw is client.raw
    client.raw.request("options", "/x", product="cdn")
    assert route.calls.last.request.method == "OPTIONS"
    with pytest.raises(InvalidRequestError, match="Unknown product"):
        client.raw.get("/x", product="nope")
    with pytest.raises(InvalidRequestError, match="needs product="):
        client.raw.get("/x")


async def test_async_raw_gates_and_validation(
    respx_mock: respx.MockRouter, make_async_client: Callable[..., AsyncParspack]
) -> None:
    async with make_async_client(products=["cdn"]) as client:
        with pytest.raises(SafetyError) as info:
            await client.raw.get("/unknown", product="server")
        assert info.value.reason == "product_disabled"
        with pytest.raises(SafetyError) as info:
            await client.raw.delete("/unknown", product="cdn")
        assert info.value.reason == "destructive"
        with pytest.raises(InvalidRequestError, match="JSON object"):
            await client.raw.put("/unknown", product="cdn", json="text")
        with pytest.raises(InvalidRequestError, match="cannot set"):
            await client.raw.get("/unknown", product="cdn", headers={"authorization": "x"})
    async with make_async_client(read_only=True) as client:
        with pytest.raises(SafetyError) as info:
            await client.raw.patch("/unknown", product="cdn")
        assert info.value.reason == "read_only"
    assert respx_mock.calls.call_count == 0
