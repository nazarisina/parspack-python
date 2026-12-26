"""Request building (DESIGN.md 7.1; 9.2 "request")."""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Optional, Tuple

import httpx
import pytest
import respx

from parspack import AsyncParspack, InvalidRequestError, MissingTokenError, Parspack
from parspack._config import ClientConfig, resolve_config
from parspack._operation import Mirror, Operation, Param, ResponseShape
from parspack._request import BuiltRequest, PreparedRequest, build_request, quote_path_value
from tests.conftest import TOKEN

BASE = "https://api.test/base"
UA = re.compile(r"^(?:(?P<prefix>.+) )?parspack-python/\S+ python/\d+\.\d+ httpx/\S+$")


def make_op(
    method: str = "GET",
    path: str = "/items",
    params: Tuple[Param, ...] = (),
    mirrors: Tuple[Mirror, ...] = (),
    product: str = "server",
    accepts_api_key: Optional[str] = None,
) -> Operation:
    return Operation(
        id="test_op",
        sdk_path="test.op",
        product=product,
        tag="Test",
        method=method,
        path=path,
        server=BASE,
        summary="Test operation",
        params=params,
        mirrors=mirrors,
        read_only=method == "GET",
        destructive=False,
        billable=False,
        arg_gate=None,
        deprecated=False,
        pagination=None,
        shape=ResponseShape("unknown"),
        accepts_api_key=accepts_api_key,
    )


def config(**kwargs: Any) -> ClientConfig:
    kwargs.setdefault("token", TOKEN)
    kwargs.setdefault("trust_env", False)
    return resolve_config(**kwargs)


PATH_ID = Param("itemId", "item_id", "itemId", "path", True)
NAME_BODY = Param("name", "name", "name", "body", False)
NS_HEADER = Param("namespace", "namespace", "namespace", "header", False)


# --------------------------------------------------------------------------- path quoting


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("a/b", "a%2Fb"),
        ("my vm", "my%20vm"),
        ("سرور", "%D8%B3%D8%B1%D9%88%D8%B1"),
        ("  12  ", "12"),
        (42, "42"),
        ("a?b#c", "a%3Fb%23c"),
        ("..x", "..x"),
    ],
)
def test_quote_path_value(value: Any, expected: str) -> None:
    assert quote_path_value("id", value) == expected


@pytest.mark.parametrize("value", ["", "   ", ".", "..", " .. "])
def test_quote_path_value_rejects_empty_and_dot_segments(value: str) -> None:
    with pytest.raises(InvalidRequestError, match='path parameter "id"'):
        quote_path_value("id", value)


@pytest.mark.parametrize("value", [True, 1.5, {"a": 1}, [1], b"x", object()])
def test_quote_path_value_rejects_non_scalars(value: Any) -> None:
    with pytest.raises(InvalidRequestError, match="must be a string or an integer") as info:
        quote_path_value("id", value)
    assert isinstance(info.value, ValueError)


def test_path_placeholder_replaced_by_wire_name() -> None:
    op = make_op(path="/items/{itemId}/x", params=(PATH_ID,))
    built = build_request(op, {"item_id": "a/b c"}, config())
    assert built.url == f"{BASE}/items/a%2Fb%20c/x"
    # the catalog name is accepted too
    assert build_request(op, {"itemId": 7}, config()).url == f"{BASE}/items/7/x"


def test_path_value_is_quoted_on_the_wire(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__regex=r"https://my\.parspack\.com/cserver/api/public/v1/actions/.*")
    route.mock(return_value=httpx.Response(200, json={"action": {"id": 1}}))
    client = make_client()
    client.request("server_retrieve_an_action", action_id="ا/b")
    raw_path = route.calls.last.request.url.raw_path
    assert raw_path == b"/cserver/api/public/v1/actions/%D8%A7%2Fb"


@pytest.mark.parametrize("value", ["", ".", ".."])
def test_bad_path_value_sends_nothing(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter, value: str
) -> None:
    client = make_client()
    with pytest.raises(InvalidRequestError):
        client.request("server_retrieve_an_action", action_id=value)
    assert respx_mock.calls.call_count == 0


# --------------------------------------------------------------------------- required


