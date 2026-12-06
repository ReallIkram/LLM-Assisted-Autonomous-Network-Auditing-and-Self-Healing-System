import csv
import io
import json
import sqlite3

from pathlib import Path
from typing import Optional
from collections import deque
from contextlib import contextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import Response


ROOT = Path(__file__).resolve().parents[1]

DATABASE = ROOT / "data/telemetry.db"
INVENTORY = ROOT / "data/inventory.json"
TOPOLOGY = ROOT / "data/topology.json"
ANOMALIES = ROOT / "data/raw/anomalies.jsonl"


app = FastAPI(
    title="SDN Campus API",
    description="Live Campus Network Monitoring API",
    version="1.0.0"
)


# DATABASE CONNECTION

@contextmanager
def database():

    if not DATABASE.exists():
        raise HTTPException(
            503, "Start telemetry first"
        )

    db = None

    try:

        db = sqlite3.connect(
            DATABASE.as_uri() + "?mode=ro",
            uri=True,
            timeout=5
        )

        db.row_factory = sqlite3.Row

        yield db

    except sqlite3.Error as error:

        raise HTTPException(
            503, f"Database unavailable: {error}"
        )

    finally:

        if db is not None:
            db.close()


# READ JSON FILE

def read_json(path):

    if not path.exists():

        raise HTTPException(
            503, f"{path.name} is not available"
        )

    try:

        return json.loads(path.read_text())

    except (OSError, ValueError):

        raise HTTPException(
            503, f"{path.name} cannot be read"
        )


# PACKET RECORD

def read_record(row):

    record = json.loads(row["data"])

    record["id"] = row["id"]

    record.setdefault(
        "source_hostname",
        record.get("source_host")
    )

    record.setdefault(
        "destination_hostname",
        record.get("destination_host")
        or record.get("tls_server_name")
    )

    record.setdefault("dns_query", None)
    record.setdefault("tls_server_name", None)

    return record


# PACKET FILTERING

def read_packets(
    limit,
    protocol=None,
    ip=None,
    vlan=None,
    direction=None,
    after_id=None,
    category=None,
    hostname=None,
    dns_query=None
):

    sql = "SELECT id, data FROM packets WHERE 1=1"

    params = []

    if protocol:

        sql += """
            AND UPPER(
                json_extract(data, '$.protocol')
            ) = ?
        """

        params.append(protocol.upper())

    if ip:

        sql += """
            AND (
                json_extract(data, '$.source_ip') = ?
                OR
                json_extract(data, '$.destination_ip') = ?
            )
        """

        params.extend([ip, ip])

    if vlan is not None:

        sql += """
            AND (
                json_extract(data, '$.source_vlan') = ?
                OR
                json_extract(data, '$.destination_vlan') = ?
            )
        """

        params.extend([vlan, vlan])

    if direction:

        sql += """
            AND LOWER(
                json_extract(data, '$.traffic_direction')
            ) = ?
        """

        params.append(direction.lower())

    if category:

        sql += """
            AND LOWER(
                json_extract(data, '$.traffic_category')
            ) = ?
        """

        params.append(category.lower())

    if hostname:

        sql += """
            AND (
                LOWER(COALESCE(
                    json_extract(data, '$.source_hostname'),
                    json_extract(data, '$.source_host'),
                    ''
                )) LIKE ?

                OR

                LOWER(COALESCE(
                    json_extract(data, '$.destination_hostname'),
                    json_extract(data, '$.destination_host'),
                    json_extract(data, '$.tls_server_name'),
                    ''
                )) LIKE ?
            )
        """

        value = f"%{hostname.lower()}%"

        params.extend([value, value])

    if dns_query:

        sql += """
            AND LOWER(
                json_extract(data, '$.dns_query')
            ) LIKE ?
        """

        params.append(f"%{dns_query.lower()}%")

    if after_id is not None:

        sql += " AND id > ?"

        params.append(after_id)

    order = (
        "ASC" if after_id is not None
        else "DESC"
    )

    sql += f" ORDER BY id {order} LIMIT ?"

    params.append(limit)

    with database() as db:

        return [
            read_record(row)
            for row in db.execute(sql, params)
        ]


# HOME

@app.get("/")
def home():

    return {
        "service": "SDN Campus API",
        "status": "Running",
        "docs": "/docs"
    }


# LIVE TOPOLOGY

