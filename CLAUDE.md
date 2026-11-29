# CLAUDE.md — Instructions for Claude Code

This project is a read-only, cross-platform laptop hardware diagnostic PoC for refurbishment. Read `AGENTS.md` first; it is the primary project specification. The uploaded `aiken-report-sample.json` is the authoritative output example.

## Goal

Build a professional local web UI where an operator clicks **Start diagnostic**, the backend reads hardware from the laptop running the application, and the app produces one JSON report matching the Aiken sample.

Use:
- Backend: Python 3 + FastAPI
- Frontend: React + TypeScript + Vite
- Packaging: platform-specific builds that bundle the compiled frontend and Python backend
- Hardware collection: OS-specific adapters (Windows, Linux, macOS)
- Validation: Pydantic models for internal data and JSON Schema for the Aiken output

Do not build a remote network scanner for the initial PoC. The app runs on the target laptop itself and accesses its local hardware. This avoids remote credentials, firewall configuration and network-specific compatibility problems. The UI can be opened in a browser on that same laptop.

The developer's current machine is macOS, so implement and validate the macOS collector first. The application must detect the runtime OS automatically and must never ask the operator to select Windows, Linux or macOS. Keep OS detection internal to the backend. Create separate native distributables for each supported OS; automatic runtime detection does not make a macOS executable portable to Windows/Linux.

## Non-negotiable rules

1. Read-only only. Never erase, format, partition, write-test, benchmark destructively, change firmware, install drivers or alter settings.
2. Do not implement any `Erasure` feature or emit an `Erasure` key.
3. Never invent hardware values. Unknown/unavailable values must be represented consistently with the sample contract and documented.
4. Do not mark a component `Working` merely because it was detected.
5. Preserve exact Aiken key spelling and casing.
6. Do not hardcode the sample laptop's values into real collectors.
7. Keep platform-specific commands out of shared business logic.
8. Bind the local API to `127.0.0.1` by default.
9. Do not upload scan data or send telemetry.
10. Do not claim an OS or device family is supported until it has been tested on real hardware.

## First tasks

Before implementing collectors:

1. Inspect `aiken-report-sample.json`.
2. Create `backend/app/schemas/aiken-report.schema.json` or an equivalent strict schema.
3. Preserve top-level keys:
   `UnitID`, `LotID`, `ProductType`, `Manufacturer`, `Model`, `PartNumber`, `SerialNumber`, `Grade`, `User`, `Audited`, `sprgrddata`.
4. Preserve component keys:
   `Category`, `Manufacturer`, `Model`, `Serial`, `Size`, `Speed`, `Info1`, `Info2`, `Info3`, `Tested`, `TestComment`.
5. Confirm whether the receiver accepts empty strings, `null`, and statuses such as `Not Available`. Until confirmed, match the sample's string/empty-string convention and document unresolved semantics.
6. Build fixture-based mapper tests before connecting real hardware.

## Architecture

Keep these layers separate:

- `collectors/<platform>/`: OS-specific hardware acquisition
- `models/`: normalized typed data structures
- `services/normalization.py`: convert platform-specific values into normalized values/units
- `services/aiken_mapper.py`: map normalized records to the exact Aiken format
- `services/schema_validator.py`: validate output
- `services/report_writer.py`: safely write one report per scan
- `api/`: local HTTP endpoints and scan job lifecycle
- `frontend/`: UI only; never query hardware directly

Define a collector protocol/interface with methods for the relevant hardware areas. Register the correct implementation based on automatic runtime OS detection (for example, `platform.system()` plus architecture detection). Do not expose an OS selector in the UI or configuration. If no collector exists for the detected OS, show an explicit unsupported-platform state. A collector should return structured data plus warnings, not print output or write JSON itself.

## UI requirements

Build a polished, responsive diagnostic dashboard:
- Product name and app version
- Device readiness and detected operating system
- Read-only/privacy notice
- Prominent **Start diagnostic** button
- Real scan stage/progress display
- Hardware summary cards: system, CPU, RAM, storage, battery, display, network
- Detailed component table/list
- Clear states for detected, unavailable, unsupported, permission required and test result
- Warnings panel
- Report preview/download action
- Scan again action

The Start button must call `POST /api/scans`. The backend starts a background scan and returns a scan ID. The frontend polls `GET /api/scans/{scan_id}` or uses a well-justified streaming mechanism. Do not fake progress. Report download must retrieve the generated file through the backend API.

Do not create a decorative UI that displays only fixture data. Fixtures are for tests and an explicitly labelled demo mode only.

## API contract

Implement at least:
- `GET /api/health`
- `POST /api/scans`
- `GET /api/scans/{scan_id}`
- `GET /api/scans/{scan_id}/result`
- `GET /api/reports/{report_id}/download`

