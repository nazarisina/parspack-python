"""Response models (DESIGN.md section 5.5): merge rule, maps, aliasing, ``oneOf``, examples."""

from __future__ import annotations

import keyword
from typing import Any, Dict, List

import pytest

from codegen.emit import _model_view
from codegen.models import (
    ANY,
    ModelBuilder,
    _is_map,
    _kind,
    candidate_name,
    fit_example,
    merge_schemas,
)
from codegen.shapes import merge_one_of
from tests.codegen import generated, make_op

S = {"type": "string"}
I = {"type": "integer"}  # noqa: E741
N = {"type": "number"}
B = {"type": "boolean"}


def obj(**props: Any) -> Dict[str, Any]:
    return {"type": "object", "properties": props}


def arr(items: Any = None) -> Dict[str, Any]:
    return {"type": "array", **({"items": items} if items is not None else {})}


# ----------------------------------------------------------------------- merge rule


def test_merge_int_and_float_is_float() -> None:
    assert merge_schemas(I, N)["type"] == "number"
    assert merge_schemas(N, I)["type"] == "number"


def test_merge_str_and_int_is_a_union() -> None:
    merged = merge_schemas(S, I)
    assert merged["type"] == ["string", "integer"]
    assert _kind(merged) == "union"


def test_merge_same_scalar_keeps_it() -> None:
    assert merge_schemas(S, S)["type"] == "string"


def test_merge_objects_is_the_union_of_properties_recursively() -> None:
    merged = merge_schemas(obj(a=I, inner=obj(x=S)), obj(a=N, b=B, inner=obj(y=I)))
    assert merged["type"] == "object"
    assert set(merged["properties"]) == {"a", "b", "inner"}
    assert merged["properties"]["a"]["type"] == "number"
    assert set(merged["properties"]["inner"]["properties"]) == {"x", "y"}


def test_merge_lists_merges_items() -> None:
    merged = merge_schemas(arr(obj(a=S)), arr(obj(b=I)))
    assert merged["type"] == "array"
    assert set(merged["items"]["properties"]) == {"a", "b"}
    assert merge_schemas(arr(), arr(S))["items"] == S


@pytest.mark.parametrize(
    ("a", "b"),
    [(S, obj(a=S)), (arr(S), obj(a=S)), (B, arr(S)), (ANY, S), (S, ANY)],
)
def test_merge_anything_else_is_any(a: Any, b: Any) -> None:
    assert merge_schemas(a, b) == ANY


def test_merge_with_unknown_keeps_the_known_side() -> None:
    assert merge_schemas({}, S) == S
    assert merge_schemas(S, {}) == S
    assert merge_schemas(None, S) == S


def test_merged_candidates_become_one_model() -> None:
    """Two operations whose payload models share a name are merged into one class."""
    get = make_op(
        "server_get_widget",
        "GET",
        "/vms/{id}",
        shape_path=("vm",),
        schema=obj(vm=obj(id=I, memory=I)),
        namespace="vms",
        method_name="get",
    )
    lst = make_op(
        "server_list_widgets",
        "GET",
        "/vms",
        kind="list",
        shape_path=("vms",),
        schema=obj(vms=arr(obj(memory=N, name=S))),
        namespace="vms",
        method_name="list",
    )
    mb = ModelBuilder({}, {})
    mb.collect([get, lst])
    assert get.return_model == lst.return_model == "Vm"
    mb.expand()
    fields = {f.name: f.type_expr for f in mb.models[("server", "Vm")].fields}
    assert fields == {"id": "Union[str, int]", "memory": "float", "name": "str"}


def test_models_are_scoped_per_product() -> None:
    a = make_op("server_get_x", "GET", "/x", schema=obj(a=S), namespace="vms", method_name="get")
    b = make_op(
        "cdn_get_x",
        "GET",
        "/x",
        product="cdn",
        schema=obj(b=S),
        namespace="vms",
        method_name="get",
    )
    mb = ModelBuilder({}, {})
    mb.collect([a, b])
    assert set(mb.schemas[("server", "Vm")]["properties"]) == {"a"}
    assert set(mb.schemas[("cdn", "Vm")]["properties"]) == {"b"}


