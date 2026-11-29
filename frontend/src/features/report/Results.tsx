import { useCallback, useState } from "react";
import { api } from "../../api/client";
import type { ScanResult } from "../../types";
import { ComponentTable } from "./ComponentTable";
import { KeyboardTest } from "./KeyboardTest";
import { SummaryCards } from "./SummaryCards";
import { WarningsPanel } from "./WarningsPanel";

export function Results({ result, onUpdate, onAgain }: {
  result: ScanResult; onUpdate: (result: ScanResult) => void; onAgain: () => void;
}) {
  const [testing, setTesting] = useState(false);
  const closeTest = useCallback(() => setTesting(false), []);
  const warned = result.status === "completed_with_warnings";
  const hasKeyboard = result.hardware.other.some((c) => c.category === "KEYBOARD");
  return (
    <>
      <section className="result-head">
        <div>
          <p className="status-line" role="status">
            <span className={`dot ${warned ? "warn" : "ok"}`} />
            {warned ? "Completed with warnings" : "Completed successfully"}
          </p>
          <h1>{result.report.Model || "Unknown model"}</h1>
          <p className="muted">Audited {result.report.Audited}. Report saved.</p>
        </div>
        <div className="actions">
          <button type="button" onClick={onAgain}>Scan again</button>
          {hasKeyboard && (
            <button type="button" onClick={() => setTesting(true)}>
              {result.keyboard_test ? "Repeat keyboard test" : "Test keyboard"}
            </button>
          )}
          <a className="button primary" href={api.downloadUrl(result.report_id)} download>
            Export JSON</a>
        </div>
      </section>
      <section><h2 className="visually-hidden">Summary</h2>
        <SummaryCards hardware={result.hardware} /></section>
      <WarningsPanel warnings={result.warnings} />
      <section>
        <h2>Components</h2>
        <p className="muted">
          “Not tested” means the component was detected but no functional test was run.</p>
        <ComponentTable components={result.report.sprgrddata} />
      </section>
      <details>
        <summary>Report preview</summary>
        <pre tabIndex={0}>{JSON.stringify(result.report, null, 2)}</pre>
      </details>
      {testing && (
        <KeyboardTest scanId={result.scan_id} onClose={closeTest}
          onSaved={(updated) => { onUpdate(updated); setTesting(false); }} />
      )}
    </>
  );
}
