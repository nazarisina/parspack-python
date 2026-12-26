# ناهمگام

`AsyncParspack` همان متدهای `Parspack` را دارد؛ هر کدام یک awaitable برمی‌گرداند و هر متد
`_iter` یک صفحه‌بند ناهمگام.

```python
import asyncio

from parspack import AsyncParspack


async def main() -> None:
    async with AsyncParspack(read_only=True) as client:
        sizes, regions, images = await asyncio.gather(
            client.server.sizes.list(),
            client.server.regions.list(),
            client.server.images.list(),
        )
        print(len(sizes), len(regions), len(images))
        async for vm in client.server.vms.list_iter():
            print(vm.name)


asyncio.run(main())
```

## کلاینت httpx خودتان

برای اشتراک مخزن اتصال یا پیکربندی transport، محدودیت‌ها یا پراکسی، `http_client=` بدهید.
SDK کلاینتی را که خودش نساخته نمی‌بندد.

```python
import asyncio

import httpx

from parspack import AsyncParspack


async def main() -> None:
    async with httpx.AsyncClient(timeout=20) as http:
        client = AsyncParspack(http_client=http)
        print(len(await client.cdn.zones.list()))


asyncio.run(main())
```

## FastAPI

برای تمام عمر برنامه یک کلاینت بسازید:

```python test="skip"
from contextlib import asynccontextmanager

from fastapi import FastAPI

from parspack import AsyncParspack


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with AsyncParspack(read_only=True) as client:
        app.state.parspack = client
        yield


app = FastAPI(lifespan=lifespan)


@app.get("/zones")
async def zones() -> list:
    page = await app.state.parspack.cdn.zones.list()
    return [zone.target_domain for zone in page]
```
