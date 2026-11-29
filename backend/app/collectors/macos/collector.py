"""macOS collector: runs read-only system tools and hands output to the parsers."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from functools import partial

from app.collectors import smartctl
from app.collectors.base import Collected, HardwareCollector, info, optional, warn
from app.collectors.command import CommandError, Runner, parse_json, parse_plist, run_command
from app.collectors.macos import parsers
from app.collectors.macos.display_size import read_display_sizes
from app.models.hardware import (
    Availability,
    BatteryInfo,
    CpuInfo,
    DisplayInfo,
    MemoryInfo,
    NetworkAdapter,
    OtherComponent,
    ScanWarning,
    StorageDevice,
    SystemInfo,
)
from app.services.normalization import positive_int

logger = logging.getLogger(__name__)

SYSTEM_PROFILER = "/usr/sbin/system_profiler"
IOREG = "/usr/sbin/ioreg"
SYSCTL = "/usr/sbin/sysctl"
DISKUTIL = "/usr/sbin/diskutil"
HIDUTIL = "/usr/bin/hidutil"

_SYSCTL_KEYS = (
    "machdep.cpu.brand_string",
    "hw.physicalcpu",
    "hw.logicalcpu",
    "hw.cpufrequency",
    "hw.nperflevels",
    "hw.perflevel0.name",
    "hw.perflevel0.physicalcpu",
    "hw.perflevel1.name",
    "hw.perflevel1.physicalcpu",
    "hw.memsize",
)

_EMPTY: parsers.Json = {}


class MacOSCollector(HardwareCollector):
    def __init__(
        self,
        run: Runner = run_command,
        display_sizes: Callable[[], dict[tuple[int, int], float]] = read_display_sizes,
        find_smartctl: Callable[[], str | None] = smartctl.find_smartctl,
        read_smart: Callable[[str, str], smartctl.SmartData] = smartctl.read_smart,
    ) -> None:
        self._run = run
        self._display_sizes = display_sizes
        self._find_smartctl = find_smartctl
        self._read_smart = read_smart

    # -- command helpers ---------------------------------------------------

    def _profile(self, *data_types: str) -> parsers.Json:
        # Hardware serials need the default level; for Wi-Fi, "mini" omits network names.
        level = "mini" if "SPAirPortDataType" in data_types else "full"
        output = self._run([SYSTEM_PROFILER, "-json", "-detailLevel", level, *data_types])
        document = parse_json(output, "system_profiler")
        return document if isinstance(document, dict) else {}

    def _ioreg(self, io_class: str) -> parsers.Json:
        output = self._run([IOREG, "-a", "-r", "-c", io_class, "-d", "1"])
        document = parse_plist(output, "ioreg")
        return document[0] if isinstance(document, list) and document else {}

    def _sysctl(self) -> dict[str, str]:
        # sysctl exits 1 when any one key is unknown (they differ per Mac) -> query singly.
        values: dict[str, str] = {}
        for key in _SYSCTL_KEYS:
            try:
                values |= parsers.parse_sysctl(self._run([SYSCTL, key]))
            except CommandError:
                logger.debug("sysctl key unavailable: %s", key)
        return values

    # -- areas -------------------------------------------------------------

    def collect_system(self) -> Collected[SystemInfo]:
        warnings: list[ScanWarning] = []
        hardware = parsers.first(
            parsers.items(self._profile("SPHardwareDataType"), "SPHardwareDataType")
        )
        expert = optional("system", lambda: self._ioreg("IOPlatformExpertDevice"), _EMPTY, warnings)
        system = parsers.parse_system(hardware, expert)
        if hardware.get("chip_type"):
            warnings.append(
                info("system", "Apple Silicon has no BIOS/UEFI; the iBoot version is reported.")
            )
        return Collected(system, warnings)

    def collect_cpu(self) -> Collected[CpuInfo]:
        cpu = parsers.parse_cpu(self._sysctl())
        warnings = []
        if cpu.base_speed_hz.value is None and cpu.vendor.value == "Apple":
            cpu.base_speed_hz.status = Availability.UNSUPPORTED
            warnings.append(info("cpu", "Apple Silicon does not publish a base clock speed."))
        return Collected(cpu, warnings)

    def collect_memory(self) -> Collected[MemoryInfo]:
        total = positive_int(self._sysctl().get("hw.memsize"))
        memory = parsers.parse_memory(self._profile("SPMemoryDataType"), total)
        warnings = []
        if any(module.soldered for module in memory.modules):
            for module in memory.modules:
                for reading in (module.speed_mhz, module.part_number, module.serial, module.slot):
                    reading.status = Availability.UNSUPPORTED
            warnings.append(
                info(
                    "memory",
                    "Unified memory is part of the chip package: macOS exposes no "
                    "per-module speed, part number or serial.",
                )
            )
        elif not memory.modules:
            warnings.append(warn("memory", Availability.UNAVAILABLE, "No memory modules listed."))
        return Collected(memory, warnings)

    def collect_storage(self) -> Collected[list[StorageDevice]]:
        warnings: list[ScanWarning] = []
        listing = parse_plist(self._run([DISKUTIL, "list", "-plist", "physical"]), "diskutil")
        profiles = parsers.profiler_drives(
            optional(
                "storage",
                lambda: self._profile("SPNVMeDataType", "SPSerialATADataType"),
                _EMPTY,
                warnings,
            )
        )
        tool = self._find_smartctl()
        drives: list[StorageDevice] = []
        for name in listing.get("WholeDisks", []) if isinstance(listing, dict) else []:
            details = optional("storage", partial(self._disk_info, name), None, warnings)
            if details is None:
                continue
            drive = parsers.parse_drive(details, profiles.get(name))
            if drive.internal is False:
                warnings.append(
                    info("storage", f"External drive {name} is shown but left out of the report.")
                )
            elif tool:
                smartctl.apply_smart(
                    drive, tool, f"/dev/{drive.device}", warnings, self._read_smart
                )
            else:
                drive.power_on_hours.status = Availability.UNSUPPORTED
            drives.append(drive)
        if not tool:
            warnings.append(smartctl.missing_smartctl())
        return Collected(drives, warnings)

    def _disk_info(self, name: str) -> parsers.Json:
        document = parse_plist(self._run([DISKUTIL, "info", "-plist", name]), "diskutil")
        return document if isinstance(document, dict) else {}

    def collect_batteries(self) -> Collected[list[BatteryInfo]]:
        warnings: list[ScanWarning] = []
        registry = self._ioreg("AppleSmartBattery")
        document = optional("battery", lambda: self._profile("SPPowerDataType"), _EMPTY, warnings)
        power = next(
            (
                entry
                for entry in parsers.items(document, "SPPowerDataType")
                if entry.get("_name") == "spbattery_information"
            ),
            {},
        )
        battery = parsers.parse_battery(registry, power)
        if battery is None:
            warnings.append(warn("battery", Availability.UNAVAILABLE, "No battery detected."))
        return Collected([battery] if battery else [], warnings)

    def collect_displays(self) -> Collected[list[DisplayInfo]]:
        warnings: list[ScanWarning] = []
        document = self._profile("SPDisplaysDataType")
        try:
            sizes = self._display_sizes()
        except (OSError, AttributeError):
            sizes = {}
        displays = parsers.parse_displays(document, sizes)
        for display in displays:
            if display.internal and display.diagonal_inches.value is None:
                warnings.append(
                    warn("display", Availability.UNAVAILABLE, "Physical panel size not exposed.")
                )
            if display.internal is not True:
                warnings.append(
                    info("display", "External display is shown but left out of the report.")
                )
        if not any(display.internal for display in displays):
            warnings.append(
                warn("display", Availability.UNAVAILABLE, "Built-in display not detected.")
            )
        return Collected(displays, warnings)

    def collect_network(self) -> Collected[list[NetworkAdapter]]:
        warnings: list[ScanWarning] = []
        document: parsers.Json = {}
        for data_type in ("SPAirPortDataType", "SPBluetoothDataType", "SPEthernetDataType"):
            document |= optional("network", partial(self._profile, data_type), _EMPTY, warnings)
        adapters = parsers.parse_network(document)
        if not any(adapter.kind == "LAN" for adapter in adapters) and not warnings:
            warnings.append(info("network", "No Ethernet (LAN) controller detected."))
        return Collected(adapters, warnings)

    def collect_other(self) -> Collected[list[OtherComponent]]:
        warnings: list[ScanWarning] = []
        media = optional(
            "other",
            lambda: self._profile("SPDisplaysDataType", "SPAudioDataType", "SPCameraDataType"),
            _EMPTY,
            warnings,
        )
        components = parsers.parse_multimedia(media)
        components += optional(
            "other", lambda: parsers.parse_input_devices(self._hid_records()), [], warnings
        )
        components += optional("other", self._ports, [], warnings)
        components += optional("other", self._security, [], warnings)
        return Collected(components, warnings)

    def _hid_records(self) -> list[parsers.Json]:
        records = []
        for line in self._run([HIDUTIL, "list", "-n"]).decode(errors="replace").splitlines():
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if isinstance(record, dict):
                records.append(record)
        return records

    def _ports(self) -> list[OtherComponent]:
        # -l is deliberately absent: only node names are read, not properties.
        listing = self._run([IOREG, "-w", "0"]).decode(errors="replace")
        return parsers.parse_ports(listing)

    def _security(self) -> list[OtherComponent]:
        document = self._profile("SPHardwareDataType", "SPiBridgeDataType")
        return parsers.parse_security(
            parsers.first(parsers.items(document, "SPHardwareDataType")),
            parsers.first(parsers.items(document, "SPiBridgeDataType")),
            bool(self._ioreg("AppleSEPManager")),
        )
