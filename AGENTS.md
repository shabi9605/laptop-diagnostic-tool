# AGENTS.md — Laptop Hardware Diagnostic PoC

## 1. Mission

Build a read-only laptop hardware diagnostic application for refurbishment workflows.

The application must:
- Run locally on the laptop being inspected.
- Present a professional browser-based UI.
- Start hardware collection only when the operator clicks **Start diagnostic**.
- Collect hardware data without asking the operator to type hardware identifiers.
- Generate exactly one Aiken-compatible JSON report per scan.
- Run on Windows, Linux and macOS through operating-system-specific collectors.
- Never erase, format, wipe, write to, or otherwise modify laptop data or firmware.

The supplied `aiken-report-sample.json` is the source of truth for the output contract. Preserve its top-level field names and the `sprgrddata` component-entry structure. Do not include the sample's `Erasure` object or implement erasure functionality.

## 2. Product and UX approach

Build a local web application:
- Python backend: FastAPI.
- Frontend: React + TypeScript + Vite.
- The backend serves the compiled frontend assets so the operator needs only one local application process.
- Open the UI in the default browser at a localhost address.
- The app must not require internet access for a normal scan.
- Do not make the frontend directly access hardware. All hardware access belongs in the local backend.

Primary operator flow:
1. Launch the diagnostic application.
2. UI opens and shows readiness, detected OS, app version and a clear privacy/read-only notice.
3. Operator clicks **Start diagnostic**.
4. UI shows progress by collection stage.
5. Results appear grouped by component category.
6. Operator reviews warnings and unavailable fields.
7. Operator clicks **Export JSON** or uses the automatically saved report.
8. A unique report file is saved for that laptop.

The UI should look like a professional refurbishment/diagnostic product, not a developer console. Use clear typography, restrained colors, status labels, component cards or tables, progress indication, and responsive layout. Avoid claiming a component is working merely because it was detected.

Required UI states:
- Idle / ready
- Scanning
- Completed with warnings
- Completed successfully
- Failed
- No permission / elevated permission required
- Component not supported / information unavailable

Do not show a fake progress bar. Progress must reflect actual completed collection stages.

## 3. Architecture

Use this high-level design:

```text
Browser UI (React + TypeScript)
        |
        | HTTP localhost API
        v
FastAPI application
        |
        +-- Scan orchestration / job state
        |
        +-- Normalized hardware model
        |
        +-- Platform detector
        |      +-- Windows collector
        |      +-- Linux collector
        |      +-- macOS collector
        |
        +-- Component collectors
        |      +-- system / board / BIOS
        |      +-- CPU
        |      +-- RAM modules
        |      +-- storage / SMART
        |      +-- battery
        |      +-- display
        |      +-- graphics / audio / camera / input
        |      +-- network adapters
        |
        +-- Aiken schema mapper
        +-- JSON validation
        +-- Report storage
```

Keep hardware collection, normalization, schema mapping, API orchestration and UI presentation separate.

### Important compatibility principle

Do not attempt to make one OS-specific hardware command work everywhere. Define a common collector interface and implement separate adapters for Windows, Linux and macOS. Normalize their results into one internal model before mapping to the Aiken JSON format.

A single source repository is expected; platform-specific dependencies and packaged builds may differ. Do not promise that one binary runs on every OS. Build and test a separate native distributable for each supported OS/architecture. At runtime, detect the OS automatically; never ask the operator to choose an OS. The operator-facing UI must not contain an OS selector. The OS detector selects the matching collector internally.

## 4. Recommended repository structure

```text
laptop-diagnostic-tool/
├── AGENTS.md
├── CLAUDE.md
├── README.md
├── pyproject.toml
├── requirements/
│   ├── base.txt
│   ├── windows.txt
│   ├── linux.txt
│   └── macos.txt
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   │   ├── routes_health.py
│   │   │   ├── routes_scan.py
│   │   │   └── routes_reports.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── logging.py
│   │   │   └── permissions.py
│   │   ├── models/
│   │   │   ├── hardware.py
│   │   │   ├── scan.py
│   │   │   └── report.py
│   │   ├── collectors/
│   │   │   ├── base.py
│   │   │   ├── registry.py
│   │   │   ├── windows/
│   │   │   ├── linux/
│   │   │   └── macos/
│   │   ├── services/
│   │   │   ├── scan_service.py
│   │   │   ├── normalization.py
│   │   │   ├── aiken_mapper.py
│   │   │   ├── report_writer.py
│   │   │   └── schema_validator.py
│   │   └── schemas/
│   │       └── aiken-report.schema.json
│   └── tests/
│       ├── unit/
│       ├── integration/
│       └── fixtures/
├── frontend/
│   ├── src/
│   │   ├── api/
│   │   ├── components/
│   │   ├── features/scan/
│   │   ├── features/report/
│   │   ├── pages/
│   │   └── types/
│   ├── package.json
│   └── vite.config.ts
├── packaging/
│   ├── windows/
│   ├── linux/
│   └── macos/
├── reports/
└── scripts/
```

