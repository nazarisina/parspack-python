"""Page metadata and the next-page decision (DESIGN.md section 7.6)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Dict, Generic, Iterator, List, Optional, Tuple, TypeVar

from ._operation import Operation

if TYPE_CHECKING:
    from ._response import APIResponse

__all__ = ["Page", "PageInfo", "PageState", "page_info"]

T = TypeVar("T")


@dataclass(frozen=True)
class PageInfo:
    """Paging signals found in a response body. ``None`` means "the response did not say"."""

    has_next: Optional[bool] = None
    total: Optional[int] = None
    current: Optional[int] = None
    last: Optional[int] = None
    per_page: Optional[int] = None


def _num(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    return None


def _info_of(obj: Dict[str, Any]) -> Optional[PageInfo]:
    raw_meta = obj.get("meta")
    meta: Dict[str, Any] = raw_meta if isinstance(raw_meta, dict) else obj
    total = _num(meta.get("total"))
    if total is None:
        total = _num(obj.get("total"))
    current = _num(meta.get("current_page"))
    last = _num(meta.get("last_page"))
    per_page = _num(meta.get("per_page"))
    links = obj.get("links")
    if current is not None and last is not None:
        return PageInfo(current < last, total, current, last, per_page)
    if isinstance(links, dict) and isinstance(links.get("pages"), dict):
        return PageInfo(bool(links["pages"].get("next")), total, current, last, per_page)
    if isinstance(links, dict) and "next" in links:
        return PageInfo(bool(links.get("next")), total, current, last, per_page)
    if "next_page_url" in obj:
        return PageInfo(bool(obj.get("next_page_url")), total, current, last, per_page)
    if total is not None:
        return PageInfo(None, total, current, last, per_page)
    return None


def page_info(body: Any) -> PageInfo:
    """Paging signals of a body, checked on the body and then on ``body["data"]``."""
    if not isinstance(body, dict):
        return PageInfo()
    for obj in (body, body.get("data")):
        if isinstance(obj, dict):
            info = _info_of(obj)
            if info is not None:
                return info
    return PageInfo()


class Page(Generic[T]):
    """One page of a list: the items plus what the response said about paging."""

    def __init__(
        self,
        *,
        items: List[T],
        info: Optional[PageInfo] = None,
        raw: Any = None,
        response: Optional[APIResponse] = None,
    ) -> None:
        info = info or PageInfo()
        self.items: List[T] = items
        self.page: Optional[int] = info.current
        self.per_page: Optional[int] = info.per_page
        self.last_page: Optional[int] = info.last
        self.total: Optional[int] = info.total
        self.has_next: Optional[bool] = info.has_next
        self.raw: Any = raw
        self.response = response
        self.info = info

    def __iter__(self) -> Iterator[T]:
        return iter(self.items)

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, index: int) -> T:
        return self.items[index]

    def __bool__(self) -> bool:
        return bool(self.items)

    def __repr__(self) -> str:
        return (
            f"Page(items={len(self.items)}, page={self.page}, last_page={self.last_page}, "
            f"total={self.total}, has_next={self.has_next})"
        )


class PageState:
    """The pure part of the paginator loop (a port of core's ``listAll``)."""

    def __init__(self, op: Operation, args: Dict[str, Any]) -> None:
        self.op = op
        self.declared = op.pagination is not None
        self.page_arg = op.pagination.page if op.pagination else "page"
        self.per_arg = op.pagination.per_page if op.pagination else None
        norm = op.normalize_args(args)
        self.args = norm
        self.page = _num(norm.get(self.page_arg)) or 1
        self.per_page = _num(norm.get(self.per_arg)) if self.per_arg else None
        self.previous: Optional[List[Any]] = None
        self.seen = 0
        self.done = False

    def request_args(self) -> Dict[str, Any]:
        if self.declared or self.page > 1:
            return {**self.args, self.page_arg: self.page}
        return dict(self.args)

    def advance(self, raw_items: List[Any], body: Any) -> Tuple[bool, PageInfo]:
        """Record a fetched page. Returns ``(yield_it, info)`` and sets ``done``."""
        info = page_info(body)
        if not raw_items:
            self.done = True
            return self.previous is None, info
        if self.previous is not None and raw_items == self.previous:
            self.done = True  # the API ignores the page parameter
            return False, info
        self.previous = raw_items
        self.seen += len(raw_items)
        if info.has_next is not None:
            more = info.has_next
        elif info.total is not None and self.declared:
            more = self.seen < info.total
        elif self.per_arg and self.per_page:
            more = len(raw_items) >= self.per_page
        else:
            more = self.declared
        if not more:
            self.done = True
        else:
            self.page += 1
        return True, info