# ----------------------------------------------------------------------- field types


def _type(prop: str, schema: Any, children: Any = None) -> str:
    mb = ModelBuilder({}, {})
    return mb.type_of("server", "Vm", prop, schema, "vms", children if children is not None else [])


@pytest.mark.parametrize(
    ("prop", "schema", "expected"),
    [
        ("id", I, "Union[str, int]"),
        ("id", S, "Union[str, int]"),
        ("vm_id", S, "Union[str, int]"),
        ("vpc_uuid", S, "Union[str, int]"),
        ("price_monthly", I, "float"),
        ("total_cost", I, "float"),
        ("amount", N, "float"),
        ("disk_usage", I, "float"),
        ("memory", I, "int"),
        ("size_gigabytes", N, "float"),
        ("locked", B, "bool"),
        ("name", S, "str"),
        ("status", {"type": "string", "enum": ["active", "off"]}, "str"),
        ("mixed", {"type": ["string", "integer"]}, "Union[str, int]"),
        ("ref_id", {"type": ["string", "integer"]}, "Union[str, int]"),
        ("price", {"type": ["integer", "number"]}, "float"),
        ("tags", arr(S), "List[str]"),
        ("features", arr(), "List[Any]"),
        ("blobs", arr(obj()), "List[Dict[str, Any]]"),
        ("meta", obj(), "Dict[str, Any]"),
        ("kernel", {}, "Any"),
    ],
)
def test_field_types(prop: str, schema: Any, expected: str) -> None:
    assert _type(prop, schema) == expected


def test_enum_values_go_into_the_description() -> None:
    from codegen.models import _description

    desc = _description({"type": "string", "description": "State.", "enum": ["active", "off"]})
    assert desc == "State. Seen values: active, off."


def test_nested_objects_are_named_after_parent_and_property() -> None:
    children: List[str] = []
    assert _type("image", obj(slug=S), children) == "VmImage"
    assert _type("networks", arr(obj(ip_address=S)), children) == "List[VmNetwork]"
    assert children == ["VmImage", "VmNetwork"]


def test_nested_naming_matches_design_example() -> None:
    """``Vm.networks.v4[]`` -> ``VmNetworksV4``."""
    mb = ModelBuilder({}, {})
    children: List[str] = []
    assert mb.type_of(
        "server", "Vm", "networks", obj(v4=arr(obj(ip_address=S))), "vms", children
    ) == ("VmNetworks")
    inner: List[str] = []
    assert mb.type_of("server", "VmNetworks", "v4", arr(obj(ip_address=S)), "vms", inner) == (
        "List[VmNetworksV4]"
    )


# ----------------------------------------------------------------------- maps


def test_is_map() -> None:
    assert _is_map({"1": I, "22": I})
    assert not _is_map({"1": I, "a": I})
    assert not _is_map({})
    assert not _is_map({"a1": I})


def test_numeric_keys_become_a_dict() -> None:
    children: List[str] = []
    assert _type("counts", obj(**{"1": I, "2": I}), children) == "Dict[str, int]"
    assert children == []


def test_map_values_are_merged() -> None:
    mb = ModelBuilder({}, {})
    children: List[str] = []
    schema = obj(**{"1": obj(a=S), "2": obj(b=I)})
    assert (
        mb.type_of("server", "Vm", "counts", schema, "vms", children) == "Dict[str, VmCountsValue]"
    )
    assert set(mb.schemas[("server", "VmCountsValue")]["properties"]) == {"a", "b"}


def test_map_payload_gets_no_model() -> None:
    op = make_op(
        "server_get_x",
        "GET",
        "/x",
        shape_path=("data",),
        schema=obj(data=obj(**{"1": S, "2": S})),
        namespace="vms",
        method_name="get",
    )
    mb = ModelBuilder({}, {})
    mb.collect([op])
    assert op.return_model is None
    assert mb.schemas == {}


# ----------------------------------------------------------------------- aliasing


