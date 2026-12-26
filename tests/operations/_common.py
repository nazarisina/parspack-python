"""Shared assertions of the generated operation tests (sync and async)."""

from __future__ import annotations

import json
from operator import attrgetter
from typing import Any, Dict, List, Tuple
from urllib.parse import unquote

import httpx
import respx

from parspack import Ack, AsyncPaginator, Page, Paginator
from parspack._models import ParspackModel
from tests.conftest import TOKEN
from tests.fake_api import CASES, example_response

PAGE_ARGS = {"page"}


def case_ids() -> List[str]:
    return [c["id"] for c in CASES]


def route_for(router: respx.MockRouter, case: Dict[str, Any]) -> respx.Route:
    exp = case["expect"]
    url = httpx.URL(exp["url"])
    route = router.route(method=exp["method"], host=url.host, path=unquote(url.path))
    route.mock(side_effect=lambda request: example_response(case["id"]))
    return route


def method_of(client: Any, case: Dict[str, Any], suffix: str = "") -> Any:
    return attrgetter(case["sdk_path"] + suffix)(client)


def query_pairs(request: httpx.Request) -> List[Tuple[str, str]]:
    return list(request.url.params.multi_items())


def assert_request(request: httpx.Request, case: Dict[str, Any]) -> None:
    exp = case["expect"]
    assert request.method == exp["method"]
    assert str(request.url).split("?")[0] == exp["url"]
    assert query_pairs(request) == [tuple(p) for p in exp["query"]]
    assert request.headers["accept"] == "application/json"
    assert request.headers["authorization"] == f"Bearer {TOKEN}"
    assert "user-agent" in request.headers and "parspack-python/" in request.headers["user-agent"]
    if exp["json"] is None:
        assert request.content == b""
        assert "content-type" not in request.headers
    else:
        assert request.headers["content-type"] == "application/json"
        assert json.loads(request.content) == exp["json"]


def assert_returns(result: Any, case: Dict[str, Any]) -> None:
    tag = case["returns"]
    kind, _, name = tag.partition(":")
    if kind == "ack":
        assert isinstance(result, Ack)
    elif kind == "none":
        assert result is None
    elif kind == "page":
        assert isinstance(result, Page)
        if name != "Any":
            for item in result:
                if isinstance(item, ParspackModel):
                    assert type(item).__name__ == name
    elif kind == "model":
        assert result is None or isinstance(result, (ParspackModel, list, str)), type(result)
        if isinstance(result, ParspackModel):
            assert type(result).__name__ == name


def without_page(pairs: List[Tuple[str, str]], case: Dict[str, Any]) -> List[Tuple[str, str]]:
    return [p for p in pairs if p[0] not in PAGE_ARGS]


def is_paginator(value: Any) -> bool:
    return isinstance(value, (Paginator, AsyncPaginator))
