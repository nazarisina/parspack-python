# Cloud Server (`client.server`)

<!-- این صفحه را `python -m codegen` می‌سازد؛ آن را ویرایش نکنید. -->

44 عملیات.

## `client.server.actions`

Actions

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get(action_id)` | `GET /api/public/v1/actions/{actionId}` | `server_retrieve_an_action` | read-only | `Action` | Retrieve An Action |
| `list(*, page=None, per_page=None, name=None)` | `GET /api/public/v1/actions` | `server_list_actions` | read-only, paginated | `Page[Action]` | List Actions |

## `client.server.firewalls`

Firewalls

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(*, page=None, per_page=None)` | `GET /api/public/v1/firewalls` | `server_list_of_all_firewalls_for_a_user` | read-only, paginated | `Page[Firewall]` | List of all firewalls for a user |
| `create(*, name, vm_ids=None, inbound_rules=None, outbound_rules=None)` | `POST /api/public/v1/firewalls` | `server_create_a_new_firewall` |  | `Firewall` | Create a new firewall |
| `get(firewall_id)` | `GET /api/public/v1/firewalls/{firewall_id}` | `server_retrieve_an_existing_firewall` | read-only | `Firewall` | Retrieve an existing firewall |
| `update(firewall_id, *, name, vm_ids=None, inbound_rules=None, outbound_rules=None)` | `PUT /api/public/v1/firewalls/{firewall_id}` | `server_update_a_firewall` |  | `Firewall` | Update a firewall |
| `delete(firewall_id)` | `DELETE /api/public/v1/firewalls/{firewall_id}` | `server_delete_a_firewall` | destructive | `None` | Delete a firewall |
| `add_vms(firewall_id, *, vm_ids=None)` | `POST /api/public/v1/firewalls/{firewall_id}/vms` | `server_add_vms_to_a_firewall` |  | `None` | Add VMs to a firewall |
| `remove_vms(firewall_id, *, vm_ids=None)` | `DELETE /api/public/v1/firewalls/{firewall_id}/vms` | `server_remove_vms_from_a_firewall` | destructive | `None` | Remove VMs from a firewall |
| `add_rules(firewall_id, *, inbound_rules=None, outbound_rules=None)` | `POST /api/public/v1/firewalls/{firewall_id}/rules` | `server_add_rules_to_firewall` |  | `None` | Add rules to firewall |
| `remove_rules(firewall_id, *, inbound_rules=None, outbound_rules=None)` | `DELETE /api/public/v1/firewalls/{firewall_id}/rules` | `server_remove_rules_from_firewall` | destructive | `None` | Remove rules from firewall |

## `client.server.images`

Images

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(*, type=None, page=None, per_page=None)` | `GET /api/public/v1/images` | `server_list_all_images` | read-only, paginated | `Page[Image]` | List All Images |

## `client.server.regions`

Regions

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(*, page=None, per_page=None)` | `GET /api/public/v1/regions` | `server_list_all_data_center_regions` | read-only, paginated | `Page[Region]` | List All Data Center Regions |

## `client.server.reserved_ip_actions`

Reserved IP Actions

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `create(reserved_ip, *, type, vm_id=None)` | `POST /api/public/v1/reserved_ips/{reservedIp}/actions` | `server_initiate_a_reserved_ip_action` | type-gated | `ReservedIpAction` | Initiate a Reserved IP Action |
| `get(reserved_ip, action_id)` | `GET /api/public/v1/reserved_ips/{reservedIp}/actions/{actionId}` | `server_retrieve_a_reserved_ip_action` | read-only | `ReservedIpAction` | Retrieve a Reserved IP Action |

## `client.server.reserved_ips`

Reserved IPs

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(*, page=None, per_page=None)` | `GET /api/public/v1/reserved_ips` | `server_list_reserved_ips` | read-only, paginated | `Page[ReservedIp]` | List Reserved IPs |
| `create(*, vm_id=None, region=None)` | `POST /api/public/v1/reserved_ips` | `server_create_new_reserved_ip` | billable | `ReservedIp` | Create New Reserved IP |
| `get(reserved_ip)` | `GET /api/public/v1/reserved_ips/{reservedIp}` | `server_retrieve_reserved_ip` | read-only | `ReservedIp` | Retrieve Reserved IP |
| `delete(reserved_ip)` | `DELETE /api/public/v1/reserved_ips/{reservedIp}` | `server_delete_reserved_ip` | destructive | `None` | Delete Reserved IP |

## `client.server.sizes`

Sizes

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(*, page=None, per_page=None)` | `GET /api/public/v1/sizes` | `server_list_all_vm_sizes` | read-only, paginated | `Page[Size]` | List All VM Sizes |

## `client.server.snapshots`

