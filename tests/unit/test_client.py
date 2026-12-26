"""Client construction, lifecycle and escape hatches (DESIGN.md 6.1, 6.4, 9.2 "client")."""

from __future__ import annotations

import pickle
from types import MappingProxyType
from typing import Any, Callable

import httpx
import pytest
import respx

from parspack import (
    OPERATIONS,
    Ack,
    APIError,
    APIResponse,
    AsyncPaginator,
    AsyncParspack,
    ConfigError,
    InvalidRequestError,
    MissingTokenError,
    Page,
    Paginator,
    Parspack,
    PreparedRequest,
)
from parspack._async.client import lookup_operation
from tests.conftest import TOKEN
from tests.fake_api import FakeAPI
from tests.helpers._shared import fresh_fake

SERVER = "https://my.parspack.com/cserver"


@pytest.fixture
def api(respx_mock: respx.MockRouter) -> FakeAPI:
    return fresh_fake(respx_mock)


# ----------------------------------------------------------------------- lifecycle


def test_sync_context_manager_closes_owned_client(make_client: Callable[..., Parspack]) -> None:
    with make_client() as client:
        http = client._transport.http
        assert not http.is_closed
    assert http.is_closed


def test_sync_injected_client_not_closed(make_client: Callable[..., Parspack]) -> None:
    http = httpx.Client()
    try:
        with make_client(http_client=http) as client:
            assert client._transport.http is http
        assert not http.is_closed
    finally:
        http.close()


def test_sync_with_options_clone_does_not_close(make_client: Callable[..., Parspack]) -> None:
    client = make_client()
    clone = client.with_options(lang="fa")
    assert clone._transport is client._transport
    clone.close()
    assert not client._transport.http.is_closed
    client.close()
    assert client._transport.http.is_closed


async def test_async_context_manager_closes_owned_client(
    make_async_client: Callable[..., AsyncParspack],
) -> None:
    async with make_async_client() as client:
        http = client._transport.http
        assert not http.is_closed
        clone = client.with_options(read_only=True)
        await clone.aclose()
        assert not http.is_closed
    assert http.is_closed


async def test_async_injected_client_not_closed(
    make_async_client: Callable[..., AsyncParspack],
) -> None:
    http = httpx.AsyncClient()
    try:
        async with make_async_client(http_client=http) as client:
            assert client._transport.http is http
        assert not http.is_closed
    finally:
        await http.aclose()


def test_proxy_and_http_client_conflict() -> None:
    http = httpx.Client()
    try:
        with pytest.raises(ConfigError, match="proxy"):
            Parspack(token=TOKEN, proxy="http://proxy.local:3128", http_client=http)
    finally:
        http.close()


async def test_async_proxy_and_http_client_conflict() -> None:
    http = httpx.AsyncClient()
    try:
        with pytest.raises(ConfigError, match="proxy"):
            AsyncParspack(token=TOKEN, proxy="http://proxy.local:3128", http_client=http)
    finally:
        await http.aclose()


def test_owned_client_settings(make_client: Callable[..., Parspack]) -> None:
    client = make_client(timeout=7, proxy="http://proxy.local:3128")
    http = client._transport.http
    assert http.follow_redirects is False
    assert http.timeout == httpx.Timeout(7.0)
    client.close()


def test_missing_token_not_an_error_at_construction(respx_mock: respx.MockRouter) -> None:
    client = Parspack(trust_env=False)
    assert "token=None" in repr(client)
    with pytest.raises(MissingTokenError):
        client.request("server_list_all_vms")
    assert respx_mock.calls.call_count == 0


# ----------------------------------------------------------------------- redirects


def test_redirect_not_followed(
    respx_mock: respx.MockRouter, make_client: Callable[..., Parspack]
) -> None:
    route = respx_mock.get(f"{SERVER}/api/public/v1/vms").mock(
        return_value=httpx.Response(302, headers={"location": "https://evil.example/steal"})
    )
    with pytest.raises(APIError) as info:
        make_client().server.vms.list()
    assert info.value.status == 302
    assert route.call_count == 1


