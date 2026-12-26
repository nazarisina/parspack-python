# کمکی‌ها

کمکی‌ها متدهای هر دو کلاینت هستند و فقط بر پایهٔ عملیات‌های عمومی ساخته شده‌اند؛ پس بررسی‌های
ایمنی، تلاش دوباره و لاگ برای هر فراخوانی آن‌ها هم اعمال می‌شود.

| کمکی | خروجی | کار |
|---|---|---|
| `wait_for_action(action_id, *, vm_id=None, reserved_ip=None, timeout=300, poll_interval=5, on_poll=None)` | `Action` | وضعیت یک action سرور ابری را تا پایان دنبال می‌کند؛ در شکست `ActionFailedError` و در پایان مهلت `WaitTimeoutError` |
| `find_vm(query, *, max_pages=20)` | `List[VmMatch]` | VMهایی که با شناسه، IP (از جمله IP رزروشده)، نام دقیق یا بخشی از نام جور هستند، بهترین اول |
| `resolve_vm(query)` | `Vm` | دقیقاً یک VM؛ وگرنه `AmbiguousMatchError` یا `LookupFailedError` |
| `find_zone(query)` | `List[ZoneMatch]` | زون‌های CDN که با uuid، دامنه، زیردامنه یا URL جور هستند |
| `resolve_zone(query)` | `Zone` | دقیقاً یک زون؛ زیردامنه به دقیق‌ترین زون والدش می‌رسد |
| `upsert_dns_record(zone, host, type, *, content=None, records=None, ttl=None, proxy=None, mode="replace")` | `DnsUpsertResult` | رکوردهای یک میزبان و یک نوع را می‌سازد یا به‌روز می‌کند |
| `account_overview(*, products=None, max_items=50)` | `AccountOverview` | برای هر محصول یک فراخوانی فهرست؛ شکست یک محصول گزارش می‌شود، نه پرتاب |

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

## ساخت یا به‌روزرسانی رکوردهای DNS

`mode="replace"` (پیش‌فرض) رکوردهای آن میزبان و نوع را دقیقاً همان‌هایی می‌کند که داده‌اید.
حذف رکوردهای اضافه مخرب است، پس روی کلاینت پیش‌فرض این کمکی پیش از هر نوشتنی رد می‌کند و
`mode="append"` را پیشنهاد می‌دهد. `mode="append"` فقط محتواهای غایب را می‌افزاید.

```python
from parspack import Parspack

client = Parspack()
result = client.upsert_dns_record(
    "example.ir", "@", "TXT", records=[{"content": "v=spf1 -all"}], mode="append"
)
print(result.action, result.records)
```

اگر قدمی پس از یک نوشتن موفق شکست بخورد، `PartialFailureError` پرتاب می‌شود؛ `result.steps` آن
کارهای انجام‌شده را فهرست می‌کند.
