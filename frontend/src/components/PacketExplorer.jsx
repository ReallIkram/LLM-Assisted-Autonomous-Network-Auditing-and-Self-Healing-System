import { useState } from "react";

import useApi from "../hooks/useApi";

import { useDashboard } from "../context/DashboardContext";

import Details, { formatValue } from "./Details";


const defaultColumns = [

  ["id", "No."],
  ["timestamp", "Time"],

  ["source_ip", "Source IP"],
  ["destination_ip", "Destination IP"],

  ["source_hostname", "Source Host"],
  ["destination_hostname", "Destination Host"],

  ["protocol", "Protocol"],

  ["source_port", "Src Port"],
  ["destination_port", "Dst Port"],

  ["source_vlan", "Src VLAN"],
  ["destination_vlan", "Dst VLAN"],

  ["packet_length", "Length"],

  ["traffic_direction", "Direction"],
  ["traffic_category", "Category"],

  ["dns_query", "DNS Query"],
  ["tls_server_name", "TLS Server"]

];

const additionalColumns = [

  "source_mac",
  "destination_mac",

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

  "ttl",
  "ip_length",

  "tcp_flags",
  "tcp_payload_length",

  "icmp_type",
  "icmp_code",
  "icmp_id",

  "observed_eth_src",
  "observed_eth_dst",

  "capture_interface"

];

const initialFilters = {

  protocol: "",
  vlan: "",
  ip: "",
  hostname: "",
  direction: "",
  category: "",
  dns_query: "",
  limit: "200"

};


