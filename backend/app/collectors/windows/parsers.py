"""Pure functions: PowerShell JSON -> normalized models."""

from __future__ import annotations

import base64
import binascii
import re
from typing import Any

from app.collectors.edid import parse_edid
from app.models.hardware import (
    AdapterKind,
    BatteryInfo,
    CpuInfo,
    DisplayInfo,
    MemoryInfo,
    MemoryModule,
    NetworkAdapter,
    OtherCategory,
    OtherComponent,
    StorageDevice,
    SystemInfo,
    found,
)
from app.services import normalization as norm

type Json = dict[str, Any]

# SMBIOS memory device types (DSP0134).
_MEMORY_TYPES = {
    20: "DDR", 21: "DDR2", 24: "DDR3", 26: "DDR4", 27: "LPDDR", 28: "LPDDR2", 29: "LPDDR3",
    30: "LPDDR4", 34: "DDR5", 35: "LPDDR5",
}  # fmt: skip
_FORM_FACTORS = {8: "DIMM", 12: "SODIMM"}
# MSFT_PhysicalDisk.BusType / MediaType / HealthStatus.
_BUS_ATA, _BUS_USB, _BUS_SATA, _BUS_SD, _BUS_MMC = 3, 7, 11, 12, 13
_BUS_VIRTUAL, _BUS_NVME = {14, 15, 16}, 17
_MEDIA_HDD, _MEDIA_SSD = 3, 4
_INTERNAL = {_BUS_ATA: True, _BUS_SATA: True, _BUS_MMC: True, _BUS_NVME: True,
             _BUS_USB: False, _BUS_SD: False}  # fmt: skip
HEALTH_UNHEALTHY = 2
# D3DKMDT_VIDEO_OUTPUT_TECHNOLOGY: LVDS, embedded DisplayPort, embedded UDI, internal.
_INTERNAL_OUTPUTS = {6, 11, 13, 0x80000000, -0x80000000}
_NDIS_WIFI, _NDIS_ETHERNET = 9, 14
_CAPACITY_RELATIVE = 0x40000000
# Windows may show the NVMe EUI-64 here, which is not the drive's serial number.
_EUI64 = re.compile(r"([0-9A-F]{4}_){3,7}[0-9A-F]{4}\.?", re.IGNORECASE)


def rows(document: Json, key: str) -> list[Json]:
    """A result list. PowerShell 5.1 may wrap arrays as {"value": [...], "Count": n}."""
    value = document.get(key)
    if isinstance(value, dict) and set(value) == {"value", "Count"}:
        value = value["value"]
    if isinstance(value, dict):
        value = [value]
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def first(document: Json, key: str) -> Json:
    entries = rows(document, key)
    return entries[0] if entries else {}


def parse_system(doc: Json) -> SystemInfo:
    computer, product = first(doc, "computer"), first(doc, "product")
    bios, board = first(doc, "bios"), first(doc, "board")
    maker = norm.short_maker(computer.get("Manufacturer"))
    model, part = norm.system_model(
        maker, computer.get("Model"), product.get("Version"), computer.get("SystemSKUNumber")
    )
    version = norm.clean_text(bios.get("SMBIOSBIOSVersion"))
    prefix = {"uefi": "UEFI", "legacy": "BIOS"}.get(str(doc.get("firmware")).lower(), "")
    slots = sum(norm.positive_int(r.get("MemoryDevices")) or 0 for r in rows(doc, "slots"))
    return SystemInfo(
        manufacturer=found(maker, "Win32_ComputerSystem"),
        model=found(model, "Win32_ComputerSystem"),
        serial=found(
            norm.clean_text(bios.get("SerialNumber"))
            or norm.clean_text(product.get("IdentifyingNumber")),
            "Win32_BIOS",
        ),
        part_number=found(part, "Win32_ComputerSystem"),
        uuid=found(norm.clean_text(product.get("UUID")), "Win32_ComputerSystemProduct"),
        board_manufacturer=found(norm.short_maker(board.get("Manufacturer")), "Win32_BaseBoard"),
        board_model=found(norm.clean_text(board.get("Product")), "Win32_BaseBoard"),
        board_serial=found(norm.clean_text(board.get("SerialNumber")), "Win32_BaseBoard"),
        firmware=found(f"{prefix} {version}".strip() if version else None, "Win32_BIOS"),
        memory_slots=found(slots or None, "Win32_PhysicalMemoryArray"),
    )


