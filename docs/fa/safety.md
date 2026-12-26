# ایمنی

کلاینت پیش‌فرض می‌خواند و نوشتن‌های معمولی را انجام می‌دهد. عملیات‌هایی که چیزی را حذف،
خاموش، بازیابی یا بازنشانی می‌کنند **مخرب** هستند؛ عملیات‌هایی که هزینه دارند **هزینه‌دار**.
هر دو، به صورت محلی و پیش از هر درخواستی، رد می‌شوند تا وقتی اجازه بدهید.

| گزینه | پیش‌فرض | اثر |
|---|---|---|
| `read_only` | `False` | فقط عملیات‌های GET بی‌اثر |
| `allow_destructive` | `False` | اجازهٔ ۷۱ عملیات مخرب |
| `allow_billing` | `False` | اجازهٔ ۳۱ عملیات هزینه‌دار |
| `deny_operations` | `[]` | شناسهٔ عملیات، مسیر SDK یا الگوهایی که همیشه رد می‌شوند |
| `products` | همه | عملیات‌های محصولات دیگر رد می‌شوند |

بررسی‌ها به این ترتیب انجام می‌شوند و نخستین شکست `SafetyError` می‌دهد: فهرست ممنوع، محصول،
فقط‌خواندنی، مخرب، هزینه‌دار.

```python
from parspack import Parspack, SafetyError

client = Parspack()
try:
    client.server.vms.delete("63e1-971a-654f-6bac")
except SafetyError as exc:
    print(exc.operation_id, exc.reason)
    print(exc)
```

## اجازه برای یک فراخوانی

`with_options` کلاینتی برمی‌گرداند که مخزن اتصال را به اشتراک می‌گذارد و تنظیمات دیگری دارد:

```python
from parspack import Parspack

client = Parspack()
client.with_options(allow_destructive=True).server.vms.delete("63e1-971a-654f-6bac")
```

## کلاینت فقط‌خواندنی

```python
from parspack import Parspack

client = Parspack(read_only=True, deny_operations=["cdn.cache.*", "server_*_snapshot"])
print(client.config.read_only)
```

`read_only` چند عملیات GET را هم که وضعیت را تغییر می‌دهند مسدود می‌کند.

## دروازه‌های آرگومان

برخی عملیات‌ها فقط برای مقدارهای خاصی از آرگومان پرخطرند. `server.vm_actions.create` برای
`type` برابر `power_off, restore, rebuild, password_reset, disable_backups` مخرب و برای
`enable_backups, resize, snapshot, change_backup_policy` هزینه‌دار است.
`server.reserved_ip_actions.create` برای `unassign` مخرب است.

```python
from parspack import Parspack

client = Parspack()
action = client.server.vm_actions.create("63e1-971a-654f-6bac", type="reboot")
print(action.status)
```

## متغیرهای محیطی

محیط می‌تواند کلاینت را آزادانه سخت‌گیرتر کند، اما فقط جایی آن را آسان‌گیرتر می‌کند که کد
تصمیمی نگرفته باشد:

| متغیر | قاعده |
|---|---|
| `PARSPACK_READ_ONLY` | فقط‌خواندنی وقتی آرگومان یا متغیر true باشد |
| `PARSPACK_DENY_OPERATIONS` | جداشده با ویرگول؛ به آرگومان افزوده می‌شود |
| `PARSPACK_PRODUCTS` | با آرگومان اشتراک گرفته می‌شود |
| `PARSPACK_ALLOW_DESTRUCTIVE` | فقط وقتی `allow_destructive` داده نشده باشد |
| `PARSPACK_ALLOW_BILLING` | فقط وقتی `allow_billing` داده نشده باشد |

`with_options` پرچم فقط‌خواندنی و فهرست ممنوع محیط را پابرجا نگه می‌دارد.
