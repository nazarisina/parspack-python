"""Response shapes (DESIGN.md section 4.4) and ``overrides.toml [responses]`` (4.5)."""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Optional, Tuple

import pytest

from codegen.load import GeneratorError
from codegen.shapes import apply_shapes, merge_one_of, parse_returns, payload_schema
from tests.codegen import make_op, ops_by_id, pipeline


@pytest.mark.parametrize(
    ("returns", "expected"),
    [
        ("a list under `vms` (paginated)", ("list", ("vms",))),
        ("a list under `vms`", ("list", ("vms",))),
        ("a list under `data`", ("list", ("data",))),
        ("a list under `data.records` (paginated)", ("list", ("data", "records"))),
        ("a list under `data.data` (paginated)", ("list", ("data", "data"))),
        ("a list under `data.current-parameters`", ("list", ("data", "current-parameters"))),
        ("a JSON array", ("list", ())),
        ("an object under `data` (id, name, status)", ("object", ("data",))),
        ("`vm` (id, name, memory)", ("object", ("vm",))),
        ("`action` (id, status)", ("object", ("action",))),
        ("an object (success, data)", ("object", ())),
        ("a status message", ("status", ())),
        ("no content", ("none", ())),
        (None, ("unknown", ())),
    ],
)
def test_grammar(returns: Optional[str], expected: Tuple[str, Tuple[str, ...]]) -> None:
    assert parse_returns(returns) == expected


@pytest.mark.parametrize(
    "returns",
    ["a list of things", "an array", "a status message, sometimes", "object under data", ""],
)
def test_unknown_form_fails(returns: str) -> None:
    with pytest.raises(GeneratorError, match="unknown `returns` form"):
        parse_returns(returns)


def test_every_catalog_phrase_parses() -> None:
    inputs, _ = pipeline()
    for cat in inputs.catalog["operations"]:
        parse_returns(cat.get("returns"))


def test_measured_distribution() -> None:
    """DESIGN 4.4: list 123, object 147, status 194, none 10, unknown 16 (before overrides)."""
    inputs, _ = pipeline()
    counts = Counter(parse_returns(c.get("returns"))[0] for c in inputs.catalog["operations"])
    assert counts == {"list": 123, "object": 147, "status": 194, "none": 10, "unknown": 16}


def test_lists_on_item_paths_are_not_lists_for_naming() -> None:
    _, ops = pipeline()
    on_item = [o for o in ops if o.shape_kind == "list" and o.path.rstrip("/").endswith("}")]
    assert on_item, "the pinned spec has list operations on an item path"
    for o in on_item:
        assert not o.is_list
        assert not o.has_iter
    assert len(on_item) == 8


def test_is_list_property() -> None:
    assert make_op("server_list_widgets", "GET", "/w", kind="list").is_list
    assert not make_op("server_get_widget", "GET", "/w/{id}", kind="list").is_list
    assert not make_op("server_get_widget", "GET", "/w", kind="object").is_list


# ----------------------------------------------------------------------- overrides


def _ops() -> Dict[str, Any]:
    return {
        "a": make_op("server_a", "GET", "/a", returns="a status message"),
        "b": make_op(
            "server_b",
            "GET",
            "/b/{id}",
            returns="`action` (id, status)",
            schema={"type": "object", "properties": {"action": {"type": "object"}}},
            example={"action": {"id": 1}},
        ),
        "c": make_op("server_c", "POST", "/c"),
    }


def test_shapes_from_returns() -> None:
    ops = _ops()
    apply_shapes(list(ops.values()), {})
    assert (ops["a"].shape_kind, ops["a"].shape_path) == ("status", ())
    assert (ops["b"].shape_kind, ops["b"].shape_path) == ("object", ("action",))
    assert (ops["c"].shape_kind, ops["c"].shape_path) == ("unknown", ())


def test_kind_override_applied() -> None:
    ops = _ops()
    apply_shapes(
        list(ops.values()), {"responses": {"server_c": {"kind": "object", "path": "data"}}}
    )
    assert (ops["c"].shape_kind, ops["c"].shape_path) == ("object", ("data",))


