"""The safety gate (DESIGN.md 7.7, 9.2 "safety")."""

from __future__ import annotations

import dataclasses
from typing import Any, Callable, Dict

import pytest
import respx

from parspack import OPERATIONS, AsyncParspack, ConfigError, Parspack, SafetyError
from parspack._config import ClientConfig, resolve_config
from parspack._safety import call_risk, denied_by, gate, glob_to_regex
from tests.fake_api import CASES_BY_ID, FakeAPI
from tests.helpers._shared import fresh_fake

VM_ACTION = "server_initiate_a_vm_action"
RIP_ACTION = "server_initiate_a_reserved_ip_action"
DESTROY_VM = "server_destroy_an_existing_vm"
CREATE_VM = "server_create_a_new_vm"
LIST_VMS = "server_list_all_vms"

VM_DESTRUCTIVE = ["power_off", "restore", "rebuild", "password_reset", "disable_backups"]
VM_BILLABLE = ["enable_backups", "resize", "snapshot", "change_backup_policy"]


def _plain_write_id() -> str:
    for op in OPERATIONS.values():
        if (
            op.method == "POST"
            and op.product == "server"
            and not (op.read_only or op.destructive or op.billable or op.arg_gate)
            and not op.deprecated
        ):
            return op.id
    raise AssertionError("no plain write in the catalog")  # pragma: no cover


PLAIN_WRITE = _plain_write_id()
MUTATING_GETS = sorted(o.id for o in OPERATIONS.values() if o.method == "GET" and not o.read_only)


def args_of(op_id: str) -> Dict[str, Any]:
    return dict(CASES_BY_ID[op_id]["args"])


@pytest.fixture
def api(respx_mock: respx.MockRouter) -> FakeAPI:
    return fresh_fake(respx_mock)


def cfg(**kwargs: Any) -> ClientConfig:
    return resolve_config(token="t", environ={}, **kwargs)


# ----------------------------------------------------------------------- defaults


def test_catalog_counts_match_design() -> None:
    assert len(MUTATING_GETS) == 6
    assert sum(o.destructive for o in OPERATIONS.values()) == 71
    assert sum(o.billable for o in OPERATIONS.values()) == 31


def test_default_plain_write_passes(api: FakeAPI, make_client: Callable[..., Parspack]) -> None:
    client = make_client()
    client.request(PLAIN_WRITE, **args_of(PLAIN_WRITE))
    assert len(api.calls(PLAIN_WRITE)) == 1


@pytest.mark.parametrize(
    ("op_id", "reason"), [(DESTROY_VM, "destructive"), (CREATE_VM, "billable")]
)
def test_default_blocks_risky_before_any_request(
    op_id: str, reason: str, api: FakeAPI, make_client: Callable[..., Parspack]
) -> None:
    client = make_client()
    with pytest.raises(SafetyError) as info:
        client.request(op_id, **args_of(op_id))
    err = info.value
    assert err.reason == reason
    assert err.operation_id == op_id
    assert err.sdk_path == OPERATIONS[op_id].sdk_path
    assert err.risk[reason] is True
    assert f"allow_{'destructive' if reason == 'destructive' else 'billing'}=True" in str(err)
    assert "was not sent" in str(err)
    assert api.router.calls.call_count == 0


def test_destroy_message_matches_design() -> None:
    with pytest.raises(SafetyError) as info:
        gate(OPERATIONS[DESTROY_VM], {"id": "1"}, cfg())
    assert str(info.value).startswith(
        "server_destroy_an_existing_vm is destructive and was not sent. Pass "
        "allow_destructive=True to the client, or use client.with_options(allow_destructive=True)"
        " for this call."
    )


def test_gate_runs_before_credentials(api: FakeAPI, make_client: Callable[..., Parspack]) -> None:
    client = make_client(token=None, trust_env=False)
    with pytest.raises(SafetyError):
        client.request(DESTROY_VM, id="1")
    assert api.router.calls.call_count == 0


