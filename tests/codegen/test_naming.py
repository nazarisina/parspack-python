"""Naming (DESIGN.md sections 5.2, 5.3 and the worked examples of 5.6)."""

from __future__ import annotations

import ast
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pytest

from codegen.emit import environment
from codegen.load import CONFIG_DIR, GeneratorError
from codegen.naming import (
    aliases_for,
    base_of,
    check_lock,
    entities,
    last_static,
    method_name,
    name_operations,
    root_path,
    sing,
    strip_entity,
)
from tests.codegen import make_op, ops_by_id, pipeline

# ----------------------------------------------------------------------- 5.6 worked examples

# (number, operation id, SDK path, rule that decided, has an ``_iter`` twin)
WORKED: List[Tuple[str, str, str, str, Optional[bool]]] = [
    ("1", "server_list_all_vms", "server.vms.list", "path", True),
    ("2", "server_retrieve_an_existing_vm", "server.vms.get", "path", False),
    ("3", "server_destroy_an_existing_vm", "server.vms.delete", "path", False),
    ("4", "server_list_backups_for_a_vm", "server.vms.list_backups", "words", True),
    ("5", "server_initiate_a_vm_action", "server.vm_actions.create", "path", False),
    ("6", "server_list_of_all_firewalls_for_a_user", "server.firewalls.list", "path", None),
    ("7", "server_add_vms_to_a_firewall", "server.firewalls.add_vms", "words", False),
    ("8", "server_create_new_reserved_ip", "server.reserved_ips.create", "path", False),
    ("9", "cdn_get_service_list", "cdn.zones.list", "path", None),
    ("10", "cdn_index_dns_record", "cdn.dns_records.list", "path", None),
    ("11", "cdn_update_dns_record", "cdn.dns_records.update", "path", False),
    ("12", "cdn_index_ddos_action", "cdn.firewall.get_ddos_action", "words", False),
    ("13", "cdn_show_firewall_rule", "cdn.firewall.get_rule", "words", False),
    ("14", "cdn_index_load_balance_servers", "cdn.load_balancers.list_servers", "words", None),
    ("15", "cdn_destroy_cache", "cdn.cache.purge", "override", False),
    ("16", "cdn_data_index", "cdn.modsec.list_data", "override", None),
    ("17", "hosting_host_detail", "hosting.hosts.get", "path", False),
    ("18", "hosting_retrieve_client_hosts", "hosting.hosts.list", "path", None),
    ("19", "hosting_email_account_messages_list", "hosting.emails.list_messages", "words", None),
    ("20", "hosting_update_cron_job_email", "hosting.cron_jobs.update_email", "words", False),
    ("21", "hosting_add_user_to_database", "hosting.databases.add_user", "words", False),
    ("22a", "hosting_get_databases_users", "hosting.databases.list_all_users", "override", None),
    ("22b", "hosting_get_database_users", "hosting.databases.list_users", "override", None),
    ("23a", "paas_list_backups", "paas.backups.list", "path", None),
    ("23b", "hosting_list_backups", "hosting.backups.list", "path", None),
    ("24", "ssl_get_countries_list", "ssl.catalog.list_countries", "words", None),
    ("25", "domain_get_domain_whois_information", "domains.get_whois_information", "words", None),
    (
        "26",
        "paas_change_resources_v2_supports_disks",
        "paas.applications.change_resources",
        "override",
        False,
    ),
]


@pytest.mark.parametrize(
    ("number", "op_id", "sdk_path", "rule", "has_iter"),
    WORKED,
    ids=[w[0] for w in WORKED],
)
def test_worked_example(
    number: str, op_id: str, sdk_path: str, rule: str, has_iter: Optional[bool]
) -> None:
    op = ops_by_id()[op_id]
    assert op.sdk_path == sdk_path
    assert op.name_rule == rule
    if has_iter is not None:
        assert op.has_iter is has_iter


def test_worked_examples_cover_the_26_rows() -> None:
    assert len({w[0].rstrip("ab") for w in WORKED}) == 26


def _namespace(product: str, ns: str) -> List[Any]:
    return [o for o in pipeline()[1] if o.product == product and o.namespace == ns]


def _root(product: str, ns: str) -> Optional[str]:
    inputs, _ = pipeline()
    return root_path(_namespace(product, ns), entities(product, ns, inputs.naming))


