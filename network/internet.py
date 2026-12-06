
import atexit
import json
import os
import subprocess

from ipaddress import ip_network


ROOT_IF = "campus-wan0"
GW_IF = "campus-wan1"

BLOCKED = [
    "10.0.0.0/8",
    "172.16.0.0/12",
    "192.168.0.0/16",
    "169.254.0.0/16",
    "127.0.0.0/8",
    "100.64.0.0/10",
    "224.0.0.0/4"
]

cleanup_commands = []
enabled = False


def run(*args):

    return subprocess.check_output(
        list(map(str, args)),
        text=True
    ).strip()


def execute(command, undo=None):

    run(*command)

    if undo:
        cleanup_commands.append(undo)


def rule(prefix, table, chain, args):

    execute(
        prefix + [
            "iptables", "-w", "-t", table,
            "-I", chain, "1"
        ] + args,

        prefix + [
            "iptables", "-w", "-t", table,
            "-D", chain
        ] + args
    )


def allocate_transit(ns):

    used = []

    for prefix in ([], ns):

        routes = json.loads(
            run(
                *prefix,
                "ip", "-j", "-4",
                "route", "show", "table", "all"
            )
        )

        for route in routes:

            destination = route.get(
                "dst", "default"
            )

            if destination != "default":

                used.append(
                    ip_network(
                        destination,
                        strict=False
                    )
                )

    pools = [
        ip_network("172.16.0.0/12"),
        ip_network("192.168.0.0/16")
    ]

    for pool in pools:

        if any(
            pool.subnet_of(network)
            for network in used
        ):
            continue

        for candidate in pool.subnets(new_prefix=30):

            if not any(
                candidate.overlaps(network)
                for network in used
            ):
                return candidate

    raise RuntimeError(
        "No available transit subnet"
    )


def disable():

    global enabled

    if not enabled and not cleanup_commands:
        return

    while cleanup_commands:

        command = cleanup_commands.pop()

        subprocess.run(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )

    enabled = False

    print("Internet OFF")


def enable(net):

    global enabled

    if enabled:
        print("Internet already ON")
        return

    if os.geteuid() != 0:
        raise RuntimeError(
            "Root privileges required"
        )

    gw = net.get("gw")

    ns = [
        "nsenter",
        "-t", str(gw.pid),
        "-n"
    ]

    routes = json.loads(
        run(
            "ip", "-j", "-4",
            "route", "get", "1.1.1.1"
        )
    )

    wan = routes[0]["dev"]

    transit = allocate_transit(ns)

    root_ip, gw_ip = map(
        str, transit.hosts()
    )

    old_forward = run(
        "sysctl", "-n",
        "net.ipv4.ip_forward"
    )

    try:

        execute(
            [
                "ip", "link", "add", ROOT_IF,
                "type", "veth",
                "peer", "name", GW_IF
            ],
            [
                "ip", "link", "del", ROOT_IF
            ]
        )

        run(
            "ip", "link", "set",
            GW_IF, "netns", gw.pid
        )

        run(
            "ip", "addr", "add",
            f"{root_ip}/{transit.prefixlen}",
            "dev", ROOT_IF
        )

        run(
            "ip", "link", "set",
            ROOT_IF, "up"
        )

        run(
            *ns,
            "ip", "addr", "add",
            f"{gw_ip}/{transit.prefixlen}",
            "dev", GW_IF
        )

        run(
            *ns,
            "ip", "link", "set",
            GW_IF, "up"
        )

        execute(
            ns + [
                "ip", "route", "add",
                "default", "via", root_ip,
                "dev", GW_IF
            ],

            ns + [
                "ip", "route", "del",
                "default", "via", root_ip,
                "dev", GW_IF
            ]
        )

        execute(
            [
                "sysctl",
                "-w", "net.ipv4.ip_forward=1"
            ],
            [
                "sysctl", "-w",
                f"net.ipv4.ip_forward={old_forward}"
            ]
        )

        rule([], "filter", "INPUT", [
            "-i", ROOT_IF,
            "-j", "DROP"
        ])

        rule([], "filter", "FORWARD", [
            "-i", ROOT_IF,
            "-j", "DROP"
        ])

        rule([], "filter", "FORWARD", [
            "-o", ROOT_IF,
            "-j", "DROP"
        ])

        rule([], "filter", "FORWARD", [
            "-i", ROOT_IF,
            "-o", wan,
            "-s", gw_ip + "/32",
            "-j", "ACCEPT"
        ])

        rule([], "filter", "FORWARD", [
            "-i", wan,
            "-o", ROOT_IF,
            "-d", gw_ip + "/32",
            "-m", "conntrack",
            "--ctstate", "ESTABLISHED,RELATED",
            "-j", "ACCEPT"
        ])

        for subnet in BLOCKED:

            rule([], "filter", "FORWARD", [
                "-i", ROOT_IF,
                "-d", subnet,
                "-j", "DROP"
            ])

        # Ubuntu-side NAT

        rule([], "nat", "POSTROUTING", [
            "-s", gw_ip + "/32",
            "-o", wan,
            "-j", "MASQUERADE"
        ])

        # Campus-side NAT

        rule(ns, "nat", "POSTROUTING", [
            "-o", GW_IF,
            "-j", "MASQUERADE"
        ])

        enabled = True

        print("\nInternet ON")
        print("Uplink:", wan)
        print("Transit subnet:", transit)
        print("Campus WAN:", gw_ip)
        print("Upstream gateway:", root_ip)
        print("NAT: Enabled")

    except Exception:

        disable()
        raise


atexit.register(disable)
