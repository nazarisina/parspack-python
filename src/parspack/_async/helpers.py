"""High-level helpers (DESIGN.md section 8). Every call goes through public operations, so the
safety gate, retries and logging apply. The pure logic is in ``parspack._helpers_core``."""

from __future__ import annotations

import functools
from typing import (
    TYPE_CHECKING,
    Any,
    Awaitable,
    Callable,
    Dict,
    List,
    Mapping,
    Optional,
    Sequence,
    Union,
)

from .. import _helpers_core as core
from .._compat import run_concurrently
from .._errors import (
    ActionFailedError,
    APIError,
    InvalidRequestError,
    ParspackError,
    PartialFailureError,
    SafetyError,
    WaitTimeoutError,
)
from .._generated.registry import OPERATIONS
from .._models import parse_lenient
from .._pagination import page_info
from .._response import extract_list
from .._safety import gate
from .._types import PRODUCT_NAMES, PRODUCTS
from ..types.shared import (
    AccountOverview,
    Action,
    DnsUpsertResult,
    ProductOverview,
    VmMatch,
    ZoneMatch,
)

if TYPE_CHECKING:
    from .client import AsyncParspack

__all__ = [
    "account_overview",
    "find_vm",
    "find_zone",
    "resolve_vm",
    "resolve_zone",
    "upsert_dns_record",
    "wait_for_action",
]


def _clamp(value: float, low: float, high: float) -> float:
    return min(high, max(low, float(value)))


def _vm_model(data: Any, strict: bool) -> Any:
    from ..types.server import Vm

    return parse_lenient(Vm, data, strict=strict, where="server.vms")


def _zone_model(data: Any, strict: bool) -> Any:
    from ..types.cdn import Zone

    return parse_lenient(Zone, data, strict=strict, where="cdn.zones")


def _allowed(client: AsyncParspack, operation_id: str, args: Mapping[str, Any]) -> bool:
    try:
        gate(OPERATIONS[operation_id], args, client.config)
    except SafetyError:
        return False
    return True


# ----------------------------------------------------------------------- actions


async def wait_for_action(
    client: AsyncParspack,
    action_id: Union[str, int],
    *,
    vm_id: Optional[Union[str, int]] = None,
    reserved_ip: Optional[str] = None,
    timeout: float = 300.0,
    poll_interval: float = 5.0,
    on_poll: Optional[Callable[[str, float], Any]] = None,
) -> Action:
    action = str(action_id).strip()
    if not action:
        raise InvalidRequestError("action_id is required")
    vm = str(vm_id).strip() if vm_id is not None else ""
    rip = str(reserved_ip).strip() if reserved_ip is not None else ""
    if vm and rip:
        raise InvalidRequestError("Pass vm_id or reserved_ip, not both.")
    args: Dict[str, Any]
    if rip:
        operation, args = (
            "server_retrieve_a_reserved_ip_action",
            {"reserved_ip": rip, "action_id": action},
        )
    elif vm:
        operation, args = "server_retrieve_a_vm_action", {"id": vm, "action_id": action}
    else:
        operation, args = "server_retrieve_an_action", {"action_id": action}
    limit = _clamp(timeout, 1, 3600)
    interval = _clamp(poll_interval, 1, 120)
    transport = client._transport
    started = transport._now()
    strict = client.config.strict_models
    while True:
        response = await client.request(operation, **args)
        data = core.action_of(response.json())
        result: Action = parse_lenient(Action, data, strict=strict, where=operation)
        status = str(data.get("status") or "").lower()
        waited = transport._now() - started
        if on_poll is not None:
            on_poll(status, waited)
        if status in core.DONE_STATUSES:
            return result
        if status in core.FAILED_STATUSES:
            raise ActionFailedError(
                f"Action {action} ended with status {status!r}. Inspect the action and the "
                "resource before retrying.",
                action=result,
            )
        if waited + interval > limit:
            raise WaitTimeoutError(
                f"Action {action} is still {status or 'pending'} after {round(waited)} s. Call "
                "wait_for_action again to keep waiting.",
                action=result,
            )
        await transport._sleep(interval)