def test_worked_example_root_paths() -> None:
    assert _root("server", "vms") == "/api/public/v1/vms"
    assert re.search(r"/vms/\{[^}]+\}/actions$", _root("server", "vm_actions") or "")
    assert (_root("server", "reserved_ips") or "").endswith("/reserved_ips")
    assert (_root("cdn", "zones") or "").endswith("/zones")
    assert (_root("cdn", "dns_records") or "").endswith("/zones/{zone_uuid}/dns-records")
    assert _root("cdn", "firewall") is None  # example 12: no path family matches the entity
    assert (_root("cdn", "load_balancers") or "").endswith("/load-balance")
    assert (_root("hosting", "hosts") or "").endswith("/hosting/hosts")


def test_example_22_both_reduce_to_the_same_words_name() -> None:
    """Without their overrides both database-user operations would be named ``get_users``."""
    inputs, _ = pipeline()
    members = _namespace("hosting", "databases")
    ents = entities("hosting", "databases", inputs.naming)
    root = root_path(members, ents)
    by_id = {o.id: o for o in members}
    names = [
        method_name(by_id[i], members, ents, root, {}).name
        for i in ("hosting_get_databases_users", "hosting_get_database_users")
    ]
    assert names == ["get_users", "get_users"]


def test_example_6_words_would_differ_from_the_path_rule() -> None:
    op = ops_by_id()["server_list_of_all_firewalls_for_a_user"]
    assert op.full_name == "list_firewalls_for_user"
    assert op.method_name == "list"


# ----------------------------------------------------------------------- whole spec


def test_lock_equals_the_algorithm_output() -> None:
    inputs, ops = pipeline()
    computed = {o.id: o.sdk_path for o in ops}
    assert computed == inputs.lock["operations"]
    result = check_lock(ops, inputs.lock, accept=False, version="0.0.0")
    assert (result.added, result.renamed, result.removed) == ([], [], [])
    text = (CONFIG_DIR / "names.lock.json").read_text(encoding="utf-8")
    assert text == json.dumps(result.lock, indent=2, ensure_ascii=False) + "\n"


def test_operation_count_matches_version_json() -> None:
    inputs, ops = pipeline()
    assert len(ops) == int(inputs.version["operation_count"]) == 490


def test_no_collisions() -> None:
    _, ops = pipeline()
    per_ns: Dict[Tuple[str, str], List[str]] = defaultdict(list)
    for o in ops:
        per_ns[(o.product, o.namespace)].append(o.method_name)
        if o.has_iter:
            per_ns[(o.product, o.namespace)].append(o.method_name + "_iter")
    for key, names in per_ns.items():
        dupes = sorted(n for n, c in Counter(names).items() if c > 1)
        assert not dupes, (key, dupes)
    paths = [o.sdk_path for o in ops]
    assert len(paths) == len(set(paths))


def test_names_are_valid() -> None:
    import keyword

    _, ops = pipeline()
    sub: Dict[str, set] = defaultdict(set)
    for o in ops:
        if o.namespace:
            sub[o.product].add(o.namespace)
    for o in ops:
        n = o.method_name
        assert n.isidentifier() and not keyword.iskeyword(n), o.id
        assert not n.endswith("_iter") and not n.startswith("_"), o.id
        assert n != "with_options", o.id
        if not o.namespace:
            assert n not in sub[o.product], o.id


def test_rule_distribution() -> None:
    """DESIGN 5.2: 490 names, 121 from path rules, 300 from words, 69 from overrides."""
    inputs, ops = pipeline()
    counts = Counter(o.name_rule for o in ops)
    assert counts["override"] == len(inputs.naming["methods"]) == 69
    assert counts == {"path": 121, "words": 300, "override": 69}


def test_iter_twins() -> None:
    """DESIGN 5.2 step 5 / 4.4: 114 read-only GET lists get ``_iter``."""
    _, ops = pipeline()
    twins = [o for o in ops if o.has_iter]
    assert all(o.method == "GET" and o.read_only and o.is_list for o in twins)
    assert len(twins) == 114


def test_every_tag_is_mapped_and_overrides_are_used() -> None:
    inputs, ops = pipeline()
    assert {f"{o.product}|{o.tag}" for o in ops} <= set(inputs.naming["tags"])
    ids = {o.id for o in ops}
    assert set(inputs.naming["methods"]) <= ids


