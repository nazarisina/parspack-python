"""Decoding, unwrapping and list extraction (DESIGN.md 7.5; 9.2 "response")."""

from __future__ import annotations

import json
from typing import Any, Callable, List, Optional, Tuple

import httpx
import pytest
import respx

from parspack import OPERATIONS, Ack, APIResponse, AsyncParspack, Page, Parspack
from parspack._operation import Operation, ResponseShape
from parspack._response import (
    ack_from_body,
    convert,
    decode_body,
    extract_list,
    follow,
    list_items,
    make_page,
    object_payload,
    resolve_model,
    unwrap,
)
from parspack.types.server.vms import Vm

VMS = "https://my.parspack.com/cserver/api/public/v1/vms"


def make_op(kind: str, path: Tuple[str, ...] = (), model: Optional[str] = None) -> Operation:
    return Operation(
        id="t_op",
        sdk_path="t.op",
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
        pagination=None,
        shape=ResponseShape(kind, path),
        accepts_api_key=None,
        model=model,
    )


def response(body: Any, op: Optional[Operation] = None, **kwargs: Any) -> APIResponse:
    kwargs.setdefault("headers", httpx.Headers())
    return APIResponse(
        status_code=kwargs.pop("status_code", 200),
        body=body,
        operation=op,
        attempts=1,
        elapsed=0.01,
        url="https://api.test/x",
        method="GET",
        **kwargs,
    )


# --------------------------------------------------------------------------- decode


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (b"", None),
        (b"  \r\n ", None),
        (b'{"a": 1}', {"a": 1}),
        (b"[1, 2]", [1, 2]),
        (b"true", True),
        (b'"quoted"', "quoted"),
        (b"plain text", "plain text"),
        ("سلام".encode(), "سلام"),
        (b"\xff\xfebroken", "��broken"),
    ],
)
def test_decode_body(content: bytes, expected: Any) -> None:
    assert decode_body(content) == expected


# --------------------------------------------------------------------------- unwrap

UNWRAP = [
    # Family A (cserver)
    ({"vm": {"id": 1}}, {"id": 1}),
    ({"vms": [{"id": 1}], "links": {"pages": {}}, "meta": {"total": 1}}, [{"id": 1}]),
    ({"action": {"id": 5, "status": "done"}}, {"id": 5, "status": "done"}),
    # Family B (CDN)
    ({"success": True, "message": "ok", "data": {"uuid": "z"}}, {"uuid": "z"}),
    ({"success": True, "data": [1], "meta": {"current_page": 1}}, [1]),
    # Family C (chost)
    ({"status": "success", "message": "ok", "code": "OK", "data": {"host": 1}}, {"host": 1}),
    # Family D (SSL)
    ({"message": "ok", "code": 200, "data": {"data": [1]}, "status": True}, {"data": [1]}),
    # Family E (PaaS)
    ({"success": True, "data": {"items": [1]}}, {"items": [1]}),
    # data not a container: single non-envelope key holding a container wins
    ({"data": "scalar", "result": {"a": 1}}, {"data": "scalar", "result": {"a": 1}}),
    (
        {"success": True, "data": None, "record": {"a": 1}},
        {"success": True, "data": None, "record": {"a": 1}},
    ),
    ({"success": True, "record": {"a": 1}}, {"a": 1}),
    ({"success": True, "records": []}, []),
    # nothing to unwrap
    ({"success": True, "message": "done"}, {"success": True, "message": "done"}),
    ({"a": {"x": 1}, "b": {"y": 2}}, {"a": {"x": 1}, "b": {"y": 2}}),
    ({"name": "scalar"}, {"name": "scalar"}),
    ([1, 2], [1, 2]),
    ("text", "text"),
    (None, None),
]


@pytest.mark.parametrize(("body", "expected"), UNWRAP)
def test_unwrap(body: Any, expected: Any) -> None:
    assert unwrap(body) == expected


# --------------------------------------------------------------------------- extract_list

EXTRACT = [
    ([1, 2], [1, 2]),
    ({"success": True, "data": [1]}, [1]),  # B / E
    ({"data": {"current_page": 1, "data": [1, 2], "last_page": 3}}, [1, 2]),  # D Laravel
    ({"data": {"records": [1], "meta": {"total": 1}}}, [1]),  # B logs
    ({"success": True, "data": {"items": [7], "total": 1}}, [7]),  # E
    ({"vms": [1], "links": {"pages": {}}, "meta": {"total": 1}}, [1]),  # A
    ({"data": [], "links": [], "errors": []}, []),
    ({"items": [1], "errors": ["x"], "links": ["y"]}, [1]),
    ({"data": {"a": [1], "b": [2]}}, None),
    ({"data": {"a": [1], "b": [2]}, "rows": [3]}, [3]),
    ({"a": [1], "b": [2]}, None),
    ({"message": "none"}, None),
    ("text", None),
    (None, None),
    (5, None),
]