## 5. Aiken JSON output contract

Use the uploaded sample as the contract. Preserve these top-level keys and their spelling:
- `UnitID`
- `LotID`
- `ProductType`
- `Manufacturer`
- `Model`
- `PartNumber`
- `SerialNumber`
- `Grade`
- `User`
- `Audited`
- `sprgrddata`

Each `sprgrddata` entry must preserve:
- `Category`
- `Manufacturer`
- `Model`
- `Serial`
- `Size`
- `Speed`
- `Info1`
- `Info2`
- `Info3`
- `Tested`
- `TestComment`

Use strings for component values where the sample uses strings. Preserve empty strings where required by the sample contract; do not silently replace them with `null` unless the recipient confirms that is acceptable.

The sample includes categories such as `BOARD`, `CPU`, `RAM`, `BATTERY`, `PORT`, `VIDEO`, `LCD`, `AUDIO`, `MICROPHONE`, `WEBCAM`, `KEYBOARD`, `TOUCHPAD`, `COA`, `SECURITY`, `NETWORK` and `STORAGE`. Emit only categories that can be meaningfully detected or tested, unless the integration contract requires a placeholder entry. Multiple RAM modules, drives and network adapters must produce multiple entries.

Do not include `Erasure` or any erasure-related fields.

### Top-level values that are not hardware facts

Do not fabricate inventory or operator data:
- `UnitID` and `LotID`: optional operator/configuration input or inventory-system integration; if not supplied, use the agreed empty representation.
- `Grade`: do not calculate a grade unless the company supplies grading rules.
- `User`: configurable operator value; do not invent a real operator identity.
- `Audited`: generate a local timestamp in the sample's required format.
- `ProductType`: `LAPTOP` for this PoC.
- `Manufacturer`, `Model`, `SerialNumber`, `PartNumber`: collect from firmware/OS where available.

## 6. Hardware collection requirements

Collect where the platform exposes the data:

### System / board / BIOS
- System manufacturer, model, serial, SKU/part number
- Board manufacturer, product/model, serial
- BIOS vendor/version/date
- System UUID when available
- Memory slot count when available

### CPU
- Vendor, model/name, physical core count, logical thread count, current/base speed when available

### RAM
- One record per physical module
- Capacity, memory type, configured speed, manufacturer, part number, serial, locator/slot
- Distinguish physical module data from OS-reported total memory
- Soldered or firmware-hidden memory may have incomplete module details

### Storage
- Enumerate every physical drive
- Model, vendor, serial, capacity, bus/protocol/media type
- SMART overall status and power-on hours where supported
- Identify NVMe, SATA SSD, HDD and unknown types accurately
- Never run destructive tests, secure erase, write tests or benchmarks that modify data
- If SMART is unavailable, say unavailable; do not infer health

### Battery
- Manufacturer/model/serial when exposed
- Design capacity, full-charge/current capacity, charge percentage, health percentage and cycle count when available
- Define health percentage consistently as full-charge capacity / design capacity * 100 when both values are valid
- Do not label current charge percentage as battery health
- Battery cycle count and capacities may not be exposed on every platform

### Display
- Active display(s), EDID manufacturer/model where available, resolution, physical dimensions
- Calculate diagonal inches only from valid physical dimensions
- Do not treat virtual displays as internal laptop panels without evidence

### Network and other components
- Enumerate Wi-Fi, Bluetooth and Ethernet/LAN adapters separately
- Capture adapter manufacturer/model and link capability/speed only when exposed
- Detect graphics, audio, microphone, camera, keyboard, touchpad, ports and TPM when feasible
- Detection is not a functional test

## 7. Tested status semantics

Use only statuses agreed with the sample/integration owner. At minimum, distinguish:
- `Working`: an actual functional test or defined health check passed
- `Failed`: an actual test or health check failed
- `Not Applicable`: no functional test was performed / the component is not applicable, subject to company confirmation
- `Not Available`: the platform or device did not expose the information, if accepted by the receiving system

Do not mark all detected components as `Working`. For the PoC, SMART status may be reported in `Info2`; explain that SMART `PASSED` is not a guarantee of a defect-free drive.

Optional simple test: implement a user-confirmed keyboard test. Ask the operator to press a defined set of keys and record only keys actually received. Do not claim all keys work from device enumeration alone. A keyboard test must be optional and must not block report generation.

## 8. API behavior