async def test_default_blocks_async(
    api: FakeAPI, make_async_client: Callable[..., AsyncParspack]
) -> None:
    async with make_async_client() as client:
        with pytest.raises(SafetyError):
            await client.server.vms.delete("1")
        denied = client.with_options(deny_operations=["server.vms.*"])
        with pytest.raises(SafetyError):
            denied.server.vms.list_iter()  # plain function: gated at the call site
        with pytest.raises(SafetyError):
            denied.paginate(LIST_VMS)
    assert api.router.calls.call_count == 0


# ----------------------------------------------------------------------- options


def test_allow_destructive_and_billing(api: FakeAPI, make_client: Callable[..., Parspack]) -> None:
    client = make_client(allow_destructive=True, allow_billing=True)
    client.request(DESTROY_VM, id="1")
    client.request(CREATE_VM, **args_of(CREATE_VM))
    assert len(api.calls(DESTROY_VM)) == 1
    assert len(api.calls(CREATE_VM)) == 1


def test_allow_destructive_does_not_allow_billing() -> None:
    config = cfg(allow_destructive=True)
    with pytest.raises(SafetyError) as info:
        gate(OPERATIONS[CREATE_VM], {}, config)
    assert info.value.reason == "billable"
    assert gate(OPERATIONS[DESTROY_VM], {}, config)["destructive"] is True


def test_read_only_blocks_writes_allows_reads(
    api: FakeAPI, make_client: Callable[..., Parspack]
) -> None:
    client = make_client(read_only=True, allow_destructive=True, allow_billing=True)
    client.request(LIST_VMS)
    with pytest.raises(SafetyError) as info:
        client.request(PLAIN_WRITE, **args_of(PLAIN_WRITE))
    assert info.value.reason == "read_only"
    assert "is not read-only" in str(info.value)
    assert len(api.calls(PLAIN_WRITE)) == 0


@pytest.mark.parametrize("op_id", MUTATING_GETS)
def test_mutating_gets_blocked_by_read_only(op_id: str) -> None:
    op = OPERATIONS[op_id]
    with pytest.raises(SafetyError) as info:
        gate(op, args_of(op_id), cfg(read_only=True, allow_destructive=True, allow_billing=True))
    assert info.value.reason == "read_only"
    assert "has side effects despite being a GET" in str(info.value)


@pytest.mark.parametrize(
    "pattern",
    [
        DESTROY_VM,
        "server_destroy_*",
        "SERVER_DESTROY_AN_EXISTING_VM",
        "server.vms.delete",
        "server.vms.*",
        "Server.VMs.Del?te",
        "*",
        "  server.vms.delete  ",
    ],
)
def test_deny_globs_on_id_and_sdk_path(pattern: str) -> None:
    config = cfg(deny_operations=[pattern], allow_destructive=True)
    with pytest.raises(SafetyError) as info:
        gate(OPERATIONS[DESTROY_VM], {"id": "1"}, config)
    assert info.value.reason == "denied"
    assert "deny_operations" in str(info.value)


@pytest.mark.parametrize("pattern", ["server.vms.get", "server_destroy", "cdn.*", "server.vms.?"])
def test_deny_non_matching(pattern: str) -> None:
    config = cfg(deny_operations=[pattern], allow_destructive=True)
    assert gate(OPERATIONS[DESTROY_VM], {"id": "1"}, config)["destructive"] is True


def test_deny_blocks_reads_and_paginators(
    api: FakeAPI, make_client: Callable[..., Parspack]
) -> None:
    client = make_client(deny_operations=["server.vms.list"])
    with pytest.raises(SafetyError):
        client.server.vms.list()
    with pytest.raises(SafetyError):
        client.server.vms.list_iter()  # at call time, before iterating
    with pytest.raises(SafetyError):
        client.paginate("server.vms.list")
    assert api.router.calls.call_count == 0


