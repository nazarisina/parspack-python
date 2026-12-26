"""Client configuration: options, environment, CLI profiles and credentials (DESIGN.md 7.7, 7.8)."""

from __future__ import annotations

import json
import os
import re
import sys
import threading
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple, Union

import httpx

from ._errors import ConfigError, MissingTokenError
from ._types import PRODUCTS
from ._version import __version__

__all__ = [
    "ClientConfig",
    "TokenSource",
    "clean_token",
    "config_file_path",
    "mask_token",
    "resolve_config",
]

DEFAULT_TIMEOUT = httpx.Timeout(30.0, connect=10.0)
DEFAULT_MAX_RETRIES = 3
TRUE = ("true", "1", "yes", "on")
FALSE = ("false", "0", "no", "off", "")
DENY_PATTERN = re.compile(r"^[a-z0-9_.*?]+$")
HEADER_SAFE = re.compile(r"^[\t\x20-\x7e\x80-\xff]*$")


def clean_token(value: Optional[str]) -> Optional[str]:
    """Strip whitespace and a leading ``Bearer `` (case-insensitive), as the CLI does."""
    if value is None:
        return None
    token = re.sub(r"^Bearer\s+", "", value.strip(), flags=re.IGNORECASE).strip()
    return token or None


def mask_token(token: Optional[str]) -> str:
    """``abcd…wxyz`` (at most 4 + 4 characters shown); short tokens are fully starred."""
    if not token:
        return "None"
    if len(token) <= 12:
        return "*" * len(token)
    return f"{token[:4]}…{token[-4:]}"


def env_bool(environ: Mapping[str, str], name: str) -> Optional[bool]:
    """A boolean environment variable, ``None`` when unset."""
    if name not in environ:
        return None
    value = environ[name].strip().lower()
    if value in TRUE:
        return True
    if value in FALSE:
        return False
    raise ConfigError(f'{name} must be "true" or "false", got "{environ[name]}"')


def config_file_path(
    environ: Mapping[str, str],
    *,
    platform: Optional[str] = None,
    home: Optional[Path] = None,
) -> Path:
    """Path of the ``parspack-cli`` config file (DESIGN.md section 7.8)."""
    override = environ.get("PARSPACK_CONFIG_DIR", "").strip()
    if override:
        return Path(override) / "config.json"
    platform = platform or sys.platform
    home = home if home is not None else Path.home()
    if platform.startswith("win"):
        appdata = environ.get("APPDATA", "").strip()
        base = Path(appdata) if appdata else home / "AppData" / "Roaming"
        return base / "parspack" / "config.json"
    xdg = environ.get("XDG_CONFIG_HOME", "").strip()
    return (Path(xdg) if xdg else home / ".config") / "parspack" / "config.json"


@dataclass(frozen=True)
class TokenSource:
    """Where the shared token came from (for ``repr`` and error messages)."""

    token: Optional[str]
    source: Optional[str]


class _SharedToken:
    """The shared token, resolved once and lazily (the CLI file is read only when needed)."""

    def __init__(
        self,
        token: Optional[str],
        environ: Mapping[str, str],
        trust_env: bool,
        profile: Optional[str],
    ) -> None:
        self._lock = threading.Lock()
        self._resolved: Optional[TokenSource] = None
        self._token = clean_token(token)
        self._environ = environ
        self._trust_env = trust_env
        self._profile = profile.strip() if profile and profile.strip() else None
        self.tried: list[str] = ["token argument"]
        if self._token is not None:
            self._resolved = TokenSource(self._token, "argument")

    def peek(self) -> Optional[TokenSource]:
        """The resolved token if it is already known, without reading any file."""
        return self._resolved

    def get(self) -> TokenSource:
        if self._resolved is not None:
            return self._resolved
        with self._lock:
            if self._resolved is None:
                self._resolved = self._resolve()
            return self._resolved

    def _resolve(self) -> TokenSource:
        if not self._trust_env:
            return TokenSource(None, None)
        self.tried.append("PARSPACK_API_TOKEN")
        env_token = clean_token(self._environ.get("PARSPACK_API_TOKEN"))
        if env_token:
            return TokenSource(env_token, "env PARSPACK_API_TOKEN")
        path = config_file_path(self._environ)
        self.tried.append(f"CLI config {path}")
        explicit = self._profile or self._environ.get("PARSPACK_PROFILE", "").strip() or None
        stored = _read_cli_config(path)
        if stored is None:
            if explicit is not None and self._profile is not None:
                raise ConfigError(f'Profile "{explicit}" not found: {path} does not exist.')
            return TokenSource(None, None)
        active = stored.get("active") if isinstance(stored.get("active"), str) else None
        name = explicit or active or "default"
        profiles = stored.get("profiles", {})
        if explicit is not None and name not in profiles:
            names = ", ".join(sorted(profiles)) or "(none)"
            raise ConfigError(f'Profile "{name}" not found in {path}. Available profiles: {names}.')
        token = clean_token(profiles.get(name))
        if token:
            return TokenSource(token, f'profile "{name}"')
        return TokenSource(None, None)


