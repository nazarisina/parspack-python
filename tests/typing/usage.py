"""Static checks of the public return types: ``mypy --strict tests/typing/usage.py``.

Not a test module (pytest does not collect it) and never executed: mypy verifies every
``assert_type`` against the generated resource signatures (DESIGN.md sections 6.2 and 6.3).
"""

from __future__ import annotations

from typing import Any, List, Optional

from typing_extensions import assert_type

from parspack import (
    Ack,
    APIResponse,
    AsyncPaginator,
    AsyncParspack,
    Page,
    Paginator,
    Parspack,
)
from parspack.types.cdn import DnsRecord, FirewallDdosAction, Zone
from parspack.types.server import Size, Vm, VmBackup


def check_sync(client: Parspack) -> None:
    page = client.server.vms.list(per_page=50)
    assert_type(page, Page[Vm])
    assert_type(page.items, List[Vm])
    assert_type(page[0], Vm)
    assert_type(page.total, Optional[int])
    for vm in page:
        assert_type(vm, Vm)

    assert_type(client.server.vms.get("63e1-971a-654f-6bac"), Vm)
    assert_type(client.server.vms.get(42), Vm)
    assert_type(client.server.vms.list_backups(42), Page[VmBackup])
    assert_type(client.server.sizes.list(), Page[Size])
    assert_type(client.cdn.zones.list(), Page[Zone])
    assert_type(client.cdn.dns_records.list("zone-uuid"), Page[DnsRecord])
    assert_type(client.cdn.firewall.get_ddos_action("zone-uuid"), FirewallDdosAction)

    paginator = client.server.vms.list_iter(per_page=100)
    assert_type(paginator, Paginator[Vm])
    for item in paginator:
        assert_type(item, Vm)
    for each_page in paginator.pages(max_pages=2):
        assert_type(each_page, Page[Vm])
    assert_type(paginator.to_list(limit=10), List[Vm])
    assert_type(paginator.first(), Optional[Vm])

    ack = client.cdn.dns_records.create(
        "zone-uuid",
        host="www",
        type="A",
        ttl=3600,
        proxy="direct",
        record={"content": "192.0.2.1"},
    )
    assert_type(ack, Ack)
    assert_type(ack.ok, bool)
    assert_type(ack.message, Optional[str])

    assert_type(client.request("server_list_all_vms", per_page=5), APIResponse)
    assert_type(client.paginate("server_list_all_vms"), Paginator[Any])
    assert_type(client.with_options(read_only=True), Parspack)


async def check_async(client: AsyncParspack) -> None:
    page = await client.server.vms.list()
    assert_type(page, Page[Vm])
    assert_type(await client.server.vms.get(42), Vm)
    assert_type(await client.cdn.zones.list(), Page[Zone])

    paginator = client.server.vms.list_iter()
    assert_type(paginator, AsyncPaginator[Vm])
    async for vm in paginator:
        assert_type(vm, Vm)
    async for each_page in paginator.pages(max_pages=1):
        assert_type(each_page, Page[Vm])
    assert_type(await paginator.to_list(limit=5), List[Vm])
    assert_type(await paginator.first(), Optional[Vm])

    ack = await client.cdn.dns_records.create(
        "zone-uuid",
        host="www",
        type="A",
        ttl=3600,
        proxy="direct",
        record={"content": "192.0.2.1"},
    )
    assert_type(ack, Ack)

    assert_type(await client.request("server_list_all_vms"), APIResponse)
    assert_type(client.paginate("server_list_all_vms"), AsyncPaginator[Any])
