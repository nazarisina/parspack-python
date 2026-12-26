# Helpers

Helpers are methods of both clients built only on public operations, so the safety checks,
retries and logging apply to every call they make.

| Helper | Returns | What it does |
|---|---|---|
| `wait_for_action(action_id, *, vm_id=None, reserved_ip=None, timeout=300, poll_interval=5, on_poll=None)` | `Action` | polls a Cloud Server action until it completes; raises `ActionFailedError` or `WaitTimeoutError` |
| `find_vm(query, *, max_pages=20)` | `List[VmMatch]` | VMs matching an id, IP (including reserved IPs), exact name or part of a name, best first |
| `resolve_vm(query)` | `Vm` | exactly one VM; `AmbiguousMatchError` or `LookupFailedError` otherwise |
| `find_zone(query)` | `List[ZoneMatch]` | CDN zones matching a uuid, domain, subdomain or URL |
| `resolve_zone(query)` | `Zone` | exactly one zone; a subdomain resolves to its most specific parent zone |
| `upsert_dns_record(zone, host, type, *, content=None, records=None, ttl=None, proxy=None, mode="replace")` | `DnsUpsertResult` | creates or updates the records of one host and type |
| `account_overview(*, products=None, max_items=50)` | `AccountOverview` | one list call per product; a product that fails is reported, never raised |

```python
from parspack import Parspack

client = Parspack(read_only=True)
overview = client.account_overview()
print(overview.summary)
for product, item in overview.products.items():
    print(product, item.status, item.count, item.error)
```

```python
from parspack import Parspack

client = Parspack()
for match in client.find_vm("example"):
    print(match.match, match.vm.name)
```

## Upserting DNS records

`mode="replace"` (default) makes the records of the host and type exactly the given ones.
Removing surplus records is destructive, so on a default client the helper refuses before any
write and suggests `mode="append"`. `mode="append"` only adds missing contents.

```python
from parspack import Parspack

client = Parspack()
result = client.upsert_dns_record(
    "example.ir", "@", "TXT", records=[{"content": "v=spf1 -all"}], mode="append"
)
print(result.action, result.records)
```

If a step fails after an earlier write succeeded, `PartialFailureError` is raised; its
`result.steps` lists what was done.
