# مدل‌ها

نتیجه‌ها مدل‌های pydantic نسخهٔ ۲ هستند که از مرجع API ساخته شده‌اند. این مدل‌ها **آسان‌گیر**
هستند:

- فیلدهای ناشناخته نگه داشته می‌شوند (`model.model_extra` و در `model_dump()`)؛
- همهٔ فیلدها اختیاری‌اند، پس فیلد غایب `None` است؛
- وقتی مقداری با نوع اعلام‌شده‌اش جور نباشد، مقدار خام نگه داشته می‌شود و برای هر فیلد یک بار
  هشدار لاگ می‌شود.

```python
from parspack import Parspack

client = Parspack()
vm = client.server.vms.get("63e1-971a-654f-6bac")
print(vm.name, vm.status)
print(vm.model_dump(exclude_none=True).keys())
```

فیلدهایی که نامشان در API نام معتبر پایتون نیست، alias می‌گیرند: `from` می‌شود `from_`، و
`model_dump(by_alias=True)` نام‌های اصلی را برمی‌گرداند.

## حالت سخت‌گیر

`strict_models=True` به جای نگه داشتن مقدار ناسازگار، `ResponseValidationError` می‌دهد. در
آزمون‌ها از آن استفاده کنید تا تغییرات API زود دیده شوند.

```python
from parspack import Parspack

client = Parspack(strict_models=True)
print(client.server.sizes.list()[0].slug)
```

## تأییدها و نتیجه‌های بی‌نوع

عملیات‌هایی که فقط موفقیت را گزارش می‌کنند `Ack(ok, message, code, data, raw)` برمی‌گردانند.
عملیات‌هایی که طرح بدنهٔ مستندی ندارند JSON بازشده (`Any`) را برمی‌گردانند. پاسخ کامل همیشه با
`client.request(...)` در دسترس است؛ نگاه کنید به [راه‌های گریز](escape-hatches.md).

```python
from parspack import Parspack

client = Parspack()
ack = client.hosting.php.set_version(209989, version="8.2")
print(ack.ok, ack.message)
```
