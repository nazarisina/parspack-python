# parspack

**English** · [فارسی](README.fa.md)

Unofficial, typed Python SDK for the Parspack public APIs: Cloud Server, CDN, SSL, Domains,
Hosting and PaaS. All 490 operations, a sync and an async client, safe by default.

> Unofficial. This project is not affiliated with, endorsed by, or supported by Parspack. "Parspack" is a trademark of its owner.

## Install

```bash
pip install parspack
```

Python 3.9 to 3.14. Depends on `httpx`, `pydantic` v2 and `typing-extensions`.

## 30-second quickstart

```python
from parspack import Parspack

client = Parspack()  # PARSPACK_API_TOKEN, or the profile of `parspack login`
print(client)  # the token is masked

for vm in client.server.vms.list_iter():
    print(vm.name, vm.status)

zone = client.resolve_zone("www.example.ir")
for record in client.cdn.dns_records.list(zone.uuid):
    print(record.type, record.host, record.proxy)
```

Every method is typed, documented with its operation id, and returns a pydantic model, a
`Page` of models, or an `Ack`.

## Authentication

The token comes from the `token=` argument, else `PARSPACK_API_TOKEN`, else the `parspack`
CLI profile (`profile=`, `PARSPACK_PROFILE`, the active profile). Each product can have its own
token (`product_tokens={"cdn": ...}` or `PARSPACK_CDN_TOKEN`), and PaaS also accepts an API
key (`paas_api_key=`). Tokens are masked in `repr`, logs and errors.

## Safety defaults

A default client reads and performs ordinary writes. The 71 destructive and 31 billable
operations raise `SafetyError` before anything is sent, until you allow them:

```python
from parspack import Parspack, SafetyError

client = Parspack()
try:
    client.server.vms.delete("63e1-971a-654f-6bac")
except SafetyError as exc:
    print(exc)  # ... is destructive and was not sent. Pass allow_destructive=True ...

client.with_options(allow_destructive=True).server.vms.delete("63e1-971a-654f-6bac")
```

`read_only=True`, `deny_operations=[...]` (ids, SDK paths, globs) and `products=[...]` restrict a
client further; the `PARSPACK_READ_ONLY` and `PARSPACK_DENY_OPERATIONS` variables can only
tighten it.

## Pagination

`list()` returns one `Page`; the `_iter` twin walks every page:

```python
from parspack import Parspack

client = Parspack()
page = client.server.vms.list(per_page=50)
print(len(page), page.info.has_next)
names = [vm.name for vm in client.server.vms.list_iter(per_page=100)]
first_order = client.ssl.orders.list_iter().first()
```

## Errors

All exceptions derive from `ParspackError`. HTTP errors are `APIError` subclasses
(`AuthenticationError`, `PermissionDeniedError`, `PlanLimitError`, `NotFoundError`,
`ValidationError`, `RateLimitError`, `ServerError`, ...) with `status`, `code`, `request_id`
and a `hint`. Safe requests are retried on connection errors, 429 and 5xx.

```python
from parspack import APIError, NotFoundError, Parspack

client = Parspack()
try:
    client.server.vms.get("63e1-971a-654f-6bac")
except NotFoundError:
    print("no such VM")
except APIError as exc:
    print(exc.status, exc.hint)
```

## Async

```python
import asyncio

from parspack import AsyncParspack


async def main() -> None:
    async with AsyncParspack(read_only=True) as client:
        sizes, regions = await asyncio.gather(
            client.server.sizes.list(), client.server.regions.list()
        )
        print(len(sizes), len(regions))


asyncio.run(main())
```

## Helpers

`wait_for_action`, `find_vm`, `resolve_vm`, `find_zone`, `resolve_zone`,
`upsert_dns_record` and `account_overview`, on both clients:

```python
from parspack import Parspack

client = Parspack()
print(client.account_overview().summary)
result = client.upsert_dns_record("example.ir", "www", "A", content="192.0.2.10", ttl=3600)
print(result.action)
```

## Escape hatches

```python
from parspack import Parspack

client = Parspack()
response = client.request("server_list_all_vms", per_page=5)  # any operation by id
print(response.status_code, response.data)
for zone in client.paginate("cdn_get_service_list"):  # any list, every page
    print(zone["uuid"])
prepared = client.prepare("server.vms.get", id="63e1-971a-654f-6bac")  # never sent
print(prepared.url)
```

`client.raw.get/post/put/patch/delete` reach paths the catalog does not cover, on the
configured base URLs only and still behind the safety checks.

## Compatibility with parspack-cli profiles

The SDK reads (never writes) the `parspack` CLI's `config.json`, so `parspack login` is enough
to authenticate both. Operation ids, risk flags and deny patterns are those of `parspack-mcp`
and `parspack-cli`.

## Documentation

Full documentation in English and Persian: <https://nazarisina.github.io/parspack-python/>
(quickstart, authentication, safety, pagination, errors, async, configuration, models, recipes
per product, helpers, escape hatches and the API reference).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Generated code is produced by `python -m codegen` from
the vendored API reference in `spec/`; do not edit it by hand. Security issues:
[SECURITY.md](SECURITY.md).

## License

MIT. See [LICENSE](LICENSE).
