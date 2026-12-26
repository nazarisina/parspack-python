"""Auto-pagination over every page of a list operation."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, AsyncIterator, Dict, Generic, List, Optional, Type, TypeVar

from .._models import parse_lenient
from .._operation import Operation
from .._pagination import Page, PageState
from .._response import list_items
from .._types import RequestOptions

if TYPE_CHECKING:
    from pydantic import BaseModel

    from .client import AsyncParspack

__all__ = ["AsyncPaginator"]

T = TypeVar("T")


class AsyncPaginator(Generic[T]):
    """Iterates over every item of every page. Created by ``*_iter`` methods and ``paginate``.

    The safety gate already ran when the paginator was created; requests are sent lazily.
    """

    def __init__(
        self,
        client: AsyncParspack,
        op: Operation,
        args: Dict[str, Any],
        item_type: Optional[Type[BaseModel]],
        options: Optional[RequestOptions] = None,
    ) -> None:
        self._client = client
        self._op = op
        self._args = args
        self._item_type = item_type
        self._options = options

    @property
    def operation(self) -> Operation:
        return self._op

    async def pages(self, *, max_pages: Optional[int] = None) -> AsyncIterator[Page[T]]:
        """Every page, in order. ``max_pages`` stops early."""
        client = self._client
        state = PageState(self._op, self._args)
        fetched = 0
        while not state.done and (max_pages is None or fetched < max_pages):
            response = await client._transport.execute(
                self._op, state.request_args(), client.config, self._options
            )
            body = response.json()
            raw_items = list_items(body, self._op.shape.path)
            keep, info = state.advance(raw_items, body)
            if not keep:
                break
            fetched += 1
            items: List[Any] = raw_items
            if self._item_type is not None:
                strict = client.config.strict_models
                items = [
                    parse_lenient(self._item_type, item, strict=strict, where=self._op.id)
                    for item in raw_items
                ]
            yield Page(items=items, info=info, raw=body, response=response)

    async def __aiter__(self) -> AsyncIterator[T]:
        async for page in self.pages():
            for item in page:
                yield item

    async def to_list(self, *, limit: Optional[int] = None) -> List[T]:
        """Every item (or the first ``limit`` items) as a list."""
        out: List[T] = []
        async for page in self.pages():
            for item in page:
                if limit is not None and len(out) >= limit:
                    return out
                out.append(item)
            if limit is not None and len(out) >= limit:
                break
        return out

    async def first(self) -> Optional[T]:
        """The first item, or ``None`` when the list is empty (one request)."""
        items = await self.to_list(limit=1)
        return items[0] if items else None

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self._op.id}>"
