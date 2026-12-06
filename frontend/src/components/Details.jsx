export function formatValue(value) {

  if (value === null || value === undefined) {
    return "—";
  }

  if (typeof value === "object") {
    return JSON.stringify(value);
  }

  return String(value);
}

export function formatBytes(bytes) {

  if (bytes == null) return "—";

  const units = ["B", "KB", "MB", "GB", "TB"];

  let value = Number(bytes);
  let index = 0;

  while (value >= 1024 && index < units.length - 1) {
    value /= 1024;
    index++;
  }

  return `${value.toFixed(index ? 2 : 0)} ${units[index]}`;
}

export function Status({ value }) {

  const positive = value === "up" || value === true;
  const negative = value === "down" || value === false;

  return (

    <span className={
      `status-label ${
        positive ? "status-up" :
        negative ? "status-down" :
        "status-unknown"
      }`
    }>

      <span className="status-dot" />

      {positive ? "Up" : negative ? "Down" : "Unknown"}

    </span>

  );
}

export default function Details({ title, data, onClose }) {

  return (

    <section className="panel">

      <div className="panel-heading">

        <strong>{title}</strong>

        {onClose && (

          <button
            className="btn btn-sm btn-outline-secondary"
            onClick={onClose}
            aria-label="Close details"
          >
            <i className="bi bi-x-lg" />
          </button>

        )}

      </div>

      {!data ? (

        <div className="empty-state">

          <i className="bi bi-info-circle fs-4" />

          <p className="mb-0 mt-2">
            Select an item to inspect its details.
          </p>

        </div>

      ) : (

        <div className="details-table">

          <table className="table table-sm mb-0">

            <tbody>

              {Object.entries(data).map(([key, value]) => (

                <tr key={key}>

                  <th className="fw-medium text-secondary">
                    {key.replaceAll("_", " ")}
                  </th>

                  <td className="text-break">
                    {formatValue(value)}
                  </td>

                </tr>

              ))}

            </tbody>

          </table>

        </div>

      )}

    </section>
  );
}