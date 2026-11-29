import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { ScanResult, ScanState } from "../types";
import { DiagnosticPage } from "./DiagnosticPage";

const missing = { value: null, status: "permission_denied", source: "" };
const val = (value: unknown) => ({ value, status: "detected", source: "t" });

const health = { app: "x", version: "9.9", os_name: "TestOS", os_version: "1", architecture: "x64", supported: true, verified: true, report_directory: "/stick/reports" };
const state = (status: ScanState["status"], done = 1): ScanState => ({
  scan_id: "s1", status, report_id: "r1", error: status === "failed" ? "No hardware read" : null,
  stages: ["A", "B"].map((label, i) => ({ key: label, label, status: i < done ? "done" : "running" })),
});
const result = (status: ScanResult["status"]) => ({
  scan_id: "s1", status, report_id: "r1", keyboard_test: null,
  warnings: status === "completed" ? [] : [
    { area: "storage", code: "permission_denied", message: "needs elevation", severity: "warning" }],
  hardware: {
    system: { manufacturer: val("M"), model: val("X1"), serial: val("S"), part_number: missing,
      board_model: missing, firmware: missing },
    cpu: null, memory: { total_bytes: missing, modules: [] }, storage: [], batteries: [],
    displays: [], network: [], other: [{ category: "KEYBOARD" }],
  },
  report: { Model: "X1", Audited: "2026/01/01 00:00:00", sprgrddata: [
    { Category: "KEYBOARD", Manufacturer: "", Model: "", Serial: "", Size: "", Speed: "", Info1: "",
      Info2: "", Info3: "", Tested: "Not Applicable", TestComment: "" }] },
});

let routes: Record<string, () => unknown>;
const calls: [string, RequestInit | undefined][] = [];

beforeEach(() => {
  calls.length = 0;
  routes = {
    "/api/health": () => health,
    "/api/scans": () => state("running"),
    "/api/scans/s1": () => state("completed", 2),
    "/api/scans/s1/result": () => result("completed"),
    "/api/keyboard-layout": () => [[{ code: "KeyA", label: "A" }, { code: "KeyB", label: "B" }]],
    "/api/scans/s1/keyboard-test": () => result("completed"),
  };
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    calls.push([path, init]);
    const route = routes[path];
    if (!route) throw new Error("offline");
    const body = route();
    return body instanceof Response ? body : Response.json(body);
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const startScan = async () =>
  userEvent.click(await screen.findByRole("button", { name: "Start diagnostic" }));

test("idle shows the OS and notice, and does not scan by itself", async () => {
  render(<DiagnosticPage />);
  await screen.findByRole("button", { name: "Start diagnostic" });
  expect(screen.getByText(/TestOS 1 · x64 · v9.9/)).toBeTruthy();
  expect(screen.getByText("Read-only.")).toBeTruthy();
  expect(screen.getByText("/stick/reports")).toBeTruthy();
  expect(calls.map(([path]) => path)).toEqual(["/api/health"]);
});

test("nothing has to be filled in or selected", async () => {
  const { container } = render(<DiagnosticPage />);
  await screen.findByRole("button", { name: "Start diagnostic" });
  expect(container.querySelector("select, input, form")).toBeNull();
});

test("scanning shows the real number of finished stages", async () => {
  routes["/api/scans/s1"] = () => state("running", 1);
  render(<DiagnosticPage />);
  await startScan();
  expect(await screen.findByText("1 of 2 stages finished")).toBeTruthy();
  expect(screen.getByRole("progressbar").getAttribute("value")).toBe("1");
});

test("success shows the result and a download from the backend", async () => {
  render(<DiagnosticPage />);
  await startScan();
  expect(await screen.findByText("Completed successfully")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Export JSON" }).getAttribute("href"))
    .toBe("/api/reports/r1/download");
  expect(screen.getByText("Not tested")).toBeTruthy();
  expect(screen.queryByText("Working")).toBeNull();
});

test("partial result shows warnings and permission state", async () => {
  routes["/api/scans/s1/result"] = () => result("completed_with_warnings");
  render(<DiagnosticPage />);
  await startScan();
  expect(await screen.findByText("Completed with warnings")).toBeTruthy();
  expect(screen.getByText("needs elevation")).toBeTruthy();
  expect(screen.getAllByText("Permission required").length).toBeGreaterThan(1);
});

test("failed scan shows the reason and can be retried", async () => {
  routes["/api/scans/s1"] = () => state("failed");
  render(<DiagnosticPage />);
  await startScan();
  expect(await screen.findByText("No hardware read")).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(screen.getByRole("button", { name: "Start diagnostic" })).toBeTruthy();
});

test("a refused start shows the server message", async () => {
  routes["/api/scans"] = () => Response.json({ detail: "A scan is already running." }, { status: 409 });
  render(<DiagnosticPage />);
  await startScan();
  expect(await screen.findByText("A scan is already running.")).toBeTruthy();
});

test("unsupported OS offers no scan", async () => {
  routes["/api/health"] = () => ({ ...health, supported: false });
  render(<DiagnosticPage />);
  expect(await screen.findByText("TestOS is not supported yet")).toBeTruthy();
  expect(screen.queryByRole("button")).toBeNull();
});

test("an untested OS is labelled as such but can be scanned", async () => {
  routes["/api/health"] = () => ({ ...health, verified: false });
  render(<DiagnosticPage />);
  expect(await screen.findByText(/has not been checked on real hardware/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Start diagnostic" })).toBeTruthy();
});

test("backend offline is explained", async () => {
  delete routes["/api/health"];
  render(<DiagnosticPage />);
  expect(await screen.findByText(/not responding/)).toBeTruthy();
});

test("keyboard test sends only keys actually received", async () => {
  render(<DiagnosticPage />);
  await startScan();
  await userEvent.click(await screen.findByRole("button", { name: "Test keyboard" }));
  await screen.findByText("0 of 2 keys received");
  fireEvent.keyDown(window, { code: "KeyA", key: "a" });
  await userEvent.click(await screen.findByRole("button", { name: "Save as failed (1 missing)" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  const call = calls.find(([path]) => path.endsWith("keyboard-test"));
  expect(JSON.parse(String(call?.[1]?.body))).toEqual({ received: ["KeyA"] });
});
