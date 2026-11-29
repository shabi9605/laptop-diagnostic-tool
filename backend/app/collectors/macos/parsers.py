"""Pure functions: macOS tool output -> normalized models. No I/O, so fully testable."""

from __future__ import annotations

import re
from typing import Any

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

_SIZE = re.compile(r"(\d+(?:\.\d+)?)\s*(MB|GB|TB)", re.IGNORECASE)
_BINARY = {"MB": 1024**2, "GB": 1024**3, "TB": 1024**4}
_PCI_VENDORS = {0x14E4: "Broadcom", 0x8086: "Intel", 0x168C: "Qualcomm Atheros", 0x106B: "Apple"}
_CELL_MAKERS = ("ATL", "SMP", "DSY", "LGC", "SWD", "SDI")


def items(document: Json, data_type: str) -> list[Json]:
    """Entries of one system_profiler section."""
    section = document.get(data_type)
    return [e for e in section if isinstance(e, dict)] if isinstance(section, list) else []


def first(entries: list[Json]) -> Json:
    return entries[0] if entries else {}


def device_tree_text(value: object) -> str | None:
    """ioreg exposes device-tree strings as NUL-padded bytes."""
    if isinstance(value, bytes):
        value = value.split(b"\x00", 1)[0].decode("ascii", errors="ignore")
    return norm.clean_text(value)


def parse_memory_size(text: object) -> int | None:
    match = _SIZE.search(str(text or ""))
    return int(float(match[1]) * _BINARY[match[2].upper()]) if match else None


def parse_system(hardware: Json, platform_expert: Json) -> SystemInfo:
    sp, io = "system_profiler", "ioreg"
    name = norm.clean_text(hardware.get("machine_name"))
    identifier = norm.clean_text(hardware.get("machine_model"))
    model = f"{name} ({identifier})" if name and identifier else name or identifier
    firmware = norm.clean_text(hardware.get("boot_rom_version"))
    apple_silicon = bool(hardware.get("chip_type"))
    if firmware and apple_silicon:
        firmware = f"iBoot {firmware}"
    maker = device_tree_text(platform_expert.get("manufacturer"))
    board = device_tree_text(platform_expert.get("target-sub-type")) or device_tree_text(
        platform_expert.get("board-id")
    )
    return SystemInfo(
        manufacturer=found(_short_maker(maker), io),
        model=found(model, sp),
        serial=found(norm.clean_text(hardware.get("serial_number")), sp),
        part_number=found(norm.clean_text(hardware.get("model_number")), sp),
        uuid=found(norm.clean_text(hardware.get("platform_UUID")), sp),
        board_manufacturer=found(_short_maker(maker) if board else None, io),
        board_model=found(board, io),
        board_serial=found(device_tree_text(platform_expert.get("mlb-serial-number")), io),
        firmware=found(firmware, sp),
    )


def _short_maker(maker: str | None) -> str | None:
    return re.sub(r",?\s+Inc\.?$", "", maker) if maker else None


def parse_sysctl(output: bytes) -> dict[str, str]:
    pairs = (line.split(":", 1) for line in output.decode(errors="replace").splitlines())
    return {p[0].strip(): p[1].strip() for p in pairs if len(p) == 2}


def parse_cpu(sysctl: dict[str, str]) -> CpuInfo:
    brand = norm.clean_text(sysctl.get("machdep.cpu.brand_string"))
    vendor = next((v for v in ("Apple", "Intel") if brand and v.lower() in brand.lower()), None)
    model = re.sub(r"\((R|TM)\)", "", brand) if brand else None
    if model and vendor:
        model = norm.clean_text(re.sub(rf"^{vendor}\s+", "", model))
    levels = norm.positive_int(sysctl.get("hw.nperflevels")) or 0
    layout = []
    for level in range(levels):
        count = norm.positive_int(sysctl.get(f"hw.perflevel{level}.physicalcpu"))
        name = norm.clean_text(sysctl.get(f"hw.perflevel{level}.name"))
        if count and name:
            layout.append(f"{count} {name}")
    return CpuInfo(
        vendor=found(vendor, "sysctl"),
        model=found(model, "sysctl"),
        physical_cores=found(norm.positive_int(sysctl.get("hw.physicalcpu")), "sysctl"),
        logical_cores=found(norm.positive_int(sysctl.get("hw.logicalcpu")), "sysctl"),
        base_speed_hz=found(norm.positive_int(sysctl.get("hw.cpufrequency")), "sysctl"),
        core_layout=found(" + ".join(layout) if len(layout) > 1 else None, "sysctl"),
    )