@pytest.mark.parametrize(
    ("wire", "expected"),
    [
        ("name", "name"),
        ("fooBar", "fooBar"),
        ("class", "class_"),
        ("from", "from_"),
        ("model_name", "model_name_"),
        ("copy", "copy_"),
        ("dict", "dict_"),
        ("json", "json_"),
        ("schema", "schema_"),
        ("validate", "validate_"),
        ("construct", "construct_"),
        ("fields", "fields_"),
        ("current-parameters", "current_parameters"),
        ("Content-Type", "content_type"),
        ("2fa", "f_2fa"),
    ],
)
def test_field_names(wire: str, expected: str) -> None:
    assert ModelBuilder._field_name(wire, set()) == expected


def test_field_name_collisions_get_a_suffix() -> None:
    assert ModelBuilder._field_name("current-parameters", {"current_parameters"}) == (
        "current_parameters_"
    )


def test_aliased_fields_keep_the_wire_name() -> None:
    mb = ModelBuilder({}, {})
    model = mb._define(
        "server", "Thing", obj(**{"class": S, "name": S, "current-parameters": arr(S)}), "x", []
    )
    fields = {f.wire: f for f in model.fields}
    assert fields["class"].name == "class_" and fields["class"].aliased
    assert fields["current-parameters"].name == "current_parameters"
    assert fields["current-parameters"].aliased
    assert not fields["name"].aliased
    view = {f["name"]: f for f in _model_view(model)["fields"]}
    assert 'alias="class"' in view["class_"]["default"]
    assert 'alias="current-parameters"' in view["current_parameters"]["default"]
    assert view["name"]["default"] == "None"


# ----------------------------------------------------------------------- oneOf


def test_one_of_variants_are_merged() -> None:
    schema = {"description": "d", "oneOf": [obj(a=S, n=I), obj(b=I, n=N)]}
    merged = merge_one_of(schema)
    assert "oneOf" not in merged
    assert merged["description"] == "d"
    assert set(merged["properties"]) == {"a", "b", "n"}
    assert merged["properties"]["n"]["type"] == "number"
    assert _kind(schema) == "object"


def test_scalar_one_of_is_a_union() -> None:
    assert _kind({"oneOf": [S, I]}) == "union"
    assert merge_one_of({"oneOf": [S, I]})["type"] == ["string", "integer"]


def test_scalar_one_of_field_is_typed_as_a_union() -> None:
    assert _type("value", {"oneOf": [S, I]}) == "Union[str, int]"


def test_one_of_inside_a_model() -> None:
    mb = ModelBuilder({}, {})
    model = mb._define("server", "Thing", obj(detail={"oneOf": [obj(a=S), obj(b=S)]}), "x", [])
    assert model.fields[0].type_expr == "ThingDetail"
    assert set(mb.schemas[("server", "ThingDetail")]["properties"]) == {"a", "b"}


# ----------------------------------------------------------------------- fit_example


def test_fit_example_widens_a_contradicted_node() -> None:
    schema = obj(value_detail=S, name=S)
    fitted = fit_example(schema, {"value_detail": {"name": "Afghanistan"}, "name": "x"})
    assert fitted is not schema
    assert fitted["properties"]["value_detail"] == ANY
    assert fitted["properties"]["name"] is schema["properties"]["name"]
    assert schema["properties"]["value_detail"] == S  # the input is not mutated


def test_fit_example_keeps_a_matching_schema_identical() -> None:
    schema = obj(id=I, name=S, tags=arr(S), on=B, price=N)
    example = {"id": 1, "name": "a", "tags": ["x"], "on": True, "price": 1.5, "extra": 1}
    assert fit_example(schema, example) is schema


@pytest.mark.parametrize(
    ("schema", "value"),
    [
        (S, 5),  # numbers are accepted where the spec says string
        (I, 5.0),
        (I, True),
        (N, 3),
        (B, 1),
        ({"type": ["string", "integer"]}, "x"),
        (S, None),  # null fits anything (every field is Optional)
        ({}, {"a": 1}),
        (ANY, [1]),
    ],
)
def test_fit_example_accepts(schema: Any, value: Any) -> None:
    assert fit_example(schema, value) is schema


@pytest.mark.parametrize(
    ("schema", "value"),
    [
        (I, "5"),
        (I, 1.5),
        (N, "1.5"),
        (B, "yes"),
        (S, {"a": 1}),
        (S, [1]),
        (obj(a=S), "text"),
        (arr(S), {"a": 1}),
        ({"type": ["integer", "boolean"]}, "x"),
    ],
)
def test_fit_example_widens(schema: Any, value: Any) -> None:
    assert fit_example(schema, value) == ANY


