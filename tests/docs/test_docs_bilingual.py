"""The Persian docs carry exactly the code of their English twins, block for block."""

from __future__ import annotations

import re
from pathlib import Path
from typing import List

import pytest

from tests.conftest import ROOT

DOCS = ROOT / "docs"
FENCE = re.compile(r"^(?P<fence>```+)[^\n]*\n.*?^(?P=fence)[ \t]*$", re.MULTILINE | re.DOTALL)
EN_PAGES = sorted(p.relative_to(DOCS / "en") for p in (DOCS / "en").rglob("*.md"))


def code_blocks(path: Path) -> List[str]:
    return [m.group(0) for m in FENCE.finditer(path.read_text(encoding="utf-8"))]


def test_pages_exist_in_both_languages() -> None:
    fa_pages = sorted(p.relative_to(DOCS / "fa") for p in (DOCS / "fa").rglob("*.md"))
    assert fa_pages == EN_PAGES
    assert len(EN_PAGES) >= 19


@pytest.mark.parametrize("page", EN_PAGES, ids=lambda p: p.as_posix())
def test_page_code_blocks_identical(page: Path) -> None:
    assert code_blocks(DOCS / "fa" / page) == code_blocks(DOCS / "en" / page)


def test_readme_code_blocks_identical() -> None:
    en = code_blocks(ROOT / "README.md")
    assert en
    assert code_blocks(ROOT / "README.fa.md") == en


@pytest.mark.parametrize("readme", ["README.md", "README.fa.md"])
def test_readme_disclaimer_and_language_links(readme: str) -> None:
    text = (ROOT / readme).read_text(encoding="utf-8")
    head = text[:1500]
    assert "README.fa.md" in head or "README.md" in head
    assert "Unofficial" in text or "غیررسمی" in text
    if readme.endswith(".fa.md"):
        assert '<div dir="rtl">' in text
        assert "وابسته به پارس‌پک نیست" in head
    else:
        assert "not affiliated with" in head
