# PaaS

درخواست‌های PaaS سرآیند `namespace` دارند. در هر فراخوانی `namespace=` بدهید، یا با
`paas_namespace=` (یا `PARSPACK_PAAS_NAMESPACE`) مقدار پیش‌فرض بگذارید. API پلتفرم یک کلید API
هم می‌پذیرد (`paas_api_key=`) که در `x-api-key` فرستاده می‌شود.

## اپلیکیشن‌ها

```python
from parspack import Parspack

client = Parspack(paas_namespace="test-paas")
for app in client.paas.applications.list():
    print(app.metadata.name if app.metadata else None, app.status.phase if app.status else None)
```

## بیلدها، محیط و لاگ‌ها

```python
from parspack import Parspack

client = Parspack(paas_namespace="test-paas")
kind, name = "deploymentconfig", "bdd-n8n-1a2b"
for build in client.paas.applications.list_builds(kind, name):
    print(build)
for variable in client.paas.environment.get_variables(kind, name):
    print(variable)
pods = client.paas.applications.list_pods(kind, name)
print(len(pods))
```

## به‌روزرسانی متغیرهای محیطی

```python
from parspack import Parspack

client = Parspack(paas_namespace="test-paas")
ack = client.paas.environment.update_variables(
    "deploymentconfig",
    "bdd-n8n-1a2b",
    containers=[{"name": "app", "env": [{"name": "LOG_LEVEL", "value": "info"}]}],
)
print(ack.ok)
```
