# Domains (`client.domains`)

<!-- این صفحه را `python -m codegen` می‌سازد؛ آن را ویرایش نکنید. -->

34 عملیات.

## `client.domains` (ریشهٔ محصول)

Domain

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get_features(domain_id)` | `GET /api/chost/v1/domains/domain/{domainId}/features` | `domain_get_domain_features` | read-only, paginated | `Page[DomainFeature]` | Get Domain Features |
| `get_invoice(domain_id)` | `GET /api/chost/v1/domains/domain/{domainId}/invoice` | `domain_get_domain_invoice` | read-only | `DomainInvoice` | Get Domain Invoice |
| `update_lock(domain_id, *, lockstatus)` | `PUT /api/chost/v1/domains/domain/{domainId}/lock` | `domain_update_domain_lock` |  | `Ack` | Update Domain Lock |
| `get_name_servers(domain_id)` | `GET /api/chost/v1/domains/domain/{domainId}/nameservers` | `domain_get_name_servers` | read-only | `DomainNameServers` | Get Name Servers |
| `update_name_servers(domain_id, *, ns1, ns2, ns3=None, ns4=None)` | `PUT /api/chost/v1/domains/domain/{domainId}/nameservers` | `domain_update_name_servers` |  | `Ack` | Update Name Servers |
| `list_private_name_servers(domain_id)` | `GET /api/chost/v1/domains/domain/{domainId}/private-nameservers` | `domain_list_private_name_servers` | read-only, paginated | `Page[DomainPrivateNameServer]` | List Private Name Servers |
| `add_private_name_server(domain_id, *, host, ips)` | `POST /api/chost/v1/domains/domain/{domainId}/private-nameservers` | `domain_add_private_name_server` |  | `Ack` | Add Private Name Server |
| `update_private_name_server(domain_id, *, current_hostname, new_hostname=None, add_ips=None, remove_ips=None)` | `PUT /api/chost/v1/domains/domain/{domainId}/private-nameservers` | `domain_update_private_name_server` |  | `Ack` | Update Private Name Server |
| `delete_private_name_server(domain_id, ns_host)` | `DELETE /api/chost/v1/domains/domain/{domainId}/private-nameservers/{nsHost}` | `domain_delete_private_name_server` | destructive | `Ack` | Delete Private Name Server |
| `get_whois_protection(domain_id)` | `GET /api/chost/v1/domains/domain/{domainId}/whois/protection` | `domain_get_whois_protection` | read-only | `DomainWhoisProtection` | Get Whois Protection |
| `update_whois_protection(domain_id, *, status)` | `PUT /api/chost/v1/domains/domain/{domainId}/whois/protection` | `domain_update_whois_protection` |  | `DomainUpdateWhoisProtectionResult` | Update Whois Protection |
| `get_whois_information(domain_id)` | `GET /api/chost/v1/domains/domain/{domainId}/whois/information` | `domain_get_domain_whois_information` | read-only | `DomainWhoisInformation` | Get domain WHOIS information. |
| `update_whois_information(domain_id, *, first_name, last_name, email, address1, city, state, zip, country, tel_country_code, telephone, address2=None, company=None)` | `PUT /api/chost/v1/domains/domain/{domainId}/whois/information` | `domain_update_whois_information` |  | `Ack` | Update Whois Information |
| `send_epp_code(domain_id, *, otp=None)` | `GET /api/chost/v1/domains/domain/{domainId}/epp-code` | `domain_send_domain_epp_code` | read-only | `DomainSendEppCode` | Send Domain Epp Code |
| `get_ir_renew_periods(*, domain, email=None, nichandle=None)` | `POST /api/chost/v1/domains/domain/ir-renew-periods` | `domain_get_ir_domain_renew_periods` |  | `DomainGetIrRenewPeriodsResult` | Get Ir Domain Renew Periods |
| `get_renew_periods(domain_id)` | `GET /api/chost/v1/domains/domain/{domainId}/renew-periods` | `domain_get_domain_renew_periods` | read-only | `DomainRenewPeriods` | Get Domain Renew Periods |
| `create_renew_invoice(domain_id, *, reg_period)` | `POST /api/chost/v1/domains/domain/{domainId}/renew-invoice` | `domain_renew_domain_invoice` | billable | `Any` | Renew Domain Invoice |
| `retry_transfer(domain_id, *, eppcode=None, contact_id=None)` | `PUT /api/chost/v1/domains/domain/{domainId}/retry-transfer` | `domain_retry_transfer_domain` | billable | `Ack` | Retry Transfer Domain |
| `retry_register(domain_id, *, contact_id=None, nichandle=None, email=None)` | `PUT /api/chost/v1/domains/domain/{domainId}/retry-register` | `domain_retry_register_domain` | billable | `Ack` | Retry Register Domain |
| `list(*, perpage=None, page=None)` | `GET /api/chost/v1/domains/domain/list` | `domain_list_domains` | read-only, paginated | `Page[Domain]` | List Domains |
| `get(domain_id)` | `GET /api/chost/v1/domains/domain/{domainId}` | `domain_get_domain_details_by_hash` | read-only | `Domain` | Get Domain Details by Hash |

## `client.domains.availability`

Availability

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `check(*, domain)` | `GET /api/chost/v1/domains/available/domain` | `domain_domain_availability_check` | read-only | `AvailabilityCheck` | Domain Availability Check |
| `check_transfer(*, domain)` | `GET /api/chost/v1/domains/available/domain-transfer` | `domain_domain_transfer_availability_check` | read-only | `AvailabilityCheckTransfer` | Domain Transfer Availability Check |
| `check_bulk(*, data)` | `POST /api/chost/v1/domains/available/bulk/availability` | `domain_domain_availability_bulk_check` |  | `Ack` | Domain Availability Bulk check |

## `client.domains.contacts`

Contacts

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list()` | `GET /api/chost/v1/domains/contacts` | `domain_get_contacts` | read-only, paginated | `Page[Contact]` | Get Contacts |
| `create(*, firstname, lastname, email, address1, city, state, zipcode, country, address2=None, phonenumber=None, additional=None)` | `POST /api/chost/v1/domains/contacts` | `domain_create_contact` |  | `Contact` | Create Contact |
| `update(id, *, firstname, lastname, email, address1, city, state, zipcode, country, address2=None, phonenumber=None, additional=None)` | `PUT /api/chost/v1/domains/contacts/{id}` | `domain_update_contact` |  | `Ack` | Update Contact |
| `delete(contact_id)` | `DELETE /api/chost/v1/domains/contacts/{contact_id}` | `domain_delete_contact` | destructive | `Ack` | Delete Contact |

## `client.domains.orders`

Orders

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `register(*, data)` | `POST /api/chost/v1/domains/orders/domain-register` | `domain_register_domain` | billable | `Any` | Register Domain |
| `renew(domain, *, reg_period)` | `POST /api/chost/v1/domains/orders/domain-renew/{domain}` | `domain_renew_domain` | billable | `Any` | Renew Domain |
| `transfer(*, data)` | `POST /api/chost/v1/domains/orders/domain-transfer` | `domain_transfer_domain` | billable | `Any` | Transfer Domain |
| `transfer_ir(*, data)` | `POST /api/chost/v1/domains/orders/ir-domain-transfer` | `domain_ir_transfer_domain` | billable | `Any` | Ir Transfer Domain |
| `register_bulk(*, data)` | `POST /api/chost/v1/domains/orders/bulk-domain-register` | `domain_bulk_register_domain` | billable | `Any` | Bulk Register Domain |

## `client.domains.pricing`

Pricing

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get()` | `GET /api/chost/v1/domains/pricing/tld` | `domain_show_tld_pricing` | read-only | `Pricing` | Show Tld Pricing |
