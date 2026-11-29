"""Linux collector: sysfs, procfs and read-only tools."""

from __future__ import annotations

import re
import shutil
from collections.abc import Callable
from functools import partial
from pathlib import Path

from app.collectors import smartctl
from app.collectors.base import Collected, HardwareCollector, info, optional, warn
from app.collectors.command import (
    CommandError,
    CommandNotFound,
    CommandPermissionDenied,
    Runner,
    parse_json,
    run_command,
)
from app.collectors.edid import parse_edid
from app.collectors.linux import parsers
from app.models.hardware import (
    AdapterKind,
    Availability,
    BatteryInfo,
    CpuInfo,
    DisplayInfo,
    MemoryInfo,
    MemoryModule,
    NetworkAdapter,
    OtherCategory,
    OtherComponent,
    Reading,
    ScanWarning,
    StorageDevice,
    SystemInfo,
    found,
)
from app.services import normalization as norm

_TOOL_PATH = "/usr/sbin:/usr/bin:/sbin:/bin"
_DMI_FILES = (
    "sys_vendor",
    "product_name",
    "product_version",
    "product_sku",
    "product_serial",
    "product_uuid",
    "board_vendor",
    "board_name",
    "board_serial",
    "bios_version",
)
_ROOT_HINT = "Run with sudo to read it."


