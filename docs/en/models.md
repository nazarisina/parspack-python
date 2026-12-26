# Models

Results are pydantic v2 models generated from the API reference. They are **lenient**:

- unknown fields are kept (`model.model_extra`, and in `model_dump()`);
- every field is optional, so a missing field is `None`;
- when a value does not fit its declared type, the raw value is kept and a warning is logged
  once per field.

```python
from parspack import Parspack

client = Parspack()
vm = client.server.vms.get("63e1-971a-654f-6bac")
print(vm.name, vm.status)
print(vm.model_dump(exclude_none=True).keys())
```

Fields whose wire name is not a valid Python name get an alias: `from` is `from_`, and a
dump with `by_alias=True` gives the wire names back.

## Strict mode

`strict_models=True` raises `ResponseValidationError` instead of keeping a mismatching value.
Use it in tests to notice API drift early.

```python
from parspack import Parspack

client = Parspack(strict_models=True)
print(client.server.sizes.list()[0].slug)
```

## Acknowledgements and untyped results

Operations that only report success return `Ack(ok, message, code, data, raw)`. Operations
without a documented body schema return the unwrapped JSON (`Any`). The full response is
always reachable with `client.request(...)`, see [Escape hatches](escape-hatches.md).

```python
from parspack import Parspack

client = Parspack()
ack = client.hosting.php.set_version(209989, version="8.2")
print(ack.ok, ack.message)
```
