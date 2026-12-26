"""Page metadata and auto-pagination (DESIGN.md 7.6; 9.2 "pagination")."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

import httpx
import pytest
import respx

from parspack import (
    OPERATIONS,
    AsyncPaginator,
    AsyncParspack,
    Page,
    Paginator,
    Parspack,
    ServerError,
)
from parspack._operation import Operation, Pagination, ResponseShape
from parspack._pagination import PageInfo, PageState, _num, page_info
from parspack.types.server.vms import Vm

VMS = "https://my.parspack.com/cserver/api/public/v1/vms"


# =========================================================================== page_info


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        # cserver: links.pages
        (
            {
                "vms": [1],
                "links": {"pages": {"next": "u?page=2", "last": "u?page=3"}},
                "meta": {"total": 30},
            },
            PageInfo(True, 30, None, None, None),
        ),
        (
            {"vms": [1], "links": {"pages": {"prev": "u"}}, "meta": {"total": 30}},
            PageInfo(False, 30),
        ),
        ({"vms": [], "links": {"pages": {"next": None}}}, PageInfo(False)),
        # CDN meta
        (
            {
                "success": True,
                "data": [1],
                "meta": {"current_page": 1, "last_page": 3, "per_page": 10, "total": 25},
            },
            PageInfo(True, 25, 1, 3, 10),
        ),
        (
            {"data": [1], "meta": {"current_page": "3", "last_page": "3"}},
            PageInfo(False, None, 3, 3),
        ),
        # CDN nested data.records + data.meta
        (
            {
                "success": True,
                "data": {"records": [1], "meta": {"current_page": 2, "last_page": 3, "total": 21}},
            },
            PageInfo(True, 21, 2, 3),
        ),
        # chost: Laravel links + meta (meta wins)
        (
            {
                "status": "success",
                "data": [1],
                "links": {"first": "a", "last": "b", "prev": None, "next": None},
                "meta": {"current_page": 1, "last_page": 2, "per_page": "15", "total": 20},
            },
            PageInfo(True, 20, 1, 2, 15),
        ),
        # chost domain list links only
        ({"data": [1], "links": {"next": "u?page=2"}}, PageInfo(True)),
        ({"data": [1], "links": {"next": None}, "total": 9}, PageInfo(False, 9)),
        # SSL Laravel paginator directly on data
        (
            {
                "message": "ok",
                "code": 200,
                "status": True,
                "data": {
                    "current_page": 1,
                    "data": [1],
                    "last_page": 4,
                    "next_page_url": "u",
                    "per_page": 5,
                    "total": 18,
                },
            },
            PageInfo(True, 18, 1, 4, 5),
        ),
        # next_page_url only
        ({"data": {"data": [1], "next_page_url": None}}, PageInfo(False)),
        ({"data": [1], "next_page_url": "u"}, PageInfo(True)),
        # only a total
        ({"vms": [1], "meta": {"total": 7}}, PageInfo(None, 7)),
        ({"data": [1], "total": 7.0}, PageInfo(None, 7)),
        # body wins over body["data"]
        ({"meta": {"total": 1}, "data": {"current_page": 1, "last_page": 2}}, PageInfo(None, 1)),
        # nothing
        ({"data": [1]}, PageInfo()),
        ({"data": {"x": 1}}, PageInfo()),
        ({"meta": "not a dict", "data": [1]}, PageInfo()),
        ([1, 2], PageInfo()),
        (None, PageInfo()),
    ],
)
def test_page_info(body: Any, expected: PageInfo) -> None:
    assert page_info(body) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (3, 3),
        ("4", 4),
        (" 5 ", 5),
        ("-2", -2),
        (2.0, 2),
        (2.5, None),
        (True, None),
        ("x", None),
        (None, None),
    ],
)
def test_num(value: Any, expected: Optional[int]) -> None:
    assert _num(value) == expected


# =========================================================================== Page


def test_page_container() -> None:
    page: Page[int] = Page(items=[1, 2, 3], info=PageInfo(True, 9, 1, 3, 3), raw={"r": 1})
    assert list(page) == [1, 2, 3]
    assert len(page) == 3
    assert page[1] == 2
    assert bool(page)
    assert (page.page, page.per_page, page.last_page, page.total, page.has_next) == (
        1,
        3,
        3,
        9,
        True,
    )
    assert page.raw == {"r": 1}
    assert page.response is None
    assert repr(page) == "Page(items=3, page=1, last_page=3, total=9, has_next=True)"
    empty: Page[int] = Page(items=[])
    assert not empty
    assert empty.has_next is None and empty.info == PageInfo()


# =========================================================================== PageState


def op_with(pagination: Optional[Pagination]) -> Operation:
    return Operation(
        id="t_list",
        sdk_path="t.list",
        product="server",
        tag="T",
        method="GET",
        path="/x",
        server="https://api.test",
        summary="",
        params=(),
        mirrors=(),
        read_only=True,
        destructive=False,
        billable=False,
        arg_gate=None,
        deprecated=False,
        pagination=pagination,
        shape=ResponseShape("list", ("items",)),
        accepts_api_key=None,
    )


DECLARED = op_with(Pagination("page", "per_page"))
UNDECLARED = op_with(None)


def test_state_request_args() -> None:
    assert PageState(UNDECLARED, {"a": 1}).request_args() == {"a": 1}
    assert PageState(DECLARED, {"a": 1}).request_args() == {"a": 1, "page": 1}
    state = PageState(UNDECLARED, {"page": "3", "x": None})
    assert state.page == 3
    assert state.request_args() == {"page": 3}
    assert PageState(op_with(Pagination("pg", None)), {}).request_args() == {"pg": 1}
    assert PageState(DECLARED, {"page": 0}).page == 1


def test_state_has_next_signal_wins() -> None:
    state = PageState(DECLARED, {"per_page": 1})
    keep, info = state.advance([1, 2], {"meta": {"current_page": 1, "last_page": 1, "total": 99}})
    assert keep and info.has_next is False and state.done


def test_state_total_only_for_declared() -> None:
    state = PageState(DECLARED, {})
    assert state.advance([1, 2], {"meta": {"total": 3}}) == (True, PageInfo(None, 3))
    assert not state.done and state.page == 2
    state.advance([3], {"meta": {"total": 3}})
    assert state.done and state.seen == 3

    undeclared = PageState(UNDECLARED, {})
    undeclared.advance([1], {"meta": {"total": 3}})
    assert undeclared.done


def test_state_per_page_rule() -> None:
    state = PageState(DECLARED, {"per_page": "2"})
    state.advance([1, 2], {})
    assert not state.done
    state.advance([3], {})
    assert state.done


def test_state_declared_without_signal_goes_on_until_empty() -> None:
    state = PageState(DECLARED, {})
    state.advance([1], {})
    assert not state.done
    assert state.advance([], {}) == (False, PageInfo())
    assert state.done


def test_state_first_empty_page_is_yielded() -> None:
    state = PageState(DECLARED, {})
    assert state.advance([], {"meta": {"total": 0}})[0] is True
    assert state.done


def test_state_duplicate_page_stops() -> None:
    state = PageState(DECLARED, {})
    state.advance([1, 2], {})
    keep, _ = state.advance([1, 2], {})
    assert keep is False and state.done


# =========================================================================== paginators


def pager(
    pages: Dict[int, Any], status: Optional[Dict[int, int]] = None
) -> Callable[[httpx.Request], httpx.Response]:
    """Answer by the ``page`` (or ``pg``) query parameter; unknown pages get ``{}``."""

    def effect(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params.get("page", "1"))
        code = (status or {}).get(page, 200)
        return httpx.Response(code, json=pages.get(page, {}))

    return effect


def requested(route: respx.Route) -> List[List[tuple]]:
    return [call.request.url.params.multi_items() for call in route.calls]


def cserver(page: int, items: List[int], last: int) -> Dict[str, Any]:
    pages: Dict[str, Any] = {"last": f"{VMS}?page={last}"} if page < last else {}
    if page < last:
        pages["next"] = f"{VMS}?page={page + 1}"
    return {"vms": [{"id": i} for i in items], "links": {"pages": pages}, "meta": {"total": 5}}


SCENARIOS: Dict[str, Dict[str, Any]] = {
    "cserver_links_pages": {
        "op": "server_list_all_vms",
        "url": VMS,
        "args": {"per_page": 2},
        "pages": {1: cserver(1, [1, 2], 3), 2: cserver(2, [3, 4], 3), 3: cserver(3, [5], 3)},
        "items": [{"id": i} for i in range(1, 6)],
        "requests": [
            [("per_page", "2"), ("page", "1")],
            [("per_page", "2"), ("page", "2")],
            [("per_page", "2"), ("page", "3")],
        ],
    },
    "cdn_meta": {
        "op": "cdn_index_firewall_rules",
        "url": "https://my.parspack.com/cdnapi/external/api/v1/zones/z1/firewalls/access-management",
        "args": {"zone_uuid": "z1"},
        "pages": {
            p: {
                "success": True,
                "data": [p * 10],
                "meta": {"current_page": p, "last_page": 2, "per_page": 1, "total": 2},
            }
            for p in (1, 2)
        },
        "items": [10, 20],
        "requests": [[("page", "1")], [("page", "2")]],
    },
    "cdn_nested_records": {
        "op": "cdn_index_access_log",
        "url": "https://my.parspack.com/cdnapi/external/api/v1/zones/z1/report/access-log",
        "args": {"zone_uuid": "z1"},
        "pages": {
            p: {
                "success": True,
                "data": {"records": [f"r{p}"], "meta": {"current_page": p, "last_page": 3}},
            }
            for p in (1, 2, 3)
        },
        "items": ["r1", "r2", "r3"],
        "requests": [[("page", "1")], [("page", "2")], [("page", "3")]],
    },
    "chost_links_meta_perpage": {
        "op": "domain_list_domains",
        "url": "https://my.parspack.com/api/chost/v1/domains/domain/list",
        "args": {"perpage": 2},
        "pages": {
            1: {
                "status": "success",
                "data": ["a.ir", "b.ir"],
                "links": {"next": "u?page=2"},
                "meta": {"current_page": 1, "last_page": 2, "per_page": "2", "total": 3},
            },
            2: {
                "status": "success",
                "data": ["c.ir"],
                "links": {"next": None},
                "meta": {"current_page": 2, "last_page": 2, "per_page": "2", "total": 3},
            },
        },
        "items": ["a.ir", "b.ir", "c.ir"],
        "requests": [[("perpage", "2"), ("page", "1")], [("perpage", "2"), ("page", "2")]],
    },
    "ssl_laravel_paginator": {
        "op": "ssl_list_all_ssl_orders",
        "url": "https://my.parspack.com/sslv2/api/public/v1/order/index",
        "args": {},
        "pages": {
            p: {
                "message": "ok",
                "code": 200,
                "status": True,
                "data": {
                    "current_page": p,
                    "data": [{"id": p}],
                    "last_page": 2,
                    "next_page_url": "u?page=2" if p == 1 else None,
                    "total": 2,
                },
            }
            for p in (1, 2)
        },
        "items": [{"id": 1}, {"id": 2}],
        "requests": [[("page", "1")], [("page", "2")]],
    },
    "undeclared_with_signal_continues": {
        "op": "hosting_list_addon_domains",
        "url": "https://my.parspack.com/api/chost/v1/hosting/hosts/7/addondomains",
        "args": {"host_id": 7},
        "pages": {
            1: {"status": "success", "data": ["a"], "links": {"next": "u?page=2"}},
            2: {"status": "success", "data": ["b"], "links": {"next": None}},
        },
        "items": ["a", "b"],
        "requests": [[], [("page", "2")]],
    },
    "undeclared_without_signal_stops": {
        "op": "hosting_list_addon_domains",
        "url": "https://my.parspack.com/api/chost/v1/hosting/hosts/7/addondomains",
        "args": {"host_id": 7},
        "pages": {1: {"status": "success", "data": ["a", "b"]}, 2: {"data": ["c"]}},
        "items": ["a", "b"],
        "requests": [[]],
    },
    "empty_page_stops": {
        "op": "server_list_actions",
        "url": "https://my.parspack.com/cserver/api/public/v1/actions",
        "args": {},
        "pages": {1: {"actions": [1, 2]}, 2: {"actions": [3]}, 3: {"actions": []}},
        "items": [1, 2, 3],
        "requests": [[("page", "1")], [("page", "2")], [("page", "3")]],
    },
    "duplicate_page_stops": {
        "op": "server_list_actions",
        "url": "https://my.parspack.com/cserver/api/public/v1/actions",
        "args": {"page": 4},
        "pages": {4: {"actions": [1, 2]}, 5: {"actions": [1, 2]}},
        "items": [1, 2],
        "requests": [[("page", "4")], [("page", "5")]],
    },
    "declared_total": {
        "op": "server_list_actions",
        "url": "https://my.parspack.com/cserver/api/public/v1/actions",
        "args": {},
        "pages": {
            1: {"actions": [1, 2], "meta": {"total": 3}},
            2: {"actions": [3], "meta": {"total": 3}},
        },
        "items": [1, 2, 3],
        "requests": [[("page", "1")], [("page", "2")]],
    },
    "declared_per_page_short_page": {
        "op": "server_list_actions",
        "url": "https://my.parspack.com/cserver/api/public/v1/actions",
        "args": {"per_page": 2},
        "pages": {1: {"actions": [1, 2]}, 2: {"actions": [3]}},
        "items": [1, 2, 3],
        "requests": [[("per_page", "2"), ("page", "1")], [("per_page", "2"), ("page", "2")]],
    },
}


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_paginate_sync(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter, name: str
) -> None:
    sc = SCENARIOS[name]
    route = respx_mock.get(url__startswith=sc["url"]).mock(side_effect=pager(sc["pages"]))
    paginator = make_client().paginate(sc["op"], **sc["args"])
    assert isinstance(paginator, Paginator)
    assert list(paginator) == sc["items"]
    assert requested(route) == sc["requests"]


@pytest.mark.parametrize("name", list(SCENARIOS))
async def test_paginate_async(
    make_async_client: Callable[..., AsyncParspack], respx_mock: respx.MockRouter, name: str
) -> None:
    sc = SCENARIOS[name]
    route = respx_mock.get(url__startswith=sc["url"]).mock(side_effect=pager(sc["pages"]))
    async with make_async_client() as client:
        paginator = client.paginate(sc["op"], **sc["args"])
        assert isinstance(paginator, AsyncPaginator)
        assert [item async for item in paginator] == sc["items"]
    assert requested(route) == sc["requests"]


def test_pages_carry_page_info(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    sc = SCENARIOS["chost_links_meta_perpage"]
    respx_mock.get(url__startswith=sc["url"]).mock(side_effect=pager(sc["pages"]))
    pages = list(make_client().paginate(sc["op"], **sc["args"]).pages())
    assert [(p.page, p.last_page, p.per_page, p.total, p.has_next) for p in pages] == [
        (1, 2, 2, 3, True),
        (2, 2, 2, 3, False),
    ]
    assert pages[0].raw == sc["pages"][1]
    assert pages[0].response is not None and pages[0].response.status_code == 200


def test_first_page_empty_is_yielded_once(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=VMS).mock(
        return_value=httpx.Response(200, json={"vms": [], "meta": {"total": 0}})
    )
    pages = list(make_client().paginate("server_list_all_vms").pages())
    assert len(pages) == 1 and pages[0].items == []
    assert route.call_count == 1


def test_typed_iter_parses_items(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    pages = {1: cserver(1, [1, 2], 2), 2: cserver(2, [3], 2)}
    respx_mock.get(url__startswith=VMS).mock(side_effect=pager(pages))
    vms = make_client().server.vms.list_iter(per_page=2).to_list()
    assert [vm.id for vm in vms] == [1, 2, 3]
    assert all(isinstance(vm, Vm) for vm in vms)


async def test_typed_iter_parses_items_async(
    make_async_client: Callable[..., AsyncParspack], respx_mock: respx.MockRouter
) -> None:
    pages = {1: cserver(1, [1, 2], 2), 2: cserver(2, [3], 2)}
    respx_mock.get(url__startswith=VMS).mock(side_effect=pager(pages))
    async with make_async_client() as client:
        vms = await client.server.vms.list_iter(per_page=2).to_list()
        first_page = await client.server.vms.list(per_page=2)
    assert [vm.id for vm in vms] == [1, 2, 3]
    assert all(isinstance(vm, Vm) for vm in vms)
    assert isinstance(first_page, Page) and first_page.has_next is True


# --------------------------------------------------------------------------- limits


FIVE_PAGES = {p: cserver(p, [2 * p - 1, 2 * p], 5) for p in range(1, 6)}


class Delta:
    """Calls made on a route since the previous check."""

    def __init__(self, route: respx.Route) -> None:
        self.route = route
        self.mark = route.call_count

    def __call__(self) -> int:
        count = self.route.call_count - self.mark
        self.mark = self.route.call_count
        return count


def test_max_pages_limit_first_to_list_sync(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=VMS).mock(side_effect=pager(FIVE_PAGES))
    client = make_client()
    paginator = client.paginate("server.vms.list")
    assert repr(paginator) == "<Paginator server_list_all_vms>"
    assert paginator.operation is OPERATIONS["server_list_all_vms"]

    calls = Delta(route)
    assert [len(p) for p in paginator.pages(max_pages=2)] == [2, 2]
    assert calls() == 2
    assert [i["id"] for i in paginator.to_list(limit=3)] == [1, 2, 3]
    assert calls() == 2
    assert [i["id"] for i in paginator.to_list(limit=4)] == [1, 2, 3, 4]
    assert calls() == 2
    assert paginator.first() == {"id": 1}
    assert calls() == 1
    assert len(paginator.to_list()) == 10
    assert calls() == 5
    assert paginator.to_list(limit=0) == []
    assert list(paginator.pages(max_pages=0)) == []
    assert calls() == 1


async def test_max_pages_limit_first_to_list_async(
    make_async_client: Callable[..., AsyncParspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=VMS).mock(side_effect=pager(FIVE_PAGES))
    calls = Delta(route)
    async with make_async_client() as client:
        paginator = client.paginate("server_list_all_vms")
        assert repr(paginator) == "<AsyncPaginator server_list_all_vms>"
        assert paginator.operation.id == "server_list_all_vms"
        assert [len(p) async for p in paginator.pages(max_pages=3)] == [2, 2, 2]
        assert calls() == 3
        assert [i["id"] for i in await paginator.to_list(limit=3)] == [1, 2, 3]
        assert calls() == 2
        assert [i["id"] for i in await paginator.to_list(limit=2)] == [1, 2]
        assert calls() == 1
        assert await paginator.first() == {"id": 1}
        assert calls() == 1
        assert len(await paginator.to_list()) == 10
        assert calls() == 5


@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_first_on_empty_list(
    make_client: Callable[..., Parspack],
    make_async_client: Callable[..., AsyncParspack],
    respx_mock: respx.MockRouter,
    mode: str,
) -> None:
    respx_mock.get(url__startswith=VMS).mock(return_value=httpx.Response(200, json={"vms": []}))
    if mode == "sync":
        assert make_client().paginate("server_list_all_vms").first() is None
    else:
        async with make_async_client() as client:
            assert await client.paginate("server_list_all_vms").first() is None


# --------------------------------------------------------------------------- errors


def test_error_on_page_two_sync(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__startswith=VMS).mock(side_effect=pager(FIVE_PAGES, status={2: 500}))
    seen: List[Any] = []
    with pytest.raises(ServerError) as info:
        for item in make_client().paginate("server_list_all_vms"):
            seen.append(item)
    assert seen == [{"id": 1}, {"id": 2}]
    assert info.value.status == 500


async def test_error_on_page_two_async(
    make_async_client: Callable[..., AsyncParspack], respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__startswith=VMS).mock(side_effect=pager(FIVE_PAGES, status={2: 500}))
    pages: List[Page[Any]] = []
    async with make_async_client() as client:
        with pytest.raises(ServerError):
            async for page in client.paginate("server_list_all_vms").pages():
                pages.append(page)
    assert len(pages) == 1 and pages[0].items == [{"id": 1}, {"id": 2}]


def test_requests_are_lazy(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=VMS).mock(side_effect=pager(FIVE_PAGES))
    make_client().paginate("server_list_all_vms")
    assert route.call_count == 0
