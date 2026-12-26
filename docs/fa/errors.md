# خطاها

همهٔ استثناها از `parspack.ParspackError` مشتق می‌شوند.

```
ParspackError
├── ConfigError
│   └── MissingTokenError
├── InvalidRequestError            (also a ValueError)
├── SafetyError
├── APIConnectionError
│   └── APITimeoutError
├── APIError                       HTTP status outside 2xx
│   ├── BadRequestError            400
│   ├── AuthenticationError        401
│   ├── PermissionDeniedError      403
│   │   └── PlanLimitError         403, CDN plan does not include the feature
│   ├── NotFoundError              404
│   ├── ConflictError              409
│   ├── ValidationError            422
│   ├── RateLimitError             429
│   └── ServerError                5xx
├── ResponseValidationError        strict_models=True and the body does not fit
├── ActionFailedError, WaitTimeoutError
├── LookupFailedError
│   └── AmbiguousMatchError
└── PartialFailureError
```

`APIError` این‌ها را دارد: `status`، `code`، `message`، `body` (با رازهای پوشانده‌شده)،
`request_id`، `operation_id`، `method`، `url`، `attempts` و یک `hint` که قدم بعدی را می‌گوید.

```python
from parspack import APIError, NotFoundError, Parspack

client = Parspack()
try:
    vm = client.server.vms.get("63e1-971a-654f-6bac")
except NotFoundError:
    vm = None
except APIError as exc:
    print(exc.status, exc.code, exc.hint)
    raise
```

## خطاهای اعتبارسنجی

`ValidationError.errors` چهار شکل بدنهٔ خطای API را به `{field: [messages]}` یکسان می‌کند:

```python
from parspack import Parspack, ValidationError

client = Parspack()
try:
    client.cdn.dns_records.create(
        "123e4567-e89b-12d3-a456-426614174000",
        host="www",
        type="A",
        ttl=3600,
        proxy="direct",
        record={"ip": "192.0.2.10"},
    )
except ValidationError as exc:
    for field, messages in exc.errors.items():
        print(field, messages)
```

## تلاش دوباره

خطاهای اتصال، پایان مهلت، و پاسخ‌های 429 و 5xx دوباره فرستاده می‌شوند (به طور پیش‌فرض سه بار،
با فاصلهٔ نمایی و تصادفی و با رعایت `Retry-After`) هرگاه تکرار درخواست بی‌خطر باشد: GET، PUT و
DELETE همیشه؛ POST و PATCH فقط برای خطای اتصالی که پیش از ارسال درخواست رخ داده، یا وقتی
`request_options={"idempotent": True}` بدهید. فراخوانی‌های هزینه‌دار پس از پاسخ سرور هرگز تکرار
نمی‌شوند.
