"""Every spec example parses into its generated model strictly, with no lenient fallback."""

from __future__ import annotations

import logging
from typing import Any, List

import pytest

from parspack import OPERATIONS
from parspack._models import parse_lenient
from parspack._response import list_items, object_payload, resolve_model
from tests.fake_api import EXAMPLES

MODELLED = sorted(op_id for op_id, op in OPERATIONS.items() if op.model)


def test_models_cover_the_object_and_list_operations() -> None:
    assert len(MODELLED) > 200


@pytest.mark.parametrize("op_id", MODELLED)
def test_example_parses_strictly(op_id: str, caplog: pytest.LogCaptureFixture) -> None:
    op = OPERATIONS[op_id]
    model = resolve_model(op.model)
    assert model is not None
    body = EXAMPLES.get(op_id)
    if op.shape.kind == "list":
        items: List[Any] = list_items(body, op.shape.path)
    else:
        items = [object_payload(body, op.shape.path)]
    with caplog.at_level(logging.WARNING, logger="parspack"):
        for item in items:
            if isinstance(item, dict):
                parsed = parse_lenient(model, item, strict=True, where=op_id)
                assert isinstance(parsed, model)
                assert parse_lenient(model, item) == parsed
    assert not caplog.records