# ----------------------------------------------------------------------- unit cases


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("vms", "vm"),
        ("firewalls", "firewall"),
        ("keys", "key"),
        ("policies", "policy"),
        ("boxes", "box"),
        ("matches", "match"),
        ("wishes", "wish"),
        ("classes", "class"),
        ("buzzes", "buzz"),
        ("statuses", "status"),
        ("aliases", "alias"),
        ("status", "status"),
        ("address", "address"),
        ("analysis", "analysis"),
        ("dns", "dns"),
        ("cms", "cms"),
        ("https", "https"),
        ("os", "os"),
        ("ns", "ns"),
        ("v4", "v4"),
        ("us", "us"),
        ("data", "data"),
        ("sizes", "siz"),  # naive by design; model names use model_sing
        ("record", "record"),
    ],
)
def test_sing(token: str, expected: str) -> None:
    assert sing(token) == expected


def test_entities() -> None:
    inputs, _ = pipeline()
    naming = inputs.naming
    assert entities("server", "vms", naming) == [["vm"]]
    assert entities("server", "reserved_ips", naming) == [["reserved", "ip"]]
    assert entities("hosting", "emails", naming) == [["email", "account"], ["email"]]
    assert entities("cdn", "zones", naming) == [["service"], ["zone"]]
    assert entities("domain", "", naming) == [["domain"]]
    assert entities("server", "", {}) == []


@pytest.mark.parametrize(
    ("tokens", "ents", "expected"),
    [
        (["backups", "for", "vm"], [["vm"]], ["backups"]),
        (["vms", "to", "firewall"], [["firewall"]], ["vms"]),
        (["firewall", "rule"], [["firewall"]], ["rule"]),
        (["vms"], [["vm"]], []),
        (["email", "account", "messages"], [["email", "account"], ["email"]], ["messages"]),
        (["dns", "record"], [["dns", "record"]], []),
        (["user", "to", "database"], [["database"]], ["user"]),
        # last occurrence first; the preposition goes only when the entity ends the name
        (["vm", "to", "vm"], [["vm"]], ["vm"]),
        (["backups", "for", "vm", "daily"], [["vm"]], ["backups", "for", "daily"]),
        (["whois", "information"], [["domain"]], ["whois", "information"]),
        (["load", "balance", "servers"], [["load", "balance"], ["load", "balancer"]], ["servers"]),
    ],
)
def test_strip_entity(tokens: List[str], ents: List[List[str]], expected: List[str]) -> None:
    assert strip_entity(tokens, ents) == expected


def test_base_of_and_last_static() -> None:
    assert base_of("/api/v1/vms/{id}") == "/api/v1/vms"
    assert base_of("/api/v1/vms/{id}/actions") == "/api/v1/vms/{id}/actions"
    assert last_static("/api/v2/zones/{zone_uuid}/dns-records") == "dnsrecords"
    assert last_static("/api/v1/reserved_ips/{ip}") == "reservedips"
    assert last_static("/{a}") == ""


def _paths(*paths: str) -> List[Any]:
    return [make_op(f"server_op_{i}", "GET", p) for i, p in enumerate(paths)]


def test_root_path_single_operation() -> None:
    assert root_path(_paths("/a/widgets/{id}"), [["widget"]]) == "/a/widgets"


def test_root_path_most_operations_wins() -> None:
    ops = _paths("/a/widgets", "/a/widgets/{id}", "/a/widgets/{id}/parts")
    assert root_path(ops, [["widget"]]) == "/a/widgets"


def test_root_path_needs_the_entity() -> None:
    ops = _paths("/a/widgets", "/a/widgets/{id}")
    assert root_path(ops, [["gadget"]]) is None


def test_root_path_needs_two_operations() -> None:
    ops = _paths("/a/widgets", "/a/other")
    assert root_path(ops, [["widget"]]) is None


def test_root_path_matches_joined_entity_or_last_token() -> None:
    ops = _paths("/a/reserved_ips", "/a/reserved_ips/{ip}")
    assert root_path(ops, [["reserved", "ip"]]) == "/a/reserved_ips"
    ops = _paths("/a/vms/{id}/actions", "/a/vms/{id}/actions/{action_id}")
    assert root_path(ops, [["vm", "action"]]) == "/a/vms/{id}/actions"


def test_root_path_tie_break_shortest_then_lexicographic() -> None:
    ops = _paths("/b/x/widgets", "/b/x/widgets/{id}", "/a/widgets", "/a/widgets/{id}")
    assert root_path(ops, [["widget"]]) == "/a/widgets"
    ops = _paths("/b/widgets", "/b/widgets/{id}", "/a/widgets", "/a/widgets/{id}")
    assert root_path(ops, [["widget"]]) == "/a/widgets"


