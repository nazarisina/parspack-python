# هاست

## هاست‌ها

```python
from parspack import Parspack

client = Parspack()
for host in client.hosting.hosts.list():
    print(host.id, host.domain, host.status, host.plan)
```

## حساب‌های ایمیل و پایگاه‌های داده

```python
from parspack import Parspack

client = Parspack()
host_id = 209989
for account in client.hosting.emails.list(host_id, domain="example.ir"):
    print(account)
for database in client.hosting.databases.list(host_id, with_prefix=1):
    print(database)
```

## پشتیبان‌ها و PHP

```python
from parspack import Parspack

client = Parspack()
host_id = 209989
for backup in client.hosting.backups.list(host_id):
    print(backup)
print(client.hosting.php.get_versions(host_id))
print(client.hosting.php.set_version(host_id, version="8.2").ok)
```
