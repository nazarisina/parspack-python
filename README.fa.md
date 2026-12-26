# parspack

<div dir="rtl">

[English](README.md) · **فارسی**

کیت توسعهٔ غیررسمی و تایپ‌شدهٔ پایتون برای APIهای عمومی پارس‌پک: سرور ابری، CDN، SSL، دامنه،
هاست و PaaS. همهٔ ۴۹۰ عملیات، یک کلاینت همگام و یک کلاینت ناهمگام، و ایمن به طور پیش‌فرض.

> غیررسمی. این پروژه وابسته به پارس‌پک نیست و از سوی پارس‌پک تأیید یا پشتیبانی نمی‌شود. «Parspack» علامت تجاری مالک آن است.

## نصب

</div>

```bash
pip install parspack
```

<div dir="rtl">

پایتون ۳٫۹ تا ۳٫۱۴. وابسته به `httpx`، `pydantic` نسخهٔ ۲ و `typing-extensions`.

## شروع سی‌ثانیه‌ای

</div>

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

<div dir="rtl">

هر متد تایپ‌شده است، شناسهٔ عملیاتش را در توضیحش دارد، و یک مدل pydantic، یک `Page` از مدل‌ها
یا یک `Ack` برمی‌گرداند.

## احراز هویت

توکن از آرگومان `token=` می‌آید، وگرنه از `PARSPACK_API_TOKEN`، وگرنه از پروفایل CLI
پارس‌پک (`profile=`، `PARSPACK_PROFILE`، پروفایل فعال). هر محصول می‌تواند توکن خودش را داشته
باشد (`product_tokens={"cdn": ...}` یا `PARSPACK_CDN_TOKEN`) و PaaS کلید API هم می‌پذیرد
(`paas_api_key=`). توکن‌ها در `repr`، لاگ‌ها و خطاها پوشانده می‌شوند.

## پیش‌فرض‌های ایمنی

کلاینت پیش‌فرض می‌خواند و نوشتن‌های معمولی را انجام می‌دهد. ۷۱ عملیات مخرب و ۳۱ عملیات
هزینه‌دار، پیش از ارسال هر چیزی، `SafetyError` می‌دهند تا وقتی اجازه بدهید:

</div>

```python
from parspack import Parspack, SafetyError

client = Parspack()
try:
    client.server.vms.delete("63e1-971a-654f-6bac")
except SafetyError as exc:
    print(exc)  # ... is destructive and was not sent. Pass allow_destructive=True ...

client.with_options(allow_destructive=True).server.vms.delete("63e1-971a-654f-6bac")
```

<div dir="rtl">

`read_only=True`، `deny_operations=[...]` (شناسه‌ها، مسیرهای SDK، الگوها) و `products=[...]`
کلاینت را محدودتر می‌کنند؛ متغیرهای `PARSPACK_READ_ONLY` و `PARSPACK_DENY_OPERATIONS` فقط
می‌توانند آن را سخت‌گیرتر کنند.

## صفحه‌بندی

`list()` یک `Page` برمی‌گرداند؛ همزاد `_iter` همهٔ صفحه‌ها را پیمایش می‌کند:

</div>

```python
from parspack import Parspack

client = Parspack()
page = client.server.vms.list(per_page=50)
print(len(page), page.info.has_next)
names = [vm.name for vm in client.server.vms.list_iter(per_page=100)]
first_order = client.ssl.orders.list_iter().first()
```

<div dir="rtl">

## خطاها

همهٔ استثناها از `ParspackError` مشتق می‌شوند. خطاهای HTTP زیرکلاس‌های `APIError` هستند
(`AuthenticationError`، `PermissionDeniedError`، `PlanLimitError`، `NotFoundError`،
`ValidationError`، `RateLimitError`، `ServerError` و ...) و `status`، `code`، `request_id` و یک
`hint` دارند. درخواست‌های بی‌خطر در خطای اتصال، 429 و 5xx دوباره فرستاده می‌شوند.

</div>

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

<div dir="rtl">

## ناهمگام

</div>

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

<div dir="rtl">

## کمکی‌ها

`wait_for_action`، `find_vm`، `resolve_vm`، `find_zone`، `resolve_zone`،
`upsert_dns_record` و `account_overview`، روی هر دو کلاینت:

</div>

```python
from parspack import Parspack

client = Parspack()
print(client.account_overview().summary)
result = client.upsert_dns_record("example.ir", "www", "A", content="192.0.2.10", ttl=3600)
print(result.action)
```

<div dir="rtl">

## راه‌های گریز

</div>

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

<div dir="rtl">

`client.raw.get/post/put/patch/delete` به مسیرهایی می‌رسند که کاتالوگ پوشش نمی‌دهد؛ فقط روی
نشانی‌های پایهٔ پیکربندی‌شده و همچنان پشت بررسی‌های ایمنی.

## سازگاری با پروفایل‌های parspack-cli

SDK فایل `config.json` مربوط به CLI پارس‌پک را می‌خواند (و هرگز نمی‌نویسد)، پس `parspack login`
برای احراز هویت هر دو کافی است. شناسهٔ عملیات‌ها، پرچم‌های خطر و الگوهای ممنوع همان‌های
`parspack-mcp` و `parspack-cli` هستند.

## مستندات

مستندات کامل به انگلیسی و فارسی: <https://nazarisina.github.io/parspack-python/fa/>
(شروع سریع، احراز هویت، ایمنی، صفحه‌بندی، خطاها، ناهمگام، پیکربندی، مدل‌ها، دستورهای هر محصول،
کمکی‌ها، راه‌های گریز و مرجع API).

## مشارکت

نگاه کنید به [CONTRIBUTING.md](CONTRIBUTING.md). کد تولیدشده را `python -m codegen` از مرجع API
موجود در `spec/` می‌سازد؛ آن را دستی ویرایش نکنید. گزارش مشکلات امنیتی:
[SECURITY.md](SECURITY.md).

## مجوز

MIT. نگاه کنید به [LICENSE](LICENSE).

</div>
