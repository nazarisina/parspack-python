# parspack

An unofficial, typed Python SDK for the Parspack public APIs: Cloud Server, CDN, SSL, Domains,
Hosting and PaaS. All 490 operations of the published API reference, as methods on a sync and
an async client.

!!! warning "Unofficial"
    Unofficial. This project is not affiliated with, endorsed by, or supported by Parspack.
    "Parspack" is a trademark of its owner.

## Install

```bash
pip install parspack
```

Python 3.9 or newer. The runtime dependencies are `httpx`, `pydantic` (v2) and
`typing-extensions`.

## A first call

```python
from parspack import Parspack

client = Parspack()  # token from PARSPACK_API_TOKEN or a `parspack login` profile
for vm in client.server.vms.list_iter():
    print(vm.name, vm.status)
```

## What you get

- **Every operation**, grouped by product and namespace: `client.cdn.dns_records.create(...)`.
- **Typed results**: pydantic models that tolerate fields the API adds or changes.
- **Safe by default**: destructive and billable operations are refused until you allow them.
- **Pagination** handled for you (`*_iter` methods), **retries** with backoff, and
  **errors** with a hint about what to do next.
- **Helpers** for the common chores: find a VM by IP, resolve a zone from a subdomain,
  upsert a DNS record, wait for an action, summarise an account.
- **Escape hatches**: call any operation by id, any path with `client.raw`, or inspect the
  request without sending it.

Next: [Quickstart](quickstart.md).
