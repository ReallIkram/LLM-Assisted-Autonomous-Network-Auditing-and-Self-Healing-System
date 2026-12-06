export function deviceRole(device) {

  const values = [
    device.role,
    device.type,
    device.kind
  ].filter(Boolean).map(value =>
    String(value).toLowerCase().replace(/[- ]/g, "_")
  );

  if (values.some(value =>
    ["ap", "access_point", "wireless_ap"].includes(value)
  )) {
    return "ap";
  }

  return values[0] || "device";
}

export default function DeviceIcon({ role, size = 52 }) {

  let drawing;

  if (["core", "distribution", "access", "switch"].includes(role)) {

    drawing = (
      <>
        <rect x="4" y="15" width="56" height="31" rx="4" />

        {[0, 1, 2, 3, 4, 5].map(index => (
          <rect
            key={index}
            x={9 + index * 8}
            y="29"
            width="5"
            height="6"
            rx="1"
          />
        ))}

        <path d="M10 20h44" />

        <circle cx="11" cy="40" r="1" fill="currentColor" />
        <circle cx="17" cy="40" r="1" fill="currentColor" />
      </>
    );

  } else if (role === "host") {

    drawing = (
      <>
        <rect x="6" y="8" width="52" height="36" rx="3" />
        <path d="M6 38h52M32 44v10M21 54h22" />
      </>
    );

  } else if (role === "server") {

    drawing = (
      <>
        {[8, 26, 44].map(y => (

          <g key={y}>

            <rect x="7" y={y} width="50" height="14" rx="2" />

            <circle
              cx="14"
              cy={y + 7}
              r="1.6"
              fill="currentColor"
            />

            <path d={`M22 ${y + 7}h28`} />

          </g>

        ))}
      </>
    );

  } else if (role === "ap") {

    drawing = (
      <>
        <rect x="16" y="38" width="32" height="17" rx="5" />

        <path d="M23 38V27M41 38V27" />
        <path d="M9 16q23-22 46 0" />
        <path d="M17 24q15-14 30 0" />
        <path d="M25 31q7-7 14 0" />

        <circle cx="32" cy="46" r="2" fill="currentColor" />
      </>
    );

  } else if (role === "gateway" || role === "router") {

    drawing = (
      <>
        <ellipse cx="32" cy="18" rx="27" ry="11" />
        <path d="M5 18v25c0 14 54 14 54 0V18" />
        <path d="M20 18h24M37 11l7 7-7 7M27 11l-7 7 7 7" />
        <path d="M14 42h13M36 42h13" />
      </>
    );

  } else if (role === "controller") {

    drawing = (
      <>
        <rect x="15" y="15" width="34" height="34" rx="3" />
        <rect x="24" y="24" width="16" height="16" />

        {[20, 28, 36, 44].map(position => (
          <g key={position}>
            <path d={`M${position} 8v7M${position} 49v7`} />
            <path d={`M8 ${position}h7M49 ${position}h7`} />
          </g>
        ))}
      </>
    );

  } else {

    drawing = (
      <>
        <rect x="8" y="16" width="48" height="32" rx="4" />
        <path d="M16 24h32M16 32h32M16 40h15" />
      </>
    );
  }

  return (

    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {drawing}
    </svg>

  );
}