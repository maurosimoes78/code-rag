import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { HttpApiClient } from "./api/client";
import { App } from "./App";
import "./styles.css";

// Composition root: the concrete API adapter is chosen here only.
const api = new HttpApiClient(import.meta.env.VITE_API_BASE_URL ?? "");

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App api={api} />
  </StrictMode>,
);
