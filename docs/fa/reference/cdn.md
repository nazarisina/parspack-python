# CDN (`client.cdn`)

<!-- این صفحه را `python -m codegen` می‌سازد؛ آن را ویرایش نکنید. -->

108 عملیات.

## `client.cdn.antivirus`

Antivirus

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get_status(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}/settings/get-antivirus-status` | `cdn_get_antivirus_status` | read-only | `AntivirusStatus` | Get Antivirus Status |
| `update_status(zone_uuid, *, enabled)` | `PUT /external/api/v1/zones/{zone_uuid}/settings/update-antivirus-status` | `cdn_update_antivirus_status` |  | `Ack` | Update Antivirus Status |

## `client.cdn.bulklists`

Bulklist

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(*, per_page=None, page=None)` | `GET /external/api/v1/user/bulklists` | `cdn_get_all_bulklist` | read-only, paginated | `Page[Bulklist]` | Get all bulklist |
| `create(*, name, type, items)` | `POST /external/api/v1/user/bulklists` | `cdn_create_a_new_bulklist` |  | `Ack` | Create a new bulklist |
| `get(bulklist_id)` | `GET /external/api/v1/user/bulklists/{bulklist_id}` | `cdn_get_a_specific_bulklist` | read-only | `Bulklist` | Get a specific bulklist |
| `update(bulklist_id, *, name, type, items)` | `PUT /external/api/v1/user/bulklists/{bulklist_id}` | `cdn_update_a_bulklist` |  | `Ack` | Update a bulklist |
| `delete(bulklist_id)` | `DELETE /external/api/v1/user/bulklists/{bulklist_id}` | `cdn_delete_a_bulklist` | destructive | `Ack` | Delete a bulklist |

## `client.cdn.cache`

Cache Management

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `update_ttl(zone_uuid, *, edge_cache_ttl)` | `PUT /external/api/v1/zones/{zone_uuid}/cache/ttl` | `cdn_update_cache_ttl` |  | `Ack` | Update Cache TTL |
| `update_rule(zone_uuid, *, cache_rule)` | `PUT /external/api/v1/zones/{zone_uuid}/cache/rule` | `cdn_update_cache_rule` |  | `Ack` | Update Cache Rule |
| `update_per_user_agent(zone_uuid, *, enabled)` | `PUT /external/api/v1/zones/{zone_uuid}/cache/user-agent` | `cdn_update_cache_per_user_agent` |  | `Ack` | Update Cache Per User Agent |
| `get_settings(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}/cache/settings` | `cdn_index_cache_settings` | read-only | `CacheSettings` | Index Cache Settings |
| `list(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}/cache` | `cdn_index_cache` | read-only, paginated | `Page[Cache]` | Index Cache |
| `purge(zone_uuid)` | `DELETE /external/api/v1/zones/{zone_uuid}/cache` | `cdn_destroy_cache` | destructive | `Ack` | Destroy Cache |
| `get(zone_uuid, id)` | `GET /external/api/v1/zones/{zone_uuid}/cache/{id}` | `cdn_show_cache_management` | read-only | `Cache` | Show Cache Management |

## `client.cdn.countries`

Country

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}/firewalls/countries` | `cdn_index_countries` | read-only, paginated | `Page[Country]` | Index Countries |

## `client.cdn.dns_records`

Dns

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get_dnssec(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}/dns-sec` | `cdn_index_dns_sec_status` | read-only | `DnsRecordDnssec` | Index Dns Sec Status |
| `update_dnssec(zone_uuid, *, enabled)` | `PUT /external/api/v1/zones/{zone_uuid}/dns-sec` | `cdn_update_dns_sec_status` |  | `DnsRecordUpdateDnssecResult` | Update Dns Sec Status |
| `list(zone_uuid)` | `GET /external/api/v2/zones/{zone_uuid}/dns-records` | `cdn_index_dns_record` | read-only, paginated | `Page[DnsRecord]` | Index Dns Record |
| `create(zone_uuid, *, host, type, ttl, proxy, record, load_balance_id=None)` | `POST /external/api/v2/zones/{zone_uuid}/dns-records` | `cdn_store_dns_record` |  | `Ack` | Store Dns Record |
| `update(zone_uuid, *, host, type, ttl, proxy, records, load_balance_id=None)` | `PUT /external/api/v2/zones/{zone_uuid}/dns-records` | `cdn_update_dns_record` |  | `Ack` | Update Dns Record |
| `delete(zone_uuid, *, host, type, record=None)` | `DELETE /external/api/v2/zones/{zone_uuid}/dns-records` | `cdn_delete_dns_record` | destructive | `Ack` | Delete Dns Record |

