import type { Availability, ScanWarning } from "../../types";

const CODE: Record<Availability, string> = {
  detected: "Detected", unavailable: "Not available", unsupported: "Not supported",
  permission_denied: "Permission required", collection_error: "Read error",
};

export function WarningsPanel({ warnings }: { warnings: ScanWarning[] }) {
  if (warnings.length === 0) return null;
  const ordered = [...warnings].sort((a, b) =>
    Number(a.severity === "info") - Number(b.severity === "info"));
  return (
    <section>
      <h2>Warnings and notes</h2>
      <ul className="warnings">{ordered.map((w, i) => (
        <li key={i}>
          <span className={`badge ${w.severity === "warning" ? "warn" : ""}`}>
            {w.severity === "warning" ? CODE[w.code] : "Note"}
          </span>
          <span>{w.message}</span>
        </li>
      ))}</ul>
    </section>
  );
}
