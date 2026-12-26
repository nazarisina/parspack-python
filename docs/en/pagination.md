# Pagination

A list method returns one `Page`: a sequence of items with the paging information of the
response.

```python
from parspack import Parspack

client = Parspack()
page = client.server.vms.list(per_page=50)
print(len(page), page.info.current, page.info.has_next)
for vm in page:
    print(vm.name)
```

Every list method that the API pages has an `_iter` twin that fetches the following pages as
you consume it:

```python
from parspack import Parspack

client = Parspack()
for vm in client.server.vms.list_iter(per_page=100):
    print(vm.id, vm.name)
```

A paginator also offers:

```python
from parspack import Parspack

client = Parspack()
paginator = client.ssl.orders.list_iter()
first = paginator.first()  # one request
some = paginator.to_list(limit=10)  # stops after 10 items
for page in paginator.pages(max_pages=2):  # page by page
    print(len(page))
```

## How the end is detected

The SDK reads the paging fields of each API family (`links`/`meta` of Cloud Server, `meta` of
CDN, Laravel paginators of SSL and Domains, `links` and `meta` of Hosting) and stops when there
is no next page, when a page is empty, or when a page repeats the previous one.

For any operation, `client.paginate(operation_id, **args)` gives a paginator over plain
dictionaries; see [Escape hatches](escape-hatches.md).