def parse_memory(document: Json, total_bytes: int | None) -> MemoryInfo:
    """Apple Silicon reports one unified package; Intel Macs list DIMM slots under _items."""
    sp = "system_profiler"
    modules: list[MemoryModule] = []
    for entry in items(document, "SPMemoryDataType"):
        slots = entry.get("_items")
        if isinstance(slots, list):
            for slot in slots:
                size = parse_memory_size(slot.get("dimm_size"))
                if size is None:  # empty slot
                    continue
                speed = re.search(r"\d+", str(slot.get("dimm_speed") or ""))
                modules.append(
                    MemoryModule(
                        size_bytes=found(size, sp),
                        memory_type=found(norm.clean_text(slot.get("dimm_type")), sp),
                        speed_mhz=found(int(speed[0]) if speed else None, sp),
                        manufacturer=found(norm.clean_text(slot.get("dimm_manufacturer")), sp),
                        part_number=found(norm.clean_text(slot.get("dimm_part_number")), sp),
                        serial=found(norm.clean_text(slot.get("dimm_serial_number")), sp),
                        slot=found(norm.clean_text(slot.get("_name")), sp),
                    )
                )
        elif entry.get("dimm_type"):
            modules.append(
                MemoryModule(
                    size_bytes=found(parse_memory_size(entry.get("SPMemoryDataType")), sp),
                    memory_type=found(norm.clean_text(entry.get("dimm_type")), sp),
                    manufacturer=found(norm.clean_text(entry.get("dimm_manufacturer")), sp),
                    soldered=True,
                )
            )
    return MemoryInfo(total_bytes=found(total_bytes, "sysctl"), modules=modules)


def profiler_drives(document: Json) -> dict[str, Json]:
    """Index SPNVMe/SPSerialATA drives by BSD name, tagged with their bus."""
    drives: dict[str, Json] = {}
    for data_type, bus in (("SPNVMeDataType", "NVME"), ("SPSerialATADataType", "SATA")):
        for controller in items(document, data_type):
            for drive in controller.get("_items", []):
                if drive.get("bsd_name"):
                    drives[drive["bsd_name"]] = {**drive, "bus": bus}
    return drives


def parse_drive(info: Json, profile: Json | None) -> StorageDevice:
    """Combine `diskutil info -plist` with the system_profiler drive entry."""
    profile = profile or {}
    du, sp = "diskutil", "system_profiler"
    model = norm.clean_text(profile.get("device_model")) or norm.clean_text(info.get("MediaName"))
    smart = str(info.get("SMARTStatus") or "").lower()
    passed = {"verified": True, "failing": False, "about to fail": False}.get(smart)
    internal = info.get("Internal")
    return StorageDevice(
        device=str(info.get("DeviceIdentifier", "")),
        model=found(model, sp if profile else du),
        vendor=found(_vendor_from_model(model), "model string"),
        serial=found(norm.clean_text(profile.get("device_serial")), sp),
        size_bytes=found(norm.positive_int(info.get("TotalSize") or info.get("Size")), du),
        media_type=found(_media_type(profile.get("bus"), info.get("SolidState")), du),
        smart_passed=found(passed, du),
        internal=internal if isinstance(internal, bool) else None,
    )


def _media_type(bus: object, solid_state: object) -> str | None:
    if bus == "NVME":
        return "NVME SSD"
    if bus == "SATA" and isinstance(solid_state, bool):
        return "SATA SSD" if solid_state else "HDD"
    return None


def _vendor_from_model(model: str | None) -> str | None:
    """Only when the model string itself starts with a known maker name."""
    makers = ("APPLE", "SAMSUNG", "TOSHIBA", "HITACHI", "SANDISK", "WDC", "CRUCIAL", "KINGSTON")
    head = (model or "").upper().split(" ", 1)[0]
    return head if head in makers else None


def parse_battery(registry: Json, power: Json) -> BatteryInfo | None:
    if registry.get("BatteryInstalled") is False or not registry:
        return None
    io, sp = "ioreg", "system_profiler"
    design = norm.positive_int(registry.get("DesignCapacity"))
    full = norm.positive_int(registry.get("AppleRawMaxCapacity"))
    if full is None:
        # Older Macs: MaxCapacity is mAh. Apple Silicon: it is a percentage (<=100).
        fallback = norm.positive_int(registry.get("MaxCapacity"))
        full = fallback if fallback and fallback > 100 else None
    health = power.get("sppower_battery_health_info", {})
    charge = power.get("sppower_battery_charge_info", {}).get("sppower_battery_state_of_charge")
    cycles = registry.get("CycleCount")
    return BatteryInfo(
        manufacturer=found(_battery_maker(registry), io),
        model=found(_battery_model(registry.get("DeviceName")), io),
        serial=found(
            norm.clean_text(registry.get("Serial"))
            or norm.clean_text(registry.get("BatterySerialNumber")),
            io,
        ),
        design_capacity_mah=found(design, io),
        full_charge_capacity_mah=found(full, io),
        charge_percent=found(charge if isinstance(charge, int) else None, sp),
        health_percent=found(norm.battery_health_percent(full, design), "calculated"),
        cycle_count=found(cycles if isinstance(cycles, int) else None, io),
        os_condition=found(norm.clean_text(health.get("sppower_battery_health")), sp),
    )