## `client.cdn.firewall`

Firewall

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list_rules(zone_uuid, *, per_page=None, page=None)` | `GET /external/api/v1/zones/{zone_uuid}/firewalls/access-management` | `cdn_index_firewall_rules` | read-only, paginated | `Page[FirewallRule]` | Index Firewall Rules |
| `create_rule(zone_uuid, *, action, type, value=None, bulklist_id=None)` | `POST /external/api/v1/zones/{zone_uuid}/firewalls/access-management` | `cdn_store_firewall_rule` |  | `Ack` | Store Firewall Rule |
| `get_rule(zone_uuid, access_management_id)` | `GET /external/api/v1/zones/{zone_uuid}/firewalls/access-management/{access_management_id}` | `cdn_show_firewall_rule` | read-only | `FirewallRule` | Show Firewall Rule |
| `update_rule(zone_uuid, access_management_id, *, type, action, status, value=None, bulklist_id=None)` | `PUT /external/api/v1/zones/{zone_uuid}/firewalls/access-management/{access_management_id}` | `cdn_update_firewall_rule` |  | `Ack` | Update Firewall Rule |
| `delete_rule(zone_uuid, access_management_id)` | `DELETE /external/api/v1/zones/{zone_uuid}/firewalls/access-management/{access_management_id}` | `cdn_destroy_firewall_rule` | destructive | `Ack` | Destroy Firewall Rule |
| `get_ip_reputation(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}/firewalls/ip-reputation` | `cdn_index_ip_reputation` | read-only | `FirewallIpReputation` | Index Ip Reputation |
| `update_ip_reputation(zone_uuid, *, ip_reputation_enabled, ip_reputation_trust_time, ip_reputation_treat_score, ip_reputation_challenge, attack_ban_time)` | `PUT /external/api/v1/zones/{zone_uuid}/firewalls/ip-reputation` | `cdn_update_ip_reputation` |  | `Ack` | Update Ip Reputation |
| `get_ddos_action(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}/ddos-actions` | `cdn_index_ddos_action` | read-only | `FirewallDdosAction` | Index DDOS Action |
| `update_ddos_action(zone_uuid, *, action, trust_time, ban_time)` | `PUT /external/api/v1/zones/{zone_uuid}/ddos-actions` | `cdn_update_ddos_action` |  | `Ack` | Update DDOS Action |

## `client.cdn.load_balancers`

Load Balance

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}/load-balance` | `cdn_index_load_balance` | read-only, paginated | `Page[LoadBalancer]` | Index Load Balance |
| `create(zone_uuid, *, name, enabled, retry_count, enable_cookie_persist, server_fail_count_to_be_down, method, down_servers_recovery_time, cookie_persist_expire_time, servers)` | `POST /external/api/v1/zones/{zone_uuid}/load-balance` | `cdn_store_load_balance` |  | `Ack` | Store Load Balance |
| `get(zone_uuid, load_balance)` | `GET /external/api/v1/zones/{zone_uuid}/load-balance/{load_balance}` | `cdn_show_load_balance` | read-only | `LoadBalancer` | Show Load Balance |
| `update(zone_uuid, load_balance, *, name, enabled, retry_count, enable_cookie_persist, server_fail_count_to_be_down, method, down_servers_recovery_time, cookie_persist_expire_time)` | `PUT /external/api/v1/zones/{zone_uuid}/load-balance/{load_balance}` | `cdn_update_load_balance` |  | `Ack` | Update Load Balance |
| `delete(zone_uuid, load_balance)` | `DELETE /external/api/v1/zones/{zone_uuid}/load-balance/{load_balance}` | `cdn_destroy_load_balance` | destructive | `Ack` | Destroy Load Balance |
| `list_servers(zone_uuid, *, load_balance_id)` | `GET /external/api/v1/zones/{zone_uuid}/load-balance-server` | `cdn_index_load_balance_servers` | read-only, paginated | `Page[LoadBalancerServer]` | Index Load Balance Servers |
| `create_server(zone_uuid, *, load_balance_id, name, ip, http_port, https_port, weight, group, active, recovery_time=None)` | `POST /external/api/v1/zones/{zone_uuid}/load-balance-server` | `cdn_store_load_balance_server` |  | `Ack` | Store Load Balance Server |
| `get_server(zone_uuid, load_balance_server)` | `GET /external/api/v1/zones/{zone_uuid}/load-balance-server/{load_balance_server}` | `cdn_show_load_balance_server` | read-only | `LoadBalancerServer` | Show Load Balance Server |
| `update_server(zone_uuid, load_balance_server, *, name, ip, http_port, https_port, weight, group, active, recovery_time=None)` | `PUT /external/api/v1/zones/{zone_uuid}/load-balance-server/{load_balance_server}` | `cdn_update_load_balance_server` |  | `Ack` | Update Load Balance Server |
| `delete_server(zone_uuid, load_balance_server)` | `DELETE /external/api/v1/zones/{zone_uuid}/load-balance-server/{load_balance_server}` | `cdn_destroy_load_balance_server` | destructive | `Ack` | Destroy Load Balance Server |