# ----------------------------------------------------------------------- VMs


async def _list_raw(
    client: AsyncParspack, operation_id: str, args: Dict[str, Any], max_pages: int
) -> List[Any]:
    items: List[Any] = []
    async for page in client.paginate(operation_id, **args).pages(max_pages=max_pages):
        items.extend(page.items)
    return items


async def find_vm(client: AsyncParspack, query: str, *, max_pages: int = 20) -> List[VmMatch]:
    q = query.strip()
    if not q:
        raise InvalidRequestError("query is required")
    pages = int(_clamp(max_pages, 1, 50))
    vms = await _list_raw(client, "server_list_all_vms", {"per_page": 100}, pages)
    strict = client.config.strict_models
    matches = [VmMatch(match=kind, vm=_vm_model(vm, strict)) for kind, vm in core.match_vms(vms, q)]
    if (
        not matches
        and core.looks_like_ip(q.lower())
        and _allowed(client, "server_list_reserved_ips", {})
    ):
        reserved = await _list_raw(client, "server_list_reserved_ips", {"per_page": 100}, 10)
        for kind, vm in core.match_reserved_ips(reserved, q):
            value = _vm_model(vm, strict) if isinstance(vm, dict) and "assigned" not in vm else vm
            matches.append(VmMatch(match=kind, vm=value))
    return matches


def _describe_vm(m: VmMatch) -> Dict[str, Any]:
    vm = m.vm
    data = vm.model_dump() if hasattr(vm, "model_dump") else vm
    return (
        core.vm_summary(data)
        if isinstance(data, dict) and "assigned" not in data
        else dict(data or {})
    )


async def resolve_vm(client: AsyncParspack, query: str) -> Any:
    q = query.strip()
    if core.VM_ID.match(q):
        return await client.server.vms.get(q)
    matches = await find_vm(client, q)
    exact = [m for m in matches if m.match != "name_partial"]
    partial = [m for m in matches if m.match == "name_partial"]
    chosen = core.pick("VM", q, exact, partial, _describe_vm)
    return chosen.vm


# ----------------------------------------------------------------------- zones


async def _zones(client: AsyncParspack) -> List[Any]:
    response = await client.request("cdn_get_service_list")
    return extract_list(response.json()) or []


async def find_zone(client: AsyncParspack, query: str) -> List[ZoneMatch]:
    q = query.strip()
    if not q:
        raise InvalidRequestError("query is required")
    zones = await _zones(client)
    strict = client.config.strict_models
    return [
        ZoneMatch(match=kind, zone=_zone_model(z, strict)) for kind, z in core.match_zones(zones, q)
    ]


def _describe_zone(m: ZoneMatch) -> Dict[str, Any]:
    zone = m.zone
    data = zone.model_dump(by_alias=True) if hasattr(zone, "model_dump") else zone
    return core.zone_summary(data)


async def resolve_zone(client: AsyncParspack, query: str) -> Any:
    q = query.strip()
    if core.UUID.match(q):
        return _zone_model({"uuid": q}, False)
    matches = await find_zone(client, q)
    exact = [m for m in matches if m.match != "partial"]
    partial = [m for m in matches if m.match == "partial"]
    ranked = core.best_zone_matches([(m.match, _describe_zone(m)) for m in exact])
    best = exact[: len(ranked)] if len(ranked) == 1 else exact
    chosen = core.pick("CDN zone", q, best, partial, _describe_zone)
    return chosen.zone


# ----------------------------------------------------------------------- DNS