@app.get("/api/topology")
def topology():

    return read_json(TOPOLOGY)


# NETWORK INVENTORY

@app.get("/api/inventory")
def inventory():

    return read_json(INVENTORY)


# CAPTURED PACKETS

@app.get("/api/packets")
def packets(

    limit: int = Query(100, ge=1, le=1000),

    protocol: Optional[str] = None,

    ip: Optional[str] = None,

    vlan: Optional[int] = None,

    direction: Optional[str] = None,

    category: Optional[str] = None,

    hostname: Optional[str] = None,

    dns_query: Optional[str] = None,

    after_id: Optional[int] = Query(None, ge=0)

):

    records = read_packets(
        limit=limit,
        protocol=protocol,
        ip=ip,
        vlan=vlan,
        direction=direction,
        category=category,
        hostname=hostname,
        dns_query=dns_query,
        after_id=after_id
    )

    return {
        "count": len(records),
        "packets": records
    }


# INDIVIDUAL PACKET DETAILS

@app.get("/api/packets/{packet_id}")
def packet_details(packet_id: int):

    with database() as db:

        row = db.execute(
            """
            SELECT id, data
            FROM packets
            WHERE id = ?
            """,
            (packet_id,)
        ).fetchone()

    if row is None:

        raise HTTPException(
            404, "Packet not found"
        )

    return read_record(row)


# NETWORK TRAFFIC SUMMARY

@app.get("/api/summary")
def summary():

    with database() as db:

        result = dict(db.execute("""
            SELECT
                COUNT(*) AS total_packets,

                COALESCE(
                    SUM(
                        json_extract(
                            data, '$.packet_length'
                        )
                    ), 0
                ) AS total_bytes

            FROM packets
        """).fetchone())

        for field in (
            "protocol",
            "traffic_direction",
            "traffic_category"
        ):

            rows = db.execute(f"""
                SELECT

                    json_extract(
                        data, '$.{field}'
                    ) AS name,

                    COUNT(*) AS count

                FROM packets

                GROUP BY name
            """)

            result[field] = {
                row["name"] or "Unknown": row["count"]
                for row in rows
            }

    return result


# ANOMALY EVENTS

@app.get("/api/anomalies")
def anomaly_events(

    limit: int = Query(200, ge=1, le=1000)

):

    if not ANOMALIES.exists():

        return {
            "events": []
        }

    events = []

    try:

        with open(ANOMALIES) as file:

            for line in deque(file, maxlen=limit):

                try:

                    events.append(json.loads(line))

                except ValueError:
                    continue

    except OSError:

        raise HTTPException(
            503, "Anomaly events unavailable"
        )

    return {
        "events": list(reversed(events))
    }


# EXPORT CAPTURED DATA FOR ML ANALYSIS

@app.get("/api/export/csv")
def export_csv(

    limit: int = Query(10000, ge=1, le=50000)

):

    records = read_packets(limit)

    columns = [
        "id",
        "timestamp",

        "source_ip",
        "destination_ip",

        "source_hostname",
        "destination_hostname",

        "source_mac",
        "destination_mac",

        "source_port",
        "destination_port",

        "source_vlan",
        "destination_vlan",

        "source_subnet",
        "destination_subnet",

        "source_block",
        "destination_block",

        "source_lab",
        "destination_lab",

        "source_department",
        "destination_department",

        "source_switch",
        "destination_switch",

        "source_host",
        "destination_host",

        "protocol",
        "packet_length",
        "ip_length",
        "ttl",

        "tcp_flags",
        "tcp_payload_length",

        "dns_query",
        "tls_server_name",

        "icmp_type",
        "icmp_code",
        "icmp_id",

        "observed_eth_src",
        "observed_eth_dst",

        "capture_interface",

        "traffic_category",
        "traffic_direction"
    ]

    # Include any additional captured features automatically.

    columns = list(dict.fromkeys(
        columns + [
            key
            for record in records
            for key in record
        ]
    ))

    buffer = io.StringIO()

    writer = csv.DictWriter(
        buffer,
        fieldnames=columns
    )

    writer.writeheader()

    writer.writerows(
        reversed(records)
    )

    return Response(
        content=buffer.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition":
                "attachment; filename=packets.csv"
        }
    )


# START API

if __name__ == "__main__":

    import uvicorn

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8000
    )