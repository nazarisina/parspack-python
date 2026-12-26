# PaaS

PaaS requests carry a `namespace` header. Pass `namespace=` to a call, or set a default with
`paas_namespace=` (or `PARSPACK_PAAS_NAMESPACE`). The PaaS API also accepts an API key
(`paas_api_key=`), sent as `x-api-key`.

## Applications

```python
from parspack import Parspack

client = Parspack(paas_namespace="test-paas")
for app in client.paas.applications.list():
    print(app.metadata.name if app.metadata else None, app.status.phase if app.status else None)
```

## Builds, environment and logs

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

## Updating environment variables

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
