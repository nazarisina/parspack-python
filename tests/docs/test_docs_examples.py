"""Every ``python`` block of the READMEs and the docs is linted and run against the fake API."""

from __future__ import annotations

import pytest
import respx
from pytest_examples import CodeExample, EvalExample, find_examples

from tests.conftest import ROOT, TOKEN
from tests.fake_api import EXAMPLES, FakeAPI

SOURCES = [ROOT / "README.md", ROOT / "README.fa.md", ROOT / "docs"]
EXAMPLE_LIST = list(find_examples(*[s for s in SOURCES if s.exists()]))

ZONE = {
    "id": "Q5rGXaKV",
    "uuid": "123e4567-e89b-12d3-a456-426614174000",
    "target_domain": "example.ir",
    "status": "active",
    "plan": "free",
    "expire_at": "2027-01-13",
}


@pytest.fixture
def docs_api(respx_mock: respx.MockRouter, monkeypatch: pytest.MonkeyPatch) -> FakeAPI:
    monkeypatch.setenv("PARSPACK_API_TOKEN", TOKEN)
    api = FakeAPI(respx_mock)
    zones = dict(EXAMPLES["cdn_get_service_list"])
    zones["data"] = [ZONE, *zones["data"][1:]]
    api.set("cdn_get_service_list", zones)
    return api


def test_examples_found() -> None:
    assert len(EXAMPLE_LIST) > 40


@pytest.mark.parametrize("example", EXAMPLE_LIST, ids=str)
def test_docs_example(example: CodeExample, eval_example: EvalExample, docs_api: FakeAPI) -> None:
    eval_example.set_config(
        line_length=100,
        target_version="py39",
        # print() is the point of an example; placeholder tokens are not secrets.
        ruff_ignore=["T201", "E501", "D", "S101", "S105", "S106", "INP001"],
    )
    eval_example.lint_ruff(example)
    if example.prefix_settings().get("test") == "skip":
        return
    eval_example.run(example)
    assert all(TOKEN not in str(call.request.url) for call in docs_api.router.calls)
