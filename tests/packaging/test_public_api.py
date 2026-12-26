"""The public surface of ``parspack`` (DESIGN.md sections 6.6 and 7.4)."""

from __future__ import annotations

import importlib.metadata
import re
from pathlib import Path

import pytest

import parspack

CORE = [
    "Parspack",
    "AsyncParspack",
    "APIResponse",
    "Page",
    "Paginator",
    "AsyncPaginator",
    "Ack",
    "Operation",
    "OPERATIONS",
    "RequestOptions",
    "ClientConfig",
    "__version__",
]

# Section 7.4: (exception, its direct parent)
EXCEPTIONS = [
    ("ParspackError", "Exception"),
    ("ConfigError", "ParspackError"),
    ("MissingTokenError", "ConfigError"),
    ("InvalidRequestError", "ParspackError"),
    ("SafetyError", "ParspackError"),
    ("APIConnectionError", "ParspackError"),
    ("APITimeoutError", "APIConnectionError"),
    ("APIError", "ParspackError"),
    ("BadRequestError", "APIError"),
    ("AuthenticationError", "APIError"),
    ("PermissionDeniedError", "APIError"),
    ("PlanLimitError", "PermissionDeniedError"),
    ("NotFoundError", "APIError"),
    ("ConflictError", "APIError"),
    ("ValidationError", "APIError"),
    ("RateLimitError", "APIError"),
    ("ServerError", "APIError"),
    ("ResponseValidationError", "ParspackError"),
    ("ActionFailedError", "ParspackError"),
    ("WaitTimeoutError", "ParspackError"),
    ("LookupFailedError", "ParspackError"),
    ("AmbiguousMatchError", "LookupFailedError"),
    ("PartialFailureError", "ParspackError"),
]


@pytest.mark.parametrize("name", [*CORE, *(e for e, _ in EXCEPTIONS)])
def test_exported(name: str) -> None:
    assert name in parspack.__all__
    assert getattr(parspack, name) is not None


def test_all_resolves() -> None:
    for name in parspack.__all__:
        assert hasattr(parspack, name), name
    assert len(parspack.__all__) == len(set(parspack.__all__))


@pytest.mark.parametrize(("name", "parent"), EXCEPTIONS)
def test_exception_hierarchy(name: str, parent: str) -> None:
    cls = getattr(parspack, name)
    base = Exception if parent == "Exception" else getattr(parspack, parent)
    assert isinstance(cls, type)
    assert issubclass(cls, base)
    assert issubclass(cls, parspack.ParspackError) or cls is parspack.ParspackError


def test_invalid_request_error_is_a_value_error() -> None:
    assert issubclass(parspack.InvalidRequestError, ValueError)


def test_validation_error_is_not_pydantics() -> None:
    import pydantic

    assert parspack.ValidationError is not pydantic.ValidationError
    assert not issubclass(parspack.ValidationError, pydantic.ValidationError)


def test_version() -> None:
    version = parspack.__version__
    assert isinstance(version, str)
    assert re.fullmatch(r"\d+\.\d+\.\d+((a|b|rc)\d+)?(\.post\d+)?(\.dev\d+)?", version)
    try:
        installed = importlib.metadata.version("parspack")
    except importlib.metadata.PackageNotFoundError:  # pragma: no cover - not installed
        return
    assert installed == version


def test_py_typed_is_shipped() -> None:
    package_dir = Path(parspack.__file__).resolve().parent
    assert (package_dir / "py.typed").is_file()


def test_operations_catalog() -> None:
    assert len(parspack.OPERATIONS) == 490
    op = parspack.OPERATIONS["server_list_all_vms"]
    assert isinstance(op, parspack.Operation)
    assert op.sdk_path == "server.vms.list"
    assert not hasattr(parspack.Parspack.operations, "__setitem__")
    assert dict(parspack.Parspack.operations) == dict(parspack.OPERATIONS)


def test_operations_is_read_only() -> None:
    assert not hasattr(parspack.OPERATIONS, "__setitem__")