Suggested local-only endpoints:
- `GET /api/health` — app status, version, OS and architecture
- `POST /api/scans` — start a scan; return a scan/job ID
- `GET /api/scans/{scan_id}` — status and progress
- `GET /api/scans/{scan_id}/result` — normalized results and warnings
- `GET /api/reports/{report_id}` — report metadata
- `GET /api/reports/{report_id}/download` — download JSON

The Start button must call `POST /api/scans`. Use a background task/job manager so a long scan does not block the HTTP request. The frontend should poll the scan status or use server-sent events/WebSocket if justified.

Bind the server to `127.0.0.1` by default, not `0.0.0.0`. Do not expose hardware data to the local network by default. If remote operation is later required, design authenticated and encrypted transport explicitly; do not simply expose the local API.

## 9. Read-only and security requirements

- Hardware collection must be read-only.
- Never erase, format, partition, mount read-write, write-test or modify storage.
- Never change BIOS/UEFI settings.
- Never install drivers or firmware.
- Never disable security features.
- Do not collect user documents, browser history, passwords, Wi-Fi credentials or personal files.
- Do not upload hardware data to cloud services.
- Do not send telemetry by default.
- Do not execute arbitrary shell strings from API input.
- Use fixed command arguments and subprocess timeouts.
- Sanitize command output and avoid logging sensitive serial numbers in normal logs.
- Avoid requiring administrator/root privileges for the whole application. Request elevation only for specific collectors that need it, explain why, and allow the rest of the scan to continue.
- Do not store reports outside the configured report directory.
- Validate output paths and prevent path traversal.
- Use dependency pinning and document required system utilities.

## 10. Reliability and error handling

Each collector must fail independently. One unavailable component must not abort the full scan.

Every collected field should carry provenance/availability internally, for example:
- detected
- unavailable
- unsupported
- permission_denied
- collection_error

Keep diagnostic details in application warnings/logs. Do not put unapproved extra keys into the Aiken JSON output.

Use subprocess timeouts. Do not hang indefinitely on a slow or inaccessible device. Ensure the scan can finish with partial results.

## 11. Testing requirements

- Unit-test normalizers and schema mapper using fixture data.
- Validate every generated report against a JSON Schema derived from the sample.
- Test multiple RAM modules, multiple drives and multiple network adapters.
- Test missing fields, permission failures, command timeouts and unsupported devices.
- Test that no `Erasure` key is emitted.
- Test the UI states: idle, scanning, partial result, success and failure.
- Use mocked hardware fixtures in CI; do not depend on CI runners having laptop hardware.
- Perform real-device smoke tests on each claimed OS before saying it is supported.

## 12. Cross-platform support and packaging

Support should be explicit:
- macOS first for development and real-device smoke testing because the developer's current machine is a Mac. Keep the collector interface platform-neutral so Windows and Linux collectors can be added and selected automatically at runtime. Build separate native packages for each target OS; a macOS build is not expected to execute on Windows or Linux.
- Linux x64 and macOS builds can follow, or be implemented in parallel if hardware is available.
- Detect OS and architecture automatically at runtime using Python platform/system APIs. Do not provide a manual OS-selection setting or prompt. If the OS is unsupported, show a clear unsupported-platform message and do not attempt to run another platform's collector.
- Use platform-specific collectors and dependency groups.
- Build separate OS-specific packages/installers. Do not assume a Windows executable can run on macOS/Linux.
- Bundle the frontend build with the backend.
- Document required external utilities such as smartmontools and platform-specific permissions.
- Do not claim Apple Silicon or ARM support without testing it.

## 13. Definition of done

The PoC is ready to submit when:
1. The application launches locally and opens a professional UI.
2. Clicking **Start diagnostic** begins a real scan on the laptop running the app.
3. The UI shows genuine scan progress and collected results.
4. System, CPU, RAM, storage, battery, display and network data are collected where available.
5. Missing fields are clearly identified without fabricated values.
6. One JSON file is created per scan and matches the Aiken structure.
7. The JSON validates and contains no `Erasure` object.
8. The application does not modify the laptop.
9. README explains setup, usage, tested platforms, limitations and next steps.
10. The Git repository includes tests and a sample redacted report.

## 14. Development workflow for AI coding agents

Before changing code:
1. Read this file and `CLAUDE.md`.
2. Inspect the actual sample JSON and derive a schema from it.
3. Inspect the existing repository before proposing structural changes.
4. State assumptions and identify platform-specific behavior.

When implementing:
- Work in small vertical slices.
- Add tests with each collector or feature.
- Keep types and interfaces explicit.
- Do not fabricate hardware values to make a demo look complete.
- Do not replace real collectors with hardcoded sample values.
- Keep sample fixtures separate from real scan results.
- Update README and platform support notes as behavior changes.

Before finishing:
- Run formatting, linting and tests.
- Run JSON schema validation against a generated fixture report.
- Summarize files changed, commands run, test outcomes, known gaps and next steps.
