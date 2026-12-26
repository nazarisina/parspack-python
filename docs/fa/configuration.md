# پیکربندی

```python
import httpx

from parspack import Parspack

client = Parspack(
    timeout=httpx.Timeout(30.0, connect=5.0),  # or a number of seconds
    max_retries=5,
    retry_base_delay=0.5,
    retry_max_delay=30.0,
    lang="fa",  # Accept-Language
    user_agent="my-tool/1.0",  # prefixed to the SDK's User-Agent
    strict_models=False,
)
```

| آرگومان | پیش‌فرض | توضیح |
|---|---|---|
| `timeout` | ۳۰ ثانیه (اتصال ۱۰ ثانیه) | ثانیه یا `httpx.Timeout` |
| `max_retries` | 3 | `0` تلاش دوباره را خاموش می‌کند |
| `lang` | `en` | در `Accept-Language` فرستاده می‌شود |
| `proxy` | ندارد | نشانی پراکسی HTTP(S)؛ نه همراه با `http_client` |
| `http_client` | ندارد | `httpx.Client` یا `httpx.AsyncClient` خودتان؛ SDK هرگز آن را نمی‌بندد |
| `base_urls` | پارس‌پک | نشانی پایهٔ هر محصول، برای نمونه برای سرور آزمایشی |
| `paas_namespace` | ندارد | مقدار پیش‌فرض سرآیند `namespace` در PaaS |
| `trust_env` | `True` | `False`: نادیده گرفتن متغیرهای محیطی، پروفایل CLI و متغیرهای پراکسی |

هر متد، برای هر فراخوانی، `request_options` هم می‌پذیرد:

```python
from parspack import Parspack

client = Parspack()
zones = client.cdn.zones.list(
    request_options={"timeout": 10, "max_retries": 0, "extra_headers": {"X-Trace": "1"}},
)
```

## متغیرهای محیطی

فقط با `trust_env=True` و فقط وقتی آرگومان داده نشده باشد خوانده می‌شوند:

| متغیر | معنا |
|---|---|
| `PARSPACK_API_TOKEN` | توکن مشترک |
| `PARSPACK_<PRODUCT>_TOKEN` | توکن یک محصول (`SERVER`، `CDN`، `SSL`، `DOMAIN`، `HOSTING`، `PAAS`) |
| `PARSPACK_PAAS_API_KEY` | کلید API در PaaS (`x-api-key`) |
| `PARSPACK_PROFILE`، `PARSPACK_CONFIG_DIR` | نام پروفایل CLI و پوشهٔ پیکربندی |
| `PARSPACK_BASE_URL_<PRODUCT>` | نشانی پایهٔ یک محصول |
| `PARSPACK_LANG`، `PARSPACK_TIMEOUT_MS`، `PARSPACK_MAX_RETRIES`، `PARSPACK_PAAS_NAMESPACE` | پیش‌فرض‌ها |
| `PARSPACK_READ_ONLY`، `PARSPACK_DENY_OPERATIONS`، `PARSPACK_PRODUCTS`، `PARSPACK_ALLOW_DESTRUCTIVE`، `PARSPACK_ALLOW_BILLING` | نگاه کنید به [ایمنی](safety.md) |

## لاگ

SDK در لاگر `parspack` می‌نویسد و هیچ handlerی اضافه نمی‌کند. DEBUG هر درخواست و پاسخ را نشان
می‌دهد، INFO هر تلاش دوباره را، و WARNING ناسازگاری‌های تجزیهٔ آسان‌گیر و عملیات‌های منسوخ را.
اعتبارنامه‌ها و فیلدهای بدنه که شبیه راز هستند پوشانده می‌شوند.

```python
import logging

logging.basicConfig()
logging.getLogger("parspack").setLevel(logging.DEBUG)
```