def parse_cpu(doc: Json) -> CpuInfo:
    src = "Win32_Processor"
    cpu = first(doc, "cpu")
    vendor = norm.short_maker(cpu.get("Manufacturer"))
    model = norm.clean_cpu_name(cpu.get("Name"), vendor)
    mhz = norm.positive_int(cpu.get("MaxClockSpeed"))
    speed = norm.base_speed_from_name(cpu.get("Name")) or (mhz * 1_000_000 if mhz else None)
    return CpuInfo(
        vendor=found(vendor, src),
        model=found(model, src),
        physical_cores=found(norm.positive_int(cpu.get("NumberOfCores")), src),
        logical_cores=found(norm.positive_int(cpu.get("NumberOfLogicalProcessors")), src),
        base_speed_hz=found(speed, src),
        generation=found(norm.intel_generation(model), "model name"),
    )


def parse_memory(doc: Json) -> MemoryInfo:
    src = "Win32_PhysicalMemory"
    modules = []
    for row in rows(doc, "modules"):
        size = norm.positive_int(row.get("Capacity"))
        if size is None:
            continue
        kind = _MEMORY_TYPES.get(norm.positive_int(row.get("SMBIOSMemoryType")) or 0, "")
        form = _FORM_FACTORS.get(norm.positive_int(row.get("FormFactor")) or 0, "")
        speed = norm.positive_int(row.get("ConfiguredClockSpeed")) or norm.positive_int(
            row.get("Speed")
        )
        modules.append(
            MemoryModule(
                size_bytes=found(size, src),
                memory_type=found(f"{kind} {form}".strip() or None, src),
                speed_mhz=found(speed, src),
                manufacturer=found(norm.short_maker(row.get("Manufacturer")), src),
                part_number=found(norm.clean_text(row.get("PartNumber")), src),
                serial=found(norm.clean_text(row.get("SerialNumber")), src),
                slot=found(norm.clean_text(row.get("DeviceLocator")), src),
            )
        )
    installed = sum(m.size_bytes.value or 0 for m in modules)
    os_total = norm.positive_int(first(doc, "computer").get("TotalPhysicalMemory"))
    return MemoryInfo(total_bytes=found(installed or os_total, src), modules=modules)


def parse_storage(doc: Json) -> list[StorageDevice]:
    src = "MSFT_PhysicalDisk"
    instance_by_index = {
        str(r.get("Index")): str(r.get("PNPDeviceID") or "").lower() for r in rows(doc, "drives")
    }
    failing = {
        re.sub(r"_\d+$", "", str(r.get("InstanceName") or "")).lower(): r.get("PredictFailure")
        for r in rows(doc, "predict")
    }
    hours = {str(r.get("DeviceId")): r.get("PowerOnHours") for r in rows(doc, "reliability")}
    drives = []
    for row in rows(doc, "disks"):
        bus, media = row.get("Bus"), row.get("Media")
        if bus in _BUS_VIRTUAL:
            continue
        index = str(row.get("DeviceId"))
        model = norm.clean_text(row.get("Model")) or norm.clean_text(row.get("FriendlyName"))
        vendor, _ = norm.split_maker(model)
        predicted = failing.get(instance_by_index.get(index) or "-")
        powered = hours.get(index)
        drives.append(
            StorageDevice(
                device=index,
                model=found(model, src),
                vendor=found(vendor, "model string"),
                serial=found(_drive_serial(row), src),
                size_bytes=found(norm.positive_int(row.get("Size")), src),
                media_type=found(_media_type(bus, media), src),
                # HealthStatus "Healthy" is also the default without data, so it is not SMART.
                smart_passed=found(
                    not predicted if isinstance(predicted, bool) else None,
                    "MSStorageDriver_FailurePredictStatus",
                ),
                # Windows returns 0 when the drive gives no counter.
                power_on_hours=found(norm.positive_int(powered), "MSFT_StorageReliabilityCounter"),
                internal=_INTERNAL.get(bus) if isinstance(bus, int) else None,
            )
        )
    return drives


