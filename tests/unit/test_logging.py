"""Logging and redaction (DESIGN.md 7.9; 9.2 "logging")."""

from __future__ import annotations

import logging
import pickle
import re
from pathlib import Path
from typing import Any, Callable, Iterator, List

import httpx
import pytest
import respx

from parspack import (
    APIConnectionError,
    AsyncParspack,
    NotFoundError,
    Parspack,
    ParspackError,
)
from parspack._async.transport import headers_for_log
from parspack._logging import REDACTED, logger, redact, redact_body, redact_deep
from tests.conftest import TOKEN

ACTIONS = "https://my.parspack.com/cserver/api/public/v1/actions"
FIREWALL_VMS = "https://my.parspack.com/cserver/api/public/v1/firewalls/1/vms"
CHARGE = "https://my.parspack.com/api/paas/public/v1/my-credit/charge"
PRODUCT_TOKEN = "tok_PRODUCT_SENTINEL_cdn_42"
API_KEY = "key_SENTINEL_paas_api_0042"


# --------------------------------------------------------------------------- logger


def test_logger_has_only_a_null_handler() -> None:
    assert logger is logging.getLogger("parspack")
    assert logger.handlers
    assert all(type(h) is logging.NullHandler for h in logger.handlers)


# --------------------------------------------------------------------------- redact


def test_redact() -> None:
    text = f"Bearer {TOKEN} and again {TOKEN}; short abc kept"
    assert redact(text, [TOKEN, "abc", "", None]) == (  # type: ignore[list-item]
        f"Bearer {REDACTED} and again {REDACTED}; short abc kept"
    )
    assert redact("nothing", []) == "nothing"


def test_redact_longest_secret_first() -> None:
    assert redact("tok_abcdef", ["tok_", "tok_abcdef"]) == REDACTED
    assert redact("abcd", ["abcd"]) == REDACTED


@pytest.mark.parametrize(
    "key",
    [
        "password",
        "Password",
        "admin_password",
        "pass",
        "passwd",
        "root_passwd",
        "passphrase",
        "secret",
        "client_secret",
        "token",
        "access_token",
        "private_key",
        "privatekey",
        "PrivateKey",
        "api_key",
        "apikey",
        "X_Api_Key",
        "dbPassword",
    ],
)
def test_redact_body_secret_keys(key: str) -> None:
    assert redact_body({key: "s3cr3t-value"}) == {key: REDACTED}


@pytest.mark.parametrize("key", ["name", "passport", "username", "password_hint_count", "keys"])
def test_redact_body_keeps_other_keys(key: str) -> None:
    assert redact_body({key: "visible"}) == {key: "visible"}


def test_redact_body_structure() -> None:
    body = {
        "users": [{"name": "a", "password": "p1"}, {"name": "b", "password": None}],
        "token": "",
        "secret": {"nested": "kept-structure", "api_key": 123},
        "tokens": ["x"],
        1: "int key",
    }
    assert redact_body(body) == {
        "users": [{"name": "a", "password": REDACTED}, {"name": "b", "password": None}],
        "token": "",
        "secret": {"nested": "kept-structure", "api_key": REDACTED},
        "tokens": ["x"],
        1: "int key",
    }
    assert body["users"][0]["password"] == "p1"  # input untouched
    assert redact_body("plain") == "plain"
    assert redact_body([{"password": "x"}]) == [{"password": REDACTED}]


def test_redact_deep() -> None:
    body = {"msg": f"bad {TOKEN}", TOKEN: [TOKEN, 5, None, {"k": f"x{TOKEN}y"}], 3: True}
    assert redact_deep(body, [TOKEN]) == {
        "msg": f"bad {REDACTED}",
        REDACTED: [REDACTED, 5, None, {"k": f"x{REDACTED}y"}],
        3: True,
    }
    assert redact_deep(body, []) is body
    assert redact_deep(body, ["abc", ""]) is body  # too short to redact
    assert redact_deep(TOKEN, [TOKEN]) == REDACTED


def test_headers_for_log() -> None:
    headers = {
        "Accept": "application/json",
        "Accept-Language": "fa",
        "Authorization": f"Bearer {TOKEN}",
        "x-api-key": API_KEY,
        "namespace": "team",
        "User-Agent": "ua",
    }
    assert headers_for_log(headers) == {"Accept-Language": "fa", "namespace": "team"}


# --------------------------------------------------------------------------- sentinel across a session


