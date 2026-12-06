import { useDashboard } from "../context/DashboardContext";

import { formatBytes, Status } from "./Details";


function Distribution({ title, values, total }) {

  return (

    <section className="panel h-100">

      <div className="panel-heading">

        <strong>{title}</strong>

      </div>


      <div className="p-3">

        {Object.entries(values || {}).map(([name, count]) => {

          const percentage = total
            ? count / total * 100
            : 0;

          return (

            <div className="mb-3" key={name}>

              <div className="d-flex justify-content-between small mb-1">

                <span>{name}</span>

                <span>

                  {count.toLocaleString()} · {percentage.toFixed(1)}%

                </span>

              </div>


              <div className="stat-track">

                <div

                  className="stat-fill"

                  style={{ width: `${percentage}%` }}

                />

              </div>

            </div>
          );

        })}

        {!Object.keys(values || {}).length && (

          <span className="text-secondary">
            No recorded data
          </span>

        )}

      </div>

    </section>
  );
}


export default function Statistics() {

  const { summary, links } = useDashboard();

  const total = summary?.total_packets || 0;

  return (

    <>

      <div className="row g-3 mb-3">

        <div className="col-lg-4">

          <Distribution

            title="Protocol Distribution"

            values={summary?.protocol}

            total={total}

          />

        </div>


        <div className="col-lg-4">

          <Distribution

            title="Traffic Direction"

            values={summary?.traffic_direction}

            total={total}

          />

        </div>


        <div className="col-lg-4">

          <Distribution

            title="Traffic Category"

            values={summary?.traffic_category}

            total={total}

          />

        </div>

      </div>


      <section className="panel">

        <div className="panel-heading">

          <div>

            <strong>Network Link Performance</strong>

            <div className="small text-secondary">

              Measured traffic and interface counters

            </div>

          </div>

        </div>


        <div className="table-responsive">

          <table className="table table-sm table-hover mb-0 data-table">

            <thead>

              <tr>

                <th>Source</th>
                <th>Destination</th>
                <th>Status</th>
                <th>Throughput</th>
                <th>RX Bytes</th>
                <th>TX Bytes</th>
                <th>RX Drops</th>
                <th>TX Drops</th>

              </tr>

            </thead>


            <tbody>

              {links.map(link => (

                <tr key={link.id}>

                  <td>{link.source}</td>

                  <td>{link.target}</td>

                  <td>

                    <Status value={link.status} />

                  </td>

                  <td>

                    {link.rate_bps == null

                      ? "—"

                      : `${(link.rate_bps / 1000000).toFixed(3)} Mbps`}

                  </td>

                  <td>{formatBytes(link.rx_bytes)}</td>

                  <td>{formatBytes(link.tx_bytes)}</td>

                  <td>{link.rx_dropped ?? "—"}</td>

                  <td>{link.tx_dropped ?? "—"}</td>

                </tr>

              ))}

            </tbody>

          </table>

        </div>


        <div className="panel-footer">

          Throughput represents measured traffic rate,
          not configured bandwidth capacity.

        </div>

      </section>

    </>
  );
}