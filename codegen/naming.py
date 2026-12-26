"""Step 4: namespaces and method names (DESIGN.md section 5.2) and the name lock (5.3)."""

from __future__ import annotations

import keyword
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .ir import OpIR
from .load import GeneratorError

FILLER = {"a", "an", "the", "all", "new", "existing", "specific", "my"}
VERB_MAP = {
    "retrieve": "get",
    "show": "get",
    "fetch": "get",
    "store": "create",
    "destroy": "delete",
}
PREP = {"for", "of", "to", "from", "in"}
VERBS = set(
    [
        "list",
        "get",
        "create",
        "update",
        "delete",
        "add",
        "remove",
        "set",
        "check",
        "install",
        "uninstall",
        "activate",
        "deactivate",
        "upgrade",
        "reset",
        "change",
        "generate",
        "transfer",
        "restore",
        "find",
        "send",
        "renew",
        "retry",
        "register",
        "modify",
        "convert",
        "toggle",
        "start",
        "download",
        "deploy",
        "validate",
        "switch",
        "sync",
        "run",
        "restart",
        "redeploy",
        "power",
        "rate",
        "put",
        "roll",
        "preview",
        "pause",
        "upload",
        "prepare",
        "charge",
        "claim",
        "parse",
        "complete",
        "disconnect",
        "process",
        "reload",
        "verify",
        "reissue",
        "initiate",
    ]
)
CREATE_VERBS = {"create", "add", "initiate"}
UPDATE_VERBS = {"update", "modify", "change", "edit"}
DELETE_VERBS = {"delete", "remove"}
NO_SING = {"dns", "cms", "https", "hsts", "tls", "ns", "os", "cors", "sms"}
IRREGULAR = {"statuses": "status", "aliases": "alias"}
RESERVED_METHODS = {"with_options"}


def sing(t: str) -> str:
    """Naive singular of one token."""
    if t in IRREGULAR:
        return IRREGULAR[t]
    if t in NO_SING or len(t) <= 2 or t.endswith(("ss", "us", "is")):
        return t
    if t.endswith("ies"):
        return t[:-3] + "y"
    if t.endswith(("sses", "xes", "zes", "ches", "shes")):
        return t[:-2]
    if t.endswith("s"):
        return t[:-1]
    return t


def entities(product: str, ns: str, naming: Dict[str, Any]) -> List[List[str]]:
    """Entity token lists of a namespace, longest first (aliases before the base on ties)."""
    phrases = naming.get("entities", {}).get(f"{product}.{ns}", [])
    extra = [[sing(w) for w in phrase.split()] for phrase in phrases]
    base = [[sing(w) for w in ns.split("_")]] if ns else []
    return sorted(extra + base, key=len, reverse=True)


def base_of(path: str) -> str:
    return re.sub(r"/\{[^}/]+\}$", "", path)


def last_static(path: str) -> str:
    segments = [s for s in path.split("/") if s and not (s.startswith("{") and s.endswith("}"))]
    if not segments:
        return ""
    return re.sub(r"[^a-z0-9]", "", segments[-1].lower())


def root_path(ops: Sequence[OpIR], ents: List[List[str]]) -> Optional[str]:
    if len(ops) == 1:
        return base_of(ops[0].path)
    scored: List[Tuple[str, int]] = []
    for p in sorted({base_of(o.path) for o in ops}):
        n = sum(1 for o in ops if o.path == p or base_of(o.path) == p)
        seg = sing(last_static(p))
        if n >= 2 and any("".join(e) == seg or e[-1] == seg for e in ents):
            scored.append((p, n))
    if not scored:
        return None
    return min(scored, key=lambda x: (-x[1], len(x[0]), x[0]))[0]


def strip_entity(tokens: List[str], ents: List[List[str]]) -> List[str]:
    """Remove the last occurrence of the longest matching entity (and a preposition before it
    when the entity ends the name)."""
    s = [sing(t) for t in tokens]
    for ent in ents:
        for i in range(len(s) - len(ent), -1, -1):
            if s[i : i + len(ent)] == ent:
                start, end = i, i + len(ent)
                if end == len(s) and start > 0 and tokens[start - 1] in PREP:
                    start -= 1
                return tokens[:start] + tokens[end:]
    return tokens


