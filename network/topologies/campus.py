import hashlib
import json
import re
import time
import tempfile
import subprocess

from pathlib import Path
from ipaddress import ip_address, ip_network

from mininet.net import Mininet
from mininet.node import RemoteController, OVSSwitch, Host
from mininet.link import TCLink


ROOT = Path(__file__).resolve().parents[2]


class CampusHost(Host):

    def __init__(self, name, **params):

        if not params.get("mac"):

            digest = hashlib.blake2b(
                f"sdn-campus:{name}".encode(),
                digest_size=5
            ).hexdigest()

            params["mac"] = "02:" + ":".join(
                digest[i:i + 2]
                for i in range(0, 10, 2)
            )

        super().__init__(name, **params)


class CampusNetwork:

    def __init__(self, config_path):

        self.config_path = Path(config_path).resolve()

        with open(self.config_path) as file:
            self.config = json.load(file)

        self.net = None
        self.gateway = None
        self.running = False
        self.switch_id = 1

        self.labs = {}
        self.clients = {}
        self.port_rules = []
        self.dns_process = None

        logs = ROOT / "logs"
        logs.mkdir(exist_ok=True)

        self.run_dir = Path(
            tempfile.mkdtemp(
                prefix="campus-",
                dir=logs
            )
        )

    # SYSTEM COMMANDS

    def ovs(self, *args):

        subprocess.run(
            ["ovs-vsctl", *map(str, args)],
            check=True
        )

    def node_run(self, node, *args):

        out, err, status = node.pexec(*map(str, args))

        if status != 0:
            raise RuntimeError(
                f"{node.name}: {out} {err}"
            )

        return out

    def stop_process(self, process):

        if process is not None and process.poll() is None:

            process.terminate()

            try:
                process.wait(timeout=3)

            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    # SWITCH CREATION

    def create_switch(self, name):

        switch = self.net.addSwitch(
            name,
            dpid=f"{self.switch_id:016x}",
            protocols="OpenFlow13",
            failMode="secure",
            batch=False
        )

        self.switch_id += 1

        if self.running:
            switch.start(self.net.controllers)

        return switch

    # VLAN CONFIGURATION

    def configure_port(self, port, vlan):

        if isinstance(vlan, int):

            self.ovs(
                "clear", "Port", port, "trunks"
            )

            self.ovs(
                "set", "Port", port,
                "vlan_mode=access",
                f"tag={vlan}"
            )

        else:

            self.ovs(
                "clear", "Port", port, "tag"
            )

            trunks = ",".join(map(str, vlan))

            self.ovs(
                "set", "Port", port,
                "vlan_mode=trunk",
                f"trunks={trunks}"
            )

    def connect(self, a, b, bandwidth, vlan):

        link = self.net.addLink(
            a,
            b,
            bw=bandwidth,
            delay=self.config["links"]["delay"]
        )

        for intf in (link.intf1, link.intf2):

            node = intf.node

            if not isinstance(node, OVSSwitch):
                continue

            if self.running:
                node.attach(intf)
                self.configure_port(intf.name, vlan)

            else:
                self.port_rules.append(
                    (intf.name, vlan)
                )

        return link

    # DYNAMIC VLAN AND CIDR ALLOCATION

    def get_block(self, distribution):

        for block in self.config["blocks"]:

            if block["distribution"] == distribution:
                return block

        raise ValueError(
            "Parent must be a distribution switch"
        )

    def allocate_segment(self, name, distribution):

        block = self.get_block(distribution)

        pattern = (
            re.escape(block["prefix"])
            + r"lab([1-9][0-9]?)"
        )

        match = re.fullmatch(pattern, name)

        if not match:
            raise ValueError(
                f"Invalid lab name for {distribution}"
            )

        number = int(match.group(1))

        vlan = block["vlan_base"] + number

        prefix = f"{block['network_prefix']}.{number}"

        return {
            "name": name,
            "parent": distribution,
            "vlan": vlan,
            "subnet": f"{prefix}.0/24",
            "gateway": f"{prefix}.1",
            "pool_start": f"{prefix}.10",
            "pool_end": f"{prefix}.250",
            "hosts": []
        }

    # LAYER 3 GATEWAY

    def create_gateway_interface(self, vlan, address):

        parent = self.gateway.defaultIntf().name

        interface = f"gw{vlan}"

        self.node_run(
            self.gateway,
            "ip", "link", "add",
            "link", parent,
            "name", interface,
            "type", "vlan",
            "id", vlan
        )

        self.node_run(
            self.gateway,
            "ip", "addr", "add",
            f"{address}/24",
            "dev", interface
        )

        self.node_run(
            self.gateway,
            "ip", "link", "set",
            interface, "up"
        )

    # DHCP AND DNS SERVER

    def restart_dhcp(self):

        self.stop_process(self.dns_process)

        server = self.config["server"]

        server_ip = server["ip"].split("/")[0]

        lines = [
            "bind-interfaces",
            "except-interface=lo",
            "no-resolv",
            "no-hosts",
            "dhcp-authoritative",
            "log-dhcp",
            f"dhcp-leasefile={self.run_dir}/dhcp.leases",
            f"address=/campus.test/{server_ip}",
            f"interface=gw{server['vlan']}"
        ]

        for segment in self.labs.values():

            vlan = segment["vlan"]

            tag = f"v{vlan}"

            lines.extend([
                f"interface=gw{vlan}",

                (
                    f"dhcp-range=set:{tag},"
                    f"{segment['pool_start']},"
                    f"{segment['pool_end']},"
                    "255.255.255.0,12h"
                ),

                (
                    f"dhcp-option=tag:{tag},"
                    f"option:router,{segment['gateway']}"
                ),

                (
                    f"dhcp-option=tag:{tag},"
                    f"option:dns-server,{segment['gateway']}"
                )
            ])

        config = self.run_dir / "dnsmasq.conf"

        config.write_text(
            "\n".join(lines) + "\n"
        )

        logfile = self.run_dir / "dnsmasq.log"

        with open(logfile, "a") as log:

            self.dns_process = self.gateway.popen(
                [
                    "dnsmasq",
                    "--no-daemon",
                    f"--conf-file={config}"
                ],
                stdout=log,
                stderr=subprocess.STDOUT
            )

        time.sleep(0.5)

        if self.dns_process.poll() is not None:
            raise RuntimeError(
                f"DHCP service failed. Check {logfile}"
            )

        print("DHCP/DNS service ready")

    # DHCP CLIENT

    def start_dhcp_client(self, host):

        interface = host.defaultIntf().name

        script = ROOT / "scripts/campus-dhcp.sh"

        logfile = self.run_dir / f"{host.name}.log"

        with open(logfile, "a") as log:

            process = host.popen(
                [
                    "udhcpc",
                    "-f",
                    "-n",
                    "-i", interface,
                    "-s", str(script),
                    "-p", str(
                        self.run_dir / f"{host.name}.pid"
                    ),
                    "-t", "15",
                    "-T", "3"
                ],
                stdout=log,
                stderr=subprocess.STDOUT
            )

        self.clients[host.name] = process

    def wait_for_ip(self, host, segment):

        subnet = ip_network(segment["subnet"])

        deadline = time.monotonic() + 60

        while time.monotonic() < deadline:

            address = host.defaultIntf().updateIP()

            if address and ip_address(address) in subnet:

                print(f"DHCP: {host.name} -> {address}")

                return address

            process = self.clients[host.name]

            if process.poll() is not None:
                break

            time.sleep(0.3)

        raise RuntimeError(
            f"DHCP failed for {host.name}. "
            f"Check {self.run_dir}/{host.name}.log"
        )

    # ADD LAB

    def add_lab(self, name, distribution):

        if name in self.net.nameToNode:
            raise ValueError("Device already exists")

        segment = self.allocate_segment(
            name, distribution
        )

        switch = self.create_switch(name)

        parent = self.net.get(distribution)

        self.connect(
            parent,
            switch,
            self.config["links"]["distribution_to_access"],
            segment["vlan"]
        )

        self.labs[name] = segment

        if self.running:

            self.create_gateway_interface(
                segment["vlan"],
                segment["gateway"]
            )

            self.restart_dhcp()

        print(
            f"Lab: {name} | "
            f"VLAN: {segment['vlan']} | "
            f"Subnet: {segment['subnet']}"
        )

        return switch

    # ADD HOST

    def add_host(self, name, lab):

        if not re.fullmatch(
            r"[a-zA-Z][a-zA-Z0-9]{0,9}",
            name
        ):
            raise ValueError("Invalid host name")

        if name in self.net.nameToNode:
            raise ValueError("Device already exists")

        if lab not in self.labs:
            raise ValueError("Access switch does not exist")

        segment = self.labs[lab]

        host = self.net.addHost(
            name,
            ip=None
        )

        switch = self.net.get(lab)

        self.connect(
            host,
            switch,
            self.config["links"]["access_to_pc"],
            segment["vlan"]
        )

        segment["hosts"].append(name)

        if self.running:

            host.configDefault()

            try:

                self.start_dhcp_client(host)

                self.wait_for_ip(host, segment)

            except Exception:

                self.remove_host(name)

                raise

        return host

    # REMOVE LINKS

    def delete_node_links(self, node):

        for link in list(self.net.links):

            interfaces = [
                link.intf1,
                link.intf2
            ]

            if not any(
                intf.node is node
                for intf in interfaces
            ):
                continue

            for intf in interfaces:

                if isinstance(intf.node, OVSSwitch):
                    intf.node.detach(intf)

            self.net.delLink(link)

    # REMOVE HOST

    def remove_host(self, name):

        for segment in self.labs.values():

            if name not in segment["hosts"]:
                continue

            process = self.clients.pop(name, None)

            self.stop_process(process)

            host = self.net.get(name)

            self.delete_node_links(host)

            self.net.delNode(host)

            segment["hosts"].remove(name)

            print(f"Host removed: {name}")

            return

        raise ValueError("Lab host not found")

    # REMOVE LAB

    def remove_lab(self, name):

        if name not in self.labs:
            raise ValueError("Lab not found")

        segment = self.labs[name]

        if segment["hosts"]:
            raise ValueError(
                "Remove the lab hosts first"
            )

        switch = self.net.get(name)

        self.delete_node_links(switch)

        self.net.delNode(switch)

        self.node_run(
            self.gateway,
            "ip", "link", "delete",
            f"gw{segment['vlan']}"
        )

        del self.labs[name]

        self.config.get(
            "lab_labels", {}
        ).pop(name, None)

        self.restart_dhcp()

        print(f"Lab removed: {name}")

    # RENAME LAB

    def rename_lab(self, name, new_name):

        if name not in self.labs:
            raise ValueError("Lab not found")

        new_name = new_name.strip()

        if not new_name:
            raise ValueError("Lab name cannot be empty")

        labels = self.config.setdefault(
            "lab_labels", {}
        )

        labels[name] = new_name

        print(f"{name} renamed to {new_name}")

    # DISPLAY LABS

    def show_labs(self):

        labels = self.config.get("lab_labels", {})

        for name, segment in self.labs.items():

            display_name = labels.get(name, name)

            print(
                f"Switch: {name} | "
                f"Lab: {display_name} | "
                f"VLAN: {segment['vlan']} | "
                f"Subnet: {segment['subnet']} | "
                f"Hosts: {len(segment['hosts'])}"
            )

    # BUILD CAMPUS

    def build(self):

        self.net = Mininet(
            controller=None,
            host=CampusHost,
            switch=OVSSwitch,
            link=TCLink,
            autoSetMacs=False,
            build=False
        )

        controller = self.config["controller"]

        self.net.addController(
            "c0",
            controller=RemoteController,
            ip=controller["ip"],
            port=controller["port"]
        )

        core = self.create_switch("core")

        server_config = self.config["server"]

        server = self.net.addHost(
            server_config["name"],
            ip=server_config["ip"],
            defaultRoute=f"via {server_config['gateway']}"
        )

        self.connect(
            server,
            core,
            self.config["links"]["server_to_core"],
            server_config["vlan"]
        )

        self.gateway = self.net.addHost(
            "gw",
            ip=None
        )

        all_vlans = [server_config["vlan"]]

        for block in self.config["blocks"]:

            base = block["vlan_base"]

            all_vlans.extend(
                range(base + 1, base + 100)
            )

        self.connect(
            core,
            self.gateway,
            1000,
            all_vlans
        )

        for block in self.config["blocks"]:

            distribution = self.create_switch(
                block["distribution"]
            )

            base = block["vlan_base"]

            vlans = list(
                range(base + 1, base + 100)
            )

            self.connect(
                core,
                distribution,
                self.config["links"]["core_to_distribution"],
                vlans
            )

            for lab, hosts in block["labs"].items():

                self.add_lab(
                    lab,
                    block["distribution"]
                )

                for host in hosts:

                    self.add_host(host, lab)

        self.net.build()

    # START NETWORK

    def start(self):

        self.build()

        self.net.start()

        self.running = True

        for port, vlan in self.port_rules:

            self.configure_port(port, vlan)

        self.net.waitConnected(timeout=15)

        self.node_run(
            self.gateway,
            "sysctl",
            "-w",
            "net.ipv4.ip_forward=1"
        )

        server = self.config["server"]

        self.create_gateway_interface(
            server["vlan"],
            server["gateway"]
        )

        for segment in self.labs.values():

            self.create_gateway_interface(
                segment["vlan"],
                segment["gateway"]
            )

        self.restart_dhcp()

        for segment in self.labs.values():

            for name in segment["hosts"]:

                host = self.net.get(name)

                self.start_dhcp_client(host)

                self.wait_for_ip(host, segment)

        print("\nCampus network started")
        print("Switches:", len(self.net.switches))
        print("Hosts:", len(self.net.hosts))
        print("Lab VLANs:", len(self.labs))

        return self.net

    # DISPLAY VLANS

    def show_vlans(self):

        print(
            f"{'Lab':<10}"
            f"{'VLAN':<8}"
            f"{'Subnet':<20}"
            f"{'Gateway':<16}"
            f"{'Hosts':<8}"
        )

        for segment in self.labs.values():

            print(
                f"{segment['name']:<10}"
                f"{segment['vlan']:<8}"
                f"{segment['subnet']:<20}"
                f"{segment['gateway']:<16}"
                f"{len(segment['hosts']):<8}"
            )

    # SAVE CONFIGURATION

    def save_config(self):

        for block in self.config["blocks"]:

            block["labs"] = {
                name: segment["hosts"]
                for name, segment in self.labs.items()
                if segment["parent"] == block["distribution"]
            }

        temporary = self.config_path.with_suffix(
            ".json.tmp"
        )

        temporary.write_text(
            json.dumps(self.config, indent=4) + "\n"
        )

        temporary.replace(self.config_path)

        print("Campus configuration saved")

    # STOP NETWORK

    def stop(self):

        for process in self.clients.values():

            self.stop_process(process)

        self.clients.clear()

        self.stop_process(self.dns_process)

        if self.net is not None:

            self.net.stop()

            self.net = None

        self.running = False