def test_redirect_not_followed_with_injected_client(
    respx_mock: respx.MockRouter, make_client: Callable[..., Parspack]
) -> None:
    respx_mock.get(f"{SERVER}/api/public/v1/vms").mock(
        return_value=httpx.Response(301, headers={"location": "https://evil.example/"})
    )
    http = httpx.Client(follow_redirects=True)
    try:
        with pytest.raises(APIError):
            make_client(http_client=http).server.vms.list()
    finally:
        http.close()


async def test_async_redirect_not_followed(
    respx_mock: respx.MockRouter, make_async_client: Callable[..., AsyncParspack]
) -> None:
    respx_mock.get(f"{SERVER}/api/public/v1/vms").mock(
        return_value=httpx.Response(302, headers={"location": "https://evil.example/"})
    )
    async with make_async_client() as client:
        with pytest.raises(APIError) as info:
            await client.server.vms.list()
    assert info.value.status == 302


# ----------------------------------------------------------------------- repr


def test_repr_masks_token(make_client: Callable[..., Parspack]) -> None:
    client = make_client(allow_destructive=True, allow_billing=True, read_only=True)
    text = repr(client)
    assert TOKEN not in text
    assert text == (
        "Parspack(token=tok_…cdef, source=argument, read_only=True, allow_destructive=True, "
        "allow_billing=True)"
    )
    assert TOKEN not in repr(client.config)


async def test_async_repr(make_async_client: Callable[..., AsyncParspack]) -> None:
    async with make_async_client() as client:
        assert repr(client) == "AsyncParspack(token=tok_…cdef, source=argument, read_only=False)"


# ----------------------------------------------------------------------- request / paginate / prepare


def test_operations_mapping() -> None:
    client = Parspack(token=TOKEN, trust_env=False)
    assert isinstance(client.operations, MappingProxyType)
    assert client.operations["server_list_all_vms"] is OPERATIONS["server_list_all_vms"]
    with pytest.raises(TypeError):
        client.operations["x"] = None  # type: ignore[index]


def test_lookup_operation() -> None:
    assert lookup_operation(" server.vms.list ").id == "server_list_all_vms"
    assert lookup_operation("server_list_all_vms").id == "server_list_all_vms"
    with pytest.raises(InvalidRequestError, match="Unknown operation"):
        lookup_operation("server.vms.nope")


def test_request_by_id_and_sdk_path(api: FakeAPI, make_client: Callable[..., Parspack]) -> None:
    client = make_client()
    by_path = client.request("server.vms.list", per_page=5)
    by_id = client.request("server_list_all_vms", per_page=5)
    assert isinstance(by_path, APIResponse)
    assert by_path.operation is OPERATIONS["server_list_all_vms"]
    assert by_path.json() == by_id.json()
    assert by_path.status_code == 200
    calls = api.calls("server_list_all_vms")
    assert [c.url.params["per_page"] for c in calls] == ["5", "5"]


def test_request_missing_required(api: FakeAPI, make_client: Callable[..., Parspack]) -> None:
    with pytest.raises(InvalidRequestError):
        make_client().request("server.vms.get")
    assert api.router.calls.call_count == 0


def test_paginate(api: FakeAPI, make_client: Callable[..., Parspack]) -> None:
    client = make_client()
    api.sequence(
        "server_list_all_vms",
        [
            httpx.Response(200, json={"vms": [{"id": "a"}], "links": {"pages": {"next": "x"}}}),
            httpx.Response(200, json={"vms": [{"id": "b"}], "links": {"pages": {}}}),
        ],
    )
    paginator = client.paginate("server.vms.list", per_page=1)
    assert isinstance(paginator, Paginator)
    assert paginator.to_list() == [{"id": "a"}, {"id": "b"}]
    pages = [c.url.params["page"] for c in api.calls("server_list_all_vms")]
    assert pages == ["1", "2"]


async def test_async_paginate_and_request(
    api: FakeAPI, make_async_client: Callable[..., AsyncParspack]
) -> None:
    async with make_async_client() as client:
        paginator = client.paginate("server_list_all_vms")
        assert isinstance(paginator, AsyncPaginator)
        first = await paginator.first()
        assert first is not None and first["id"] == "63e1-971a-654f-6bac"
        response = await client.request("cdn.zones.list")
        assert response.status_code == 200