def test_kind_override_without_path() -> None:
    ops = _ops()
    apply_shapes(list(ops.values()), {"responses": {"server_c": {"kind": "none"}}})
    assert (ops["c"].shape_kind, ops["c"].shape_path) == ("none", ())


def test_like_override_copies_shape_schema_and_example() -> None:
    ops = _ops()
    apply_shapes(list(ops.values()), {"responses": {"server_c": {"like": "server_b"}}})
    c, b = ops["c"], ops["b"]
    assert (c.shape_kind, c.shape_path) == ("object", ("action",))
    assert c.success_schema == b.success_schema
    assert c.success_example == b.success_example


def test_stale_override_fails() -> None:
    with pytest.raises(GeneratorError, match="unknown operation"):
        apply_shapes(list(_ops().values()), {"responses": {"server_gone": {"kind": "object"}}})


def test_override_with_unknown_like_fails() -> None:
    with pytest.raises(GeneratorError, match="unknown like"):
        apply_shapes(list(_ops().values()), {"responses": {"server_c": {"like": "server_gone"}}})


def test_override_with_bad_kind_fails() -> None:
    with pytest.raises(GeneratorError, match="bad kind"):
        apply_shapes(list(_ops().values()), {"responses": {"server_c": {"kind": "table"}}})


def test_real_overrides_applied() -> None:
    by_id = ops_by_id()
    for op_id in ("domain_register_domain", "hosting_create_host_order"):
        assert (by_id[op_id].shape_kind, by_id[op_id].shape_path) == ("object", ("data",))
    reserved = by_id["server_retrieve_a_reserved_ip_action"]
    vm_action = by_id["server_retrieve_a_vm_action"]
    assert (reserved.shape_kind, reserved.shape_path) == (
        vm_action.shape_kind,
        vm_action.shape_path,
    )
    assert reserved.success_schema == vm_action.success_schema


def test_overrides_leave_no_unknown_shape() -> None:
    _, ops = pipeline()
    assert [o.id for o in ops if o.shape_kind == "unknown"] == []


# ----------------------------------------------------------------------- payload schema

ITEM = {"type": "object", "properties": {"a": {"type": "string"}}}


def test_payload_schema_follows_the_path_then_items() -> None:
    schema = {
        "type": "object",
        "properties": {
            "data": {
                "type": "object",
                "properties": {"records": {"type": "array", "items": ITEM}},
            }
        },
    }
    op = make_op(
        "server_x", "GET", "/x", kind="list", shape_path=("data", "records"), schema=schema
    )
    assert payload_schema(op) == ITEM


def test_payload_schema_whole_body_object() -> None:
    op = make_op("server_x", "GET", "/x", kind="object", schema=ITEM)
    assert payload_schema(op) == ITEM


def test_payload_schema_navigation_failure_is_none() -> None:
    op = make_op("server_x", "GET", "/x", kind="object", shape_path=("missing",), schema=ITEM)
    assert payload_schema(op) is None
    op = make_op("server_x", "GET", "/x", kind="object", shape_path=("data",), schema=None)
    assert payload_schema(op) is None


@pytest.mark.parametrize("kind", ["status", "none", "unknown"])
def test_payload_schema_only_for_lists_and_objects(kind: str) -> None:
    assert payload_schema(make_op("server_x", "GET", "/x", kind=kind, schema=ITEM)) is None


def test_payload_schema_merges_one_of_at_every_level() -> None:
    schema = {
        "oneOf": [
            {
                "type": "object",
                "properties": {
                    "data": {
                        "type": "array",
                        "items": {
                            "oneOf": [
                                ITEM,
                                {"type": "object", "properties": {"b": {"type": "integer"}}},
                            ]
                        },
                    }
                },
            },
            {"type": "object", "properties": {"message": {"type": "string"}}},
        ]
    }
    op = make_op("server_x", "GET", "/x", kind="list", shape_path=("data",), schema=schema)
    payload = payload_schema(op)
    assert payload is not None
    assert "oneOf" not in payload
    assert set(payload["properties"]) == {"a", "b"}


def test_merge_one_of_without_one_of_is_identity() -> None:
    assert merge_one_of(ITEM) is ITEM
    assert merge_one_of(None) is None
