import json
import time
import threading
import subprocess

from copy import deepcopy
from pathlib import Path
from ipaddress import ip_network


ROOT = Path(__file__).resolve().parents[1]

OUTPUT = ROOT / "data/topology.json"


def command_json(*command):

    output = subprocess.check_output(
        command,
        text=True,
        timeout=3
    )

    return json.loads(output)


def ovs_value(value):

    if isinstance(value, list) and len(value) == 2:

        if value[0] == "set":
            return [
                ovs_value(item)
                for item in value[1]
            ]

        if value[0] == "uuid":
            return value[1]

    return value


def ovs_rows(table, columns):

    result = command_json(
        "ovs-vsctl",
        "--timeout=2",
        "--format=json",
        f"--columns={columns}",
        "list",
        table
    )

    return [
        {
            key: ovs_value(value)
            for key, value in zip(result["headings"], row)
        }
        for row in result["data"]
    ]


def as_list(value):

    if value is None:
        return []

    return value if isinstance(value, list) else [value]


class TopologyMonitor:

    def __init__(self, campus, services):

        self.campus = campus
        self.services = services

        self.structure = {}
        self.previous = {}

        self.thread = None
        self.stop_event = threading.Event()

    # DISCOVER ACTUAL TOPOLOGY

    def refresh(self):

        net = self.campus.net

        server = self.campus.config["server"]

        blocks = {
            block["distribution"]: block
            for block in self.campus.config["blocks"]
        }

        labels = self.campus.config.get(
            "lab_labels", {}
        )

        segments = []

        for name, lab in self.campus.labs.items():

            segment = deepcopy(lab)

            segment["lab_name"] = labels.get(name, name)

            segment["block"] = blocks[
                lab["parent"]
            ]["prefix"].upper()

            segments.append(segment)

        segments.append({
            "name": "servers",
            "lab_name": "Server Network",
            "vlan": server["vlan"],
            "subnet": str(
                ip_network(server["ip"], strict=False)
            ),
            "gateway": server["gateway"],
            "hosts": [server["name"]]
        })

        host_segments = {
            name: segment
            for segment in segments
            for name in segment["hosts"]
        }

        nodes = []

        for switch in net.switches:

            if switch.name == "core":
                role = "core"

            elif switch.name in blocks:
                role = "distribution"

            else:
                role = "access"

            lab = self.campus.labs.get(
                switch.name, {}
            )

            nodes.append({
                "id": switch.name,
                "role": role,
                "name": labels.get(
                    switch.name,
                    switch.name
                ),
                "dpid": switch.dpid,
                "vlan": lab.get("vlan"),
                "subnet": lab.get("subnet")
            })

        for host in net.hosts:

            segment = host_segments.get(host.name, {})

            intf = host.defaultIntf()

            if host.name == "gw":
                role = "gateway"

            elif host.name == server["name"]:
                role = "server"

            else:
                role = "host"

            nodes.append({
                "id": host.name,
                "name": host.name,
                "role": role,
                "ip": intf.updateIP(),
                "mac": intf.updateMAC(),
                "vlan": segment.get("vlan"),
                "subnet": segment.get("subnet"),
                "gateway": segment.get("gateway"),
                "block": segment.get("block"),
                "lab": segment.get("lab_name")
            })

        switch_names = {
            switch.name for switch in net.switches
        }

        links = []

        for link in net.links:

            a = link.intf1
            b = link.intf2

            switch_ports = [
                intf.name
                for intf in (a, b)
                if intf.node.name in switch_names
            ]

            links.append({
                "id": f"{a.name}--{b.name}",
                "source": a.node.name,
                "target": b.node.name,
                "source_interface": a.name,
                "target_interface": b.name,
                "switch_ports": switch_ports
            })

        self.structure = {
            "nodes": nodes,
            "links": links,
            "segments": segments
        }

    # COLLECT CURRENT INTERFACE COUNTERS

    def sample(self):

        topology = deepcopy(self.structure)

        interfaces = {
            item["ifname"]: item
            for item in command_json(
                "ip", "-j", "-s", "link", "show"
            )
        }

        ports = {
            item["name"]: item
            for item in ovs_rows(
                "Port",
                "name,tag,trunks,vlan_mode"
            )
        }

        controllers = {
            item["_uuid"]: item["is_connected"]
            for item in ovs_rows(
                "Controller",
                "_uuid,is_connected"
            )
        }

        bridges = {
            item["name"]: item
            for item in ovs_rows(
                "Bridge",
                "name,controller"
            )
        }

        now = time.monotonic()

        current = {}

        for link in topology["links"]:

            names = link["switch_ports"]

            states = []

            for name in names:

                info = interfaces.get(name)

                if info is None:

                    states.append("unknown")
                    continue

                flags = info.get("flags", [])

                states.append(
                    "up"
                    if "UP" in flags and "LOWER_UP" in flags
                    else "down"
                )

            if "down" in states:

                link["status"] = "down"

            elif states and all(
                state == "up" for state in states
            ):

                link["status"] = "up"

            else:

                link["status"] = "unknown"

            port_name = names[0] if names else None

            port = ports.get(port_name, {})

            tags = as_list(port.get("tag"))

            link["vlan"] = tags[0] if tags else None

            link["trunks"] = as_list(
                port.get("trunks")
            )

            link["rate_bps"] = None

            info = interfaces.get(port_name, {})

            stats = info.get(
                "stats64",
                info.get("stats", {})
            )

            rx = stats.get("rx", {})
            tx = stats.get("tx", {})

            if "bytes" not in rx or "bytes" not in tx:
                continue

            total_bytes = rx["bytes"] + tx["bytes"]

            link["rx_bytes"] = rx["bytes"]
            link["tx_bytes"] = tx["bytes"]

            link["rx_dropped"] = rx.get("dropped")
            link["tx_dropped"] = tx.get("dropped")

            key = (
                port_name,
                info.get("ifindex")
            )

            previous = self.previous.get(key)

            if previous:

                old_time, old_bytes = previous

                duration = now - old_time

                if duration > 0 and total_bytes >= old_bytes:

                    link["rate_bps"] = round(
                        (total_bytes - old_bytes)
                        * 8 / duration
                    )

            current[key] = (
                now,
                total_bytes
            )

        self.previous = current

        for node in topology["nodes"]:

            states = [
                link["status"]
                for link in topology["links"]
                if node["id"] in (
                    link["source"],
                    link["target"]
                )
            ]

            if "up" in states:
                node["status"] = "up"

            elif states and all(
                state == "down" for state in states
            ):
                node["status"] = "down"

            else:
                node["status"] = "unknown"

            bridge = bridges.get(node["id"])

            if bridge is not None:

                ids = as_list(
                    bridge.get("controller")
                )

                node["controller_connected"] = any(
                    controllers.get(key, False)
                    for key in ids
                )

        topology.update({
            "running": True,
            "timestamp": time.time(),
            "services": self.services()
        })

        return topology

    # ATOMIC JSON EXPORT

    def write(self, data):

        OUTPUT.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        temporary = OUTPUT.with_suffix(".tmp")

        temporary.write_text(
            json.dumps(data, indent=2)
        )

        temporary.replace(OUTPUT)

    def monitor(self):

        while not self.stop_event.is_set():

            try:

                self.write(self.sample())

            except Exception as error:

                self.write({
                    **deepcopy(self.structure),
                    "running": True,
                    "timestamp": time.time(),
                    "error": str(error)
                })

            self.stop_event.wait(2)

    def start(self):

        self.refresh()

        self.stop_event.clear()

        self.thread = threading.Thread(
            target=self.monitor,
            daemon=True
        )

        self.thread.start()

    def stop(self):

        self.stop_event.set()

        if self.thread is not None:

            self.thread.join()
            self.thread = None

        self.write({
            **deepcopy(self.structure),
            "running": False,
            "timestamp": time.time()
        })