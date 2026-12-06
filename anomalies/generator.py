import json
import time
import subprocess

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

EVENTS = ROOT / "data/raw/anomalies.jsonl"


class AnomalyGenerator:

    def __init__(self, campus):

        self.campus = campus
        self.active = None
        self.undo = []

        EVENTS.parent.mkdir(
            parents=True,
            exist_ok=True
        )

    def run(self, node, command):

        out, err, status = node.pexec(*command)

        if status != 0:

            raise RuntimeError(
                f"{node.name}: {out} {err}"
            )

        return out

    def log(self, event):

        record = {
            **self.active,
            "event": event,
            "timestamp": time.time()
        }

        with open(EVENTS, "a") as file:

            file.write(
                json.dumps(record) + "\n"
            )

    def get_host(self, name):

        for host in self.campus.net.hosts:

            if host.name == name and name != "gw":
                return host

        raise ValueError("Invalid campus host")

    def get_links(self, first, second=None):

        links = []

        for link in self.campus.net.links:

            names = {
                link.intf1.node.name,
                link.intf2.node.name
            }

            if first not in names:
                continue

            if second is not None and second not in names:
                continue

            links.append(link)

        if not links:
            raise ValueError("No matching links found")

        return links

    # LINK, HOST AND SWITCH ISOLATION

    def link_commands(self, links):

        commands = []

        for link in links:

            for intf in (link.intf1, link.intf2):

                node = intf.node

                info = json.loads(
                    self.run(node, [
                        "ip", "-j", "link", "show",
                        "dev", intf.name
                    ])
                )[0]

                original = (
                    "up" if "UP" in info["flags"]
                    else "down"
                )

                apply = [
                    "ip", "link", "set",
                    "dev", intf.name, "down"
                ]

                restore = [
                    "ip", "link", "set",
                    "dev", intf.name, original
                ]

                commands.append(
                    (node, apply, restore)
                )

        return commands

    # LATENCY AND PACKET LOSS

    def impairment_commands(self, host, kind, value):

        intf = host.defaultIntf()

        qdiscs = json.loads(
            self.run(host, [
                "tc", "-j", "qdisc", "show",
                "dev", intf.name
            ])
        )

        netem = next(
            (
                qdisc for qdisc in qdiscs
                if qdisc["kind"] == "netem"
            ),
            None
        )

        if netem is None:

            raise RuntimeError(
                f"No netem queue found on {intf.name}"
            )

        original_delay = str(
            self.campus.config["links"]["delay"]
        )

        base = [
            "tc", "qdisc", "change",
            "dev", intf.name
        ]

        if netem.get("root"):

            base.append("root")

        else:

            base.extend([
                "parent", netem["parent"]
            ])

        base.extend([
            "handle", netem["handle"],
            "netem"
        ])

        if kind == "delay":

            value = int(value)

            if not 1 <= value <= 5000:
                raise ValueError("Delay must be 1-5000 ms")

            apply = base + [
                "delay", f"{value}ms",
                "loss", "0%"
            ]

        else:

            value = float(value)

            if not 0 <= value <= 100:
                raise ValueError("Loss must be 0-100%")

            apply = base + [
                "delay", original_delay,
                "loss", f"{value}%"
            ]

        restore = base + [
            "delay", original_delay,
            "loss", "0%"
        ]

        return [(host, apply, restore)]

    # START ANOMALY

    def start(self, kind, args):

        if self.active is not None:

            raise RuntimeError(
                "An anomaly is already active. "
                "Run anomaly off first."
            )

        if kind == "link" and len(args) == 2:

            commands = self.link_commands(
                self.get_links(args[0], args[1])
            )

        elif kind == "host" and len(args) == 1:

            self.get_host(args[0])

            commands = self.link_commands(
                self.get_links(args[0])
            )

        elif kind == "switch" and len(args) == 1:

            switches = {
                switch.name
                for switch in self.campus.net.switches
            }

            if args[0] not in switches:
                raise ValueError("Switch not found")

            commands = self.link_commands(
                self.get_links(args[0])
            )

        elif kind in ("delay", "loss") and len(args) == 2:

            host = self.get_host(args[0])

            commands = self.impairment_commands(
                host, kind, args[1]
            )

        elif kind == "burst" and len(args) == 2:

            self.burst(args[0], args[1])
            return

        else:

            raise ValueError(
                "Invalid anomaly command"
            )

        self.active = {
            "id": time.time_ns(),
            "type": kind,
            "target": args,
            "start_time": time.time()
        }

        self.log("start")

        try:

            for node, apply, restore in commands:

                self.run(node, apply)

                self.undo.append(
                    (node, restore)
                )

        except Exception:

            self.log("error")
            self.stop()
            raise

        print("Anomaly ON:", kind)
        print("Target:", " ".join(args))

    # CONTROLLED INTERNAL TRAFFIC BURST

    def burst(self, source_name, destination_name):

        source = self.get_host(source_name)
        destination = self.get_host(destination_name)

        if source is destination:
            raise ValueError("Select different hosts")

        destination_ip = destination.defaultIntf().updateIP()

        if not destination_ip:
            raise ValueError("Destination has no IP address")

        self.active = {
            "id": time.time_ns(),
            "type": "burst",
            "target": [source_name, destination_name],
            "start_time": time.time()
        }

        self.log("start")

        process = None

        try:

            process = source.popen(
                [
                    "ping",
                    "-c", "100",
                    "-i", "0.1",
                    "-W", "1",
                    destination_ip
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )

            print("Internal traffic burst started")

            process.wait(timeout=15)

        except subprocess.TimeoutExpired:

            print("Traffic burst timed out")

        except KeyboardInterrupt:

            print("Traffic burst interrupted")

        finally:

            if process is not None and process.poll() is None:

                process.terminate()

                try:
                    process.wait(timeout=2)

                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()

            self.log("end")
            self.active = None

        print("Traffic burst finished")

    # RESTORE NETWORK

    def stop(self):

        if self.active is None:
            return

        failed = []

        for node, restore in reversed(self.undo):

            try:

                self.run(node, restore)

            except Exception as error:

                failed.append((node, restore))

                print("Restore error:", error)

        self.undo = list(reversed(failed))

        if self.undo:

            raise RuntimeError(
                "Some settings could not be restored. "
                "Run anomaly off again."
            )

        self.log("end")

        self.active = None

        print("Anomaly OFF")
        print("Network settings restored")

    def status(self):

        if self.active is None:

            print("Anomaly: OFF")

        else:

            print("Anomaly: ON")
            print("Type:", self.active["type"])
            print("Target:", self.active["target"])

            elapsed = (
                time.time() - self.active["start_time"]
            )

            print(f"Duration: {elapsed:.1f} seconds")