# Laptop Diagnostic (proof of concept)

Reads a laptop's hardware and writes one JSON report in the Aiken shape
(`aiken-report-sample.json`, without `Erasure`). Read-only: the only file it writes is the report.

**Where it runs:** on the laptop being inspected, as a program started on it. Battery, SMART and
panel data are local to the machine, and reading them over the network would need credentials,
remote access and firewall changes on every unit. The UI is a local web page served on `127.0.0.1`.

## Which method to use

| Method | Needs on the laptop | Use it for |
|---|---|---|
| **A. Standalone package** | Nothing. No Python, Node.js or internet | Normal work: operators scanning laptops |
| **B. Terminal only** (`--scan-once`) | Same as A | Scripts, admin scans, or when no browser is usable |
| **C. From source** | Python 3.12+; Node.js 22+ and internet on the first run | Developing or reviewing the code |

The OS is detected automatically. Each package runs only on its own OS and processor:

| Laptop | Package |
|---|---|
| Windows 10/11, Intel or AMD | `laptop-diagnostic-windows-x64.zip` |
| Linux, Intel or AMD | `laptop-diagnostic-linux-x64.tar.gz` |
| Mac with Apple Silicon (M1 or later) | `laptop-diagnostic-macos-arm64.tar.gz` |
| Mac with Intel | `laptop-diagnostic-macos-x64.tar.gz` |

**Get them:** GitHub → **Actions** → latest **CI** run → **Artifacts**. This needs a GitHub login, and
files expire after 30 days. GitHub wraps each one in a `.zip`; extract that first.

### A. Standalone package

Format a USB stick as **exFAT**, extract the packages to it once (one folder per OS), and carry it
from laptop to laptop.

| OS | Start it |
|---|---|
| Windows | Open the folder and run `laptop-diagnostic.exe`. If SmartScreen appears: **More info → Run anyway**. For SMART and power-on hours: right-click → **Run as administrator** |
| macOS | In Terminal, in the folder: `./laptop-diagnostic`. If macOS blocks it: `xattr -dr com.apple.quarantine .` in that folder, then again |
| Linux | In a terminal, in the folder: `./laptop-diagnostic`. If it is not executable: copy the folder to `/tmp` and run it there |

The browser opens; click **Start diagnostic**. Press Ctrl+C in the terminal window to stop the app.

Reports are saved in `reports/` next to the program, so they stay on the stick. If the stick is
read-only they go to `LaptopDiagnostic/reports` in the user's home folder. The start screen shows
the location, and `LDT_REPORT_DIR` overrides it.

### B. Terminal only

```sh
./laptop-diagnostic --scan-once         # macOS, Linux
sudo ./laptop-diagnostic --scan-once    # Linux, for serials, SMART and power-on hours
laptop-diagnostic.exe --scan-once       # Windows
```

It prints warnings and the report path. Exit code: 0 saved, 1 failed, 2 unsupported OS.

### C. From source

```sh
sh scripts/run.sh                                           # macOS, Linux
powershell -ExecutionPolicy Bypass -File scripts\run.ps1    # Windows
```

Both accept `--scan-once`. Reports go to `reports/` in the project. Tests:
`.venv/bin/python -m pip install -r requirements/dev.txt`, `(cd frontend && npm ci)`, then
`sh scripts/check.sh`. To build a package for the current OS, build the UI and run
`packaging/build.py` with the `.venv` Python.

## Scenarios

| Situation | What to do |
|---|---|
| No Python or other software installed | Method A |
| No internet | Methods A and B work offline |
| No admin password | Scan normally. Only the values in the next table are missing |
| Serial numbers missing on Linux | Method B with `sudo` |
| Keyboard test and root values together on Linux | `sudo ./laptop-diagnostic --no-browser`, then open the printed address |
| Broken screen | Use an external monitor. It is not reported as the laptop's panel |
| Browser does not open | Open the address printed in the terminal, or use method B |
| Several drives, RAM modules or adapters | Each gets its own entry |
| One component cannot be read | The rest is still reported, with a warning |
| Locked user account | Not possible: the program must be started by a signed-in user |
| No OS, or a wiped drive (Intel/AMD PC) | Not supported yet. *Untested idea:* start a ready-made Linux live USB without installing it, then use the Linux package from a second stick with `sudo` |
| No OS on an Apple Silicon Mac | Not possible: it needs macOS to start |
| Windows on ARM, Linux on ARM, ChromeOS | No package |
| Windows in S mode, or managed devices that block unknown programs | Windows will refuse to run it |
| Many laptops | One stick works for all: every scan gets its own file name |

Values that need more rights:

| OS | Needs elevation | How |
|---|---|---|
| macOS | Nothing | |
| Linux | Serial numbers, UUID, SMART, power-on hours | `sudo` |
| Windows | SMART, power-on hours | Run as administrator |

Optional tools, used when present and never installed: `smartctl` (smartmontools) for power-on
hours on macOS and for SMART and power-on hours on Linux; `iw` and `ethtool` for Wi-Fi generation
and LAN speed on Linux.

## Tested on

| Platform | Status |
|---|---|
| MacBook Air M4, macOS 15.6 (arm64) | Real scans: UI, terminal and packaged build |
| Linux x64 (Dell, HP, Lenovo and others) | Builds and scans on a CI virtual machine, and in a container with no Python. **Not tested on a real laptop** |
| Windows x64 (same makers) | Builds and scans on a CI virtual machine, without Python on the PATH. **Not tested on a real laptop** |
| Intel Mac | Builds and scans on a CI machine. **Not tested on a real laptop** |

Virtual machines have no battery, panel or SMART, and CI checks that a valid report is written, not
that its values are right. Windows and Linux parsing is unit-tested with hand-written data. The UI
shows a caution on every platform except the first. Run as administrator (Windows) and `sudo`
(Linux) have not been tried on a laptop.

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