## `client.cdn.modsec`

ModSec

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get_rules(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}/firewalls/mod-security` | `cdn_index_modsec_rules` | read-only | `ModsecRules` | Index ModSec Rules |
| `set_rules(zone_uuid, *, modsec_rules)` | `POST /external/api/v1/zones/{zone_uuid}/firewalls/mod-security` | `cdn_set_zone_modsecrules` |  | `Ack` | Set Zone ModSecRules |
| `list_data(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}/firewalls/mod-security/data` | `cdn_data_index` | read-only, paginated | `Page[ModsecData]` | Data Index |
| `create_data(zone_uuid, *, name, value)` | `POST /external/api/v1/zones/{zone_uuid}/firewalls/mod-security/data` | `cdn_data_store` |  | `Ack` | Data Store |
| `get_data(zone_uuid, id)` | `GET /external/api/v1/zones/{zone_uuid}/firewalls/mod-security/data/{id}` | `cdn_data_show` | read-only | `ModsecData` | Data Show |
| `update_data(zone_uuid, id, *, name, value)` | `PUT /external/api/v1/zones/{zone_uuid}/firewalls/mod-security/data/{id}` | `cdn_data_update` |  | `Ack` | Data Update |
| `delete_data(zone_uuid, id)` | `DELETE /external/api/v1/zones/{zone_uuid}/firewalls/mod-security/data/{id}` | `cdn_data_delete` | destructive | `Ack` | Data Delete |
| `list_custom_rules(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}/firewalls/mod-security/rules` | `cdn_index_modsec_custom_rule` | read-only, paginated | `Page[ModsecCustomRule]` | Index ModSec Custom Rule |
| `create_custom_rule(zone_uuid, *, name, rule_value, modsec_data_ids)` | `POST /external/api/v1/zones/{zone_uuid}/firewalls/mod-security/rules` | `cdn_store_modsec_custom_rule` |  | `Ack` | Store ModSec Custom Rule |
| `get_custom_rule(zone_uuid, mod_sec_rule)` | `GET /external/api/v1/zones/{zone_uuid}/firewalls/mod-security/rules/{mod_sec_rule}` | `cdn_show_modsec_custom_rule` | read-only | `Page[ModsecCustomRule]` | Show ModSec Custom Rule |
| `update_custom_rule(zone_uuid, mod_sec_rule, *, name, modsec_data_ids, rule_value=None)` | `PUT /external/api/v1/zones/{zone_uuid}/firewalls/mod-security/rules/{mod_sec_rule}` | `cdn_update_modsec_custom_rule` |  | `Ack` | Update ModSec Custom Rule |
| `delete_custom_rule(zone_uuid, mod_sec_rule)` | `DELETE /external/api/v1/zones/{zone_uuid}/firewalls/mod-security/rules/{mod_sec_rule}` | `cdn_delete_modsec_custom_rule` | destructive | `Ack` | Delete ModSec Custom Rule |

## `client.cdn.network`

Network

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get_https_convertor(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}/https-convertor` | `cdn_index_https_convertor` | read-only | `NetworkHttpsConvertor` | Index HTTPS Convertor |
| `update_https_convertor(zone_uuid, *, enabled)` | `PUT /external/api/v1/zones/{zone_uuid}/https-convertor` | `cdn_update_https_convertor` |  | `Ack` | Update HTTPS Convertor |
| `get_edge_to_upstream_connection(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}/edge-to-upstream-connection` | `cdn_index_edge_to_upstream_connection` | read-only | `NetworkEdgeToUpstreamConnection` | Index Edge To Upstream Connection |
| `update_edge_to_upstream_connection(zone_uuid, *, type)` | `PUT /external/api/v1/zones/{zone_uuid}/edge-to-upstream-connection` | `cdn_update_edge_to_upstream_connection` |  | `Ack` | Update Edge To Upstream Connection |
| `get_www_redirection(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}/www-redirection` | `cdn_index_www_redirection` | read-only | `NetworkWwwRedirection` | Index WWW Redirection |
| `update_www_redirection(zone_uuid, *, www_redirection)` | `PUT /external/api/v1/zones/{zone_uuid}/www-redirection` | `cdn_update_www_redirection` |  | `Ack` | Update WWW Redirection |
| `get_websocket(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}/web-socket` | `cdn_index_websocket` | read-only | `NetworkWebsocket` | Index WebSocket |
| `update_websocket(zone_uuid, *, enabled)` | `PUT /external/api/v1/zones/{zone_uuid}/web-socket` | `cdn_update_websocket` |  | `Ack` | Update WebSocket |

