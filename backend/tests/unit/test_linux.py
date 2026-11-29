import json
import os

import pytest
from synthetic import CPUINFO, DMIDECODE, INPUT_DEVICES, UDEV_MEMORY, make_edid

from app.collectors.command import CommandNotFound, CommandPermissionDenied
from app.collectors.linux import parsers
from app.collectors.linux.collector import LinuxCollector
from app.collectors.smartctl import SmartData
from app.models.hardware import Availability

pytestmark = pytest.mark.skipif(os.name == "nt", reason="sysfs names contain colons")

LSBLK = {
    "blockdevices": [
        {"name": "nvme0n1", "model": "SAMSUNG MZV", "serial": "S1", "size": 512110190592,
         "rota": False, "tran": "nvme", "type": "disk"},
        {"name": "sda", "model": "ST1000", "serial": "S2", "size": 10**12,
         "rota": True, "tran": "sata", "type": "disk"},
        {"name": "sdb", "model": "Stick", "size": 10**10, "rota": False, "tran": "usb",
         "type": "disk"},
        {"name": "zram0", "size": 10**9, "type": "disk"},
        {"name": "loop0", "size": 10**9, "type": "loop"},
        {"name": "nbd0", "size": 0, "type": "disk"},
    ]
}  # fmt: skip


def put(root, path, value=""):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(value, bytes):
        target.write_bytes(value)
    else:
        target.write_text(value + "\n")


@pytest.fixture
def root(tmp_path):
    dmi = {
        "sys_vendor": "LENOVO",
        "product_name": "20S0002UUS",
        "product_version": "ThinkPad T14 Gen 1",
        "product_serial": "SN1",
        "product_uuid": "u-1",
        "board_vendor": "LENOVO",
        "board_name": "20S0",
        "board_serial": "B1",
        "bios_version": "N2XET30W",
    }
    for name, value in dmi.items():
        put(tmp_path, f"sys/class/dmi/id/{name}", value)
    (tmp_path / "sys/firmware/efi").mkdir(parents=True)
    put(tmp_path, "proc/cpuinfo", CPUINFO)
    put(tmp_path, "proc/meminfo", "MemTotal:       16000000 kB")
    battery = {"type": "Battery", "energy_full_design": "50000000", "energy_full": "40000000",
               "capacity": "55", "cycle_count": "0", "manufacturer": "SMP"}  # fmt: skip
    for name, value in battery.items():
        put(tmp_path, f"sys/class/power_supply/BAT0/{name}", value)
    put(tmp_path, "sys/class/power_supply/hid/type", "Battery")
    put(tmp_path, "sys/class/power_supply/hid/scope", "Device")
    put(tmp_path, "sys/class/power_supply/AC/type", "Mains")
    for name, status in (("card0-eDP-1", "connected"), ("card0-HDMI-A-1", "disconnected")):
        put(tmp_path, f"sys/class/drm/{name}/status", status)
        put(tmp_path, f"sys/class/drm/{name}/edid", make_edid())
    for name in ("wlp0/wireless/x", "wlp0/device/x", "enp0/device/x", "usb0/device/x"):
        put(tmp_path, f"sys/class/net/{name}")
    for name in ("wlp0", "enp0", "usb0"):
        put(tmp_path, f"sys/class/net/{name}/type", "1")
    put(tmp_path, "sys/class/net/lo/type", "772")
    put(tmp_path, "sys/class/bluetooth/hci0/device/x")
    put(tmp_path, "sys/class/bluetooth/hci0:1/x")
    put(tmp_path, "sys/bus/pci/devices/0000:00:02.0/class", "0x030000")
    put(tmp_path, "proc/asound/card0/codec#0", "Codec: Realtek ALC3204\nAddress: 0")
    put(tmp_path, "proc/asound/card0/codec#2", "Codec: Intel Tigerlake HDMI")
    put(tmp_path, "proc/asound/card1/usbid", "046d:0a44")
    put(tmp_path, "proc/asound/pcm", "00-00: ALC : playback 1 : capture 1\n01-00: USB : capture 1")
    put(tmp_path, "proc/bus/input/devices", INPUT_DEVICES)
    put(tmp_path, "sys/class/typec/port0/x")
    put(tmp_path, "sys/class/typec/port0-partner/x")
    put(tmp_path, "sys/class/tpm/tpm0/tpm_version_major", "2")
    for node, index in (("video0", "0"), ("video1", "1")):
        put(tmp_path, f"sys/class/video4linux/{node}/index", index)
        put(tmp_path, f"sys/class/video4linux/{node}/name", "Integrated Camera")
    return tmp_path


def fake_run(args):
    tool, target = args[0].rsplit("/", 1)[-1], str(args[-1])
    if tool == "lsblk":
        return json.dumps(LSBLK).encode()
    if tool == "udevadm":
        if target.endswith("dmi/id"):
            return UDEV_MEMORY.encode()
        if target.endswith("usb0"):
            return b"ID_BUS=usb\n"
        return b"ID_VENDOR_FROM_DATABASE=Intel Corporation\nID_MODEL_FROM_DATABASE=X1\n"
    if tool == "iw":
        return b"HT20/HT40\nVHT Capabilities\nHE PHY Capabilities"
    if tool == "ethtool":
        return b"Supported link modes: 100baseT/Full\n 1000baseT/Full\nSupported pause frame"
    raise CommandNotFound(f"{tool} is not installed")


def make(root, run=fake_run, **kwargs):
    kwargs.setdefault("find_smartctl", lambda: None)
    return LinuxCollector(run=run, root=root, **kwargs)


