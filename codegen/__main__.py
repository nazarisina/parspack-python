"""``python -m codegen [--check] [--accept-renames] [--list-unknown]``."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional

from .cases import build_cases
from .docsgen import build_docs
from .emit import Generated, render_all
from .ir import build_ir
from .load import ROOT, GeneratorError, load_inputs
from .naming import check_lock, name_operations
from .shapes import apply_shapes
from .unasync import convert_files

ASYNC_DIR = "src/parspack/_async/"
SYNC_DIR = "src/parspack/_sync/"
MANAGED_DIRS = [
    "src/parspack/_generated",
    "src/parspack/_async/resources",
    "src/parspack/_sync",
    "src/parspack/types/server",
    "src/parspack/types/cdn",
    "src/parspack/types/ssl",
    "src/parspack/types/domain",
    "src/parspack/types/hosting",
    "src/parspack/types/paas",
    "tests/generated",
    "docs/en/reference",
    "docs/fa/reference",
]
MANAGED_SUFFIXES = (".py", ".json", ".md")


def write_lf(path: Path, text: str) -> None:
    """Write ``text`` with LF line endings on every platform.

    ``Path.write_text(newline=...)`` needs Python 3.10; the generator also runs on 3.9.
    """
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def format_python(files: Dict[str, str]) -> Dict[str, str]:
    """Run ``ruff check --fix`` and ``ruff format`` on the generated Python files."""
    py = {k: v for k, v in files.items() if k.endswith(".py")}
    with tempfile.TemporaryDirectory(prefix="parspack-codegen-") as tmp:
        root = Path(tmp)
        shutil.copyfile(ROOT / "pyproject.toml", root / "pyproject.toml")
        for rel, text in py.items():
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            write_lf(target, text)
        ruff = [sys.executable, "-m", "ruff"]
        subprocess.run(
            [
                *ruff,
                "check",
                "--select",
                "F401,I001",
                "--fix",
                "--unsafe-fixes",
                "--exit-zero",
                "--quiet",
                "--no-cache",
                "src",
            ],
            cwd=root,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        subprocess.run(
            [*ruff, "check", "--fix", "--exit-zero", "--quiet", "--no-cache", "src"],
            cwd=root,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        subprocess.run([*ruff, "format", "--quiet", "--no-cache", "src"], cwd=root, check=True)
        out = dict(files)
        for rel in py:
            out[rel] = (root / rel).read_text(encoding="utf-8")
    return out


def generate(*, accept_renames: bool = False, list_unknown: bool = False) -> Dict[str, str]:
    inputs = load_inputs()
    ops = build_ir(inputs)
    apply_shapes(ops, inputs.overrides)
    if list_unknown:
        for op in ops:
            if op.shape_kind == "unknown":
                print(f"{op.id}\t{op.method} {op.path}\t{op.success_media}")
    name_operations(ops, inputs.naming)
    from ._version import package_version

    lock = check_lock(ops, inputs.lock, accept=accept_renames, version=package_version())
    gen = Generated(ops, inputs.naming, inputs.overrides)
    files = render_all(gen, inputs.version, lock.lock)

    # The hand-written async shell plus the generated async resources -> sync twins.
    async_sources = dict(files)
    for path in sorted((ROOT / ASYNC_DIR).glob("*.py")):
        rel = path.relative_to(ROOT).as_posix()
        if rel not in async_sources:
            async_sources[rel] = path.read_text(encoding="utf-8")
    sync = convert_files(
        {k: v for k, v in async_sources.items() if k.startswith(ASYNC_DIR)}, ASYNC_DIR, SYNC_DIR
    )
    sync = {k: v for k, v in sync.items()}
    files.update(sync)
    files = format_python(files)

    cases, examples = build_cases(ops)
    files["tests/generated/__init__.py"] = ""
    files["tests/generated/cases.json"] = json.dumps(cases, indent=1, ensure_ascii=False) + "\n"
    files["tests/generated/examples.json"] = (
        json.dumps(examples, indent=1, ensure_ascii=False) + "\n"
    )
    files.update(build_docs(ops))
    files["codegen/config/names.lock.json"] = (
        json.dumps(lock.lock, indent=2, ensure_ascii=False) + "\n"
    )
    for k, old, new in lock.renamed:
        print(f"renamed {k}: {old} -> {new} (alias kept)")
    for k in lock.added:
        print(f"new operation {k}")
    return files


def managed_files() -> List[str]:
    out = []
    for d in MANAGED_DIRS:
        base = ROOT / d
        if base.is_dir():
            out += [
                p.relative_to(ROOT).as_posix()
                for p in base.rglob("*")
                if p.is_file() and p.suffix in MANAGED_SUFFIXES and "__pycache__" not in p.parts
            ]
    return out


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m codegen")
    parser.add_argument(
        "--check", action="store_true", help="fail when the committed output differs"
    )
    parser.add_argument("--accept-renames", action="store_true", help="update names.lock.json")
    parser.add_argument(
        "--list-unknown", action="store_true", help="list operations without a shape"
    )
    args = parser.parse_args(argv)
    try:
        files = generate(accept_renames=args.accept_renames, list_unknown=args.list_unknown)
    except GeneratorError as exc:
        print(f"codegen: {exc}", file=sys.stderr)
        return 1
    stale = sorted(set(managed_files()) - set(files))
    if args.check:
        changed = []
        for rel, text in sorted(files.items()):
            path = ROOT / rel
            current = path.read_text(encoding="utf-8") if path.is_file() else None
            if current != text:
                changed.append(rel)
        if changed or stale:
            for rel in changed:
                print(f"out of date: {rel}", file=sys.stderr)
            for rel in stale:
                print(f"stale generated file: {rel}", file=sys.stderr)
            print(
                "codegen: generated code is not up to date; run `python -m codegen`",
                file=sys.stderr,
            )
            return 1
        print(f"codegen: {len(files)} files up to date")
        return 0
    written = 0
    for rel, text in sorted(files.items()):
        path = ROOT / rel
        current = path.read_text(encoding="utf-8") if path.is_file() else None
        if current != text:
            path.parent.mkdir(parents=True, exist_ok=True)
            write_lf(path, text)
            written += 1
    for rel in stale:
        (ROOT / rel).unlink()
    print(f"codegen: {len(files)} files, {written} written, {len(stale)} removed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
