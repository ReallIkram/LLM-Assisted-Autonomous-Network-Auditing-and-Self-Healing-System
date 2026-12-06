import json
import sqlite3
import fcntl

from pathlib import Path
from ipaddress import ip_address, ip_network
from functools import lru_cache

from scapy.all import (
    sniff, IP, TCP, UDP, ICMP,
    Ether, DNS, get_if_list
)

from scapy.layers.tls.record import TLS
from scapy.layers.tls.extensions import TLS_Ext_ServerName
from scapy.error import Scapy_Exception


ROOT = Path(__file__).resolve().parents[1]

INVENTORY = ROOT / "data/inventory.json"
DATABASE = ROOT / "data/telemetry.db"
LOCK = ROOT / "data/collector.lock"

PROTOCOLS = {
    1: "ICMP",
    6: "TCP",
    17: "UDP"
}

CONTEXT_FIELDS = (
    "host", "mac", "vlan", "subnet",
    "block", "lab", "department", "switch"
)

devices = {}
segments = []
interfaces = []


# LOAD NETWORK INVENTORY

def load_inventory():

    global devices, segments, interfaces

    inventory = json.loads(INVENTORY.read_text())

    devices = {
        device["ip"]: device
        for device in inventory["devices"]
    }

    segments = [
        (ip_network(segment["subnet"]), segment)
        for segment in inventory["segments"]
    ]

    interfaces = list(dict.fromkeys(
        device["interface"]
        for device in devices.values()
    ))

    endpoint.cache_clear()


# NETWORK CONTEXT

@lru_cache(maxsize=4096)
def endpoint(ip):

    if ip in devices:
        return devices[ip]

    address = ip_address(ip)

    for network, segment in segments:

        if address in network:

            result = dict(segment)

            if ip == segment.get("gateway"):

                result["host"] = "gw"
                result["switch"] = "core"

            return result

    return {}


# TRAFFIC CLASSIFICATION

def classify(source, destination):

    if source and destination:

        category = (
            "Intra-VLAN"
            if source["vlan"] == destination["vlan"]
            else "Inter-VLAN"
        )

        return category, "Internal"

    if source:
        return "Internet", "Outbound"

    if destination:
        return "Internet", "Inbound"

    return "Unknown", "Unknown"


# DNS QUERY

def extract_dns(transport):

    if not isinstance(transport, (TCP, UDP)):
        return None

    if DNS not in transport:
        return None

    question = transport[DNS].qd

    if not question:
        return None

    if isinstance(question, list):
        question = question[0]

    name = getattr(question, "qname", None)

    if isinstance(name, bytes):
        return name.decode(
            "utf-8", errors="replace"
        ).rstrip(".")

    return None


# TLS SERVER NAME

def extract_tls(tcp):

    if tcp is None:
        return None

    payload = bytes(tcp.payload)

    if len(payload) < 6:
        return None

    if payload[0] != 22 or payload[1] != 3 or payload[5] != 1:
        return None

    length = int.from_bytes(payload[3:5], "big")

    if len(payload) < 5 + length:
        return None

    try:

        tls = TLS(payload[:5 + length])

        extension = tls.getlayer(TLS_Ext_ServerName)

        if extension and extension.servernames:

            return extension.servernames[0].servername.decode(
                "utf-8", errors="replace"
            )

    except (
        ValueError,
        TypeError,
        AttributeError,
        IndexError,
        Scapy_Exception
    ):
        pass

    return None


# PACKET FEATURE EXTRACTION

