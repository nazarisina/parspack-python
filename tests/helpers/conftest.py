"""One parametrised fixture runs every helper scenario in sync and async mode (DESIGN.md 9.6)."""

from __future__ import annotations

import inspect
from typing import Any, Awaitable, Callable, List, Union

import anyio
import pytest
import respx

from parspack import AsyncParspack, Parspack
from tests.conftest import TOKEN
from tests.fake_api import FakeAPI

from ._shared import fresh_fake


class Clock:
    """A fake monotonic clock that advances only when the client sleeps."""

    def __init__(self) -> None:
        self.t = 0.0
        self.sleeps: List[float] = []

    def now(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.t += seconds

    async def async_sleep(self, seconds: float) -> None:
        self.sleep(seconds)


async def _await(value: Awaitable[Any]) -> Any:
    return await value


class Mode:
    """Builds clients and runs helper calls in one mode (``sync`` or ``async``)."""

    def __init__(self, name: str, clock: Clock) -> None:
        self.name = name
        self.clock = clock

    @property
    def is_async(self) -> bool:
        return self.name == "async"

    def client(self, **kwargs: Any) -> Union[Parspack, AsyncParspack]:
        kwargs.setdefault("token", TOKEN)
        kwargs.setdefault("_rng", lambda: 0.5)
        kwargs.setdefault("_now", self.clock.now)
        if self.is_async:
            kwargs.setdefault("_sleep", self.clock.async_sleep)
            return AsyncParspack(**kwargs)
        kwargs.setdefault("_sleep", self.clock.sleep)
        return Parspack(**kwargs)

    def run(self, value: Any) -> Any:
        """The value itself (sync) or the awaited coroutine (async)."""
        if inspect.isawaitable(value):
            assert self.is_async, "a sync helper returned an awaitable"
            return anyio.run(_await, value)
        return value

    def call(self, client: Any, name: str, *args: Any, **kwargs: Any) -> Any:
        method: Callable[..., Any] = getattr(client, name)
        assert inspect.iscoroutinefunction(method) is self.is_async
        return self.run(method(*args, **kwargs))


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture(params=["sync", "async"])
def mode(request: pytest.FixtureRequest, clock: Clock) -> Mode:
    return Mode(request.param, clock)


@pytest.fixture
def fake(respx_mock: respx.MockRouter) -> FakeAPI:
    return fresh_fake(respx_mock)
