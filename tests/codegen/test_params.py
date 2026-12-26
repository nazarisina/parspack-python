"""Parameters (DESIGN.md section 5.4): Python names, type expressions, mirrors, order."""

from __future__ import annotations

import re
from typing import Any, Dict, List

import pytest

from codegen.emit import signature
from codegen.load import GeneratorError
from codegen.params import ParamTypes, build_params, entity_name, pascal, py_name, type_expr
from tests.codegen import generated, make_op, pipeline


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("applicationServiceKind", "application_service_kind"),
        ("cmsInstallation_uuid", "cms_installation_uuid"),
        ("template-slug", "template_slug"),
        ("from", "from_"),
        ("adminPassword", "admin_password"),
        ("type", "type"),
        ("id", "id"),
        ("per_page", "per_page"),
        ("HTTPServer", "http_server"),
        ("zone_uuid", "zone_uuid"),
        ("rule_items", "rule_items"),
        ("import", "import_"),
        ("a[b]", "a_b"),
    ],
)
def test_py_name(name: str, expected: str) -> None:
    assert py_name(name) == expected


def test_pascal_and_entity_name() -> None:
    assert pascal("create_backup_policy") == "CreateBackupPolicy"
    assert pascal("template-slug") == "TemplateSlug"
    assert entity_name("server", "vms", {}) == "Vm"
    assert entity_name("server", "ssh_keys", {}) == "SshKey"
    assert entity_name("cdn", "dns_records", {}) == "DnsRecord"
    assert entity_name("server", "sizes", {}) == "Size"
    assert entity_name("domain", "", {}) == "Domain"
    assert entity_name("cdn", "zones", {"models": {"cdn.zones": "Zone"}}) == "Zone"


# ----------------------------------------------------------------------- type expressions


def _t(schema: Any, name: str = "X", arg: str = "") -> str:
    return type_expr(schema, name=name, out=ParamTypes(), arg=arg)


@pytest.mark.parametrize(
    ("schema", "expected"),
    [
        ({"type": "string"}, "str"),
        ({"type": "integer"}, "int"),
        ({"type": "number"}, "float"),
        ({"type": "boolean"}, "bool"),
        ({"type": ["string", "integer"]}, "Union[str, int]"),
        ({"type": ["string", "null"]}, "str"),
        ({"type": ["integer", "number", "boolean"]}, "Union[int, float, bool]"),
        ({"type": "string", "enum": ["a", "b"]}, "Union[Literal['a', 'b'], str]"),
        ({"type": "integer", "enum": [1, 2, 2]}, "Union[Literal[1, 2], int]"),
        ({"type": "boolean", "enum": [True, False]}, "bool"),
        ({"type": "array", "items": {"type": "string"}}, "Sequence[str]"),
        ({"type": "array", "items": {"type": "integer"}}, "Sequence[int]"),
        ({"type": "array"}, "Sequence[Any]"),
        ({"type": "object"}, "Dict[str, Any]"),
        ({"type": "object", "properties": {}}, "Dict[str, Any]"),
        ({}, "Any"),
        ("not a schema", "Any"),
        ({"anyOf": [{"type": "string"}, {"type": "integer"}]}, "Union[str, int]"),
        ({"anyOf": [{"type": "string"}, {}]}, "Any"),
    ],
)
def test_type_expression(schema: Any, expected: str) -> None:
    assert _t(schema) == expected


def test_object_with_properties_is_a_typed_dict() -> None:
    out = ParamTypes()
    schema = {
        "type": "object",
        "required": ["day"],
        "properties": {
            "day": {"type": "string", "description": "Day  of\nthe week"},
            "hour": {"type": "integer"},
        },
    }
    assert type_expr(schema, name="VmCreateBackupPolicy", out=out) == "VmCreateBackupPolicy"
    td = out.typed_dicts["VmCreateBackupPolicy"]
    assert td.fields == [
        ("day", "str", True, "Day of the week"),
        ("hour", "int", False, ""),
    ]


