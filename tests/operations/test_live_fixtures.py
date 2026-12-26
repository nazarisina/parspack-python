"""Models against realistic bodies (DESIGN.md section 9.5).

The bodies in ``tests/fixtures/live`` are built from the spec examples (``"source":
"spec-example"``) until a live read-only run captures real ones. Each is parsed with the
operation's model in lenient mode, and the fields the helpers rely on are asserted.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pytest

from parspack import OPERATIONS, ResponseValidationError
from parspack._models import parse_lenient
from parspack._response import list_items, object_payload, resolve_model

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "live"

# fixture name -> (operation id, payload model class name)
# (None: the spec documents the payload by example only, so the SDK returns plain dicts.)
EXPECTED: Dict[str, Tuple[str, Optional[str]]] = {
    "vm_list": ("server_list_all_vms", "Vm"),
    "cdn_zones": ("cdn_get_service_list", "Zone"),
    "dns_records": ("cdn_index_dns_record", "DnsRecord"),
    "ddos_settings": ("cdn_index_ddos_action", "FirewallDdosAction"),
    "ssl_orders": ("ssl_list_all_ssl_orders", None),
    "sizes": ("server_list_all_vm_sizes", "Size"),
    "regions": ("server_list_all_data_center_regions", "Region"),
    "hosts": ("hosting_retrieve_client_hosts", "Host"),
    "paas_apps": ("paas_list_applications", "Application"),
    "domains": ("domain_list_domains", "Domain"),
}


def load(name: str) -> Dict[str, Any]:
    data: Dict[str, Any] = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    return data


def payload(name: str) -> List[Any]:
    data = load(name)
    op = OPERATIONS[data["operation"]]
    if op.shape.kind == "list":
        return list_items(data["body"], op.shape.path)
    return [object_payload(data["body"], op.shape.path)]


def parsed(name: str) -> List[Any]:
    op = OPERATIONS[load(name)["operation"]]
    model = resolve_model(op.model)
    if model is None:
        return payload(name)
    return [parse_lenient(model, item, where=op.id) for item in payload(name)]


def wire(obj: Any, key: str) -> Any:
    """A field by its wire name, whether it is a declared (maybe aliased) field or an extra."""
    if isinstance(obj, dict):
        return obj.get(key)
    for name, info in type(obj).model_fields.items():
        if (info.alias or name) == key:
            return getattr(obj, name)
    return (obj.model_extra or {}).get(key)


def test_every_fixture_is_present() -> None:
    names = sorted(p.stem for p in FIXTURES.glob("*.json"))
    assert names == sorted(EXPECTED)


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_fixture_metadata(name: str) -> None:
    data = load(name)
    op_id, model_name = EXPECTED[name]
    assert data["source"] in ("spec-example", "live")
    assert data["operation"] == op_id
    op = OPERATIONS[op_id]
    assert op.method == "GET" and op.read_only
    if model_name is None:
        assert op.model is None
    else:
        assert op.model is not None and op.model.endswith(f":{model_name}")


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_fixture_parses_leniently(name: str) -> None:
    items = parsed(name)
    assert items
    model_name = EXPECTED[name][1]
    for item in items:
        assert type(item).__name__ == (model_name or "dict")


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_strict_mismatches_are_reported(name: str, record_property: Any) -> None:
    """Non-failing strict run; mismatches feed ``overrides.toml [fields]``."""
    op = OPERATIONS[load(name)["operation"]]
    model = resolve_model(op.model)
    if model is None:
        pytest.skip("no model: plain dicts")
    mismatches = []
    for item in payload(name):
        try:
            parse_lenient(model, item, strict=True, where=op.id)
        except ResponseValidationError as exc:
            mismatches.append(str(exc))
    record_property("strict_mismatches", mismatches)


# ----------------------------------------------------------------------- helper fields


def test_vm_networks() -> None:
    vms = parsed("vm_list")
    assert len(vms) == 2
    assert [vm.id for vm in vms] == ["63e1-971a-654f-6bac", 3164459]
    assert vms[0].name == "example.com"
    assert vms[0].status == "active"
    ips = [n.ip_address for n in vms[0].networks.v4]
    assert ips == ["10.128.192.124", "192.0.2.154"]
    assert [n.type for n in vms[1].networks.v4] == ["private", "public"]
    assert vms[0].region.slug == "nyc3"
    assert vms[0].image.slug == "ubuntu-20-04-x64"


def test_zones() -> None:
    zones = parsed("cdn_zones")
    assert [z.uuid for z in zones] == [
        "123e4567-e89b-12d3-a456-426614174000",
        "123e4567-e89b-12d3-a456-426614174001",
        "123e4567-e89b-12d3-a456-426614174002",
    ]
    assert [z.target_domain for z in zones] == ["example.com", "example.org", "example.net"]
    assert zones[0].status == "active"


def test_dns_records() -> None:
    records = parsed("dns_records")
    assert [(r.host, r.type) for r in records] == [
        ("@", "A"),
        ("caasub", "CAA"),
        ("@", "MX"),
        ("@", "NS"),
    ]
    assert records[0].ttl == 3600
    assert records[0].proxy == "cdn-smart-caching"
    contents = [[wire(v, "content") for v in r.records] for r in records]
    assert contents == [
        ["192.0.2.4"],
        ['"letsencrypt.org"'],
        ["mail.example.local."],
        ["ns1.example.org.", "ns2.example.org."],
    ]
    assert records[0].records[0].content == "192.0.2.4"


def test_ddos_settings() -> None:
    (ddos,) = parsed("ddos_settings")
    assert ddos.action == "js"
    assert wire(ddos, "trust_time") == 10
    assert wire(ddos, "ban_time") == 10


def test_ssl_orders() -> None:
    orders = parsed("ssl_orders")
    assert [wire(o, "id") for o in orders] == ["07e0-32ff-f210-b126", "08f1-7d77-g321-c237"]
    assert [wire(o, "domain") for o in orders] == ["example.com", "example.net"]
    assert [wire(o, "status") for o in orders] == ["final_approval", "first"]
    sans = wire(orders[0], "sans")
    assert [wire(s, "name") for s in sans] == ["it.example.com", "mail.example.com", "192.0.2.1"]
    assert wire(orders[1], "sans") is None


def test_sizes() -> None:
    sizes = parsed("sizes")
    assert [s.slug for s in sizes] == ["LinuxVPS1", "LinuxVPS2", "WinVPS-a1"]
    assert [s.price_monthly for s in sizes] == [65000, 110000, 39000]
    assert all(isinstance(s.price_monthly, float) for s in sizes)  # overrides.toml [fields]
    assert wire(sizes[0], "memory") == 256


def test_regions() -> None:
    regions = parsed("regions")
    assert [r.slug for r in regions] == ["Frankfurt", "Tehran", "london1"]
    assert [wire(r, "name") for r in regions] == ["Frankfurt", "Tehran", "London"]
    assert all(wire(r, "available") is True for r in regions)


def test_hosts() -> None:
    (host,) = parsed("hosts")
    assert host.id == 209989
    assert host.domain == "example.biz"
    assert wire(host, "status") == "active"
    assert wire(host, "plan_id") == 219


def test_paas_apps() -> None:
    (app,) = parsed("paas_apps")
    assert app.metadata.name == "bdd-n8n-1a2b"
    assert app.metadata.applicationName == "bdd-n8n-1a2b"
    assert wire(app.metadata, "namespace") == "test-paas"
    assert wire(wire(app, "status"), "phase") == "Running"


def test_domains() -> None:
    domains = parsed("domains")
    assert [d.domain for d in domains] == ["example.com", "example.net"]
    assert [wire(d, "id") for d in domains] == ["aBc12XyZ9pQm", "dEf34UvW2nRs"]
    assert [wire(d, "status") for d in domains] == ["Active", "Pending"]
