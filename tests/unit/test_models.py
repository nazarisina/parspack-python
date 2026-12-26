"""Lenient response models (DESIGN.md 7.5; 9.2 "models")."""

from __future__ import annotations

import logging
import sys
from typing import Annotated, Any, Callable, Dict, List, Literal, Optional, Tuple, Union

import httpx
import pytest
import respx
from pydantic import Field, model_validator

from parspack import Ack, AsyncParspack, Parspack, ResponseValidationError, _models
from parspack._models import (
    ParspackModel,
    _describe,
    _list_item_model,
    _model_class,
    _strip_optional,
    parse_lenient,
)
from parspack.types.domain.pricing import PricingTldCom
from parspack.types.server.vms import Vm

VMS = "https://my.parspack.com/cserver/api/public/v1/vms"
PREFIX = "response did not match the spec-derived model: "


class Inner(ParspackModel):
    count: Optional[int] = None
    label: Optional[str] = None


class Outer(ParspackModel):
    id: Optional[int] = None
    name: Optional[str] = None
    inner: Optional[Inner] = None
    items: Optional[List[Inner]] = None
    tags: Optional[List[int]] = None
    alias_field: Optional[int] = Field(default=None, alias="Alias-Field")
    scores: Optional[Dict[str, int]] = None


class Picky(ParspackModel):
    value: Optional[int] = None

    @model_validator(mode="after")
    def refuse(self) -> Picky:
        raise ValueError("never valid")


