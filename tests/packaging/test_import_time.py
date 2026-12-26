"""``import parspack`` stays cheap and lazy (DESIGN.md section 6.2)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[2]
BUDGET_US = 400_000  # 400 ms; the target is 150 ms on CI hardware
PRODUCTS = ("server", "cdn", "ssl", "domain", "hosting", "paas")
LINE = re.compile(r"^import time:\s*(\d+)\s*\|\s*(\d+)\s*\|\s?(.*)$")


def _env() -> Dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("PARSPACK_")}
    env.pop("PYTHONPROFILEIMPORTTIME", None)
    return env


def _run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(  # noqa: S603 - fixed argv, our own interpreter
        [sys.executable, *args],
        cwd=ROOT,
        env=_env(),
        capture_output=True,
        text=True,
        timeout=120,
        check=True,
    )


def parspack_self_time_us() -> int:
    """Sum of the ``-X importtime`` self times of the ``parspack`` modules, in microseconds."""
    proc = _run("-X", "importtime", "-c", "import parspack")
    total = 0
    seen = 0
    for line in proc.stderr.splitlines():
        m = LINE.match(line)
        if m is None:
            continue
        name = m.group(3).strip()
        if name == "parspack" or name.startswith("parspack."):
            total += int(m.group(1))
            seen += 1
    assert seen, proc.stderr[-2000:]
    return total


def test_import_time_under_budget() -> None:
    _run("-c", "import parspack")  # warm the bytecode cache
    best = min(parspack_self_time_us() for _ in range(3))
    assert best < BUDGET_US, f"import parspack took {best / 1000:.1f} ms (self time)"


def _modules_after(statement: str) -> List[str]:
    code = (
        "import json, sys\n"
        f"{statement}\n"
        "print(json.dumps(sorted(m for m in sys.modules if m.startswith('parspack'))))\n"
    )
    proc = _run("-c", code)
    modules: List[str] = json.loads(proc.stdout.strip().splitlines()[-1])
    return modules


def test_import_is_lazy() -> None:
    modules = _modules_after("import parspack")
    assert "parspack" in modules
    eager_models = [m for m in modules for p in PRODUCTS if m.startswith(f"parspack.types.{p}")]
    assert eager_models == []
    eager_resources = [
        m
        for m in modules
        if m.startswith(("parspack._sync.resources", "parspack._async.resources"))
    ]
    assert eager_resources == []


def test_client_products_are_lazy() -> None:
    modules = _modules_after(
        "import parspack\n"
        "c = parspack.Parspack(token='t', trust_env=False)\n"
        "c.server.vms\n"
        "c.close()"
    )
    assert "parspack._sync.resources.server.vms" in modules
    assert "parspack.types.server.vms" in modules
    others = [
        m
        for m in modules
        if m.startswith("parspack._sync.resources.")
        and not m.startswith("parspack._sync.resources.server")
    ]
    assert others == []
    assert "parspack._sync.resources.server.firewalls" not in modules
    assert not any(m.startswith("parspack._async.resources") for m in modules)


def test_product_types_package_is_lazy() -> None:
    modules = _modules_after("from parspack.types.server import Vm")
    assert "parspack.types.server.vms" in modules
    assert "parspack.types.server.firewalls" not in modules
    assert not any(m.startswith("parspack.types.cdn") for m in modules)
