import { useEffect, useState } from "react";
import { api } from "../api/client";
import { Results } from "../features/report/Results";
import { ProgressPanel, StageList } from "../features/scan/ProgressPanel";
import { ReadyPanel } from "../features/scan/ReadyPanel";
import { useScan } from "../features/scan/useScan";
import type { Health } from "../types";

export function DiagnosticPage() {
  const [health, setHealth] = useState<Health | null>(null);
  const [offline, setOffline] = useState("");
  const { view, start, reset, replaceResult } = useScan();

  useEffect(() => { api.health().then(setHealth, (e: Error) => setOffline(e.message)); }, []);

  return (
    <>
      <header>
        <span className="brand">Laptop Diagnostic</span>
        {health && <span className="muted">
          {health.os_name} {health.os_version} · {health.architecture} · v{health.version}</span>}
      </header>
      <main>
        {offline && <section className="panel" role="alert"><h1>Not connected</h1>
          <p>{offline}</p></section>}
        {health && view.phase === "idle" && <ReadyPanel health={health} onStart={start} />}
        {view.phase === "scanning" && <ProgressPanel state={view.state} />}
        {view.phase === "done" &&
          <Results result={view.result} onUpdate={replaceResult} onAgain={reset} />}
        {view.phase === "failed" && (
          <section className="panel">
            <div role="alert">
              <p className="status-line"><span className="dot bad" />Failed</p>
              <h1>The scan did not finish</h1>
              <p>{view.message}</p>
            </div>
            <StageList state={view.state} />
            <button type="button" className="primary" onClick={reset}>Try again</button>
          </section>
        )}
      </main>
    </>
  );
}
