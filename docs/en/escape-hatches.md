# Escape hatches

## Any operation by id

`client.request` calls any operation by its catalog id (as used by `parspack-mcp` and
`parspack-cli`) or by its SDK path, and returns the `APIResponse`:

```python
from parspack import Parspack

client = Parspack()
response = client.request("server_list_all_vms", per_page=5)
print(response.status_code, response.request_id)
print(response.json())  # the body as sent
print(response.data)  # the unwrapped payload
print(response.parse())  # what the typed method returns

same = client.request("server.vms.list", per_page=5)
```

Arguments may use Python or wire names; undeclared ones are passed through (query string for
GET, JSON body otherwise).

## Any list operation, paginated

```python
from parspack import Parspack

client = Parspack()
for item in client.paginate("cdn_get_service_list"):
    print(item["uuid"])
```

## Any path

`client.raw` sends requests to the configured base URLs only (the token is never sent to
another origin). It still checks safety: a path that matches a catalog operation is gated like
that operation, and an unknown `DELETE` needs `allow_destructive`.

```python
from parspack import Parspack

client = Parspack()
response = client.raw.get("/api/public/v1/vms", product="server", params={"per_page": 5})
print(response.status_code)
response = client.raw.get("https://my.parspack.com/cdnapi/external/api/v1/zones")
print(response.data)
```

## Inspect without sending

```python
from parspack import Parspack

client = Parspack()
prepared = client.prepare(
    "cdn.dns_records.create",
    zone_uuid="z",
    host="www",
    type="A",
    ttl=3600,
    proxy="direct",
    record={"ip": "192.0.2.10"},
)
print(prepared.method, prepared.url)
print(prepared.headers["Authorization"])  # [REDACTED]
print(prepared.json, prepared.risk)
```

## The operation catalog

`client.operations` (also `parspack.OPERATIONS`) maps every operation id to its description:
method, path, product, risk flags, parameters, pagination and response shape.

```python
from parspack import OPERATIONS

op = OPERATIONS["server_destroy_an_existing_vm"]
print(op.method, op.path, op.sdk_path, op.destructive, op.billable)
print(sum(1 for o in OPERATIONS.values() if o.billable))
```