def _drive_serial(row: Json) -> str | None:
    for key in ("AdapterSerialNumber", "SerialNumber"):
        serial = norm.clean_text(row.get(key))
        if serial and not _EUI64.fullmatch(serial):
            return serial
    return None


def _media_type(bus: object, media: object) -> str | None:
    if bus == _BUS_NVME:
        return "NVME SSD"
    if bus == _BUS_MMC:
        return "EMMC"
    if bus == _BUS_SD:
        return "SD CARD"
    if media == _MEDIA_HDD:
        return "HDD"
    if media == _MEDIA_SSD:
        return "SATA SSD" if bus in {_BUS_SATA, _BUS_ATA} else "SSD"
    return None


def unhealthy_devices(doc: Json) -> list[str]:
    return [
        str(r.get("DeviceId")) for r in rows(doc, "disks") if r.get("Health") == HEALTH_UNHEALTHY
    ]


def parse_batteries(doc: Json) -> list[BatteryInfo]:
    """root/wmi classes joined by InstanceName, with Win32_Battery as the fallback."""
    full = {r.get("InstanceName"): r.get("FullChargedCapacity") for r in rows(doc, "full")}
    cycles = {r.get("InstanceName"): r.get("CycleCount") for r in rows(doc, "cycles")}
    static = {r.get("InstanceName"): r for r in rows(doc, "static")}
    names = [*static, *(n for n in full if n not in static)]
    win32 = rows(doc, "win32")
    result = []
    for position, name in enumerate(names or [None] * len(win32)):
        details = static.get(name, {})
        fallback = win32[position] if position < len(win32) else {}
        relative = (norm.positive_int(details.get("Capabilities")) or 0) & _CAPACITY_RELATIVE
        design = None if relative else norm.positive_int(details.get("DesignedCapacity"))
        charged = None if relative else norm.positive_int(full.get(name))
        charge = fallback.get("EstimatedChargeRemaining")
        result.append(
            BatteryInfo(
                manufacturer=found(norm.clean_text(details.get("ManufactureName")), "root/wmi"),
                model=found(
                    norm.clean_text(details.get("DeviceName"))
                    or norm.clean_text(fallback.get("Name")),
                    "root/wmi",
                ),
                serial=found(norm.clean_text(details.get("SerialNumber")), "root/wmi"),
                capacity_unit="mWh",
                design_capacity=found(design, "root/wmi"),
                full_charge_capacity=found(charged, "root/wmi"),
                charge_percent=found(
                    charge if isinstance(charge, int) and 0 <= charge <= 100 else None,
                    "Win32_Battery",
                ),
                health_percent=found(norm.battery_health_percent(charged, design), "calculated"),
                # Many firmwares return 0 when they do not count cycles.
                cycle_count=found(norm.positive_int(cycles.get(name)), "root/wmi"),
            )
        )
    return result


def parse_displays(doc: Json) -> list[DisplayInfo]:
    result = []
    for row in rows(doc, "monitors"):
        internal = row.get("Technology") in _INTERNAL_OUTPUTS
        try:
            data = base64.b64decode(str(row.get("Edid") or ""), validate=True)
        except (binascii.Error, ValueError):
            data = b""
        result.append(parse_edid(data, internal) or DisplayInfo(internal=internal))
    return result


