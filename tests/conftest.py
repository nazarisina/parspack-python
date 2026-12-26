"""Shared fixtures: sentinel token, clean environment, no network, client factories."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List

import pytest
import respx

from parspack import AsyncParspack, Parspack

TOKEN = "tok_SENTINEL_0123456789abcdef"
ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True, scope="session")
def _shared_ssl_context() -> Iterator[None]:
    """Build one SSL context for the session; loading certifi costs ~0.3 s per client on Windows.

    Requests never leave the process (respx intercepts them), so sharing is harmless.
    """
    import httpx._transports.default as transports

    original = transports.create_ssl_context
    cache: Dict[Any, Any] = {}

    def cached(verify: Any = True, cert: Any = None, trust_env: bool = True) -> Any:
        if verify is not True or cert is not None:
            return original(verify=verify, cert=cert, trust_env=trust_env)
        if trust_env not in cache:
            cache[trust_env] = original(verify=verify, cert=cert, trust_env=trust_env)
        return cache[trust_env]

    transports.create_ssl_context = cached  # type: ignore[assignment]
    try:
        yield
    finally:
        transports.create_ssl_context = original  # type: ignore[assignment]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Every test runs without PARSPACK_* variables and with an empty CLI config directory."""
    for key in list(os.environ):
        if key.startswith("PARSPACK_"):
            monkeypatch.delenv(key, raising=False)
    config_dir = tmp_path / "parspack-config"
    config_dir.mkdir()
    monkeypatch.setenv("PARSPACK_CONFIG_DIR", str(config_dir))
    return config_dir


@pytest.fixture(autouse=True)
def no_network(request: pytest.FixtureRequest) -> Iterator[respx.MockRouter]:
    """No test touches the network unless marked ``live``."""
    if request.node.get_closest_marker("live"):
        yield respx.MockRouter()
        return
    with respx.mock(assert_all_mocked=True, assert_all_called=False) as router:
        yield router


@pytest.fixture
def respx_mock(no_network: respx.MockRouter) -> respx.MockRouter:
    return no_network


class Sleeps:
    """Records the delays a client would have slept."""

    def __init__(self) -> None:
        self.calls: List[float] = []

    def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)

    async def async_sleep(self, seconds: float) -> None:
        self.calls.append(seconds)


@pytest.fixture
def sleeps() -> Sleeps:
    return Sleeps()


@pytest.fixture
def make_client(sleeps: Sleeps) -> Callable[..., Parspack]:
    created: List[Parspack] = []

    def factory(**kwargs: Any) -> Parspack:
        kwargs.setdefault("token", TOKEN)
        kwargs.setdefault("_sleep", sleeps)
        kwargs.setdefault("_rng", lambda: 0.5)
        client = Parspack(**kwargs)
        created.append(client)
        return client

    return factory


@pytest.fixture
def make_async_client(sleeps: Sleeps) -> Callable[..., AsyncParspack]:
    def factory(**kwargs: Any) -> AsyncParspack:
        kwargs.setdefault("token", TOKEN)
        kwargs.setdefault("_sleep", sleeps.async_sleep)
        kwargs.setdefault("_rng", lambda: 0.5)
        return AsyncParspack(**kwargs)

    return factory


def pytest_collection_modifyitems(config: pytest.Config, items: List[pytest.Item]) -> None:
    if os.environ.get("PARSPACK_LIVE_TOKEN"):
        return
    skip = pytest.mark.skip(reason="set PARSPACK_LIVE_TOKEN to run the live read-only suite")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip)