@pytest.mark.parametrize(("body", "expected"), EXTRACT)
def test_extract_list(body: Any, expected: Optional[List[Any]]) -> None:
    assert extract_list(body) == expected


def test_follow() -> None:
    body = {"a": {"b": [1]}}
    assert follow(body, ("a", "b")) == [1]
    assert follow(body, ()) == body
    from parspack._response import _MISSING

    assert follow(body, ("a", "c")) is _MISSING
    assert follow(body, ("a", "b", "c")) is _MISSING
    assert follow([1], ("a",)) is _MISSING


# --------------------------------------------------------------------------- shape fallbacks


@pytest.mark.parametrize(
    ("body", "path", "expected"),
    [
        ({"vm": {"id": 1}}, ("vm",), {"id": 1}),
        ({"vm": {"id": 1}}, (), {"vm": {"id": 1}}),
        ({"data": {"id": 2}}, ("vm",), {"id": 2}),  # missing segment: unwrap(body)
        ({"success": True, "data": {"vm": None}}, ("data", "vm"), None),  # present but null
        ("text", ("vm",), "text"),
    ],
)
def test_object_payload(body: Any, path: Tuple[str, ...], expected: Any) -> None:
    assert object_payload(body, path) == expected


@pytest.mark.parametrize(
    ("body", "path", "expected"),
    [
        ({"vms": [1]}, ("vms",), [1]),
        ([1, 2], (), [1, 2]),
        ({"data": [3]}, ("vms",), [3]),  # missing: extract_list
        ({"vms": {"a": 1}, "items": [4]}, ("vms",), [4]),  # not an array: extract_list
        ({"data": {"records": [5]}}, ("data", "records"), [5]),
        ({"message": "nothing"}, ("vms",), []),  # nothing found: []
        (None, ("vms",), []),
    ],
)
def test_list_items(body: Any, path: Tuple[str, ...], expected: List[Any]) -> None:
    assert list_items(body, path) == expected


def test_page_keeps_the_raw_body_when_nothing_is_found() -> None:
    body = {"message": "nothing here", "count": 0}
    op = make_op("list", ("vms",))
    page = make_page(op, response(body, op), None, False)
    assert page.items == []
    assert page.raw == body


# --------------------------------------------------------------------------- Ack


@pytest.mark.parametrize(
    ("body", "ok"),
    [
        ({"success": True, "message": "Done"}, True),  # B / E
        ({"success": False, "message": "Nope"}, False),
        ({"success": "true"}, True),
        ({"success": 1}, True),
        ({"success": "1"}, True),
        ({"success": "false"}, False),
        ({"success": 0}, False),
        ({"success": None}, False),
        ({"status": "success", "message": "ok"}, True),  # C
        ({"status": "error", "message": "bad"}, False),
        ({"status": "FAILED"}, False),
        ({"status": "fail"}, False),
        ({"status": "failure"}, False),
        ({"status": "pending"}, True),
        ({"status": True, "code": 200, "message": "ok"}, True),  # D
        ({"status": False, "code": 400}, False),
        ({"status": 200}, True),
        ({"message": "Deleted"}, True),  # no flag at all
        ({"success": False, "status": "success"}, False),  # success wins over status
    ],
)
def test_ack_ok_per_family(body: Any, ok: bool) -> None:
    ack = ack_from_body(body)
    assert isinstance(ack, Ack)
    assert ack.ok is ok
    assert ack.raw == body


def test_ack_fields() -> None:
    ack = ack_from_body({"success": True, "message": "Done", "code": "C1"})
    assert (ack.message, ack.code, ack.data) == ("Done", "C1", None)
    ack = ack_from_body({"status": True, "code": 200, "message": 5})
    assert (ack.message, ack.code) == (None, 200)
    assert ack_from_body({"code": True}).code is None
    assert ack_from_body({"code": {"x": 1}}).code is None


def test_ack_data_only_when_body_carries_more_than_the_envelope() -> None:
    assert ack_from_body({"success": True, "data": {"id": 3}}).data == {"id": 3}
    assert ack_from_body({"success": True, "job": {"id": 4}}).data == {"id": 4}
    body = {"success": True, "message": "x", "meta": {}, "links": {}, "errors": []}
    assert ack_from_body(body).data is None


@pytest.mark.parametrize("body", [None, "Deleted", [1, 2]])
def test_ack_from_non_object(body: Any) -> None:
    ack = ack_from_body(body)
    assert ack.ok is True
    assert ack.data == body
    assert ack.raw == body


# --------------------------------------------------------------------------- APIResponse