export default function PacketExplorer({ active = true }) {

  const { segments, summary } = useDashboard();

  const [live, setLive] = useState(true);

  const [filters, setFilters] = useState(initialFilters);

  const [search, setSearch] = useState("");

  const [selected, setSelected] = useState(null);

  const [allColumns, setAllColumns] = useState(false);


  const params = new URLSearchParams();

  Object.entries(filters).forEach(([key, value]) => {

    if (value !== "") {
      params.set(key, value);
    }

  });


  const { data, error, loading } = useApi(

    `/api/packets?${params.toString()}`,

    1500,

    active && live

  );


  const records = data?.packets || [];

  const packets = records.filter(packet =>

    JSON.stringify(packet)
      .toLowerCase()
      .includes(search.toLowerCase())

  );


  const extraKeys = [

    ...new Set([

      ...additionalColumns,

      ...records.flatMap(packet => Object.keys(packet))

    ])

  ].filter(key =>
    !defaultColumns.some(([column]) => column === key)
  );


  const columns = allColumns

    ? [
        ...defaultColumns,
        ...extraKeys.map(key => [
          key,
          key.replaceAll("_", " ")
        ])
      ]

    : defaultColumns;


  function update(key, value) {

    setFilters(previous => ({
      ...previous,
      [key]: value
    }));

  }


  function selectFilter(key, label, options) {

    return (

      <div className="col-6 col-lg-3">

        <label className="filter-label">{label}</label>

        <select

          className="form-select form-select-sm"

          value={filters[key]}

          onChange={event =>
            update(key, event.target.value)
          }

        >

          <option value="">All</option>

          {options.map(option => (

            <option key={option} value={option}>

              {option}

            </option>

          ))}

        </select>

      </div>
    );
  }


  function inputFilter(key, label) {

    return (

      <div className="col-6 col-lg-3">

        <label className="filter-label">
          {label}
        </label>

        <input

          className="form-control form-control-sm"

          placeholder={label}

          value={filters[key]}

          onChange={event =>
            update(key, event.target.value)
          }

        />

      </div>
    );
  }


  function cell(packet, key) {

    if (key === "timestamp") {

      return new Date(
        packet.timestamp * 1000
      ).toLocaleTimeString(undefined, {

        hour12: false,

        fractionalSecondDigits: 3

      });
    }

    if (key === "protocol") {

      return (

        <span className="protocol-tag">

          {packet.protocol || "—"}

        </span>

      );
    }

    return formatValue(packet[key]);
  }


  return (

    <>

      <section className="panel">

        <div className="panel-heading flex-wrap gap-2">

          <div>

            <strong>Packet Capture</strong>

            <div className="small text-secondary">

              Inspect observed network traffic

            </div>

          </div>


          <div className="d-flex flex-wrap gap-2">

            <button

              className="btn btn-sm btn-outline-secondary"

              onClick={() => setLive(previous => !previous)}

            >

              <i className={`bi ${
                live ? "bi-pause-fill" : "bi-play-fill"
              } me-1`} />

              {live ? "Pause" : "Resume"}

            </button>


            <button

              className="btn btn-sm btn-outline-secondary"

              onClick={() =>
                setAllColumns(previous => !previous)
              }

            >

              <i className="bi bi-layout-three-columns me-1" />

              {allColumns ? "Basic columns" : "All columns"}

            </button>


            <a

              href="/api/export/csv?limit=50000"

              className="btn btn-sm btn-accent"

              download

            >

              <i className="bi bi-download me-1" />

              Export CSV

            </a>

          </div>

        </div>


        <div className="p-3 border-bottom">

          <fieldset disabled={!live}>

            <div className="row g-2">

              {selectFilter(

                "protocol",

                "Protocol",

                [...new Set([

                  "TCP", "UDP", "ICMP",

                  ...Object.keys(summary?.protocol || {})

                ])]

              )}

              {selectFilter(

                "vlan",

                "VLAN",

                [...new Set(

                  segments
                    .map(segment => segment.vlan)
                    .filter(vlan => vlan != null)

                )]

              )}

              {selectFilter(

                "direction",

                "Direction",

                ["Internal", "Inbound", "Outbound"]

              )}

              {selectFilter(

                "category",

                "Traffic Category",

                ["Intra-VLAN", "Inter-VLAN", "Internet"]

              )}

              {inputFilter("ip", "IP Address")}

              {inputFilter("hostname", "Hostname")}

              {inputFilter("dns_query", "DNS Query")}


              <div className="col-6 col-lg-3">

                <label className="filter-label">Record limit</label>

                <select

                  className="form-select form-select-sm"

                  value={filters.limit}

                  onChange={event =>
                    update("limit", event.target.value)
                  }

                >

                  {[100, 200, 500, 1000].map(limit => (

                    <option key={limit} value={limit}>

                      {limit}

                    </option>

                  ))}

                </select>

              </div>

            </div>

          </fieldset>


          <div className="d-flex gap-2 mt-3">

            <div className="input-group input-group-sm">

              <span className="input-group-text">

                <i className="bi bi-search" />

              </span>

              <input

                className="form-control"

                placeholder="Search any loaded packet attribute..."

                value={search}

                onChange={event =>
                  setSearch(event.target.value)
                }

              />

            </div>


            <button

              className="btn btn-sm btn-outline-secondary"

              disabled={!live}

              onClick={() => {

                setFilters(initialFilters);
                setSearch("");
                setSelected(null);

              }}

            >

              Reset

            </button>

          </div>

        </div>


        {error && (

          <div className="alert alert-warning m-3 py-2">

            Packet API: {error}

          </div>

        )}


        <div className="packet-toolbar">

          <span className={live ? "status-up" : "status-unknown"}>

            <span className="status-dot" />

            {live ? "Live refresh" : "Paused"}

          </span>

          <span className="text-secondary">

            {packets.length.toLocaleString()} displayed records

          </span>

          <span className="text-secondary ms-auto">

            Packet-level data

          </span>

        </div>


        <div className="packet-table">

          <table className="table table-sm table-hover mb-0 data-table">

            <thead>

              <tr>

                {columns.map(([key, label]) => (

                  <th key={key}>{label}</th>

                ))}

              </tr>

            </thead>


            <tbody>

              {packets.map(packet => (

                <tr

                  key={packet.id}

                  className={

                    selected?.id === packet.id
                      ? "selected-row cursor-pointer"
                      : "cursor-pointer"

                  }

                  onClick={() => setSelected(packet)}

                >

                  {columns.map(([key]) => (

                    <td key={key}>

                      {key === "id" ? (

                        <button

                          className="btn btn-link btn-sm p-0"

                          onClick={() => setSelected(packet)}

                        >

                          {packet.id}

                        </button>

                      ) : cell(packet, key)}

                    </td>

                  ))}

                </tr>

              ))}


              {!packets.length && (

                <tr>

                  <td
                    colSpan={columns.length}
                    className="text-center p-4 text-secondary"
                  >

                    {loading
                      ? "Loading packet data..."
                      : "No matching packet records"}

                  </td>

                </tr>

              )}

            </tbody>

          </table>

        </div>


        <div className="panel-footer">

          Export includes up to 50,000 of the latest stored
          records, independently of display filters.

        </div>

      </section>


      <div className="mt-3">

        <Details

          title={
            selected
              ? `Packet #${selected.id} — Full Inspection`
              : "Packet Inspector"
          }

          data={selected}

          onClose={
            selected ? () => setSelected(null) : undefined
          }

        />

      </div>

    </>
  );
}