@dataclass
class Named:
    name: str
    rule: str  # "path", "words", "override"
    full: str


def method_name(
    o: OpIR,
    ops: Sequence[OpIR],
    ents: List[List[str]],
    root: Optional[str],
    overrides: Dict[str, str],
) -> Named:
    t = [w for w in o.id[len(o.product) + 1 :].split("_") if w not in FILLER]
    verb, rest = t[0], t[1:]
    if verb == "index":
        verb = "list" if o.is_list else "get"
    verb = VERB_MAP.get(verb, verb)
    if verb == "list" and rest[:1] == ["of"]:
        rest = rest[1:]
    toks = [verb, *rest]
    if o.method == "GET" and len(toks) > 1 and toks[-1] == "list":
        toks = ["list", *toks[(1 if toks[0] in VERBS else 0) : -1]]
    elif o.method == "GET" and toks[0] not in VERBS:
        toks = ["list" if o.is_list else "get", *toks]
    verb, rest = toks[0], toks[1:]
    full = "_".join([verb, *rest])
    if o.id in overrides:
        return Named(overrides[o.id].split(".")[-1], "override", full)
    stripped = strip_entity(rest, ents)
    on_root = root is not None and o.path == root
    on_item = root is not None and o.path != root and base_of(o.path) == root

    def item_has(method: str) -> bool:
        return any(x.method == method and x.path != root and base_of(x.path) == root for x in ops)

    def path(name: str) -> Named:
        return Named(name, "path", full)

    if len(ops) == 1 and o.method == "GET":
        return path("list" if o.is_list else "get")
    if o.method == "GET" and on_root and o.is_list:
        return path("list")
    if o.method == "GET" and on_item:
        return path("get")
    if o.method == "POST" and on_root and verb in CREATE_VERBS:
        return path("create")
    if o.method in ("PUT", "PATCH") and on_item and verb in UPDATE_VERBS:
        return path("update")
    if (
        o.method in ("PUT", "PATCH")
        and on_root
        and verb in UPDATE_VERBS
        and not stripped
        and not item_has(o.method)
    ):
        return path("update")
    if o.method == "DELETE" and on_item and verb in DELETE_VERBS:
        return path("delete")
    if (
        o.method == "DELETE"
        and on_root
        and verb in DELETE_VERBS
        and not stripped
        and not item_has("DELETE")
    ):
        return path("delete")
    return Named("_".join([verb, *stripped]), "words", full)


def assign_namespaces(ops: Sequence[OpIR], naming: Dict[str, Any]) -> None:
    tags = naming.get("tags", {})
    methods = naming.get("methods", {})
    unmapped = sorted({f"{o.product}|{o.tag}" for o in ops} - set(tags))
    if unmapped:
        raise GeneratorError("naming.toml [tags]: unmapped tag(s): " + ", ".join(unmapped))
    ids = {o.id for o in ops}
    stale = sorted(k for k in methods if k not in ids)
    if stale:
        raise GeneratorError("naming.toml [methods]: unknown operation(s): " + ", ".join(stale))
    for o in ops:
        o.namespace = tags[f"{o.product}|{o.tag}"]
        override = methods.get(o.id)
        if override and "." in override:
            o.namespace = override.rsplit(".", 1)[0]


def name_operations(ops: Sequence[OpIR], naming: Dict[str, Any]) -> None:
    """Assign ``namespace``, ``method_name``, ``name_rule``, ``full_name`` and ``has_iter``."""
    assign_namespaces(ops, naming)
    overrides: Dict[str, str] = naming.get("methods", {})
    groups: Dict[Tuple[str, str], List[OpIR]] = defaultdict(list)
    for o in ops:
        groups[(o.product, o.namespace)].append(o)
    for (product, ns), members in groups.items():
        ents = entities(product, ns, naming)
        root = root_path(members, ents)
        for o in members:
            named = method_name(o, members, ents, root, overrides)
            o.method_name, o.name_rule, o.full_name = named.name, named.rule, named.full
        resolve_collisions(product, ns, members)
    sub_namespaces: Dict[str, set[str]] = defaultdict(set)
    for o in ops:
        if o.namespace:
            sub_namespaces[o.product].add(o.namespace)
    for o in ops:
        n = o.method_name
        if (
            keyword.iskeyword(n)
            or n.endswith("_iter")
            or n.startswith("_")
            or n in RESERVED_METHODS
            or not n.isidentifier()
            or (not o.namespace and n in sub_namespaces[o.product])
        ):
            raise GeneratorError(f"{o.id}: invalid method name {n!r}; add a method override")
        o.has_iter = o.method == "GET" and o.read_only and o.is_list