def test_missing_required_argument_names_python_names() -> None:
    op = make_op(
        method="POST",
        path="/items/{itemId}",
        params=(PATH_ID, Param("adminPassword", "admin_password", "adminPassword", "body", True)),
    )
    with pytest.raises(
        InvalidRequestError, match=r"Missing required argument\(s\): item_id, admin_password"
    ):
        build_request(op, {}, config())


def test_none_counts_as_missing() -> None:
    op = make_op(path="/items/{itemId}", params=(PATH_ID,))
    with pytest.raises(InvalidRequestError, match="item_id"):
        build_request(op, {"item_id": None}, config())


def test_required_header_satisfied_by_paas_namespace() -> None:
    required_ns = Param("namespace", "namespace", "namespace", "header", True)
    op = make_op(params=(required_ns,), product="paas")
    with pytest.raises(InvalidRequestError, match="namespace"):
        build_request(op, {}, config())
    built = build_request(op, {}, config(paas_namespace="team"))
    assert built.headers["namespace"] == "team"


# --------------------------------------------------------------------------- bodies


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH"])
def test_post_put_patch_always_send_an_object(method: str) -> None:
    built = build_request(make_op(method=method), {}, config())
    assert built.has_body
    assert built.json == {}
    assert built.content == b"{}"
    assert built.headers["Content-Type"] == "application/json"


def test_delete_without_fields_sends_no_body() -> None:
    built = build_request(make_op(method="DELETE"), {}, config())
    assert not built.has_body
    assert built.json is None
    assert built.content is None
    assert "Content-Type" not in built.headers


def test_delete_with_fields_sends_json() -> None:
    op = make_op(method="DELETE", params=(NAME_BODY,))
    built = build_request(op, {"name": "x"}, config())
    assert built.has_body
    assert json.loads(built.content or b"") == {"name": "x"}
    assert built.headers["Content-Type"] == "application/json"


def test_get_never_sends_a_body() -> None:
    op = make_op(method="GET", params=(NAME_BODY,))
    built = build_request(op, {"name": "x", "other": 1}, config(), {"extra_body": {"forced": True}})
    assert not built.has_body
    assert built.json is None
    assert built.content is None
    assert "Content-Type" not in built.headers


def test_body_unicode_is_not_escaped() -> None:
    built = build_request(make_op(method="POST", params=(NAME_BODY,)), {"name": "سلام"}, config())
    assert built.content == '{"name": "سلام"}'.encode()


def test_body_params_use_wire_names() -> None:
    p = Param("templateSlug", "template_slug", "template-slug", "body", False)
    built = build_request(make_op(method="POST", params=(p,)), {"template_slug": "wp"}, config())
    assert built.json == {"template-slug": "wp"}


