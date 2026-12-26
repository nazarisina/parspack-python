"""Lenient pydantic models: a wrong spec-derived schema never fails a successful call."""

from __future__ import annotations

import threading
import types
import typing
from typing import Any, Dict, Optional, Set, Tuple, Type, TypeVar, Union

import pydantic
from pydantic import BaseModel, ConfigDict, TypeAdapter

from ._errors import ResponseValidationError
from ._logging import logger

__all__ = ["Ack", "ParspackModel", "parse_lenient"]

M = TypeVar("M", bound=BaseModel)


class ParspackModel(BaseModel):
    """Base class of every response model: all fields optional, unknown fields kept."""

    model_config = ConfigDict(
        extra="allow",
        populate_by_name=True,
        defer_build=True,
        coerce_numbers_to_str=True,
        arbitrary_types_allowed=False,
        protected_namespaces=(),
    )


class Ack(ParspackModel):
    """The result of an operation that returns a status message."""

    ok: bool = True
    """``True`` unless the envelope says otherwise (``success: false`` / ``status: "error"``)."""
    message: Optional[str] = None
    code: Optional[Union[str, int]] = None
    data: Any = None
    """The payload, when the body carries more than the envelope."""
    raw: Any = None
    """The full decoded body."""


_adapters: Dict[Any, TypeAdapter[Any]] = {}
_adapters_lock = threading.Lock()
_warned: Set[Tuple[str, str]] = set()


def _adapter(annotation: Any) -> TypeAdapter[Any]:
    try:
        return _adapters[annotation]
    except (KeyError, TypeError):
        pass
    adapter: TypeAdapter[Any] = TypeAdapter(annotation)
    try:
        with _adapters_lock:
            _adapters[annotation] = adapter
    except TypeError:  # pragma: no cover - unhashable annotation
        pass
    return adapter


def _strip_optional(annotation: Any) -> Any:
    origin = typing.get_origin(annotation)
    if _is_union(origin):
        args = [a for a in typing.get_args(annotation) if a is not type(None)]
        if len(args) == 1:
            return args[0]
    return annotation


def _model_class(annotation: Any) -> Optional[Type[BaseModel]]:
    inner = _strip_optional(annotation)
    if isinstance(inner, type) and issubclass(inner, BaseModel):
        return inner
    return None


def _list_item_model(annotation: Any) -> Optional[Type[BaseModel]]:
    inner = _strip_optional(annotation)
    if typing.get_origin(inner) in (list, typing.List):
        args = typing.get_args(inner)
        if args:
            return _model_class(args[0])
    return None


def _is_union(origin: Any) -> bool:
    return origin is Union or (hasattr(types, "UnionType") and origin is types.UnionType)


def _type_name(tp: Any) -> str:
    """A spelling of ``tp`` that is the same on every Python version.

    ``repr`` is not: ``Union[str, int]`` prints as ``str | int`` from 3.14 on, and ``X | Y``
    never printed as ``Union``. Unions are always written ``Union[...]`` here.
    """
    if tp is None or tp is type(None):
        return "None"
    if tp is Ellipsis:
        return "..."
    if isinstance(tp, list):  # the parameter list of a Callable
        return "[" + ", ".join(_type_name(a) for a in tp) + "]"
    origin = typing.get_origin(tp)
    args = typing.get_args(tp)
    if _is_union(origin):
        return "Union[" + ", ".join(_type_name(a) for a in args) + "]"
    if origin is None or not args:
        if isinstance(tp, type):
            return tp.__name__
        return str(tp).replace("typing_extensions.", "").replace("typing.", "")
    if origin is typing.Literal:
        return "Literal[" + ", ".join(repr(a) for a in args) + "]"
    if hasattr(tp, "__metadata__"):  # Annotated[X, ...] is described as X
        return _type_name(args[0])
    head = getattr(tp, "_name", None)  # "List" for typing.List[int]; absent on list[int]
    if not isinstance(head, str):
        head = getattr(origin, "__name__", None)
    if not isinstance(head, str):
        head = str(origin).replace("typing_extensions.", "").replace("typing.", "")
    return head + "[" + ", ".join(_type_name(a) for a in args) + "]"


def _describe(annotation: Any) -> str:
    return _type_name(_strip_optional(annotation))


def _warn_once(model: str, field: str, where: str, expected: str) -> None:
    key = (model, field)
    if key in _warned:
        return
    _warned.add(key)
    logger.warning(
        "response did not match the spec-derived model: %s (expected %s)", where, expected
    )


def _lenient(model: Type[M], data: Dict[str, Any], where: str) -> M:
    values: Dict[str, Any] = {}
    consumed: Set[str] = set()
    for name, info in model.model_fields.items():
        key = info.alias if info.alias is not None and info.alias in data else name
        if key not in data:
            continue
        consumed.add(key)
        raw = data[key]
        path = f"{where}.{name}"
        nested = _model_class(info.annotation)
        item_model = _list_item_model(info.annotation)
        if nested is not None and isinstance(raw, dict):
            values[name] = _lenient_or_fast(nested, raw, path)
            continue
        if item_model is not None and isinstance(raw, list):
            values[name] = [
                _lenient_or_fast(item_model, item, path) if isinstance(item, dict) else item
                for item in raw
            ]
            continue
        try:
            values[name] = _adapter(info.annotation).validate_python(raw)
        except pydantic.ValidationError:
            _warn_once(model.__name__, name, path, _describe(info.annotation))
            values[name] = raw
    extras = {k: v for k, v in data.items() if k not in consumed}
    obj = model.model_construct(**values)
    if extras:
        if obj.__pydantic_extra__ is None:  # pragma: no cover - extra="allow" always sets it
            object.__setattr__(obj, "__pydantic_extra__", {})
        extra = obj.__pydantic_extra__
        if extra is not None:
            extra.update(extras)
    object.__setattr__(obj, "__pydantic_fields_set__", set(values))
    return obj


def _lenient_or_fast(model: Type[M], data: Dict[str, Any], where: str) -> M:
    try:
        return model.model_validate(data)
    except pydantic.ValidationError:
        return _lenient(model, data, where)


def parse_lenient(
    model: Type[M],
    data: Any,
    *,
    strict: bool = False,
    where: Optional[str] = None,
) -> Any:
    """Validate ``data`` into ``model``; never fails unless ``strict``.

    1. ``model.model_validate(data)`` (the normal path).
    2. On a validation error: ``strict`` raises :class:`ResponseValidationError`; otherwise each
       field is validated alone and a value that does not fit is kept as received (one WARNING
       per model field per process).
    3. ``data`` that is not a dict is returned as is.
    """
    if not isinstance(data, dict):
        return data
    try:
        return model.model_validate(data)
    except pydantic.ValidationError as exc:
        if strict:
            locations = ", ".join(
                ".".join(str(p) for p in err["loc"]) or "(root)" for err in exc.errors()[:10]
            )
            label = where or model.__name__
            raise ResponseValidationError(
                f"{label}: response did not match the model {model.__name__} at {locations}",
                operation_id=where,
                errors=exc.errors(include_url=False, include_input=False),
            ) from None
        return _lenient(model, data, model.__name__)
