
import json
import subprocess

from pathlib import Path
from ipaddress import ip_network

ROOT = Path(__file__).resolve().parents[1]

def export_inventory(net):

    devices = []
    segments = {}

    for host in net.hosts:

        if host.name == "gw":
            continue

        intf = host.defaultIntf()

        if not intf or not intf.link:
            continue

        ip = intf.updateIP()

        if not ip:
            continue

        link = intf.link

        peer = (
            link.intf2
            if link.intf1 == intf
            else link.intf1
        )

        switch = peer.node.name

        vlan = int(
            subprocess.check_output(
                [
                    "ovs-vsctl", "get",
                    "Port", peer.name, "tag"
                ],
                text=True
            ).strip()
        )

        subnet = ip_network(
            f"{ip}/24",
            strict=False
        )

        if switch.startswith("clab"):
            block = "C"
            lab = switch
            department = None

        elif switch.startswith("slab"):
            block = "S"
            lab = switch
            department = None

        else:
            block = None
            lab = None
            department = "Servers"

        device = {
            "host": host.name,
            "ip": ip,
            "mac": intf.MAC(),
            "vlan": vlan,
            "subnet": str(subnet),
            "block": block,
            "lab": lab,
            "department": department,
            "switch": switch,
            "interface": peer.name
        }

        devices.append(device)

        gateway = str(subnet.network_address + 1)

        segments[vlan] = {
            "vlan": vlan,
            "subnet": str(subnet),
            "gateway": gateway,
            "block": block,
            "lab": lab,
            "department": department
        }

    output = {
        "devices": devices,
        "segments": list(segments.values())
    }

    path = ROOT / "data" / "inventory.json"

    path.parent.mkdir(exist_ok=True)

    path.write_text(
        json.dumps(output, indent=4)
    )

    print("Inventory exported:", path)
    print("Devices:", len(devices))
    print("Segments:", len(segments))

    return str(path)