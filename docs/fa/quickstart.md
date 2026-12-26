# شروع سریع

## ۱. توکن

در پنل پارس‌پک یک توکن API بسازید و آن را در اختیار SDK بگذارید؛ یا در متغیر محیطی:

```bash
export PARSPACK_API_TOKEN="..."
```

یا با CLI پارس‌پک (`parspack login`) که SDK پروفایل‌هایش را می‌خواند. همهٔ منبع‌ها در
[احراز هویت](auth.md) آمده‌اند.

## ۲. خواندن

```python
from parspack import Parspack

client = Parspack()
print(client)  # the token is always masked

page = client.server.vms.list(per_page=20)
for vm in page:
    print(f"{vm.name:24} {vm.status:8} {vm.vcpus} vCPU {vm.memory} MB")
```

`list()` یک صفحه برمی‌گرداند. `list_iter()` همهٔ صفحه‌ها را پیمایش می‌کند:

```python
from parspack import Parspack

client = Parspack()
zones = client.cdn.zones.list()
for zone in zones:
    print(zone.target_domain, zone.status)
```

## ۳. تغییر دادن

نوشتن‌های معمولی روی کلاینت پیش‌فرض کار می‌کنند. عملیات‌های مخرب و هزینه‌دار به گزینهٔ صریح
نیاز دارند (نگاه کنید به [ایمنی](safety.md)):

```python
from parspack import Parspack, SafetyError

client = Parspack()
try:
    client.server.vms.delete("63e1-971a-654f-6bac")
except SafetyError as exc:
    print(exc.reason)  # destructive: nothing was sent
```

## ۴. بستن کلاینت

کلاینت یک مخزن اتصال نگه می‌دارد. آن را به صورت context manager به کار ببرید یا `close()` را
صدا بزنید:

```python
from parspack import Parspack

with Parspack() as client:
    print(len(client.server.sizes.list()))
```
