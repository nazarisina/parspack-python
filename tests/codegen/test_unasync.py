"""Unasync (DESIGN.md section 4.6): token rules, the name map, idempotence, strings."""

from __future__ import annotations

from pathlib import Path

import pytest

from codegen.load import ROOT
from codegen.unasync import convert_files, unasync_source


def test_async_def_and_await_are_dropped() -> None:
    src = "async def f(x):\n    return await g(x)\n"
    assert unasync_source(src) == "def f(x):\n    return g(x)\n"


def test_async_with_and_async_for_are_dropped() -> None:
    src = (
        "async def f():\n"
        "    async with a() as b:\n"
        "        async for x in b:\n"
        "            await x.aclose()\n"
    )
    assert unasync_source(src) == (
        "def f():\n    with a() as b:\n        for x in b:\n            x.close()\n"
    )


def test_await_with_extra_spaces() -> None:
    assert unasync_source("y = await   f()\n") == "y = f()\n"


@pytest.mark.parametrize(
    ("async_name", "sync_name"),
    [
        ("AsyncParspack", "Parspack"),
        ("AsyncRawAPI", "RawAPI"),
        ("AsyncPaginator", "Paginator"),
        ("AsyncTransport", "SyncTransport"),
        ("AsyncAPIResource", "APIResource"),
        ("AsyncIterator", "Iterator"),
        ("AsyncIterable", "Iterable"),
        ("__aenter__", "__enter__"),
        ("__aexit__", "__exit__"),
        ("__aiter__", "__iter__"),
        ("__anext__", "__next__"),
        ("StopAsyncIteration", "StopIteration"),
        ("aclose", "close"),
        ("run_concurrently", "run_sequentially"),
    ],
)
def test_name_map(async_name: str, sync_name: str) -> None:
    assert unasync_source(f"x = {async_name}\n") == f"x = {sync_name}\n"
    assert unasync_source(f"obj.{async_name}()\n") == f"obj.{sync_name}()\n"


def test_generated_resource_classes() -> None:
    src = "class AsyncServerVmsResource(AsyncAPIResource):\n    pass\n"
    assert unasync_source(src) == "class ServerVmsResource(APIResource):\n    pass\n"
    src = "def vms(self) -> AsyncServerVmsResource: ...\n"
    assert unasync_source(src) == "def vms(self) -> ServerVmsResource: ...\n"


def test_httpx_async_client() -> None:
    assert unasync_source("c = httpx.AsyncClient(timeout=1)\n") == "c = httpx.Client(timeout=1)\n"


def test_awaitable_is_unwrapped() -> None:
    src = "def f() -> Awaitable[Dict[str, List[int]]]:\n    ...\n"
    assert unasync_source(src) == "def f() -> Dict[str, List[int]]:\n    ...\n"
    src = "x: Callable[[], Awaitable[None]] = g\n"
    assert unasync_source(src) == "x: Callable[[], None] = g\n"


def test_import_paths() -> None:
    src = (
        "from parspack._async.client import AsyncParspack\n"
        "from .._async import transport\n"
        "import parspack._async.paginator\n"
    )
    assert unasync_source(src) == (
        "from parspack._sync.client import Parspack\n"
        "from .._sync import transport\n"
        "import parspack._sync.paginator\n"
    )


def test_anyio_sleep() -> None:
    src = "import anyio\n\nasync def f():\n    await anyio.sleep(1)\n"
    assert unasync_source(src) == "import time\n\ndef f():\n    time.sleep(1)\n"


def test_unrelated_names_are_untouched() -> None:
    src = "import asyncio\nAsyncio = 1\nasync_mode = Asynchronous\nAsync = 2\n"
    assert unasync_source(src) == src


# ----------------------------------------------------------------------- strings and comments


def test_strings_mentioning_await_are_untouched() -> None:
    src = 'x = "await the async result via anyio in _async"\n'
    assert unasync_source(src) == src


def test_comments_mentioning_await_are_untouched() -> None:
    src = "# await me, async with care\nx = 1  # anyio\n"
    assert unasync_source(src) == src


def test_strings_and_comments_go_through_the_name_map() -> None:
    src = 'def f():\n    """Return an AsyncPaginator; see AsyncParspack.aclose."""\n# AsyncRawAPI\n'
    assert unasync_source(src) == (
        'def f():\n    """Return an Paginator; see Parspack.close."""\n# RawAPI\n'
    )


def test_string_annotations_are_renamed() -> None:
    src = 'def server(self) -> "AsyncServerProduct": ...\n'
    assert unasync_source(src) == 'def server(self) -> "ServerProduct": ...\n'


def test_await_placeholder_in_docstrings() -> None:
    src = 'def f():\n    """>>> page = |await| client.server.vms.list()"""\n'
    assert unasync_source(src) == 'def f():\n    """>>> page = client.server.vms.list()"""\n'


# ----------------------------------------------------------------------- idempotence

SAMPLE = '''"""Module docstring mentioning await and AsyncParspack."""
from typing import AsyncIterator, Awaitable

import anyio
import httpx

from .._async.paginator import AsyncPaginator


class AsyncThingResource(AsyncAPIResource):
    async def __aenter__(self) -> "AsyncThingResource":
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    def __aiter__(self) -> AsyncIterator[int]:
        return self

    async def __anext__(self) -> int:
        raise StopAsyncIteration

    async def run(self, client: httpx.AsyncClient) -> Awaitable[int]:
        async with client:
            async for x in self:  # await nothing here
                await anyio.sleep(0)
        return await run_concurrently([])
'''


def test_idempotent_on_a_sample() -> None:
    once = unasync_source(SAMPLE)
    assert unasync_source(once) == once
    assert "async " not in once.replace("Module docstring mentioning await and", "")
    assert "await " not in once.split("\n", 1)[1].replace("# await nothing here", "")


def _async_sources() -> list:
    base = ROOT / "src" / "parspack" / "_async"
    return sorted(base.rglob("*.py"))


def test_idempotent_on_the_async_tree() -> None:
    files = _async_sources()
    assert files
    for path in files:
        once = unasync_source(path.read_text(encoding="utf-8"))
        assert unasync_source(once) == once, path


def test_no_async_tokens_left_in_the_converted_tree() -> None:
    import io
    import tokenize

    for path in _async_sources():
        out = unasync_source(path.read_text(encoding="utf-8"))
        names = {
            t.string
            for t in tokenize.generate_tokens(io.StringIO(out).readline)
            if t.type == tokenize.NAME
        }
        assert not names & {"await", "async", "AsyncParspack", "AsyncPaginator", "anyio"}, path
        compile(out, str(path), "exec")


def test_convert_files_maps_paths_and_skips_other_files() -> None:
    files = {
        "src/parspack/_async/a.py": "async def f():\n    await g()\n",
        "src/parspack/_async/sub/b.py": "x = AsyncParspack\n",
        "src/parspack/_async/data.json": "{}",
        "src/parspack/other.py": "async def h():\n    pass\n",
    }
    out = convert_files(files, "src/parspack/_async/", "src/parspack/_sync/")
    assert out == {
        "src/parspack/_sync/a.py": "def f():\n    g()\n",
        "src/parspack/_sync/sub/b.py": "x = Parspack\n",
    }


def test_sync_tree_exists_for_every_async_module() -> None:
    async_root = ROOT / "src" / "parspack" / "_async"
    sync_root = ROOT / "src" / "parspack" / "_sync"
    for path in _async_sources():
        rel: Path = path.relative_to(async_root)
        assert (sync_root / rel).is_file(), rel