def _battery_maker(registry: Json) -> str | None:
    """Explicit manufacturer, else a known cell-maker code in ManufacturerData.

    ManufacturerData is undocumented length-prefixed ASCII, so only exact known codes count.
    """
    explicit = norm.clean_text(registry.get("Manufacturer"))
    raw = registry.get("ManufacturerData")
    if explicit or not isinstance(raw, bytes):
        return explicit
    for code in _CELL_MAKERS:
        if bytes([len(code)]) + code.encode() + b"\x00" in raw:
            return code
    return None


def _battery_model(device_name: object) -> str | None:
    """`bq...` is the Texas Instruments fuel-gauge chip, not the battery pack."""
    name = norm.clean_text(device_name)
    return None if name and re.match(r"bq\d", name, re.IGNORECASE) else name


def parse_displays(document: Json, sizes: dict[tuple[int, int], float]) -> list[DisplayInfo]:
    """`sizes` maps (vendor id, product id) to diagonal inches."""
    sp = "system_profiler"
    result = []
    for gpu in items(document, "SPDisplaysDataType"):
        for display in gpu.get("spdisplays_ndrvs", []):
            if "virtual" in str(display.get("spdisplays_connection_type", "")):
                continue
            vendor = _hex(display.get("_spdisplays_display-vendor-id"))
            product = _hex(display.get("_spdisplays_display-product-id"))
            year = norm.positive_int(display.get("_spdisplays_display-year"))
            # pixelresolution is the native panel; _spdisplays_pixels is the scaled framebuffer.
            native = str(display.get("spdisplays_pixelresolution") or "")
            connection = display.get("spdisplays_connection_type")
            resolution = norm.normalize_resolution(native)
            if resolution is None:
                resolution = norm.normalize_resolution(str(display.get("_spdisplays_pixels") or ""))
            size = sizes.get((vendor, product)) if vendor and product else None
            result.append(
                DisplayInfo(
                    manufacturer=found(norm.decode_edid_vendor(vendor) if vendor else None, sp),
                    model=found(f"{product:04X}" if product else None, sp),
                    resolution=found(resolution, sp),
                    diagonal_inches=found(size, "CoreGraphics"),
                    year=found(year, sp),
                    internal=connection == "spdisplays_internal" if connection else None,
                )
            )
    return result


def _hex(value: object) -> int | None:
    try:
        return int(str(value), 16) or None
    except ValueError:
        return None


def parse_network(document: Json) -> list[NetworkAdapter]:
    """Wi-Fi, Bluetooth and Ethernet controllers. Reads no SSIDs or addresses.

    LAN comes only from SPEthernetDataType: `networksetup` also lists virtual
    Thunderbolt/USB-C interfaces as "Ethernet Adapter", which are not LAN ports.
    """
    sp = "system_profiler"
    adapters = []
    for entry in items(document, "SPAirPortDataType"):
        for interface in entry.get("spairport_airport_interfaces", []):
            card = interface.get("spairport_wireless_card_type")
            if not card:  # awdl0 and similar virtual interfaces
                continue
            maker, model = _pci_identity(str(card))
            phy = str(interface.get("spairport_supported_phymodes") or "")
            adapters.append(
                NetworkAdapter(
                    kind=AdapterKind.WIFI,
                    manufacturer=found(maker, sp),
                    model=found(model, sp),
                    capability=found(norm.wifi_generation(phy), sp),
                )
            )
    for entry in items(document, "SPBluetoothDataType"):
        controller = entry.get("controller_properties")
        if not controller:
            continue
        vendor = re.search(r"\(([^)]+)\)", str(controller.get("controller_vendorID") or ""))
        chipset = norm.clean_text(controller.get("controller_chipset"))
        adapters.append(
            NetworkAdapter(
                kind=AdapterKind.BLUETOOTH,
                manufacturer=found(vendor[1] if vendor else None, sp),
                model=found(chipset.replace("_", "") if chipset else None, sp),
            )
        )
    for entry in items(document, "SPEthernetDataType"):
        adapters.append(
            NetworkAdapter(
                kind=AdapterKind.LAN,
                manufacturer=found(norm.clean_text(entry.get("spethernet_vendor_name")), sp),
                model=found(norm.clean_text(entry.get("_name")), sp),
            )
        )
    return adapters


