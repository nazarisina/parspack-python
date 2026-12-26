"""The execute loop: gate, build, send, retry, map errors (DESIGN.md section 7.2)."""

from __future__ import annotations

import itertools
import json
import warnings
from typing import Any, Awaitable, Callable, Dict, Mapping, Optional, Union

import httpx

from .._config import ClientConfig
from .._errors import APIConnectionError, APITimeoutError, error_from_response
from .._logging import logger, redact, redact_body
from .._operation import Operation
from .._request import BuiltRequest, build_request
from .._response import APIResponse, decode_body
from .._retry import RetryPolicy, parse_retry_after
from .._safety import gate
from .._types import RequestOptions

__all__ = ["AsyncTransport"]


class AsyncTransport:
    """Sends built requests with retries. Shared by a client and its ``with_options`` copies."""

    def __init__(
        self,
        http: httpx.AsyncClient,
        *,
        owns_http: bool,
        sleep: Callable[[float], Awaitable[Any]],
        now: Callable[[], float],
        rng: Callable[[], float],
    ) -> None:
        self.http = http
        self.owns_http = owns_http
        self._sleep = sleep
        self._now = now
        self._rng = rng

    async def aclose(self) -> None:
        if self.owns_http:
            await self.http.aclose()

    async def execute(
        self,
        op: Operation,
        args: Mapping[str, Any],
        config: ClientConfig,
        options: Optional[RequestOptions] = None,
    ) -> APIResponse:
        """Run one operation: safety gate, request building, the retry loop."""
        risk = gate(op, args, config)
        built = build_request(op, args, config, options)
        if op.deprecated:
            message = f"{op.id} ({op.sdk_path}) is deprecated by the API."
            warnings.warn(message, DeprecationWarning, stacklevel=3)
            logger.warning("%s", message)
        return await self.send(
            built,
            config=config,
            options=options,
            op=op,
            billable=risk["billable"],
        )

    async def send(
        self,
        built: BuiltRequest,
        *,
        config: ClientConfig,
        options: Optional[RequestOptions] = None,
        op: Optional[Operation] = None,
        billable: bool = False,
        raw: bool = False,
        product: Optional[str] = None,
    ) -> APIResponse:
        options = options or {}
        max_retries = options.get("max_retries", config.max_retries)
        policy = RetryPolicy(
            max_retries=max_retries,
            base_delay=config.retry_base_delay,
            max_delay=config.retry_max_delay,
            rng=self._rng,
        )
        idempotent = bool(options.get("idempotent", False))
        timeout = _timeout(options.get("timeout"), config)
        secrets = built.secrets
        label = op.id if op is not None and not raw else f"{built.method} {built.url.split('?')[0]}"
        attempts_total = max_retries + 1

        for attempt in itertools.count():
            if logger.isEnabledFor(10):
                body = ""
                if built.has_body:
                    body = " body=" + json.dumps(redact_body(built.json or {}), ensure_ascii=False)
                logger.debug(redact(f"→ {label} {built.method} {built.url}{body}", secrets))
            request = self.http.build_request(
                built.method,
                built.url,
                headers=built.headers,
                content=built.content,
                timeout=timeout,
            )
            started = self._now()
            try:
                response = await self.http.send(request, follow_redirects=False)
                content = response.content
            except httpx.TransportError as exc:
                delay = self._exception_delay(policy, op, exc, attempt, billable, idempotent, raw)
                if delay is None:
                    raise self._connection_error(op, built, exc, attempt, label, secrets) from exc
                logger.info(
                    "%s",
                    redact(
                        f"retrying {label} after {type(exc).__name__} in {delay:.2f} s "
                        f"(attempt {attempt + 2}/{attempts_total})",
                        secrets,
                    ),
                )
                await self._sleep(delay)
                continue
            elapsed = max(0.0, self._now() - started)
            logger.debug(
                "← %s HTTP %s in %d ms (%d bytes)",
                redact(label, secrets),
                response.status_code,
                round(elapsed * 1000),
                len(content),
            )
            body = decode_body(content)
            if response.is_success:
                return APIResponse(
                    status_code=response.status_code,
                    headers=response.headers,
                    body=body,
                    operation=op if not raw else None,
                    attempts=attempt + 1,
                    elapsed=elapsed,
                    url=redact(built.url, secrets),
                    method=built.method,
                    strict_models=config.strict_models,
                )
            retry_after = parse_retry_after(response.headers.get("retry-after"))
            delay = None
            if op is not None and not raw:
                delay = policy.on_status(
                    op,
                    response.status_code,
                    retry_after,
                    attempt,
                    billable=billable,
                    idempotent=idempotent,
                )
            if delay is not None:
                logger.info(
                    "%s",
                    redact(
                        f"retrying {label} after HTTP {response.status_code} in {delay:.2f} s "
                        f"(attempt {attempt + 2}/{attempts_total})",
                        secrets,
                    ),
                )
                await self._sleep(delay)
                continue
            raise error_from_response(
                op,
                status=response.status_code,
                headers=response.headers,
                body=body,
                method=built.method,
                url=built.url,
                attempts=attempt + 1,
                secrets=secrets,
                reason=response.reason_phrase,
                product=product,
                retry_after=retry_after,
            )
        raise AssertionError("unreachable")  # pragma: no cover

    @staticmethod
    def _exception_delay(
        policy: RetryPolicy,
        op: Optional[Operation],
        exc: httpx.TransportError,
        attempt: int,
        billable: bool,
        idempotent: bool,
        raw: bool,
    ) -> Optional[float]:
        if op is None or raw:
            if attempt < policy.max_retries and isinstance(
                exc, (httpx.ConnectError, httpx.ConnectTimeout)
            ):
                return policy.backoff(attempt)
            return None
        return policy.on_exception(op, exc, attempt, billable=billable, idempotent=idempotent)

    @staticmethod
    def _connection_error(
        op: Optional[Operation],
        built: BuiltRequest,
        exc: httpx.TransportError,
        attempt: int,
        label: str,
        secrets: list[str],
    ) -> APIConnectionError:
        url = redact(built.url.split("?")[0], secrets)
        retried = f" after {attempt + 1} attempts" if attempt > 0 else ""
        detail = redact(str(exc) or type(exc).__name__, secrets)
        may_have_run = (
            ""
            if op is not None and op.method == "GET" and op.read_only
            else " The request may still have been applied: check the resource before repeating it."
        )
        if isinstance(exc, httpx.TimeoutException):
            return APITimeoutError(
                f"{label}: the API did not answer in time ({type(exc).__name__}: {detail})"
                f"{retried}. Retry later or raise timeout.{may_have_run}",
                operation_id=op.id if op else None,
                method=built.method,
                url=url,
                attempts=attempt + 1,
            )
        return APIConnectionError(
            f"{label}: request failed: {built.method} {url}: {type(exc).__name__}: {detail}"
            f"{retried}. Check the network, proxy and firewall.{may_have_run}",
            operation_id=op.id if op else None,
            method=built.method,
            url=url,
            attempts=attempt + 1,
        )


def _timeout(value: Union[float, httpx.Timeout, None], config: ClientConfig) -> httpx.Timeout:
    if value is None:
        return config.timeout
    if isinstance(value, httpx.Timeout):
        return value
    return httpx.Timeout(float(value))


def headers_for_log(headers: Dict[str, str]) -> Dict[str, str]:
    """Only ``Accept-Language`` and ``namespace`` are ever logged."""
    return {k: v for k, v in headers.items() if k.lower() in ("accept-language", "namespace")}
