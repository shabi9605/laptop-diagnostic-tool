import { useEffect, useRef, useState } from "react";
import { api } from "../../api/client";
import type { Key, ScanResult } from "../../types";

/** Optional test: counts only key events this page actually receives. */
export function KeyboardTest({ scanId, onSaved, onClose }: {
  scanId: string; onSaved: (result: ScanResult) => void; onClose: () => void;
}) {
  const [rows, setRows] = useState<Key[][]>([]);
  const [seen, setSeen] = useState<ReadonlySet<string>>(new Set());
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const panel = useRef<HTMLDivElement>(null);

  useEffect(() => {
    panel.current?.focus();
    api.keyboardLayout().then(setRows, (e: Error) => setError(e.message));
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") { onClose(); return; }
      if (event.metaKey || event.ctrlKey) return;
      event.preventDefault(); // keeps Tab, Space and Enter from moving or clicking
      setSeen((previous) => new Set(previous).add(event.code));
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [onClose]);

  const keys = rows.flat();
  const missing = keys.filter((key) => !seen.has(key.code));
  const save = async () => {
    setSaving(true);
    try { onSaved(await api.keyboardTest(scanId, [...seen])); }
    catch (e) { setError((e as Error).message); setSaving(false); }
  };

  return (
    <div className="overlay">
      <div className="dialog" role="dialog" aria-modal="true" aria-labelledby="kb-title"
        tabIndex={-1} ref={panel}>
        <h2 id="kb-title">Keyboard test</h2>
        <p className="muted">
          Press every key below on the laptop's own keyboard; unplug any external one. Escape closes
          the test without saving.
        </p>
        <div className="keys" aria-hidden="true">{rows.map((row, i) => (
          <div key={i} className="key-row">{row.map((key) => (
            <span key={key.code} className={`key ${seen.has(key.code) ? "hit" : ""} ${key.code}`}>
              {key.label}</span>
          ))}</div>
        ))}</div>
        <p role="status">{keys.length - missing.length} of {keys.length} keys received</p>
        {error && <p role="alert" className="error">{error}</p>}
        <div className="actions">
          <button type="button" onClick={onClose}>Cancel</button>
          <button type="button" className="primary" onClick={save}
            disabled={saving || keys.length === 0 || seen.size === 0}>
            {missing.length ? `Save as failed (${missing.length} missing)` : "Save as working"}
          </button>
        </div>
      </div>
    </div>
  );
}
