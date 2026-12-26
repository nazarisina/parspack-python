"""Pure logic of the helpers (DESIGN.md section 8; port of core's curated.ts / resolve.ts)."""

from __future__ import annotations

from typing import Any, Dict, List

import pytest

from parspack import AmbiguousMatchError, LookupFailedError
from parspack import _helpers_core as core


def vm(id: str, name: str, *ips: str, v6: Any = None) -> Dict[str, Any]:
    return {
        "id": id,
        "name": name,
        "networks": {
            "v4": [{"ip_address": ip, "type": "public"} for ip in ips],
            "v6": v6 or [],
        },
    }


# ----------------------------------------------------------------------- constants


def test_constants() -> None:
    done = "completed complete success succeeded successful done finished"
    failed = "errored error failed failure canceled cancelled aborted timeout"
    assert set(done.split()) == core.DONE_STATUSES
    assert set(failed.split()) == core.FAILED_STATUSES
    assert core.DNS_TYPES == ("A", "CNAME", "NS", "MX", "TXT", "SRV", "CAA")
    assert 3600 in core.DNS_TTLS and 1 in core.DNS_TTLS and 3 not in core.DNS_TTLS
    assert core.DNS_PROXY[0] == "direct"
    assert set(core.PROBES) == {"server", "cdn", "ssl", "domain", "hosting", "paas"}
    assert core.PROBES["domain"][1] == {"perpage": 100}
    assert core.PROBES["server"][1] == {"per_page": 100}


@pytest.mark.parametrize(
    ("value", "ok"),
    [
        ("63e1-971a-654f-6bac", True),
        ("63E1-971A-654F-6BAC", True),
        ("12345", True),
        ("63e1-971a-654f", False),
        ("web-1", False),
        ("1.2.3.4", False),
    ],
)
def test_vm_id_regex(value: str, ok: bool) -> None:
    assert bool(core.VM_ID.match(value)) is ok


def test_uuid_regex() -> None:
    assert core.UUID.match("123e4567-e89b-12d3-a456-426614174000")
    assert core.UUID.match("123E4567-E89B-12D3-A456-426614174000")
    assert not core.UUID.match("123e4567-e89b-12d3-a456")


# ----------------------------------------------------------------------- actions


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"action": {"id": 1}, "data": {"id": 2}}, {"id": 1}),
        ({"data": {"id": 2}}, {"id": 2}),
        ({"id": 3, "status": "x"}, {"id": 3, "status": "x"}),
        ({"action": "nope", "id": 4}, {"action": "nope", "id": 4}),
        ([1, 2], {}),
        (None, {}),
    ],
)
def test_action_of(body: Any, expected: Dict[str, Any]) -> None:
    assert core.action_of(body) == expected


# ----------------------------------------------------------------------- summaries


def test_vm_summary_full() -> None:
    data = {
        "id": "a",
        "name": "web",
        "status": "active",
        "vcpus": 2,
        "memory": 2048,
        "disk": 40,
        "size": {"slug": "s-2"},
        "region": {"name": "Tehran"},
        "image": {"slug": "ubuntu"},
        "locked": True,
        "networks": {
            "v4": [
                {"ip_address": "1.1.1.1", "type": "public"},
                {"ip_address": "10.0.0.1", "type": "private"},
                "junk",
            ],
            "v6": [{"ip_address": "::1"}],
        },
    }
    assert core.vm_summary(data) == {
        "id": "a",
        "name": "web",
        "status": "active",
        "vcpus": 2,
        "memory_mb": 2048,
        "disk_gb": 40,
        "size": "s-2",
        "region": "Tehran",
        "image": "ubuntu",
        "public_ipv4": ["1.1.1.1"],
        "private_ipv4": ["10.0.0.1"],
        "ipv6": ["::1"],
        "locked": True,
    }


def test_vm_summary_minimal() -> None:
    out = core.vm_summary({"size_slug": "x", "region": {"slug": "thr1"}, "image": {"name": "U"}})
    assert out["size"] == "x" and out["region"] == "thr1" and out["image"] == "U"
    assert "ipv6" not in out and "locked" not in out
    assert core.vm_summary("str") == {"value": "str"}


def test_vm_ips() -> None:
    data = vm("a", "n", "1.1.1.1", v6=[{"ip_address": "ABCD::1"}, {"other": 1}, "x"])
    assert core.vm_ips(data) == ["1.1.1.1", "abcd::1"]
    assert core.vm_ips(None) == []
    assert core.vm_ips({"networks": None}) == []