class LinuxCollector(HardwareCollector):
    """`root` is replaceable so tests can use a fake filesystem tree."""

    def __init__(
        self,
        run: Runner = run_command,
        root: Path = Path("/"),
        find_smartctl: Callable[[], str | None] = smartctl.find_smartctl,
        read_smart: Callable[[str, str], smartctl.SmartData] = smartctl.read_smart,
    ) -> None:
        self._run_command = run
        self._root = root
        self._find_smartctl = find_smartctl
        self._read_smart = read_smart

    # -- helpers -----------------------------------------------------------

    def _run(self, tool: str, *args: str) -> str:
        path = shutil.which(tool, path=_TOOL_PATH) or f"/usr/bin/{tool}"
        return self._run_command([path, *args]).decode(errors="replace")

    def _text(self, path: Path) -> str | None:
        """File content, or None when absent or unreadable."""
        try:
            return path.read_bytes().decode(errors="replace").replace("\x00", "").strip()
        except OSError:
            return None

    def _sys(self, *parts: str) -> Path:
        return self._root.joinpath("sys", *parts)

    def _proc(self, *parts: str) -> Path:
        return self._root.joinpath("proc", *parts)

    def _list(self, path: Path) -> list[Path]:
        try:
            return sorted(path.iterdir())
        except OSError:
            return []

    def _udev(self, path: Path) -> parsers.Props:
        """udev properties of a device; empty when udev does not know it."""
        try:
            device = path.resolve() if path.exists() else path
            return parsers.parse_properties(
                self._run("udevadm", "info", "-q", "property", "-p", str(device))
            )
        except CommandError:
            return {}

    # -- areas -------------------------------------------------------------

    def collect_system(self) -> Collected[SystemInfo]:
        folder = self._sys("class", "dmi", "id")
        if not folder.is_dir():
            raise CommandNotFound("this system exposes no DMI/SMBIOS data")
        dmi: parsers.Props = {}
        denied: set[str] = set()
        for name in _DMI_FILES:
            try:
                dmi[name] = (folder / name).read_text(errors="replace")
            except PermissionError:
                denied.add(name)
            except OSError:
                continue
        system = parsers.parse_system(dmi, self._sys("firmware", "efi").is_dir())
        warnings = []
        if denied:
            fields = {
                "product_serial": system.serial,
                "product_uuid": system.uuid,
                "board_serial": system.board_serial,
            }
            for name in denied & fields.keys():
                fields[name].status = Availability.PERMISSION_DENIED
            warnings.append(
                warn(
                    "system",
                    Availability.PERMISSION_DENIED,
                    f"Serial numbers and UUID are readable only by root. {_ROOT_HINT}",
                )
            )
        system.memory_slots = self._memory(warnings=[])[1]
        return Collected(system, warnings)

    def collect_cpu(self) -> Collected[CpuInfo]:
        cpuinfo = self._text(self._proc("cpuinfo")) or ""
        frequency = self._sys("devices", "system", "cpu", "cpu0", "cpufreq", "base_frequency")
        return Collected(parsers.parse_cpu(cpuinfo, self._text(frequency)))

    def _memory(self, warnings: list[ScanWarning]) -> tuple[list[MemoryModule], Reading[int]]:
        """Modules and slot count: udev first (no root), then dmidecode."""
        modules, slots = parsers.parse_udev_memory(
            self._udev(self._sys("devices", "virtual", "dmi", "id"))
        )
        if not modules:
            try:
                modules, slots = parsers.parse_dmidecode_memory(
                    self._run("dmidecode", "-t", "16", "-t", "17")
                )
            except CommandPermissionDenied:
                warnings.append(
                    warn(
                        "memory",
                        Availability.PERMISSION_DENIED,
                        f"Memory module details are readable only by root. {_ROOT_HINT}",
                    )
                )
            except CommandError as exc:
                warnings.append(warn("memory", exc.availability, str(exc)))
        return modules, found(slots, "smbios")

    def collect_memory(self) -> Collected[MemoryInfo]:
        warnings: list[ScanWarning] = []
        modules, _ = self._memory(warnings)
        total = parsers.parse_mem_total(self._text(self._proc("meminfo")) or "")
        if not modules:
            if not warnings:
                warnings.append(
                    warn("memory", Availability.UNAVAILABLE, "Firmware lists no memory modules.")
                )
            warnings.append(
                info("memory", "Total memory is what the OS can use, not the installed size.")
            )
        return Collected(parsers.memory_info(modules, total), warnings)

    def collect_storage(self) -> Collected[list[StorageDevice]]:
        warnings: list[ScanWarning] = []
        columns = "NAME,MODEL,SERIAL,SIZE,ROTA,TRAN,TYPE"
        document = parse_json(self._run("lsblk", "-J", "-b", "-d", "-o", columns).encode(), "lsblk")
        tool = self._find_smartctl()
        drives = []
        for block in document.get("blockdevices", []):
            if not parsers.is_physical_disk(block):
                continue
            name = str(block["name"])
            mmc_type = self._text(self._sys("block", name, "device", "type"))
            drive = parsers.parse_drive(block, mmc_type)
            drives.append(drive)
            if drive.internal is False:
                warnings.append(
                    info("storage", f"External drive {name} is shown but left out of the report.")
                )
            elif tool:
                smartctl.apply_smart(drive, tool, f"/dev/{name}", warnings, self._read_smart)
            else:
                drive.power_on_hours.status = Availability.UNSUPPORTED
                drive.smart_passed.status = Availability.UNSUPPORTED
        if not tool:
            warnings.append(
                warn(
                    "storage",
                    Availability.UNSUPPORTED,
                    "SMART status and power-on hours need smartctl (smartmontools), "
                    "which is not installed.",
                )
            )
        return Collected(drives, warnings)

    def collect_batteries(self) -> Collected[list[BatteryInfo]]:
        batteries = []
        for folder in self._list(self._sys("class", "power_supply")):
            # scope "Device" is a mouse or headset battery.
            if self._text(folder / "type") != "Battery" or self._text(folder / "scope") == "Device":
                continue
            names = (
                "manufacturer",
                "model_name",
                "serial_number",
                "capacity",
                "cycle_count",
                "charge_full_design",
                "charge_full",
                "energy_full_design",
                "energy_full",
            )
            values = {n: v for n in names if (v := self._text(folder / n)) is not None}
            batteries.append(parsers.parse_battery(values))
        warnings = []
        if not batteries:
            warnings.append(warn("battery", Availability.UNAVAILABLE, "No battery detected."))
        return Collected(batteries, warnings)

    def collect_displays(self) -> Collected[list[DisplayInfo]]:
        warnings: list[ScanWarning] = []
        displays = []
        for folder in self._list(self._sys("class", "drm")):
            match = re.fullmatch(r"card\d+-(.+)-\d+", folder.name)
            if not match or self._text(folder / "status") != "connected":
                continue
            internal = match[1] in {"eDP", "LVDS", "DSI"}
            try:
                data = (folder / "edid").read_bytes()
            except OSError:
                data = b""
            display = parse_edid(data, internal)
            if display is None:
                display = DisplayInfo(internal=internal)
                warnings.append(
                    warn("display", Availability.UNAVAILABLE, f"No valid EDID for {match[1]}.")
                )
            if not internal:
                warnings.append(
                    info("display", "External display is shown but left out of the report.")
                )
            displays.append(display)
        if not any(display.internal for display in displays):
            warnings.append(
                warn("display", Availability.UNAVAILABLE, "Built-in display not detected.")
            )
        return Collected(displays, warnings)

    def collect_network(self) -> Collected[list[NetworkAdapter]]:
        warnings: list[ScanWarning] = []
        adapters = []
        for folder in self._list(self._sys("class", "net")):
            if not (folder / "device").exists():  # lo, bridges, VPNs
                continue
            props = self._udev(folder)
            if (folder / "wireless").exists() or (folder / "phy80211").exists():
                listing = optional("network", partial(self._run, "iw", "list"), "", warnings)
                generation = norm.wifi_generation_from_iw(listing)
                adapters.append(parsers.network_adapter(AdapterKind.WIFI, props, generation))
            elif self._text(folder / "type") == "1" and props.get("ID_BUS") == "usb":
                warnings.append(info("network", "A USB network adapter is left out of the report."))
            elif self._text(folder / "type") == "1":
                modes = optional(
                    "network", partial(self._run, "ethtool", folder.name), "", warnings
                )
                speed = parsers.parse_ethtool_speed(modes)
                adapters.append(parsers.network_adapter(AdapterKind.LAN, props, speed))
        for folder in self._list(self._sys("class", "bluetooth")):
            if re.fullmatch(r"hci\d+", folder.name):
                props = self._udev(folder / "device")
                adapters.append(parsers.network_adapter(AdapterKind.BLUETOOTH, props, None))
        for kind in AdapterKind:
            if not any(adapter.kind == kind for adapter in adapters):
                warnings.append(info("network", f"No {kind.value} adapter detected."))
        return Collected(adapters, warnings)

    def collect_other(self) -> Collected[list[OtherComponent]]:
        components = [
            *self._graphics(),
            *self._audio(),
            *self._cameras(),
            *parsers.parse_input_devices(self._text(self._proc("bus", "input", "devices")) or ""),
            *self._ports(),
            *self._tpm(),
        ]
        note = info("other", "Linux lists only USB-C ports; USB-A, HDMI and others are not read.")
        return Collected(components, [note])

    def _graphics(self) -> list[OtherComponent]:
        result = []
        for folder in self._list(self._sys("bus", "pci", "devices")):
            if (self._text(folder / "class") or "").startswith("0x03"):
                maker, model = parsers.udev_identity(self._udev(folder))
                result.append(
                    OtherComponent(
                        category=OtherCategory.VIDEO,
                        manufacturer=found(maker, "udev"),
                        model=found(model, "udev"),
                    )
                )
        return result

    def _audio(self) -> list[OtherComponent]:
        builtin: dict[int, Path] = {}
        for folder in self._list(self._proc("asound")):
            match = re.fullmatch(r"card(\d+)", folder.name)
            if match and not (folder / "usbid").exists():  # usbid marks USB headsets
                builtin[int(match[1])] = folder
        codecs = [
            text
            for folder in builtin.values()
            for path in self._list(folder)
            if path.name.startswith("codec#") and (text := self._text(path))
        ]
        recording = parsers.capture_cards(self._text(self._proc("asound", "pcm")) or "")
        return parsers.parse_audio(codecs, recording & builtin.keys())

    def _cameras(self) -> list[OtherComponent]:
        result = []
        for folder in self._list(self._sys("class", "video4linux")):
            # One camera has several nodes; index 0 is the capture node.
            if self._text(folder / "index") != "0":
                continue
            # The USB device is the parent of the interface that `device` points to.
            usb = (folder / "device").resolve().parent
            if self._text(usb / "removable") == "removable":
                continue
            name = self._text(folder / "name")
            result.append(
                OtherComponent(category=OtherCategory.WEBCAM, model=found(name, "video4linux"))
            )
        return result

    def _ports(self) -> list[OtherComponent]:
        folders = self._list(self._sys("class", "typec"))
        count = sum(bool(re.fullmatch(r"port\d+", folder.name)) for folder in folders)
        if not count:
            return []
        return [OtherComponent(category=OtherCategory.PORT, count=count, info1="USB-C")]

    def _tpm(self) -> list[OtherComponent]:
        version = self._text(self._sys("class", "tpm", "tpm0", "tpm_version_major"))
        if not version:
            return []
        return [
            OtherComponent(
                category=OtherCategory.SECURITY,
                manufacturer=found("TPM", "sysfs"),
                model=found(f"Version: {version}", "sysfs"),
            )
        ]
