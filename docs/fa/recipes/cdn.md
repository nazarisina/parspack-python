# CDN

## زون‌ها

```python
from parspack import Parspack

client = Parspack()
for zone in client.cdn.zones.list():
    print(zone.uuid, zone.target_domain, zone.status, zone.plan)

zone = client.resolve_zone("www.example.ir")  # a subdomain resolves to its zone
print(zone.uuid)
```

## رکوردهای DNS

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

## قاعده‌های شرطی

قاعده‌های origin، transform و دیگر قاعده‌ها `rule_items` می‌گیرند: فهرستی از گروه‌ها (OR) که هر
گروه فهرستی از شرط‌هاست (AND). `RuleItem` کلیدها را مستند می‌کند و `COUNTRY_IRAN` شناسهٔ کشور
ایران است.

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

## فایروال، DDoS و کش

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

## گزارش‌ها و محدودیت پلن

برخی گزارش‌ها فقط در پلن‌های پولی CDN هستند. در پلن‌های دیگر API پاسخ 403 می‌دهد و SDK
`PlanLimitError` می‌دهد:

```python
from parspack import Parspack, PlanLimitError

client = Parspack()
try:
    logs = client.cdn.reports.list_access_log("123e4567-e89b-12d3-a456-426614174000")
    print(len(logs))
except PlanLimitError as exc:
    print(exc.hint)
```