@pytest.mark.parametrize("bad", ["server vms", "server/vms", "a-b", "x;y", "[abc]"])
def test_invalid_deny_pattern_raises_config_error(bad: str) -> None:
    with pytest.raises(ConfigError):
        Parspack(token="t", deny_operations=[bad], trust_env=False)


def test_deny_patterns_lowered_deduplicated() -> None:
    config = cfg(deny_operations=["A_*", "a_*", "", "  ", "b.c"])
    assert config.deny_operations == ("a_*", "b.c")


def test_products_option(api: FakeAPI, make_client: Callable[..., Parspack]) -> None:
    client = make_client(products=["cdn"])
    with pytest.raises(SafetyError) as info:
        client.request(LIST_VMS)
    assert info.value.reason == "product_disabled"
    assert "server" in str(info.value)
    client.request("cdn_get_service_list")
    assert api.router.calls.call_count == 1


@pytest.mark.parametrize("products", ["server", ["server", "nope"]])
def test_products_invalid(products: Any) -> None:
    with pytest.raises(ConfigError):
        cfg(products=products)


def test_products_normalised_and_ordered() -> None:
    assert cfg(products=[" CDN ", "server", ""]).products == ("server", "cdn")


# ----------------------------------------------------------------------- gate order


def _everything_op() -> Any:
    return dataclasses.replace(
        OPERATIONS[DESTROY_VM], read_only=False, destructive=True, billable=True
    )


@pytest.mark.parametrize(
    ("config_kwargs", "reason"),
    [
        ({"deny_operations": ["server.*"], "products": ["cdn"], "read_only": True}, "denied"),
        ({"products": ["cdn"], "read_only": True}, "product_disabled"),
        ({"read_only": True}, "read_only"),
        ({}, "destructive"),
        ({"allow_destructive": True}, "billable"),
    ],
)
def test_gate_order(config_kwargs: Dict[str, Any], reason: str) -> None:
    with pytest.raises(SafetyError) as info:
        gate(_everything_op(), {}, cfg(**config_kwargs))
    assert info.value.reason == reason


def test_gate_returns_risk_when_allowed() -> None:
    risk = gate(_everything_op(), {}, cfg(allow_destructive=True, allow_billing=True))
    assert risk == {"read_only": False, "destructive": True, "billable": True}


# ----------------------------------------------------------------------- argument gates


def _variants(value: str) -> list[str]:
    return [value, value.upper(), f"  {value} ", f"\t{value.title()}\n"]


@pytest.mark.parametrize("value", [v for d in VM_DESTRUCTIVE for v in _variants(d)])
def test_vm_action_destructive_values(value: str) -> None:
    op = OPERATIONS[VM_ACTION]
    assert call_risk(op, {"id": "1", "type": value}) == {
        "read_only": False,
        "destructive": True,
        "billable": False,
    }
    with pytest.raises(SafetyError) as info:
        gate(op, {"id": "1", "type": value}, cfg())
    assert info.value.reason == "destructive"
    assert f"(type={value!r})" in str(info.value)
    gate(op, {"id": "1", "type": value}, cfg(allow_destructive=True))


@pytest.mark.parametrize("value", [v for b in VM_BILLABLE for v in _variants(b)])
def test_vm_action_billable_values(value: str) -> None:
    op = OPERATIONS[VM_ACTION]
    assert call_risk(op, {"id": "1", "type": value})["billable"] is True
    with pytest.raises(SafetyError) as info:
        gate(op, {"id": "1", "type": value}, cfg(allow_destructive=True))
    assert info.value.reason == "billable"
    assert "(type=" in str(info.value)
    gate(op, {"id": "1", "type": value}, cfg(allow_billing=True))


@pytest.mark.parametrize("value", _variants("unassign"))
def test_reserved_ip_unassign_destructive(value: str) -> None:
    op = OPERATIONS[RIP_ACTION]
    with pytest.raises(SafetyError) as info:
        gate(op, {"reserved_ip": "1.2.3.4", "type": value}, cfg())
    assert info.value.reason == "destructive"