def test_api_response_basics() -> None:
    headers = httpx.Headers({"cf-ray": "ray-1"})
    resp = response({"vm": {"id": 1}}, make_op("object", ("vm",)), headers=headers)
    assert resp.request_id == "ray-1"
    assert resp.json() == {"vm": {"id": 1}}
    assert resp.data == {"id": 1}
    assert repr(resp) == "<APIResponse t_op HTTP 200>"
    assert response(None).request_id is None
    assert repr(response(None)) == "<APIResponse GET https://api.test/x HTTP 200>"


@pytest.mark.parametrize(
    ("kind", "path", "body", "data", "parsed"),
    [
        ("list", ("vms",), {"vms": [1]}, [1], None),
        ("object", ("vm",), {"vm": {"id": 1}}, {"id": 1}, {"id": 1}),
        ("object", ("vm",), {"data": {"id": 2}}, {"id": 2}, {"id": 2}),
        ("unknown", (), {"success": True, "data": [1]}, [1], [1]),
        ("status", (), {"success": True, "data": {"x": 1}}, {"x": 1}, None),
        ("none", (), {"ignored": True}, {"ignored": True}, None),
    ],
)
def test_data_and_parse_by_shape(
    kind: str, path: Tuple[str, ...], body: Any, data: Any, parsed: Any
) -> None:
    op = make_op(kind, path)
    resp = response(body, op)
    assert resp.data == data
    result = resp.parse()
    if kind == "list":
        assert isinstance(result, Page)
        assert result.items == data
    elif kind == "status":
        assert isinstance(result, Ack)
        assert result.data == data
    else:
        assert result == parsed


def test_raw_response_data_and_parse_unwrap() -> None:
    resp = response({"success": True, "data": {"a": 1}})
    assert resp.data == {"a": 1}
    assert resp.parse() == {"a": 1}


def test_parse_with_model() -> None:
    op = make_op("object", ("vm",), model="server.vms:Vm")
    vm = response({"vm": {"id": 1, "name": "web", "memory": "2048"}}, op).parse()
    assert isinstance(vm, Vm)
    assert vm.memory == 2048
    page = response({"vms": [{"id": 1}]}, make_op("list", ("vms",), "server.vms:Vm")).parse()
    assert isinstance(page[0], Vm)
    # a payload that is not an object is returned as is
    assert response({"vm": "gone"}, op).parse() == "gone"


def test_convert_without_model_returns_payload() -> None:
    op = make_op("object", ("vm",))
    assert convert(op, response({"vm": {"id": 1}}, op), None, False) == {"id": 1}


def test_resolve_model() -> None:
    assert resolve_model(None) is None
    assert resolve_model("") is None
    assert resolve_model("server.vms:Vm") is Vm
    with pytest.raises(AttributeError):
        resolve_model("server.vms:NoSuchModel")


# --------------------------------------------------------------------------- through the clients


def test_text_plain_json_is_decoded(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__startswith=VMS).mock(
        return_value=httpx.Response(
            200,
            text=json.dumps({"vms": [{"id": 1}], "meta": {"total": 1}}),
            headers={"content-type": "text/plain; charset=utf-8"},
        )
    )
    resp = make_client().request("server_list_all_vms")
    assert resp.json() == {"vms": [{"id": 1}], "meta": {"total": 1}}
    page = resp.parse()
    assert isinstance(page, Page)
    assert isinstance(page[0], Vm)
    assert page.total == 1


async def test_empty_body_and_text_body_async(
    make_async_client: Callable[..., AsyncParspack], respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=VMS)
    async with make_async_client() as client:
        route.mock(return_value=httpx.Response(200, content=b""))
        resp = await client.request("server_list_all_vms")
        assert resp.json() is None
        assert resp.data == []
        page = await client.server.vms.list()
        assert page.items == [] and page.raw is None

        route.mock(return_value=httpx.Response(200, text="OK"))
        resp = await client.request("server_list_all_vms")
        assert resp.json() == "OK"


def test_typed_method_falls_back_when_shape_path_missing(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__startswith=VMS).mock(
        return_value=httpx.Response(200, json={"success": True, "data": [{"id": 9, "name": "x"}]})
    )
    page = make_client().server.vms.list()
    assert [vm.id for vm in page] == [9]
    assert isinstance(page[0], Vm)


def test_status_operation_returns_ack_and_none_operation_returns_none(
    make_client: Callable[..., Parspack], respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__regex=r".*/hosts/3/cms/find-user-cms$").mock(
        return_value=httpx.Response(200, json={"status": "error", "message": "nope"})
    )
    respx_mock.post(url__regex=r".*/firewalls/1/vms$").mock(
        return_value=httpx.Response(200, json={"ignored": True})
    )
    client = make_client()
    ack = client.hosting.cms.discover(host_id=3)
    assert isinstance(ack, Ack)
    assert ack.ok is False  # HTTP 2xx never raises; Ack reflects the envelope
    assert ack.message == "nope"
    assert client.server.firewalls.add_vms(firewall_id=1) is None
    assert OPERATIONS["server_add_vms_to_a_firewall"].shape.kind == "none"
