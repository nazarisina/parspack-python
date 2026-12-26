"""The parspack-cli config file and profiles (DESIGN.md 7.8)."""

from __future__ import annotations

import json
from pathlib import Path, PurePath
from typing import Any, Callable, Dict, Optional

import pytest
import respx

from parspack import ConfigError, MissingTokenError, Parspack
from parspack._config import config_file_path, resolve_config
from tests.conftest import TOKEN
from tests.helpers._shared import fresh_fake

WORK = "tok_WORK_aaaaaaaaaaaaaaaa"
HOME_TOKEN = "tok_HOME_bbbbbbbbbbbbbbbb"


def write(directory: Path, data: Any) -> Path:
    path = directory / "config.json"
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


def env(directory: Path, **extra: str) -> Dict[str, str]:
    return {"PARSPACK_CONFIG_DIR": str(directory), **extra}


PROFILES = {
    "active": "work",
    "profiles": {
        "work": {"token": WORK, "products": ["server"], "saved_at": "2025-01-01"},
        "home": {"token": f"Bearer {HOME_TOKEN}"},
        "default": {"token": TOKEN},
        "broken": {"token": 123},
        "nodict": "just-a-string",
    },
}


# ----------------------------------------------------------------------- path


FAKE_HOME = Path("/fakehome/user")


@pytest.mark.parametrize(
    ("platform", "environ", "expected"),
    [
        ("win32", {"APPDATA": r"C:\Users\u\AppData\Roaming"}, r"C:\Users\u\AppData\Roaming"),
        ("win32", {}, str(FAKE_HOME / "AppData" / "Roaming")),
        ("win32", {"APPDATA": "  "}, str(FAKE_HOME / "AppData" / "Roaming")),
        ("linux", {}, str(FAKE_HOME / ".config")),
        ("linux", {"XDG_CONFIG_HOME": "/xdg"}, "/xdg"),
        ("linux", {"XDG_CONFIG_HOME": " "}, str(FAKE_HOME / ".config")),
        ("darwin", {}, str(FAKE_HOME / ".config")),
        ("darwin", {"XDG_CONFIG_HOME": "/xdg"}, "/xdg"),
        ("darwin", {"APPDATA": "/ignored"}, str(FAKE_HOME / ".config")),
    ],
)
def test_config_path_per_platform(platform: str, environ: Dict[str, str], expected: str) -> None:
    path = config_file_path(environ, platform=platform, home=FAKE_HOME)
    assert path == Path(expected) / "parspack" / "config.json"


@pytest.mark.parametrize("platform", ["win32", "linux", "darwin"])
def test_config_dir_override_wins(platform: str) -> None:
    environ = {"PARSPACK_CONFIG_DIR": "/custom", "APPDATA": "/a", "XDG_CONFIG_HOME": "/x"}
    assert config_file_path(environ, platform=platform, home=FAKE_HOME) == Path(
        "/custom/config.json"
    )
    blank = {"PARSPACK_CONFIG_DIR": "   ", "XDG_CONFIG_HOME": "/x"}
    assert config_file_path(blank, platform="linux", home=FAKE_HOME) == Path(
        "/x/parspack/config.json"
    )


