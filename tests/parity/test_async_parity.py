"""Sync / async parity (DESIGN.md 9.6).

- Every sync and async resource class exposes the same public methods with the same
  signatures (ignoring ``async`` and the ``Async`` prefix of types).
- Every helper and the paginator send the same HTTP requests and return equal results in
  both modes against the fake API.
"""

from __future__ import annotations

import importlib
import inspect
import json
import pkgutil
import re
from functools import cached_property
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple, Type

import anyio
import httpx
import pytest
import respx

import parspack._async.resources as async_resources
from parspack import AsyncPaginator, AsyncParspack, Paginator, Parspack
from parspack._async._products import AsyncProductsMixin
from parspack._async.raw import AsyncRawAPI
from parspack._sync._products import ProductsMixin
from parspack._sync.raw import RawAPI
from tests.conftest import TOKEN
from tests.fake_api import FakeAPI
from tests.helpers._shared import fresh_fake

# ======================================================================= method sets + signatures


def _module_pairs() -> Iterator[Tuple[str, Any, Any]]:
    for info in pkgutil.walk_packages(async_resources.__path__, async_resources.__name__ + "."):
        name = info.name
        sync_name = name.replace("parspack._async.", "parspack._sync.", 1)
        yield name, importlib.import_module(name), importlib.import_module(sync_name)
    yield (
        "parspack._async.resources",
        importlib.import_module("parspack._async.resources"),
        importlib.import_module("parspack._sync.resources"),
    )


def _class_pairs() -> List[Tuple[str, Type[Any], Type[Any]]]:
    pairs: List[Tuple[str, Type[Any], Type[Any]]] = []
    for name, amod, smod in _module_pairs():
        for cls_name, cls in vars(amod).items():
            if not (inspect.isclass(cls) and cls.__module__ == amod.__name__):
                continue
            assert cls_name.startswith("Async"), f"{name}.{cls_name}"
            sync_cls = getattr(smod, cls_name[len("Async") :], None)
            assert sync_cls is not None, f"no sync twin for {name}.{cls_name}"
            pairs.append((f"{name}.{cls_name}", cls, sync_cls))
    return pairs


CLASS_PAIRS = _class_pairs()


def _norm(text: str) -> str:
    text = re.sub(r"parspack\._(a?sync)\.", "parspack._X.", text)
    text = re.sub(r"<object object at 0x[0-9A-Fa-f]+>", "<unset>", text)  # per-module sentinels
    return text.replace("Async", "").replace("Awaitable", "")


