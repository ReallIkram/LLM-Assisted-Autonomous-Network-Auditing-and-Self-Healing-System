import sys
import time
import random
import threading
import tempfile
import subprocess

from pathlib import Path
from datetime import datetime


ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "logs/traffic.log"


class TrafficGenerator:

    def __init__(self, campus):

        self.campus = campus

        self.thread = None
        self.server_process = None
        self.directory = None

        self.stop_event = threading.Event()

        self.clients = []
        self.jobs = {}

        self.count = 0
        self.port = 8090

    def running(self):

        return (
            self.thread is not None
            and self.thread.is_alive()
        )

    def start(self, internet_enabled):

        if self.running():

            print("Traffic already ON")
            return

        self.stop()

        net = self.campus.net

        server_name = self.campus.config["server"]["name"]

        server = net.get(server_name)

        self.server_ip = server.defaultIntf().updateIP()

        self.clients = [
            host for host in net.hosts
            if host.name not in (server_name, "gw")
        ]

        if not self.clients:
            raise RuntimeError("No campus clients available")

        self.addresses = {
            host.name: host.defaultIntf().updateIP()
            for host in self.clients
        }

        self.gateways = {
            name: lab["gateway"]
            for lab in self.campus.labs.values()
            for name in lab["hosts"]
        }

        self.internet_enabled = internet_enabled

        LOG.parent.mkdir(exist_ok=True)

        self.count = 0
        self.stop_event.clear()

        self.directory = tempfile.TemporaryDirectory(
            prefix="campus-traffic-"
        )

        directory = Path(self.directory.name)

        try:

            (directory / "index.html").write_text(
                "<h1>Campus Web Server</h1>"
            )

            (directory / "sample.bin").write_bytes(
                bytes(256 * 1024)
            )

            self.server_process = server.popen(
                [
                    sys.executable,
                    "-m", "http.server",
                    str(self.port),
                    "--bind", self.server_ip,
                    "--directory", str(directory)
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )

            time.sleep(0.5)

            if self.server_process.poll() is not None:

                raise RuntimeError(
                    "Traffic HTTP server failed to start"
                )

            self.thread = threading.Thread(
                target=self.generate,
                daemon=True
            )

            self.thread.start()

        except Exception:

            self.stop()
            raise

        print("Traffic generator ON")
        print("Active clients:", len(self.clients))
        print("Traffic server:", self.server_ip)
        print("Logs:", LOG)

    def choose_activity(self, host):

        activities = [
            "ping",
            "http",
            "download"
        ]

        if host.name in self.gateways:
            activities.append("dns")

        activity = random.choice(activities)

        url = f"http://{self.server_ip}:{self.port}"

        if activity == "ping":

            targets = [
                ip for name, ip in self.addresses.items()
                if name != host.name and ip
            ]

            targets.append(self.server_ip)

            target = random.choice(targets)

            return activity, [
                "ping",
                "-c", "3",
                "-W", "2",
                target
            ]

        if activity == "dns":

            gateway = self.gateways[host.name]

            return activity, [
                "dig",
                "+time=2",
                "+tries=1",
                f"@{gateway}",
                "campus.test"
            ]

        if activity == "http":

            return activity, [
                "curl",
                "-fsS",
                "--max-time", "8",
                f"{url}/index.html",
                "-o", "/dev/null"
            ]

        return activity, [
            "curl",
            "-fsS",
            "--max-time", "10",
            "--limit-rate", "64k",
            f"{url}/sample.bin",
            "-o", "/dev/null"
        ]

    def generate(self):

        next_request = {
            host.name: time.monotonic() + random.uniform(0, 3)
            for host in self.clients
        }

        next_external = time.monotonic()

        try:

            with open(LOG, "a", buffering=1) as log:

                while not self.stop_event.is_set():

                    now = time.monotonic()

                    for host in self.clients:

                        job = self.jobs.get(host.name)

                        if job is not None:

                            process = job

                            if process.poll() is None:
                                continue

                            del self.jobs[host.name]

                            next_request[host.name] = (
                                now + random.uniform(4, 10)
                            )

                        if now < next_request[host.name]:
                            continue

                        if (
                            self.internet_enabled()
                            and now >= next_external
                            and random.random() < 0.25
                        ):

                            activity = "internet"

                            command = [
                                "curl",
                                "-fsS",
                                "--max-time", "10",
                                "https://example.com",
                                "-o", "/dev/null"
                            ]

                            next_external = now + 30

                        else:

                            activity, command = (
                                self.choose_activity(host)
                            )

                        try:

                            process = host.popen(
                                command,
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL
                            )

                            self.jobs[host.name] = process

                            self.count += 1

                            log.write(
                                f"{datetime.now().isoformat()} | "
                                f"{host.name} | "
                                f"{activity} | "
                                f"{' '.join(command)}\n"
                            )

                        except OSError as error:

                            log.write(
                                f"{host.name} | ERROR | {error}\n"
                            )

                            next_request[host.name] = now + 10

                    self.stop_event.wait(0.25)

        finally:

            self.stop_processes(
                list(self.jobs.values())
            )

            self.jobs.clear()

    def stop_processes(self, processes):

        for process in processes:

            if process.poll() is None:
                process.terminate()

        for process in processes:

            try:
                process.wait(timeout=2)

            except subprocess.TimeoutExpired:

                process.kill()
                process.wait()

    def stop(self):

        self.stop_event.set()

        if self.thread is not None:

            self.thread.join()

            self.thread = None

        if self.server_process is not None:

            self.stop_processes([
                self.server_process
            ])

            self.server_process = None

        if self.directory is not None:

            self.directory.cleanup()
            self.directory = None

    def status(self):

        print("Traffic:", "ON" if self.running() else "OFF")
        print("Clients:", len(self.clients) if self.running() else 0)
        print("Activities generated:", self.count)