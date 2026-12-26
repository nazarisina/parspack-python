"""Opt-in, read-only calls against the real API (DESIGN.md section 9.7).

Run with ``PARSPACK_LIVE_TOKEN=... pytest -m live tests/live``. Without the variable every test
is skipped (``tests/conftest.py``), and the default ``addopts`` deselect ``live`` tests anyway.
The client is ``read_only=True`` and ``trust_env=False``; a session-scoped check asserts that
every request sent was a GET. The token is never printed or logged by these tests.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Callable, Dict, Iterator, List, Optional, TypeVar

import httpx
import pytest

from parspack import Ack, APIResponse, Page, Parspack, PermissionDeniedError

pytestmark = pytest.mark.live

# Read at import time: the autouse ``clean_env`` fixture removes PARSPACK_* variables per test.
_TOKEN = os.environ.get("PARSPACK_LIVE_TOKEN", "")
_METHODS: List[str] = []

T = TypeVar("T")

# Core's overview probes (DESIGN.md section 8).
PROBES: Dict[str, Dict[str, Any]] = {
    "server_list_all_vms": {"per_page": 100},
    "cdn_get_service_list": {},
    "ssl_list_all_ssl_orders": {"per_page": 100},
    "domain_list_domains": {"perpage": 100},
    "hosting_retrieve_client_hosts": {},
    "paas_list_applications": {},
}


class _DriftHandler(logging.Handler):
    """Collects the lenient-parse warnings (spec drift) of the session."""

    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self.messages: List[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


def _record(request: httpx.Request) -> None:
    _METHODS.append(request.method)


@pytest.fixture(scope="session")
def live_client() -> Iterator[Parspack]:
    if not _TOKEN:
        pytest.skip("set PARSPACK_LIVE_TOKEN to run the live read-only suite")
    drift = _DriftHandler()
    logger = logging.getLogger("parspack")
    logger.addHandler(drift)
    http = httpx.Client(
        timeout=30.0,
        trust_env=False,
        follow_redirects=False,
        event_hooks={"request": [_record]},
    )
    client = Parspack(token=_TOKEN, read_only=True, trust_env=False, http_client=http)
    try:
        yield client
    finally:
        client.close()
        http.close()
        logger.removeHandler(drift)
        if drift.messages:
            report = "\n".join(f"  {m}" for m in sorted(set(drift.messages)))
            print(f"\nspec drift (lenient-parse mismatches):\n{report}")  # noqa: T201
        assert _METHODS, "no request was sent"
        assert set(_METHODS) == {"GET"}, f"non-GET requests were sent: {sorted(set(_METHODS))}"


def _accepting(call: Callable[[], T]) -> Optional[T]:
    """Run ``call``; a product the account lacks (403, CDN plan limit) is a valid outcome."""
    try:
        return call()
    except PermissionDeniedError:  # PlanLimitError is a subclass
        return None


def test_client_is_read_only(live_client: Parspack) -> None:
    assert live_client.config.read_only is True
    assert live_client.config.trust_env is False
    # Booleans first, so a failing assertion cannot echo the token.
    leaked_client = _TOKEN in repr(live_client)
    leaked_config = _TOKEN in repr(live_client.config)
    assert not leaked_client, "the token is visible in repr(client)"
    assert not leaked_config, "the token is visible in repr(client.config)"


def test_account_overview(live_client: Parspack) -> None:
    overview = live_client.account_overview(max_items=5)
    assert overview.summary
    assert set(overview.products) <= {"server", "cdn", "ssl", "domain", "hosting", "paas"}
    for product in overview.products.values():
        assert product.status in ("ok", "error", "skipped")


@pytest.mark.parametrize("op_id", sorted(PROBES))
def test_probe(live_client: Parspack, op_id: str) -> None:
    response = _accepting(lambda: live_client.request(op_id, **PROBES[op_id]))
    if response is None:
        return
    assert isinstance(response, APIResponse)
    assert 200 <= response.status_code < 300
    assert response.operation is not None and response.operation.id == op_id


def test_server_catalogs(live_client: Parspack) -> None:
    for call in (
        live_client.server.sizes.list,
        live_client.server.regions.list,
        live_client.server.images.list,
    ):
        page = _accepting(call)
        if page is not None:
            assert isinstance(page, Page)
            assert page.items == list(page)


def test_first_cdn_zone(live_client: Parspack) -> None:
    zones = _accepting(live_client.cdn.zones.list)
    if not zones:
        pytest.skip("no CDN zone on this account")
    zone_uuid = zones[0].uuid
    assert zone_uuid
    records = _accepting(lambda: live_client.cdn.dns_records.list(str(zone_uuid)))
    if records is not None:
        assert isinstance(records, Page)
    ddos = _accepting(lambda: live_client.cdn.firewall.get_ddos_action(str(zone_uuid)))
    assert ddos is None or not isinstance(ddos, Ack)