def test_fit_example_on_array_items() -> None:
    schema = arr(obj(value_detail=S))
    fitted = fit_example(schema, [{"value_detail": None}, {"value_detail": {"name": "x"}}])
    assert fitted["items"]["properties"]["value_detail"] == ANY
    assert fitted["type"] == "array"


def test_fit_example_is_applied_when_collecting() -> None:
    op = make_op(
        "cdn_get_rule",
        "GET",
        "/rules/{id}",
        product="cdn",
        shape_path=("data",),
        schema=obj(data=obj(value_detail=S)),
        example={"data": {"value_detail": {"name": "x"}}},
        namespace="firewall",
        method_name="get_rule",
    )
    mb = ModelBuilder({}, {})
    mb.collect([op])
    assert op.return_model == "FirewallRule"
    mb.expand()
    assert mb.models[("cdn", "FirewallRule")].fields[0].type_expr == "Any"


# ----------------------------------------------------------------------- candidate names


@pytest.mark.parametrize(
    ("product", "ns", "method", "http", "kind", "expected"),
    [
        ("server", "vms", "list", "GET", "list", "Vm"),
        ("server", "vms", "get", "GET", "object", "Vm"),
        ("server", "vms", "create", "POST", "object", "Vm"),
        ("server", "vms", "update", "PUT", "object", "Vm"),
        ("server", "vms", "list_backups", "GET", "list", "VmBackup"),
        ("server", "vms", "get_daily_traffic_usage", "GET", "object", "VmDailyTrafficUsage"),
        ("cdn", "firewall", "list_rules", "GET", "list", "FirewallRule"),
        ("cdn", "firewall", "get_rule", "GET", "object", "FirewallRule"),
        ("server", "vm_actions", "reset_password", "POST", "object", "VmActionResetPasswordResult"),
        ("cdn", "zones", "list", "GET", "list", "Zone"),
        ("domain", "", "list", "GET", "list", "Domain"),
        ("server", "sizes", "list", "GET", "list", "Size"),
    ],
)
def test_candidate_name(
    product: str, ns: str, method: str, http: str, kind: str, expected: str
) -> None:
    op = make_op(
        f"{product}_x", http, "/x", product=product, kind=kind, namespace=ns, method_name=method
    )
    assert candidate_name(op, {"models": {"cdn.zones": "Zone"}}) == expected


# ----------------------------------------------------------------------- the vendored spec

RESERVED = {"copy", "dict", "json", "schema", "validate", "construct", "fields"}


def test_real_field_names_are_safe_and_aliased() -> None:
    models = generated().models.models
    assert models
    aliased = 0
    for (product, name), model in models.items():
        for f in model.fields:
            where = f"{product}.{name}.{f.wire}"
            assert f.name.isidentifier() and not keyword.iskeyword(f.name), where
            assert not f.name.startswith("model_") and f.name not in RESERVED, where
            assert f.aliased == (f.name != f.wire), where
            aliased += f.aliased
    assert aliased > 0


def test_real_models_follow_the_design_examples() -> None:
    models = generated().models.models
    for key in [
        ("server", "Vm"),
        ("server", "VmImage"),
        ("server", "VmNetworks"),
        ("server", "VmNetworksV4"),
        ("server", "VmBackup"),
        ("server", "VmDailyTrafficUsage"),
        ("cdn", "Zone"),
        ("cdn", "DnsRecord"),
        ("cdn", "FirewallRule"),
        ("hosting", "EmailAccount"),
        ("paas", "Application"),
    ]:
        assert key in models, key
    firewall_rule = {f.name: f.type_expr for f in models[("cdn", "FirewallRule")].fields}
    assert firewall_rule["value_detail"] == "Any"  # widened by fit_example
    vm = {f.name: f.type_expr for f in models[("server", "Vm")].fields}
    assert vm["id"] == "Union[str, int]"  # overrides.toml [fields]
    assert vm["networks"] == "VmNetworks"