def test_config_path_defaults_to_host(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    path = config_file_path({})
    assert path.name == "config.json"
    assert PurePath(path).parent.name == "parspack"
    assert str(path).startswith(str(tmp_path))


# ----------------------------------------------------------------------- profile choice


def test_active_profile_used(clean_env: Path) -> None:
    write(clean_env, PROFILES)
    config = resolve_config(environ=env(clean_env))
    assert config.token == WORK
    assert config.token_source == 'profile "work"'


def test_env_profile_beats_active(clean_env: Path) -> None:
    write(clean_env, PROFILES)
    config = resolve_config(environ=env(clean_env, PARSPACK_PROFILE=" home "))
    assert config.token == HOME_TOKEN  # "Bearer " dropped


def test_profile_argument_beats_env(clean_env: Path) -> None:
    write(clean_env, PROFILES)
    config = resolve_config(profile="default", environ=env(clean_env, PARSPACK_PROFILE="home"))
    assert config.token == TOKEN
    assert config.profile == "default"


def test_blank_profile_argument_is_ignored(clean_env: Path) -> None:
    write(clean_env, PROFILES)
    assert resolve_config(profile="  ", environ=env(clean_env)).token == WORK


def test_default_profile_without_active(clean_env: Path) -> None:
    write(clean_env, {"active": 5, "profiles": {"default": {"token": TOKEN}}})
    assert resolve_config(environ=env(clean_env)).token == TOKEN


def test_no_usable_profile_gives_no_token(clean_env: Path) -> None:
    write(clean_env, {"profiles": {"other": {"token": TOKEN}}})
    config = resolve_config(environ=env(clean_env))
    assert config.token is None
    with pytest.raises(MissingTokenError):
        config.credentials("server", None)


@pytest.mark.parametrize("name", ["broken", "nodict"])
def test_entries_without_string_token_are_ignored(clean_env: Path, name: str) -> None:
    write(clean_env, PROFILES)
    with pytest.raises(ConfigError) as info:
        resolve_config(profile=name, environ=env(clean_env)).token  # noqa: B018
    assert "Available profiles: default, home, work" in str(info.value)


def test_active_profile_without_token(clean_env: Path) -> None:
    write(clean_env, {"active": "x", "profiles": {"x": {"token": "  "}}})
    assert resolve_config(environ=env(clean_env)).token is None


@pytest.mark.parametrize("data", [[], "null", {"profiles": []}, {"profiles": "x"}])
def test_odd_shapes_are_tolerated(clean_env: Path, data: Any) -> None:
    write(clean_env, data)
    assert resolve_config(environ=env(clean_env)).token is None


# ----------------------------------------------------------------------- errors


def test_missing_file_is_not_an_error(clean_env: Path) -> None:
    config = resolve_config(environ=env(clean_env / "nope"))
    assert config.token is None


def test_missing_file_with_env_profile(clean_env: Path) -> None:
    config = resolve_config(environ=env(clean_env / "nope", PARSPACK_PROFILE="work"))
    assert config.token is None


def test_missing_file_with_named_profile(clean_env: Path) -> None:
    config = resolve_config(profile="work", environ=env(clean_env / "nope"))
    with pytest.raises(ConfigError, match='Profile "work" not found'):
        config.token  # noqa: B018


def test_invalid_json(clean_env: Path) -> None:
    path = write(clean_env, '{"profiles": {"default": {"token": "' + TOKEN + '"')
    config = resolve_config(environ=env(clean_env))
    with pytest.raises(ConfigError) as info:
        config.token  # noqa: B018
    message = str(info.value)
    assert str(path) in message
    assert "not valid JSON" in message
    assert TOKEN not in message


def test_unknown_profile_lists_names(clean_env: Path) -> None:
    write(clean_env, PROFILES)
    with pytest.raises(ConfigError) as info:
        resolve_config(environ=env(clean_env, PARSPACK_PROFILE="nope")).token  # noqa: B018
    message = str(info.value)
    assert 'Profile "nope" not found' in message
    assert "default, home, work" in message
    assert WORK not in message


def test_unknown_profile_empty_file(clean_env: Path) -> None:
    write(clean_env, {})
    with pytest.raises(ConfigError, match=r"\(none\)"):
        resolve_config(profile="x", environ=env(clean_env)).token  # noqa: B018


def test_unreadable_file(clean_env: Path) -> None:
    (clean_env / "config.json").mkdir()  # a directory cannot be read as a file
    with pytest.raises(ConfigError, match="Cannot read the parspack-cli config file"):
        resolve_config(environ=env(clean_env)).token  # noqa: B018


# ----------------------------------------------------------------------- laziness


def test_file_not_read_when_token_given(clean_env: Path) -> None:
    write(clean_env, "this would raise ConfigError if it were read")
    assert resolve_config(token=TOKEN, environ=env(clean_env)).token == TOKEN
    from_env = resolve_config(environ=env(clean_env, PARSPACK_API_TOKEN=TOKEN))
    assert from_env.token == TOKEN


def test_trust_env_false_never_reads_file(clean_env: Path) -> None:
    write(clean_env, "not json")
    config = resolve_config(profile="work", environ=env(clean_env), trust_env=False)
    assert config.token is None


def test_file_read_lazily_and_once(clean_env: Path) -> None:
    path = write(clean_env, "not json")
    config = resolve_config(environ=env(clean_env))  # construction does not read it
    write(clean_env, PROFILES)
    assert config.token == WORK
    path.write_text("not json any more", encoding="utf-8")
    assert config.token == WORK  # resolved once
    assert config.known_secrets() == [WORK]


def test_client_construction_does_not_read_file(
    clean_env: Path, respx_mock: respx.MockRouter, make_client: Callable[..., Parspack]
) -> None:
    write(clean_env, "not json")
    client = make_client(token=None)
    assert "(unreadable profile)" in repr(client)
    api = fresh_fake(respx_mock)
    with pytest.raises(ConfigError):
        client.server.vms.list()
    assert api.router.calls.call_count == 0


def test_client_uses_profile(
    clean_env: Path, respx_mock: respx.MockRouter, make_client: Callable[..., Parspack]
) -> None:
    write(clean_env, PROFILES)
    api = fresh_fake(respx_mock)
    client = make_client(token=None, profile="home")
    client.server.vms.list()
    assert api.calls("server_list_all_vms")[0].headers["authorization"] == f"Bearer {HOME_TOKEN}"
    text = repr(client)
    assert HOME_TOKEN not in text
    assert 'source=profile "home"' in text


def _never(*_: Any, **__: Any) -> Optional[str]:  # pragma: no cover - must not be called
    raise AssertionError("config file read")


def test_file_not_opened_with_token(monkeypatch: pytest.MonkeyPatch, clean_env: Path) -> None:
    import parspack._config as config_module

    monkeypatch.setattr(config_module, "_read_cli_config", _never)
    assert resolve_config(token=TOKEN, environ=env(clean_env)).token == TOKEN
    assert resolve_config(environ=env(clean_env, PARSPACK_API_TOKEN=TOKEN)).token == TOKEN
