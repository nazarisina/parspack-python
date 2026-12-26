# CDN

## Zones

```python
from parspack import Parspack

client = Parspack()
for zone in client.cdn.zones.list():
    print(zone.uuid, zone.target_domain, zone.status, zone.plan)

zone = client.resolve_zone("www.example.ir")  # a subdomain resolves to its zone
print(zone.uuid)
```

## DNS records

```python
from parspack import Parspack

client = Parspack()
zone = client.resolve_zone("example.ir")
for record in client.cdn.dns_records.list(zone.uuid):
    print(record.type, record.host, [r.content for r in record.records or []], record.proxy)

result = client.upsert_dns_record(
    "example.ir", "www", "A", content="192.0.2.10", ttl=3600, proxy="cdn-smart-caching"
)
print(result.action)
```

## Rules with conditions

Origin, transform and other rules take `rule_items`: a list of groups (OR) of conditions (AND).
`RuleItem` documents the keys, and `COUNTRY_IRAN` is the country id of Iran.

```python
from parspack import Parspack
from parspack.types import COUNTRY_IRAN, RuleItem

client = Parspack()
inside_iran: RuleItem = {"field": "country", "operation": "equal", "value": COUNTRY_IRAN}
ack = client.cdn.origin_rules.create(
    "123e4567-e89b-12d3-a456-426614174000",
    name="iran-origin",
    type="upstream",
    upstream_ip="192.0.2.20",
    rule_items=[[inside_iran]],
)
print(ack.ok)
```

## Firewall, DDoS and cache

```python
from parspack import Parspack

client = Parspack()
zone_uuid = "123e4567-e89b-12d3-a456-426614174000"
print(client.cdn.firewall.get_ddos_action(zone_uuid))
for rule in client.cdn.firewall.list_rules(zone_uuid):
    print(rule.priority, rule.type, rule.value, rule.action)

# Purging the cache is destructive: allow it for this call only.
print(client.with_options(allow_destructive=True).cdn.cache.purge(zone_uuid).ok)
```

## Reports and plan limits

Some reports are only part of paid CDN plans. On other plans the API answers 403 and the SDK
raises `PlanLimitError`:

```python
from parspack import Parspack, PlanLimitError

client = Parspack()
try:
    logs = client.cdn.reports.list_access_log("123e4567-e89b-12d3-a456-426614174000")
    print(len(logs))
except PlanLimitError as exc:
    print(exc.hint)
```
