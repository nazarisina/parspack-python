# دامنه‌ها

## دسترس‌پذیری و قیمت

```python
from parspack import Parspack

client = Parspack()
print(client.domains.availability.check(domain="example.ir"))
pricing = client.domains.pricing.get()
print(pricing)
```

## دامنه‌های شما

```python
from parspack import Parspack

client = Parspack()
for domain in client.domains.list_iter(perpage=100):
    print(domain.domain, domain.status, domain.expirydate)
```

## نیم‌سرورها

```python
from parspack import Parspack

client = Parspack()
ack = client.domains.update_name_servers(
    "aBc12XyZ9pQm", ns1={"name": "ns1.example.ir"}, ns2={"name": "ns2.example.ir"}
)
print(ack.ok)
```

## ثبت دامنه

ثبت، تمدید و انتقال هزینه‌دارند و بدون `allow_billing=True` رد می‌شوند:

```python
from parspack import Parspack, SafetyError

client = Parspack()
try:
    client.domains.orders.register(data={"domain": "example.ir", "regperiod": 1})
except SafetyError as exc:
    print(exc.reason)
```
