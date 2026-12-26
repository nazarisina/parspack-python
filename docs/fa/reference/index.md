# مرجع API

<!-- این صفحه را `python -m codegen` می‌سازد؛ آن را ویرایش نکنید. -->

همهٔ عملیات‌های مشخصه، به تفکیک محصول و فضای نام. هر متد هم روی `Parspack` و هم روی `AsyncParspack` (با `await`) وجود دارد. متدهای *paginated* یک همزاد `<name>_iter` هم دارند که روی همهٔ صفحه‌ها پیمایش می‌کند.

## محصولات

- [Cloud Server](server.md): `client.server`, 44 عملیات
- [CDN](cdn.md): `client.cdn`, 108 عملیات
- [SSL](ssl.md): `client.ssl`, 11 عملیات
- [Domains](domain.md): `client.domains`, 34 عملیات
- [Hosting](hosting.md): `client.hosting`, 162 عملیات
- [PaaS](paas.md): `client.paas`, 131 عملیات

- [کلاینت‌ها، خطاها و صفحه‌بندی](client.md)
