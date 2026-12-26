# Async

`AsyncParspack` has the same methods as `Parspack`; each returns an awaitable, and every
`_iter` method returns an async paginator.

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

## Your own httpx client

Pass `http_client=` to share a pool or configure transports, limits or proxies yourself. The
SDK does not close a client it did not create.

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

Create one client for the application's lifetime:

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
