# Safety

A default client reads and performs ordinary writes. Operations that delete, power off,
restore or reset something are **destructive**; operations that cost money are **billable**.
Both are refused, locally and before any request, until you allow them.

| Option | Default | Effect |
|---|---|---|
| `read_only` | `False` | only side-effect-free GET operations |
| `allow_destructive` | `False` | allow the 71 destructive operations |
| `allow_billing` | `False` | allow the 31 billable operations |
| `deny_operations` | `[]` | operation ids, SDK paths or globs that are always refused |
| `products` | all | operations of other products are refused |

The checks run in this order, and the first failure raises `SafetyError`: deny list, product,
read-only, destructive, billable.

```python
from parspack import Parspack, SafetyError

client = Parspack()
try:
    client.server.vms.delete("63e1-971a-654f-6bac")
except SafetyError as exc:
    print(exc.operation_id, exc.reason)
    print(exc)
```

## Allowing one call

`with_options` returns a client that shares the connection pool with different settings:

```python
from parspack import Parspack

client = Parspack()
client.with_options(allow_destructive=True).server.vms.delete("63e1-971a-654f-6bac")
```

## Read-only clients

```python
from parspack import Parspack

client = Parspack(read_only=True, deny_operations=["cdn.cache.*", "server_*_snapshot"])
print(client.config.read_only)
```

`read_only` also blocks the few GET operations that change state.

## Argument gates

Some operations are only risky for certain argument values. `server.vm_actions.create` is
destructive for `type` in `power_off, restore, rebuild, password_reset, disable_backups` and
billable for `enable_backups, resize, snapshot, change_backup_policy`.
`server.reserved_ip_actions.create` is destructive for `unassign`.

```python
from parspack import Parspack

client = Parspack()
action = client.server.vm_actions.create("63e1-971a-654f-6bac", type="reboot")
print(action.status)
```

## Environment variables

The environment may tighten a client freely, and loosen it only where the code did not decide:

| Variable | Rule |
|---|---|
| `PARSPACK_READ_ONLY` | read-only when the argument or the variable is true |
| `PARSPACK_DENY_OPERATIONS` | comma-separated; added to the argument |
| `PARSPACK_PRODUCTS` | intersected with the argument |
| `PARSPACK_ALLOW_DESTRUCTIVE` | used only when `allow_destructive` is not passed |
| `PARSPACK_ALLOW_BILLING` | used only when `allow_billing` is not passed |

`with_options` keeps the environment's read-only flag and deny list in force.
