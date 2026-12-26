# احراز هویت

## توکن از کجا می‌آید

نخستین منبعی که توکن داشته باشد برنده است:

1. آرگومان `token`: `Parspack(token="...")`؛
2. متغیر محیطی `PARSPACK_API_TOKEN`؛
3. فایل پیکربندی CLI پارس‌پک: پروفایلی که `profile=` نام می‌برد، وگرنه `PARSPACK_PROFILE`،
   وگرنه پروفایل فعال فایل، وگرنه `default`.

با `trust_env=False` منبع‌های ۲ و ۳ کنار گذاشته می‌شوند. پیشوند `Bearer ` و فاصله‌های اضافه،
مانند CLI، حذف می‌شوند.

```python
from parspack import Parspack

client = Parspack(profile="default", trust_env=True)
print(client)
```

فایل پیکربندی CLI، `config.json` در `$PARSPACK_CONFIG_DIR` است اگر تعریف شده باشد؛ وگرنه در
ویندوز `%APPDATA%\parspack\` و در بقیهٔ سیستم‌ها `$XDG_CONFIG_HOME/parspack/` (به طور پیش‌فرض
`~/.config/parspack/`). SDK این فایل را فقط می‌خواند، آن هم با تأخیر و تنها وقتی توکنی داده
نشده باشد.

## توکن جدا برای هر محصول

هر API محصول می‌تواند توکن خودش را داشته باشد. برای عملیاتی از محصول `P`، SDK این را می‌فرستد:

1. `product_tokens[P]` یا `PARSPACK_<P>_TOKEN` (برای نمونه `PARSPACK_CDN_TOKEN`)؛
2. فقط برای PaaS: `paas_api_key` یا `PARSPACK_PAAS_API_KEY` که در سرآیند `x-api-key` فرستاده
   می‌شود؛
3. توکن مشترک.

```python
from parspack import Parspack

client = Parspack(
    token="shared-token",
    product_tokens={"cdn": "cdn-only-token"},
    paas_api_key="paas-key",
)
```

## ۴۰۱ در برابر ۴۰۳

- `AuthenticationError` (HTTP 401): توکن نیست، نادرست است یا منقضی شده. توکن تازه بسازید.
- `PermissionDeniedError` (HTTP 403): توکن معتبر است اما اجازه ندارد: محصول برای حساب فعال
  نیست، توکن دسترسی لازم را ندارد، یا API فقط از نشانی‌های IP مجاز درخواست می‌پذیرد.
  `PlanLimitError` (زیرکلاس آن) یعنی پلن CDN زون این قابلیت را ندارد؛ مشکل از توکن نیست.

## توکن هرگز نشت نمی‌کند

توکن در `repr(client)` و `repr(client.config)` پوشانده می‌شود، در لاگ‌ها و پیام خطاها با
`[REDACTED]` جایگزین می‌شود، و هرگز بخشی از `PreparedRequest` نیست.
