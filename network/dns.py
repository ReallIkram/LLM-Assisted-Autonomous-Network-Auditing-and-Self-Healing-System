
import subprocess
import time

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

processes = {}


def stop_host(name):

    process = processes.pop(name, None)

    if process is None:
        return

    if process.poll() is None:

        process.terminate()

        try:
            process.wait(timeout=3)

        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def start_host(host):

    if host.name in processes:

        if processes[host.name].poll() is None:
            return

        stop_host(host.name)

    route = host.cmd("ip -4 route show default").split()

    if "via" not in route:
        return

    gateway = route[route.index("via") + 1]

    log_path = ROOT / "logs" / "dns.log"
    log_path.parent.mkdir(exist_ok=True)

    with open(log_path, "a") as log:

        process = host.popen(
            [
                "dnsmasq",
                "--no-daemon",
                "--conf-file=/dev/null",
                "--no-resolv",
                "--no-hosts",
                "--bind-interfaces",
                "--listen-address=127.0.0.53",
                "--server=1.1.1.1",
                "--server=8.8.8.8",
                f"--server=/campus.test/{gateway}"
            ],
            stdout=log,
            stderr=subprocess.STDOUT
        )

    time.sleep(0.2)

    if process.poll() is not None:

        print(f"DNS failed for {host.name}. Check logs/dns.log")
        return

    processes[host.name] = process


def sync(net):

    hosts = {
        host.name: host
        for host in net.hosts
        if host.name != "gw"
    }

    for name in list(processes):

        if name not in hosts:
            stop_host(name)

    for host in hosts.values():
        start_host(host)


def stop():

    for name in list(processes):
        stop_host(name)
