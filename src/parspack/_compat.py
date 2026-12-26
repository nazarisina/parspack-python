"""The two pieces of the I/O shell that cannot be produced by token rewriting.

``run_concurrently`` (async) and ``run_sequentially`` (sync) take a list of zero-argument
callables and return their results in order. ``codegen/unasync.py`` maps the first name to the
second, so the sync client runs sequentially what the async client runs concurrently.
"""

from __future__ import annotations

from typing import Any, Awaitable, Callable, List, Sequence, TypeVar

import anyio

__all__ = ["run_concurrently", "run_sequentially"]

T = TypeVar("T")


async def run_concurrently(thunks: Sequence[Callable[[], Awaitable[T]]]) -> List[T]:
    """Await every thunk concurrently (one ``anyio`` task group); results in input order."""
    results: List[Any] = [None] * len(thunks)

    async def run(index: int, thunk: Callable[[], Awaitable[T]]) -> None:
        results[index] = await thunk()

    async with anyio.create_task_group() as group:
        for index, thunk in enumerate(thunks):
            group.start_soon(run, index, thunk)
    return results


def run_sequentially(thunks: Sequence[Callable[[], T]]) -> List[T]:
    """Call every thunk in order."""
    return [thunk() for thunk in thunks]