def resolve_collisions(product: str, ns: str, members: List[OpIR]) -> None:
    counts = Counter(o.method_name for o in members)
    restored = set()
    for o in members:
        if o.name_rule == "words" and counts[o.method_name] >= 2:
            o.method_name = o.full_name
            restored.add(o.id)
    counts = Counter(o.method_name for o in members)
    for o in members:
        if counts[o.method_name] >= 2 and o.id in restored:
            m = re.search(r"/v(\d+)/", o.path)
            if m:
                o.method_name = f"{o.method_name}_v{m.group(1)}"
    counts = Counter(o.method_name for o in members)
    clashes = sorted(f"{o.id} -> {o.method_name}" for o in members if counts[o.method_name] >= 2)
    if clashes:
        raise GeneratorError(
            f"name collision in {product}.{ns or '(root)'}: "
            + ", ".join(clashes)
            + " (add a method override in naming.toml)"
        )


# ----------------------------------------------------------------------- name lock


@dataclass
class LockResult:
    lock: Dict[str, Any]
    added: List[str]
    renamed: List[Tuple[str, str, str]]  # (id, old, new)
    removed: List[str]


def check_lock(
    ops: Sequence[OpIR], lock: Dict[str, Any], *, accept: bool, version: str
) -> LockResult:
    locked: Dict[str, str] = dict(lock.get("operations", {}))
    renamed_entries: List[Dict[str, str]] = list(lock.get("renamed", []))
    computed = {o.id: o.sdk_path for o in ops}
    added = sorted(k for k in computed if k not in locked)
    removed = sorted(k for k in locked if k not in computed)
    renamed = sorted(
        (k, locked[k], computed[k]) for k in computed if k in locked and locked[k] != computed[k]
    )
    if (renamed or removed) and not accept:
        lines = [f"  renamed: {k}: {old} -> {new}" for k, old, new in renamed]
        lines += [f"  removed: {k} ({locked[k]})" for k in removed]
        raise GeneratorError(
            "computed SDK names differ from codegen/config/names.lock.json:\n"
            + "\n".join(lines)
            + "\nFix the naming configuration, or run `python -m codegen --accept-renames` to "
            "record the change (renamed methods keep a deprecated alias)."
        )
    for k, old, new in renamed:
        renamed_entries.append({"id": k, "old": old, "new": new, "since": version})
    new_lock = {"operations": dict(sorted(computed.items())), "renamed": renamed_entries}
    return LockResult(new_lock, added, renamed, removed)


def aliases_for(
    lock: Dict[str, Any], ops: Sequence[OpIR]
) -> Dict[Tuple[str, str], List[Dict[str, str]]]:
    """Deprecated aliases to emit: ``(product, namespace)`` -> ``[{old, new, id}]``."""
    by_id = {o.id: o for o in ops}
    out: Dict[Tuple[str, str], List[Dict[str, str]]] = defaultdict(list)
    for entry in lock.get("renamed", []):
        op = by_id.get(entry["id"])
        if op is None or entry["old"] == op.sdk_path:
            continue
        old_parts = entry["old"].split(".")
        old_ns = ".".join(old_parts[1:-1])
        if old_ns != op.namespace:
            continue  # moved to another namespace: no alias (the class differs)
        out[(op.product, op.namespace)].append(
            {"old": old_parts[-1], "new": op.method_name, "id": op.id}
        )
    return out


Formatter = Callable[[str], str]
