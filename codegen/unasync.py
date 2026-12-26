"""Step 8: rewrite ``src/parspack/_async/**`` into ``src/parspack/_sync/**`` (DESIGN.md 4.6).

Works on tokens (``tokenize``): ``async`` before ``def``/``for``/``with`` and every ``await`` are
dropped, ``Awaitable[X]`` becomes ``X``, and identifiers are renamed through :data:`NAME_MAP`
and the ``Async<Name>`` -> ``<Name>`` rule. Strings and comments only go through the name map
(whole words), so a docstring that mentions ``await`` is left alone.
"""

from __future__ import annotations

import io
import re
import tokenize
from pathlib import Path
from typing import Dict, List, Tuple

NAME_MAP: Dict[str, str] = {
    "AsyncParspack": "Parspack",
    "AsyncRawAPI": "RawAPI",
    "AsyncPaginator": "Paginator",
    "AsyncTransport": "SyncTransport",
    "AsyncAPIResource": "APIResource",
    "AsyncClient": "Client",
    "AsyncIterator": "Iterator",
    "AsyncIterable": "Iterable",
    "__aenter__": "__enter__",
    "__aexit__": "__exit__",
    "__aiter__": "__iter__",
    "__anext__": "__next__",
    "StopAsyncIteration": "StopIteration",
    "aclose": "close",
    "_async": "_sync",
    "anyio": "time",
    "run_concurrently": "run_sequentially",
}
ASYNC_PREFIX = re.compile(r"^Async([A-Z]\w*)$")
STRING_WORD = re.compile(r"\b(Async[A-Z]\w*|__a(?:enter|exit|iter|next)__|aclose)\b")


def rename(name: str) -> str:
    if name in NAME_MAP:
        return NAME_MAP[name]
    m = ASYNC_PREFIX.match(name)
    if m:
        return m.group(1)
    return name


AWAIT_PLACEHOLDER = "|await| "


def rename_in_text(text: str) -> str:
    """Rename identifiers in a string or comment; drop the docstring ``|await| `` placeholder."""
    return STRING_WORD.sub(lambda m: rename(m.group(0)), text.replace(AWAIT_PLACEHOLDER, ""))


def unasync_source(source: str) -> str:
    lines = source.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))

    def pos(rc: Tuple[int, int]) -> int:
        return offsets[rc[0] - 1] + rc[1]

    tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    edits: List[Tuple[int, int, str]] = []
    bracket_stack: List[bool] = []  # True when the bracket opened an Awaitable[...]
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        nxt = tokens[i + 1] if i + 1 < len(tokens) else None
        start, end = pos(tok.start), pos(tok.end)
        if tok.type == tokenize.NAME and tok.string in ("async", "await"):
            drop = tok.string == "await" or (
                nxt is not None and nxt.string in ("def", "for", "with")
            )
            if drop:
                stop = end
                while stop < len(source) and source[stop] == " ":
                    stop += 1
                edits.append((start, stop, ""))
                i += 1
                continue
        if (
            tok.type == tokenize.NAME
            and tok.string == "Awaitable"
            and nxt is not None
            and nxt.string == "["
        ):
            edits.append((start, pos(nxt.end), ""))
            bracket_stack.append(True)
            i += 2
            continue
        if tok.type == tokenize.OP and tok.string in "([{":
            bracket_stack.append(False)
        elif tok.type == tokenize.OP and tok.string in ")]}":
            if bracket_stack and bracket_stack.pop():
                edits.append((start, end, ""))
        elif tok.type == tokenize.NAME:
            new = rename(tok.string)
            if new != tok.string:
                edits.append((start, end, new))
        elif tok.type in (tokenize.STRING, tokenize.COMMENT):
            new = rename_in_text(tok.string)
            if new != tok.string:
                edits.append((start, end, new))
        i += 1
    out = source
    for start, end, text in sorted(edits, reverse=True):
        out = out[:start] + text + out[end:]
    return out


def convert_tree(src: Path, dst: Path) -> Dict[Path, str]:
    """``destination path -> converted source`` for every ``.py`` under ``src``."""
    out: Dict[Path, str] = {}
    for path in sorted(src.rglob("*.py")):
        rel = path.relative_to(src)
        out[dst / rel] = unasync_source(path.read_text(encoding="utf-8"))
    return out


def convert_files(files: Dict[str, str], src_prefix: str, dst_prefix: str) -> Dict[str, str]:
    """Convert in-memory files whose path starts with ``src_prefix``."""
    return {
        dst_prefix + path[len(src_prefix) :]: unasync_source(text)
        for path, text in files.items()
        if path.startswith(src_prefix) and path.endswith(".py")
    }
