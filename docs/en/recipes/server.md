# Cloud Server

## List and find VMs

```python
from parspack import Parspack

client = Parspack()
for vm in client.server.vms.list_iter(per_page=100):
    ips = [net.ip_address for net in (vm.networks.v4 or [])] if vm.networks else []
    print(vm.id, vm.name, vm.status, ips)

vm = client.resolve_vm("example.com")  # an id, an IP address or a name
print(vm.id)
```

## Create a VM and wait for it

Creating a VM is billable. `wait_for_action` polls the action until it completes.

```python
from parspack import Parspack

client = Parspack(allow_billing=True)
sizes = client.server.sizes.list()
regions = client.server.regions.list()
images = client.server.images.list(type="distribution")
vm = client.server.vms.create(
    name="web-1", region=regions[0].slug, size=sizes[0].slug, image=images[0].slug
)
print(vm.id, vm.status)
```

```python
from parspack import Parspack

client = Parspack()
action = client.server.vm_actions.create("63e1-971a-654f-6bac", type="reboot")
done = client.wait_for_action(action.id, vm_id="63e1-971a-654f-6bac", poll_interval=2)
print(done.status)
```

## Snapshots and firewalls

```python
from parspack import Parspack

client = Parspack()
for snapshot in client.server.snapshots.list():
    print(snapshot.id, snapshot.name)

firewall = client.server.firewalls.create(
    name="web",
    inbound_rules=[{"protocol": "tcp", "ports": "443", "sources": {"addresses": ["0.0.0.0/0"]}}],
)
print(firewall.id)
```
