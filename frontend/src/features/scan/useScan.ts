import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../../api/client";
import type { Inventory, ScanResult, ScanState } from "../../types";

const POLL_MS = 300;

export type ScanView =
  | { phase: "idle" }
  | { phase: "scanning"; state: ScanState | null }
  | { phase: "done"; result: ScanResult }
  | { phase: "failed"; message: string; state: ScanState | null };

/** Starts a scan and polls the backend until it finishes. */
export function useScan() {
  const [view, setView] = useState<ScanView>({ phase: "idle" });
  const run = useRef(0);
  useEffect(() => () => void run.current++, []);

  const start = useCallback(async (inventory: Inventory) => {
    const mine = ++run.current;
    const current = () => mine === run.current;
    let state: ScanState | null = null;
    setView({ phase: "scanning", state });
    try {
      state = await api.startScan(inventory);
      while (current() && state.status === "running") {
        setView({ phase: "scanning", state });
        await new Promise((resolve) => setTimeout(resolve, POLL_MS));
        state = await api.scan(state.scan_id);
      }
      if (!current()) return;
      if (state.status === "failed") {
        setView({ phase: "failed", message: state.error ?? "The scan failed.", state });
        return;
      }
      const result = await api.result(state.scan_id);
      if (current()) setView({ phase: "done", result });
    } catch (error) {
      if (current()) setView({ phase: "failed", message: (error as Error).message, state });
    }
  }, []);

  const reset = useCallback(() => {
    run.current++;
    setView({ phase: "idle" });
  }, []);
  const replaceResult = useCallback(
    (result: ScanResult) => setView({ phase: "done", result }), []);

  return { view, start, reset, replaceResult };
}
