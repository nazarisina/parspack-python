"""A read-only tour of the parspack SDK, for a 60-90 second terminal recording.

    python examples/demo.py             # needs PARSPACK_API_TOKEN or a `parspack login` profile
    python examples/demo.py --offline   # against the fake API of the test suite (repo checkout)

The client is read-only: nothing in this script can change the account.
PARSPACK_DEMO_ZONE picks the CDN zone to show (default: the first zone).
"""

from __future__ import annotations

import asyncio
import os
import sys
import time

from parspack import AsyncParspack, Parspack, PlanLimitError, SafetyError


def scene(number: int, title: str) -> None:
    print(f"\n── {number}. {title} ──")


def main() -> None:
    scene(1, "A read-only client; the token is masked")
    client = Parspack(read_only=True)
    print(client)

    scene(2, "The whole account at a glance")
    print(client.account_overview().summary)

    scene(3, "Every VM (pagination happens behind the loop)")
    vms = []
    for vm in client.server.vms.list_iter(per_page=100):
        vms.append(vm)
        print(f"{vm.name!s:24} {vm.status!s:8} {vm.vcpus} vCPU {vm.memory} MB")

    wanted = os.environ.get("PARSPACK_DEMO_ZONE")
    zone = client.resolve_zone(wanted) if wanted else client.cdn.zones.list()[0]
    scene(4, f"DNS records of {zone.target_domain}")
    for r in client.cdn.dns_records.list(zone.uuid):
        print(r.type, r.host, [x.content for x in r.records or []], r.proxy)

    scene(5, "A typed object")
    print(repr(client.cdn.firewall.get_ddos_action(zone.uuid)))

    scene(6, "Errors that say what to do")
    try:
        client.cdn.reports.list_access_log(zone.uuid)
        print("access log available on this plan")
    except PlanLimitError as e:
        print(e.hint)

    scene(7, "Destructive calls are blocked locally: zero requests")
    try:
        client.server.vms.delete(vms[0].id if vms else "63e1-971a-654f-6bac")
    except SafetyError as e:
        print(e)

    scene(8, "Async: three calls at once")
    asyncio.run(concurrent())


async def concurrent() -> None:
    start = time.perf_counter()
    async with AsyncParspack(read_only=True) as ac:
        sizes, regions, images = await asyncio.gather(
            ac.server.sizes.list(), ac.server.regions.list(), ac.server.images.list()
        )
    took = time.perf_counter() - start
    print(
        f"3 calls in {took:.2f} s: {len(sizes)} sizes, {len(regions)} regions, {len(images)} images"
    )


def offline() -> None:
    """Run the tour against the fake API of the test suite, with a sentinel token."""
    import httpx
    import respx

    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    from tests.fake_api import FakeAPI

    os.environ["PARSPACK_API_TOKEN"] = "tok_SENTINEL_0123456789abcdef"
    with respx.mock(assert_all_called=False) as router:
        api = FakeAPI(router)
        message = "This zone hasn't access to this action."
        body = {"success": False, "message": message}
        api.set("cdn_index_access_log", httpx.Response(403, json=body))
        main()


if __name__ == "__main__":
    if "--offline" in sys.argv[1:]:
        offline()
    else:
        main()
