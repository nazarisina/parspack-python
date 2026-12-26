# SSL (`client.ssl`)

<!-- این صفحه را `python -m codegen` می‌سازد؛ آن را ویرایش نکنید. -->

11 عملیات.

## `client.ssl.catalog`

General Information

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list_products()` | `GET /api/public/v1/products` | `ssl_get_available_ssl_products` | read-only, paginated | `Page[CatalogProduct]` | Get Available SSL Products |
| `list_countries(*, name=None, per_page=None, page=None)` | `GET /api/public/v1/countries` | `ssl_get_countries_list` | read-only, paginated | `Page[CatalogCountry]` | Get Countries List |
| `list_states(*, country_id=None, name=None, per_page=None, page=None)` | `GET /api/public/v1/states` | `ssl_get_states_provinces_list` | read-only, paginated | `Page[CatalogState]` | Get States/Provinces List |

## `client.ssl.certificates`

SSL Certificate Management

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get(order_id)` | `GET /api/public/v1/order/{order_id}/certificate` | `ssl_get_ssl_certificate` | read-only | `Certificate` | Get SSL Certificate |
| `reissue(order_id, *, csr)` | `POST /api/public/v1/order/{order_id}/reissue` | `ssl_reissue_certificate_with_new_csr` | destructive | `CertificateReissueResult` | Reissue Certificate with New CSR |

## `client.ssl.orders`

SSL Order Processing, SSL Orders

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `process(order_id, *, csr, first_name, last_name, country, city, address, phone, email, postal_code=None, joisocn=None, business_category=None, registration_number=None)` | `POST /api/public/v1/order/{order_id}/process` | `ssl_process_ssl_order_complete_workflow` |  | `OrderProcessResult` | Process SSL Order (Complete Workflow) |
| `get_challenge(order_id)` | `GET /api/public/v1/order/{order_id}/challenge` | `ssl_show_challenge_verification_methods` | read-only | `OrderChallenge` | Show Challenge Verification Methods |
| `reload_challenge(order_id, *, method=None, email_prefix=None)` | `POST /api/public/v1/order/{order_id}/reloadChallenge` | `ssl_reload_challenge_verification_method` |  | `OrderReloadChallengeResult` | Reload Challenge Verification Method |
| `verify_challenge(order_id, *, method)` | `POST /api/public/v1/order/{order_id}/verifyChallenge` | `ssl_verify_domain_ownership_challenge` |  | `OrderVerifyChallengeResult` | Verify Domain Ownership Challenge |
| `list(*, per_page=None, domain=None, level=None, active_services=None, …)` | `GET /api/public/v1/order/index` | `ssl_list_all_ssl_orders` | read-only, paginated | `Page[Any]` | List All SSL Orders |
| `create(*, product_slug, domain, billing_cycle, www=None, promocode=None, sans=None)` | `POST /api/public/v1/order/addOrder` | `ssl_create_a_new_ssl_order` | billable | `Order` | Create a New SSL Order |
