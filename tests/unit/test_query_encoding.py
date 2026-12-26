"""Laravel query encoding (DESIGN.md 7.1 step 4; 9.2 "query encoding")."""

from __future__ import annotations

from typing import Any, Callable, List, Tuple

import httpx
import pytest
import respx

from parspack import AsyncParspack, Parspack
from parspack._config import resolve_config
from parspack._operation import Operation, Param, ResponseShape
from parspack._request import build_request, encode_query
from tests.conftest import TOKEN

ACTIONS = "https://my.parspack.com/cserver/api/public/v1/actions"


@pytest.mark.parametrize(
    ("items", "expected"),
    [
        ([("ids", [1, 2, 3])], [("ids[]", "1"), ("ids[]", "2"), ("ids[]", "3")]),
        ([("ids", (1, "b"))], [("ids[]", "1"), ("ids[]", "b")]),
        ([("ids", [])], []),
        ([("f", {"a": 1, "b": "x"})], [("f[a]", "1"), ("f[b]", "x")]),
        ([("f", {"a": {"b": {"c": 1}}})], [("f[a][b][c]", "1")]),
        ([("f", {"a": [1, 2]})], [("f[a][]", "1"), ("f[a][]", "2")]),
        ([("f", [{"a": 1}, {"a": 2}])], [("f[][a]", "1"), ("f[][a]", "2")]),
        ([("on", True), ("off", False)], [("on", "1"), ("off", "0")]),
        ([("flags", [True, False])], [("flags[]", "1"), ("flags[]", "0")]),
        ([("f", {"enabled": True})], [("f[enabled]", "1")]),
        ([("n", 0), ("x", 1.5), ("s", "")], [("n", "0"), ("x", "1.5"), ("s", "")]),
        ([("a", None)], []),
        ([("f", {"a": None, "b": 1})], [("f[b]", "1")]),
        ([("ids", [1, None, 2])], [("ids[]", "1"), ("ids[]", "2")]),
    ],
)
def test_encode_query(items: List[Tuple[str, Any]], expected: List[Tuple[str, str]]) -> None:
    assert encode_query(items) == expected


def test_order_is_preserved() -> None:
    items = [("z", 1), ("a", [2, 3]), ("m", {"y": 4, "b": 5}), ("c", True)]
    assert encode_query(items) == [
        ("z", "1"),
        ("a[]", "2"),
        ("a[]", "3"),
        ("m[y]", "4"),
        ("m[b]", "5"),
        ("c", "1"),
    ]


def test_build_request_encodes_declared_undeclared_and_extra_query() -> None:
    op = Operation(
        id="t",
        sdk_path="t.t",
        product="server",
        tag="T",
        method="GET",
        path="/x",
        server="https://api.test",
        summary="",
        params=(Param("perPage", "per_page", "per_page", "query", False),),
        mirrors=(),
        read_only=True,
        destructive=False,
        billable=False,
        arg_gate=None,
        deprecated=False,
        pagination=None,
        shape=ResponseShape("unknown"),
        accepts_api_key=None,
    )
    cfg = resolve_config(token=TOKEN, trust_env=False)
    built = build_request(
        op,
        {"filter": {"name": "a b", "ids": [1, 2]}, "per_page": 10, "dropped": None, "on": True},
        cfg,
        {"extra_query": {"z": "last", "skip": None}},
    )
    url = httpx.URL(built.url)
    assert url.params.multi_items() == [
        ("filter[name]", "a b"),
        ("filter[ids][]", "1"),
        ("filter[ids][]", "2"),
        ("per_page", "10"),
        ("on", "1"),
        ("z", "last"),
    ]
    assert "%5B" in built.url  # brackets are percent-encoded on the wire
    assert "dropped" not in built.url and "skip" not in built.url


def test_no_query_string_when_nothing_to_encode() -> None:
    cfg = resolve_config(token=TOKEN, trust_env=False)
    from parspack import OPERATIONS

    built = build_request(OPERATIONS["server_list_actions"], {"page": None}, cfg)
    assert built.url == ACTIONS


def test_query_on_the_wire_sync(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=ACTIONS).mock(
        return_value=httpx.Response(200, json={"actions": []})
    )
    make_client().request(
        "server_list_actions",
        name="ab&c=d",
        page=2,
        per_page=None,
        tags=["x", "y"],
        verbose=False,
        request_options={"extra_query": {"where": {"a": {"b": 1}}}},
    )
    assert route.calls.last.request.url.params.multi_items() == [
        ("name", "ab&c=d"),
        ("page", "2"),
        ("tags[]", "x"),
        ("tags[]", "y"),
        ("verbose", "0"),
        ("where[a][b]", "1"),
    ]


async def test_query_on_the_wire_async(
    make_async_client: Callable[..., AsyncParspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=ACTIONS).mock(
        return_value=httpx.Response(200, json={"actions": []})
    )
    async with make_async_client() as client:
        await client.request("server_list_actions", ids=[1, 2], active=True)
    assert route.calls.last.request.url.params.multi_items() == [
        ("ids[]", "1"),
        ("ids[]", "2"),
        ("active", "1"),
    ]
