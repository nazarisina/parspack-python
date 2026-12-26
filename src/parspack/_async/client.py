"""The ``AsyncParspack`` client (the source of truth for both clients)."""

from __future__ import annotations

import random
from functools import cached_property
from time import monotonic
from types import MappingProxyType
from typing import (
    Any,
    Awaitable,
    Callable,
    Dict,
    List,
    Mapping,
    Optional,
    Sequence,
    Type,
    TypeVar,
    Union,
    overload,
)

import anyio
import httpx
from pydantic import BaseModel

from .._config import ClientConfig, mask_token, resolve_config
from .._errors import ConfigError, InvalidRequestError
from .._generated.names import SDK_PATHS
from .._generated.registry import OPERATIONS
from .._models import Ack
from .._operation import Operation
from .._pagination import Page
from .._request import PreparedRequest, build_request
from .._response import APIResponse, ack_from_body, convert, make_page, unwrap
from .._safety import call_risk, gate
from .._types import RequestOptions
from ..types.shared import AccountOverview, Action, DnsUpsertResult, VmMatch, ZoneMatch
from . import helpers as _helpers
from ._products import AsyncProductsMixin
from .paginator import AsyncPaginator
from .raw import AsyncRawAPI
from .transport import AsyncTransport

__all__ = ["AsyncParspack"]

M = TypeVar("M", bound=BaseModel)
_UNSET: Any = object()


def lookup_operation(operation_id: str) -> Operation:
    """An operation by catalog id or SDK path (``server.vms.list``)."""
    key = operation_id.strip()
    op = OPERATIONS.get(key)
    if op is None and key in SDK_PATHS:
        op = OPERATIONS.get(SDK_PATHS[key])
    if op is None:
        raise InvalidRequestError(
            f'Unknown operation "{operation_id}". Use a catalog id such as "server_list_all_vms" '
            'or an SDK path such as "server.vms.list" (see client.operations).'
        )
    return op


