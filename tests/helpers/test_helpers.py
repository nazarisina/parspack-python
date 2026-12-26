"""The helpers of DESIGN.md section 8, each scenario in sync and async mode."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

import httpx
import pytest

from parspack import (
    ActionFailedError,
    AmbiguousMatchError,
    APIError,
    InvalidRequestError,
    LookupFailedError,
    PartialFailureError,
    SafetyError,
    WaitTimeoutError,
)
from parspack.types.shared import AccountOverview, Action, DnsUpsertResult, VmMatch, ZoneMatch
from tests.fake_api import FakeAPI

from .conftest import Mode

ZONE_UUID = "123e4567-e89b-12d3-a456-426614174000"


def action_body(status: Optional[str], **extra: Any) -> Dict[str, Any]:
    return {"action": {"id": 42, "status": status, "type": "reboot", **extra}}


def responses(*bodies: Any) -> List[httpx.Response]:
    return [httpx.Response(200, json=b) for b in bodies]


def body_of(request: httpx.Request) -> Any:
    return json.loads(request.content) if request.content else None


def vm(id: str, name: str, *ips: str) -> Dict[str, Any]:
    return {
        "id": id,
        "name": name,
        "networks": {"v4": [{"ip_address": ip, "type": "public"} for ip in ips], "v6": []},
    }


# ======================================================================= wait_for_action


def test_wait_done_immediately(mode: Mode, fake: FakeAPI) -> None:
    polls: List[Any] = []
    client = mode.client()
    result = mode.call(client, "wait_for_action", " 1948325 ", on_poll=lambda *a: polls.append(a))
    assert isinstance(result, Action)
    assert result.id == 1948325 and result.status == "success"
    assert polls == [("success", 0.0)]
    [request] = fake.calls("server_retrieve_an_action")
    assert request.url.path.endswith("/api/public/v1/actions/1948325")
    assert mode.clock.sleeps == []


def test_wait_polls_until_done(mode: Mode, fake: FakeAPI) -> None:
    fake.sequence(
        "server_retrieve_an_action",
        responses(action_body("pending"), action_body("in-progress"), action_body("Completed")),
    )
    polls: List[Any] = []
    result = mode.call(
        mode.client(), "wait_for_action", 42, on_poll=lambda s, w: polls.append((s, w))
    )
    assert result.status == "Completed"
    assert polls == [("pending", 0.0), ("in-progress", 5.0), ("completed", 10.0)]
    assert mode.clock.sleeps == [5.0, 5.0]
    assert len(fake.calls("server_retrieve_an_action")) == 3


@pytest.mark.parametrize("status", sorted(["done", "finished", "succeeded", "complete"]))
def test_wait_done_statuses(mode: Mode, fake: FakeAPI, status: str) -> None:
    fake.set("server_retrieve_an_action", {"data": {"id": 1, "status": status.upper()}})
    assert mode.call(mode.client(), "wait_for_action", 1).id == 1


@pytest.mark.parametrize("status", ["errored", "Failed", "CANCELLED", "timeout", "aborted"])
def test_wait_failed(mode: Mode, fake: FakeAPI, status: str) -> None:
    fake.set("server_retrieve_an_action", action_body(status))
    with pytest.raises(ActionFailedError) as info:
        mode.call(mode.client(), "wait_for_action", 42)
    assert info.value.action.status == status
    assert status.lower() in str(info.value)


def test_wait_timeout(mode: Mode, fake: FakeAPI) -> None:
    fake.set("server_retrieve_an_action", action_body("in-progress"))
    with pytest.raises(WaitTimeoutError) as info:
        mode.call(mode.client(), "wait_for_action", 42, timeout=10, poll_interval=5)
    assert "still in-progress after 10 s" in str(info.value)
    assert info.value.action.id == 42
    assert mode.clock.sleeps == [5.0, 5.0]
    assert len(fake.calls("server_retrieve_an_action")) == 3


def test_wait_clamps(mode: Mode, fake: FakeAPI) -> None:
    fake.set("server_retrieve_an_action", {"action": {"id": 42}})
    with pytest.raises(WaitTimeoutError) as info:
        mode.call(mode.client(), "wait_for_action", 42, timeout=0.01, poll_interval=0)
    assert "still pending" in str(info.value)
    assert mode.clock.sleeps == [1.0]
    mode.clock.sleeps.clear()
    with pytest.raises(WaitTimeoutError):
        mode.call(mode.client(), "wait_for_action", 42, timeout=10**6, poll_interval=10**6)
    assert set(mode.clock.sleeps) == {120.0}
    assert len(mode.clock.sleeps) == 3600 // 120  # clamped to 3600 s: polls at 0, 120 … 3600


def test_wait_vm_and_reserved_ip_variants(mode: Mode, fake: FakeAPI) -> None:
    fake.set("server_retrieve_a_vm_action", action_body("done"))
    fake.set("server_retrieve_a_reserved_ip_action", action_body("done"))
    client = mode.client()
    mode.call(client, "wait_for_action", 7, vm_id="63e1-971a-654f-6bac")
    mode.call(client, "wait_for_action", 8, reserved_ip=" 1.2.3.4 ")
    [vm_req] = fake.calls("server_retrieve_a_vm_action")
    [rip_req] = fake.calls("server_retrieve_a_reserved_ip_action")
    assert vm_req.url.path.endswith("/vms/63e1-971a-654f-6bac/actions/7")
    assert rip_req.url.path.endswith("/reserved_ips/1.2.3.4/actions/8")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"action_id": "  "},
        {"action_id": 1, "vm_id": "a", "reserved_ip": "1.2.3.4"},
    ],
)
def test_wait_invalid(mode: Mode, fake: FakeAPI, kwargs: Dict[str, Any]) -> None:
    with pytest.raises(InvalidRequestError):
        mode.call(mode.client(), "wait_for_action", **kwargs)
    assert fake.all_requests() == []


def test_wait_respects_deny(mode: Mode, fake: FakeAPI) -> None:
    with pytest.raises(SafetyError):
        mode.call(mode.client(deny_operations=["server.actions.*"]), "wait_for_action", 1)
    assert fake.all_requests() == []


# ======================================================================= find_vm / resolve_vm

VMS = [
    vm("63e1-971a-654f-6bac", "web-1", "1.1.1.1"),
    vm("1111-2222-3333-4444", "web", "2.2.2.2"),
    vm("5555-6666-7777-8888", "db", "3.3.3.3"),
    vm("9999-aaaa-bbbb-cccc", "web-2"),
]


def test_find_vm_kinds(mode: Mode, fake: FakeAPI) -> None:
    fake.set("server_list_all_vms", {"vms": VMS})
    client = mode.client()
    matches = mode.call(client, "find_vm", " WEB ")
    assert all(isinstance(m, VmMatch) for m in matches)
    assert [(m.match, m.vm.id) for m in matches] == [
        ("name", "1111-2222-3333-4444"),
        ("name_partial", "63e1-971a-654f-6bac"),
        ("name_partial", "9999-aaaa-bbbb-cccc"),
    ]
    assert [m.match for m in mode.call(client, "find_vm", "3.3.3.3")] == ["ip"]
    assert [m.match for m in mode.call(client, "find_vm", "5555-6666-7777-8888")] == ["id"]
    request = fake.calls("server_list_all_vms")[0]
    assert request.url.params["per_page"] == "100"
    assert request.url.params["page"] == "1"
    assert fake.calls("server_list_reserved_ips") == []


def test_find_vm_pages(mode: Mode, fake: FakeAPI) -> None:
    fake.sequence(
        "server_list_all_vms",
        responses(
            {"vms": VMS[:2], "links": {"pages": {"next": "p2"}}},
            {"vms": VMS[2:], "links": {"pages": {}}},
        ),
    )
    matches = mode.call(mode.client(), "find_vm", "web-2")
    assert [m.vm.id for m in matches] == ["9999-aaaa-bbbb-cccc"]
    assert [r.url.params["page"] for r in fake.calls("server_list_all_vms")] == ["1", "2"]


def test_find_vm_max_pages(mode: Mode, fake: FakeAPI) -> None:
    fake.set("server_list_all_vms", lambda req: {
        "vms": [vm(f"id-{req.url.params['page']}", "x")],
        "links": {"pages": {"next": "more"}},
    })  # fmt: skip
    assert len(mode.call(mode.client(), "find_vm", "x", max_pages=3)) == 3
    assert len(mode.call(mode.client(), "find_vm", "x", max_pages=0)) == 1  # clamped to 1
    assert len(fake.calls("server_list_all_vms")) == 4


def test_find_vm_reserved_ip_fallback(mode: Mode, fake: FakeAPI) -> None:
    fake.set("server_list_all_vms", {"vms": VMS})
    fake.set(
        "server_list_reserved_ips",
        {
            "reserved_ips": [
                {"ip": "9.9.9.9", "vm": vm("aaaa-bbbb-cccc-dddd", "behind-rip")},
                {"ip": "8.8.8.8", "vm": None},
            ]
        },
    )
    client = mode.client()
    [assigned] = mode.call(client, "find_vm", "9.9.9.9")
    assert assigned.match == "reserved_ip"
    assert assigned.vm.id == "aaaa-bbbb-cccc-dddd"
    [unassigned] = mode.call(client, "find_vm", "8.8.8.8")
    assert unassigned.vm == {"reserved_ip": "8.8.8.8", "assigned": False}
    assert mode.call(client, "find_vm", "7.7.7.7") == []
    assert fake.calls("server_list_reserved_ips")[0].url.params["per_page"] == "100"
    assert len(fake.calls("server_list_reserved_ips")) == 3


def test_find_vm_reserved_ip_skipped_when_gated(mode: Mode, fake: FakeAPI) -> None:
    fake.set("server_list_all_vms", {"vms": VMS})
    client = mode.client(deny_operations=["server.reserved_ips.list"])
    assert mode.call(client, "find_vm", "9.9.9.9") == []
    assert fake.calls("server_list_reserved_ips") == []


def test_find_vm_empty_query(mode: Mode, fake: FakeAPI) -> None:
    with pytest.raises(InvalidRequestError):
        mode.call(mode.client(), "find_vm", "  ")
    assert fake.all_requests() == []


def test_resolve_vm_by_id_fetches_directly(mode: Mode, fake: FakeAPI) -> None:
    result = mode.call(mode.client(), "resolve_vm", " 63E1-971A-654F-6BAC ")
    assert result.id == "32a9-fd23-a271-7292"  # the example body
    [request] = fake.calls("server_retrieve_an_existing_vm")
    assert request.url.path.endswith("/vms/63E1-971A-654F-6BAC")
    assert fake.calls("server_list_all_vms") == []
    mode.call(mode.client(), "resolve_vm", "12345")
    assert len(fake.calls("server_retrieve_an_existing_vm")) == 2


def test_resolve_vm_by_name_and_ip(mode: Mode, fake: FakeAPI) -> None:
    fake.set("server_list_all_vms", {"vms": VMS})
    client = mode.client()
    assert mode.call(client, "resolve_vm", "web").id == "1111-2222-3333-4444"
    assert mode.call(client, "resolve_vm", "1.1.1.1").name == "web-1"


def test_resolve_vm_ambiguous_exact(mode: Mode, fake: FakeAPI) -> None:
    fake.set("server_list_all_vms", {"vms": [vm("a", "twin", "1.1.1.1"), vm("b", "twin")]})
    with pytest.raises(AmbiguousMatchError) as info:
        mode.call(mode.client(), "resolve_vm", "twin")
    assert [c["id"] for c in info.value.candidates] == ["a", "b"]
    assert info.value.candidates[0]["public_ipv4"] == ["1.1.1.1"]


def test_resolve_vm_only_partial(mode: Mode, fake: FakeAPI) -> None:
    fake.set("server_list_all_vms", {"vms": VMS})
    with pytest.raises(AmbiguousMatchError) as info:
        mode.call(mode.client(), "resolve_vm", "eb-")
    assert 'Did you mean: "web-1", "web-2"?' in str(info.value)


def test_resolve_vm_not_found(mode: Mode, fake: FakeAPI) -> None:
    fake.set("server_list_all_vms", {"vms": VMS})
    with pytest.raises(LookupFailedError) as info:
        mode.call(mode.client(), "resolve_vm", "nothing")
    assert not isinstance(info.value, AmbiguousMatchError)


def test_resolve_vm_unassigned_reserved_ips(mode: Mode, fake: FakeAPI) -> None:
    fake.set("server_list_all_vms", {"vms": []})
    fake.set(
        "server_list_reserved_ips",
        {"reserved_ips": [{"ip": "8.8.8.8"}, {"ip": "8.8.8.8", "vm": None}]},
    )
    with pytest.raises(AmbiguousMatchError) as info:
        mode.call(mode.client(), "resolve_vm", "8.8.8.8")
    assert info.value.candidates == [{"reserved_ip": "8.8.8.8", "assigned": False}] * 2
    fake.set("server_list_reserved_ips", {"reserved_ips": [{"ip": "8.8.8.8"}]})
    assert mode.call(mode.client(), "resolve_vm", "8.8.8.8") == {
        "reserved_ip": "8.8.8.8",
        "assigned": False,
    }


# ======================================================================= find_zone / resolve_zone

ZONES = [
    {"uuid": "u-1", "target_domain": "example.com", "status": "active"},
    {"uuid": "u-2", "target_domain": "shop.example.com"},
    {"uuid": "u-3", "target_domain": "twin.org"},
    {"uuid": "u-4", "target_domain": "twin.org"},
    {"id": "noid", "target_domain": "nouuid.net"},
]


def test_find_zone_default_example(mode: Mode, fake: FakeAPI) -> None:
    matches = mode.call(mode.client(), "find_zone", "HTTPS://Miller.com/path")
    assert all(isinstance(m, ZoneMatch) for m in matches)
    assert [(m.match, m.zone.uuid) for m in matches] == [
        ("domain", "123e4567-e89b-12d3-a456-426614174000")
    ]
    assert len(fake.calls("cdn_get_service_list")) == 1


def test_find_zone_kinds(mode: Mode, fake: FakeAPI) -> None:
    fake.set("cdn_get_service_list", {"success": True, "data": ZONES})
    client = mode.client()
    assert [
        (m.match, m.zone.uuid) for m in mode.call(client, "find_zone", "a.shop.example.com")
    ] == [
        ("parent_zone", "u-2"),
        ("parent_zone", "u-1"),
    ]
    assert [m.match for m in mode.call(client, "find_zone", "u-3")] == ["uuid"]
    assert [m.match for m in mode.call(client, "find_zone", "exam")] == ["partial", "partial"]
    with pytest.raises(InvalidRequestError):
        mode.call(client, "find_zone", " ")


def test_find_zone_unexpected_body(mode: Mode, fake: FakeAPI) -> None:
    fake.set("cdn_get_service_list", {"success": True, "data": None})
    assert mode.call(mode.client(), "find_zone", "example.com") == []


def test_resolve_zone_uuid_without_listing(mode: Mode, fake: FakeAPI) -> None:
    zone = mode.call(mode.client(), "resolve_zone", f" {ZONE_UUID.upper()} ")
    assert zone.uuid == ZONE_UUID.upper()
    assert fake.all_requests() == []


def test_resolve_zone_most_specific_parent(mode: Mode, fake: FakeAPI) -> None:
    fake.set("cdn_get_service_list", {"data": ZONES})
    client = mode.client()
    assert mode.call(client, "resolve_zone", "a.shop.example.com").uuid == "u-2"
    assert mode.call(client, "resolve_zone", "www.example.com").uuid == "u-1"
    assert mode.call(client, "resolve_zone", "shop.example.com").uuid == "u-2"


def test_resolve_zone_ambiguous_and_missing(mode: Mode, fake: FakeAPI) -> None:
    fake.set("cdn_get_service_list", {"data": ZONES})
    client = mode.client()
    with pytest.raises(AmbiguousMatchError) as info:
        mode.call(client, "resolve_zone", "twin.org")
    assert [c["uuid"] for c in info.value.candidates] == ["u-3", "u-4"]
    with pytest.raises(AmbiguousMatchError):
        mode.call(client, "resolve_zone", "www.twin.org")
    with pytest.raises(AmbiguousMatchError) as partial:
        mode.call(client, "resolve_zone", "xample")
    assert "Did you mean" in str(partial.value)
    with pytest.raises(LookupFailedError):
        mode.call(client, "resolve_zone", "absent.io")


# ======================================================================= upsert_dns_record


def dns_entry(host: str, type: str, *contents: str, ttl: Any = 3600, proxy: Any = "direct") -> Any:
    return {
        "host": host,
        "type": type,
        "ttl": ttl,
        "proxy": proxy,
        "records": [{"content": c, "port": None, "disabled": False} for c in contents],
    }


def set_records(fake: FakeAPI, *entries: Any) -> None:
    fake.set("cdn_index_dns_record", {"success": True, "data": list(entries)})


def writes(fake: FakeAPI) -> List[Any]:
    ops = ("cdn_store_dns_record", "cdn_update_dns_record", "cdn_delete_dns_record")
    out = []
    for request in fake.all_requests():
        for op in ops:
            if request in fake.calls(op):
                out.append((op, body_of(request)))
    return out


@pytest.mark.parametrize(
    "kwargs",
    [
        {"zone": "", "host": "www", "type": "A", "content": "1.2.3.4"},
        {"zone": ZONE_UUID, "host": " ", "type": "A", "content": "1.2.3.4"},
        {"zone": ZONE_UUID, "host": "www", "type": "PTR", "content": "x"},
        {"zone": ZONE_UUID, "host": "www", "type": "A", "content": "1", "mode": "merge"},
        {"zone": ZONE_UUID, "host": "www", "type": "A"},
        {"zone": ZONE_UUID, "host": "www", "type": "A", "records": [{"port": 1}, "x"]},
        {"zone": ZONE_UUID, "host": "www", "type": "A", "content": "1", "ttl": 3},
        {"zone": ZONE_UUID, "host": "www", "type": "A", "content": "1", "proxy": "cdn"},
    ],
)
def test_upsert_validation(mode: Mode, fake: FakeAPI, kwargs: Dict[str, Any]) -> None:
    with pytest.raises(InvalidRequestError):
        mode.call(mode.client(), "upsert_dns_record", **kwargs)
    assert fake.all_requests() == []


def test_upsert_created(mode: Mode, fake: FakeAPI) -> None:
    set_records(fake, dns_entry("other", "A", "9.9.9.9"), dns_entry("www", "CNAME", "x.com"))
    result = mode.call(
        mode.client(),
        "upsert_dns_record",
        ZONE_UUID,
        "www",
        "a",
        records=[{"content": "1.2.3.4"}, {"content": "5.6.7.8", "port": ""}],
    )
    assert isinstance(result, DnsUpsertResult)
    assert result.action == "created"
    assert result.type == "A" and result.ttl == 3600 and result.proxy == "direct"
    assert result.records == [{"content": "1.2.3.4"}, {"content": "5.6.7.8"}]
    assert result.previous_records == []
    assert [s["ok"] for s in result.steps] == [True, True]
    assert writes(fake) == [
        (
            "cdn_store_dns_record",
            {"host": "www", "type": "A", "ttl": 3600, "proxy": "direct", "record": {"content": c}},
        )
        for c in ("1.2.3.4", "5.6.7.8")
    ]
    [listing] = fake.calls("cdn_index_dns_record")
    assert ZONE_UUID in listing.url.path


def test_upsert_created_when_entry_has_no_records(mode: Mode, fake: FakeAPI) -> None:
    set_records(fake, {"host": "www", "type": "A", "ttl": "600", "records": None})
    result = mode.call(mode.client(), "upsert_dns_record", ZONE_UUID, "www", "A", content="1.2.3.4")
    assert result.action == "created"
    assert result.ttl == 600  # the existing entry's ttl, from a string


def test_upsert_resolves_zone_by_domain(mode: Mode, fake: FakeAPI) -> None:
    fake.set("cdn_get_service_list", {"data": ZONES})
    set_records(fake)
    result = mode.call(
        mode.client(), "upsert_dns_record", "api.shop.example.com", "api", "TXT", content="v=1"
    )
    assert result.zone_uuid == "u-2"
    assert result.action == "created"


def test_upsert_zone_without_uuid(mode: Mode, fake: FakeAPI) -> None:
    fake.set("cdn_get_service_list", {"data": ZONES})
    with pytest.raises(InvalidRequestError, match="has no uuid"):
        mode.call(mode.client(), "upsert_dns_record", "nouuid.net", "@", "A", content="1.1.1.1")


def test_upsert_append(mode: Mode, fake: FakeAPI) -> None:
    set_records(fake, dns_entry("", "MX", "mx1.example.com.", ttl=3600, proxy="direct"))
    client = mode.client()
    unchanged = mode.call(
        client, "upsert_dns_record", ZONE_UUID, "@", "MX", content="mx1.example.com", mode="append"
    )
    assert unchanged.action == "unchanged"
    assert unchanged.records == [{"content": "mx1.example.com."}]
    assert writes(fake) == []

    appended = mode.call(
        client,
        "upsert_dns_record",
        ZONE_UUID,
        "@",
        "MX",
        records=[{"content": "mx1.example.com"}, {"content": "mx2.example.com", "priority": 20}],
        mode="append",
    )
    assert appended.action == "appended"
    assert appended.previous_records == [{"content": "mx1.example.com."}]
    assert writes(fake) == [
        (
            "cdn_store_dns_record",
            {
                "host": "@",
                "type": "MX",
                "ttl": 3600,
                "proxy": "direct",
                "record": {"content": "mx2.example.com", "priority": 20},
            },
        )
    ]


def test_upsert_append_settings_changed(mode: Mode, fake: FakeAPI) -> None:
    set_records(fake, dns_entry("www.", "A", "1.1.1.1", proxy="cdn-smart-caching"))
    client = mode.client()
    updated = mode.call(
        client, "upsert_dns_record", ZONE_UUID, "WWW", "A", content="1.1.1.1", ttl=60,
        mode="append",
    )  # fmt: skip
    assert updated.action == "updated"
    assert updated.ttl == 60 and updated.proxy == "cdn-smart-caching"
    assert writes(fake) == [
        (
            "cdn_update_dns_record",
            {
                "host": "WWW",
                "type": "A",
                "ttl": 60,
                "proxy": "cdn-smart-caching",
                "records": [{"content": "1.1.1.1"}],
            },
        )
    ]
    both = mode.call(
        client, "upsert_dns_record", ZONE_UUID, "www", "A", content="2.2.2.2", proxy="direct",
        mode="append",
    )  # fmt: skip
    assert both.action == "appended"
    assert [w[0] for w in writes(fake)][1:] == ["cdn_update_dns_record", "cdn_store_dns_record"]


def test_upsert_replace_unchanged(mode: Mode, fake: FakeAPI) -> None:
    set_records(fake, dns_entry("www", "A", "1.1.1.1", "2.2.2.2", ttl=600, proxy="direct"))
    result = mode.call(
        mode.client(), "upsert_dns_record", ZONE_UUID, "www", "A",
        records=[{"content": "2.2.2.2"}, {"content": "1.1.1.1"}], ttl=600, proxy="direct",
    )  # fmt: skip
    assert result.action == "unchanged"
    assert result.previous_records == []
    assert writes(fake) == []


def test_upsert_replace_fewer_needs_allow_destructive(mode: Mode, fake: FakeAPI) -> None:
    set_records(fake, dns_entry("www", "A", "1.1.1.1", "2.2.2.2", "3.3.3.3"))
    with pytest.raises(SafetyError) as info:
        mode.call(mode.client(), "upsert_dns_record", ZONE_UUID, "www", "A", content="2.2.2.2")
    err = info.value
    assert err.operation_id == "cdn_delete_dns_record"
    assert err.reason == "destructive"
    assert "1.1.1.1, 3.3.3.3" in str(err)
    assert 'mode="append"' in str(err)
    assert writes(fake) == []


def test_upsert_replace_fewer_deletes_then_updates(mode: Mode, fake: FakeAPI) -> None:
    set_records(fake, dns_entry("www", "A", "1.1.1.1", "2.2.2.2", "3.3.3.3"))
    result = mode.call(
        mode.client(allow_destructive=True),
        "upsert_dns_record", ZONE_UUID, "www", "A", content="2.2.2.2",
    )  # fmt: skip
    assert result.action == "replaced"
    assert result.records == [{"content": "2.2.2.2"}]
    assert len(result.previous_records) == 3
    assert writes(fake) == [
        ("cdn_delete_dns_record", {"host": "www", "type": "A", "record": {"content": "1.1.1.1"}}),
        ("cdn_delete_dns_record", {"host": "www", "type": "A", "record": {"content": "3.3.3.3"}}),
        (
            "cdn_update_dns_record",
            {
                "host": "www",
                "type": "A",
                "ttl": 3600,
                "proxy": "direct",
                "records": [{"content": "2.2.2.2"}],
            },
        ),
    ]


def test_upsert_replace_more_updates_and_stores(mode: Mode, fake: FakeAPI) -> None:
    set_records(fake, dns_entry("www", "A", "1.1.1.1"))
    result = mode.call(
        mode.client(), "upsert_dns_record", ZONE_UUID, "www", "A",
        records=[{"content": "7.7.7.7"}, {"content": "8.8.8.8"}],
    )  # fmt: skip
    assert result.action == "updated"
    assert [(w[0], w[1].get("records") or w[1].get("record")) for w in writes(fake)] == [
        ("cdn_update_dns_record", [{"content": "7.7.7.7"}]),
        ("cdn_store_dns_record", {"content": "8.8.8.8"}),
    ]


def test_upsert_partial_failure(mode: Mode, fake: FakeAPI) -> None:
    set_records(fake, dns_entry("www", "A", "1.1.1.1"))
    fake.set(
        "cdn_store_dns_record",
        httpx.Response(422, json={"success": False, "message": "bad record"}),
    )
    with pytest.raises(PartialFailureError) as info:
        mode.call(
            mode.client(), "upsert_dns_record", ZONE_UUID, "www", "A",
            records=[{"content": "7.7.7.7"}, {"content": "8.8.8.8"}],
        )  # fmt: skip
    err = info.value
    assert isinstance(err.__cause__, APIError)
    assert err.result.action == "failed"
    steps = err.result.steps
    assert [(s["operation"], s["ok"]) for s in steps] == [
        ("cdn_update_dns_record", True),
        ("cdn_store_dns_record", False),
    ]
    assert "bad record" in steps[1]["error"]


def test_upsert_first_write_failure_raises_api_error(mode: Mode, fake: FakeAPI) -> None:
    set_records(fake)
    fake.set("cdn_store_dns_record", httpx.Response(422, json={"message": "nope"}))
    with pytest.raises(APIError) as info:
        mode.call(mode.client(), "upsert_dns_record", ZONE_UUID, "www", "A", content="1.1.1.1")
    assert not isinstance(info.value, PartialFailureError)


def test_upsert_read_only_raises_safety_error(mode: Mode, fake: FakeAPI) -> None:
    set_records(fake)
    with pytest.raises(SafetyError) as info:
        mode.call(
            mode.client(read_only=True), "upsert_dns_record", ZONE_UUID, "www", "A", content="1"
        )
    assert info.value.reason == "read_only"
    assert writes(fake) == []


# ======================================================================= account_overview


def set_overview(fake: FakeAPI) -> None:
    fake.set(
        "server_list_all_vms",
        {"vms": [vm("a", "one", "1.1.1.1"), vm("b", "two")], "meta": {"total": 5},
         "links": {"pages": {"next": "x"}}},
    )  # fmt: skip
    fake.set("cdn_get_service_list", {"success": True, "data": [{"uuid": "u", "domain": "d.com"}]})
    fake.set("ssl_list_all_ssl_orders", httpx.Response(401, json={"message": "Unauthenticated."}))
    fake.set("domain_list_domains", {"data": []})

    def broken(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    fake.set("hosting_retrieve_client_hosts", broken)
    fake.set(
        "paas_list_applications",
        {
            "data": [
                {"metadata": {"name": "app", "applicationName": "app"}},
                {"metadata": {"name": "app-db", "applicationName": "app"}},
            ]
        },
    )


def test_account_overview(mode: Mode, fake: FakeAPI) -> None:
    set_overview(fake)
    overview = mode.call(mode.client(max_retries=0), "account_overview")
    assert isinstance(overview, AccountOverview)
    p = overview.products
    assert list(p) == ["server", "cdn", "ssl", "domain", "hosting", "paas"]
    assert (p["server"].status, p["server"].count, p["server"].more_pages) == ("ok", 5, True)
    assert p["server"].operation == "server_list_all_vms"
    assert [i["public_ipv4"] for i in p["server"].items] == [["1.1.1.1"], []]
    assert (p["cdn"].count, p["cdn"].items[0]["domain"]) == (1, "d.com")
    assert (p["ssl"].status, p["ssl"].http_status) == ("error", 401)
    assert p["ssl"].note is not None and "token itself is valid" in p["ssl"].note
    assert (p["domain"].status, p["domain"].count) == ("ok", 0)
    assert p["hosting"].status == "error"
    assert p["hosting"].http_status is None and "ConnectError" in (p["hosting"].error or "")
    assert p["hosting"].note is None
    assert (p["paas"].count, p["paas"].items[0]["name"]) == (1, "app")
    assert overview.summary == (
        "Cloud Server: 5 VMs · CDN: 1 zone · SSL: error (HTTP 401) · Domains: 0 domains · "
        "Hosting: error · PaaS: 1 application"
    )
    assert fake.calls("server_list_all_vms")[0].url.params["per_page"] == "100"
    assert fake.calls("domain_list_domains")[0].url.params["perpage"] == "100"


def test_account_overview_filters_and_skips(mode: Mode, fake: FakeAPI) -> None:
    set_overview(fake)
    client = mode.client(products=["server", "ssl"])
    overview = mode.call(client, "account_overview", products=["cdn", "ssl"], max_items=0)
    assert list(overview.products) == ["cdn", "ssl"]
    assert overview.products["cdn"].status == "skipped"
    assert overview.products["ssl"].status == "error"
    assert overview.products["ssl"].note is None  # nothing else succeeded
    assert overview.summary == "CDN: skipped · SSL: error (HTTP 401)"
    assert fake.calls("cdn_get_service_list") == []


def test_account_overview_max_items(mode: Mode, fake: FakeAPI) -> None:
    set_overview(fake)
    overview = mode.call(mode.client(), "account_overview", products=["server"], max_items=1)
    assert len(overview.products["server"].items) == 1
    none = mode.call(mode.client(), "account_overview", products=["server"], max_items=-5)
    assert none.products["server"].items == []


@pytest.mark.parametrize("products", ["server", ["server", "bogus"]])
def test_account_overview_invalid_products(mode: Mode, fake: FakeAPI, products: Any) -> None:
    with pytest.raises(InvalidRequestError):
        mode.call(mode.client(), "account_overview", products=products)
    assert fake.all_requests() == []


def test_account_overview_default_examples(mode: Mode, fake: FakeAPI) -> None:
    overview = mode.call(mode.client(), "account_overview")
    assert {p.status for p in overview.products.values()} == {"ok"}
    assert len(fake.all_requests()) == 6


def test_account_overview_denied_product_is_an_error(mode: Mode, fake: FakeAPI) -> None:
    overview = mode.call(
        mode.client(deny_operations=["cdn.*"]), "account_overview", products=["cdn", "paas"]
    )
    assert overview.products["cdn"].status == "error"
    assert "deny_operations" in (overview.products["cdn"].error or "")
    assert overview.products["paas"].status == "ok"
