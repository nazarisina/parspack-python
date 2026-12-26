"""Base class of the generated resource and product classes."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .client import AsyncParspack

__all__ = ["AsyncAPIResource"]


class AsyncAPIResource:
    """Holds the client; generated methods call its private ``_request_*`` helpers."""

    def __init__(self, client: AsyncParspack) -> None:
        self._client = client

    def __repr__(self) -> str:
        return f"<{type(self).__name__}>"
