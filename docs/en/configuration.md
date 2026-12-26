# Configuration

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

| Argument | Default | Notes |
|---|---|---|
| `timeout` | 30 s (connect 10 s) | seconds or `httpx.Timeout` |
| `max_retries` | 3 | `0` disables retries |
| `lang` | `en` | sent as `Accept-Language` |
| `proxy` | none | an HTTP(S) proxy URL; not together with `http_client` |
| `http_client` | none | your own `httpx.Client` / `httpx.AsyncClient`; never closed by the SDK |
| `base_urls` | Parspack | per-product base URL, e.g. for a test server |
| `paas_namespace` | none | default value of the PaaS `namespace` header |
| `trust_env` | `True` | `False`: ignore environment variables, the CLI profile and proxy variables |

Per call, every method accepts `request_options`:

```python
from parspack import Parspack

client = Parspack()
zones = client.cdn.zones.list(
    request_options={"timeout": 10, "max_retries": 0, "extra_headers": {"X-Trace": "1"}},
)
```

## Environment variables

Read only with `trust_env=True` and only when the argument is not given:

| Variable | Meaning |
|---|---|
| `PARSPACK_API_TOKEN` | shared token |
| `PARSPACK_<PRODUCT>_TOKEN` | token of one product (`SERVER`, `CDN`, `SSL`, `DOMAIN`, `HOSTING`, `PAAS`) |
| `PARSPACK_PAAS_API_KEY` | PaaS API key (`x-api-key`) |
| `PARSPACK_PROFILE`, `PARSPACK_CONFIG_DIR` | CLI profile name and config directory |
| `PARSPACK_BASE_URL_<PRODUCT>` | base URL of one product |
| `PARSPACK_LANG`, `PARSPACK_TIMEOUT_MS`, `PARSPACK_MAX_RETRIES`, `PARSPACK_PAAS_NAMESPACE` | defaults |
| `PARSPACK_READ_ONLY`, `PARSPACK_DENY_OPERATIONS`, `PARSPACK_PRODUCTS`, `PARSPACK_ALLOW_DESTRUCTIVE`, `PARSPACK_ALLOW_BILLING` | see [Safety](safety.md) |

## Logging

The SDK logs to the `parspack` logger and adds no handler. DEBUG shows each request and
response, INFO each retry, WARNING lenient-parse mismatches and deprecated operations.
Credentials and secret-looking body fields are redacted.

```python
import logging

logging.basicConfig()
logging.getLogger("parspack").setLevel(logging.DEBUG)
```
