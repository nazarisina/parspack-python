"""Step 1: read and verify the vendored inputs."""

from __future__ import annotations

import hashlib
import json
import pickle
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple

import yaml

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

ROOT = Path(__file__).resolve().parent.parent
SPEC_DIR = ROOT / "spec"
CONFIG_DIR = Path(__file__).resolve().parent / "config"
CACHE_DIR = ROOT / ".cache"
HTTP_METHODS = ("get", "post", "put", "patch", "delete")


class GeneratorError(Exception):
    """The inputs or the configuration need a decision; the message says which."""


@dataclass
class Inputs:
    doc: Dict[str, Any]
    catalog: Dict[str, Any]
    version: Dict[str, Any]
    naming: Dict[str, Any]
    overrides: Dict[str, Any]
    lock: Dict[str, Any]
    spec_ops: Dict[Tuple[str, str], Dict[str, Any]]
    """``(METHOD, server + path)`` -> ``{"op": operation, "path": path, "server": server}``."""


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_yaml(path: Path, digest: str) -> Dict[str, Any]:
    cache = CACHE_DIR / f"spec-{digest}.pickle"
    if cache.is_file():
        try:
            with cache.open("rb") as fh:
                data: Dict[str, Any] = pickle.load(fh)  # noqa: S301 - our own cache file
            return data
        except Exception:  # pragma: no cover - corrupt cache
            cache.unlink(missing_ok=True)
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    with path.open(encoding="utf-8") as fh:
        doc: Dict[str, Any] = yaml.load(fh, Loader=loader)  # noqa: S506 - safe loader
    try:
        CACHE_DIR.mkdir(exist_ok=True)
        with cache.open("wb") as fh:
            pickle.dump(doc, fh)
    except OSError:  # pragma: no cover
        pass
    return doc


def load_toml(path: Path) -> Dict[str, Any]:
    with path.open("rb") as fh:
        data: Dict[str, Any] = tomllib.load(fh)
    return data


def spec_operations(doc: Dict[str, Any]) -> Dict[Tuple[str, str], Dict[str, Any]]:
    out: Dict[Tuple[str, str], Dict[str, Any]] = {}
    root_servers = doc.get("servers") or []
    for path, item in doc.get("paths", {}).items():
        servers = item.get("servers") or root_servers
        for method in HTTP_METHODS:
            op = item.get(method)
            if op is None:
                continue
            op_servers = op.get("servers") or servers
            if not op_servers:
                raise GeneratorError(f"{method.upper()} {path}: no server")
            server = str(op_servers[0]["url"]).rstrip("/")
            out[(method.upper(), server + path)] = {"op": op, "path": path, "server": server}
    return out


def load_inputs(*, verify: bool = True) -> Inputs:
    version = json.loads((SPEC_DIR / "VERSION.json").read_text(encoding="utf-8"))
    spec_path = SPEC_DIR / "all-api.openapi.yaml"
    catalog_path = SPEC_DIR / "operations.json"
    spec_digest = sha256(spec_path)
    if verify:
        catalog_digest = sha256(catalog_path)
        problems = []
        if spec_digest != version["spec_sha256"]:
            problems.append(f"spec sha256 {spec_digest} != VERSION.json {version['spec_sha256']}")
        if catalog_digest != version["catalog_sha256"]:
            problems.append(
                f"catalog sha256 {catalog_digest} != VERSION.json {version['catalog_sha256']}"
            )
        if problems:
            raise GeneratorError(
                "The vendored inputs do not match spec/VERSION.json; run "
                "scripts/refresh_spec.py instead of editing them.\n  " + "\n  ".join(problems)
            )
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    expected = int(version["operation_count"])
    if not (catalog["operationCount"] == len(catalog["operations"]) == expected):
        raise GeneratorError(
            f"operation count mismatch: catalog says {catalog['operationCount']}, has "
            f"{len(catalog['operations'])}, VERSION.json says {expected}"
        )
    doc = load_yaml(spec_path, spec_digest)
    spec_ops = spec_operations(doc)
    keys = set()
    missing: List[str] = []
    for op in catalog["operations"]:
        key = (op["method"], op["server"].rstrip("/") + op["path"])
        keys.add(key)
        if key not in spec_ops:
            missing.append(f"{op['name']} ({key[0]} {key[1]})")
    extra = sorted(f"{m} {u}" for (m, u) in spec_ops if (m, u) not in keys)
    if missing or extra:
        raise GeneratorError(
            "catalog and spec disagree:\n  missing in spec: "
            + (", ".join(missing) or "-")
            + "\n  missing in catalog: "
            + (", ".join(extra) or "-")
        )
    lock_path = CONFIG_DIR / "names.lock.json"
    lock = json.loads(lock_path.read_text(encoding="utf-8")) if lock_path.is_file() else {}
    return Inputs(
        doc=doc,
        catalog=catalog,
        version=version,
        naming=load_toml(CONFIG_DIR / "naming.toml"),
        overrides=load_toml(CONFIG_DIR / "overrides.toml"),
        lock=lock,
        spec_ops=spec_ops,
    )