def packet_record(packet):

    if IP not in packet:
        return None

    ip = packet[IP]

    source_ip = ip.src
    destination_ip = ip.dst

    interface = packet.sniffed_on

    # Select a single observation per packet.

    owner = (
        devices.get(source_ip)
        or devices.get(destination_ip)
    )

    if not owner or interface != owner["interface"]:
        return None

    source = endpoint(source_ip)
    destination = endpoint(destination_ip)

    category, direction = classify(source, destination)

    transport = ip.payload

    tcp = transport if isinstance(transport, TCP) else None
    udp = transport if isinstance(transport, UDP) else None
    icmp = transport if isinstance(transport, ICMP) else None

    ethernet = packet.getlayer(Ether)

    has_ports = tcp is not None or udp is not None

    ip_length = int(ip.len or len(ip))

    tcp_payload_length = 0

    if tcp is not None:

        tcp_payload_length = max(
            0,
            ip_length
            - int(ip.ihl or 5) * 4
            - int(tcp.dataofs or 5) * 4
        )

    dns_query = extract_dns(transport)
    tls_server_name = extract_tls(tcp)

    record = {
        "timestamp": float(packet.time),

        "source_ip": source_ip,
        "destination_ip": destination_ip,

        "source_hostname": source.get("host"),

        "destination_hostname": (
            destination.get("host") or tls_server_name
        ),

        "source_port": int(transport.sport) if has_ports else 0,
        "destination_port": int(transport.dport) if has_ports else 0,

        "protocol": PROTOCOLS.get(ip.proto, str(ip.proto)),

        "packet_length": int(
            getattr(packet, "wirelen", None) or len(packet)
        ),

        "ip_length": ip_length,
        "ttl": int(ip.ttl),

        "tcp_flags": (
            f"0x{int(tcp.flags):03x}"
            if tcp is not None else None
        ),

        "tcp_payload_length": tcp_payload_length,

        "dns_query": dns_query,
        "tls_server_name": tls_server_name,

        "icmp_type": (
            str(icmp.type) if icmp is not None else None
        ),

        "icmp_code": (
            str(icmp.code) if icmp is not None else None
        ),

        "icmp_id": (
            f"0x{int(icmp.id):04x}"
            if icmp is not None and icmp.type in (0, 8)
            else None
        ),

        "observed_eth_src": (
            ethernet.src if ethernet is not None else None
        ),

        "observed_eth_dst": (
            ethernet.dst if ethernet is not None else None
        ),

        "capture_interface": interface,

        "traffic_category": category,
        "traffic_direction": direction
    }

    for side, info in (
        ("source", source),
        ("destination", destination)
    ):

        record.update({
            f"{side}_{field}": info.get(field)
            for field in CONTEXT_FIELDS
        })

    return record


# DATABASE

def create_database():

    db = sqlite3.connect(DATABASE, timeout=5)

    db.execute("PRAGMA journal_mode=WAL")

    db.execute("""
        CREATE TABLE IF NOT EXISTS packets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp REAL NOT NULL,
            data TEXT NOT NULL
        )
    """)

    db.commit()

    return db


# LIVE PACKET COLLECTION

def main():

    load_inventory()

    if not interfaces:
        raise RuntimeError("No capture interfaces found")

    missing = set(interfaces) - set(get_if_list())

    if missing:

        raise RuntimeError(
            f"Missing interfaces: {sorted(missing)}. "
            "Start Mininet and export inventory."
        )

    db = create_database()

    count = 0

    def handle_packet(packet):

        nonlocal count

        record = packet_record(packet)

        if record is None:
            return

        with db:

            db.execute(
                """
                INSERT INTO packets(timestamp, data)
                VALUES (?, ?)
                """,
                (
                    record["timestamp"],
                    json.dumps(record)
                )
            )

        count += 1

        print(
            f"[{count}] "
            f'{record["source_ip"]}:{record["source_port"]} -> '
            f'{record["destination_ip"]}:{record["destination_port"]} | '
            f'{record["protocol"]} | '
            f'{record["traffic_category"]} | '
            f'{record["traffic_direction"]} | '
            f'{record["packet_length"]} bytes',
            flush=True
        )

    print("\nSDN Campus - Scapy Collector")
    print("Interfaces:", len(interfaces))
    print("Devices:", len(devices))
    print("Segments:", len(segments))
    print("Database:", DATABASE)
    print("Collecting packets...\n")

    try:

        sniff(
            iface=interfaces,
            filter="ip",
            prn=handle_packet,
            store=False
        )

    except KeyboardInterrupt:
        pass

    finally:

        db.close()

        print("\nCollector stopped")
        print("Packets collected:", count)


# START COLLECTOR

if __name__ == "__main__":

    try:

        with open(LOCK, "a") as lock:

            try:

                fcntl.flock(
                    lock,
                    fcntl.LOCK_EX | fcntl.LOCK_NB
                )

            except BlockingIOError:

                raise RuntimeError("Collector already running")

            main()

    except PermissionError:

        raise SystemExit(
            "Permission denied. Check file permissions and "
            "network capture privileges."
        )

    except (RuntimeError, OSError, sqlite3.Error) as error:

        raise SystemExit(f"Collector error: {error}")