## `client.cdn.optimization`

Optimization

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get_status(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}/optimization/status` | `cdn_get_optimization_status` | read-only | `OptimizationStatus` | Get Optimization Status |
| `update_status(zone_uuid, *, image_minification_status, webp_conversion_status, website_minification)` | `PUT /external/api/v1/zones/{zone_uuid}/optimization/update` | `cdn_update_optimization_status` |  | `Ack` | Update Optimization Status |

## `client.cdn.orders`

Order

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get_ns_records(zone_uuid)` | `GET /external/api/v1/orders/{zone_uuid}/ns-records` | `cdn_get_ns_records` | read-only | `OrderNsRecords` | Get Ns Records |
| `get_packages()` | `GET /external/api/v1/orders/packages` | `cdn_index_order_packages` | read-only | `OrderPackages` | Index Order Packages |
| `create(*, domain, plan, billing_cycle, records, promotion_code=None)` | `POST /external/api/v2/orders` | `cdn_order` | billable | `Order` | Order |

## `client.cdn.origin_rules`

Origin Rules

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(zone_uuid, *, name=None, type=None, page=None, per_page=None)` | `GET /external/api/v1/zones/{zone_uuid}/origin-rules` | `cdn_index_origin_rules` | read-only, paginated | `Page[OriginRule]` | Index Origin Rules |
| `create(zone_uuid, *, name, rule_items, type=None, upstream_ip=None, port=None, load_balance_id=None)` | `POST /external/api/v1/zones/{zone_uuid}/origin-rules` | `cdn_store_origin_rule` |  | `Ack` | Store Origin Rule |
| `get(zone_uuid, origin_rule)` | `GET /external/api/v1/zones/{zone_uuid}/origin-rules/{origin_rule}` | `cdn_show_origin_rule` | read-only | `OriginRule` | Show Origin Rule |
| `update(zone_uuid, origin_rule, *, name, rule_items, type=None, upstream_ip=None, port=None, load_balance_id=None)` | `PUT /external/api/v1/zones/{zone_uuid}/origin-rules/{origin_rule}` | `cdn_update_origin_rule` |  | `Ack` | Update Origin Rule |
| `delete(zone_uuid, origin_rule)` | `DELETE /external/api/v1/zones/{zone_uuid}/origin-rules/{origin_rule}` | `cdn_delete_origin_rule` | destructive | `Ack` | Delete Origin Rule |
| `update_status(zone_uuid, origin_rule, *, enabled)` | `PUT /external/api/v1/zones/{zone_uuid}/origin-rules/{origin_rule}/toggle-status` | `cdn_update_origin_rule_status` |  | `Ack` | Update Origin Rule Status |

## `client.cdn.page_rules`

Page Rules

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(zone_uuid, *, name=None, type=None, page=None, per_page=None)` | `GET /external/api/v1/zones/{zone_uuid}/page-rules` | `cdn_index_page_rules` | read-only, paginated | `Page[PageRule]` | Index Page Rules |
| `create(zone_uuid, *, name, value, firewall_status, type=None, operator=None, minify=None, cache_policy=None, …)` | `POST /external/api/v1/zones/{zone_uuid}/page-rules` | `cdn_store_page_rule` |  | `Ack` | Store Page Rule |
| `get(zone_uuid, page_rule)` | `GET /external/api/v1/zones/{zone_uuid}/page-rules/{page_rule}` | `cdn_show_page_rule` | read-only | `PageRule` | Show Page Rule |
| `update(zone_uuid, page_rule, *, name, value, firewall_status, type=None, operator=None, minify=None, cache_policy=None, …)` | `PUT /external/api/v1/zones/{zone_uuid}/page-rules/{page_rule}` | `cdn_update_page_rule` |  | `Ack` | Update Page Rule |
| `delete(zone_uuid, page_rule)` | `DELETE /external/api/v1/zones/{zone_uuid}/page-rules/{page_rule}` | `cdn_destroy_page_rule` | destructive | `Ack` | Destroy Page Rule |

