import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { DiagnosticPage } from "./pages/DiagnosticPage";
import "./styles.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <DiagnosticPage />
  </StrictMode>,
);
