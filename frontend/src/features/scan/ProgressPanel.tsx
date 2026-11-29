import type { ScanState } from "../../types";

const LABEL = { pending: "Waiting", running: "Reading", done: "Done", error: "Not read" } as const;

/** The bar counts stages the backend has actually finished. */
export function ProgressPanel({ state }: { state: ScanState | null }) {
  const stages = state?.stages ?? [];
  const finished = stages.filter((s) => s.status === "done" || s.status === "error").length;
  return (
    <section className="panel" aria-busy="true">
      <h1>Scanning hardware</h1>
      <p className="muted" role="status">
        {stages.length ? `${finished} of ${stages.length} stages finished` : "Starting"}
      </p>
      <progress value={finished} max={stages.length || 1} aria-label="Finished stages" />
      <StageList state={state} />
    </section>
  );
}

export function StageList({ state }: { state: ScanState | null }) {
  return (
    <ol className="stages">
      {(state?.stages ?? []).map((stage) => (
        <li key={stage.key} className={stage.status}>
          <span>{stage.label}</span><span className="stage-status">{LABEL[stage.status]}</span>
        </li>
      ))}
    </ol>
  );
}