Use typed request/response models. Prevent duplicate simultaneous scans unless concurrency is intentionally supported. Keep scan state in memory for the PoC, but persist generated report files. Return clear errors and warnings.

## Hardware collectors

Implement in priority order, each with independent exception handling and tests:

1. System identity, board and BIOS
2. CPU
3. Individual RAM modules
4. Physical storage devices and SMART
5. Battery
6. Display/EDID and resolution
7. Network adapters (Wi-Fi, Bluetooth, Ethernet)
8. Graphics, audio, microphone, camera, keyboard, touchpad, ports and TPM where practical

Potential sources:
- Windows: PowerShell CIM/WMI, Windows APIs, smartctl
- Linux: `/sys`, `/proc`, `dmidecode`, `lsblk`, `smartctl`, `upower`, `xrandr`/display APIs
- macOS: `system_profiler`, `ioreg`, `diskutil` (read-only information commands), `smartctl` where supported

Treat these as candidate interfaces, not guarantees. Commands and privileges differ by OS version and hardware. Use argument arrays with `subprocess.run`, never shell-concatenated user input. Apply timeouts and capture exit codes/stderr. Avoid unnecessary elevation; explain when elevated access is required.

For storage, enumerate devices dynamically. Never assume `/dev/sda` or a fixed Windows disk number. SMART may not be available through some USB bridges or controllers. Do not infer `SMART: OK` when no SMART result exists.

For battery, distinguish design capacity, full-charge capacity and current charge. Health percentage is not current charge percentage. Calculate health only if the required capacities are present and valid.

For display, distinguish physical panel size from resolution. Use EDID physical dimensions when trustworthy; otherwise leave size unavailable.

For network, report Wi-Fi, Bluetooth and LAN as distinct adapters where detectable. An adapter being present does not prove network connectivity.

## JSON mapping rules

Map normalized data into the sample's `sprgrddata` records. Multiple modules/drives/adapters must create multiple entries.

Suggested categories include:
`BOARD`, `CPU`, `RAM`, `BATTERY`, `PORT`, `VIDEO`, `LCD`, `AUDIO`, `MICROPHONE`, `WEBCAM`, `KEYBOARD`, `TOUCHPAD`, `COA`, `SECURITY`, `NETWORK`, `STORAGE`.

Do not create empty placeholder entries for every possible category unless the receiving system explicitly requires them. Confirm this with the sample owner if uncertain.

Top-level inventory fields are not all hardware-detectable:
- `UnitID`, `LotID`, `Grade`, `User`: config/operator/inventory supplied; never fabricate.
- `ProductType`: `LAPTOP`.
- `Audited`: current timestamp formatted as required by sample.
- Manufacturer/model/serial/part number: detect from system firmware/OS when available.

Use the sample's string formatting for component values. Keep output deterministic and validate it before writing. Use a unique, safe report filename per scan. Redact serials in logs, not in the actual report unless the operator explicitly chooses redaction.

## Tests

Create tests for:
- Mapping fixture data to the exact Aiken JSON structure
- All required keys and value types
- Multiple RAM modules, storage devices and network adapters
- Missing/unavailable fields
- Unsupported OS commands and permission errors
- Subprocess timeout handling
- No `Erasure` key anywhere in generated output
- Report filename uniqueness and path safety
- API scan lifecycle
- UI idle/scanning/completed/failed states

Use mocks and captured fixture output in CI. Do not expect CI runners to have physical batteries, SMART devices or laptop firmware.

## Packaging and portability

A cross-platform repository is not the same as a universal executable. Create separate builds for each OS/architecture:
- Windows x64 package
- Linux x64 package
- macOS package for Intel and/or Apple Silicon only if built and tested

Bundle the frontend's production build with the backend. Document external tools and permissions. Provide a developer mode (`backend` and `frontend` separately) and a packaged operator mode (one launcher opens the local UI).

Do not make the operator install Node.js. Node is a development/build dependency; the packaged application should serve prebuilt frontend assets.

## Working style

- Start by inspecting the repository and sample file.
- Propose a short implementation plan before large changes.
- Implement in small, testable steps.
- Prefer maintainable, explicit code over clever abstractions.
- Add type hints and docstrings to public functions.
- Keep dependencies minimal and pin compatible versions.
- Update README and this file when architecture or supported-platform claims change.
- Do not silently skip a collector; surface its warning.
- Do not use sample data in a real scan path.

At the end of each task, report:
1. What was implemented
2. Files changed
3. Commands/tests run and their outcomes
4. What is genuinely supported on the current test machine
5. Remaining limitations and the next recommended step
