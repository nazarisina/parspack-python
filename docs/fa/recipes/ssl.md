# SSL

## محصولات و سفارش‌ها

```python
from parspack import Parspack

client = Parspack()
for product in client.ssl.catalog.list_products():
    print(product)
for order in client.ssl.orders.list_iter():
    print(order["id"], order["domain"], order["status"])
```

## روند سفارش

سفارش گواهی هزینه‌دار است. پس از سفارش، مالکیت دامنه را با یکی از روش‌های چالش ثابت کنید و
سپس گواهی را دریافت کنید.

```python
from parspack import Parspack

client = Parspack(allow_billing=True)
order = client.ssl.orders.create(
    product_slug="positive-ssl", domain="example.ir", billing_cycle="annually"
)
print(order)
```

```python
from parspack import Parspack

client = Parspack()
order_id = "07e0-32ff-f210-b126"
challenge = client.ssl.orders.get_challenge(order_id)
print(challenge)
certificate = client.ssl.certificates.get(order_id)
print(certificate)
```