@pytest.mark.parametrize("args", [{"type": "reboot"}, {"type": "assign"}, {}, {"type": None}])
def test_ungated_values_pass(args: Dict[str, Any]) -> None:
    for op_id in (VM_ACTION, RIP_ACTION):
        risk = gate(OPERATIONS[op_id], args, cfg())
        assert risk["destructive"] is False and risk["billable"] is False


@pytest.mark.parametrize("value", [{"x": "power_off"}, ["power_off"]])
def test_container_values_ignored(value: Any) -> None:
    assert call_risk(OPERATIONS[VM_ACTION], {"type": value})["destructive"] is False


def test_arg_gate_through_typed_method(api: FakeAPI, make_client: Callable[..., Parspack]) -> None:
    client = make_client()
    with pytest.raises(SafetyError):
        client.server.vm_actions.create("1", type=" Power_Off ")
    with pytest.raises(SafetyError):
        client.server.vm_actions.create("1", type="resize")
    client.server.vm_actions.create("1", type="reboot")
    assert len(api.calls(VM_ACTION)) == 1


def test_arg_gate_lookup_by_catalog_and_python_name() -> None:
    base = OPERATIONS[RIP_ACTION]
    assert base.arg_gate is not None
    # Gate on the path parameter "reservedIp" (Python name "reserved_ip").
    op = dataclasses.replace(base, arg_gate=dataclasses.replace(base.arg_gate, arg="reservedIp"))
    assert call_risk(op, {"reservedIp": "UNASSIGN"})["destructive"] is True
    assert call_risk(op, {"reserved_ip": " unassign"})["destructive"] is True
    assert call_risk(op, {"other": "unassign"})["destructive"] is False
    undeclared = dataclasses.replace(base, arg_gate=dataclasses.replace(base.arg_gate, arg="zzz"))
    assert call_risk(undeclared, {"zzz": "unassign"})["destructive"] is True
    assert call_risk(undeclared, {"type": "unassign"})["destructive"] is False


def test_glob_helpers() -> None:
    assert glob_to_regex("a.b*").match("A.B.C")
    assert not glob_to_regex("a.b").match("aXb")
    assert glob_to_regex("a?c").match("abc")
    assert denied_by(["x", ""], ["y", "x*"]) == "x*"
    assert denied_by(["x"], []) is None


# ----------------------------------------------------------------------- environment


def env_cfg(env: Dict[str, str], **kwargs: Any) -> ClientConfig:
    return resolve_config(token="t", environ=env, **kwargs)


@pytest.mark.parametrize("value", ["true", "1", "YES", " on "])
def test_env_read_only_tightens(value: str) -> None:
    assert env_cfg({"PARSPACK_READ_ONLY": value}).read_only is True
    assert env_cfg({"PARSPACK_READ_ONLY": value}, read_only=False).read_only is True


@pytest.mark.parametrize("value", ["false", "0", "No", "off", ""])
def test_env_false_values(value: str) -> None:
    config = env_cfg({"PARSPACK_READ_ONLY": value, "PARSPACK_ALLOW_DESTRUCTIVE": value})
    assert config.read_only is False
    assert config.allow_destructive is False
    assert env_cfg({"PARSPACK_READ_ONLY": value}, read_only=True).read_only is True


@pytest.mark.parametrize(
    "name", ["PARSPACK_READ_ONLY", "PARSPACK_ALLOW_DESTRUCTIVE", "PARSPACK_ALLOW_BILLING"]
)
def test_env_bool_invalid(name: str) -> None:
    with pytest.raises(ConfigError, match=name):
        env_cfg({name: "maybe"})


