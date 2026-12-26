"""The package version, read from ``src/parspack/_version.py`` without importing ``parspack``."""

from __future__ import annotations

import re

from .load import ROOT


def package_version() -> str:
    text = (ROOT / "src" / "parspack" / "_version.py").read_text(encoding="utf-8")
    m = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    return m.group(1) if m else "0.0.0"