def test_array_of_objects_is_a_sequence_of_item_typed_dicts() -> None:
    out = ParamTypes()
    schema = {
        "type": "array",
        "items": {"type": "object", "properties": {"content": {"type": "string"}}},
    }
    assert type_expr(schema, name="DnsRecordUpdateRecords", out=out) == (
        "Sequence[DnsRecordUpdateRecordsItem]"
    )
    assert out.typed_dicts["DnsRecordUpdateRecordsItem"].fields == [("content", "str", False, "")]


def test_typed_dict_keys_keep_their_wire_spelling() -> None:
    out = ParamTypes()
    schema = {"type": "object", "properties": {"template-slug": {"type": "string"}}}
    type_expr(schema, name="X", out=out)
    assert out.typed_dicts["X"].fields[0][0] == "template-slug"


def test_nesting_stops_at_depth_six() -> None:
    def nest(n: int) -> Dict[str, Any]:
        if n == 0:
            return {"type": "string"}
        return {"type": "object", "properties": {"k": nest(n - 1)}}

    out = ParamTypes()
    assert type_expr(nest(10), name="N", out=out) == "N"
    assert sorted(out.typed_dicts) == sorted("N" + "K" * i for i in range(6))
    assert out.typed_dicts["N" + "K" * 5].fields[0][1] == "Dict[str, Any]"


def test_rule_groups_use_the_shared_rule_item() -> None:
    out = ParamTypes()
    schema = {"type": "array", "items": {"type": "array", "items": {"type": "object"}}}
    assert type_expr(schema, name="X", out=out, arg="rule_items") == "Sequence[Sequence[RuleItem]]"
    assert out.uses_rule_item
    assert out.typed_dicts == {}


def test_typed_dict_name_clash_fails() -> None:
    out = ParamTypes()
    type_expr({"type": "object", "properties": {"a": {"type": "string"}}}, name="X", out=out)
    with pytest.raises(GeneratorError, match="TypedDict name clash"):
        type_expr({"type": "object", "properties": {"b": {"type": "string"}}}, name="X", out=out)


# ----------------------------------------------------------------------- build_params


def _param(name: str, where: str, required: bool, wire: str = "") -> Dict[str, Any]:
    return {"name": name, "wire": wire or name, "in": where, "required": required}


def _built(params: List[Dict[str, Any]], props: Dict[str, Any], path: str) -> Any:
    op = make_op(
        "server_do_thing",
        "POST",
        path,
        params=params,
        input_schema={"type": "object", "properties": props},
        namespace="vms",
        method_name="do_thing",
    )
    build_params(op, {}, {}, ParamTypes())
    return op


def test_signature_order() -> None:
    op = _built(
        [
            _param("namespace", "header", False),
            _param("optionalFlag", "query", False),
            _param("thing_id", "path", True),
            _param("required_name", "body", True),
            _param("vm_id", "path", True),
            _param("note", "body", False),
        ],
        {
            "namespace": {"type": "string"},
            "optionalFlag": {"type": "boolean"},
            "thing_id": {"type": "string"},
            "required_name": {"type": "string"},
            "vm_id": {"type": "integer"},
            "note": {"type": "string"},
        },
        "/v1/vms/{vm_id}/things/{thing_id}",
    )
    assert [p.py_name for p in op.params] == [
        "vm_id",
        "thing_id",
        "required_name",
        "optional_flag",
        "note",
        "namespace",
    ]
    by_name = {p.py_name: p for p in op.params}
    assert by_name["vm_id"].type_expr == "int"
    assert by_name["thing_id"].type_expr == "Union[str, int]"
    assert by_name["optional_flag"].wire == "optionalFlag"

    sig = signature(op)
    order = [
        "vm_id: int,",
        "thing_id: Union[str, int],",
        "*,",
        "required_name: str,",
        "optional_flag: Optional[bool] = None,",
        "note: Optional[str] = None,",
        "namespace: Optional[str] = None,",
        "request_options: Optional[RequestOptions] = None,",
    ]
    positions = [sig.index(part) for part in order]
    assert positions == sorted(positions)


