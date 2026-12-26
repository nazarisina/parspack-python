# Quickstart

## 1. A token

Create an API token in the Parspack panel and make it available to the SDK, either in the
environment:

```bash
export PARSPACK_API_TOKEN="..."
```

or with the `parspack` CLI (`parspack login`), whose profiles the SDK reads. See
[Authentication](auth.md) for every source.

## 2. Read something

```python
from parspack import Parspack

client = Parspack()
print(client)  # the token is always masked

page = client.server.vms.list(per_page=20)
for vm in page:
    print(f"{vm.name:24} {vm.status:8} {vm.vcpus} vCPU {vm.memory} MB")
```

`list()` returns one page. `list_iter()` walks every page:

```python
from parspack import Parspack

client = Parspack()
zones = client.cdn.zones.list()
for zone in zones:
    print(zone.target_domain, zone.status)
```

## 3. Change something

Ordinary writes work on a default client. Destructive and billable operations need an explicit
option (see [Safety](safety.md)):

```python
from parspack import Parspack, SafetyError

client = Parspack()
try:
    client.server.vms.delete("63e1-971a-654f-6bac")
except SafetyError as exc:
    print(exc.reason)  # destructive: nothing was sent
```

## 4. Close the client

The client holds a connection pool. Use it as a context manager, or call `close()`:

```python
from parspack import Parspack

with Parspack() as client:
    print(len(client.server.sizes.list()))
```
