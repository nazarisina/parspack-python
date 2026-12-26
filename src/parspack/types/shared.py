"""Hand-written shared types: actions, rule items and the results of the helpers."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Union

from pydantic import Field
from typing_extensions import Literal, TypedDict

from .._models import ParspackModel

__all__ = [
    "COUNTRY_IRAN",
    "AccountOverview",
    "Action",
    "DnsUpsertResult",
    "ProductOverview",
    "RuleItem",
    "VmMatch",
    "ZoneMatch",
]

#: ``country_code`` value of Iran in CDN rule items.
COUNTRY_IRAN = 105


class RuleItem(TypedDict):
    """One condition of a CDN origin / transform / page rule.

    ``rule_items`` is a list of OR-groups, each a list of AND-ed ``RuleItem``. Fields seen:
    ``full_url``, ``country_code``, ``user_agent``; operations: ``equals``, ``contains``,
    ``list``, ``from_list``.
    """

    field: str
    operation: str
    value: Any


class Action(ParspackModel):
    """A Cloud Server action (``{"action": {...}}``)."""

    id: Optional[Union[str, int]] = None
    status: Optional[str] = None
    type: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    resource_id: Optional[Union[str, int]] = None
    resource_type: Optional[str] = None
    region: Any = None


class VmMatch(ParspackModel):
    """A VM found by :meth:`Parspack.find_vm`."""

    match: Literal["id", "ip", "name", "reserved_ip", "name_partial"]
    vm: Any = None
    """The VM (a ``parspack.types.server.Vm``), or a summary of an unassigned reserved IP."""


class ZoneMatch(ParspackModel):
    """A CDN zone found by :meth:`Parspack.find_zone`."""

    match: Literal["uuid", "domain", "parent_zone", "partial"]
    zone: Any = None
    """The zone (a ``parspack.types.cdn.Zone``)."""


class DnsUpsertResult(ParspackModel):
    """What :meth:`Parspack.upsert_dns_record` did."""

    action: Literal["created", "appended", "updated", "replaced", "unchanged", "failed"]
    zone_uuid: str
    host: str
    type: str
    ttl: Optional[int] = None
    proxy: Optional[str] = None
    records: List[Dict[str, Any]] = Field(default_factory=list)
    previous_records: List[Dict[str, Any]] = Field(default_factory=list)
    steps: List[Dict[str, Any]] = Field(default_factory=list)


class ProductOverview(ParspackModel):
    """One product of :class:`AccountOverview`."""

    status: Literal["ok", "error", "skipped"]
    operation: Optional[str] = None
    count: Optional[int] = None
    items: List[Dict[str, Any]] = Field(default_factory=list)
    more_pages: Optional[bool] = None
    error: Optional[str] = None
    http_status: Optional[int] = None
    note: Optional[str] = None


class AccountOverview(ParspackModel):
    """The result of :meth:`Parspack.account_overview`."""

    summary: str
    products: Dict[str, ProductOverview] = Field(default_factory=dict)
