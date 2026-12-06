import { useState } from "react";

import { useDashboard } from "../context/DashboardContext";

import Details, { formatValue } from "./Details";


export default function Anomalies() {

  const { anomalies, errors, services } = useDashboard();

  const [selected, setSelected] = useState(null);


  return (

    <>

      <section className="panel">

        <div className="panel-heading">

          <div>

            <strong>Network Anomaly Events</strong>

            <div className="small text-secondary">

              Simulated network faults and abnormal traffic events

            </div>

          </div>

          <span className={
            services.anomaly ? "status-down" : "text-secondary"
          }>

            {services.anomaly || "No reported active anomaly"}

          </span>

        </div>


        {errors.anomalies && (

          <div className="alert alert-warning m-3">

            {errors.anomalies}

          </div>

        )}


        <div className="table-responsive">

          <table className="table table-sm table-hover mb-0 data-table">

            <thead>

              <tr>

                <th>Timestamp</th>
                <th>Anomaly Type</th>
                <th>Target</th>
                <th>Event</th>

              </tr>

            </thead>


            <tbody>

              {anomalies.map((event, index) => (

                <tr

                  key={`${event.id}-${event.event}-${index}`}

                  className="cursor-pointer"

                  onClick={() => setSelected(event)}

                >

                  <td>

                    {event.timestamp != null

                      ? new Date(
                          event.timestamp * 1000
                        ).toLocaleString()

                      : "—"}

                  </td>

                  <td>{event.type}</td>

                  <td>{formatValue(event.target)}</td>

                  <td>

                    <span className={

                      event.event === "start" ||
                      event.event === "error"

                        ? "status-down"

                        : event.event === "end"

                          ? "status-up"

                          : "status-unknown"

                    }>

                      <span className="status-dot" />

                      {event.event}

                    </span>

                  </td>

                </tr>

              ))}


              {!anomalies.length && (

                <tr>

                  <td
                    colSpan={4}
                    className="text-center text-secondary p-4"
                  >

                    No recorded anomaly events

                  </td>

                </tr>

              )}

            </tbody>

          </table>

        </div>

      </section>


      <div className="mt-3">

        <Details

          title="Anomaly Inspector"

          data={selected}

          onClose={
            selected ? () => setSelected(null) : undefined
          }

        />

      </div>

    </>
  );
}