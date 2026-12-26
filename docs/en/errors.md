# Errors

Every exception derives from `parspack.ParspackError`.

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

`APIError` carries `status`, `code`, `message`, `body` (secrets redacted), `request_id`,
`operation_id`, `method`, `url`, `attempts` and a `hint` that says what to do next.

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

## Validation errors

`ValidationError.errors` normalises the four error-body forms of the API into
`{field: [messages]}`:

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

## Retries

Connection errors, timeouts, 429 and 5xx answers are retried (three times by default, with
exponential backoff and jitter, honouring `Retry-After`) when the request is safe to repeat:
GET, PUT and DELETE always; POST and PATCH only for connection errors that happened before
the request was sent, or when you pass `request_options={"idempotent": True}`. Billable calls
are never retried after the server answered.
