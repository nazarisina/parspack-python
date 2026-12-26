"""The committed generated code equals a fresh run of the generator (DESIGN.md 4.2, 9.4)."""

from __future__ import annotations

import subprocess
import sys

from codegen.load import ROOT


def test_generated_code_is_up_to_date() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "codegen", "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=900,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr[-4000:] or proc.stdout[-4000:]
    assert "up to date" in proc.stdout
