import { useState } from "react";

import { useDashboard } from "./context/DashboardContext";

import Topology from "./components/Topology";
import PacketExplorer from "./components/PacketExplorer";
import NetworkInformation from "./components/NetworkInformation";
import Statistics from "./components/Statistics";
import Anomalies from "./components/Anomalies";

import { formatBytes } from "./components/Details";


const navigation = [

  {
    id: "topology",
    label: "Network Map",
    icon: "bi-diagram-3",
    description: "Live network topology and device connectivity"
  },

  {
    id: "packets",
    label: "Packet Explorer",
    icon: "bi-list-ul",
    description: "Inspect captured traffic and network attributes"
  },

  {
    id: "devices",
    label: "VLANs & Devices",
    icon: "bi-hdd-network",
    description: "Logical segments, addressing and device inventory"
  },

  {
    id: "statistics",
    label: "Traffic Statistics",
    icon: "bi-graph-up",
    description: "Traffic distribution and network performance"
  },

  {
    id: "anomalies",
    label: "Anomalies",
    icon: "bi-exclamation-triangle",
    description: "Recorded network anomaly events"
  }

];


function Service({ name, active }) {

  return (

    <div className="service-item">

      <span>{name}</span>

      <span className={

        active === true

          ? "status-up"

          : "status-unknown"

      }>

        <span className="status-dot" />

        {active === true

          ? "Running"

          : active === false

            ? "Stopped"

            : "Unknown"}

      </span>

    </div>
  );
}


export default function App() {

  const [page, setPage] = useState("topology");

  const {

    theme,
    toggleTheme,

    topology,

    nodes,
    links,
    segments,

    summary,
    online,

    services,
    errors

  } = useDashboard();


  const current = navigation.find(item => item.id === page);


  const switches = nodes.filter(node =>

    ["core", "distribution", "access", "switch"].includes(node.role)

  ).length;


  const hosts = nodes.filter(node =>

    node.role === "host"

  ).length;


  const downLinks = links.filter(link =>
    link.status === "down"
  ).length;


  const counters = [

    {
      label: "Switches",
      value: topology ? switches : "—",
      icon: "bi-hdd-network"
    },

    {
      label: "Client Hosts",
      value: topology ? hosts : "—",
      icon: "bi-pc-display"
    },

    {
      label: "Network Links",
      value: topology ? links.length : "—",
      icon: "bi-bezier2"
    },

    {
      label: "VLANs",
      value: topology ? segments.length : "—",
      icon: "bi-layers"
    },

    {
      label: "Captured Packets",
      value: summary?.total_packets?.toLocaleString() ?? "—",
      icon: "bi-activity"
    },

    {
      label: "Captured Data",
      value: formatBytes(summary?.total_bytes),
      icon: "bi-database"
    }

  ];


  return (

    <div className="dashboard-layout">


      {/* SIDEBAR */}

      <aside className="sidebar">

        <div className="brand">

          <div className="brand-icon">

            <i className="bi bi-diagram-3" />

          </div>

          <div>

            <strong>SDN Campus</strong>

            <small>Network Operations</small>

          </div>

        </div>


        <div className="sidebar-content">

          <div className="nav-caption">
            MONITORING
          </div>


          <nav className="sidebar-nav">

            {navigation.map(item => (

              <button

                key={item.id}

                className={`sidebar-link ${
                  page === item.id ? "active" : ""
                }`}

                onClick={() => setPage(item.id)}

              >

                <i className={`bi ${item.icon}`} />

                <span>{item.label}</span>

              </button>

            ))}

          </nav>


          <div className="sidebar-services">

            <div className="nav-caption">
              SYSTEM SERVICES
            </div>

            <Service name="Internet" active={services.internet} />

            <Service name="Telemetry" active={services.telemetry} />

            <Service name="Traffic" active={services.traffic} />

          </div>

        </div>


        <div className="sidebar-footer">

          <span className="small text-secondary">

            Campus Network Monitor

          </span>

        </div>

      </aside>


      {/* MAIN WORKSPACE */}

      <main className="workspace">


        <header className="topbar">

          <div className="d-flex align-items-center gap-2 small">

            <span className="text-secondary">
              Workspace
            </span>

            <i className="bi bi-chevron-right text-secondary" />

            <strong>{current.label}</strong>

          </div>


          <div className="d-flex align-items-center gap-3">

            <span className={online ? "status-up" : "status-unknown"}>

              <span className="status-dot" />

              {online ? "Network Online" : "Offline / Stale"}

            </span>


            <button

              className="btn btn-sm btn-outline-secondary"

              onClick={toggleTheme}

              title={`Switch to ${
                theme === "light" ? "dark" : "light"
              } mode`}

            >

              <i className={`bi ${
                theme === "light" ? "bi-moon-stars" : "bi-sun"
              } me-1`} />

              {theme === "light" ? "Dark" : "Light"}

            </button>

          </div>

        </header>


        <div className="workspace-content">


          <div className="d-flex flex-wrap justify-content-between align-items-center mb-3">

            <div>

              <h4 className="mb-1 fw-semibold">
                {current.label}
              </h4>

              <span className="text-secondary small">

                {current.description}

              </span>

            </div>


            {topology?.timestamp && (

              <small className="text-secondary">

                Updated{" "}

                {new Date(
                  topology.timestamp * 1000
                ).toLocaleTimeString()}

              </small>

            )}

          </div>


          {/* COMPACT METRICS */}

          <div className="metric-grid mb-3">

            {counters.map(counter => (

              <div className="metric" key={counter.label}>

                <div className="metric-label">

                  {counter.label}

                  <i className={`bi ${counter.icon}`} />

                </div>

                <div className="metric-value">

                  {counter.value}

                </div>

              </div>

            ))}

          </div>


          {errors.topology && (

            <div className="alert alert-warning py-2 small">

              <i className="bi bi-exclamation-circle me-2" />

              Topology: {errors.topology}. Ensure main.py is running.

            </div>

          )}


          {errors.summary && (

            <div className="alert alert-warning py-2 small">

              Statistics unavailable: {errors.summary}

            </div>

          )}


          {online && downLinks > 0 && (

            <div className="alert alert-danger py-2 small">

              <i className="bi bi-exclamation-triangle me-2" />

              {downLinks} disconnected network link(s).

            </div>

          )}


          {online && services.anomaly && (

            <div className="alert alert-warning py-2 small">

              Active anomaly: {services.anomaly}

            </div>

          )}


          {/* Preserve draggable topology positions across navigation. */}

          <section className={
            page === "topology" ? "" : "d-none"
          }>

            <Topology />

          </section>


          {/* Preserve packet filters and pause state. */}

          <section className={
            page === "packets" ? "" : "d-none"
          }>

            <PacketExplorer active={page === "packets"} />

          </section>


          {page === "devices" && <NetworkInformation />}

          {page === "statistics" && <Statistics />}

          {page === "anomalies" && <Anomalies />}


          <footer className="workspace-footer">

            <span>

              Mininet · Open vSwitch · Ryu · Scapy

            </span>

            <span>SDN Campus Monitoring System</span>

          </footer>

        </div>

      </main>

    </div>
  );
}