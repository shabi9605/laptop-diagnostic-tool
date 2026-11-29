"""Windows collector: fixed PowerShell/CIM queries, parsed in `parsers`."""

from __future__ import annotations

import base64
import os
from collections.abc import Callable, Sequence

from app.collectors import smartctl
from app.collectors.base import Collected, HardwareCollector, info, warn
from app.collectors.command import CommandError, Runner, parse_json, run_command
from app.collectors.windows import parsers, scripts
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

_TIMEOUT = 60.0  # the first CIM query after boot can be slow
_ADMIN_HINT = "Run as administrator to read it."


def _run(args: Sequence[str]) -> bytes:
    return run_command(args, timeout=_TIMEOUT)


def powershell_args(script: str) -> list[str]:
    """Windows PowerShell 5.1 by full path; -EncodedCommand avoids quoting problems."""
    root = os.environ.get("SystemRoot", r"C:\Windows")  # noqa: SIM112 - Windows spelling
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    return [
        rf"{root}\System32\WindowsPowerShell\v1.0\powershell.exe",
        "-NoProfile",
        "-NonInteractive",
        "-EncodedCommand",
        encoded,
    ]


class WindowsCollector(HardwareCollector):
    def __init__(
        self,
        run: Runner = _run,
        find_smartctl: Callable[[], str | None] = smartctl.find_smartctl,
        read_smart: Callable[[str, str], smartctl.SmartData] = smartctl.read_smart,
    ) -> None:
        self._run = run
        self._find_smartctl = find_smartctl
        self._read_smart = read_smart

    def _query(
        self, script: str, area: str, optional: frozenset[str] = frozenset()
    ) -> tuple[parsers.Json, list[ScanWarning]]:
        """Run one script. Failed sub-queries become warnings unless listed as optional."""
        document = parse_json(self._run(powershell_args(script)), "PowerShell")
        if not isinstance(document, dict):
            raise CommandError("PowerShell returned unreadable output")
        warnings = []
        for error in parsers.rows(document, "errors"):
            source = str(error.get("source"))
            if source in optional:
                continue
            if error.get("denied"):
                message = f"Access to {area} data ({source}) was denied. {_ADMIN_HINT}"
                warnings.append(warn(area, Availability.PERMISSION_DENIED, message))
            else:
                message = f"Windows did not supply {area} data ({source})."
                warnings.append(warn(area, Availability.UNAVAILABLE, message))
        return document, warnings

    def collect_system(self) -> Collected[SystemInfo]:
        document, warnings = self._query(scripts.SYSTEM, "system")
        return Collected(parsers.parse_system(document), warnings)

    def collect_cpu(self) -> Collected[CpuInfo]:
        document, warnings = self._query(scripts.CPU, "cpu")
        return Collected(parsers.parse_cpu(document), warnings)

    def collect_memory(self) -> Collected[MemoryInfo]:
        document, warnings = self._query(scripts.MEMORY, "memory")
        memory = parsers.parse_memory(document)
        if not memory.modules:
            warnings.append(
                warn("memory", Availability.UNAVAILABLE, "Firmware lists no memory modules.")
            )
        return Collected(memory, warnings)

    def collect_storage(self) -> Collected[list[StorageDevice]]:
        document, warnings = self._query(
            scripts.STORAGE, "storage", frozenset({"predict", "reliability"})
        )
        denied = {
            str(error.get("source"))
            for error in parsers.rows(document, "errors")
            if error.get("denied")
        }
        unhealthy = parsers.unhealthy_devices(document)
        tool = self._find_smartctl()
        drives = parsers.parse_storage(document)
        for drive in drives:
            if drive.internal is False:
                warnings.append(
                    info(
                        "storage",
                        f"External drive {drive.device} is shown but left out of the report.",
                    )
                )
                continue
            if drive.device in unhealthy:
                warnings.append(
                    warn(
                        "storage",
                        Availability.DETECTED,
                        f"Windows reports drive {drive.device} as unhealthy.",
                    )
                )
            if tool:
                known_hours = drive.power_on_hours
                smartctl.apply_smart(
                    drive, tool, f"/dev/pd{drive.device}", warnings, self._read_smart
                )
                if drive.power_on_hours.value is None and known_hours.value is not None:
                    drive.power_on_hours = known_hours
            for source, reading in (
                ("predict", drive.smart_passed),
                ("reliability", drive.power_on_hours),
            ):
                if reading.value is None and source in denied:
                    reading.status = Availability.PERMISSION_DENIED
        if any(
            drive.smart_passed.value is None or drive.power_on_hours.value is None
            for drive in drives
            if drive.internal is not False
        ):
            code = Availability.PERMISSION_DENIED if denied else Availability.UNAVAILABLE
            hint = _ADMIN_HINT if denied else "Installing smartmontools may help."
            message = f"SMART status or power-on hours could not be read. {hint}"
            warnings.append(warn("storage", code, message))
        return Collected(drives, warnings)

    def collect_batteries(self) -> Collected[list[BatteryInfo]]:
        document, warnings = self._query(scripts.BATTERY, "battery")
        batteries = parsers.parse_batteries(document)
        if not batteries:
            warnings.append(warn("battery", Availability.UNAVAILABLE, "No battery detected."))
        return Collected(batteries, warnings)

    def collect_displays(self) -> Collected[list[DisplayInfo]]:
        document, warnings = self._query(scripts.DISPLAY, "display")
        displays = parsers.parse_displays(document)
        for display in displays:
            if not display.internal:
                warnings.append(
                    info("display", "External display is shown but left out of the report.")
                )
            elif display.resolution.value is None:
                warnings.append(
                    warn("display", Availability.UNAVAILABLE, "The panel has no valid EDID.")
                )
        if not any(display.internal for display in displays):
            warnings.append(
                warn("display", Availability.UNAVAILABLE, "Built-in display not detected.")
            )
        return Collected(displays, warnings)

    def collect_network(self) -> Collected[list[NetworkAdapter]]:
        document, warnings = self._query(scripts.NETWORK, "network")
        adapters, external = parsers.parse_network(document)
        if external:
            warnings.append(info("network", "A USB network adapter is left out of the report."))
        return Collected(adapters, warnings)

    def collect_other(self) -> Collected[list[OtherComponent]]:
        document, warnings = self._query(scripts.OTHER, "other")
        warnings.append(info("other", "Windows does not list physical ports reliably."))
        return Collected(parsers.parse_other(document), warnings)
