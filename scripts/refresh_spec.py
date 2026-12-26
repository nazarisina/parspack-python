"""Vendor the merged OpenAPI spec and the operation catalog from the parspack-mcp monorepo.

Usage::

    python scripts/refresh_spec.py --from ../parspack-mcp [--no-generate] [--no-codegen]

Steps (DESIGN.md section 4.7):

1. In the monorepo: ``npm ci`` (when ``node_modules`` is missing) and
   ``npm run generate -w @parspack/core`` (skipped with ``--no-generate``).
2. Copy ``packages/core/specs/all-api.openapi.yaml`` and
   ``packages/core/generated/operations.json`` into ``spec/``.
3. Write ``spec/VERSION.json``.
4. Run ``python -m codegen`` (skipped with ``--no-codegen``).
5. Print a summary of added, removed and reclassified operations.

The script never commits.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent.parent
SPEC_DIR = ROOT / "spec"
SPEC_SRC = Path("packages/core/specs/all-api.openapi.yaml")
CATALOG_SRC = Path("packages/core/generated/operations.json")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_head(repo: Path) -> Optional[str]:
    """The commit of HEAD, read from ``.git`` directly (no git process, no hooks)."""
    git = repo / ".git"
    head_file = git / "HEAD"
    if not head_file.is_file():
        return None
    head = head_file.read_text(encoding="utf-8").strip()
    if not head.startswith("ref: "):
        return head
    ref = head[5:]
    ref_file = git / ref
    if ref_file.is_file():
        return ref_file.read_text(encoding="utf-8").strip()
    packed = git / "packed-refs"
    if packed.is_file():
        for line in packed.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1] == ref:
                return parts[0]
    return None


def git_dirty(repo: Path) -> Optional[bool]:
    try:
        out = subprocess.run(
            ["git", "-C", str(repo), "status", "--porcelain"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return bool(out.strip())


def summarize(old: Optional[dict[str, Any]], new: dict[str, Any]) -> list[str]:
    if old is None:
        return [f"{len(new['operations'])} operations (first import)"]
    before = {o["name"]: o for o in old["operations"]}
    after = {o["name"]: o for o in new["operations"]}
    lines = []
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    if added:
        lines.append(f"added ({len(added)}): " + ", ".join(added))
    if removed:
        lines.append(f"removed ({len(removed)}): " + ", ".join(removed))
    for name in sorted(set(before) & set(after)):
        a, b = before[name], after[name]
        changes = [
            f"{flag} {a.get(flag)} -> {b.get(flag)}"
            for flag in ("readOnly", "destructive", "billable", "argGate")
            if a.get(flag) != b.get(flag)
        ]
        if changes:
            lines.append(f"{name}: " + "; ".join(changes))
    return lines or ["no operation changes"]


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--from", dest="source", required=True, type=Path, help="monorepo checkout")
    parser.add_argument("--no-generate", action="store_true", help="do not run the core generator")
    parser.add_argument("--no-codegen", action="store_true", help="do not run python -m codegen")
    parser.add_argument(
        "--check-dirty",
        action="store_true",
        help="run `git status` in the monorepo to record `dirty`",
    )
    args = parser.parse_args(argv)
    repo: Path = args.source.resolve()

    if not args.no_generate:
        npm = shutil.which("npm")
        if npm is None:
            print("npm not found; pass --no-generate to copy the existing catalog", file=sys.stderr)
            return 2
        if not (repo / "node_modules").is_dir():
            subprocess.run([npm, "ci"], cwd=repo, check=True)
        subprocess.run([npm, "run", "generate", "-w", "@parspack/core"], cwd=repo, check=True)

    old_catalog = None
    if (SPEC_DIR / "operations.json").is_file():
        old_catalog = json.loads((SPEC_DIR / "operations.json").read_text(encoding="utf-8"))

    SPEC_DIR.mkdir(exist_ok=True)
    spec_dst = SPEC_DIR / "all-api.openapi.yaml"
    catalog_dst = SPEC_DIR / "operations.json"
    shutil.copyfile(repo / SPEC_SRC, spec_dst)
    shutil.copyfile(repo / CATALOG_SRC, catalog_dst)

    catalog = json.loads(catalog_dst.read_text(encoding="utf-8"))
    version = {
        "source_repo": "nazarisina/parspack-mcp",
        "commit": git_head(repo),
        "dirty": git_dirty(repo) if args.check_dirty else None,
        "copied_at": _dt.datetime.now(_dt.timezone.utc).date().isoformat(),
        "spec_sha256": sha256(spec_dst),
        "catalog_sha256": sha256(catalog_dst),
        "operation_count": len(catalog["operations"]),
        "spec_title": catalog.get("specTitle"),
    }
    # open(), not Path.write_text(newline=...): that keyword needs Python 3.10.
    with open(SPEC_DIR / "VERSION.json", "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(version, indent=2) + "\n")

    if not args.no_codegen:
        subprocess.run([sys.executable, "-m", "codegen"], cwd=ROOT, check=True)

    print(f"spec pinned at {version['commit']} ({version['operation_count']} operations)")
    for line in summarize(old_catalog, catalog):
        print("  " + line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