@pytest.mark.parametrize(
    ("option", "env_name"),
    [
        ("allow_destructive", "PARSPACK_ALLOW_DESTRUCTIVE"),
        ("allow_billing", "PARSPACK_ALLOW_BILLING"),
    ],
)
def test_env_loosens_only_when_code_did_not_decide(option: str, env_name: str) -> None:
    assert getattr(env_cfg({env_name: "true"}), option) is True
    assert getattr(env_cfg({env_name: "true"}, **{option: False}), option) is False
    assert getattr(env_cfg({env_name: "false"}, **{option: True}), option) is True
    assert getattr(env_cfg({}), option) is False


def test_env_deny_is_union() -> None:
    config = env_cfg(
        {"PARSPACK_DENY_OPERATIONS": "cdn.*, Server_Destroy_* ,,a.b"},
        deny_operations=["a.b", "x_y"],
    )
    assert config.deny_operations == ("a.b", "x_y", "cdn.*", "server_destroy_*")


def test_env_deny_invalid() -> None:
    with pytest.raises(ConfigError):
        env_cfg({"PARSPACK_DENY_OPERATIONS": "bad pattern"})


def test_env_products_intersection() -> None:
    assert env_cfg({"PARSPACK_PRODUCTS": "cdn,ssl"}).products == ("cdn", "ssl")
    assert env_cfg({"PARSPACK_PRODUCTS": "cdn, ssl"}, products=["ssl", "server"]).products == (
        "ssl",
    )
    assert env_cfg({"PARSPACK_PRODUCTS": "  "}, products=["paas"]).products == ("paas",)
    with pytest.raises(ConfigError, match="PARSPACK_PRODUCTS"):
        env_cfg({"PARSPACK_PRODUCTS": "cdn,bogus"})


def test_trust_env_false_ignores_safety_env() -> None:
    env = {
        "PARSPACK_READ_ONLY": "true",
        "PARSPACK_ALLOW_DESTRUCTIVE": "true",
        "PARSPACK_DENY_OPERATIONS": "*",
        "PARSPACK_PRODUCTS": "cdn",
    }
    config = resolve_config(token="t", environ=env, trust_env=False)
    assert config.read_only is False
    assert config.allow_destructive is False
    assert config.deny_operations == ()
    assert config.products == ("server", "cdn", "ssl", "domain", "hosting", "paas")


def test_process_environment_used_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PARSPACK_READ_ONLY", "1")
    client = Parspack(token="t")
    assert client.config.read_only is True


# ----------------------------------------------------------------------- with_options


def test_with_options_enables_one_call(api: FakeAPI, make_client: Callable[..., Parspack]) -> None:
    client = make_client()
    client.with_options(allow_destructive=True).server.vms.delete("1")
    with pytest.raises(SafetyError):
        client.server.vms.delete("1")
    assert len(api.calls(DESTROY_VM)) == 1
    billing = client.with_options(allow_billing=True)
    assert billing.config.allow_billing is True
    assert client.config.allow_billing is False


def test_with_options_keeps_env_read_only_and_deny(make_client: Callable[..., Parspack]) -> None:
    env = {"PARSPACK_READ_ONLY": "true", "PARSPACK_DENY_OPERATIONS": "cdn.*"}
    client = make_client(_environ=env)
    derived = client.with_options(read_only=False, deny_operations=["ssl.*", "CDN.*"])
    assert derived.config.read_only is True
    assert derived.config.deny_operations == ("ssl.*", "cdn.*")
    loose = make_client(_environ=env, trust_env=False).with_options(
        read_only=False, deny_operations=None
    )
    assert loose.config.read_only is False
    assert loose.config.deny_operations == ()


def test_with_options_can_tighten(make_client: Callable[..., Parspack]) -> None:
    client = make_client(allow_destructive=True)
    derived = client.with_options(read_only=True, allow_destructive=False)
    assert derived.config.read_only is True
    assert derived.config.allow_destructive is False
    with pytest.raises(SafetyError):
        gate(OPERATIONS[DESTROY_VM], {}, derived.config)


def test_with_options_invalid_deny(make_client: Callable[..., Parspack]) -> None:
    with pytest.raises(ConfigError):
        make_client().with_options(deny_operations=["no spaces"])