def test_prepare_redacts_and_never_sends(
    respx_mock: respx.MockRouter, make_client: Callable[..., Parspack]
) -> None:
    client = make_client()
    prepared = client.prepare(
        "server_destroy_an_existing_vm",
        id="abc",
        request_options={"extra_headers": {"X-A": "1"}},
    )
    assert isinstance(prepared, PreparedRequest)
    assert prepared.method == "DELETE"
    assert prepared.url == f"{SERVER}/api/public/v1/vms/abc"
    assert prepared.headers["Authorization"] == "Bearer [REDACTED]"
    assert prepared.headers["X-A"] == "1"
    assert prepared.risk == {"read_only": False, "destructive": True, "billable": False}
    assert prepared.json is None
    assert TOKEN not in repr(prepared)
    assert TOKEN not in pickle.dumps(prepared).decode("latin-1")
    assert respx_mock.calls.call_count == 0


def test_prepare_without_credentials(make_client: Callable[..., Parspack]) -> None:
    client = make_client(token=None, trust_env=False)
    prepared = client.prepare("server.vm_actions.create", id="1", type="power_off")
    assert "Authorization" not in prepared.headers
    assert prepared.json == {"type": "power_off"}
    assert prepared.risk["destructive"] is True


def test_prepare_paas_api_key(make_client: Callable[..., Parspack]) -> None:
    prepared = make_client(token=None, trust_env=False, paas_api_key="paas-key-123456").prepare(
        "paas_list_applications"
    )
    assert prepared.headers["x-api-key"] == "[REDACTED]"


# ----------------------------------------------------------------------- with_options


def test_with_options_settings(make_client: Callable[..., Parspack]) -> None:
    client = make_client(lang="de", max_retries=5)
    derived = client.with_options(
        timeout=9,
        max_retries=None,
        lang=None,
        paas_namespace="ns",
        strict_models=True,
        allow_billing=True,
    )
    assert isinstance(derived, Parspack)
    assert derived.config.timeout == httpx.Timeout(9.0)
    assert derived.config.max_retries == 3
    assert derived.config.lang == "en"
    assert derived.config.paas_namespace == "ns"
    assert derived.config.strict_models is True
    assert derived.config.allow_billing is True
    assert client.config.max_retries == 5 and client.config.lang == "de"
    assert derived.with_options(max_retries=0).config.max_retries == 0
    assert derived.with_options().config == derived.config
    with pytest.raises(ConfigError):
        client.with_options(max_retries=-1)


async def test_async_with_options(make_async_client: Callable[..., AsyncParspack]) -> None:
    async with make_async_client(_environ={"PARSPACK_DENY_OPERATIONS": "cdn.*"}) as client:
        derived = client.with_options(
            read_only=True, allow_destructive=True, deny_operations=["ssl.*"], lang="fa"
        )
        assert isinstance(derived, AsyncParspack)
        assert derived.config.read_only is True
        assert derived.config.deny_operations == ("ssl.*", "cdn.*")
        assert derived.config.lang == "fa"
        with pytest.raises(ConfigError):
            client.with_options(max_retries=-2)
        more = client.with_options(
            allow_billing=True,
            timeout=4,
            max_retries=None,
            lang="",
            paas_namespace="ns",
            strict_models=True,
        )
        assert more.config.allow_billing is True
        assert more.config.timeout == httpx.Timeout(4.0)
        assert more.config.max_retries == 3
        assert more.config.lang == "en"
        assert more.config.paas_namespace == "ns"
        assert more.config.strict_models is True
        assert client.with_options(max_retries=1).config.max_retries == 1


async def test_async_with_options_env_read_only(
    make_async_client: Callable[..., AsyncParspack],
) -> None:
    async with make_async_client(_environ={"PARSPACK_READ_ONLY": "yes"}) as client:
        assert client.with_options(read_only=False).config.read_only is True
    async with make_async_client(_environ={"PARSPACK_READ_ONLY": "yes"}, trust_env=False) as c:
        assert c.with_options(read_only=False).config.read_only is False


