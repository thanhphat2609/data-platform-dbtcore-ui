import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { initTheme } from "./theme";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/shell.css";
import "./styles/controls.css";
import "./styles/content.css";
import "./styles/features.css";
import "./styles/orchestration.css";
import "./styles/lineage.css";
import "./styles/steps.css";
import "./styles/access.css";
import "./styles/studio.css";
import "./styles/studio-panels.css";
import "./styles/keyboard.css";
import "./styles/states.css";

initTheme();

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