def _pci_identity(card: str) -> tuple[str | None, str | None]:
    match = re.search(r"\(0x([0-9A-Fa-f]+),\s*0x([0-9A-Fa-f]+)\)", card)
    if not match:
        return None, None
    vendor = int(match[1], 16)
    prefix = "BCM" if vendor == 0x14E4 else "0x"
    return _PCI_VENDORS.get(vendor), f"{prefix}{match[2].upper()}"


def parse_multimedia(document: Json) -> list[OtherComponent]:
    sp = "system_profiler"
    result = []
    for gpu in items(document, "SPDisplaysDataType"):
        model = norm.clean_text(gpu.get("sppci_model"))
        if not model:
            continue
        vendor = re.sub(r"^sppci_vendor_", "", str(gpu.get("spdisplays_vendor") or ""))
        cores = norm.positive_int(gpu.get("sppci_cores"))
        result.append(
            OtherComponent(
                category=OtherCategory.VIDEO,
                manufacturer=found(norm.clean_text(re.sub(r"\s*\(0x.*\)$", "", vendor)), sp),
                model=found(model, sp),
                info1=f"GPU cores: {cores}" if cores else "",
            )
        )
    for group in items(document, "SPAudioDataType"):
        for device in group.get("_items", []):
            if device.get("coreaudio_device_transport") != "coreaudio_device_type_builtin":
                continue
            maker = _short_maker(norm.clean_text(device.get("coreaudio_device_manufacturer")))
            for key, category in (
                ("coreaudio_device_output", OtherCategory.AUDIO),
                ("coreaudio_device_input", OtherCategory.MICROPHONE),
            ):
                if device.get(key):
                    result.append(
                        OtherComponent(
                            category=category,
                            manufacturer=found(maker, sp),
                            model=found(norm.clean_text(device.get("_name")), sp),
                        )
                    )
    for camera in items(document, "SPCameraDataType"):
        model = norm.clean_text(camera.get("spcamera_model-id")) or ""
        # Continuity Camera phones and USB webcams are not part of the laptop.
        if re.match(r"(iPhone|iPad)", model) or model.startswith("UVC"):
            continue
        result.append(
            OtherComponent(
                category=OtherCategory.WEBCAM,
                model=found(norm.clean_text(camera.get("_name")), sp),
            )
        )
    return result


def parse_input_devices(records: list[Json]) -> list[OtherComponent]:
    """Built-in keyboard (usage page 1, usage 6) and digitizer trackpad (page 13)."""
    result = []
    builtin = [record for record in records if record.get("Built-In")]
    for category, usages in (
        (OtherCategory.KEYBOARD, {(1, 6)}),
        (OtherCategory.TOUCHPAD, {(13, 5), (13, 12)}),
    ):
        matches = [record for record in builtin if _usage(record) in usages]
        if matches:
            # Several records describe one device; prefer one that names its maker.
            match = next((m for m in matches if m.get("Manufacturer")), matches[0])
            result.append(
                OtherComponent(
                    category=category,
                    manufacturer=found(norm.clean_text(match.get("Manufacturer")), "hidutil"),
                    model=found(norm.clean_text(match.get("Product")), "hidutil"),
                )
            )
    return result


def _usage(record: Json) -> tuple[object, object]:
    return record.get("PrimaryUsagePage"), record.get("PrimaryUsage")


def parse_ports(registry_listing: str) -> list[OtherComponent]:
    """Physical Apple Silicon ports appear in IOKit as `Port-<type>@<n>`."""
    names = re.findall(r"\+-o Port-([A-Za-z0-9 -]+?)@\d+\s", registry_listing)
    return [
        OtherComponent(category=OtherCategory.PORT, count=names.count(name), info1=name)
        for name in sorted(set(names))
    ]


def parse_security(hardware: Json, ibridge: Json, has_secure_enclave: bool) -> list[OtherComponent]:
    """Macs have no TPM. Report the Secure Enclave, boot policy and Activation Lock."""
    if not has_secure_enclave:
        return []
    boot = norm.clean_text(ibridge.get("ibridge_secure_boot"))
    lock = {
        "activation_lock_enabled": "Enabled",
        "activation_lock_disabled": "Disabled",
    }.get(str(hardware.get("activation_lock_status")))
    return [
        OtherComponent(
            category=OtherCategory.SECURITY,
            manufacturer=found("Apple", "ioreg"),
            model=found("Secure Enclave", "ioreg"),
            info1=f"Secure Boot: {boot}" if boot else "",
            info2=f"Activation Lock: {lock}" if lock else "",
        )
    ]
