export type Availability =
  | "detected" | "unavailable" | "unsupported" | "permission_denied" | "collection_error";

export interface Reading<T> { value: T | null; status: Availability; source: string }

export interface Health {
  app: string; version: string; os_name: string; os_version: string;
  architecture: string; supported: boolean;
}

export interface Inventory { unit_id: string; lot_id: string; grade: string; user: string }

export type ScanStatus = "running" | "completed" | "completed_with_warnings" | "failed";

export interface Stage {
  key: string; label: string; status: "pending" | "running" | "done" | "error";
}

export interface ScanState {
  scan_id: string; status: ScanStatus; stages: Stage[];
  report_id: string | null; error: string | null;
}

export interface ScanWarning {
  area: string; code: Availability; message: string; severity: "info" | "warning";
}

export interface AikenComponent {
  Category: string; Manufacturer: string; Model: string; Serial: string; Size: string;
  Speed: string; Info1: string; Info2: string; Info3: string; Tested: string; TestComment: string;
}

export interface AikenReport {
  UnitID: string; LotID: string; ProductType: string; Manufacturer: string; Model: string;
  PartNumber: string; SerialNumber: string; Grade: string; User: string; Audited: string;
  sprgrddata: AikenComponent[];
}

export interface Hardware {
  system: {
    manufacturer: Reading<string>; model: Reading<string>; serial: Reading<string>;
    part_number: Reading<string>; board_model: Reading<string>; firmware: Reading<string>;
  };
  cpu: {
    vendor: Reading<string>; model: Reading<string>; physical_cores: Reading<number>;
    logical_cores: Reading<number>; base_speed_hz: Reading<number>;
  } | null;
  memory: {
    total_bytes: Reading<number>;
    modules: {
      size_bytes: Reading<number>; memory_type: Reading<string>; speed_mhz: Reading<number>;
      manufacturer: Reading<string>; slot: Reading<string>;
    }[];
  };
  storage: {
    device: string; model: Reading<string>; serial: Reading<string>;
    size_bytes: Reading<number>; media_type: Reading<string>; smart_passed: Reading<boolean>;
    power_on_hours: Reading<number>; internal: boolean | null;
  }[];
  batteries: {
    design_capacity_mah: Reading<number>; full_charge_capacity_mah: Reading<number>;
    charge_percent: Reading<number>; health_percent: Reading<number>; cycle_count: Reading<number>;
  }[];
  displays: {
    model: Reading<string>; resolution: Reading<string>; diagonal_inches: Reading<number>;
    internal: boolean | null;
  }[];
  network: { kind: string; manufacturer: Reading<string>; model: Reading<string>;
    capability: Reading<string> }[];
  other: { category: string }[];
}

export interface KeyboardTestResult {
  passed: boolean; received: number; expected: number; missing: string[];
}

export interface ScanResult {
  scan_id: string; status: ScanStatus; hardware: Hardware; warnings: ScanWarning[];
  report_id: string; report: AikenReport; keyboard_test: KeyboardTestResult | null;
}

export interface Key { code: string; label: string }