# ----------------------------------------------------------------------- collisions

WIDGETS = {"tags": {"server|Widgets": "widgets"}}


def test_collision_restores_full_names() -> None:
    ops = [
        make_op("server_get_widget_stats", "GET", "/api/widgets/{id}/stats"),
        make_op("server_get_stats_for_widget", "GET", "/api/widgets/{id}/stats/daily"),
    ]
    name_operations(ops, WIDGETS)
    assert [o.method_name for o in ops] == ["get_widget_stats", "get_stats_for_widget"]
    assert [o.sdk_path for o in ops] == [
        "server.widgets.get_widget_stats",
        "server.widgets.get_stats_for_widget",
    ]
    assert all(o.name_rule == "words" for o in ops)


def test_collision_falls_back_to_version_suffix() -> None:
    ops = [
        make_op("server_get_widget_stats", "GET", "/api/v1/widgets/{id}/stats"),
        make_op("server_get_the_widget_stats", "GET", "/api/v2/widgets/{id}/stats"),
    ]
    name_operations(ops, WIDGETS)
    assert [o.method_name for o in ops] == ["get_widget_stats_v1", "get_widget_stats_v2"]


def test_unresolvable_collision_fails() -> None:
    ops = [
        make_op("server_get_widget_stats", "GET", "/api/widgets/{id}/stats"),
        make_op("server_get_the_widget_stats", "GET", "/api/widgets/{id}/stats/all"),
    ]
    with pytest.raises(GeneratorError, match=r"name collision in server\.widgets"):
        name_operations(ops, WIDGETS)


def test_override_resolves_a_collision_and_can_move_namespace() -> None:
    ops = [
        make_op("server_get_widget_stats", "GET", "/api/widgets/{id}/stats"),
        make_op("server_get_the_widget_stats", "GET", "/api/widgets/{id}/stats/all"),
    ]
    naming = {**WIDGETS, "methods": {"server_get_the_widget_stats": "gadgets.get_all_stats"}}
    name_operations(ops, naming)
    assert [o.sdk_path for o in ops] == ["server.widgets.get", "server.gadgets.get_all_stats"]
    assert ops[1].name_rule == "override"


def test_unmapped_tag_fails() -> None:
    with pytest.raises(GeneratorError, match="unmapped tag"):
        name_operations([make_op("server_get_widget", "GET", "/w", tag="Other")], WIDGETS)


def test_stale_method_override_fails() -> None:
    naming = {**WIDGETS, "methods": {"server_no_such_operation": "x"}}
    with pytest.raises(GeneratorError, match="unknown operation"):
        name_operations([make_op("server_get_widget", "GET", "/w")], naming)


@pytest.mark.parametrize("bad", ["with_options", "class", "list_iter", "_private"])
def test_invalid_names_fail(bad: str) -> None:
    naming = {**WIDGETS, "methods": {"server_get_widget": bad}}
    with pytest.raises(GeneratorError, match="invalid method name"):
        name_operations([make_op("server_get_widget", "GET", "/w")], naming)


def test_root_method_cannot_shadow_a_namespace() -> None:
    naming = {
        "tags": {"server|Widgets": "widgets", "server|Root": ""},
        "methods": {"server_get_root": "widgets"},
    }
    ops = [
        make_op("server_get_widget", "GET", "/w"),
        make_op("server_get_root", "GET", "/r", tag="Root"),
    ]
    with pytest.raises(GeneratorError, match="invalid method name"):
        name_operations(ops, naming)


# ----------------------------------------------------------------------- name lock


def _named_widgets() -> List[Any]:
    ops = [
        make_op("server_get_widget_stats", "GET", "/api/widgets/{id}/stats"),
        make_op("server_get_stats_for_widget", "GET", "/api/widgets/{id}/stats/daily"),
    ]
    name_operations(ops, WIDGETS)
    return ops


def _write_lock(tmp_path: Path, operations: Dict[str, str]) -> Dict[str, Any]:
    path = tmp_path / "names.lock.json"
    path.write_text(json.dumps({"operations": operations, "renamed": []}), encoding="utf-8")
    loaded: Dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return loaded


def test_lock_unchanged(tmp_path: Path) -> None:
    ops = _named_widgets()
    lock = _write_lock(tmp_path, {o.id: o.sdk_path for o in ops})
    result = check_lock(ops, lock, accept=False, version="0.1.0")
    assert (result.added, result.renamed, result.removed) == ([], [], [])
    assert result.lock == {"operations": dict(sorted(lock["operations"].items())), "renamed": []}