## `client.cdn.rate_limit_rules`

Rate Limit Rule

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(zone_uuid, *, page=None, per_page=None)` | `GET /external/api/v1/zones/{zone_uuid}/firewalls/rate-limit` | `cdn_index_rate_limit_rule` | read-only, paginated | `Page[RateLimitRule]` | Index Rate Limit Rule |
| `create(zone_uuid, *, name, value, static_interval_type, static_interval, static_requests, dynamic_interval_type, dynamic_interval, dynamic_requests, challenge, trust_time, attack_ban_time, white_list_ips=None)` | `POST /external/api/v1/zones/{zone_uuid}/firewalls/rate-limit` | `cdn_store_rate_limit_rule` |  | `Ack` | Store Rate Limit Rule |
| `get(zone_uuid, rate_limit_rule_id)` | `GET /external/api/v1/zones/{zone_uuid}/firewalls/rate-limit/{rate_limit_rule_id}` | `cdn_show_rate_limit_rule` | read-only | `RateLimitRule` | Show Rate Limit Rule |
| `update(zone_uuid, rate_limit_rule_id, *, name, value, enabled, static_interval_type, static_interval, static_requests, dynamic_interval_type, dynamic_interval, dynamic_requests, challenge, trust_time, attack_ban_time, white_list_ips=None)` | `PUT /external/api/v1/zones/{zone_uuid}/firewalls/rate-limit/{rate_limit_rule_id}` | `cdn_update_rate_limit_rule` |  | `Ack` | Update Rate Limit Rule |
| `delete(zone_uuid, rate_limit_rule_id)` | `DELETE /external/api/v1/zones/{zone_uuid}/firewalls/rate-limit/{rate_limit_rule_id}` | `cdn_delete_rate_limit_rule` | destructive | `Ack` | Delete Rate Limit Rule |
| `update_priority(zone_uuid, rate_limit_rule_id, *, priority)` | `PUT /external/api/v1/zones/{zone_uuid}/firewalls/rate-limit/{rate_limit_rule_id}/update-priority` | `cdn_update_priority_rate_limit_rule` |  | `Ack` | Update Priority Rate Limit Rule |

## `client.cdn.reports`

Report

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list_access_log(zone_uuid, *, page=None, step=None, from_=None, to=None, …)` | `GET /external/api/v1/zones/{zone_uuid}/report/access-log` | `cdn_index_access_log` | read-only, paginated | `Page[ReportAccessLog]` | Index Access Log |
| `list_security_log(zone_uuid, *, page=None, step=None, from_=None, to=None, …)` | `GET /external/api/v1/zones/{zone_uuid}/report/security-log` | `cdn_index_security_log` | read-only, paginated | `Page[ReportSecurityLog]` | Index Security Log |
| `list_error_log(zone_uuid, *, page=None, step=None, from_=None, to=None, …)` | `GET /external/api/v1/zones/{zone_uuid}/report/error-log` | `cdn_index_error_log` | read-only, paginated | `Page[ReportErrorLog]` | Index Error Log |
| `list_waf_log(zone_uuid, *, page=None, step=None, from_=None, to=None, …)` | `GET /external/api/v1/zones/{zone_uuid}/report/waf-log` | `cdn_index_waf_log` | read-only, paginated | `Page[ReportWafLog]` | Index WAF Log |
| `get_top_visitors(zone_uuid, *, start, end)` | `GET /external/api/v1/zones/{zone_uuid}/analytics/top-visitors` | `cdn_get_top_visitors` | read-only, paginated | `Page[ReportTopVisitor]` | Get top visitors |
| `get_monthly_traffic_usage(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}/analytics/monthly-traffic-usage` | `cdn_get_monthly_traffic_usage` | read-only | `ReportMonthlyTrafficUsage` | Get Monthly Traffic Usage |

## `client.cdn.settings`