def test_other_summaries() -> None:
    assert core.zone_summary({"uuid": "u", "domain": "d.com"})["domain"] == "d.com"
    assert core.zone_summary({"target_domain": "t.com", "domain": "d"})["domain"] == "t.com"
    assert core.host_summary({"id": 1, "nextduedate": "2025"}) == {
        "id": 1,
        "domain": None,
        "status": None,
        "type": None,
        "plan": None,
        "location": None,
        "next_due": "2025",
        "billing_cycle": None,
    }
    assert core.ssl_summary({"id": 1, "wildcard": 1, "invoice_status": "paid"})["wildcard"] is True
    assert core.ssl_summary({"id": 1})["paid"] is None
    assert core.domain_summary({"nextduedate": "n"})["expires"] == "n"
    assert core.domain_summary({"expirydate": "e", "nextduedate": "n"})["expires"] == "e"
    for fn in (
        core.zone_summary,
        core.host_summary,
        core.ssl_summary,
        core.domain_summary,
        core.paas_app_summary,
    ):
        assert fn(7) == {"value": 7}


def test_paas_app_summary() -> None:
    app = {
        "kind": "app",
        "metadata": {"name": "n", "applicationName": "n", "namespace": "ns", "templateName": "t"},
        "status": {"phase": "Running", "ready": True, "replicas": 2},
        "relations": {"domains": [{"domain": "a.com"}, {"domain": ""}, "x"]},
    }
    out = core.paas_app_summary(app)
    assert out["template"] == "t"
    assert out["domains"] == ["a.com"]
    assert out["phase"] == "Running"
    assert core.paas_app_summary({})["domains"] is None


def test_paas_count() -> None:
    rows = [
        {"metadata": {"name": "a", "applicationName": "a"}},
        {"metadata": {"name": "a-db", "applicationName": "a"}},
        {"metadata": {"name": "b", "applicationName": "b"}},
        "junk",
    ]
    assert core.paas_count(rows) == 2
    assert core.paas_count([{"metadata": {"name": "x"}}, {}]) == 2
    assert core.paas_count([{"metadata": {}}]) == 1  # None == None does not count
    assert core.paas_count([]) == 0


# ----------------------------------------------------------------------- matching


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Example.COM", "example.com"),
        ("https://www.example.com:8443/path?q=1#x", "www.example.com"),
        ("example.com.", "example.com"),
        ("  http://a.b/  ", "a.b"),
        ("a.b#frag", "a.b"),
    ],
)
def test_normalize_domain(raw: str, expected: str) -> None:
    assert core.normalize_domain(raw) == expected


@pytest.mark.parametrize(
    ("q", "ok"), [("1.2.3.4", True), ("10.0", True), ("::1", True), ("web", False), ("1a", False)]
)
def test_looks_like_ip(q: str, ok: bool) -> None:
    assert core.looks_like_ip(q) is ok


def test_match_vms_kinds_and_order() -> None:
    vms: List[Any] = [
        vm("1111-2222-3333-4444", "web-partial"),
        vm("b", "web", "9.9.9.9"),
        vm("web", "other"),
        vm("c", "x", "web"),
        "junk",
        vm("d", "nothing"),
    ]
    out = core.match_vms(vms, " WEB ")
    assert [(k, v["id"]) for k, v in out] == [
        ("id", "web"),
        ("ip", "c"),
        ("name", "b"),
        ("name_partial", "1111-2222-3333-4444"),
    ]
    assert core.match_vms(vms, "9.9.9.9")[0][0] == "ip"
    assert core.match_vms(vms, "zzz") == []


def test_match_vms_ipv6_case_insensitive() -> None:
    vms = [vm("a", "n", v6=[{"ip_address": "2001:DB8::1"}])]
    assert core.match_vms(vms, "2001:db8::1") == [("ip", vms[0])]


def test_match_reserved_ips() -> None:
    assigned = {"id": "vm1"}
    reserved = [
        {"ip": "1.2.3.4", "vm": assigned},
        {"ip": "5.6.7.8", "vm": None},
        {"ip": "9.9.9.9"},
        "junk",
    ]
    assert core.match_reserved_ips(reserved, "1.2.3.4") == [("reserved_ip", assigned)]
    assert core.match_reserved_ips(reserved, " 5.6.7.8 ") == [
        ("reserved_ip", {"reserved_ip": "5.6.7.8", "assigned": False})
    ]
    assert core.match_reserved_ips(reserved, "4.4.4.4") == []


