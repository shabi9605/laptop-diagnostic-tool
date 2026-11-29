"""Pure functions: Linux tool and sysfs text -> normalized models."""

from __future__ import annotations

import re
from typing import Any

from app.models.hardware import (
    AdapterKind,
    BatteryInfo,
    CpuInfo,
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
type Props = dict[str, str]

_VIRTUAL_DISK = re.compile(r"^(loop|ram|zram|nbd|dm-|md|sr|fd|mmcblk\d+(boot|rpmb))")
_MTS = re.compile(r"(\d+)")


def parse_properties(text: str) -> Props:
    """KEY=value lines, as printed by udevadm."""
    pairs = (line.split("=", 1) for line in text.splitlines() if "=" in line)
    return {key.strip(): value.strip() for key, value in pairs}


def parse_system(dmi: Props, efi: bool) -> SystemInfo:
    """`dmi` holds /sys/class/dmi/id files; unreadable ones are absent."""
    src = "dmi"
    maker = norm.short_maker(dmi.get("sys_vendor"))
    model, part = norm.system_model(
        maker, dmi.get("product_name"), dmi.get("product_version"), dmi.get("product_sku")
    )
    version = norm.clean_text(dmi.get("bios_version"))
    return SystemInfo(
        manufacturer=found(maker, src),
        model=found(model, src),
        serial=found(norm.clean_text(dmi.get("product_serial")), src),
        part_number=found(part, src),
        uuid=found(norm.clean_text(dmi.get("product_uuid")), src),
        board_manufacturer=found(norm.short_maker(dmi.get("board_vendor")), src),
        board_model=found(norm.clean_text(dmi.get("board_name")), src),
        board_serial=found(norm.clean_text(dmi.get("board_serial")), src),
        firmware=found(f"{'UEFI' if efi else 'BIOS'} {version}" if version else None, src),
    )


def parse_cpu(cpuinfo: str, base_khz: str | None) -> CpuInfo:
    src = "/proc/cpuinfo"
    blocks = []
    for block in cpuinfo.split("\n\n"):
        pairs = (line.split(":", 1) for line in block.splitlines() if ":" in line)
        fields = {key.strip(): value.strip() for key, value in pairs}
        if "processor" in fields:
            blocks.append(fields)
    head = blocks[0] if blocks else {}
    vendor = norm.short_maker(head.get("vendor_id"))
    brand = head.get("model name")
    model = norm.clean_cpu_name(brand, vendor)
    cores = {(b.get("physical id"), b["core id"]) for b in blocks if "core id" in b}
    khz = norm.positive_int(base_khz)
    return CpuInfo(
        vendor=found(vendor, src),
        model=found(model, src),
        physical_cores=found(len(cores) or None, src),
        logical_cores=found(len(blocks) or None, src),
        base_speed_hz=found(khz * 1000 if khz else norm.base_speed_from_name(brand), "cpufreq"),
        generation=found(norm.intel_generation(model), "model name"),
    )


def parse_mem_total(meminfo: str) -> int | None:
    match = re.search(r"^MemTotal:\s+(\d+) kB", meminfo, re.MULTILINE)
    return int(match[1]) * 1024 if match else None


def _module(size: int | None, fields: Props, source: str) -> MemoryModule:
    form = norm.clean_text(fields.get("form")) or ""
    kind = norm.clean_text(fields.get("type")) or ""
    speed = _MTS.search(fields.get("speed", ""))
    label = " ".join(p for p in (kind, form if "DIMM" in form else "") if p)
    return MemoryModule(
        size_bytes=found(size, source),
        memory_type=found(label or None, source),
        speed_mhz=found(int(speed[1]) if speed and int(speed[1]) > 0 else None, source),
        manufacturer=found(norm.short_maker(fields.get("maker")), source),
        part_number=found(norm.clean_text(fields.get("part")), source),
        serial=found(norm.clean_text(fields.get("serial")), source),
        slot=found(norm.clean_text(fields.get("slot")), source),
        soldered=form.lower() in {"row of chips", "chip"},
    )


def parse_udev_memory(props: Props) -> tuple[list[MemoryModule], int | None]:
    """Modules and slot count from the udev database; readable without root."""
    modules = []
    indexes = sorted({int(m[1]) for k in props if (m := re.match(r"MEMORY_DEVICE_(\d+)_", k))})
    for index in indexes:
        prefix = f"MEMORY_DEVICE_{index}_"
        size = norm.positive_int(props.get(f"{prefix}SIZE"))
        if size is None or props.get(f"{prefix}PRESENT") == "0":  # empty slot
            continue
        fields = {
            "form": props.get(f"{prefix}FORM_FACTOR", ""),
            "type": props.get(f"{prefix}TYPE", ""),
            "speed": props.get(f"{prefix}CONFIGURED_SPEED_MTS")
            or props.get(f"{prefix}SPEED_MTS", ""),
            "maker": props.get(f"{prefix}MANUFACTURER", ""),
            "part": props.get(f"{prefix}PART_NUMBER", ""),
            "serial": props.get(f"{prefix}SERIAL_NUMBER", ""),
            "slot": props.get(f"{prefix}LOCATOR", ""),
        }
        modules.append(_module(size, fields, "udev"))
    return modules, norm.positive_int(props.get("MEMORY_ARRAY_NUM_DEVICES"))


def parse_dmidecode_memory(text: str) -> tuple[list[MemoryModule], int | None]:
    """Modules and slot count from `dmidecode -t 16,17` (needs root)."""
    modules, slots = [], 0
    for block in re.split(r"\n\s*\n", text):
        if "Memory Device\n" not in block:
            continue
        slots += 1
        pairs = (line.strip().split(":", 1) for line in block.splitlines() if ":" in line)
        raw = {key.strip(): value.strip() for key, value in pairs}
        size = re.fullmatch(r"(\d+) (MB|GB|TB)", raw.get("Size", ""))
        if not size:  # "No Module Installed"
            continue
        factor = {"MB": 1024**2, "GB": 1024**3, "TB": 1024**4}[size[2]]
        fields = {
            "form": raw.get("Form Factor", ""),
            "type": raw.get("Type", ""),
            "speed": raw.get("Configured Memory Speed") or raw.get("Speed", ""),
            "maker": raw.get("Manufacturer", ""),
            "part": raw.get("Part Number", ""),
            "serial": raw.get("Serial Number", ""),
            "slot": raw.get("Locator", ""),
        }
        modules.append(_module(int(size[1]) * factor, fields, "dmidecode"))
    return modules, slots or None


def memory_info(modules: list[MemoryModule], os_total: int | None) -> MemoryInfo:
    """Installed total when every module has a size, else what the OS can use."""
    sizes = [m.size_bytes.value for m in modules if m.size_bytes.value]
    total = sum(sizes) if sizes and len(sizes) == len(modules) else os_total
    return MemoryInfo(total_bytes=found(total, "modules" if sizes else "os"), modules=modules)


def is_physical_disk(block: Json) -> bool:
    name = str(block.get("name", ""))
    return (
        block.get("type") == "disk"
        and not _VIRTUAL_DISK.match(name)
        and norm.positive_int(block.get("size")) is not None
    )


def parse_drive(block: Json, mmc_type: str | None = None) -> StorageDevice:
    """One `lsblk -J` entry. `mmc_type` is the sysfs type of mmcblk devices."""
    src = "lsblk"
    name = str(block.get("name", ""))
    bus = str(block.get("tran") or "").lower()
    rotational = block.get("rota") in (True, "1", 1)
    media: str | None = None
    internal: bool | None = None
    if name.startswith("nvme"):
        media, internal = "NVME SSD", True
    elif name.startswith("mmcblk"):
        internal = {"MMC": True, "SD": False}.get(str(mmc_type).strip().upper())
        media = {True: "EMMC", False: "SD CARD"}.get(internal) if internal is not None else None
    elif bus in {"sata", "ata"}:
        media, internal = ("HDD" if rotational else "SATA SSD"), True
    elif bus == "usb":
        internal = False
    model = norm.clean_text(block.get("model"))
    vendor, _ = norm.split_maker(model)
    return StorageDevice(
        device=name,
        model=found(model, src),
        vendor=found(vendor, "model string"),
        serial=found(norm.clean_text(block.get("serial")), src),
        size_bytes=found(norm.positive_int(block.get("size")), src),
        media_type=found(media, src),
        internal=internal,
    )


def parse_battery(sysfs: Props) -> BatteryInfo:
    """One /sys/class/power_supply/BAT* directory. Firmware reports mAh or mWh, not both."""
    src = "power_supply"
    unit: str = "mAh" if "charge_full_design" in sysfs or "charge_full" in sysfs else "mWh"
    prefix = "charge" if unit == "mAh" else "energy"
    design = _milli(sysfs.get(f"{prefix}_full_design"))
    full = _milli(sysfs.get(f"{prefix}_full"))
    return BatteryInfo(
        manufacturer=found(norm.clean_text(sysfs.get("manufacturer")), src),
        model=found(norm.clean_text(sysfs.get("model_name")), src),
        serial=found(norm.clean_text(sysfs.get("serial_number")), src),
        capacity_unit="mAh" if unit == "mAh" else "mWh",
        design_capacity=found(design, src),
        full_charge_capacity=found(full, src),
        charge_percent=found(_percent(sysfs.get("capacity")), src),
        health_percent=found(norm.battery_health_percent(full, design), "calculated"),
        # Many firmwares return 0 when they do not count cycles, so 0 is not trusted.
        cycle_count=found(norm.positive_int(sysfs.get("cycle_count")), src),
    )


def _milli(micro: str | None) -> int | None:
    value = norm.positive_int(micro)
    return round(value / 1000) if value else None


def _percent(text: str | None) -> int | None:
    return int(text) if text and text.isdigit() and int(text) <= 100 else None


def udev_identity(props: Props) -> tuple[str | None, str | None]:
    """(maker, model) from the udev hardware database."""
    return (
        norm.short_maker(props.get("ID_VENDOR_FROM_DATABASE")),
        norm.clean_text(props.get("ID_MODEL_FROM_DATABASE")),
    )


def network_adapter(kind: AdapterKind, props: Props, capability: str | None) -> NetworkAdapter:
    maker, model = udev_identity(props)
    return NetworkAdapter(
        kind=kind,
        manufacturer=found(maker, "udev"),
        model=found(model, "udev"),
        capability=found(capability, "iw" if kind is AdapterKind.WIFI else "ethtool"),
    )


def parse_ethtool_speed(text: str) -> str | None:
    """Fastest supported mode (capability), not the current link speed."""
    match = re.search(r"Supported link modes:(.*?)Supported pause", text, re.DOTALL)
    speeds = [int(s) for s in re.findall(r"(\d+)base", match[1])] if match else []
    if not speeds:
        return None
    top = max(speeds)
    return f"{top / 1000:g} GB" if top >= 1000 else f"{top} MB"


def parse_audio(codecs: list[str], capture_cards: set[int]) -> list[OtherComponent]:
    """`codecs` are /proc/asound codec dumps of built-in cards."""
    result = []
    for text in codecs:
        match = re.search(r"^Codec:\s*(.+)$", text, re.MULTILINE)
        name = norm.clean_text(match[1]) if match else None
        if not name or re.search(r"hdmi|display", name, re.IGNORECASE):
            continue
        maker, model = norm.split_maker(name)
        result.append(
            OtherComponent(
                category=OtherCategory.AUDIO,
                manufacturer=found(maker, "asound"),
                model=found(model, "asound"),
            )
        )
    if capture_cards:
        result.append(OtherComponent(category=OtherCategory.MICROPHONE))
    return result


def capture_cards(pcm: str) -> set[int]:
    """Card numbers that can record, from /proc/asound/pcm."""
    return {int(m[1]) for line in pcm.splitlines() if (m := re.match(r"(\d+)-.*capture", line))}


def parse_input_devices(text: str) -> list[OtherComponent]:
    """Built-in keyboard and touchpad from /proc/bus/input/devices."""
    result: dict[OtherCategory, OtherComponent] = {}
    for block in text.split("\n\n"):
        name = re.search(r'^N: Name="(.*)"$', block, re.MULTILINE)
        bus = re.search(r"^I: Bus=([0-9a-f]{4})", block, re.MULTILINE)
        if not name or not bus or bus[1] == "0005":  # 0005 is Bluetooth
            continue
        if re.search(r"touchpad|trackpad", name[1], re.IGNORECASE):
            category = OtherCategory.TOUCHPAD
        # Built-in keyboards sit on i8042 (0011) or an Apple SPI bus; USB ones may be external.
        elif re.search(r"keyboard", name[1], re.IGNORECASE) and bus[1] in {"0011", "001c"}:
            category = OtherCategory.KEYBOARD
        else:
            continue
        result.setdefault(
            category, OtherComponent(category=category, model=found(name[1], "input"))
        )
    return list(result.values())