Service Settings

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `update_developer_mode(zone_uuid, *, enabled)` | `PUT /external/api/v1/zones/{zone_uuid}/settings/developer-mode` | `cdn_update_developer_mode` |  | `Ack` | Update Developer Mode |
| `update_maintenance_mode(zone_uuid, *, enabled)` | `PUT /external/api/v1/zones/{zone_uuid}/settings/maintenance-mode` | `cdn_update_maintenance_mode` |  | `Ack` | Update Maintenance Mode |
| `update_query_string_status(zone_uuid, *, enabled)` | `PUT /external/api/v1/zones/{zone_uuid}/settings/query-string` | `cdn_update_query_string_status` |  | `Ack` | Update Query String Status |
| `update_origin_offline(zone_uuid, *, enabled)` | `PUT /external/api/v1/zones/{zone_uuid}/settings/origin-offline` | `cdn_update_origin_offline` |  | `Ack` | Update Origin Offline |

## `client.cdn.ssl`

SSL

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get_min_tls_version(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}/ssl/min-tls-version` | `cdn_index_min_tls_version` | read-only | `SslMinTlsVersion` | Index MIN TLS Version |
| `update_min_tls_version(zone_uuid, *, min_tls_version)` | `PUT /external/api/v1/zones/{zone_uuid}/ssl/min-tls-version` | `cdn_update_min_tls_version` |  | `Ack` | Update MIN TLS Version |
| `list_certificates(zone_uuid, *, per_page=None, page=None, domain_filter=None)` | `GET /external/api/v1/zones/{zone_uuid}/ssl/certificates` | `cdn_index_ssl_certificate` | read-only, paginated | `Page[SslCertificate]` | Index SSL Certificate |
| `get_hsts(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}/hsts` | `cdn_index_hsts` | read-only | `SslHsts` | Index HSTS |
| `update_hsts(zone_uuid, *, enabled, max_age)` | `PUT /external/api/v1/zones/{zone_uuid}/hsts` | `cdn_update_hsts` |  | `Ack` | Update HSTS |

## `client.cdn.transform_rules`

Transform Rules

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(zone_uuid, *, name=None, page=None, per_page=None)` | `GET /external/api/v1/zones/{zone_uuid}/transform-rules` | `cdn_index_transform_rules` | read-only, paginated | `Page[TransformRule]` | Index Transform Rules |
| `create(zone_uuid, *, name, transform_rule_values, rule_items)` | `POST /external/api/v1/zones/{zone_uuid}/transform-rules` | `cdn_store_transform_rule` |  | `Ack` | Store Transform Rule |
| `get(zone_uuid, transform_rule)` | `GET /external/api/v1/zones/{zone_uuid}/transform-rules/{transform_rule}` | `cdn_show_transform_rule` | read-only | `TransformRule` | Show Transform Rule |
| `update(zone_uuid, transform_rule, *, name, transform_rule_values, rule_items)` | `PUT /external/api/v1/zones/{zone_uuid}/transform-rules/{transform_rule}` | `cdn_update_transform_rule` |  | `Ack` | Update Transform Rule |
| `delete(zone_uuid, transform_rule)` | `DELETE /external/api/v1/zones/{zone_uuid}/transform-rules/{transform_rule}` | `cdn_delete_transform_rule` | destructive | `Ack` | Delete Transform Rule |
| `update_status(zone_uuid, transform_rule, *, enabled)` | `PUT /external/api/v1/zones/{zone_uuid}/transform-rules/{transform_rule}/toggle-status` | `cdn_update_transform_rule_status` |  | `Ack` | Update Transform Rule Status |

## `client.cdn.upstream_errors`

Upstream Errors

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}/upstream-errors` | `cdn_index_upstream_errors` | read-only | `UpstreamError` | Index Upstream Errors |
| `update(zone_uuid, *, enabled)` | `PUT /external/api/v1/zones/{zone_uuid}/upstream-errors` | `cdn_update_upstream_errors` |  | `Ack` | Update Upstream Errors |

## `client.cdn.zones`

Service

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list()` | `GET /external/api/v1/zones` | `cdn_get_service_list` | read-only, paginated | `Page[Zone]` | Get Service List |
| `get(zone_uuid)` | `GET /external/api/v1/zones/{zone_uuid}` | `cdn_get_service` | read-only | `Zone` | Get Service |
| `delete(zone_uuid)` | `DELETE /external/api/v1/zones/{zone_uuid}` | `cdn_destroy_service` | destructive | `Ack` | Destroy Service |