def parse_network(doc: Json) -> tuple[list[NetworkAdapter], int]:
    """Adapters, and how many USB network adapters were left out."""
    adapters: list[NetworkAdapter] = []
    external = 0
    generation = norm.wifi_generation(" ".join(re.findall(r"802\.11(\w+)", str(doc.get("wlan")))))
    for row in rows(doc, "adapters"):
        maker, model = norm.split_maker(row.get("InterfaceDescription"))
        medium = row.get("NdisPhysicalMedium")
        if medium == _NDIS_WIFI:
            kind, capability = AdapterKind.WIFI, generation
        elif medium == _NDIS_ETHERNET:
            if str(row.get("PnPDeviceID") or "").upper().startswith("USB\\"):
                external += 1
                continue
            kind, capability = AdapterKind.LAN, None
        else:  # Bluetooth PAN and others
            continue
        adapters.append(
            NetworkAdapter(
                kind=kind,
                manufacturer=found(maker, "MSFT_NetAdapter"),
                model=found(model, "MSFT_NetAdapter"),
                capability=found(capability, "netsh"),
            )
        )
    for row in rows(doc, "bluetooth")[:1]:
        maker, model = norm.split_maker(row.get("Name"))
        adapters.append(
            NetworkAdapter(
                kind=AdapterKind.BLUETOOTH,
                manufacturer=found(
                    maker or norm.short_maker(row.get("Manufacturer")), "Win32_PnPEntity"
                ),
                model=found(model, "Win32_PnPEntity"),
            )
        )
    return adapters, external


def parse_other(doc: Json) -> list[OtherComponent]:
    result = []
    for row in rows(doc, "video"):
        maker, model = norm.split_maker(row.get("Name"))
        result.append(
            OtherComponent(
                category=OtherCategory.VIDEO,
                manufacturer=found(
                    maker or norm.short_maker(row.get("AdapterCompatibility")),
                    "Win32_VideoController",
                ),
                model=found(model, "Win32_VideoController"),
            )
        )
    for row in rows(doc, "sound"):
        name = str(row.get("Name") or "")
        if re.search(r"hdmi|display audio", name, re.IGNORECASE):
            continue
        maker, model = norm.split_maker(name)
        result.append(
            OtherComponent(
                category=OtherCategory.AUDIO,
                manufacturer=found(
                    maker or norm.short_maker(row.get("Manufacturer")), "Win32_SoundDevice"
                ),
                model=found(model, "Win32_SoundDevice"),
            )
        )
    # {0.0.1...} endpoints record; {0.0.0...} endpoints play.
    if any("{0.0.1." in str(r.get("InstanceId")) for r in rows(doc, "endpoints")):
        result.append(OtherComponent(category=OtherCategory.MICROPHONE))
    for row in rows(doc, "cameras"):
        result.append(_named(OtherCategory.WEBCAM, row))
    for key, category in (
        ("keyboards", OtherCategory.KEYBOARD),
        ("touchpads", OtherCategory.TOUCHPAD),
    ):
        # One physical device can register several times; report it once.
        result.extend(_named(category, row) for row in rows(doc, key)[:1])
    version = _tpm_version([str(r.get("PNPDeviceID")) for r in rows(doc, "security")])
    if version:
        result.append(
            OtherComponent(
                category=OtherCategory.SECURITY,
                manufacturer=found("TPM", "Win32_PnPEntity"),
                model=found(f"Version: {version}", "Win32_PnPEntity"),
            )
        )
    return result


def _named(category: OtherCategory, row: Json) -> OtherComponent:
    # The Manufacturer here is often a driver label such as "(Standard keyboards)".
    maker = norm.clean_text(row.get("Manufacturer"))
    generic = not maker or maker.startswith("(") or maker.lower() == "microsoft"
    return OtherComponent(
        category=category,
        manufacturer=found(None if generic else norm.short_maker(maker), "PnP"),
        model=found(norm.clean_text(row.get("FriendlyName")), "PnP"),
    )


def _tpm_version(ids: list[str]) -> str | None:
    """ACPI ids: MSFT0101 is TPM 2.0, PNP0C31 is TPM 1.2."""
    for marker, version in (("MSFT0101", "2"), ("PNP0C31", "1.2")):
        if any(marker in device.upper() for device in ids):
            return version
    return None
