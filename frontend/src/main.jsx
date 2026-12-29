import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import { API_BASE_URL } from "./lib/constants.js";
import "./index.css";

// Wake a sleeping server while the visitor is still typing. No client text is sent.
fetch(`${API_BASE_URL}/health`, { credentials: "omit" }).catch(() => {});

createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
