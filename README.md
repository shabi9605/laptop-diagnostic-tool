# Laptop Diagnostic (proof of concept)

Reads a laptop's hardware and writes one JSON report in the Aiken shape
(`aiken-report-sample.json`, without `Erasure`). Read-only: the only file it writes is the report.

**Where it runs:** on the laptop being inspected, as a program started on it. Battery, SMART and
panel data are local to the machine, and reading them over the network would need credentials,
remote access and firewall changes on every unit. The UI is a local web page served on `127.0.0.1`.

## Run it

Needs Python 3.12+, and Node.js 22+ the first time to build the UI.

```sh
sh scripts/run.sh                # opens the UI; click "Start diagnostic"
sh scripts/run.sh --scan-once    # no UI: scan, save the report, print its path
```

Reports go to `reports/` (`~/LaptopDiagnostic/reports` in the packaged build). Set `LDT_REPORT_DIR`
to write elsewhere, for example to a USB stick.

Optional, for SSD power-on hours: `smartctl` from smartmontools (`brew install smartmontools`).
The app uses it when present and never installs it.

**Operator build** (no Python or Node.js needed to run it):
`sh packaging/macos/build.sh` creates `dist/laptop-diagnostic/`. It needs `requirements/dev.txt`
installed in `.venv`. It builds for the current Mac's architecture and is unsigned.

**Tests:** `.venv/bin/python -m pip install -r requirements/dev.txt`, `(cd frontend && npm ci)`,
then `sh scripts/check.sh`.

## Tested on

| Platform | Status |
|---|---|
| MacBook Air M4, macOS 15.6 (arm64) | Real scans: UI, terminal and packaged build |
| Intel Mac | Parsers partly handle it; never run on one |
| Windows, Linux (Dell, HP, Lenovo) | Not implemented; the UI says the OS is unsupported |

Sample output from the MacBook Air, serials replaced: `samples/macbook-air-m4-redacted.json`.

## What works

| Requested | On the test Mac |
|---|---|
| Maker, model, serial, part number | Yes |
| Mainboard and BIOS version | Board ID and serial; iBoot version, as Apple Silicon has no BIOS |
| CPU | Model, cores, threads. Apple publishes no base clock |
| RAM | Size, type, maker. Memory is one soldered package, so no module speed or serial |
| Storage | Model, serial, size, type, SMART status |
| Battery | Design and current capacity, health %, cycles, charge |
| Screen | Panel size and native resolution |
| Network | Wi-Fi and Bluetooth. This model has no LAN port |
| One test with a result | Optional keyboard test, written to `Tested` |

Also read: graphics, audio, microphone, webcam, touchpad, ports, Secure Boot and Activation Lock.

## What does not work

- **Windows and Linux.** The collector interface is ready; the collectors are not written.
- **Power-on hours** without `smartctl`. With it, the code is covered by unit tests but has not been
  run on real hardware.
- **Bootable USB.** Not built.
- The macOS package is unsigned, so Gatekeeper will warn if it is downloaded.
- The keyboard test cannot tell the built-in keyboard from an external one, and skips function and
  modifier keys (except Shift), which the OS can intercept.

## How values are reported

- Missing values are `""`, as in the sample. The UI says why each is missing; nothing is guessed.
- `Tested` is `Working` or `Failed` only after a check: SMART overall status, the OS battery
  condition, or the keyboard test. `TestComment` names the check. Everything else is
  `Not Applicable`, meaning detected but not tested.
- SMART `OK` is the drive's own verdict, not proof that it has no defects.
- Battery `Size` is health: current ÷ design capacity, capped at 100 % (the sample shows 100 % for
  3752/3685 mAh). Cycle count goes in `Info2`, as the sample has no field for it.
- External drives and monitors appear in the UI but not in the report.
- `UnitID`, `LotID`, `Grade` and `User` are optional operator input.
- macOS tools used: `system_profiler`, `ioreg`, `sysctl`, `diskutil` (list/info), `hidutil` (list).
  Wi-Fi is queried without network names. No admin rights are needed.

## Questions for the report's owner

1. Is `""` right for unknown values, and is `Failed` an accepted `Tested` value?
2. Where should cycle count go?
3. Is the LAN `Serial` a MAC address? It is left empty for now.
4. Should drive size be the actual (251 GB) or marketed (256 GB) capacity?

## Next steps

1. Windows collector, tested on Dell, HP and Lenovo, then Linux.
2. Bundle `smartctl` so power-on hours need no installation.
3. A bootable Linux USB, so units without a working OS can be scanned.
4. Operator-confirmed speaker, webcam and display tests.
5. Signed packages.

## Design

`backend/app`: `collectors/<os>` (OS commands and parsing) → `models` (normalized data, with the
reason any value is missing) → `services` (mapping, schema validation, report writing) → `api`.
`frontend`: React UI, with no hardware access. Each area is collected independently, so one failure
still gives a partial report. The API accepts only local hosts and origins.

Built with Claude Code (Anthropic).