@pytest.fixture(autouse=True)
def fresh_warnings(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    """The once-per-process warning set starts empty in every test."""
    monkeypatch.setattr(_models, "_warned", set())
    caplog.set_level(logging.WARNING, logger="parspack")


def warnings_of(caplog: pytest.LogCaptureFixture) -> List[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.name == "parspack" and r.levelno == logging.WARNING
    ]


# --------------------------------------------------------------------------- fast path


def test_fast_path(caplog: pytest.LogCaptureFixture) -> None:
    obj = parse_lenient(Outer, {"id": "5", "name": 123, "inner": {"count": "2"}, "extra": [1]})
    assert isinstance(obj, Outer)
    assert obj.id == 5
    assert obj.name == "123"  # coerce_numbers_to_str
    assert isinstance(obj.inner, Inner) and obj.inner.count == 2
    assert obj.model_extra == {"extra": [1]}
    assert warnings_of(caplog) == []


@pytest.mark.parametrize("data", [None, "text", 5, [1, 2], [{"id": 1}]])
def test_non_dict_is_returned_as_is(data: Any) -> None:
    assert parse_lenient(Outer, data) is data
    assert parse_lenient(Outer, data, strict=True) is data


def test_model_config() -> None:
    config = ParspackModel.model_config
    assert config["extra"] == "allow"
    assert config["populate_by_name"] is True
    assert config["defer_build"] is True
    assert config["coerce_numbers_to_str"] is True
    assert config["arbitrary_types_allowed"] is False


def test_ack_defaults() -> None:
    ack = Ack()
    assert (ack.ok, ack.message, ack.code, ack.data, ack.raw) == (True, None, None, None, None)


# --------------------------------------------------------------------------- lenient path


def test_mismatch_keeps_raw_value_logs_once_and_does_not_raise(
    caplog: pytest.LogCaptureFixture,
) -> None:
    obj = parse_lenient(Outer, {"id": "abc", "name": "ok", "extra": 1}, where="op_id")
    assert isinstance(obj, Outer)
    assert obj.id == "abc"
    assert obj.name == "ok"
    assert obj.model_extra == {"extra": 1}
    assert obj.model_fields_set == {"id", "name"}
    assert warnings_of(caplog) == [PREFIX + "Outer.id (expected int)"]

    parse_lenient(Outer, {"id": "again"})
    assert len(warnings_of(caplog)) == 1  # once per (model, field) per process

    parse_lenient(Outer, {"tags": ["x"]})
    assert warnings_of(caplog)[1:] == [PREFIX + "Outer.tags (expected List[int])"]


def test_nested_model_mismatch(caplog: pytest.LogCaptureFixture) -> None:
    obj = parse_lenient(Outer, {"inner": {"count": "many", "label": "l"}, "id": 1})
    assert isinstance(obj.inner, Inner)
    assert obj.inner.count == "many"
    assert obj.inner.label == "l"
    assert obj.id == 1
    assert warnings_of(caplog) == [PREFIX + "Outer.inner.count (expected int)"]


def test_nested_valid_model_while_sibling_invalid() -> None:
    obj = parse_lenient(Outer, {"inner": {"count": "3"}, "id": "bad"})
    assert isinstance(obj.inner, Inner) and obj.inner.count == 3
    assert obj.id == "bad"


def test_list_of_models_mismatch(caplog: pytest.LogCaptureFixture) -> None:
    obj = parse_lenient(Outer, {"items": [{"count": "bad"}, {"count": 2}, "not a dict"]})
    assert obj.items is not None
    first, second, third = obj.items
    assert isinstance(first, Inner) and first.count == "bad"
    assert isinstance(second, Inner) and second.count == 2
    assert third == "not a dict"
    assert warnings_of(caplog) == [PREFIX + "Outer.items.count (expected int)"]


def test_nested_model_with_non_dict_value(caplog: pytest.LogCaptureFixture) -> None:
    obj = parse_lenient(Outer, {"inner": "gone", "items": "nope"})
    assert obj.inner == "gone"
    assert obj.items == "nope"
    first, second = warnings_of(caplog)
    assert first == PREFIX + "Outer.inner (expected Inner)"
    assert second.startswith(PREFIX + "Outer.items (expected List[")
    assert second.endswith("Inner])")


def test_lenient_extras_and_aliases() -> None:
    obj = parse_lenient(Outer, {"Alias-Field": "7", "id": "bad", "unknown": {"a": 1}})
    assert obj.alias_field == 7
    assert obj.id == "bad"
    assert obj.model_extra == {"unknown": {"a": 1}}
    by_name = parse_lenient(Outer, {"alias_field": 8, "id": "bad"})
    assert by_name.alias_field == 8
    assert by_name.model_extra == {}


def test_model_level_validator_failure_constructs_without_raising() -> None:
    obj = parse_lenient(Picky, {"value": "3", "x": 1})
    assert isinstance(obj, Picky)
    assert obj.value == 3
    assert obj.model_extra == {"x": 1}


# --------------------------------------------------------------------------- aliases & maps


def test_aliases_fast_path() -> None:
    assert parse_lenient(Outer, {"Alias-Field": "3"}).alias_field == 3
    assert parse_lenient(Outer, {"alias_field": 4}).alias_field == 4
    obj = parse_lenient(PricingTldCom, {"register": {"1": 10}})
    assert obj.register_ == {"1": "10"}
    assert obj.model_dump(by_alias=True, exclude_none=True) == {"register": {"1": "10"}}


def test_numeric_key_maps() -> None:
    obj = parse_lenient(Outer, {"scores": {"1": "10", "2": 20}})
    assert obj.scores == {"1": 10, "2": 20}
    obj = parse_lenient(PricingTldCom, {"register": {"1": 10.5, "2": "20"}, "renew": {"1": 3}})
    assert obj.register_ == {"1": "10.5", "2": "20"}
    assert obj.renew == {"1": "3"}


def test_numeric_key_map_mismatch_keeps_raw(caplog: pytest.LogCaptureFixture) -> None:
    obj = parse_lenient(Outer, {"scores": {"1": "ten"}, "id": 1})
    assert obj.scores == {"1": "ten"}
    assert obj.id == 1
    assert warnings_of(caplog) == [PREFIX + "Outer.scores (expected Dict[str, int])"]


# --------------------------------------------------------------------------- strict


def test_strict_raises_response_validation_error(caplog: pytest.LogCaptureFixture) -> None:
    with pytest.raises(ResponseValidationError) as info:
        parse_lenient(Outer, {"id": "abc", "inner": {"count": "x"}}, strict=True, where="t_op")
    err = info.value
    assert str(err) == "t_op: response did not match the model Outer at id, inner.count"
    assert err.operation_id == "t_op"
    assert isinstance(err.errors, list) and len(err.errors) == 2
    assert all("input" not in e and "url" not in e for e in err.errors)
    assert err.__cause__ is None
    assert warnings_of(caplog) == []


def test_strict_without_where_and_root_errors() -> None:
    with pytest.raises(ResponseValidationError) as info:
        parse_lenient(Picky, {}, strict=True)
    assert str(info.value) == "Picky: response did not match the model Picky at (root)"
    assert info.value.operation_id is None


def test_strict_lists_at_most_ten_locations() -> None:
    class Many(ParspackModel):
        a0: Optional[int] = None
        a1: Optional[int] = None
        a2: Optional[int] = None
        a3: Optional[int] = None
        a4: Optional[int] = None
        a5: Optional[int] = None
        a6: Optional[int] = None
        a7: Optional[int] = None
        a8: Optional[int] = None
        a9: Optional[int] = None
        a10: Optional[int] = None

    with pytest.raises(ResponseValidationError) as info:
        parse_lenient(Many, {f"a{i}": "x" for i in range(11)}, strict=True)
    assert "a9" in str(info.value) and "a10" not in str(info.value)
    assert len(info.value.errors) == 11


# --------------------------------------------------------------------------- annotation helpers


def test_annotation_helpers() -> None:
    assert _strip_optional(Optional[int]) is int
    # only a single-type Optional is unwrapped
    assert _strip_optional(Optional[Union[int, str]]) == Optional[Union[int, str]]
    assert _strip_optional(int) is int
    assert _model_class(Optional[Inner]) is Inner
    assert _model_class(Optional[int]) is None
    assert _model_class(Inner) is Inner
    assert _list_item_model(Optional[List[Inner]]) is Inner
    assert _list_item_model(List[int]) is None
    assert _list_item_model(list) is None
    assert _list_item_model(List) is None  # bare List: no item type
    assert _list_item_model(Optional[int]) is None
    assert _describe(Optional[int]) == "int"
    assert _describe(Union[str, int]) == "Union[str, int]"
    assert _describe(Optional[Union[str, int]]) == "Union[str, int, None]"
    assert _describe(List[int]) == "List[int]"
    assert _describe(List[Union[str, int]]) == "List[Union[str, int]]"
    assert _describe(Dict[str, Optional[int]]) == "Dict[str, Union[int, None]]"
    assert _describe(Literal["a", 1]) == "Literal['a', 1]"
    assert _describe(Annotated[int, "meta"]) == "int"
    assert _describe(Tuple[int, ...]) == "Tuple[int, ...]"
    assert _describe(Callable[[int], str]) == "Callable[[int], str]"
    assert _describe(List) == "List"
    assert _describe(Any) == "Any"


@pytest.mark.skipif(sys.version_info < (3, 10), reason="PEP 604 unions")
def test_pep604_optional() -> None:
    annotation = eval("int | None")  # noqa: S307
    assert _strip_optional(annotation) is int
    assert _model_class(eval("Inner | None", {"Inner": Inner})) is Inner  # noqa: S307
    # The same spelling as typing.Union, whichever way the union was written.
    assert _describe(eval("str | int")) == "Union[str, int]"  # noqa: S307
    assert _describe(eval("list[str | int] | None")) == "list[Union[str, int]]"  # noqa: S307


# --------------------------------------------------------------------------- through the clients


VM_BODY = {"vms": [{"id": 1, "name": "web", "memory": "lots", "vcpus": 2, "custom": True}]}


def test_client_lenient_by_default_and_strict_on_request(
    make_client: Callable[..., Parspack],
    respx_mock: respx.MockRouter,
    caplog: pytest.LogCaptureFixture,
) -> None:
    respx_mock.get(url__startswith=VMS).mock(return_value=httpx.Response(200, json=VM_BODY))
    client = make_client()
    vm = client.server.vms.list()[0]
    assert isinstance(vm, Vm)
    assert vm.memory == "lots"
    assert vm.vcpus == 2
    assert vm.model_extra == {"custom": True}
    assert warnings_of(caplog) == [PREFIX + "Vm.memory (expected int)"]

    with pytest.raises(ResponseValidationError, match=r"server_list_all_vms: .* at memory"):
        client.with_options(strict_models=True).server.vms.list()
    with pytest.raises(ResponseValidationError):
        make_client(strict_models=True).server.vms.list_iter().to_list()
    with pytest.raises(ResponseValidationError):
        make_client(strict_models=True).request("server_list_all_vms").parse()


async def test_async_client_strict_models(
    make_async_client: Callable[..., AsyncParspack], respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__startswith=VMS).mock(return_value=httpx.Response(200, json=VM_BODY))
    async with make_async_client(strict_models=True) as client:
        with pytest.raises(ResponseValidationError):
            await client.server.vms.list()
        with pytest.raises(ResponseValidationError):
            await client.server.vms.list_iter().to_list()
        lenient = client.with_options(strict_models=False)
        vms = await lenient.server.vms.list_iter().to_list()
    assert vms[0].memory == "lots"