Snapshots

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(*, page=None, per_page=None)` | `GET /api/public/v1/snapshots` | `server_list_all_snapshots` | read-only, paginated | `Page[Snapshot]` | List All Snapshots |
| `get(snapshot_id)` | `GET /api/public/v1/snapshots/{snapshotId}` | `server_get_snapshot` | read-only | `Snapshot` | Get Snapshot |
| `delete(snapshot_id)` | `DELETE /api/public/v1/snapshots/{snapshotId}` | `server_delete_snapshot` | destructive | `None` | Delete Snapshot |

## `client.server.ssh_keys`

SSH Keys

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(*, page=None, per_page=None)` | `GET /api/public/v1/account/keys` | `server_list_all_ssh_keys` | read-only, paginated | `Page[SshKey]` | List All SSH Keys |
| `create(*, public_key, name)` | `POST /api/public/v1/account/keys` | `server_create_ssh_key` |  | `SshKey` | Create SSH Key |
| `get(id_or_finger_print)` | `GET /api/public/v1/account/keys/{idOrFingerPrint}` | `server_retrieve_ssh_key` | read-only | `SshKey` | Retrieve SSH Key |
| `update(id_or_finger_print, *, name)` | `PUT /api/public/v1/account/keys/{idOrFingerPrint}` | `server_update_ssh_key` |  | `SshKey` | Update SSH Key |
| `delete(id_or_finger_print)` | `DELETE /api/public/v1/account/keys/{idOrFingerPrint}` | `server_delete_ssh_key` | destructive | `None` | Delete SSH Key |

## `client.server.vm_actions`

VM Actions

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(id, *, page=None, per_page=None)` | `GET /api/public/v1/vms/{id}/actions` | `server_list_vm_actions` | read-only, paginated | `Page[VmAction]` | List VM Actions |
| `create(id, *, type, image=None, name=None, disk=None, size=None, …)` | `POST /api/public/v1/vms/{id}/actions` | `server_initiate_a_vm_action` | type-gated | `VmAction` | Initiate a VM Action |
| `get(id, action_id)` | `GET /api/public/v1/vms/{id}/actions/{actionId}` | `server_retrieve_a_vm_action` | read-only | `VmAction` | Retrieve A VM Action |
| `reset_password(id, *, verify_code)` | `POST /api/public/v1/vms/{id}/password/reset` | `server_reset_vm_password_using_otp` | destructive | `VmActionResetPasswordResult` | Reset VM Password using OTP |

## `client.server.vms`

VMs

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(*, page=None, per_page=None, name=None)` | `GET /api/public/v1/vms` | `server_list_all_vms` | read-only, paginated | `Page[Vm]` | List All VMs |
| `create(*, region, size, image, name=None, names=None, ssh_keys=None, backups=None, …)` | `POST /api/public/v1/vms` | `server_create_a_new_vm` | billable | `Vm` | Create a New VM |
| `get(id)` | `GET /api/public/v1/vms/{id}` | `server_retrieve_an_existing_vm` | read-only | `Vm` | Retrieve an Existing VM |
| `delete(id)` | `DELETE /api/public/v1/vms/{id}` | `server_destroy_an_existing_vm` | destructive | `None` | Destroy an Existing VM |
| `list_backups(id, *, page=None, per_page=None)` | `GET /api/public/v1/vms/{id}/backups` | `server_list_backups_for_a_vm` | read-only, paginated | `Page[VmBackup]` | List Backups for a VM |
| `get_daily_traffic_usage(id, *, date=None)` | `GET /api/public/v1/vms/{id}/traffic` | `server_retrieve_daily_traffic_usage_for_a_vm` | read-only | `VmDailyTrafficUsage` | Retrieve Daily Traffic Usage for a VM |
| `list_snapshots(id, *, page=None, per_page=None)` | `GET /api/public/v1/vms/{id}/snapshots` | `server_list_snapshots_for_a_vm` | read-only, paginated | `Page[VmSnapshot]` | List Snapshots For A VM |

## `client.server.vpcs`

VPCs

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(*, page=None, per_page=None)` | `GET /api/public/v1/vpcs` | `server_list_all_vpcs` | read-only, paginated | `Page[Vpc]` | List All VPCs |
| `create(*, name, region, ip_range, description=None)` | `POST /api/public/v1/vpcs` | `server_create_a_new_vpc` |  | `Vpc` | Create a New VPC |
| `get(vpc_id)` | `GET /api/public/v1/vpcs/{vpcId}` | `server_retrieve_an_existing_vpc` | read-only | `Vpc` | Retrieve an Existing VPC |
| `delete(vpc_id)` | `DELETE /api/public/v1/vpcs/{vpcId}` | `server_delete_a_vpc` | destructive | `None` | Delete a VPC |
| `list_member_resources(vpc_id)` | `GET /api/public/v1/vpcs/{vpcId}/members` | `server_list_the_member_resources_of_a_vpc` | read-only, paginated | `Page[VpcMemberResource]` | List the Member Resources of a VPC |