ZONES = [
    {"uuid": "u-short", "target_domain": "example.com"},
    {"uuid": "u-long", "target_domain": "shop.example.com"},
    {"uuid": "u-other", "domain": "other.org"},
    {"id": "ZONEID", "target_domain": "zid.net"},
    {"uuid": "u-none"},
    "junk",
]


def test_match_zones_kinds() -> None:
    def kinds(q: str) -> List[Any]:
        return [(k, z.get("uuid") or z.get("id")) for k, z in core.match_zones(ZONES, q)]

    assert kinds("u-other") == [("uuid", "u-other")]
    assert kinds("zoneid") == [("uuid", "ZONEID")]
    assert kinds("https://Example.com/") == [("domain", "u-short"), ("partial", "u-long")]
    assert kinds("other.org.") == [("domain", "u-other")]
    # Subdomain: the most specific parent first.
    assert kinds("a.shop.example.com") == [("parent_zone", "u-long"), ("parent_zone", "u-short")]
    assert kinds("shop.example.com") == [("domain", "u-long"), ("parent_zone", "u-short")]
    assert kinds("exam") == [("partial", "u-long"), ("partial", "u-short")]
    assert kinds("ex") == []  # partial needs 3+ characters
    assert kinds("nothing.io") == []


def test_best_zone_matches() -> None:
    a = ("parent_zone", {"target_domain": "shop.example.com"})
    b = ("parent_zone", {"target_domain": "example.com"})
    c = ("domain", {"target_domain": "x.com"})
    same = ("domain", {"target_domain": "y.com"})
    assert core.best_zone_matches([a, b]) == [a]
    assert core.best_zone_matches([c, a]) == [c]
    assert core.best_zone_matches([c, same]) == [c, same]
    assert core.best_zone_matches([a]) == [a]
    assert core.best_zone_matches([]) == []


def test_pick() -> None:
    def describe(x: Dict[str, Any]) -> Dict[str, Any]:
        return x

    one = {"name": "a"}
    assert core.pick("VM", "a", [one], [], describe) is one
    with pytest.raises(AmbiguousMatchError) as info:
        core.pick("VM", "a", [one, {"id": 2}], [], describe)
    assert info.value.candidates == [one, {"id": 2}]
    assert "matches 2 VMs" in str(info.value)
    partial = [{"name": "web-é"}, {"domain": "d.com"}, {"id": 3}] + [
        {"name": f"n{i}"} for i in range(5)
    ]
    with pytest.raises(AmbiguousMatchError) as info:
        core.pick("VM", "we", [], partial, describe)
    message = str(info.value)
    assert 'Did you mean: "web-é", "d.com", 3, "n0", "n1"?' in message
    assert len(info.value.candidates) == len(partial)
    with pytest.raises(LookupFailedError) as failed:
        core.pick("CDN zone", "q", [], [], describe)
    assert not isinstance(failed.value, AmbiguousMatchError)
    assert str(failed.value) == 'No CDN zone found for "q".'


# ----------------------------------------------------------------------- DNS


def test_clean_record() -> None:
    raw = {"content": "1.2.3.4", "port": None, "weight": "", "priority": 0, "tag": "t", "x": 1}
    assert core.clean_record(raw) == {"content": "1.2.3.4", "priority": 0, "tag": "t"}
    assert core.clean_record("x") == {}


@pytest.mark.parametrize(
    ("host", "expected"),
    [("", "@"), (None, "@"), ("@", "@"), ("WWW.", "www"), (" sub ", "sub"), (".", "@")],
)
def test_norm_host(host: Any, expected: str) -> None:
    assert core.norm_host(host) == expected


def test_same_content_settings_and_sets() -> None:
    a = {"content": "ns1.example.com."}
    b = {"content": "ns1.example.com"}
    assert core.same_content(a, b)
    assert not core.same_content(a, {"content": "ns2"})
    assert core.same_settings({"content": "x", "priority": 10}, {"content": "y", "priority": 10})
    assert not core.same_settings({"content": "x", "priority": 10}, {"content": "x"})
    assert core.identical_sets([a, {"content": "z"}], [{"content": "z"}, b])
    assert not core.identical_sets([a], [a, a])
    assert not core.identical_sets([{"content": "x", "priority": 1}], [{"content": "x"}])


@pytest.mark.parametrize(
    ("value", "expected"),
    [(5, 5), (5.0, 5), (5.5, None), (" 7 ", 7), ("x", None), (True, None), (None, None)],
)
def test_to_int(value: Any, expected: Any) -> None:
    assert core.to_int(value) == expected
