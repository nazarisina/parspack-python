# Hosting (`client.hosting`)

<!-- این صفحه را `python -m codegen` می‌سازد؛ آن را ویرایش نکنید. -->

162 عملیات.

## `client.hosting.addon_domains`

Addon Domains

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get(host_id, addon_domain_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/addondomains/{addonDomain_id}` | `hosting_get_host_addon_domain` | read-only | `AddonDomain` | Get Host Addon Domain |
| `update(host_id, addon_domain_id, *, addon_domain)` | `PUT /api/chost/v1/hosting/hosts/{host_id}/addondomains/{addonDomain_id}` | `hosting_update_host_addon_domain` |  | `Ack` | Update Host Addon Domain |
| `delete(host_id, addon_domain_id)` | `DELETE /api/chost/v1/hosting/hosts/{host_id}/addondomains/{addonDomain_id}` | `hosting_remove_host_addon_domain` | destructive | `Ack` | Remove Host Addon Domain |
| `list(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/addondomains` | `hosting_list_addon_domains` | read-only, paginated | `Page[AddonDomain]` | List Addon Domains |
| `create(host_id, *, addon_domain, dns_template=None, is_confirmed=None)` | `POST /api/chost/v1/hosting/hosts/{host_id}/addondomains` | `hosting_add_addon_domain` | billable | `AddonDomain` | Add Addon Domain |

## `client.hosting.availability`

Hosting / Availability

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `check_new_domain(host_id, *, domain)` | `GET /api/chost/v1/hosting/hosts/{host_id}/available/new-domain` | `hosting_multiple_host_new_domain_availability_check` | read-only | `AvailabilityCheckNewDomain` | Multiple Host New Domain Availability Check |
| `check_additional_domain(host_id, *, domain, domain_type)` | `GET /api/chost/v1/hosting/hosts/{host_id}/available/additional-domain` | `hosting_additional_host_domain_availability_check` | read-only | `AvailabilityCheckAdditionalDomain` | Additional Host Domain Availability Check |

## `client.hosting.backups`

Backup Management

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/backups` | `hosting_list_backups` | read-only, paginated | `Page[Backup]` | List Backups |
| `create(host_id, *, backup_type, backup_name=None)` | `POST /api/chost/v1/hosting/hosts/{host_id}/backups` | `hosting_create_backup` |  | `Ack` | Create Backup |
| `generate_download_link(host_id, backup_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/backups/{backup_id}/dlink` | `hosting_generate_backup_download_link` | read-only | `Ack` | Generate Backup Download Link |
| `transfer_to_storage(host_id, backup_id, *, bucket_name)` | `POST /api/chost/v1/hosting/hosts/{host_id}/backups/{backup_id}/transfer-backup-to-storage` | `hosting_transfer_backup_to_storage` |  | `Ack` | Transfer Backup To Storage |
| `list_daily(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/backups/daily-backups` | `hosting_list_daily_backup` | read-only, paginated | `Page[BackupDaily]` | List Daily Backup |
| `restore(host_id, backup_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/backups/{backup_id}/restore` | `hosting_restore_backup` | GET with side effects, destructive | `Ack` | Restore Backup |
| `list_daily_for_suspended_host(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/backups/daily-backups/suspended` | `hosting_list_daily_backup_for_suspended_host` | read-only, paginated | `Page[BackupDailyForSuspendedHost]` | List Daily Backup For Suspended Host |
| `generate_daily_download_link_for_suspended_host(host_id, backup_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/backups/daily-backups/suspended/{backup_id}/generate-download-link` | `hosting_generate_daily_backup_download_link_for_suspended_host` | read-only | `BackupGenerateDailyDownloadLinkForSuspendedHost` | Generate Daily Backup Download Link For Suspended Host |
| `get_daily_status(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/daily-backup` | `hosting_get_host_daily_backup` | read-only | `BackupDailyStatus` | Get Host Daily Backup |

## `client.hosting.cms`

CMS Manager

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `install(host_id, *, site_title, site_path, domain, admin_username, admin_password, admin_email, site_description=None, is_confirmed=None, directory_status=None)` | `POST /api/chost/v1/hosting/hosts/{host_id}/cms/install` | `hosting_install_cms` |  | `Ack` | Install CMS |
| `discover(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/cms/find-user-cms` | `hosting_find_user_cms` | GET with side effects | `Ack` | Find User CMS |
| `list_available_versions(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/cms/versions` | `hosting_available_cms_versions` | read-only, paginated | `Page[Any]` | Available CMS Versions |
| `list(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/cms/list` | `hosting_list_cms` | read-only, paginated | `Page[Cms]` | List CMS |
| `get_detail(host_id, cms_installation_uuid)` | `GET /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/details` | `hosting_get_cms_detail` | read-only | `CmsDetail` | Get CMS Detail |
| `reset_admin_password(host_id, cms_installation_uuid, *, new_admin_password, otp=None)` | `POST /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/reset-admin-password` | `hosting_reset_cms_admin_password` | destructive | `Ack` | Reset CMS Admin Password |
| `check_upgrade(host_id, cms_installation_uuid)` | `GET /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/check-upgrade` | `hosting_check_cms_upgrade` | read-only | `CmsCheckUpgrade` | Check CMS Upgrade |
| `upgrade(host_id, cms_installation_uuid, *, domain, cms_version=None)` | `POST /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/upgrade` | `hosting_upgrade_cms` |  | `Ack` | Upgrade CMS |
| `check_delete(host_id, cms_installation_uuid)` | `GET /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/check-delete` | `hosting_check_delete_cms` | read-only, paginated | `Page[Any]` | Check Delete CMS |
| `delete(host_id, cms_installation_uuid, *, admin_username)` | `POST /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/delete` | `hosting_delete_cms` | destructive | `Ack` | Delete CMS |
| `get_wp_admin_url(host_id, cms_installation_uuid)` | `GET /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/wp-admin-link` | `hosting_get_word_press_admin_url` | read-only | `CmsWpAdminUrl` | Get Word Press Admin Url |
| `install_plugin(host_id, cms_installation_uuid, *, plugin)` | `POST /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/plugins` | `hosting_install_plugin` |  | `Ack` | Install Plugin |
| `uninstall_plugin(host_id, cms_installation_uuid, *, plugin)` | `POST /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/plugins/uninstall` | `hosting_uninstall_plugin` | destructive | `Ack` | Uninstall Plugin |
| `activate_plugin(host_id, cms_installation_uuid, *, plugin)` | `POST /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/plugins/activate` | `hosting_activate_plugin` |  | `Ack` | Activate Plugin |
| `deactivate_plugin(host_id, cms_installation_uuid, *, plugin)` | `POST /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/plugins/deactivate` | `hosting_deactivate_plugin` |  | `Ack` | Deactivate Plugin |
| `upgrade_plugin(host_id, cms_installation_uuid, *, plugin, version)` | `POST /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/plugins/upgrade` | `hosting_upgrade_plugin` |  | `Ack` | Upgrade Plugin |
| `get_plugin_versions(host_id, cms_installation_uuid, *, domain, plugin_name)` | `GET /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/plugins/version` | `hosting_plugin_versions` | read-only | `Ack` | Plugin Versions |
| `activate_maintenance_mode(host_id, cms_installation_uuid)` | `POST /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/maintenance/activate` | `hosting_activate_maintenance_mode` |  | `Ack` | Activate Maintenance Mode |
| `deactivate_maintenance_mode(host_id, cms_installation_uuid)` | `POST /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/maintenance/deactivate` | `hosting_deactivate_maintenance_mode` |  | `Ack` | Deactivate Maintenance Mode |
| `get_maintenance_mode_status(host_id, cms_installation_uuid)` | `GET /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/maintenance/status` | `hosting_get_maintenance_mode_status` | read-only | `CmsMaintenanceModeStatus` | Get Maintenance Mode Status |
| `check_if_maintenance_mode_is_active(host_id, cms_installation_uuid)` | `GET /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/maintenance/is-active` | `hosting_check_if_maintenance_mode_is_active` | read-only | `CmsCheckIfMaintenanceModeIsActive` | Check If Maintenance Mode Is Active |
| `list_themes(host_id, cms_installation_uuid)` | `GET /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/themes` | `hosting_get_theme_installed_list` | read-only, paginated | `Page[CmsTheme]` | Get Theme Installed List |
| `activate_theme(host_id, cms_installation_uuid, *, theme)` | `POST /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/themes` | `hosting_activate_theme` |  | `Ack` | Activate Theme |
| `upgrade_theme(host_id, cms_installation_uuid, *, theme, version)` | `POST /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/themes/upgrade` | `hosting_upgrade_theme` |  | `Ack` | Upgrade Theme |
| `delete_theme(host_id, cms_installation_uuid, *, theme)` | `POST /api/chost/v1/hosting/hosts/{host_id}/cms/{cmsInstallation_uuid}/themes/delete` | `hosting_delete_theme` | destructive | `Ack` | Delete Theme |

## `client.hosting.cron_jobs`

Cron Jobs

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/cronjobs` | `hosting_list_cron_jobs` | read-only, paginated | `Page[CronJob]` | List Cron Jobs |
| `create(host_id, *, minute, hour, dayofmonth, month, dayofweek, command)` | `POST /api/chost/v1/hosting/hosts/{host_id}/cronjobs` | `hosting_create_cron_job` |  | `Ack` | Create Cron Job |
| `update_email(host_id, *, email)` | `PUT /api/chost/v1/hosting/hosts/{host_id}/cronjobs` | `hosting_update_cron_job_email` |  | `Ack` | Update Cron Job Email |
| `delete(host_id, cron_id)` | `DELETE /api/chost/v1/hosting/hosts/{host_id}/cronjobs/{cronId}` | `hosting_delete_cron_job` | destructive | `Ack` | Delete Cron Job |
| `get_status(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/cronjobs/status` | `hosting_get_cron_job_status` | read-only | `CronJobStatus` | Get Cron Job Status |
| `update_status(host_id, *, status)` | `POST /api/chost/v1/hosting/hosts/{host_id}/cronjobs/status` | `hosting_update_cron_job_status` |  | `Ack` | Update Cron Job Status |

## `client.hosting.databases`

Database Management

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get_stats(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/databases/stat` | `hosting_host_info_databases` | read-only | `DatabaseStats` | Host Info Databases |
| `list(host_id, *, with_prefix)` | `GET /api/chost/v1/hosting/hosts/{host_id}/databases` | `hosting_get_databases` | read-only, paginated | `Page[Database]` | Get Databases |
| `create(host_id, *, database_name, database_username=None, database_user_password=None)` | `POST /api/chost/v1/hosting/hosts/{host_id}/databases/create` | `hosting_create_database` |  | `Ack` | Create Database |
| `list_all_users(host_id, *, with_prefix)` | `GET /api/chost/v1/hosting/hosts/{host_id}/databases/users` | `hosting_get_databases_users` | read-only, paginated | `Page[Any]` | Get Databases Users |
| `add_user(host_id, *, database_name, database_username)` | `POST /api/chost/v1/hosting/hosts/{host_id}/databases/users/add` | `hosting_add_user_to_database` |  | `Ack` | Add User To Database |
| `create_user(host_id, *, database_name, database_username, database_user_password)` | `POST /api/chost/v1/hosting/hosts/{host_id}/databases/users/create` | `hosting_create_database_user` |  | `Ack` | Create Database User |
| `download(host_id, database)` | `GET /api/chost/v1/hosting/hosts/{host_id}/databases/{database}/download` | `hosting_download_database` | read-only | `DatabaseDownload` | Download Database |
| `delete(host_id, database)` | `DELETE /api/chost/v1/hosting/hosts/{host_id}/databases/{database}` | `hosting_delete_database` | destructive | `Ack` | Delete Database |
| `list_users(host_id, database)` | `GET /api/chost/v1/hosting/hosts/{host_id}/databases/{database}/users` | `hosting_get_database_users` | read-only, paginated | `Page[Any]` | Get Database Users |
| `delete_user(host_id, database, username)` | `DELETE /api/chost/v1/hosting/hosts/{host_id}/databases/{database}/users/{username}` | `hosting_delete_database_user` | destructive | `Ack` | Delete Database User |
| `reset_user_password(host_id, database, username, *, password)` | `POST /api/chost/v1/hosting/hosts/{host_id}/databases/{database}/users/{username}/reset` | `hosting_reset_database_user_password` | destructive | `Ack` | Reset Database User Password |
| `change_user_privileges(host_id, database_id, username, *, privileges)` | `PUT /api/chost/v1/hosting/hosts/{host_id}/databases/{database_id}/users/{username}/privileges` | `hosting_change_database_user_privileges` |  | `Ack` | Change Database User Privileges |
| `list_user_privileges(host_id, database, username)` | `GET /api/chost/v1/hosting/hosts/{host_id}/databases/{database}/users/{username}/privileges` | `hosting_get_database_user_privileges_list` | read-only | `DatabaseUserPrivileges` | Get Database User Privileges List |

## `client.hosting.dns_records`

DNS Records Management

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(host_id, *, zone)` | `GET /api/chost/v1/hosting/hosts/{host_id}/dnsrecords` | `hosting_list_dns_records` | read-only, paginated | `Page[DnsRecord]` | List DNS Records |
| `create(host_id, *, zone, hostname, type, data, priority=None, weight=None, port=None)` | `POST /api/chost/v1/hosting/hosts/{host_id}/dnsrecords` | `hosting_create_dns_records` |  | `Ack` | Create DNS Records |
| `delete(host_id, *, zone, id)` | `DELETE /api/chost/v1/hosting/hosts/{host_id}/dnsrecords` | `hosting_delete_dns_records` | destructive | `Ack` | Delete DNS Records |

## `client.hosting.domain_pointers`

Domain Pointers

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/domainpointers` | `hosting_list_domain_pointer` | read-only, paginated | `Page[DomainPointer]` | List Domain Pointer |
| `create(host_id, *, domain_pointer, domain, is_confirmed=None)` | `POST /api/chost/v1/hosting/hosts/{host_id}/domainpointers` | `hosting_add_domain_pointer` |  | `Ack` | Add Domain Pointer |
| `delete(host_id, domain_pointer_id)` | `DELETE /api/chost/v1/hosting/hosts/{host_id}/domainpointers/{domainPointer_id}` | `hosting_remove_domain_pointer` | destructive | `Ack` | Remove Domain Pointer |

## `client.hosting.emails`

Email

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list_messages(host_id, domain, *, from_time=None, to_time=None)` | `GET /api/chost/v1/hosting/hosts/email/{host_id}/log/message/{domain}` | `hosting_email_account_messages_list` | read-only | `Page[EmailAccountMessage]` | Email Account Messages List |
| `list(host_id, *, domain)` | `GET /api/chost/v1/hosting/hosts/{host_id}/email-accounts` | `hosting_list_email_accounts` | read-only, paginated | `Page[EmailAccount]` | List Email Accounts |
| `create(host_id, *, username, password, domain=None, quota=None, limit=None)` | `POST /api/chost/v1/hosting/hosts/{host_id}/email-accounts` | `hosting_create_email_account` |  | `Ack` | Create Email Account |
| `update(host_id, *, domain, username, quota, limit=None)` | `PUT /api/chost/v1/hosting/hosts/{host_id}/email-accounts` | `hosting_update_email_account` |  | `Ack` | Update Email Account |
| `delete(host_id, *, domain, username)` | `DELETE /api/chost/v1/hosting/hosts/{host_id}/email-accounts` | `hosting_delete_email_account` | destructive | `Ack` | Delete Email Account |
| `change_password(host_id, *, domain, username, password)` | `PUT /api/chost/v1/hosting/hosts/{host_id}/email-accounts/change-password` | `hosting_change_email_account_password` | destructive | `Ack` | Change Email Account Password |

## `client.hosting.ftp_accounts`

FTP Accounts

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/ftp-accounts` | `hosting_list_ftp_accounts` | read-only, paginated | `Page[FtpAccount]` | List FTP Accounts |
| `create(host_id, *, username, password, domain, type, path=None)` | `POST /api/chost/v1/hosting/hosts/{host_id}/ftp-accounts` | `hosting_create_ftp_account` |  | `Ack` | Create FTP Account |
| `delete(host_id, *, domain, username)` | `DELETE /api/chost/v1/hosting/hosts/{host_id}/ftp-accounts` | `hosting_delete_ftp_account` | destructive | `Ack` | Delete FTP Account |

## `client.hosting.hosts`

Host Management

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `set_permissions(host_id)` | `POST /api/chost/v1/hosting/hosts/{host_id}/permissions` | `hosting_set_host_permissions` |  | `Ack` | Set Host Permissions |
| `check_email_dns_record(host_id, *, domain=None)` | `GET /api/chost/v1/hosting/hosts/{host_id}/check-email-dns-record` | `hosting_check_email_dns_record` | read-only | `HostCheckEmailDnsRecord` | Check Email DNS Record |
| `list_domains(host_id, *, include=None)` | `GET /api/chost/v1/hosting/hosts/{host_id}/all-domains` | `hosting_list_host_all_domains` | read-only, paginated | `Page[HostDomain]` | List Host All Domains |
| `get(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}` | `hosting_host_detail` | read-only | `Host` | Host Detail |
| `delete(host_id)` | `DELETE /api/chost/v1/hosting/hosts/{host_id}` | `hosting_delete_host` | destructive | `Ack` | Delete Host |
| `get_usage_metrics(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/usage-metrics` | `hosting_host_info_usage_metrics` | read-only | `HostUsageMetrics` | Host Info Usage Metrics |
| `change_domain(host_id, *, domain)` | `PUT /api/chost/v1/hosting/hosts/{host_id}/change-domain` | `hosting_change_host_domain` |  | `Ack` | Change Host Domain |
| `get_docroot(host_id, *, domain=None)` | `GET /api/chost/v1/hosting/hosts/{host_id}/docroot` | `hosting_get_docroot` | read-only | `HostDocroot` | Get Docroot |
| `update_docroot(host_id, *, docroot, domain=None)` | `PUT /api/chost/v1/hosting/hosts/{host_id}/docroot` | `hosting_update_docroot` |  | `Ack` | Update Docroot |
| `reset(host_id)` | `PUT /api/chost/v1/hosting/hosts/{host_id}/reset-host` | `hosting_reset_host` | destructive | `Ack` | Reset Host |
| `change_password(host_id, *, password, otp=None)` | `PUT /api/chost/v1/hosting/hosts/{host_id}/password` | `hosting_change_host_password` | destructive | `Ack` | Change Host Password |
| `get_usages(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/usages` | `hosting_get_usages` | read-only | `HostUsages` | Get Usages |
| `list(*, include=None)` | `GET /api/chost/v1/hosting/hosts` | `hosting_retrieve_client_hosts` | read-only, paginated | `Page[Host]` | Retrieve Client Hosts |
| `list_group(host_group_id)` | `GET /api/chost/v1/hosting/hosts/multiple/{hostGroup_id}/list` | `hosting_retrieve_client_multiple_hosts_in_a_group` | read-only, paginated | `Page[HostGroup]` | Retrieve Client Multiple Hosts In a Group |

## `client.hosting.invoices`

Invoices

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/invoices` | `hosting_host_invoices` | read-only | `Invoice` | Host Invoices |
| `generate(host_id, *, billing_cycle)` | `POST /api/chost/v1/hosting/hosts/{host_id}/invoices` | `hosting_generate_host_invoices` | billable | `InvoiceGenerateResult` | Generate Host Invoices |

## `client.hosting.logs`

Logs

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(host_id, *, limit=None)` | `GET /api/chost/v1/hosting/hosts/{host_id}/logs` | `hosting_list_logs` | read-only, paginated | `Page[Log]` | List Logs |

## `client.hosting.orders`

Hosting / Orders

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `check_bulk_promotion_code(*, promotion_code, products, domains)` | `POST /api/chost/v1/hosting/orders/promotion-code/check-bulk` | `hosting_check_bulk_promotion_code` |  | `OrderCheckBulkPromotionCodeResult` | Check Bulk Promotion Code |
| `create_host(*, data)` | `POST /api/chost/v1/hosting/orders/hosts` | `hosting_create_host_order` | billable | `Any` | Create Host Order |
| `modify_host(service_id, *, product_id, billing_cycle, config_options, plan_id=None)` | `PUT /api/chost/v1/hosting/orders/hosts/modify/{serviceId}` | `hosting_modify_host` | billable | `OrderModifyHostResult` | Modify Host |
| `modify_host_cost(service_id, *, product_id, billing_cycle, config_options, plan_id=None)` | `POST /api/chost/v1/hosting/orders/hosts/modify-cost/{serviceId}` | `hosting_modify_host_cost` |  | `Any` | Modify Host Cost |
| `convert_to_retailer_host(host_id, retailer_id, *, product_id, config_options)` | `POST /api/chost/v1/hosting/orders/hosts/{host_id}/retailers/{retailer_id}/convert` | `hosting_convert_to_retailer_host_order` | billable | `Ack` | Convert To Retailer Host Order |
| `get_daily_backup_cost(host_id)` | `POST /api/chost/v1/hosting/orders/hosts/{host_id}/daily-backups/cost` | `hosting_daily_backup_order_cost` |  | `Any` | Daily Backup Order Cost |
| `create_daily_backup(host_id)` | `POST /api/chost/v1/hosting/orders/hosts/{host_id}/daily-backups` | `hosting_daily_backup_order` | billable | `Any` | Daily Backup Order |
| `create_wordpress_support(*, product_id, config_options)` | `POST /api/chost/v1/hosting/orders/support/wordpress` | `hosting_wordpress_support_order` | billable | `Any` | Wordpress Support Order |
| `create_smtp_ip(*, domains, billing_cycle)` | `POST /api/chost/v1/hosting/orders/smtp-ip` | `hosting_create_smtp_ip_order` | billable | `Any` | Create SMTP Ip Order |
| `create_retailer(*, data)` | `POST /api/chost/v1/hosting/orders/retailers` | `hosting_create_retailer_order` | billable | `Any` | Create Retailer Order |
| `modify_retailer_cost(retailer_service_id, *, product_id, billing_cycle, plan_id, config_options)` | `POST /api/chost/v1/hosting/orders/retailers/modify-cost/{retailerServiceId}` | `hosting_modify_retailer_cost` |  | `Any` | Modify Retailer Cost |
| `modify_retailer(retailer_service_id, *, product_id, billing_cycle, plan_id, config_options)` | `POST /api/chost/v1/hosting/orders/retailers/modify/{retailerServiceId}` | `hosting_modify_retailer` | billable | `OrderModifyRetailerResult` | Modify Retailer |
| `create_retailer_host(retailer_id, *, data)` | `POST /api/chost/v1/hosting/orders/retailers/{retailer_id}/host` | `hosting_create_retailer_host_order` | billable | `Any` | Create Retailer Host Order |
| `modify_retailer_host(retailer_id, retailer_host_service_id, *, product_id, config_options)` | `POST /api/chost/v1/hosting/orders/retailers/{retailer_id}/hosts/modify/{retailerHostServiceId}` | `hosting_modify_retailer_host` | billable | `OrderModifyRetailerHostResult` | Modify Retailer Host |
| `convert_retailer_host_to_host(retailer_id, retailer_host_id, *, product_id, billing_cycle, config_options, plan_id=None)` | `POST /api/chost/v1/hosting/orders/retailers/{retailer_id}/hosts/{retailerHost_id}/convert` | `hosting_convert_retailer_host_to_host` | billable | `OrderConvertRetailerHostToHostResult` | Convert Retailer Host To Host |
| `transfer_host_between_retailers(retailer_id, retailer_host_id, destination_retailer_id, *, product_id, config_options)` | `POST /api/chost/v1/hosting/orders/retailers/{retailer_id}/hosts/{retailerHost_id}/transfer/{destinationRetailer_id}` | `hosting_transfer_host_between_retailers` | billable | `OrderTransferHostBetweenRetailersResult` | Transfer Host Between Retailers |

## `client.hosting.php`

PHP Setting

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list_extensions(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/php-extensions` | `hosting_list_php_extensions` | read-only, paginated | `Page[PhpExtension]` | List PHP Extensions |
| `add_extension(host_id, *, extension)` | `POST /api/chost/v1/hosting/hosts/{host_id}/php-extensions` | `hosting_add_php_extension` |  | `Ack` | Add PHP Extension |
| `remove_extension(host_id, *, extension)` | `DELETE /api/chost/v1/hosting/hosts/{host_id}/php-extensions` | `hosting_remove_php_extension` | destructive | `Ack` | Remove PHP Extension |
| `activate_memcached(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/php-extensions/memcached/activate` | `hosting_active_memcached_extension` | GET with side effects | `Ack` | Active Memcached Extension |
| `deactivate_memcached(host_id)` | `DELETE /api/chost/v1/hosting/hosts/{host_id}/php-extensions/memcached/deactivate` | `hosting_deactivate_memcached_extension` | destructive | `Ack` | Deactivate Memcached Extension |
| `get_memcached(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/php-extensions/memcached` | `hosting_active_memcached_extension_information` | read-only, paginated | `Page[PhpMemcached]` | Active Memcached Extension Information |
| `update_memcached_ram(host_id, *, ram)` | `POST /api/chost/v1/hosting/hosts/{host_id}/php-extensions/memcached` | `hosting_update_memcached_ram` |  | `PhpUpdateMemcachedRamResult` | Update Memcached Ram |
| `get_ini_settings(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/php-settings/phpini` | `hosting_get_php_ini_settings` | read-only | `PhpIniSettings` | Get PHP Ini Settings |
| `change_ini_settings(host_id, *, display_errors, timezone, max_execution_time, upload_max_filesize, post_max_size, memory_limit, max_input_vars)` | `PUT /api/chost/v1/hosting/hosts/{host_id}/php-settings/phpini` | `hosting_change_php_ini_settings` |  | `Ack` | Change PHP Ini Settings |
| `reset_ini_settings(host_id)` | `PUT /api/chost/v1/hosting/hosts/{host_id}/php-settings/phpini/reset` | `hosting_reset_php_ini_settings` | destructive | `Ack` | Reset PHP Ini Settings |
| `get_versions(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/php-version` | `hosting_get_php_versions` | read-only, paginated | `Page[Any]` | Get PHP Versions |
| `set_version(host_id, *, version)` | `PUT /api/chost/v1/hosting/hosts/{host_id}/php-version` | `hosting_set_php_version` |  | `Ack` | Set PHP Version |

## `client.hosting.pricing`

Hosting / Pricing

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get_all()` | `GET /api/chost/v1/hosting/pricing` | `hosting_show_all_services_pricing` | read-only | `PricingAll` | Show All Services Pricing |
| `get_host()` | `GET /api/chost/v1/hosting/pricing/host` | `hosting_show_host_pricing` | read-only, paginated | `Page[PricingHost]` | Show Host Pricing |
| `get_smtp_ip()` | `GET /api/chost/v1/hosting/pricing/smtp-ips` | `hosting_show_smtp_ip_pricing` | read-only | `PricingSmtpIp` | Show SMTP Ip Pricing |
| `get_addon_domain()` | `GET /api/chost/v1/hosting/pricing/addon-domain` | `hosting_show_addon_domain_pricing` | read-only | `PricingAddonDomain` | Show Addon Domain Pricing |
| `get_free_host()` | `GET /api/chost/v1/hosting/pricing/free-host` | `hosting_show_free_host` | read-only, paginated | `Page[PricingFreeHost]` | Show Free Host |
| `list_host_plans()` | `GET /api/chost/v1/hosting/pricing/host-plans` | `hosting_show_host_plan` | read-only | `PricingHostPlans` | Show Host Plan |
| `get_wordpress_support()` | `GET /api/chost/v1/hosting/pricing/support/wordpress` | `hosting_show_wordpress_support_pricing` | read-only | `PricingWordpressSupport` | Show Wordpress Support Pricing |
| `get_host_order_price(*, data)` | `POST /api/chost/v1/hosting/pricing/host-order` | `hosting_get_host_order_price` |  | `PricingGetHostOrderPriceResult` | Get Host Order Price |
| `get_convert_retailer_host_to_host_order_price(*, data)` | `POST /api/chost/v1/hosting/pricing/convert-retailer-host-to-host-order` | `hosting_get_convert_retailer_host_to_host_order_price` |  | `PricingGetConvertRetailerHostToHostOrderPriceResult` | Get Convert Retailer Host To Host Order Price |
| `get_retailer()` | `GET /api/chost/v1/hosting/pricing/retailer` | `hosting_show_retailer_pricing` | read-only | `PricingRetailer` | Show Retailer Pricing |
| `list_retailer_plans()` | `GET /api/chost/v1/hosting/pricing/retailer-plans` | `hosting_show_retailer_plan` | read-only, paginated | `Page[PricingRetailerPlan]` | Show Retailer Plan |

## `client.hosting.retailers`

Retailers

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list()` | `GET /api/chost/v1/hosting/retailers` | `hosting_list_retailers` | read-only, paginated | `Page[Retailer]` | List Retailers |
| `get_resource_details(retailer_id)` | `GET /api/chost/v1/hosting/retailers/{retailer_id}/resource-details` | `hosting_retailer_resource_details` | read-only | `RetailerResourceDetails` | Retailer Resource Details |
| `get_dns(retailer_id)` | `GET /api/chost/v1/hosting/retailers/{retailer_id}/dns` | `hosting_get_retailers_dns` | read-only | `RetailerDns` | Get Retailers DNS |
| `create_or_update_dns(retailer_id, *, ns1, ns2, ns3=None, ns4=None)` | `POST /api/chost/v1/hosting/retailers/{retailer_id}/dns` | `hosting_create_or_update_retailers_dns` |  | `Ack` | Create Or Update Retailers DNS |
| `list_hosts(retailer_id)` | `GET /api/chost/v1/hosting/retailers/{retailer_id}/hosts` | `hosting_list_retailer_hosts` | read-only, paginated | `Page[RetailerHost]` | List Retailer Hosts |
| `activate_host(retailer_id, retailer_host_id)` | `GET /api/chost/v1/hosting/retailers/{retailer_id}/hosts/{retailerHost_id}/activate` | `hosting_activate_retailer_hosts` | GET with side effects | `Ack` | Activate Retailer Hosts |
| `suspend_host(retailer_id, retailer_host_id)` | `GET /api/chost/v1/hosting/retailers/{retailer_id}/hosts/{retailerHost_id}/suspend` | `hosting_suspend_retailer_hosts` | GET with side effects, destructive | `Ack` | Suspend Retailer Hosts |
| `terminate_host(retailer_id, retailer_host_id)` | `GET /api/chost/v1/hosting/retailers/{retailer_id}/hosts/{retailerHost_id}/terminate` | `hosting_terminate_retailer_hosts` | GET with side effects, destructive | `Ack` | Terminate Retailer Hosts |
| `get_resource_details_by_service_id(retailer_service_id)` | `GET /api/chost/v1/hosting/services/retailer/{retailerServiceId}/resource-details` | `hosting_retailer_resource_details_by_service_id` | read-only | `RetailerResourceDetailsByServiceId` | Retailer Resource Details By Service Id |

## `client.hosting.scans`

Scan

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get_current_status(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/scan/current` | `hosting_get_current_scan_status` | read-only | `ScanCurrentStatus` | Get Current Scan Status |
| `start_wordpress(host_id, *, uri, domain)` | `POST /api/chost/v1/hosting/hosts/{host_id}/scan/wordpress` | `hosting_wordpress_scan` |  | `ScanStartWordpressResult` | Wordpress Scan |
| `get_wordpress_result(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/scan/wordpress/result` | `hosting_get_wordpress_scan_result` | read-only, paginated | `Page[ScanWordpressResult]` | Get Wordpress Scan Result |
| `get_wordpress_report(host_id, request_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/scan/wordpress/report/{requestId}` | `hosting_get_wordpress_scan_report` | read-only | `ScanWordpressReport` | Get Wordpress Scan Report |
| `get_file_results(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/scan/file` | `hosting_get_file_scan_results` | read-only, paginated | `Page[ScanFileResult]` | Get File Scan Results |
| `start_file(host_id, *, application)` | `POST /api/chost/v1/hosting/hosts/{host_id}/scan/file/start` | `hosting_start_new_file_scan` | billable | `ScanStartFileResult` | Start New File Scan |
| `get_file_price(host_id, *, application)` | `GET /api/chost/v1/hosting/hosts/{host_id}/scan/file/price` | `hosting_get_file_scan_price` | read-only | `ScanFilePrice` | Get File Scan Price |

## `client.hosting.scripts`

Scripts

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `install(host_id, *, script, domain, path, title, admin_password, admin_email)` | `POST /api/chost/v1/hosting/hosts/{host_id}/scripts/install` | `hosting_install_script` |  | `Ack` | Install Script |

## `client.hosting.settings`

Settings

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get()` | `GET /api/chost/v1/hosting/settings/reseller` | `hosting_show_all_reseller_settings` | read-only | `Setting` | Show All Reseller Settings |

## `client.hosting.smtp_ips`

SMTPIP

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/domains-smtpip` | `hosting_host_domains_smtpip` | read-only | `SmtpIp` | Host Domains SMTPIP |

## `client.hosting.ssl`

Hosting / SSL

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list_domains_status(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/certificate-status` | `hosting_list_of_domains_ssl_status` | read-only, paginated | `Page[SslDomainsStatus]` | List Of Domains SSL Status |
| `install_free_certificate(host_id, *, main_domain, subdomains)` | `POST /api/chost/v1/hosting/hosts/{host_id}/ssl-free` | `hosting_install_ssl_free_certificate` |  | `Ack` | Install SSL Free Certificate |
| `install_certificate(host_id, *, ssl_domain, certificate, key, cab=None)` | `POST /api/chost/v1/hosting/hosts/{host_id}/ssl-cert` | `hosting_install_ssl_certificate` |  | `Ack` | Install SSL Certificate |
| `uninstall_certificate(host_id, *, ssl_domain)` | `POST /api/chost/v1/hosting/hosts/{host_id}/ssl-uninstall` | `hosting_uninstall_ssl_certificate` | destructive | `Ack` | Uninstall SSL Certificate |
| `toggle_force(host_id, *, ssl_domain, status)` | `POST /api/chost/v1/hosting/hosts/{host_id}/ssl-force` | `hosting_toggle_ssl_force` |  | `Ack` | Toggle SSL Force |
| `get_status(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/ssl` | `hosting_get_ssl_status` | read-only | `SslStatus` | Get SSL Status |
| `change_status(host_id, *, status)` | `PUT /api/chost/v1/hosting/hosts/{host_id}/ssl` | `hosting_change_ssl_status` |  | `Ack` | Change SSL Status |

## `client.hosting.subdomains`

Subdomains

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get(host_id, subdomain_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/subdomains/{subdomain_id}` | `hosting_get_host_subdomain` | read-only | `Subdomain` | Get Host Subdomain |
| `delete(host_id, subdomain_id)` | `DELETE /api/chost/v1/hosting/hosts/{host_id}/subdomains/{subdomain_id}` | `hosting_remove_host_subdomain` | destructive | `Ack` | Remove Host Subdomain |
| `list(host_id)` | `GET /api/chost/v1/hosting/hosts/{host_id}/subdomains` | `hosting_list_subdomains` | read-only, paginated | `Page[Subdomain]` | List Subdomains |
| `create(host_id, *, subdomain, domain=None, is_confirmed=None)` | `POST /api/chost/v1/hosting/hosts/{host_id}/subdomains` | `hosting_add_host_subdomain` |  | `Subdomain` | Add Host Subdomain |

## `client.hosting.translations`

Translations

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get()` | `GET /api/chost/v1/hosting/translations` | `hosting_get_all` | read-only | `Translation` | Get All |