async def test_async_prepare(
    respx_mock: respx.MockRouter, make_async_client: Callable[..., AsyncParspack]
) -> None:
    async with make_async_client() as client:
        prepared = client.prepare("server.vms.delete", id="abc", request_options={})
        assert prepared.headers["Authorization"] == "Bearer [REDACTED]"
        assert prepared.risk["destructive"] is True
    async with make_async_client(token=None, trust_env=False) as client:
        prepared = client.prepare("server_initiate_a_vm_action", id="1", type="resize")
        assert "Authorization" not in prepared.headers
        assert prepared.risk["billable"] is True
    assert respx_mock.calls.call_count == 0


async def test_async_repr_variants(
    clean_env: Any, make_async_client: Callable[..., AsyncParspack]
) -> None:
    (clean_env / "config.json").write_text(
        '{"profiles": {"default": {"token": "Bearer tok_FILE_0123456789"}}}', encoding="utf-8"
    )
    async with make_async_client(token=None, allow_destructive=True, allow_billing=True) as c:
        text = repr(c)
    assert text == (
        'AsyncParspack(token=tok_…6789, source=profile "default", read_only=False, '
        "allow_destructive=True, allow_billing=True)"
    )
    (clean_env / "config.json").write_text("not json", encoding="utf-8")
    async with make_async_client(token=None) as c:
        assert repr(c) == "AsyncParspack(token=(unreadable profile), read_only=False)"
    async with make_async_client(token=None, trust_env=False) as c:
        assert repr(c) == "AsyncParspack(token=None, read_only=False)"


def test_sync_lookup_unknown(make_client: Callable[..., Parspack]) -> None:
    from parspack._sync.client import lookup_operation as sync_lookup

    assert sync_lookup("cdn.zones.list").id == "cdn_get_service_list"
    with pytest.raises(InvalidRequestError):
        make_client().request("no.such.thing")


def test_request_any_unwraps(api: FakeAPI, make_client: Callable[..., Parspack]) -> None:
    api.set("cdn_get_service_list", {"success": True, "data": [{"uuid": "u"}]})
    assert make_client()._request_any("cdn_get_service_list", {}) == [{"uuid": "u"}]


async def test_async_request_any_unwraps(
    api: FakeAPI, make_async_client: Callable[..., AsyncParspack]
) -> None:
    api.set("cdn_get_service_list", {"success": True, "data": [{"uuid": "u"}]})
    async with make_async_client() as client:
        assert await client._request_any("cdn_get_service_list", {}) == [{"uuid": "u"}]


# ----------------------------------------------------------------------- products and returns


def test_product_accessors_are_cached(make_client: Callable[..., Parspack]) -> None:
    client = make_client()
    for name in ("server", "cdn", "ssl", "domains", "hosting", "paas"):
        assert getattr(client, name) is getattr(client, name)
    assert client.server.vms is client.server.vms
    assert repr(client.server.vms) == "<ServerVmsResource>"


def test_return_kinds(api: FakeAPI, make_client: Callable[..., Parspack]) -> None:
    client = make_client(allow_destructive=True)
    page = client.server.vms.list()
    assert isinstance(page, Page) and len(page) >= 1
    assert isinstance(
        client.cdn.dns_records.create(
            "z", host="h", type="A", ttl=60, proxy="direct", record={"content": "1.2.3.4"}
        ),
        Ack,
    )
    assert client.server.vms.list_iter().first() is not None


def test_env_settings_reach_requests(
    api: FakeAPI, make_client: Callable[..., Parspack], sleeps: Any
) -> None:
    client = make_client(_environ={"PARSPACK_LANG": "fa", "PARSPACK_MAX_RETRIES": "0"})
    api.set("server_list_all_vms", httpx.Response(503))
    with pytest.raises(APIError):
        client.server.vms.list()
    calls = api.calls("server_list_all_vms")
    assert len(calls) == 1
    assert calls[0].headers["accept-language"] == "fa"
    assert sleeps.calls == []
