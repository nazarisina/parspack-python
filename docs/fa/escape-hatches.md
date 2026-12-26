# راه‌های گریز

## هر عملیات با شناسه‌اش

`client.request` هر عملیات را با شناسهٔ کاتالوگ آن (همان که `parspack-mcp` و `parspack-cli` به
کار می‌برند) یا با مسیر SDK آن فرا می‌خواند و `APIResponse` برمی‌گرداند:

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

آرگومان‌ها می‌توانند نام پایتونی یا نام اصلی API را داشته باشند؛ آرگومان‌های اعلام‌نشده همان‌طور
فرستاده می‌شوند (در رشتهٔ پرس‌وجو برای GET و در بدنهٔ JSON برای بقیه).

## هر عملیات فهرست، با صفحه‌بندی

```python
from parspack import Parspack

client = Parspack()
for item in client.paginate("cdn_get_service_list"):
    print(item["uuid"])
```

## هر مسیر

`client.raw` فقط به نشانی‌های پایهٔ پیکربندی‌شده درخواست می‌فرستد (توکن هرگز به مبدأ دیگری
فرستاده نمی‌شود). بررسی ایمنی همچنان برقرار است: مسیری که با عملیاتی از کاتالوگ جور باشد مانند
همان عملیات بررسی می‌شود، و `DELETE` ناشناخته به `allow_destructive` نیاز دارد.

```python
from parspack import Parspack

client = Parspack()
response = client.raw.get("/api/public/v1/vms", product="server", params={"per_page": 5})
print(response.status_code)
response = client.raw.get("https://my.parspack.com/cdnapi/external/api/v1/zones")
print(response.data)
```

## دیدن بدون ارسال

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

## کاتالوگ عملیات‌ها

`client.operations` (و همچنین `parspack.OPERATIONS`) هر شناسهٔ عملیات را به توصیف آن نگاشت
می‌کند: متد، مسیر، محصول، پرچم‌های خطر، پارامترها، صفحه‌بندی و شکل پاسخ.

```python
from parspack import OPERATIONS

op = OPERATIONS["server_destroy_an_existing_vm"]
print(op.method, op.path, op.sdk_path, op.destructive, op.billable)
print(sum(1 for o in OPERATIONS.values() if o.billable))
```
