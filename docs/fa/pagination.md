# صفحه‌بندی

متد فهرست یک `Page` برمی‌گرداند: دنباله‌ای از آیتم‌ها همراه با اطلاعات صفحه‌بندی پاسخ.

```python
from parspack import Parspack

client = Parspack()
page = client.server.vms.list(per_page=50)
print(len(page), page.info.current, page.info.has_next)
for vm in page:
    print(vm.name)
```

هر متد فهرستی که API آن را صفحه‌بندی می‌کند یک همزاد `_iter` دارد که هم‌زمان با مصرف شما
صفحه‌های بعدی را می‌گیرد:

```python
from parspack import Parspack

client = Parspack()
for vm in client.server.vms.list_iter(per_page=100):
    print(vm.id, vm.name)
```

صفحه‌بند این‌ها را هم دارد:

```python
from parspack import Parspack

client = Parspack()
paginator = client.ssl.orders.list_iter()
first = paginator.first()  # one request
some = paginator.to_list(limit=10)  # stops after 10 items
for page in paginator.pages(max_pages=2):  # page by page
    print(len(page))
```

## پایان چطور تشخیص داده می‌شود

SDK فیلدهای صفحه‌بندی هر خانوادهٔ API را می‌خواند (`links`/`meta` سرور ابری، `meta` در CDN،
صفحه‌بندهای Laravel در SSL و دامنه، `links` و `meta` در هاست) و وقتی صفحهٔ بعدی نباشد،
صفحه خالی باشد یا صفحه همان صفحهٔ قبلی باشد، متوقف می‌شود.

برای هر عملیاتی، `client.paginate(operation_id, **args)` صفحه‌بندی روی دیکشنری‌های ساده
می‌دهد؛ نگاه کنید به [راه‌های گریز](escape-hatches.md).
