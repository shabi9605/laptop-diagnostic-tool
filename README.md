# Laptop Diagnostic (proof of concept)

Reads a laptop's hardware and writes one JSON report in the Aiken shape
(`aiken-report-sample.json`, without `Erasure`). Read-only: the only file it writes is the report.

**Where it runs:** on the laptop being inspected, as a program started on it. Battery, SMART and
panel data are local to the machine, and reading them over the network would need credentials,
remote access and firewall changes on every unit. The UI is a local web page served on `127.0.0.1`.

## Run it

Needs Python 3.12+, and Node.js 22+ the first time to build the UI. The OS is detected
automatically.

```sh
# macOS and Linux
sh scripts/run.sh                # opens the UI; click "Start diagnostic"
sh scripts/run.sh --scan-once    # no UI: scan, save the report, print its path

# Windows
powershell -ExecutionPolicy Bypass -File scripts\run.ps1
```

Some values need more rights; without them the rest of the scan still completes:

| OS | Needs elevation | How |
|---|---|---|
| macOS | Nothing | |
| Linux | Serial numbers, UUID, SMART, power-on hours | Run once normally, then `sudo sh scripts/run.sh --scan-once` |
| Windows | SMART, power-on hours | Start PowerShell as administrator |

Reports go to `reports/` (`~/LaptopDiagnostic/reports` in the packaged build). Set `LDT_REPORT_DIR`
to write elsewhere, for example to a USB stick.

Optional: `smartctl` from smartmontools, for power-on hours on macOS and for SMART status and
power-on hours on Linux. `iw` and `ethtool` add Wi-Fi generation and LAN speed on Linux. The app
uses these tools when present and never installs them.

**Operator build** (no Python or Node.js needed to run it): install `requirements/dev.txt` in
`.venv`, build the UI, then run `packaging/build.py` with the `.venv` Python. It creates
`dist/laptop-diagnostic/` for the current OS and architecture only, unsigned.

**Tests:** `.venv/bin/python -m pip install -r requirements/dev.txt`, `(cd frontend && npm ci)`,
then `sh scripts/check.sh`.

## Tested on

| Platform | Status |
|---|---|
| MacBook Air M4, macOS 15.6 (arm64) | Real scans: UI, terminal and packaged build |
| Linux (Dell, HP, Lenovo and others) | Written, **not tested on a real laptop**. Runs in a container without errors; parsing is unit-tested with hand-written data |
| Windows 10/11 (same makers) | Written, **never run on Windows**. Queries were syntax-checked and run against stubs in PowerShell 7 on Linux; parsing is unit-tested with hand-written data |
| Intel Mac | Parsers partly handle it; never run on one |

The UI shows a caution on every platform except the first.
`.github/workflows/ci.yml` runs the tests and a real scan on Windows, Linux and macOS virtual
machines. These have no battery, panel or SMART, so it does not replace testing on laptops.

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

## What each collector reads

| | macOS | Linux | Windows |
|---|---|---|---|
| System, board, BIOS | Yes | Yes | Yes |
| CPU | Yes | Yes | Yes |
| RAM per module | Intel only | Yes | Yes |
| Drives | Yes | Yes | Yes |
| SMART status | Yes | With `smartctl` | Yes (administrator) |
| Power-on hours | With `smartctl` | With `smartctl` | Yes (administrator) |
| Battery capacity, health | mAh | mAh or mWh, as the firmware reports | mWh |
| Battery cycles | Yes | If the firmware counts them | If the firmware counts them |
| Screen | Yes | EDID | EDID |
| Wi-Fi, Bluetooth, LAN | Yes | Yes | Yes |
| Ports | Yes (Apple Silicon) | USB-C only | No |
| Security chip | Secure Enclave | TPM | TPM |

## What does not work

- **Real-device proof beyond the test Mac.** Expect fixes when Windows and Linux first meet hardware.
- **Power-on hours on the Mac** need `smartctl`; that path has not been run on real hardware.
- **Windows licence (COA)** is not read: its serial would be the customer's product key.
- **Bootable USB.** Not built.
- Packages are unsigned, so macOS and Windows will warn if they are downloaded.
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
- External drives and monitors appear in the UI but not in the report. USB network adapters are
  left out of both, with a note.
- A cycle count of 0 on Windows and Linux is treated as unknown: many firmwares do not count.
- Windows `Healthy` is not treated as SMART OK: it is also the default when no data exists.
- `UnitID`, `LotID`, `Grade` and `User` are not hardware facts, so they stay empty. The local API
  accepts them when a scan is started, ready for an inventory system; the UI does not ask for them.
- Sources, all read-only: macOS `system_profiler`, `ioreg`, `sysctl`, `diskutil`, `hidutil`; Linux
  `/sys`, `/proc`, `lsblk`, `udevadm`, `dmidecode`, `iw`, `ethtool`; Windows PowerShell CIM queries
  and `netsh wlan show drivers`. No Wi-Fi network names are read.

## Questions for the report's owner

1. Is `""` right for unknown values, and is `Failed` an accepted `Tested` value?
2. Where should cycle count go?
3. Is the LAN `Serial` a MAC address? It is left empty for now.
4. Is mWh accepted for battery capacity? Windows and many Linux laptops do not report mAh.
5. Should drive size be the actual (251 GB) or marketed (256 GB) capacity?

## Next steps

1. Test Windows and Linux on real Dell, HP and Lenovo laptops and fix what differs.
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
