import {
  createContext,
  useContext,
  useEffect,
  useState
} from "react";

import useApi from "../hooks/useApi";

const DashboardContext = createContext(null);

export function DashboardProvider({ children }) {

  const [theme, setTheme] = useState(() =>
    localStorage.getItem("campus-theme") === "dark"
      ? "dark"
      : "light"
  );

  const topologyApi = useApi("/api/topology", 2000);
  const inventoryApi = useApi("/api/inventory", 4000);
  const summaryApi = useApi("/api/summary", 3000);
  const anomalyApi = useApi("/api/anomalies", 3000);

  useEffect(() => {

    document.documentElement.setAttribute(
      "data-bs-theme", theme
    );

    localStorage.setItem("campus-theme", theme);

  }, [theme]);

  function toggleTheme() {

    setTheme(previous =>
      previous === "light" ? "dark" : "light"
    );
  }

  const topology = topologyApi.data;
  const inventory = inventoryApi.data;
  const summary = summaryApi.data;

  const nodes = topology?.nodes || [];
  const links = topology?.links || [];

  const segments =
    topology?.segments ||
    inventory?.segments ||
    [];

  const online =
    topology?.running === true &&
    !topology?.error &&
    !topologyApi.error &&
    Date.now() / 1000 - topology.timestamp < 10;

  const value = {

    theme,
    toggleTheme,

    topology,
    inventory,
    summary,

    nodes,
    links,
    segments,

    online,

    services: online
      ? topology?.services || {}
      : {},

    anomalies: anomalyApi.data?.events || [],

    errors: {
      topology: topologyApi.error || topology?.error,
      inventory: inventoryApi.error,
      summary: summaryApi.error,
      anomalies: anomalyApi.error
    }
  };

  return (
    <DashboardContext.Provider value={value}>
      {children}
    </DashboardContext.Provider>
  );
}

export function useDashboard() {

  const context = useContext(DashboardContext);

  if (!context) {
    throw new Error("DashboardProvider is required");
  }

  return context;
}