async def upsert_dns_record(
    client: AsyncParspack,
    zone: str,
    host: str,
    type: str,
    *,
    content: Optional[str] = None,
    records: Optional[Sequence[Mapping[str, Any]]] = None,
    ttl: Optional[int] = None,
    proxy: Optional[str] = None,
    mode: str = "replace",
) -> DnsUpsertResult:
    zone_q = (zone or "").strip()
    host = (host or "").strip()
    rtype = (type or "").strip().upper()
    if not zone_q or not host or not rtype:
        raise InvalidRequestError("zone, host and type are required")
    if rtype not in core.DNS_TYPES:
        raise InvalidRequestError(f"type must be one of {', '.join(core.DNS_TYPES)}")
    if mode not in ("replace", "append"):
        raise InvalidRequestError('mode must be "replace" or "append"')
    if records is not None:
        desired = [core.clean_record(r) for r in records]
    elif content:
        desired = [{"content": content}]
    else:
        desired = []
    desired = [r for r in desired if "content" in r]
    if not desired:
        raise InvalidRequestError("Pass records=[{content, ...}] or content=...")
    if ttl is not None and ttl not in core.DNS_TTLS:
        raise InvalidRequestError(f"ttl must be one of {', '.join(map(str, core.DNS_TTLS))}")
    if proxy is not None and proxy not in core.DNS_PROXY:
        raise InvalidRequestError(f"proxy must be one of {', '.join(core.DNS_PROXY)}")

    resolved = await resolve_zone(client, zone_q)
    zone_uuid = str(getattr(resolved, "uuid", None) or "")
    if not zone_uuid:
        raise InvalidRequestError(f"The CDN zone for {zone_q!r} has no uuid")

    listed = await client.request("cdn_index_dns_record", zone_uuid=zone_uuid)
    entries = extract_list(listed.json()) or []
    existing: Optional[Dict[str, Any]] = next(
        (
            e
            for e in entries
            if isinstance(e, dict)
            and core.norm_host(e.get("host")) == core.norm_host(host)
            and str(e.get("type")).upper() == rtype
        ),
        None,
    )
    current: List[Dict[str, Any]] = (
        [core.clean_record(r) for r in existing["records"]]
        if existing is not None and isinstance(existing.get("records"), list)
        else []
    )
    old_ttl = core.to_int(existing.get("ttl")) if existing is not None else None
    old_proxy = existing.get("proxy") if existing is not None else None
    effective_ttl = ttl if ttl is not None else (old_ttl if old_ttl is not None else 3600)
    effective_proxy = proxy if proxy is not None else (str(old_proxy) if old_proxy else "direct")
    steps: List[Dict[str, Any]] = []
    base = {
        "zone_uuid": zone_uuid,
        "host": host,
        "type": rtype,
        "ttl": effective_ttl,
        "proxy": effective_proxy,
    }

    def result(action: str) -> DnsUpsertResult:
        return DnsUpsertResult(
            action=action,
            zone_uuid=zone_uuid,
            host=host,
            type=rtype,
            ttl=effective_ttl,
            proxy=effective_proxy,
            records=current if action == "unchanged" else desired,
            previous_records=current if current and action != "unchanged" else [],
            steps=steps,
        )

    async def run(operation: str, args: Dict[str, Any]) -> None:
        writes = sum(1 for s in steps if s["ok"])
        try:
            await client.request(operation, **args)
        except (APIError, ParspackError) as exc:
            if isinstance(exc, SafetyError) and writes == 0:
                raise
            steps.append({"operation": operation, "ok": False, "error": str(exc)})
            if writes == 0:
                raise
            raise PartialFailureError(
                f"upsert_dns_record: {operation} failed after {writes} successful write(s); "
                "see .result for the steps done.",
                result=result("failed"),
            ) from exc
        steps.append({"operation": operation, "ok": True})

    async def store(items: List[Dict[str, Any]]) -> None:
        for record in items:
            await run("cdn_store_dns_record", {**base, "record": record})

    if existing is None or not current:
        await store(desired)
        return result("created")
    settings_changed = (ttl is not None and ttl != old_ttl) or (
        proxy is not None and proxy != old_proxy
    )

    if mode == "append":
        missing = [d for d in desired if not any(core.same_content(c, d) for c in current)]
        if not missing and not settings_changed:
            return result("unchanged")
        if settings_changed:
            await run("cdn_update_dns_record", {**base, "records": current})
        await store(missing)
        return result("appended" if missing else "updated")

    if core.identical_sets(current, desired) and not settings_changed:
        return result("unchanged")
    if len(desired) < len(current):
        extras = [c for c in current if not any(core.same_content(c, d) for d in desired)]
        extras = extras[: len(current) - len(desired)]
        delete_args = {"zone_uuid": zone_uuid, "host": host, "type": rtype, "record": {}}
        if not _allowed(client, "cdn_delete_dns_record", delete_args):
            contents = ", ".join(str(e.get("content")) for e in extras)
            raise SafetyError(
                f'Replacing {len(current)} {rtype} record(s) for "{host}" with {len(desired)} '
                f"requires deleting {len(current) - len(desired)} record(s) ({contents}) with "
                "cdn_delete_dns_record, which is destructive and was not sent. Use "
                'mode="append", pass as many records as exist now, or enable '
                "allow_destructive=True.",
                operation_id="cdn_delete_dns_record",
                sdk_path="cdn.dns_records.delete",
                reason="destructive",
                risk={"read_only": False, "destructive": True, "billable": False},
            )
        for extra in extras:
            await run(
                "cdn_delete_dns_record",
                {
                    "zone_uuid": zone_uuid,
                    "host": host,
                    "type": rtype,
                    "record": {"content": extra.get("content")},
                },
            )
        await run("cdn_update_dns_record", {**base, "records": desired})
        return result("replaced")
    head, tail = desired[: len(current)], desired[len(current) :]
    await run("cdn_update_dns_record", {**base, "records": head})
    await store(tail)
    return result("updated")


