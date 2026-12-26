"""Configuration and credentials (DESIGN.md 7.8, 9.2 "config, profiles")."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, Optional

import httpx
import pytest
import respx

from parspack import ConfigError, MissingTokenError, Parspack, __version__
from parspack._config import (
    DEFAULT_TIMEOUT,
    ClientConfig,
    build_user_agent,
    clean_token,
    env_bool,
    mask_token,
    resolve_config,
    resolve_timeout,
    validate_products,
)
from tests.conftest import TOKEN
from tests.helpers._shared import fresh_fake

OTHER = "tok_OTHER_fedcba9876543210"


def write_cli_config(directory: Path, data: Any) -> Path:
    path = directory / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def env_with_dir(directory: Path, **extra: str) -> Dict[str, str]:
    return {"PARSPACK_CONFIG_DIR": str(directory), **extra}


# ----------------------------------------------------------------------- token cleaning


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (TOKEN, TOKEN),
        (f"  {TOKEN}\n", TOKEN),
        (f"Bearer {TOKEN}", TOKEN),
        (f"bearer   {TOKEN}", TOKEN),
        (f" BEARER\t{TOKEN} ", TOKEN),
        ("Bearer  ", "Bearer"),  # stripped first, as the CLI does: nothing left to drop
        ("Bearer \t ", "Bearer"),
        ("", None),
        ("   ", None),
        (None, None),
        ("Bearertoken", "Bearertoken"),
    ],
)
def test_clean_token(raw: Optional[str], expected: Optional[str]) -> None:
    assert clean_token(raw) == expected


@pytest.mark.parametrize(
    ("token", "masked"),
    [
        (None, "None"),
        ("", "None"),
        ("abc", "***"),
        ("a" * 12, "*" * 12),
        (TOKEN, "tok_…cdef"),
    ],
)
def test_mask_token(token: Optional[str], masked: str) -> None:
    assert mask_token(token) == masked


# ----------------------------------------------------------------------- token precedence


def test_token_argument_wins(clean_env: Path) -> None:
    write_cli_config(clean_env, {"profiles": {"default": {"token": "file-token-xyz"}}})
    env = env_with_dir(clean_env, PARSPACK_API_TOKEN=OTHER)
    config = resolve_config(token=f"Bearer {TOKEN}", environ=env)
    assert config.token == TOKEN
    assert config.token_source == "argument"


def test_env_token_beats_file(clean_env: Path) -> None:
    write_cli_config(clean_env, {"profiles": {"default": {"token": "file-token-xyz"}}})
    config = resolve_config(environ=env_with_dir(clean_env, PARSPACK_API_TOKEN=f"bearer {OTHER}"))
    assert config.token == OTHER
    assert config.token_source == "env PARSPACK_API_TOKEN"


def test_file_token_used_last(clean_env: Path) -> None:
    write_cli_config(clean_env, {"profiles": {"default": {"token": f"Bearer {TOKEN}"}}})
    config = resolve_config(environ=env_with_dir(clean_env, PARSPACK_API_TOKEN="  "))
    assert config.token == TOKEN
    assert config.token_source == 'profile "default"'


def test_trust_env_false_skips_env_and_file(clean_env: Path) -> None:
    write_cli_config(clean_env, {"profiles": {"default": {"token": "file-token-xyz"}}})
    config = resolve_config(
        environ=env_with_dir(clean_env, PARSPACK_API_TOKEN=OTHER), trust_env=False
    )
    assert config.token is None
    assert config.token_source is None
    with pytest.raises(MissingTokenError) as info:
        config.credentials("server", None)
    assert "PARSPACK_API_TOKEN" not in str(info.value).split("Tried:")[1]


def test_missing_token_is_lazy(respx_mock: respx.MockRouter) -> None:
    client = Parspack(trust_env=False)
    api = fresh_fake(respx_mock)
    with pytest.raises(MissingTokenError) as info:
        client.server.vms.list()
    message = str(info.value)
    assert "No credentials for the server API" in message
    assert "PARSPACK_API_TOKEN" in message and "parspack login" in message
    assert api.router.calls.call_count == 0


def test_missing_token_lists_sources_tried(clean_env: Path) -> None:
    config = resolve_config(environ=env_with_dir(clean_env))
    with pytest.raises(MissingTokenError) as info:
        config.credentials("cdn", None)
    message = str(info.value)
    assert "product_tokens['cdn']" in message
    assert "token argument" in message
    assert "PARSPACK_API_TOKEN" in message
    assert str(clean_env / "config.json") in message


# ----------------------------------------------------------------------- per-product credentials


def test_product_tokens_and_env() -> None:
    env = {"PARSPACK_CDN_TOKEN": "Bearer cdn-env-token", "PARSPACK_SSL_TOKEN": "ssl-env-token"}
    config = resolve_config(
        token=TOKEN,
        product_tokens={"cdn": "cdn-arg-token", "ssl": "  "},
        environ=env,
    )
    assert config.product_tokens == {"cdn": "cdn-arg-token"}
    assert config.credentials("cdn", None) == {"Authorization": "Bearer cdn-arg-token"}
    assert config.credentials("server", None) == {"Authorization": f"Bearer {TOKEN}"}
    env_only = resolve_config(token=TOKEN, environ=env)
    assert env_only.credentials("cdn", None) == {"Authorization": "Bearer cdn-env-token"}
    assert env_only.credentials("ssl", None) == {"Authorization": "Bearer ssl-env-token"}


def test_unknown_product_token() -> None:
    with pytest.raises(ConfigError):
        resolve_config(product_tokens={"nope": "x"}, environ={})


def test_paas_credential_order() -> None:
    both = resolve_config(
        token=TOKEN,
        product_tokens={"paas": "paas-token-123"},
        paas_api_key="key-arg",
        environ={},
    )
    assert both.credentials("paas", "x-api-key") == {"Authorization": "Bearer paas-token-123"}
    key = resolve_config(token=TOKEN, paas_api_key=" key-arg ", environ={})
    assert key.credentials("paas", "x-api-key") == {"x-api-key": "key-arg"}
    # The API key is only used for operations that accept it.
    assert key.credentials("paas", None) == {"Authorization": f"Bearer {TOKEN}"}
    env_key = resolve_config(environ={"PARSPACK_PAAS_API_KEY": "key-env"})
    assert env_key.credentials("paas", "x-api-key") == {"x-api-key": "key-env"}
    arg_wins = resolve_config(paas_api_key="key-arg", environ={"PARSPACK_PAAS_API_KEY": "key-env"})
    assert arg_wins.paas_api_key == "key-arg"
    assert resolve_config(token=TOKEN, environ={}).credentials("paas", "x-api-key") == {
        "Authorization": f"Bearer {TOKEN}"
    }


@pytest.mark.parametrize("bad", ["abc\ndef-token", "tok​enized-value"])
def test_header_unsafe_tokens(bad: str) -> None:
    config = resolve_config(token=bad, product_tokens={"cdn": bad}, paas_api_key=bad, environ={})
    for product, header in (("server", None), ("cdn", None)):
        with pytest.raises(ConfigError, match="cannot be sent in an HTTP header"):
            config.credentials(product, header)
    no_cdn = resolve_config(paas_api_key=bad, environ={})
    with pytest.raises(ConfigError):
        no_cdn.credentials("paas", "x-api-key")


def test_known_secrets() -> None:
    config = resolve_config(
        token=TOKEN, product_tokens={"cdn": "cdn-token-abc"}, paas_api_key="key-1", environ={}
    )
    assert set(config.known_secrets()) == {TOKEN, "cdn-token-abc", "key-1"}
    unresolved = resolve_config(environ={})
    assert unresolved.known_secrets() == []


# ----------------------------------------------------------------------- repr


def test_config_repr_masks_everything() -> None:
    config = resolve_config(
        token=TOKEN,
        product_tokens={"cdn": "cdn-token-abcdef123"},
        paas_api_key="paas-key-abcdef123",
        deny_operations=["a.*"],
        products=["cdn"],
        environ={},
    )
    text = repr(config)
    assert TOKEN not in text and "cdn-token-abcdef123" not in text
    assert "paas-key-abcdef123" not in text
    assert "tok_…cdef" in text
    assert "deny_operations=['a.*']" in text and "products=['cdn']" in text
    assert "product_tokens={'cdn': 'cdn-…f123'}" in text
    assert "paas_api_key=paas…f123" in text
    assert "(not resolved)" in repr(resolve_config(environ={}))
    bare = ClientConfig()
    assert bare.token is None
    assert repr(bare).startswith("ClientConfig(token=None")


# ----------------------------------------------------------------------- other settings


def test_defaults() -> None:
    config = resolve_config(environ={})
    assert config.read_only is False
    assert config.allow_destructive is False
    assert config.allow_billing is False
    assert config.timeout == DEFAULT_TIMEOUT
    assert config.max_retries == 3
    assert config.lang == "en"
    assert config.paas_namespace is None
    assert config.base_urls == {}
    assert config.base_url("server", "https://my.parspack.com/cserver/") == (
        "https://my.parspack.com/cserver"
    )


def test_base_urls() -> None:
    env = {
        "PARSPACK_BASE_URL_SERVER": " http://localhost:8080/cserver/ ",
        "PARSPACK_BASE_URL_CDN": "https://env.example/cdn",
    }
    config = resolve_config(base_urls={"cdn": "HTTPS://arg.example/cdn/"}, environ=env)
    assert config.base_urls == {
        "server": "http://localhost:8080/cserver",
        "cdn": "HTTPS://arg.example/cdn",
    }
    assert config.base_url("server", "https://x") == "http://localhost:8080/cserver"
    assert config.base_url("ssl", "https://ssl.example/") == "https://ssl.example"


@pytest.mark.parametrize(
    ("kwargs", "env"),
    [
        ({"base_urls": {"cdn": "ftp://x"}}, {}),
        ({"base_urls": {"cdn": "example.com"}}, {}),
        ({"base_urls": {"nope": "https://x"}}, {}),
        ({}, {"PARSPACK_BASE_URL_SSL": "file:///etc"}),
    ],
)
def test_base_urls_invalid(kwargs: Dict[str, Any], env: Dict[str, str]) -> None:
    with pytest.raises(ConfigError):
        resolve_config(environ=env, **kwargs)


def test_timeout_resolution() -> None:
    assert resolve_config(environ={"PARSPACK_TIMEOUT_MS": "1500"}).timeout == httpx.Timeout(1.5)
    assert resolve_config(timeout=2, environ={"PARSPACK_TIMEOUT_MS": "1500"}).timeout == (
        httpx.Timeout(2.0)
    )
    custom = httpx.Timeout(5.0, connect=1.0)
    assert resolve_config(timeout=custom, environ={}).timeout is custom
    assert resolve_timeout(None) == DEFAULT_TIMEOUT
    assert resolve_config(environ={"PARSPACK_TIMEOUT_MS": " "}).timeout == DEFAULT_TIMEOUT


@pytest.mark.parametrize("value", ["0", "-5", "abc", "1.5"])
def test_timeout_env_invalid(value: str) -> None:
    with pytest.raises(ConfigError, match="PARSPACK_TIMEOUT_MS"):
        resolve_config(environ={"PARSPACK_TIMEOUT_MS": value})


def test_max_retries_resolution() -> None:
    assert resolve_config(environ={"PARSPACK_MAX_RETRIES": "0"}).max_retries == 0
    assert resolve_config(environ={"PARSPACK_MAX_RETRIES": "7"}).max_retries == 7
    assert resolve_config(max_retries=1, environ={"PARSPACK_MAX_RETRIES": "7"}).max_retries == 1
    with pytest.raises(ConfigError, match="PARSPACK_MAX_RETRIES"):
        resolve_config(environ={"PARSPACK_MAX_RETRIES": "x"})
    with pytest.raises(ConfigError, match="max_retries"):
        resolve_config(max_retries=-1, environ={})


@pytest.mark.parametrize(("base", "cap"), [(-0.1, 1.0), (0.5, -1.0)])
def test_retry_delays_invalid(base: float, cap: float) -> None:
    with pytest.raises(ConfigError):
        resolve_config(retry_base_delay=base, retry_max_delay=cap, environ={})


def test_lang_and_namespace() -> None:
    env = {"PARSPACK_LANG": "fa", "PARSPACK_PAAS_NAMESPACE": " ns-env "}
    config = resolve_config(environ=env)
    assert config.lang == "fa"
    assert config.paas_namespace == "ns-env"
    config = resolve_config(lang=" de ", paas_namespace="ns-arg", environ=env)
    assert config.lang == "de"
    assert config.paas_namespace == "ns-arg"
    assert resolve_config(lang="  ", environ={}).lang == "en"


def test_trust_env_false_ignores_other_env() -> None:
    env = {
        "PARSPACK_LANG": "fa",
        "PARSPACK_TIMEOUT_MS": "1",
        "PARSPACK_MAX_RETRIES": "9",
        "PARSPACK_BASE_URL_CDN": "https://x.example",
        "PARSPACK_CDN_TOKEN": "cdn-token",
        "PARSPACK_PAAS_API_KEY": "k",
    }
    config = resolve_config(environ=env, trust_env=False)
    assert config.lang == "en"
    assert config.max_retries == 3
    assert config.timeout == DEFAULT_TIMEOUT
    assert config.base_urls == {} and config.product_tokens == {}
    assert config.paas_api_key is None


def test_user_agent() -> None:
    default = build_user_agent(None)
    assert default.startswith(f"parspack-python/{__version__} python/")
    assert f"httpx/{httpx.__version__}" in default
    assert build_user_agent(" my-app/1.0 ") == f"my-app/1.0 {default}"
    assert build_user_agent("  ") == default
    assert resolve_config(user_agent="app", environ={}).user_agent == f"app {default}"


@pytest.mark.parametrize(
    ("value", "expected"),
    [("TRUE", True), ("on", True), ("Off", False), ("", False), (" 0 ", False)],
)
def test_env_bool(value: str, expected: bool) -> None:
    assert env_bool({"X": value}, "X") is expected
    assert env_bool({}, "X") is None


def test_validate_products_message() -> None:
    with pytest.raises(ConfigError, match="unknown product"):
        validate_products(["a", "b"], "products")
    assert validate_products(["paas", "server"], "products") == ("server", "paas")


def test_evolve_shares_token_resolver() -> None:
    config = resolve_config(token=TOKEN, environ={})
    copy = config.evolve(read_only=True)
    assert copy.read_only is True and config.read_only is False
    assert copy._shared is config._shared
    assert copy.token == TOKEN


def test_os_environ_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PARSPACK_API_TOKEN", OTHER)
    monkeypatch.setenv("PARSPACK_LANG", "fa")
    config = resolve_config()
    assert config.lang == "fa"
    assert config.token == OTHER


def test_client_uses_injected_environ(make_client: Callable[..., Parspack]) -> None:
    client = make_client(token=None, _environ={"PARSPACK_API_TOKEN": OTHER, "PARSPACK_LANG": "fa"})
    assert client.config.token == OTHER
    assert client.config.lang == "fa"
