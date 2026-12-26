"""Every catalog operation through the async client: same cases as the sync suite."""

from __future__ import annotations

import warnings
from typing import Any, Callable, Dict

import pytest
import respx

from parspack import AsyncParspack, SafetyError
from tests.fake_api import CASES

from ._common import assert_request, assert_returns, method_of, query_pairs, route_for, without_page


@pytest.fixture(params=CASES, ids=[c["id"] for c in CASES])
def case(request: pytest.FixtureRequest) -> Dict[str, Any]:
    return dict(request.param)


async def test_operation(
    case: Dict[str, Any],
    respx_mock: respx.MockRouter,
    make_async_client: Callable[..., AsyncParspack],
) -> None:
    async with make_async_client(
        allow_destructive=True, allow_billing=True, strict_models=True
    ) as client:
        route = route_for(respx_mock, case)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            result = await method_of(client, case)(**case["args"])
        assert route.call_count == 1
        request = route.calls.last.request
        assert_request(request, case)
        assert_returns(result, case)

        if case["iter"]:
            paginator = method_of(client, case, "_iter")(**case["args"])
            items = await paginator.to_list(limit=500)
            assert isinstance(items, list)
            first = route.calls[1].request
            assert first.method == request.method
            assert str(first.url).split("?")[0] == str(request.url).split("?")[0]
            assert without_page(query_pairs(first), case) == without_page(
                query_pairs(request), case
            )


async def test_operation_safety_default_client(
    case: Dict[str, Any],
    respx_mock: respx.MockRouter,
    make_async_client: Callable[..., AsyncParspack],
) -> None:
    async with make_async_client() as client:
        route = route_for(respx_mock, case)
        risky = case["risk"]["destructive"] or case["risk"]["billable"]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            if risky:
                with pytest.raises(SafetyError) as info:
                    await method_of(client, case)(**case["args"])
                assert info.value.operation_id == case["id"]
                assert route.call_count == 0
            else:
                await method_of(client, case)(**case["args"])
                assert route.call_count == 1