def test_on_the_wire_bodies(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    put = respx_mock.put(url__regex=r".*/firewalls/1$").mock(return_value=httpx.Response(204))
    delete = respx_mock.delete(url__regex=r".*/firewalls/1/vms$").mock(
        return_value=httpx.Response(204)
    )
    get = respx_mock.get(url__regex=r".*/firewalls\?.*").mock(
        return_value=httpx.Response(200, json={"firewalls": []})
    )
    client = make_client(allow_destructive=True)
    client.request("server_update_a_firewall", firewall_id="1", name="web")
    assert json.loads(put.calls.last.request.content) == {"name": "web", "firewall_id": 1}
    client.request("server_remove_vms_from_a_firewall", firewall_id=1, vm_ids=[3])
    assert json.loads(delete.calls.last.request.content) == {"vm_ids": [3], "firewall_id": 1}
    client.request("server_list_of_all_firewalls_for_a_user", page=1)
    assert get.calls.last.request.content == b""
    assert "content-type" not in get.calls.last.request.headers


# --------------------------------------------------------------------------- mirrors


@pytest.mark.parametrize(
    ("type_", "value", "expected"),
    [
        ("integer", "12", 12),
        ("integer", " 7 ", 7),
        ("integer", "-3", -3),
        ("number", "1.5", 1.5),
        ("integer", "abc", "abc"),
        ("integer", 5, 5),
        ("string", 5, "5"),
        ("string", "x", "x"),
        (None, "12", "12"),
    ],
)
def test_mirror_copies_and_coerces(type_: Optional[str], value: Any, expected: Any) -> None:
    op = make_op(
        method="POST",
        path="/items/{itemId}",
        params=(PATH_ID,),
        mirrors=(Mirror("item_id", "itemId", type_),),
    )
    built = build_request(op, {"item_id": value}, config())
    assert built.json == {"item_id": expected}
    assert type(built.json["item_id"]) is type(expected)  # type: ignore[index]


@pytest.mark.parametrize(
    ("type_", "value", "expected"),
    [("string", 2.5, "2.5"), ("string", True, True), ("number", "2", 2), ("integer", "1.", "1.")],
)
def test_coerce_edge_cases(type_: str, value: Any, expected: Any) -> None:
    from parspack._request import _coerce

    result = _coerce(value, type_)
    assert result == expected
    assert type(result) is type(expected)


def test_mirror_does_not_override_an_explicit_body_key() -> None:
    op = make_op(
        method="PUT",
        path="/items/{itemId}",
        params=(PATH_ID, Param("item_id", "item_id_body", "item_id", "body", False)),
        mirrors=(Mirror("item_id", "itemId", "integer"),),
    )
    built = build_request(op, {"itemId": "5", "item_id_body": "explicit"}, config())
    assert built.json == {"item_id": "explicit"}


def test_mirrors_are_ignored_for_get() -> None:
    op = make_op(
        method="GET",
        path="/items/{itemId}",
        params=(PATH_ID,),
        mirrors=(Mirror("item_id", "itemId", "integer"),),
    )
    built = build_request(op, {"item_id": "5"}, config())
    assert built.json is None
    assert built.url == f"{BASE}/items/5"


def test_mirror_makes_a_delete_send_a_body() -> None:
    op = make_op(
        method="DELETE",
        path="/items/{itemId}",
        params=(PATH_ID,),
        mirrors=(Mirror("item_id", "itemId", "integer"),),
    )
    built = build_request(op, {"item_id": "5"}, config())
    assert built.has_body
    assert built.json == {"item_id": 5}


# --------------------------------------------------------------------------- undeclared


def test_undeclared_arguments_go_to_query_for_get() -> None:
    built = build_request(make_op(), {"zeta": 1, "alpha": "x"}, config())
    assert built.url == f"{BASE}/items?zeta=1&alpha=x"
    assert built.json is None


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE"])
def test_undeclared_arguments_go_to_body_otherwise(method: str) -> None:
    built = build_request(make_op(method=method), {"zeta": 1, "nested": {"a": [1]}}, config())
    assert built.json == {"zeta": 1, "nested": {"a": [1]}}
    assert "?" not in built.url


def test_undeclared_arguments_pass_through_client_request(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith="https://my.parspack.com/cserver/api/public/v1/actions")
    route.mock(return_value=httpx.Response(200, json={"actions": []}))
    make_client().request("server.actions.list", per_page=5, not_in_spec="yes")
    assert route.calls.last.request.url.params.multi_items() == [
        ("per_page", "5"),
        ("not_in_spec", "yes"),
    ]


# --------------------------------------------------------------------------- headers


def test_header_set_and_order() -> None:
    op = make_op(params=(NS_HEADER,), product="paas")
    built = build_request(
        op,
        {"namespace": "team-a"},
        config(lang="fa", user_agent="myapp/1.0"),
        {"extra_headers": {"X-Trace": "abc"}},
    )
    assert list(built.headers) == [
        "Accept",
        "Accept-Language",
        "User-Agent",
        "namespace",
        "Authorization",
        "X-Trace",
    ]
    assert built.headers["Accept"] == "application/json"
    assert built.headers["Accept-Language"] == "fa"
    assert built.headers["Authorization"] == f"Bearer {TOKEN}"
    match = UA.match(built.headers["User-Agent"])
    assert match is not None
    assert match.group("prefix") == "myapp/1.0"


def test_default_user_agent_and_language() -> None:
    built = build_request(make_op(), {}, config())
    assert built.headers["Accept-Language"] == "en"
    match = UA.match(built.headers["User-Agent"])
    assert match is not None
    assert match.group("prefix") is None


def test_headers_on_the_wire(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith="https://my.parspack.com/cserver/api/public/v1/actions")
    route.mock(return_value=httpx.Response(200, json={"actions": []}))
    make_client(lang="fa").request("server_list_actions")
    headers = route.calls.last.request.headers
    assert headers["accept"] == "application/json"
    assert headers["accept-language"] == "fa"
    assert headers["authorization"] == f"Bearer {TOKEN}"
    assert UA.match(headers["user-agent"])


def test_namespace_header_from_argument_and_from_client() -> None:
    op = make_op(params=(NS_HEADER,), product="paas")
    assert "namespace" not in build_request(op, {}, config()).headers
    assert build_request(op, {"namespace": "arg"}, config()).headers["namespace"] == "arg"
    from_config = build_request(op, {}, config(paas_namespace="cfg")).headers
    assert from_config["namespace"] == "cfg"
    both = build_request(op, {"namespace": "arg"}, config(paas_namespace="cfg")).headers
    assert both["namespace"] == "arg"


def test_namespace_from_client_only_for_operations_that_declare_it() -> None:
    built = build_request(make_op(product="paas"), {}, config(paas_namespace="cfg"))
    assert "namespace" not in built.headers


def test_namespace_header_with_real_operation(make_client: Callable[..., Parspack]) -> None:
    client = make_client(paas_namespace="team")
    prepared = client.prepare("paas_list_application_images", application_id=3)
    assert prepared.headers["namespace"] == "team"
    prepared = client.prepare("paas_list_application_images", application_id=3, namespace="o")
    assert prepared.headers["namespace"] == "o"


def test_empty_header_argument_is_not_sent() -> None:
    op = make_op(params=(NS_HEADER,), product="paas")
    assert "namespace" not in build_request(op, {"namespace": ""}, config()).headers


@pytest.mark.parametrize("value", ["a\r\nX-Evil: 1", "​team", "تیم"])
def test_header_argument_rejects_unsafe_text(value: str) -> None:
    op = make_op(params=(NS_HEADER,), product="paas")
    with pytest.raises(InvalidRequestError, match="line breaks"):
        build_request(op, {"namespace": value}, config())


@pytest.mark.parametrize("value", [{"a": 1}, ["a"]])
def test_header_argument_rejects_containers(value: Any) -> None:
    op = make_op(params=(NS_HEADER,), product="paas")
    with pytest.raises(InvalidRequestError, match="must be a string"):
        build_request(op, {"namespace": value}, config())


def test_header_argument_scalars_are_stringified() -> None:
    op = make_op(params=(NS_HEADER,), product="paas")
    assert build_request(op, {"namespace": 12}, config()).headers["namespace"] == "12"


# --------------------------------------------------------------------------- extra_* options


def test_extra_query_body_headers() -> None:
    op = make_op(method="POST", params=(NAME_BODY,))
    built = build_request(
        op,
        {"name": "x"},
        config(),
        {
            "extra_query": {"debug": True, "tags": ["a", "b"]},
            "extra_body": {"name": "override", "explicit_null": None},
            "extra_headers": {"X-One": "1", "Accept": "text/plain", "X-Num": 5},  # type: ignore[dict-item]
        },
    )
    assert built.url == f"{BASE}/items?debug=1&tags%5B%5D=a&tags%5B%5D=b"
    assert built.json == {"name": "override", "explicit_null": None}
    assert built.content == b'{"name": "override", "explicit_null": null}'
    assert built.headers["X-One"] == "1"
    assert built.headers["X-Num"] == "5"
    assert built.headers["Accept"] == "text/plain"


def test_extra_options_on_the_wire(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.post(url__regex=r".*/firewalls/1/vms.*").mock(
        return_value=httpx.Response(204)
    )
    make_client().request(
        "server_add_vms_to_a_firewall",
        firewall_id=1,
        request_options={
            "extra_query": {"dry": False},
            "extra_body": {"note": "hi"},
            "extra_headers": {"X-Trace": "t1"},
        },
    )
    request = route.calls.last.request
    assert request.url.params.multi_items() == [("dry", "0")]
    assert json.loads(request.content) == {"firewall_id": 1, "note": "hi"}
    assert request.headers["x-trace"] == "t1"


@pytest.mark.parametrize(
    "name", ["Authorization", "authorization", "AUTHORIZATION", "x-api-key", "X-Api-Key"]
)
def test_credentials_cannot_be_overridden(name: str) -> None:
    with pytest.raises(InvalidRequestError, match="extra_headers cannot set"):
        build_request(make_op(), {}, config(), {"extra_headers": {name: "Bearer other"}})


def test_authorization_override_sends_nothing(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    with pytest.raises(InvalidRequestError):
        make_client().request(
            "server_list_actions",
            request_options={"extra_headers": {"Authorization": "Bearer evil"}},
        )
    assert respx_mock.calls.call_count == 0


# --------------------------------------------------------------------------- credentials & URL


def test_product_token_and_api_key() -> None:
    paas = make_op(product="paas", accepts_api_key="x-api-key")
    built = build_request(paas, {}, config(paas_api_key="key_SENTINEL_api_0001"))
    assert built.headers["x-api-key"] == "key_SENTINEL_api_0001"
    assert "Authorization" not in built.headers
    assert built.auth_headers == ("x-api-key",)
    assert "key_SENTINEL_api_0001" in built.secrets

    built = build_request(
        paas,
        {},
        config(paas_api_key="key_SENTINEL_api_0001", product_tokens={"paas": "tok_paas_0123456"}),
    )
    assert built.headers["Authorization"] == "Bearer tok_paas_0123456"
    assert "x-api-key" not in built.headers
    assert "tok_paas_0123456" in built.secrets


def test_secrets_include_the_token() -> None:
    built = build_request(make_op(), {}, config())
    assert TOKEN in built.secrets
    assert built.auth_headers == ("Authorization",)


def test_without_credentials() -> None:
    built = build_request(make_op(), {}, config(token=None), with_credentials=False)
    assert "Authorization" not in built.headers
    assert built.secrets == []


def test_missing_token_raises() -> None:
    with pytest.raises(MissingTokenError, match="No credentials for the server API"):
        build_request(make_op(), {}, config(token=None))


def test_base_url_override_and_trailing_slash() -> None:
    built = build_request(make_op(), {}, config(base_urls={"server": "http://localhost:8080/x/"}))
    assert built.url == "http://localhost:8080/x/items"


def test_operation_server_without_trailing_slash() -> None:
    op = make_op()
    op = Operation(**{**op.__dict__, "server": BASE + "/"})
    assert build_request(op, {}, config()).url == f"{BASE}/items"


# --------------------------------------------------------------------------- PreparedRequest


def test_prepared_request_redacts_credentials_and_secret_fields() -> None:
    op = make_op(method="POST", product="paas", accepts_api_key="x-api-key")
    built = build_request(op, {"password": "hunter22", "name": "n"}, config())
    prepared = PreparedRequest.from_built(built, "test_op", {"destructive": False})
    assert prepared.headers["Authorization"] == "Bearer [REDACTED]"
    assert prepared.json == {"password": "[REDACTED]", "name": "n"}
    assert TOKEN not in repr(prepared)
    assert prepared.risk == {"destructive": False}

    built = build_request(op, {}, config(paas_api_key="key_SENTINEL_api_0001"))
    prepared = PreparedRequest.from_built(built, "test_op", {})
    assert prepared.headers["x-api-key"] == "[REDACTED]"
    assert prepared.json == {}


def test_prepared_request_body_none_for_get_and_empty_post() -> None:
    get = PreparedRequest.from_built(build_request(make_op(), {}, config()), None, {})
    assert get.json is None
    empty = BuiltRequest("POST", BASE, {}, json=None, has_body=True)
    assert PreparedRequest.from_built(empty, None, {}).json == {}
    assert empty.content == b"{}"


def test_client_prepare_works_without_token(make_client: Callable[..., Parspack]) -> None:
    client = make_client(token=None)
    prepared = client.prepare("server_list_actions", per_page=3)
    assert "Authorization" not in prepared.headers
    assert prepared.url.endswith("/actions?per_page=3")


# --------------------------------------------------------------------------- async path


async def test_async_request_building_on_the_wire(
    make_async_client: Callable[..., AsyncParspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.put(url__regex=r".*/firewalls/9$").mock(return_value=httpx.Response(204))
    async with make_async_client() as client:
        await client.request(
            "server.firewalls.update",
            firewall_id=" 9 ",
            name="web",
            request_options={"extra_headers": {"X-Trace": "a"}},
        )
    request = route.calls.last.request
    assert json.loads(request.content) == {"name": "web", "firewall_id": 9}
    assert request.headers["content-type"] == "application/json"
    assert request.headers["x-trace"] == "a"
    assert request.headers["authorization"] == f"Bearer {TOKEN}"
