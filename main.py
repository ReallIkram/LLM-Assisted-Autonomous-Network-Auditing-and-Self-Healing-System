import os
import sys
import json
import time
import socket
import signal
import subprocess

from pathlib import Path

from mininet.cli import CLI
from mininet.link import TCIntf

from network import dns, internet
from network.topologies.campus import CampusNetwork

from telemetry.inventory import export_inventory
from telemetry.topology import TopologyMonitor

from traffic.generator import TrafficGenerator
from anomalies.generator import AnomalyGenerator


ROOT = Path(__file__).resolve().parent

CONFIG = ROOT / "network/configs/campus.json"
COLLECTOR = ROOT / "backend/collector.py"
LOG = ROOT / "logs/telemetry.log"


# FIX HTB QUANTUM WARNINGS

original_bw_commands = TCIntf.bwCmds


def fixed_bw_commands(self, *args, **kwargs):

    commands, parent = original_bw_commands(
        self, *args, **kwargs
    )

    commands = [
        command + " quantum 15140"
        if " class add " in command
        and " htb " in command
        and " quantum " not in command
        else command
        for command in commands
    ]

    return commands, parent


TCIntf.bwCmds = fixed_bw_commands


class CampusCLI(CLI):

    def __init__(self, campus):

        self.campus = campus
        self.collector = None

        self.traffic = TrafficGenerator(campus)
        self.anomalies = AnomalyGenerator(campus)

        self.monitor = TopologyMonitor(
            campus,
            self.service_status
        )

        try:

            self.monitor.start()

            super().__init__(campus.net)

        finally:

            try:
                self.traffic.stop()

            finally:

                try:
                    self.anomalies.stop()

                finally:

                    try:
                        self.stop_telemetry()

                    finally:
                        self.monitor.stop()

    # SERVICE STATUS FOR DASHBOARD

    def service_status(self):

        anomaly = self.anomalies.active

        return {
            "internet": internet.enabled,
            "telemetry": self.telemetry_running(),
            "traffic": self.traffic.running(),
            "anomaly": (
                anomaly["type"]
                if anomaly else None
            )
        }

    # TELEMETRY

    def telemetry_running(self):

        return (
            self.collector is not None
            and self.collector.poll() is None
        )

    def start_telemetry(self):

        if self.telemetry_running():
            print("Telemetry already ON")
            return

        export_inventory(self.campus.net)

        LOG.parent.mkdir(exist_ok=True)

        with open(LOG, "a") as log:

            self.collector = subprocess.Popen(
                [
                    sys.executable,
                    "-u",
                    str(COLLECTOR)
                ],
                cwd=ROOT,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True
            )

        time.sleep(1)

        if self.telemetry_running():
            print("Telemetry ON")

        else:
            print(
                "Telemetry failed. "
                "Check logs/telemetry.log"
            )

    def stop_telemetry(self):

        if not self.telemetry_running():
            self.collector = None
            return

        process = self.collector

        try:

            process.send_signal(signal.SIGINT)
            process.wait(timeout=5)

        except subprocess.TimeoutExpired:

            process.kill()
            process.wait()

        except ProcessLookupError:
            pass

        self.collector = None

        print("Telemetry OFF")

    def do_telemetry(self, line):

        action = line.strip().lower()

        try:

            if action == "on":
                self.start_telemetry()

            elif action == "off":

                if self.telemetry_running():
                    self.stop_telemetry()

                else:
                    print("Telemetry already OFF")

            elif action == "status":

                print(
                    "Telemetry:",
                    "ON" if self.telemetry_running()
                    else "OFF"
                )

            else:
                print("Usage: telemetry on|off|status")

        except Exception as error:
            print("Telemetry error:", error)

    # INTERNET

    def do_internet(self, line):

        action = line.strip().lower()

        try:

            if action == "on":
                internet.enable(self.campus.net)

            elif action == "off":

                if internet.enabled:
                    internet.disable()

                else:
                    print("Internet already OFF")

            elif action == "status":

                print(
                    "Internet:",
                    "ON" if internet.enabled else "OFF"
                )

            else:
                print("Usage: internet on|off|status")

        except Exception as error:
            print("Internet error:", error)

    # TRAFFIC GENERATOR

    def do_traffic(self, line):

        action = line.strip().lower()

        try:

            if action == "on":

                self.traffic.start(
                    lambda: internet.enabled
                )

            elif action == "off":

                self.traffic.stop()

                print("Traffic generator OFF")

            elif action == "status":

                self.traffic.status()

            else:

                print("Usage: traffic on|off|status")

        except Exception as error:
            print("Traffic error:", error)

    # ANOMALY GENERATOR

    def do_anomaly(self, line):

        args = line.split()

        if not args:

            print("""
ANOMALY COMMANDS

anomaly link <node1> <node2>
anomaly host <host>
anomaly switch <switch>
anomaly delay <host> <milliseconds>
anomaly loss <host> <percentage>
anomaly burst <source> <destination>
anomaly status
anomaly off
""")

            return

        action = args[0].lower()

        try:

            if action == "off":

                self.anomalies.stop()

            elif action == "status":

                self.anomalies.status()

            else:

                self.anomalies.start(
                    action,
                    args[1:]
                )

        except Exception as error:
            print("Anomaly error:", error)

    # DYNAMIC TOPOLOGY

    def change_topology(
        self,
        operation,
        line,
        count,
        maxsplit=-1
    ):

        args = line.split(maxsplit=maxsplit)

        if len(args) != count:

            print("Invalid arguments. Type commands.")
            return

        if self.anomalies.active is not None:

            print(
                "Stop the active anomaly before "
                "changing topology."
            )

            return

        telemetry_active = self.telemetry_running()
        traffic_active = self.traffic.running()

        try:

            if traffic_active:
                self.traffic.stop()

            if telemetry_active:
                self.stop_telemetry()

            operation(*args)

        except Exception as error:

            print("Topology error:", error)

        finally:

            # Synchronize DNS with the updated network.

            try:

                dns.sync(self.campus.net)

            except Exception as error:
                print("DNS error:", error)

            # Update the React dashboard topology.

            try:

                self.monitor.refresh()

            except Exception as error:
                print("Topology monitor error:", error)

            # Update telemetry inventory and interfaces.

            try:

                if telemetry_active:
                    self.start_telemetry()

                else:
                    export_inventory(self.campus.net)

            except Exception as error:
                print("Telemetry error:", error)

            # Resume traffic generation.

            if traffic_active:

                try:

                    self.traffic.start(
                        lambda: internet.enabled
                    )

                except Exception as error:
                    print("Traffic error:", error)

    def do_addhost(self, line):

        self.change_topology(
            self.campus.add_host,
            line,
            2
        )

    def do_addswitch(self, line):

        self.change_topology(
            self.campus.add_lab,
            line,
            2
        )

    def do_removehost(self, line):

        self.change_topology(
            self.campus.remove_host,
            line,
            1
        )

    def do_removeswitch(self, line):

        self.change_topology(
            self.campus.remove_lab,
            line,
            1
        )

    def do_renamelab(self, line):

        self.change_topology(
            self.campus.rename_lab,
            line,
            2,
            maxsplit=1
        )

    # NETWORK INFORMATION

    def do_showlabs(self, line):
        self.campus.show_labs()

    def do_showvlans(self, line):
        self.campus.show_vlans()

    def do_showsubnets(self, line):
        self.campus.show_vlans()

    def do_showdevices(self, line):
        self.do_dump("")

    def do_showinventory(self, line):

        try:

            export_inventory(self.campus.net)

            self.monitor.refresh()

        except Exception as error:
            print("Inventory error:", error)

    def do_saveconfig(self, line):

        try:

            self.campus.save_config()

        except Exception as error:
            print("Configuration error:", error)

    def do_pingcampus(self, line):

        hosts = [
            host
            for host in self.campus.net.hosts
            if host.name != "gw"
        ]

        self.campus.net.ping(hosts=hosts)

    # NETWORK STATUS

    def do_status(self, line):

        net = self.campus.net

        connected = sum(
            switch.connected()
            for switch in net.switches
        )

        print("\n" + "=" * 40)
        print("SDN CAMPUS NETWORK STATUS")
        print("=" * 40)

        print("Switches:", len(net.switches))
        print("Hosts:", len(net.hosts))
        print("Links:", len(net.links))
        print("Lab VLANs:", len(self.campus.labs))

        print(
            "Controller:",
            f"{connected}/{len(net.switches)} "
            "switches connected"
        )

        print(
            "Internet:",
            "ON" if internet.enabled else "OFF"
        )

        print(
            "Telemetry:",
            "ON" if self.telemetry_running()
            else "OFF"
        )

        print(
            "Traffic:",
            "ON" if self.traffic.running()
            else "OFF"
        )

        print(
            "Anomaly:",
            self.anomalies.active["type"]
            if self.anomalies.active else "OFF"
        )

        print("=" * 40)

    # COMMAND LIST

    def do_commands(self, line):

        print("""
========================================
            CAMPUS COMMANDS
========================================

INTERNET
    internet on
    internet off
    internet status

TELEMETRY
    telemetry on
    telemetry off
    telemetry status

TRAFFIC
    traffic on
    traffic off
    traffic status

ANOMALIES
    anomaly link <node1> <node2>
    anomaly host <host>
    anomaly switch <switch>
    anomaly delay <host> <milliseconds>
    anomaly loss <host> <percentage>
    anomaly burst <source> <destination>
    anomaly status
    anomaly off

TOPOLOGY
    addhost <host> <lab>
    addswitch <lab> <distribution>
    removehost <host>
    removeswitch <lab>
    renamelab <lab> <name>

NETWORK INFORMATION
    status
    showlabs
    showvlans
    showsubnets
    showdevices
    showinventory

TESTING
    pingcampus
    pingall
    nodes
    net
    links

CONFIGURATION
    saveconfig

GENERAL
    commands
    exit

========================================
""")


