import { useState } from "react";

import { useDashboard } from "../context/DashboardContext";

import DeviceIcon, { deviceRole } from "./DeviceIcon";

import Details, {
  formatValue,
  Status
} from "./Details";


export default function NetworkInformation() {

  const {
    nodes,
    segments,
    inventory
  } = useDashboard();

  const [selected, setSelected] = useState(null);

  const [search, setSearch] = useState("");


  const devices = nodes.length

    ? nodes

    : (inventory?.devices || []).map(device => ({

        ...device,

        id: device.host,

        name: device.host,

        role: device.role || "host"

      }));


  const filteredDevices = devices.filter(device =>

    JSON.stringify(device)
      .toLowerCase()
      .includes(search.toLowerCase())

  );


  const selection = selected?.type === "device"

    ? devices.find(device => device.id === selected.id)

    : segments.find(segment => segment.vlan === selected?.id);


  return (

    <>

      <section className="panel mb-3">

        <div className="panel-heading">

          <strong>Logical Network Segments</strong>

          <span className="count-label">
            {segments.length} VLANs
          </span>

        </div>


        <div className="table-responsive">

          <table className="table table-sm table-hover mb-0 data-table">

            <thead>

              <tr>

                <th>VLAN</th>
                <th>Laboratory</th>
                <th>Block</th>
                <th>Department</th>
                <th>CIDR / Subnet</th>
                <th>Gateway</th>
                <th>Distribution</th>
                <th>Hosts</th>

              </tr>

            </thead>


            <tbody>

              {segments.map(segment => (

                <tr

                  key={segment.vlan}

                  className="cursor-pointer"

                  onClick={() => setSelected({
                    type: "segment",
                    id: segment.vlan
                  })}

                >

                  <td>

                    <span className="protocol-tag">
                      {segment.vlan}
                    </span>

                  </td>

                  <td>

                    {formatValue(

                      segment.label ||
                      segment.name ||
                      segment.lab

                    )}

                  </td>

                  <td>{formatValue(segment.block)}</td>

                  <td>{formatValue(segment.department)}</td>

                  <td>{segment.subnet}</td>

                  <td>{segment.gateway}</td>

                  <td>{formatValue(segment.parent)}</td>

                  <td>

                    {Array.isArray(segment.hosts)

                      ? segment.hosts.length

                      : formatValue(segment.hosts)}

                  </td>

                </tr>

              ))}

            </tbody>

          </table>

        </div>

      </section>


      <section className="panel">

        <div className="panel-heading">

          <strong>Device Inventory</strong>

          <span className="count-label">

            {filteredDevices.length} devices

          </span>

        </div>


        <div className="p-3 border-bottom">

          <input

            className="form-control form-control-sm"

            placeholder="Search devices, IP, MAC, VLAN or subnet..."

            value={search}

            onChange={event => setSearch(event.target.value)}

          />

        </div>


        <div className="table-responsive">

          <table className="table table-sm table-hover mb-0 data-table">

            <thead>

              <tr>

                <th>Device</th>
                <th>Role</th>
                <th>IP Address</th>
                <th>MAC Address</th>
                <th>VLAN</th>
                <th>Subnet</th>
                <th>Status</th>
                <th>Controller</th>

              </tr>

            </thead>


            <tbody>

              {filteredDevices.map(device => (

                <tr

                  key={device.id}

                  className="cursor-pointer"

                  onClick={() => setSelected({

                    type: "device",

                    id: device.id

                  })}

                >

                  <td>

                    <div className="d-flex align-items-center gap-2">

                      <DeviceIcon
                        role={deviceRole(device)}
                        size={26}
                      />

                      <strong>{device.name || device.id}</strong>

                    </div>

                  </td>

                  <td>{deviceRole(device)}</td>

                  <td>{formatValue(device.ip)}</td>

                  <td>{formatValue(device.mac)}</td>

                  <td>{formatValue(device.vlan)}</td>

                  <td>{formatValue(device.subnet)}</td>

                  <td>

                    <Status value={device.status} />

                  </td>

                  <td>

                    {device.controller_connected === true

                      ? "Connected"

                      : device.controller_connected === false

                        ? "Disconnected"

                        : "—"}

                  </td>

                </tr>

              ))}

            </tbody>

          </table>

        </div>

      </section>


      <div className="mt-3">

        <Details

          title="Network Inspector"

          data={selection}

          onClose={
            selected ? () => setSelected(null) : undefined
          }

        />

      </div>

    </>
  );
}