@pytest.fixture
def debug_logs(caplog: pytest.LogCaptureFixture) -> Iterator[pytest.LogCaptureFixture]:
    caplog.set_level(logging.DEBUG, logger="parspack")
    yield caplog


def messages(caplog: pytest.LogCaptureFixture) -> List[str]:
    return [r.getMessage() for r in caplog.records if r.name.startswith("parspack")]


def assert_no_secret(caplog: pytest.LogCaptureFixture, *extra: Any) -> None:
    blob = "\n".join(messages(caplog)) + caplog.text + "".join(map(str, extra))
    for secret in (TOKEN, PRODUCT_TOKEN, API_KEY, "hunter2-secret"):
        assert secret not in blob
    assert "authorization" not in blob.lower()


def mock_session(router: respx.MockRouter) -> None:
    calls = {"n": 0}

    def actions(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(503, json={"message": f"busy {TOKEN}"})
        if calls["n"] == 2:
            raise httpx.ConnectError(f"refused for {TOKEN}", request=request)
        if request.url.params.get("page") == "404":
            return httpx.Response(404, json={"id": "not_found", "message": f"no {TOKEN}"})
        return httpx.Response(200, json={"actions": [], "echo": TOKEN})

    router.get(url__startswith=ACTIONS).mock(side_effect=actions)
    router.post(url__startswith=FIREWALL_VMS).mock(return_value=httpx.Response(204))


def test_sentinel_absent_from_logs_sync(
    make_client: Callable[..., Parspack],
    respx_mock: respx.MockRouter,
    debug_logs: pytest.LogCaptureFixture,
) -> None:
    mock_session(respx_mock)
    client = make_client()
    # 1) a request that is retried after HTTP 503 and then after a connection error;
    #    the token also travels in the query string
    response = client.request("server_list_actions", name=TOKEN)
    assert response.attempts == 3
    assert TOKEN not in response.url
    # 2) a write whose body has secret-looking fields
    client.request(
        "server_add_vms_to_a_firewall",
        firewall_id=1,
        password="hunter2-secret",
        note=f"contains {TOKEN}",
    )
    # 3) an error response that echoes the token
    with pytest.raises(NotFoundError) as info:
        client.request("server_list_actions", page=404)
    # 4) a connection failure whose text contains the token
    respx_mock.get(url__startswith=ACTIONS).mock(
        side_effect=httpx.ConnectError(f"refused for {TOKEN}")
    )
    with pytest.raises(APIConnectionError) as conn:
        client.with_options(max_retries=0).request("server_list_actions")

    errors: List[ParspackError] = [info.value, conn.value]
    assert_no_secret(debug_logs, *errors, *(repr(e.__dict__) for e in errors))
    for err in errors:
        assert TOKEN.encode() not in pickle.dumps(err)

    logs = messages(debug_logs)
    assert any(
        m.startswith(f"→ server_list_actions GET {ACTIONS}?name=%5BREDACTED%5D")
        or m.startswith(f"→ server_list_actions GET {ACTIONS}?name={REDACTED}")
        for m in logs
    ), logs
    assert any(
        re.fullmatch(r"← server_list_actions HTTP 200 in \d+ ms \(\d+ bytes\)", m) for m in logs
    )
    assert "retrying server_list_actions after HTTP 503 in 0.38 s (attempt 2/4)" in logs
    assert "retrying server_list_actions after ConnectError in 0.75 s (attempt 3/4)" in logs
    body_logs = [m for m in logs if m.startswith("→ server_add_vms_to_a_firewall POST")]
    assert len(body_logs) == 1
    assert '"password": "[REDACTED]"' in body_logs[0]
    assert '"firewall_id": 1' in body_logs[0]
    assert f'"note": "contains {REDACTED}"' in body_logs[0]


async def test_sentinel_absent_from_logs_async(
    make_async_client: Callable[..., AsyncParspack],
    respx_mock: respx.MockRouter,
    debug_logs: pytest.LogCaptureFixture,
) -> None:
    mock_session(respx_mock)
    async with make_async_client() as client:
        response = await client.request("server_list_actions", name=TOKEN)
        assert response.attempts == 3
        await client.request(
            "server_add_vms_to_a_firewall", firewall_id=1, password="hunter2-secret"
        )
        with pytest.raises(NotFoundError) as info:
            await client.request("server_list_actions", page=404)
    assert_no_secret(debug_logs, info.value)
    logs = messages(debug_logs)
    assert "retrying server_list_actions after HTTP 503 in 0.38 s (attempt 2/4)" in logs
    assert any('"password": "[REDACTED]"' in m for m in logs)


def test_product_tokens_and_api_key_are_redacted(
    make_client: Callable[..., Parspack],
    respx_mock: respx.MockRouter,
    debug_logs: pytest.LogCaptureFixture,
) -> None:
    respx_mock.get(url__regex=r".*/zones/z/firewalls/access-management.*").mock(
        return_value=httpx.Response(404, json={"message": f"bad {PRODUCT_TOKEN} {API_KEY}"})
    )
    client = make_client(product_tokens={"cdn": PRODUCT_TOKEN}, paas_api_key=API_KEY)
    with pytest.raises(NotFoundError) as info:
        client.request("cdn_index_firewall_rules", zone_uuid="z", q=PRODUCT_TOKEN)
    assert_no_secret(debug_logs, info.value, info.value.body)


def test_elapsed_time_uses_the_injected_clock(
    make_client: Callable[..., Parspack],
    respx_mock: respx.MockRouter,
    debug_logs: pytest.LogCaptureFixture,
) -> None:
    respx_mock.get(url__startswith=ACTIONS).mock(return_value=httpx.Response(200, content=b"{}"))
    ticks = iter([100.0, 100.25])
    response = make_client(_now=lambda: next(ticks)).request("server_list_actions")
    assert response.elapsed == 0.25
    assert "← server_list_actions HTTP 200 in 250 ms (2 bytes)" in messages(debug_logs)


def test_nothing_is_logged_below_info_by_default(
    make_client: Callable[..., Parspack],
    respx_mock: respx.MockRouter,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="parspack")
    respx_mock.get(url__startswith=ACTIONS).mock(return_value=httpx.Response(200, json={}))
    make_client().request("server_list_actions")
    assert messages(caplog) == []


# --------------------------------------------------------------------------- deprecation


def test_deprecated_operation_warns_and_logs(
    make_client: Callable[..., Parspack],
    respx_mock: respx.MockRouter,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.WARNING, logger="parspack")
    respx_mock.post(CHARGE).mock(return_value=httpx.Response(200, json={"success": True}))
    expected = "paas_charge_the_wallet (paas.billing.charge_wallet) is deprecated by the API."
    with pytest.warns(DeprecationWarning, match=re.escape(expected)):
        make_client(allow_billing=True).request(
            "paas_charge_the_wallet", event="e", payload={"amount": 1}
        )
    assert messages(caplog) == [expected]


async def test_deprecated_operation_warns_async(
    make_async_client: Callable[..., AsyncParspack], respx_mock: respx.MockRouter
) -> None:
    respx_mock.post(CHARGE).mock(return_value=httpx.Response(200, json={"success": True}))
    async with make_async_client(allow_billing=True) as client:
        with pytest.warns(DeprecationWarning, match="deprecated by the API"):
            await client.request("paas_charge_the_wallet", event="e", payload={})


# --------------------------------------------------------------------------- repr


def test_repr_client_and_config_masked(make_client: Callable[..., Parspack]) -> None:
    client = make_client(product_tokens={"cdn": PRODUCT_TOKEN}, paas_api_key=API_KEY)
    texts = [repr(client), repr(client.config), str(client.config)]
    for text in texts:
        assert TOKEN not in text
        assert PRODUCT_TOKEN not in text
        assert API_KEY not in text
    assert "tok_…cdef" in repr(client)
    assert "tok_…cdef" in repr(client.config)
    assert "'cdn': 'tok_…n_42'" in repr(client.config)
    assert "key_…0042" in repr(client.config)


async def test_repr_async_client_masked(make_async_client: Callable[..., AsyncParspack]) -> None:
    async with make_async_client() as client:
        assert TOKEN not in repr(client)
        assert "tok_…cdef" in repr(client)


def test_repr_short_token_fully_starred(make_client: Callable[..., Parspack]) -> None:
    client = make_client(token="short_tok")
    assert "short_tok" not in repr(client)
    assert "*********" in repr(client)


def test_repr_with_unreadable_profile(
    make_client: Callable[..., Parspack], clean_env: Path
) -> None:
    (clean_env / "config.json").write_text("{not json", encoding="utf-8")
    client = make_client(token=None)
    assert "(unreadable profile)" in repr(client)
