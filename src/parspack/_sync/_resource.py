"""Base class of the generated resource and product classes."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .client import Parspack

__all__ = ["APIResource"]


class APIResource:
    """Holds the client; generated methods call its private ``_request_*`` helpers."""

    def __init__(self, client: Parspack) -> None:
        self._client = client

    def __repr__(self) -> str:
        return f"<{type(self).__name__}>"