def _read_cli_config(path: Path) -> Optional[Dict[str, Any]]:
    """``{"active": str?, "profiles": {name: token}}``, or ``None`` when the file is missing."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise ConfigError(
            f"Cannot read the parspack-cli config file {path}: {exc.strerror}"
        ) from None
    try:
        data = json.loads(text)
    except ValueError:
        raise ConfigError(
            f"The parspack-cli config file {path} is not valid JSON. Fix or delete it, "
            "then run `parspack login` again."
        ) from None
    if not isinstance(data, dict):
        data = {}
    profiles: Dict[str, str] = {}
    raw_profiles = data.get("profiles")
    if isinstance(raw_profiles, dict):
        for name, value in raw_profiles.items():
            if isinstance(value, dict) and isinstance(value.get("token"), str):
                profiles[str(name)] = value["token"]
    out: Dict[str, Any] = {"profiles": profiles}
    if isinstance(data.get("active"), str):
        out["active"] = data["active"]
    return out


@dataclass(frozen=True)
class ClientConfig:
    """The resolved, immutable configuration of a client. Tokens are masked in ``repr``."""

    read_only: bool = False
    allow_destructive: bool = False
    allow_billing: bool = False
    deny_operations: Tuple[str, ...] = ()
    products: Tuple[str, ...] = PRODUCTS
    base_urls: Mapping[str, str] = field(default_factory=dict)
    product_tokens: Mapping[str, str] = field(default_factory=dict, repr=False)
    paas_api_key: Optional[str] = field(default=None, repr=False)
    paas_namespace: Optional[str] = None
    timeout: httpx.Timeout = field(default_factory=lambda: DEFAULT_TIMEOUT)
    max_retries: int = DEFAULT_MAX_RETRIES
    retry_base_delay: float = 0.5
    retry_max_delay: float = 30.0
    lang: str = "en"
    user_agent: str = ""
    strict_models: bool = False
    trust_env: bool = True
    profile: Optional[str] = None
    _shared: _SharedToken = field(
        default_factory=lambda: _SharedToken(None, {}, False, None), repr=False, compare=False
    )

    # ------------------------------------------------------------------ credentials

    @property
    def token(self) -> Optional[str]:
        """The shared token (resolving it reads the CLI config file when needed)."""
        return self._shared.get().token

    @property
    def token_source(self) -> Optional[str]:
        return self._shared.get().source

    def known_secrets(self) -> list[str]:
        """Every credential this client holds (for redaction)."""
        out = [t for t in self.product_tokens.values() if t]
        if self.paas_api_key:
            out.append(self.paas_api_key)
        peek = self._shared.peek()
        if peek is not None and peek.token:
            out.append(peek.token)
        return out

    def credentials(self, product: str, api_key_header: Optional[str]) -> Dict[str, str]:
        """Auth headers for an operation of ``product`` (core's ``authHeaders`` order)."""
        token = self.product_tokens.get(product)
        if token:
            return {"Authorization": f"Bearer {_header_value(token, f'{product} token')}"}
        if api_key_header and self.paas_api_key:
            return {api_key_header: _header_value(self.paas_api_key, "paas_api_key")}
        shared = self._shared.get()
        if shared.token:
            return {"Authorization": f"Bearer {_header_value(shared.token, 'token')}"}
        tried = ", ".join([f"product_tokens[{product!r}]", *self._shared.tried])
        raise MissingTokenError(
            f"No credentials for the {product} API. Pass token=…, set PARSPACK_API_TOKEN, or "
            f"run `parspack login`. (Tried: {tried}.)"
        )

    def base_url(self, product: str, server: str) -> str:
        return (self.base_urls.get(product) or server).rstrip("/")

    def __repr__(self) -> str:
        peek = self._shared.peek()
        token = mask_token(peek.token) if peek is not None else "(not resolved)"
        parts = [
            f"token={token}",
            f"read_only={self.read_only}",
            f"allow_destructive={self.allow_destructive}",
            f"allow_billing={self.allow_billing}",
        ]
        if self.deny_operations:
            parts.append(f"deny_operations={list(self.deny_operations)}")
        if self.products != PRODUCTS:
            parts.append(f"products={list(self.products)}")
        if self.product_tokens:
            masked = {k: mask_token(v) for k, v in self.product_tokens.items()}
            parts.append(f"product_tokens={masked}")
        if self.paas_api_key:
            parts.append(f"paas_api_key={mask_token(self.paas_api_key)}")
        return f"ClientConfig({', '.join(parts)})"

    def evolve(self, **changes: Any) -> ClientConfig:
        """A copy with some settings changed (shares the token resolver)."""
        return replace(self, **changes)


def _header_value(value: str, what: str) -> str:
    if not HEADER_SAFE.match(value):
        raise ConfigError(
            f"The {what} contains characters that cannot be sent in an HTTP header (a line break "
            "or an invisible / non-Latin character, often from copy-paste). Copy it again."
        )
    return value


def validate_deny(patterns: Sequence[str]) -> Tuple[str, ...]:
    out: list[str] = []
    for raw in patterns:
        p = str(raw).strip().lower()
        if not p:
            continue
        if not DENY_PATTERN.match(p):
            raise ConfigError(
                f'Invalid deny pattern "{raw}". Use operation ids, SDK paths or globs such as '
                "domain_register_* or server.vms.* (letters, digits, _, ., * and ?)."
            )
        if p not in out:
            out.append(p)
    return tuple(out)


def validate_products(products: Sequence[str], source: str) -> Tuple[str, ...]:
    wanted = [str(p).strip().lower() for p in products if str(p).strip()]
    unknown = [p for p in wanted if p not in PRODUCTS]
    if unknown:
        raise ConfigError(
            f"{source} has unknown product(s): {', '.join(unknown)}. Valid: {', '.join(PRODUCTS)}"
        )
    return tuple(p for p in PRODUCTS if p in wanted)


def _url(value: str, what: str) -> str:
    v = value.strip()
    if not re.match(r"^https?://", v, re.IGNORECASE):
        raise ConfigError(f"{what} must be an http(s) URL, got {value!r}")
    return v.rstrip("/")


def _positive_int(environ: Mapping[str, str], name: str) -> Optional[int]:
    raw = environ.get(name, "").strip()
    if not raw:
        return None
    try:
        value = int(raw)
    except ValueError:
        value = -1
    if value < 0:
        raise ConfigError(f"{name} must be a non-negative integer, got {raw!r}")
    return value


def build_user_agent(prefix: Optional[str]) -> str:
    py = f"{sys.version_info[0]}.{sys.version_info[1]}"
    ua = f"parspack-python/{__version__} python/{py} httpx/{httpx.__version__}"
    return f"{prefix.strip()} {ua}" if prefix and prefix.strip() else ua


def resolve_timeout(value: Union[float, httpx.Timeout, None]) -> httpx.Timeout:
    if value is None:
        return DEFAULT_TIMEOUT
    if isinstance(value, httpx.Timeout):
        return value
    return httpx.Timeout(float(value))


def resolve_config(
    *,
    token: Optional[str] = None,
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
    strict_models: bool = False,
    trust_env: bool = True,
    environ: Optional[Mapping[str, str]] = None,
) -> ClientConfig:
    """Resolve client options against the environment (DESIGN.md sections 7.7 and 7.8)."""
    env: Mapping[str, str] = (dict(os.environ) if environ is None else environ) if trust_env else {}

    # Safety: the environment may tighten freely and loosen only when the code did not decide.
    ro = bool(read_only) or bool(env_bool(env, "PARSPACK_READ_ONLY"))
    destructive = (
        allow_destructive
        if allow_destructive is not None
        else bool(env_bool(env, "PARSPACK_ALLOW_DESTRUCTIVE"))
    )
    billing = (
        allow_billing
        if allow_billing is not None
        else bool(env_bool(env, "PARSPACK_ALLOW_BILLING"))
    )
    deny = list(validate_deny(list(deny_operations or [])))
    env_deny = env.get("PARSPACK_DENY_OPERATIONS", "")
    for p in validate_deny(env_deny.split(",")):
        if p not in deny:
            deny.append(p)
    enabled = PRODUCTS
    if products is not None:
        if isinstance(products, str):
            raise ConfigError("products must be a list of product ids, not a string")
        enabled = validate_products(products, "products")
    env_products = env.get("PARSPACK_PRODUCTS", "").strip()
    if env_products:
        from_env = validate_products(env_products.split(","), "PARSPACK_PRODUCTS")
        enabled = tuple(p for p in enabled if p in from_env)

    # Base URLs.
    urls: Dict[str, str] = {}
    for product in PRODUCTS:
        name = f"PARSPACK_BASE_URL_{product.upper()}"
        if env.get(name, "").strip():
            urls[product] = _url(env[name], name)
    for product, url in (base_urls or {}).items():
        if product not in PRODUCTS:
            raise ConfigError(
                f"base_urls: unknown product {product!r}. Valid: {', '.join(PRODUCTS)}"
            )
        urls[product] = _url(url, f"base_urls[{product!r}]")

    # Credentials.
    tokens: Dict[str, str] = {}
    for product in PRODUCTS:
        t = clean_token(env.get(f"PARSPACK_{product.upper()}_TOKEN"))
        if t:
            tokens[product] = t
    for product, value in (product_tokens or {}).items():
        if product not in PRODUCTS:
            raise ConfigError(f"product_tokens: unknown product {product!r}")
        t = clean_token(value)
        if t:
            tokens[product] = t
        else:
            tokens.pop(product, None)
    api_key = (paas_api_key or "").strip() or env.get("PARSPACK_PAAS_API_KEY", "").strip() or None

    # Other settings: arguments win over the environment.
    if timeout is None:
        ms = _positive_int(env, "PARSPACK_TIMEOUT_MS")
        if ms is not None:
            if ms == 0:
                raise ConfigError("PARSPACK_TIMEOUT_MS must be a positive integer")
            timeout = ms / 1000.0
    if max_retries is None:
        max_retries = _positive_int(env, "PARSPACK_MAX_RETRIES")
    if max_retries is None:
        max_retries = DEFAULT_MAX_RETRIES
    if max_retries < 0:
        raise ConfigError("max_retries must be >= 0")
    if retry_base_delay < 0 or retry_max_delay < 0:
        raise ConfigError("retry delays must be >= 0")
    language = (lang or env.get("PARSPACK_LANG", "") or "en").strip() or "en"
    namespace = paas_namespace or env.get("PARSPACK_PAAS_NAMESPACE", "").strip() or None

    return ClientConfig(
        read_only=ro,
        allow_destructive=bool(destructive),
        allow_billing=bool(billing),
        deny_operations=tuple(deny),
        products=enabled,
        base_urls=urls,
        product_tokens=tokens,
        paas_api_key=api_key,
        paas_namespace=namespace,
        timeout=resolve_timeout(timeout),
        max_retries=max_retries,
        retry_base_delay=retry_base_delay,
        retry_max_delay=retry_max_delay,
        lang=language,
        user_agent=build_user_agent(user_agent),
        strict_models=strict_models,
        trust_env=trust_env,
        profile=profile,
        _shared=_SharedToken(token, env, trust_env, profile),
    )
