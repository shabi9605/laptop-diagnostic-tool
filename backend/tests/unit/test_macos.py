import plistlib

from conftest import fake_mac_run, make_mac_collector

from app.collectors.command import CommandPermissionDenied, CommandTimeout
from app.collectors.macos import parsers
from app.collectors.macos.display_size import is_assumed_size
from app.collectors.smartctl import SmartData
from app.models.hardware import Availability


def test_system(mac_collector):
    system = mac_collector.collect_system().data
    assert system.manufacturer.value == "Apple"
    assert system.model.value == "MacBook Air (Mac16,12)"
    assert system.serial.value == "FIXTURE0001"
    assert system.board_model.value == "J713AP"
    assert system.board_serial.value == "FIXTURE0004"
    assert system.firmware.value.startswith("iBoot ")


def test_cpu_and_unified_memory(mac_collector):
    cpu = mac_collector.collect_cpu().data
    assert (cpu.model.value, cpu.physical_cores.value) == ("M4", 10)
    assert cpu.core_layout.value == "4 Performance + 6 Efficiency"
    assert cpu.base_speed_hz.status is Availability.UNSUPPORTED
    memory = mac_collector.collect_memory().data
    assert len(memory.modules) == 1 and memory.modules[0].soldered
    assert memory.modules[0].size_bytes.value == memory.total_bytes.value == 16 * 1024**3


def test_intel_mac_lists_each_module_and_skips_empty_slots():
    slot = {"_name": "BANK 0", "dimm_size": "8 GB", "dimm_speed": "2667 MHz", "dimm_type": "DDR4"}
    document = {"SPMemoryDataType": [{"_items": [slot, slot, {"dimm_size": "empty"}]}]}
    modules = parsers.parse_memory(document, None).modules
    assert [m.speed_mhz.value for m in modules] == [2667, 2667]


def test_storage_without_smartctl_warns(mac_collector):
    collected = mac_collector.collect_storage()
    drive = collected.data[0]
    assert drive.media_type.value == "NVME SSD"
    assert drive.smart_passed.value is True
    assert drive.power_on_hours.value is None
    assert any("smartctl" in w.message for w in collected.warnings)


def test_storage_with_smartctl():
    collector = make_mac_collector(
        find_smartctl=lambda: "smartctl",
        read_smart=lambda tool, device: SmartData(passed=False, power_on_hours=12),
    )
    drive = collector.collect_storage().data[0]
    assert (drive.smart_passed.value, drive.power_on_hours.value) == (False, 12)


def test_smartctl_permission_denied_keeps_the_drive():
    def denied(tool, device):
        raise CommandPermissionDenied("smartctl needs elevated permission")

    collected = make_mac_collector(
        find_smartctl=lambda: "smartctl", read_smart=denied
    ).collect_storage()
    assert collected.data[0].power_on_hours.status is Availability.PERMISSION_DENIED
    assert collected.warnings[0].code is Availability.PERMISSION_DENIED


def test_unsupported_smart_is_not_ok(disk_info):
    drive = parsers.parse_drive(disk_info | {"SMARTStatus": "Not Supported"}, None)
    assert drive.smart_passed.value is None


def test_multiple_drives_and_hdd_detection(disk_info):
    profile = {"bus": "SATA", "device_model": "WDC X"}
    assert parsers.parse_drive(disk_info | {"SolidState": False}, profile).media_type.value == "HDD"
    assert parsers.parse_drive(disk_info, None).media_type.value is None


def test_battery(mac_collector):
    battery = mac_collector.collect_batteries().data[0]
    assert battery.design_capacity_mah.value == 4629
    assert battery.manufacturer.value == "ATL"
    assert battery.model.value is None  # bq40z651 is the fuel gauge, not the pack
    assert battery.health_percent.value > 90


def test_percentage_max_capacity_is_not_mistaken_for_mah():
    battery = parsers.parse_battery({"MaxCapacity": 100, "DesignCapacity": 4629}, {})
    assert battery.full_charge_capacity_mah.value is None
    assert battery.health_percent.value is None


def test_no_battery():
    def run(args):
        return b"" if "AppleSmartBattery" in args else fake_mac_run(args)

    collected = make_mac_collector(run).collect_batteries()
    assert collected.data == [] and collected.warnings


def test_display_uses_native_panel_resolution(mac_collector):
    display = mac_collector.collect_displays().data[0]
    assert display.resolution.value == "2560x1664"
    assert display.diagonal_inches.value == 13.6
    assert display.manufacturer.value == "APP"
    assert display.year.value is None
    assert display.internal is True


def test_display_without_gui_session_still_collects():
    def fail():
        raise OSError

    collected = make_mac_collector(display_sizes=fail).collect_displays()
    assert collected.data[0].diagonal_inches.value is None
    assert collected.warnings[0].code is Availability.UNAVAILABLE


def test_assumed_72dpi_size_is_rejected():
    assert is_assumed_size(1920, 1920 / (72 / 25.4))
    assert not is_assumed_size(1470, 290.57)


def test_network_kinds_and_no_virtual_lan(mac_collector):
    adapters = mac_collector.collect_network().data
    assert [a.kind for a in adapters] == ["WIFI", "BLUETOOTH"]
    assert (adapters[0].manufacturer.value, adapters[0].model.value) == ("Broadcom", "BCM4388")
    assert adapters[0].capability.value == "AX"


def test_wifi_query_never_requests_network_names():
    calls = []

    def run(args):
        calls.append(list(args))
        return fake_mac_run(args)

    make_mac_collector(run).collect_network()
    wifi = next(c for c in calls if "SPAirPortDataType" in c)
    assert wifi[wifi.index("-detailLevel") + 1] == "mini"


def test_one_failing_network_source_keeps_the_rest():
    def run(args):
        if "SPBluetoothDataType" in args:
            raise CommandTimeout("system_profiler timed out")
        return fake_mac_run(args)

    collected = make_mac_collector(run).collect_network()
    assert [a.kind for a in collected.data] == ["WIFI"]
    assert collected.warnings[0].message == "system_profiler timed out"


def test_other_components(mac_collector):
    found = {c.category: c for c in mac_collector.collect_other().data}
    assert {"VIDEO", "AUDIO", "MICROPHONE", "WEBCAM", "KEYBOARD", "TOUCHPAD", "PORT"} <= set(found)
    assert found["KEYBOARD"].manufacturer.value == "Apple"
    assert found["SECURITY"].info2 == "Activation Lock: Disabled"


def test_phone_and_usb_cameras_are_excluded():
    names = ("iPhone15,2", "UVC Camera VendorID_1133", "FaceTime HD Camera")
    cameras = [{"_name": n, "spcamera_model-id": n} for n in names]
    result = parsers.parse_multimedia({"SPCameraDataType": cameras})
    assert [c.model.value for c in result] == ["FaceTime HD Camera"]


def test_malformed_plist_is_reported():
    def run(args):
        return b"garbage" if args[0].endswith("diskutil") else fake_mac_run(args)

    try:
        make_mac_collector(run).collect_storage()
    except Exception as exc:
        assert "unreadable" in str(exc)
    else:
        raise AssertionError("expected an error")


def test_fixture_plists_load():
    assert plistlib.loads(fake_mac_run(["diskutil", "list"]))["WholeDisks"] == ["disk0"]