# ----------------------------------------------------------------------- overview


async def account_overview(
    client: AsyncParspack,
    *,
    products: Optional[Sequence[str]] = None,
    max_items: int = 50,
) -> AccountOverview:
    if isinstance(products, str):
        raise InvalidRequestError("products must be a list of product ids")
    wanted = [p for p in PRODUCTS if products is None or p in products]
    unknown = [p for p in (products or []) if p not in PRODUCTS]
    if unknown:
        raise InvalidRequestError(
            f"Unknown product(s): {', '.join(unknown)}. Valid: {', '.join(PRODUCTS)}"
        )
    limit = max(0, int(max_items))

    async def probe(product: str) -> ProductOverview:
        operation, args, _, summarize = core.PROBES[product]
        if product not in client.config.products:
            return ProductOverview(status="skipped", operation=operation)
        try:
            response = await client.request(operation, **args)
        except APIError as exc:
            return ProductOverview(
                status="error", operation=operation, error=str(exc), http_status=exc.status
            )
        except ParspackError as exc:
            return ProductOverview(status="error", operation=operation, error=str(exc))
        body = response.json()
        items = extract_list(body) or []
        info = page_info(body)
        count = (
            core.paas_count(items)
            if product == "paas"
            else (info.total if info.total is not None else len(items))
        )
        return ProductOverview(
            status="ok",
            operation=operation,
            count=count,
            items=[summarize(i) for i in items[:limit]],
            more_pages=info.has_next,
        )

    thunks: List[Callable[[], Awaitable[ProductOverview]]] = [
        functools.partial(probe, p) for p in wanted
    ]
    results = await run_concurrently(thunks)
    by_product: Dict[str, ProductOverview] = dict(zip(wanted, results))
    some_ok = any(r.status == "ok" for r in results)
    parts: List[str] = []
    for product, r in by_product.items():
        one, many = core.PROBES[product][2]
        name = PRODUCT_NAMES[product]
        if r.status == "ok":
            parts.append(f"{name}: {r.count} {one if r.count == 1 else many}")
        elif r.status == "error":
            parts.append(f"{name}: error" + (f" (HTTP {r.http_status})" if r.http_status else ""))
            if r.http_status == 401 and some_ok:
                r.note = (
                    "Other products accepted the same credentials, so the token itself is valid: "
                    "this product's API rejected it (no permission for this product on the token, "
                    "a wrong product-specific token, or a transient API error)."
                )
        else:
            parts.append(f"{name}: skipped")
    return AccountOverview(summary=" · ".join(parts), products=by_product)