class AsyncParspack(AsyncProductsMixin):
    """Client for the Parspack public APIs (Cloud Server, CDN, SSL, Domains, Hosting, PaaS).

    Safe by default: destructive and billable operations raise :class:`parspack.SafetyError`
    until ``allow_destructive=True`` / ``allow_billing=True`` (or ``with_options``) enable them.
    """

    operations: Mapping[str, Operation] = MappingProxyType(OPERATIONS)

    def __init__(
        self,
        token: Optional[str] = None,
        *,
        profile: Optional[str] = None,
        product_tokens: Optional[Mapping[str, str]] = None,
        paas_api_key: Optional[str] = None,
        paas_namespace: Optional[str] = None,
        base_urls: Optional[Mapping[str, str]] = None,
        read_only: Optional[bool] = None,
        allow_destructive: Optional[bool] = None,
        allow_billing: Optional[bool] = None,
        deny_operations: Optional[Sequence[str]] = None,
        products: Optional[Sequence[str]] = None,
        timeout: Union[float, httpx.Timeout, None] = None,
        max_retries: Optional[int] = None,
        retry_base_delay: float = 0.5,
        retry_max_delay: float = 30.0,
        lang: Optional[str] = None,
        user_agent: Optional[str] = None,
        proxy: Optional[str] = None,
        http_client: Optional[httpx.AsyncClient] = None,
        strict_models: bool = False,
        trust_env: bool = True,
        _sleep: Optional[Callable[[float], Awaitable[Any]]] = None,
        _now: Optional[Callable[[], float]] = None,
        _rng: Optional[Callable[[], float]] = None,
        _environ: Optional[Mapping[str, str]] = None,
    ) -> None:
        self.config: ClientConfig = resolve_config(
            token=token,
            profile=profile,
            product_tokens=product_tokens,
            paas_api_key=paas_api_key,
            paas_namespace=paas_namespace,
            base_urls=base_urls,
            read_only=read_only,
            allow_destructive=allow_destructive,
            allow_billing=allow_billing,
            deny_operations=deny_operations,
            products=products,
            timeout=timeout,
            max_retries=max_retries,
            retry_base_delay=retry_base_delay,
            retry_max_delay=retry_max_delay,
            lang=lang,
            user_agent=user_agent,
            strict_models=strict_models,
            trust_env=trust_env,
            environ=_environ,
        )
        if http_client is not None and proxy is not None:
            raise ConfigError("Pass proxy= or http_client=, not both: configure the proxy on it.")
        owns = http_client is None
        if http_client is None:
            http_client = httpx.AsyncClient(
                timeout=self.config.timeout,
                proxy=proxy,
                trust_env=trust_env,
                follow_redirects=False,
            )
        self._transport = AsyncTransport(
            http_client,
            owns_http=owns,
            sleep=_sleep or anyio.sleep,
            now=_now or monotonic,
            rng=_rng or random.random,
        )
        self._owner = True

    @classmethod
    def _derive(cls, config: ClientConfig, transport: AsyncTransport) -> AsyncParspack:
        clone = cls.__new__(cls)
        clone.config = config
        clone._transport = transport
        clone._owner = False
        return clone

    # ------------------------------------------------------------------ public API

    @cached_property
    def raw(self) -> AsyncRawAPI:
        """Requests to arbitrary paths of a product API (gated, authenticated)."""
        return AsyncRawAPI(self)

    def with_options(
        self,
        *,
        read_only: Optional[bool] = _UNSET,
        allow_destructive: Optional[bool] = _UNSET,
        allow_billing: Optional[bool] = _UNSET,
        deny_operations: Optional[Sequence[str]] = _UNSET,
        timeout: Union[float, httpx.Timeout, None] = _UNSET,
        max_retries: Optional[int] = _UNSET,
        lang: Optional[str] = _UNSET,
        paas_namespace: Optional[str] = _UNSET,
        strict_models: bool = _UNSET,
    ) -> AsyncParspack:
        """A client that shares this one's connection pool with some settings changed.

        ``read_only`` set by ``PARSPACK_READ_ONLY`` and the environment's deny list stay in force.
        """
        from .._config import resolve_timeout, validate_deny

        changes: Dict[str, Any] = {}
        if read_only is not _UNSET:
            changes["read_only"] = bool(read_only) or self._env_read_only()
        if allow_destructive is not _UNSET:
            changes["allow_destructive"] = bool(allow_destructive)
        if allow_billing is not _UNSET:
            changes["allow_billing"] = bool(allow_billing)
        if deny_operations is not _UNSET:
            deny = list(validate_deny(list(deny_operations or [])))
            env_deny = self._env_deny()
            changes["deny_operations"] = tuple(deny + [p for p in env_deny if p not in deny])
        if timeout is not _UNSET:
            changes["timeout"] = resolve_timeout(timeout)
        if max_retries is not _UNSET:
            if max_retries is not None and max_retries < 0:
                raise ConfigError("max_retries must be >= 0")
            changes["max_retries"] = 3 if max_retries is None else max_retries
        if lang is not _UNSET:
            changes["lang"] = lang or "en"
        if paas_namespace is not _UNSET:
            changes["paas_namespace"] = paas_namespace
        if strict_models is not _UNSET:
            changes["strict_models"] = bool(strict_models)
        return type(self)._derive(self.config.evolve(**changes), self._transport)

    def _env_read_only(self) -> bool:
        from .._config import env_bool

        env = self.config._shared._environ if self.config.trust_env else {}
        return bool(env_bool(env, "PARSPACK_READ_ONLY"))

    def _env_deny(self) -> List[str]:
        from .._config import validate_deny

        env = self.config._shared._environ if self.config.trust_env else {}
        return list(validate_deny(env.get("PARSPACK_DENY_OPERATIONS", "").split(",")))

    async def request(
        self,
        operation_id: str,
        /,
        *,
        request_options: Optional[RequestOptions] = None,
        **params: Any,
    ) -> APIResponse:
        """Call any operation by catalog id or SDK path; returns the :class:`APIResponse`.

        Arguments may use Python names or catalog names; undeclared arguments are passed
        through (query string for GET, JSON body otherwise).
        """
        op = lookup_operation(operation_id)
        return await self._transport.execute(op, params, self.config, request_options)

    def paginate(
        self,
        operation_id: str,
        /,
        *,
        request_options: Optional[RequestOptions] = None,
        **params: Any,
    ) -> AsyncPaginator[Any]:
        """Iterate over every page of any list operation (items are plain dicts)."""
        op = lookup_operation(operation_id)
        gate(op, params, self.config)
        return AsyncPaginator(self, op, dict(params), None, request_options)

    def prepare(self, operation_id: str, /, **params: Any) -> PreparedRequest:
        """The request an operation would send, credentials redacted. Never sends, never gates."""
        op = lookup_operation(operation_id)
        options: Optional[RequestOptions] = params.pop("request_options", None)
        try:
            built = build_request(op, params, self.config, options)
        except ConfigError:
            built = build_request(op, params, self.config, options, with_credentials=False)
        return PreparedRequest.from_built(built, op.id, call_risk(op, params))

    # ------------------------------------------------------------------ helpers

    async def wait_for_action(
        self,
        action_id: Union[str, int],
        *,
        vm_id: Optional[Union[str, int]] = None,
        reserved_ip: Optional[str] = None,
        timeout: float = 300.0,
        poll_interval: float = 5.0,
        on_poll: Optional[Callable[[str, float], Any]] = None,
    ) -> Action:
        """Poll a Cloud Server action until it completes; raise when it fails or times out."""
        return await _helpers.wait_for_action(
            self,
            action_id,
            vm_id=vm_id,
            reserved_ip=reserved_ip,
            timeout=timeout,
            poll_interval=poll_interval,
            on_poll=on_poll,
        )

    async def find_vm(self, query: str, *, max_pages: int = 20) -> List[VmMatch]:
        """VMs matching an id, IP address, exact name or part of a name; best first."""
        return await _helpers.find_vm(self, query, max_pages=max_pages)

    async def resolve_vm(self, query: str) -> Any:
        """Exactly one VM for an id, IP or name (``Vm``); raises when none or several match."""
        return await _helpers.resolve_vm(self, query)

    async def find_zone(self, query: str) -> List[ZoneMatch]:
        """CDN zones matching a uuid, domain, subdomain or URL; best first."""
        return await _helpers.find_zone(self, query)

    async def resolve_zone(self, query: str) -> Any:
        """Exactly one CDN zone (``Zone``) for a uuid, domain, subdomain or URL."""
        return await _helpers.resolve_zone(self, query)

    async def upsert_dns_record(
        self,
        zone: str,
        host: str,
        type: str,
        *,
        content: Optional[str] = None,
        records: Optional[Sequence[Mapping[str, Any]]] = None,
        ttl: Optional[int] = None,
        proxy: Optional[str] = None,
        mode: str = "replace",
    ) -> DnsUpsertResult:
        """Create or update the DNS records of one host and type in a CDN zone."""
        return await _helpers.upsert_dns_record(
            self,
            zone,
            host,
            type,
            content=content,
            records=records,
            ttl=ttl,
            proxy=proxy,
            mode=mode,
        )

    async def account_overview(
        self, *, products: Optional[Sequence[str]] = None, max_items: int = 50
    ) -> AccountOverview:
        """One list call per product; per-product errors are reported, never raised."""
        return await _helpers.account_overview(self, products=products, max_items=max_items)

    # ------------------------------------------------------------------ lifecycle

    async def aclose(self) -> None:
        """Close the connection pool when the client created it (an injected one stays open)."""
        if self._owner:
            await self._transport.aclose()

    async def __aenter__(self) -> AsyncParspack:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    def __repr__(self) -> str:
        peek = self.config._shared.peek()
        if peek is None:
            try:
                peek = self.config._shared.get()
            except ConfigError:
                peek = None
        token = mask_token(peek.token) if peek is not None else "(unreadable profile)"
        source = f", source={peek.source}" if peek is not None and peek.source else ""
        flags = [f"read_only={self.config.read_only}"]
        if self.config.allow_destructive:
            flags.append("allow_destructive=True")
        if self.config.allow_billing:
            flags.append("allow_billing=True")
        return f"{type(self).__name__}(token={token}{source}, {', '.join(flags)})"

    # ------------------------------------------------------- used by generated code

    async def _call(
        self, operation_id: str, args: Mapping[str, Any], options: Optional[RequestOptions]
    ) -> APIResponse:
        return await self._transport.execute(OPERATIONS[operation_id], args, self.config, options)

    async def _request_model(
        self,
        operation_id: str,
        args: Mapping[str, Any],
        *,
        cast_to: Type[M],
        options: Optional[RequestOptions] = None,
    ) -> M:
        response = await self._call(operation_id, args, options)
        result: M = convert(
            response.operation or OPERATIONS[operation_id],
            response,
            cast_to,
            self.config.strict_models,
        )
        return result

    @overload
    async def _request_page(
        self,
        operation_id: str,
        args: Mapping[str, Any],
        *,
        item_type: Type[M],
        options: Optional[RequestOptions] = None,
    ) -> Page[M]: ...

    @overload
    async def _request_page(
        self,
        operation_id: str,
        args: Mapping[str, Any],
        *,
        item_type: None,
        options: Optional[RequestOptions] = None,
    ) -> Page[Any]: ...

    async def _request_page(
        self,
        operation_id: str,
        args: Mapping[str, Any],
        *,
        item_type: Optional[Type[M]],
        options: Optional[RequestOptions] = None,
    ) -> Page[Any]:
        response = await self._call(operation_id, args, options)
        return make_page(OPERATIONS[operation_id], response, item_type, self.config.strict_models)

    async def _request_ack(
        self,
        operation_id: str,
        args: Mapping[str, Any],
        *,
        options: Optional[RequestOptions] = None,
    ) -> Ack:
        response = await self._call(operation_id, args, options)
        return ack_from_body(response.json())

    async def _request_none(
        self,
        operation_id: str,
        args: Mapping[str, Any],
        *,
        options: Optional[RequestOptions] = None,
    ) -> None:
        await self._call(operation_id, args, options)

    async def _request_any(
        self,
        operation_id: str,
        args: Mapping[str, Any],
        *,
        options: Optional[RequestOptions] = None,
    ) -> Any:
        response = await self._call(operation_id, args, options)
        op = OPERATIONS[operation_id]
        if op.shape.kind == "object":
            return convert(op, response, None, self.config.strict_models)
        return unwrap(response.json())

    @overload
    def _paginate(
        self,
        operation_id: str,
        args: Mapping[str, Any],
        *,
        item_type: Type[M],
        options: Optional[RequestOptions] = None,
    ) -> AsyncPaginator[M]: ...

    @overload
    def _paginate(
        self,
        operation_id: str,
        args: Mapping[str, Any],
        *,
        item_type: None,
        options: Optional[RequestOptions] = None,
    ) -> AsyncPaginator[Any]: ...

    def _paginate(
        self,
        operation_id: str,
        args: Mapping[str, Any],
        *,
        item_type: Optional[Type[M]],
        options: Optional[RequestOptions] = None,
    ) -> AsyncPaginator[Any]:
        op = OPERATIONS[operation_id]
        gate(op, args, self.config)
        return AsyncPaginator(self, op, dict(args), item_type, options)
