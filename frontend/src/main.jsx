import React from "react";
import ReactDOM from "react-dom/client";

import "bootstrap/dist/css/bootstrap.min.css";
import "bootstrap-icons/font/bootstrap-icons.css";
import "@xyflow/react/dist/style.css";

import "./index.css";

import App from "./App";

import {
  DashboardProvider
} from "./context/DashboardContext";


ReactDOM.createRoot(
  document.getElementById("root")
).render(

  <React.StrictMode>

    <DashboardProvider>

      <App />

    </DashboardProvider>

  </React.StrictMode>

);