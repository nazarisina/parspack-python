"""A FakeAPI built once per session and plugged into each test's respx router.

Building the 490 routes of :class:`FakeAPI` costs about half a second; the helper and parity
suites build it once and reset its bodies, sequences and call records for every test.
"""

from __future__ import annotations

from functools import lru_cache

import respx

from tests.fake_api import FakeAPI


@lru_cache(maxsize=1)
def _session_fake() -> FakeAPI:
    return FakeAPI(respx.MockRouter(assert_all_mocked=True, assert_all_called=False))


def fresh_fake(test_router: respx.MockRouter) -> FakeAPI:
    """The shared FakeAPI, reset, answering every request of ``test_router``."""
    fake = _session_fake()
    fake.bodies.clear()
    fake.sequences.clear()
    fake.router.reset()
    test_router.route().mock(side_effect=fake.router.handler)
    return fake
