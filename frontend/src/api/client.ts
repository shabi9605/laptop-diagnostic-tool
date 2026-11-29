import type { Health, Inventory, Key, ScanResult, ScanState } from "../types";

async function request<T>(path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, body === undefined ? undefined : {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error("The diagnostic service is not responding. Check that the app is running.");
  }
  if (!response.ok) {
    const detail = await response.json().then((b) => b.detail, () => null);
    throw new Error(typeof detail === "string" ? detail : `Request failed (${response.status}).`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  health: () => request<Health>("/api/health"),
  keyboardLayout: () => request<Key[][]>("/api/keyboard-layout"),
  startScan: (inventory: Inventory) => request<ScanState>("/api/scans", inventory),
  scan: (id: string) => request<ScanState>(`/api/scans/${id}`),
  result: (id: string) => request<ScanResult>(`/api/scans/${id}/result`),
  keyboardTest: (id: string, received: string[]) =>
    request<ScanResult>(`/api/scans/${id}/keyboard-test`, { received }),
  downloadUrl: (reportId: string) => `/api/reports/${reportId}/download`,
};
