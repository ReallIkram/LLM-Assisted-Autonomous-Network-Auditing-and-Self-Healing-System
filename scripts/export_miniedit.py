import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CONFIG = ROOT / "network/configs/campus.json"
SAMPLE = Path.home() / "mininet/examples/sample.mn"
OUTPUT = ROOT / "campus.mn"

config = json.loads(CONFIG.read_text())
sample = json.loads(SAMPLE.read_text())

topology = {
    "version": "2",
    "application": sample["application"],
    "controllers": [],
    "switches": [],
    "hosts": [],
    "links": []
}

topology["application"]["openFlowVersions"] = {
    "ovsOf10": "0",
    "ovsOf11": "0",
    "ovsOf12": "0",
    "ovsOf13": "1"
}

switch_id = 0
host_id = 0


def add_controller(name, x, y):
    topology["controllers"].append({
        "x": str(x),
        "y": str(y),
        "opts": {
            "hostname": name,
            "controllerType": "remote",
            "controllerProtocol": "tcp",
            "remoteIP": config["controller"]["ip"],
            "remotePort": config["controller"]["port"]
        }
    })


def add_switch(name, x, y):
    global switch_id

    switch_id += 1

    topology["switches"].append({
        "number": str(switch_id),
        "x": str(x),
        "y": str(y),
        "opts": {
            "hostname": name,
            "nodeNum": switch_id,
            "switchType": "ovs",
            "controllers": ["c0"],
            "dpid": f"{switch_id:016x}"
        }
    })


def add_host(name, x, y, ip=None):
    global host_id

    host_id += 1

    opts = {
        "hostname": name,
        "nodeNum": host_id,
        "sched": "host"
    }

    if ip:
        opts["ip"] = ip

    topology["hosts"].append({
        "number": str(host_id),
        "x": str(x),
        "y": str(y),
        "opts": opts
    })


def add_link(src, dest, bandwidth):
    topology["links"].append({
        "src": src,
        "dest": dest,
        "opts": {
            "bw": bandwidth,
            "delay": config["links"]["delay"]
        }
    })


# Calculate layout
lab_spacing = 150

total_labs = sum(
    len(block["labs"])
    for block in config["blocks"]
)

center = 100 + (total_labs - 1) * lab_spacing / 2


# Controller
add_controller("c0", center, 70)

# Core switch
add_switch("core", center, 200)

# Central server
server = config["server"]

add_host(
    server["name"],
    center - 250,
    200,
    server["ip"]
)

add_link(
    server["name"],
    "core",
    config["links"]["server_to_core"]
)

# Gateway
add_host("gw", center + 250, 200)
add_link("core", "gw", 1000)


# Distribution and access layers
current_x = 100

for block in config["blocks"]:

    labs = block["labs"]
    distribution = block["distribution"]

    distribution_x = (
        current_x +
        (len(labs) - 1) * lab_spacing / 2
    )

    add_switch(distribution, distribution_x, 350)

    add_link(
        "core",
        distribution,
        config["links"]["core_to_distribution"]
    )

    for lab, hosts in labs.items():

        add_switch(lab, current_x, 500)

        add_link(
            distribution,
            lab,
            config["links"]["distribution_to_access"]
        )

        for index, host in enumerate(hosts):

            host_x = current_x + (
                index - (len(hosts) - 1) / 2
            ) * 65

            add_host(host, host_x, 650)

            add_link(
                lab,
                host,
                config["links"]["access_to_pc"]
            )

        current_x += lab_spacing


# Save MiniEdit topology
OUTPUT.write_text(
    json.dumps(topology, indent=4)
)

print("MiniEdit topology generated successfully!")
print("File:", OUTPUT)
print("Controllers:", len(topology["controllers"]))
print("Switches:", len(topology["switches"]))
print("Hosts:", len(topology["hosts"]))
print("Data links:", len(topology["links"]))
