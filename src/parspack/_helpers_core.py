"""Pure logic of the helpers: matching, ranking, summaries and DNS diffing.

Ported from ``packages/core/src/curated.ts`` and ``resolve.ts`` of parspack-mcp.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, TypeVar

from ._errors import AmbiguousMatchError, LookupFailedError

__all__ = [
    "DNS_PROXY",
    "DNS_TTLS",
    "DNS_TYPES",
    "DONE_STATUSES",
    "FAILED_STATUSES",
    "UUID",
    "VM_ID",
    "action_of",
    "clean_record",
    "host_summary",
    "match_vms",
    "match_zones",
    "norm_host",
    "normalize_domain",
    "paas_app_summary",
    "paas_count",
    "pick",
    "same_content",
    "vm_ips",
    "vm_summary",
    "zone_summary",
]

T = TypeVar("T")
Dict_ = Dict[str, Any]

DONE_STATUSES = frozenset(
    {"completed", "complete", "success", "succeeded", "successful", "done", "finished"}
)
FAILED_STATUSES = frozenset(
    {"errored", "error", "failed", "failure", "canceled", "cancelled", "aborted", "timeout"}
)
VM_ID = re.compile(r"^(?:[0-9a-f]{4}(?:-[0-9a-f]{4}){3}|\d+)$", re.IGNORECASE)
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)
DNS_TYPES = ("A", "CNAME", "NS", "MX", "TXT", "SRV", "CAA")
DNS_TTLS = (
    1, 2, 5, 10, 30, 60, 120, 180, 300, 600, 900, 1800, 2700, 3600, 7200, 10800, 18000, 36000,
    43200, 86400, 259200, 604800, 864000, 1296000, 2592000,
)  # fmt: skip
DNS_PROXY = (
    "direct",
    "cdn-no-caching",
    "cdn-static-caching",
    "cdn-smart-caching",
    "cdn-always-caching",
)
RECORD_FIELDS = ("content", "port", "weight", "priority", "flags", "tag")
VM_RANK = {"id": 0, "ip": 1, "name": 2, "reserved_ip": 3, "name_partial": 4}
ZONE_RANK = {"uuid": 0, "domain": 1, "parent_zone": 2, "partial": 3}


def _obj(value: Any) -> Dict_:
    return value if isinstance(value, dict) else {}


def _str(value: Any) -> str:
    return "" if value is None else str(value)


# ----------------------------------------------------------------------- actions


def action_of(body: Any) -> Dict_:
    """The action object of a response body (``action``, else ``data``, else the body)."""
    if not isinstance(body, dict):
        return {}
    if isinstance(body.get("action"), dict):
        return dict(body["action"])
    if isinstance(body.get("data"), dict):
        return dict(body["data"])
    return dict(body)


# ----------------------------------------------------------------------- summaries


def vm_summary(vm: Any) -> Dict_:
    if not isinstance(vm, dict):
        return {"value": vm}
    networks = _obj(vm.get("networks"))
    v4 = [n for n in networks.get("v4") or [] if isinstance(n, dict)]
    v6 = [n for n in networks.get("v6") or [] if isinstance(n, dict)]
    out: Dict_ = {
        "id": vm.get("id"),
        "name": vm.get("name"),
        "status": vm.get("status"),
        "vcpus": vm.get("vcpus"),
        "memory_mb": vm.get("memory"),
        "disk_gb": vm.get("disk"),
        "size": vm.get("size_slug") or _obj(vm.get("size")).get("slug"),
        "region": _obj(vm.get("region")).get("slug") or _obj(vm.get("region")).get("name"),
        "image": _obj(vm.get("image")).get("name") or _obj(vm.get("image")).get("slug"),
        "public_ipv4": [n.get("ip_address") for n in v4 if n.get("type") == "public"],
        "private_ipv4": [n.get("ip_address") for n in v4 if n.get("type") == "private"],
    }
    if v6:
        out["ipv6"] = [n.get("ip_address") for n in v6]
    if vm.get("locked"):
        out["locked"] = True
    return out


def vm_ips(vm: Any) -> List[str]:
    if not isinstance(vm, dict):
        return []
    networks = _obj(vm.get("networks"))
    nets = list(networks.get("v4") or []) + list(networks.get("v6") or [])
    return [_str(_obj(n).get("ip_address")).lower() for n in nets if _obj(n).get("ip_address")]


def zone_summary(z: Any) -> Dict_:
    if not isinstance(z, dict):
        return {"value": z}
    return {
        "uuid": z.get("uuid"),
        "id": z.get("id"),
        "domain": z.get("target_domain") or z.get("domain"),
        "status": z.get("status"),
        "plan": z.get("plan"),
        "expire_at": z.get("expire_at"),
    }


def host_summary(h: Any) -> Dict_:
    if not isinstance(h, dict):
        return {"value": h}
    return {
        "id": h.get("id"),
        "domain": h.get("domain"),
        "status": h.get("status"),
        "type": h.get("type"),
        "plan": h.get("plan"),
        "location": h.get("location"),
        "next_due": h.get("nextduedate"),
        "billing_cycle": h.get("billing_cycle"),
    }


def paas_app_summary(a: Any) -> Dict_:
    if not isinstance(a, dict):
        return {"value": a}
    meta = _obj(a.get("metadata"))
    status = _obj(a.get("status"))
    relations = _obj(a.get("relations"))
    domains = relations.get("domains")
    return {
        "name": meta.get("name"),
        "application": meta.get("applicationName"),
        "namespace": meta.get("namespace"),
        "template": meta.get("templateSlug") or meta.get("templateName"),
        "kind": a.get("kind"),
        "phase": status.get("phase"),
        "ready": status.get("ready"),
        "replicas": status.get("replicas"),
        "domains": [d.get("domain") for d in domains if isinstance(d, dict) and d.get("domain")]
        if isinstance(domains, list)
        else None,
    }


def ssl_summary(o: Any) -> Dict_:
    if not isinstance(o, dict):
        return {"value": o}
    return {
        "id": o.get("id"),
        "domain": o.get("domain"),
        "status": o.get("status"),
        "wildcard": bool(o.get("wildcard")),
        "paid": o.get("invoice_status"),
    }


def domain_summary(d: Any) -> Dict_:
    if not isinstance(d, dict):
        return {"value": d}
    return {
        "id": d.get("id"),
        "domain": d.get("domain"),
        "status": d.get("status"),
        "expires": d.get("expirydate") or d.get("nextduedate"),
        "registration": d.get("regtype"),
        "payment_status": d.get("payment_status"),
    }


def paas_count(items: Sequence[Any]) -> int:
    """Applications: rows whose ``metadata.name == metadata.applicationName``, else all rows."""
    main = [
        a
        for a in items
        if isinstance(a, dict)
        and _obj(a.get("metadata")).get("name") is not None
        and _obj(a.get("metadata")).get("name") == _obj(a.get("metadata")).get("applicationName")
    ]
    return len(main) if main else len(items)


#: Overview probes (core's ``PROBES``): operation, arguments, nouns, summary function.
PROBES: Dict[str, Tuple[str, Dict_, Tuple[str, str], Callable[[Any], Dict_]]] = {
    "server": ("server_list_all_vms", {"per_page": 100}, ("VM", "VMs"), vm_summary),
    "cdn": ("cdn_get_service_list", {}, ("zone", "zones"), zone_summary),
    "ssl": (
        "ssl_list_all_ssl_orders",
        {"per_page": 100},
        ("certificate order", "certificate orders"),
        ssl_summary,
    ),
    "domain": ("domain_list_domains", {"perpage": 100}, ("domain", "domains"), domain_summary),
    "hosting": (
        "hosting_retrieve_client_hosts",
        {},
        ("hosting service", "hosting services"),
        host_summary,
    ),
    "paas": ("paas_list_applications", {}, ("application", "applications"), paas_app_summary),
}


# ----------------------------------------------------------------------- matching


def normalize_domain(value: str) -> str:
    text = value.strip().lower()
    text = re.sub(r"^[a-z]+://", "", text)
    text = re.sub(r"[/?#].*$", "", text)
    text = re.sub(r":\d+$", "", text)
    return re.sub(r"\.$", "", text)


def looks_like_ip(query: str) -> bool:
    return bool(re.fullmatch(r"[0-9.]+", query)) or ":" in query


def match_vms(vms: Sequence[Any], query: str) -> List[Tuple[str, Dict_]]:
    """``(kind, vm)`` for every VM matching ``query``, best first (stable)."""
    q = query.strip().lower()
    out: List[Tuple[str, Dict_]] = []
    for vm in vms:
        if not isinstance(vm, dict):
            continue
        name = _str(vm.get("name")).lower()
        kind: Optional[str] = None
        if _str(vm.get("id")).lower() == q:
            kind = "id"
        elif q in vm_ips(vm):
            kind = "ip"
        elif name == q:
            kind = "name"
        elif q in name:
            kind = "name_partial"
        if kind is not None:
            out.append((kind, vm))
    out.sort(key=lambda m: VM_RANK[m[0]])
    return out


def match_reserved_ips(reserved: Sequence[Any], query: str) -> List[Tuple[str, Any]]:
    q = query.strip().lower()
    out: List[Tuple[str, Any]] = []
    for r in reserved:
        if isinstance(r, dict) and _str(r.get("ip")).lower() == q:
            vm = r.get("vm")
            out.append(
                ("reserved_ip", vm if vm else {"reserved_ip": r.get("ip"), "assigned": False})
            )
    return out


def match_zones(zones: Sequence[Any], query: str) -> List[Tuple[str, Dict_]]:
    raw = query.strip().lower()
    domain = normalize_domain(query)
    out: List[Tuple[str, Dict_]] = []
    for z in zones:
        if not isinstance(z, dict):
            continue
        target = normalize_domain(_str(z.get("target_domain") or z.get("domain")))
        kind: Optional[str] = None
        if _str(z.get("uuid")).lower() == raw or _str(z.get("id")).lower() == raw:
            kind = "uuid"
        elif target and target == domain:
            kind = "domain"
        elif target and domain.endswith("." + target):
            kind = "parent_zone"
        elif target and len(domain) >= 3 and domain in target:
            kind = "partial"
        if kind is not None:
            out.append((kind, z))
    out.sort(key=lambda m: (ZONE_RANK[m[0]], -len(_zone_domain(m[1]))))
    return out


def _zone_domain(z: Dict_) -> str:
    return _str(z.get("target_domain") or z.get("domain"))


def best_zone_matches(exact: List[Tuple[str, Dict_]]) -> List[Tuple[str, Dict_]]:
    """A subdomain may match a zone and its parents: the most specific one wins."""
    if len(exact) > 1 and (
        exact[0][0] != exact[1][0]
        or len(_zone_domain(exact[0][1])) > len(_zone_domain(exact[1][1]))
    ):
        return [exact[0]]
    return exact


def pick(
    what: str,
    query: str,
    exact: List[T],
    partial: List[T],
    describe: Callable[[T], Dict_],
) -> T:
    """Exactly one exact match, or :class:`AmbiguousMatchError` / :class:`LookupFailedError`."""
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        raise AmbiguousMatchError(
            f'"{query}" matches {len(exact)} {what}s; use the id instead.',
            candidates=[describe(e) for e in exact],
        )
    if partial:
        names = ", ".join(json.dumps(_label(describe(p)), ensure_ascii=False) for p in partial[:5])
        raise AmbiguousMatchError(
            f'No {what} named exactly "{query}". Did you mean: {names}?',
            candidates=[describe(p) for p in partial],
        )
    raise LookupFailedError(f'No {what} found for "{query}".')


def _label(d: Dict_) -> Any:
    return d.get("name") or d.get("domain") or d.get("id")


# ----------------------------------------------------------------------- DNS


def clean_record(r: Any) -> Dict_:
    if not isinstance(r, dict):
        return {}
    return {f: r[f] for f in RECORD_FIELDS if r.get(f) not in (None, "")}


def norm_host(h: Any) -> str:
    s = _str(h).strip().lower()
    s = re.sub(r"\.$", "", s)
    return "@" if s == "" else s


def same_content(a: Dict_, b: Dict_) -> bool:
    return re.sub(r"\.$", "", _str(a.get("content"))) == re.sub(r"\.$", "", _str(b.get("content")))


def same_settings(a: Dict_, b: Dict_) -> bool:
    """Equal apart from ``content`` (port, weight, priority, flags, tag)."""
    return {**a, "content": ""} == {**b, "content": ""}


def identical_sets(current: List[Dict_], desired: List[Dict_]) -> bool:
    return len(current) == len(desired) and all(
        any(same_content(c, d) and same_settings(c, d) for c in current) for d in desired
    )


def to_int(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None