def test_path_parameter_named_id_accepts_str_or_int() -> None:
    op = _built([_param("id", "path", True)], {"id": {"type": "string"}}, "/v1/vms/{id}")
    assert op.params[0].type_expr == "Union[str, int]"
    op = _built(
        [_param("zone_uuid", "path", True)], {"zone_uuid": {"type": "string"}}, "/z/{zone_uuid}"
    )
    assert op.params[0].type_expr == "str"


def test_object_parameter_typed_dict_is_named_after_namespace_and_method() -> None:
    out = ParamTypes()
    op = make_op(
        "server_do_thing",
        "POST",
        "/v1/vms",
        params=[_param("backup_policy", "body", False)],
        input_schema={
            "type": "object",
            "properties": {
                "backup_policy": {"type": "object", "properties": {"plan": {"type": "string"}}}
            },
        },
        namespace="vms",
        method_name="create",
    )
    build_params(op, {}, {}, out)
    assert op.params[0].type_expr == "VmCreateBackupPolicy"
    assert "VmCreateBackupPolicy" in out.typed_dicts


def test_duplicate_python_names_fail() -> None:
    with pytest.raises(GeneratorError, match="both map to"):
        _built(
            [_param("adminPassword", "body", True), _param("admin_password", "body", False)],
            {},
            "/v1/vms",
        )


def test_reserved_python_names_fail() -> None:
    with pytest.raises(GeneratorError, match="clashes with"):
        _built([_param("request_options", "body", False)], {}, "/v1/vms")


def test_param_override_replaces_the_type() -> None:
    op = make_op(
        "server_do_thing",
        "POST",
        "/v1/vms",
        params=[_param("size", "body", True)],
        input_schema={"type": "object", "properties": {"size": {"type": "string"}}},
        namespace="vms",
        method_name="do_thing",
    )
    build_params(op, {}, {"params": {"server_do_thing.size": "Union[str, int]"}}, ParamTypes())
    assert op.params[0].type_expr == "Union[str, int]"


def test_stale_param_override_fails() -> None:
    with pytest.raises(GeneratorError, match="unknown argument"):
        op = make_op(
            "server_do_thing",
            "POST",
            "/v1/vms",
            params=[_param("size", "body", True)],
            namespace="vms",
            method_name="do_thing",
        )
        build_params(op, {}, {"params": {"server_do_thing.color": "str"}}, ParamTypes())


# ----------------------------------------------------------------------- the vendored spec


def test_mirrors_are_not_parameters() -> None:
    generated()
    _, ops = pipeline()
    mirrored = [o for o in ops if o.cat.get("mirrors")]
    assert mirrored, "the pinned catalog has operations with mirrors"
    for o in mirrored:
        body_keys = {p.wire for p in o.params if p.location == "body"}
        for m in o.cat["mirrors"]:
            assert m["body"] not in body_keys, (o.id, m)
            assert any(p.location == "path" and m["path"] in (p.wire, p.name) for p in o.params), (
                o.id,
                m,
            )


def test_real_signatures_follow_the_order() -> None:
    generated()
    _, ops = pipeline()
    rank = {"path": 0, "required": 1, "optional": 2, "header": 3}
    for o in ops:
        kinds = [
            "path"
            if p.location == "path"
            else "header"
            if p.location == "header"
            else "required"
            if p.required
            else "optional"
            for p in o.params
        ]
        assert [rank[k] for k in kinds] == sorted(rank[k] for k in kinds), o.id
        order = re.findall(r"\{([^}]+)\}", o.path)
        wires = [p.wire for p in o.params if p.location == "path"]
        assert [w for w in wires if w in order] == [w for w in order if w in wires], o.id
        names = [p.py_name for p in o.params]
        assert len(names) == len(set(names)), o.id


def test_rule_items_arguments_use_rule_item() -> None:
    generated()
    _, ops = pipeline()
    rule_args = [p for o in ops for p in o.params if p.name == "rule_items"]
    assert len(rule_args) == 4
    assert {p.type_expr for p in rule_args} == {"Sequence[Sequence[RuleItem]]"}


def test_header_parameter_is_only_namespace() -> None:
    generated()
    _, ops = pipeline()
    headers = {p.py_name for o in ops for p in o.params if p.location == "header"}
    assert headers <= {"namespace"}