def test_system_lenovo(root):
    system = make(root).collect_system().data
    assert (system.manufacturer.value, system.model.value) == ("LENOVO", "ThinkPad T14 Gen 1")
    assert (system.part_number.value, system.firmware.value) == ("20S0002UUS", "UEFI N2XET30W")
    assert system.memory_slots.value == 2


@pytest.mark.parametrize(
    ("vendor", "maker"), [("Dell Inc.", "Dell"), ("HP", "HP"), ("Hewlett-Packard", "HP")]
)
def test_system_other_makers(vendor, maker):
    dmi = {"sys_vendor": vendor, "product_name": "Model X", "product_version": "1.0"}
    system = parsers.parse_system(dmi | {"product_sku": "SKU1"}, efi=False)
    assert (system.manufacturer.value, system.model.value) == (maker, "Model X")
    assert system.part_number.value == "SKU1"


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="needs POSIX permissions")
def test_serial_needs_root(root):
    path = root / "sys/class/dmi/id/product_serial"
    path.chmod(0)
    collected = make(root).collect_system()
    assert collected.data.serial.status is Availability.PERMISSION_DENIED
    assert collected.data.model.value
    assert "sudo" in collected.warnings[0].message


def test_cpu(root):
    cpu = make(root).collect_cpu().data
    assert (cpu.physical_cores.value, cpu.logical_cores.value) == (4, 8)
    assert (cpu.model.value, cpu.generation.value) == ("Core i5-1145G7 2.60 GHz", "i5 11th GEN")


def test_memory_without_root(root):
    memory = make(root).collect_memory().data
    assert len(memory.modules) == 1  # the empty slot is skipped
    module = memory.modules[0]
    assert (module.memory_type.value, module.speed_mhz.value) == ("DDR4 SODIMM", 2667)
    assert module.manufacturer.value == "Hynix"
    assert memory.total_bytes.value == 8 * 1024**3


def test_memory_falls_back_to_dmidecode(root):
    def run(args):
        if args[0].endswith("dmidecode"):
            return DMIDECODE.encode()
        return b"" if args[0].endswith("udevadm") else fake_run(args)

    memory = make(root, run).collect_memory().data
    assert memory.modules[0].soldered and memory.modules[0].memory_type.value == "LPDDR4"
    assert make(root, run).collect_system().data.memory_slots.value == 2


def test_memory_denied_reports_os_total_with_a_warning(root):
    def run(args):
        if args[0].endswith("dmidecode"):
            raise CommandPermissionDenied("denied")
        return b""

    collected = make(root, run).collect_memory()
    assert collected.data.modules == []
    assert collected.data.total_bytes.value == 16000000 * 1024
    assert collected.warnings[0].code is Availability.PERMISSION_DENIED


def test_storage(root):
    collected = make(root).collect_storage()
    assert [(d.device, d.media_type.value, d.internal) for d in collected.data] == [
        ("nvme0n1", "NVME SSD", True),
        ("sda", "HDD", True),
        ("sdb", None, False),
    ]
    assert all(d.smart_passed.value is None for d in collected.data)


def test_smartctl_is_not_run_on_external_drives(root):
    paths = []

    def read(tool, path):
        paths.append(path)
        return SmartData(passed=True, power_on_hours=7)

    make(root, find_smartctl=lambda: "smartctl", read_smart=read).collect_storage()
    assert paths == ["/dev/nvme0n1", "/dev/sda"]


@pytest.mark.parametrize(
    ("kind", "media", "internal"), [("MMC", "EMMC", True), ("SD", "SD CARD", False)]
)
def test_emmc_and_sd_cards_are_told_apart(kind, media, internal):
    drive = parsers.parse_drive({"name": "mmcblk0", "size": 1, "type": "disk"}, kind)
    assert (drive.media_type.value, drive.internal) == (media, internal)


def test_battery_ignores_mice_and_chargers(root):
    batteries = make(root).collect_batteries().data
    assert len(batteries) == 1
    assert (batteries[0].health_percent.value, batteries[0].capacity_unit) == (80.0, "mWh")
    assert batteries[0].design_capacity.value == 50000
    assert batteries[0].cycle_count.value is None


def test_battery_in_mah():
    battery = parsers.parse_battery({"charge_full_design": "4000000", "charge_full": "3000000"})
    assert (battery.capacity_unit, battery.health_percent.value) == ("mAh", 75.0)


def test_display(root):
    displays = make(root).collect_displays().data
    assert len(displays) == 1
    assert displays[0].internal and displays[0].resolution.value == "1920x1080"


def test_corrupt_edid_is_unavailable(root):
    put(root, "sys/class/drm/card0-eDP-1/edid", b"\x00" * 128)
    collected = make(root).collect_displays()
    assert collected.data[0].resolution.value is None
    assert collected.warnings[0].code is Availability.UNAVAILABLE


def test_network(root):
    collected = make(root).collect_network()
    rows = [(a.kind.value, a.manufacturer.value, a.capability.value) for a in collected.data]
    assert rows == [
        ("LAN", "Intel", "1 GB"),
        ("WIFI", "Intel", "AX"),
        ("BLUETOOTH", "Intel", None),
    ]


def test_other(root):
    components = make(root).collect_other().data
    found = {c.category.value: c for c in components}
    assert len(components) == len(found) == 8
    assert found["AUDIO"].model.value == "ALC3204"
    assert found["KEYBOARD"].model.value == "AT Translated Set 2 keyboard"
    assert found["PORT"].count == 1


def test_machine_without_firmware_data_invents_nothing(tmp_path):
    def run(args):
        raise CommandNotFound("missing")

    collector = make(tmp_path, run)
    with pytest.raises(CommandNotFound):
        collector.collect_system()
    assert collector.collect_cpu().data.model.value is None
    for method in ("batteries", "displays", "network", "other"):
        assert getattr(collector, f"collect_{method}")().data == []