def test_lock_new_operation_is_added(tmp_path: Path) -> None:
    ops = _named_widgets()
    lock = _write_lock(tmp_path, {ops[0].id: ops[0].sdk_path})
    result = check_lock(ops, lock, accept=False, version="0.1.0")
    assert result.added == [ops[1].id]
    assert result.lock["operations"][ops[1].id] == ops[1].sdk_path


def test_lock_rename_is_detected(tmp_path: Path) -> None:
    ops = _named_widgets()
    lock = _write_lock(
        tmp_path,
        {ops[0].id: "server.widgets.get_stats_old", ops[1].id: ops[1].sdk_path},
    )
    with pytest.raises(GeneratorError, match="renamed: server_get_widget_stats"):
        check_lock(ops, lock, accept=False, version="0.1.0")


def test_lock_removed_operation_is_detected(tmp_path: Path) -> None:
    ops = _named_widgets()
    operations = {o.id: o.sdk_path for o in ops}
    operations["server_gone"] = "server.widgets.gone"
    lock = _write_lock(tmp_path, operations)
    with pytest.raises(GeneratorError, match="removed: server_gone"):
        check_lock(ops, lock, accept=False, version="0.1.0")


def _accepted_rename(tmp_path: Path) -> Tuple[List[Any], Dict[str, Any]]:
    ops = _named_widgets()
    lock = _write_lock(
        tmp_path,
        {ops[0].id: "server.widgets.get_stats_old", ops[1].id: ops[1].sdk_path},
    )
    result = check_lock(ops, lock, accept=True, version="9.9.9")
    assert result.renamed == [
        ("server_get_widget_stats", "server.widgets.get_stats_old", ops[0].sdk_path)
    ]
    assert result.lock["renamed"] == [
        {
            "id": "server_get_widget_stats",
            "old": "server.widgets.get_stats_old",
            "new": "server.widgets.get_widget_stats",
            "since": "9.9.9",
        }
    ]
    assert result.lock["operations"][ops[0].id] == ops[0].sdk_path
    return ops, result.lock


def test_accept_renames_records_the_rename(tmp_path: Path) -> None:
    _accepted_rename(tmp_path)


def test_rename_emits_an_alias(tmp_path: Path) -> None:
    ops, lock = _accepted_rename(tmp_path)
    aliases = aliases_for(lock, ops)
    expected = {"old": "get_stats_old", "new": "get_widget_stats", "id": "server_get_widget_stats"}
    assert dict(aliases) == {("server", "widgets"): [expected]}

    source = (
        environment()
        .get_template("resource.py.j2")
        .render(
            header="# test",
            attr_path="server.widgets",
            title="Widgets",
            up="...",
            up_async="..",
            imports=[],
            class_name="AsyncServerWidgetsResource",
            base="AsyncAPIResource",
            properties=[],
            methods=[],
            aliases=aliases[("server", "widgets")],
        )
    )
    tree = ast.parse(source)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef))
    assert "get_stats_old" in [f.name for f in cls.body if isinstance(f, ast.FunctionDef)]

    # Run the alias: it warns and forwards to the new method.
    code = "\n".join(line for line in source.splitlines() if not line.startswith("from ."))
    namespace: Dict[str, Any] = {"AsyncAPIResource": object}
    exec(compile(code, "<alias>", "exec"), namespace)  # noqa: S102 - our own template output

    class Resource(namespace["AsyncServerWidgetsResource"]):  # type: ignore[misc]
        def get_widget_stats(self, *args: Any, **kwargs: Any) -> Any:
            return ("new", args, kwargs)

    with pytest.warns(DeprecationWarning, match=r"get_stats_old\(\) is deprecated"):
        assert Resource().get_stats_old(1, x=2) == ("new", (1,), {"x": 2})


def test_alias_not_emitted_when_moved_to_another_namespace(tmp_path: Path) -> None:
    ops = _named_widgets()
    lock = {
        "operations": {o.id: o.sdk_path for o in ops},
        "renamed": [
            {
                "id": ops[0].id,
                "old": "server.gadgets.get_stats",
                "new": ops[0].sdk_path,
                "since": "0.1.0",
            }
        ],
    }
    assert dict(aliases_for(lock, ops)) == {}


def test_real_lock_has_no_aliases() -> None:
    inputs, ops = pipeline()
    assert inputs.lock.get("renamed", []) == []
    assert dict(aliases_for(inputs.lock, ops)) == {}