def _public(cls: Type[Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for klass in reversed(cls.__mro__):
        if klass is object:
            continue
        for name, value in vars(klass).items():
            if not name.startswith("_"):
                out[name] = value
    return out


def _signature(value: Any) -> str:
    if isinstance(value, cached_property):
        return "cached_property -> " + _norm(str(inspect.signature(value.func).return_annotation))
    if isinstance(value, property):
        return "property"
    if callable(value):
        sig = inspect.signature(value)
        params = [
            (p.name, p.kind.name, repr(p.default), _norm(str(p.annotation)))
            for p in sig.parameters.values()
        ]
        return _norm(f"{params} -> {sig.return_annotation}")
    return f"attribute {type(value).__name__}"


def test_resource_classes_found() -> None:
    names = {pair[0].rsplit(".", 1)[1] for pair in CLASS_PAIRS}
    assert "AsyncServerVmsResource" in names
    assert "AsyncCdnProduct" in names
    assert len(CLASS_PAIRS) > 70


@pytest.mark.parametrize(
    ("name", "async_cls", "sync_cls"), CLASS_PAIRS, ids=[p[0] for p in CLASS_PAIRS]
)
def test_resource_method_parity(name: str, async_cls: Type[Any], sync_cls: Type[Any]) -> None:
    a, s = _public(async_cls), _public(sync_cls)
    assert sorted(a) == sorted(s)
    for method in a:
        assert _signature(a[method]) == _signature(s[method]), f"{name}.{method}"
        a_coro = inspect.iscoroutinefunction(a[method])
        assert not inspect.iscoroutinefunction(s[method])
        if isinstance(a[method], (cached_property, property)):
            continue
        # Typed calls are coroutines; *_iter returns a paginator at the call site.
        assert a_coro is (not method.endswith("_iter")), f"{name}.{method}"


@pytest.mark.parametrize(
    ("async_cls", "sync_cls", "renamed"),
    [
        (AsyncParspack, Parspack, {"aclose": "close"}),
        (AsyncProductsMixin, ProductsMixin, {}),
        (AsyncRawAPI, RawAPI, {}),
        (AsyncPaginator, Paginator, {}),
    ],
)
def test_hand_written_class_parity(
    async_cls: Type[Any], sync_cls: Type[Any], renamed: Dict[str, str]
) -> None:
    a = {renamed.get(k, k): v for k, v in _public(async_cls).items()}
    s = _public(sync_cls)
    assert sorted(a) == sorted(s)
    for method in a:
        if method == "operations":
            continue
        assert _signature(a[method]) == _signature(s[method]), method


def test_client_constructor_parity() -> None:
    a = inspect.signature(AsyncParspack.__init__).parameters
    s = inspect.signature(Parspack.__init__).parameters
    assert list(a) == list(s)
    for name in a:
        assert a[name].default == s[name].default, name
        assert a[name].kind == s[name].kind, name
        if name != "_sleep":
            assert _norm(str(a[name].annotation)) == _norm(str(s[name].annotation)), name


def test_coroutine_kinds_on_clients() -> None:
    for name in ("request", "wait_for_action", "find_vm", "resolve_vm", "find_zone"):
        assert inspect.iscoroutinefunction(getattr(AsyncParspack, name))
        assert not inspect.iscoroutinefunction(getattr(Parspack, name))
    for name in ("resolve_zone", "upsert_dns_record", "account_overview", "aclose"):
        assert inspect.iscoroutinefunction(getattr(AsyncParspack, name))
    for name in ("paginate", "prepare", "with_options"):
        assert not inspect.iscoroutinefunction(getattr(AsyncParspack, name))


# ======================================================================= same requests, same results

Setup = Callable[[FakeAPI], None]
Scenario = Tuple[str, Setup, Callable[[Any], Any], Dict[str, Any]]

VMS = [
    {"id": "1111-2222-3333-4444", "name": "web", "networks": {"v4": [{"ip_address": "1.1.1.1"}]}},
    {"id": "5555-6666-7777-8888", "name": "web-2", "networks": {}},
]
ZONES = [
    {"uuid": "z-1", "target_domain": "example.com"},
    {"uuid": "z-2", "target_domain": "shop.example.com"},
]
ZONE_UUID = "123e4567-e89b-12d3-a456-426614174000"


def _none(fake: FakeAPI) -> None:
    return None


def _vm_pages(fake: FakeAPI) -> None:
    fake.sequence(
        "server_list_all_vms",
        [
            httpx.Response(200, json={"vms": VMS[:1], "links": {"pages": {"next": "2"}}}),
            httpx.Response(200, json={"vms": VMS[1:], "links": {"pages": {}}}),
        ],
    )


def _zones(fake: FakeAPI) -> None:
    fake.set("cdn_get_service_list", {"data": ZONES})


def _action_progress(fake: FakeAPI) -> None:
    fake.sequence(
        "server_retrieve_an_action",
        [
            httpx.Response(200, json={"action": {"id": 5, "status": "in-progress"}}),
            httpx.Response(200, json={"action": {"id": 5, "status": "completed"}}),
        ],
    )


def _dns(fake: FakeAPI) -> None:
    fake.set(
        "cdn_index_dns_record",
        {"data": [{"host": "www", "type": "A", "ttl": 60, "records": [{"content": "1.1.1.1"}]}]},
    )


def _reserved(fake: FakeAPI) -> None:
    fake.set("server_list_all_vms", {"vms": VMS})
    fake.set("server_list_reserved_ips", {"reserved_ips": [{"ip": "9.9.9.9", "vm": None}]})


def _overview(fake: FakeAPI) -> None:
    fake.set("ssl_list_all_ssl_orders", httpx.Response(403, json={"message": "Forbidden"}))


SCENARIOS: List[Scenario] = [
    ("wait_for_action", _action_progress, lambda c: c.wait_for_action(5, poll_interval=2), {}),
    ("wait_for_action_vm", _none, lambda c: c.wait_for_action(5, vm_id="1"), {}),
    ("find_vm", _vm_pages, lambda c: c.find_vm("web"), {}),
    ("find_vm_reserved", _reserved, lambda c: c.find_vm("9.9.9.9"), {}),
    ("resolve_vm_id", _none, lambda c: c.resolve_vm("1111-2222-3333-4444"), {}),
    ("resolve_vm_name", _vm_pages, lambda c: c.resolve_vm("web-2"), {}),
    ("resolve_vm_ambiguous", _vm_pages, lambda c: c.resolve_vm("we"), {}),
    ("find_zone", _zones, lambda c: c.find_zone("a.shop.example.com"), {}),
    ("resolve_zone", _zones, lambda c: c.resolve_zone("https://www.example.com/x"), {}),
    ("resolve_zone_missing", _zones, lambda c: c.resolve_zone("nope.io"), {}),
    (
        "upsert_replace",
        _dns,
        lambda c: c.upsert_dns_record(
            ZONE_UUID, "www", "A", records=[{"content": "2.2.2.2"}, {"content": "3.3.3.3"}]
        ),
        {},
    ),
    (
        "upsert_append",
        _dns,
        lambda c: c.upsert_dns_record(ZONE_UUID, "www", "A", content="2.2.2.2", mode="append"),
        {},
    ),
    (
        "upsert_delete",
        _dns,
        lambda c: c.upsert_dns_record(ZONE_UUID, "www", "A", content="2.2.2.2", ttl=60),
        {"allow_destructive": True},
    ),
    (
        "upsert_created",
        _none,
        lambda c: c.upsert_dns_record(ZONE_UUID, "new", "TXT", content="v"),
        {},
    ),
    ("account_overview", _overview, lambda c: c.account_overview(max_items=2), {}),
    (
        "account_overview_some",
        _overview,
        lambda c: c.account_overview(products=["paas", "ssl"]),
        {"products": ["ssl"]},
    ),
    ("paginator_to_list", _vm_pages, lambda c: c.server.vms.list_iter(per_page=1).to_list(), {}),
    ("paginator_first", _vm_pages, lambda c: c.server.vms.list_iter().first(), {}),
    ("paginate_dicts", _vm_pages, lambda c: c.paginate("server.vms.list").to_list(limit=1), {}),
    ("paginator_pages", _vm_pages, lambda c: _collect_pages(c.server.vms.list_iter()), {}),
    ("paginator_iter", _vm_pages, lambda c: _collect_items(c.server.vms.list_iter()), {}),
]


def _collect_pages(paginator: Any) -> Any:
    if isinstance(paginator, AsyncPaginator):

        async def run() -> Any:
            return [len(page) async for page in paginator.pages(max_pages=5)]

        return run()
    return [len(page) for page in paginator.pages(max_pages=5)]


def _collect_items(paginator: Any) -> Any:
    if isinstance(paginator, AsyncPaginator):

        async def run() -> Any:
            return [item async for item in paginator]

        return run()
    return list(paginator)


def _plain(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return _plain(value.model_dump())
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


def _outcome(thunk: Callable[[], Any]) -> Any:
    try:
        return ("ok", _plain(thunk()))
    except Exception as exc:  # the error is part of the outcome being compared
        return ("raised", type(exc).__name__, str(exc), _plain(getattr(exc, "candidates", None)))


def _requests(fake: FakeAPI) -> List[Tuple[str, str, Optional[Any]]]:
    out = []
    for request in fake.all_requests():
        body = json.loads(request.content) if request.content else None
        out.append((request.method, str(request.url), body))
    return out


async def _await(value: Any) -> Any:
    return await value


def _run(mode: str, fake: FakeAPI, setup: Setup, call: Callable[[Any], Any], kw: Dict[str, Any]):
    fake.bodies.clear()
    fake.sequences.clear()
    fake.router.reset()
    setup(fake)
    if mode == "sync":
        client: Any = Parspack(token=TOKEN, _sleep=lambda s: None, _rng=lambda: 0.5, **kw)
        outcome = _outcome(lambda: call(client))
    else:
        client = AsyncParspack(token=TOKEN, _sleep=_async_noop, _rng=lambda: 0.5, **kw)

        def thunk() -> Any:
            value = call(client)
            return anyio.run(_await, value) if inspect.isawaitable(value) else value

        outcome = _outcome(thunk)
    return outcome, _requests(fake)


async def _async_noop(seconds: float) -> None:
    return None


@pytest.mark.parametrize(("name", "setup", "call", "kw"), SCENARIOS, ids=[s[0] for s in SCENARIOS])
def test_same_requests_and_results(
    name: str,
    setup: Setup,
    call: Callable[[Any], Any],
    kw: Dict[str, Any],
    respx_mock: respx.MockRouter,
) -> None:
    fake = fresh_fake(respx_mock)
    sync_outcome, sync_requests = _run("sync", fake, setup, call, kw)
    async_outcome, async_requests = _run("async", fake, setup, call, kw)
    assert sync_requests, "the scenario sent no request"
    if name.startswith("account_overview"):
        # Probes run concurrently in async mode: same requests, any order.
        assert sorted(async_requests, key=repr) == sorted(sync_requests, key=repr)
    else:
        assert async_requests == sync_requests
    assert async_outcome == sync_outcome