# CONTROLLER CHECK

def controller_ready():

    with open(CONFIG) as file:
        config = json.load(file)

    controller = config["controller"]

    try:

        with socket.create_connection(
            (
                controller["ip"],
                int(controller["port"])
            ),
            timeout=2
        ):

            return True

    except OSError:

        return False


# MAIN APPLICATION

def main():

    if os.geteuid() != 0:

        print("Run: sudo /usr/bin/python3 main.py")
        return 1

    campus = None

    try:

        if not controller_ready():

            print("Ryu controller is OFF.")
            print("Start Ryu controller first.")
            return 1

        campus = CampusNetwork(CONFIG)

        campus.start()

        dns.sync(campus.net)

        print("Campus DNS forwarding ready")

        export_inventory(campus.net)

        print("\n" + "=" * 40)
        print("SDN CAMPUS NETWORK READY")
        print("=" * 40)
        print("Type 'commands' to view commands.")
        print("=" * 40)

        CampusCLI(campus)

        return 0

    except KeyboardInterrupt:

        print("\nStopping campus network.")
        return 0

    except Exception as error:

        print("Network error:", error)
        return 1

    finally:

        try:

            if internet.enabled:
                internet.disable()

        finally:

            if campus is not None:

                try:
                    dns.stop()

                finally:
                    campus.stop()


if __name__ == "__main__":

    sys.exit(main())