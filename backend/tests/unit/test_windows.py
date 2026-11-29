import base64
import json

import pytest
from synthetic import windows_documents

from app.collectors.command import CommandError, CommandTimeout
from app.collectors.smartctl import SmartData
from app.collectors.windows import parsers, scripts
from app.collectors.windows.collector import WindowsCollector, powershell_args
from app.models.hardware import Availability


def collector(documents=None, **kwargs):
    documents = documents or windows_documents()
    by_command = {powershell_args(script)[-1]: key for key, script in scripts.ALL.items()}

    def run(args):
        return json.dumps(documents[by_command[args[-1]]]).encode()

    kwargs.setdefault("find_smartctl", lambda: None)
    return WindowsCollector(run=run, **kwargs)


def test_scripts_only_read():
    for script in scripts.ALL.values():
        lowered = script.lower()
        for verb in ("set-", "remove-", "new-item", "invoke-cimmethod", "out-file", "start-",
                     "stop-", "disable-", "enable-", "clear-", "format-volume"):  # fmt: skip
            assert verb not in lowered


def test_command_is_fixed_and_encoded():
    args = powershell_args("Get-Date")
    assert args[0].endswith("powershell.exe") and "\\" in args[0]
    assert base64.b64decode(args[-1]).decode("utf-16-le") == "Get-Date"


def test_system_cpu_and_memory_match_the_sample_style():
    c = collector()
    system = c.collect_system().data
    assert (system.manufacturer.value, system.model.value) == ("Dell", "Latitude 5420")
    assert (system.part_number.value, system.firmware.value) == ("0A20", "UEFI 1.33.0")
    assert system.memory_slots.value == 2
    cpu = c.collect_cpu().data
    assert cpu.model.value == "Core i5-1145G7 2.60 GHz"
    assert (cpu.generation.value, cpu.base_speed_hz.value) == ("i5 11th GEN", 2_600_000_000)
    modules = c.collect_memory().data.modules
    assert [(m.memory_type.value, m.manufacturer.value, m.speed_mhz.value) for m in modules] == [
        ("DDR4 SODIMM", "Hynix", 2667)
    ] * 2


def test_lenovo_model_and_machine_type():
    documents = windows_documents()
    documents["system"]["computer"] = [{"Manufacturer": "LENOVO", "Model": "20S0002UUS"}]
    documents["system"]["product"] = [{"Version": "ThinkPad T14 Gen 1"}]
    system = collector(documents).collect_system().data
    assert system.model.value == "ThinkPad T14 Gen 1"
    assert system.part_number.value == "20S0002UUS"


def test_storage():
    nvme, hdd, usb = collector().collect_storage().data  # the virtual disk is dropped
    assert nvme.serial.value == "REAL1"  # not the EUI-64
    assert (nvme.media_type.value, nvme.smart_passed.value) == ("NVME SSD", True)
    assert nvme.power_on_hours.value == 2953
    assert (hdd.media_type.value, hdd.smart_passed.value) == ("HDD", False)
    assert hdd.power_on_hours.value is None  # 0 means no counter
    assert usb.internal is False


def test_eui64_alone_is_not_reported_as_a_serial():
    documents = windows_documents()
    documents["storage"]["disks"][0].pop("AdapterSerialNumber")
    assert collector(documents).collect_storage().data[0].serial.value is None


def test_healthy_flag_without_smart_data_is_not_ok_and_admin_is_suggested():
    documents = windows_documents()
    documents["storage"] = {
        "disks": documents["storage"]["disks"][:1],
        "errors": [
            {"source": "predict", "denied": True},
            {"source": "reliability", "denied": True},
        ],
    }
    collected = collector(documents).collect_storage()
    assert collected.data[0].smart_passed.value is None
    assert collected.data[0].smart_passed.status is Availability.PERMISSION_DENIED
    assert "administrator" in collected.warnings[0].message


def test_smartctl_wins_but_does_not_erase_windows_hours():
    c = collector(find_smartctl=lambda: "smartctl", read_smart=lambda *_: SmartData(passed=False))
    drive = c.collect_storage().data[0]
    assert (drive.smart_passed.value, drive.power_on_hours.value) == (False, 2953)


def test_battery_health_units_and_untrusted_zero_cycles():
    battery = collector().collect_batteries().data[0]
    assert (battery.health_percent.value, battery.capacity_unit) == (80.0, "mWh")
    assert battery.charge_percent.value == 52
    assert battery.cycle_count.value is None


def test_relative_capacity_is_not_reported_as_mwh():
    documents = windows_documents()
    documents["battery"]["static"][0]["Capabilities"] = 0x40000000
    battery = collector(documents).collect_batteries().data[0]
    assert battery.design_capacity.value is None and battery.health_percent.value is None


def test_display():
    panel, external = collector().collect_displays().data
    assert panel.internal and not external.internal
    assert (panel.manufacturer.value, panel.model.value) == ("LGD", "1731")
    assert (panel.resolution.value, panel.diagonal_inches.value) == ("1920x1080", 14.0)
    assert panel.year.value == 2021


def test_network_excludes_usb_and_pan_adapters():
    collected = collector().collect_network()
    rows = [(a.kind.value, a.manufacturer.value, a.capability.value) for a in collected.data]
    assert rows == [("WIFI", "Intel", "AX"), ("LAN", "Intel", None), ("BLUETOOTH", "Intel", None)]
    assert any("USB network adapter" in w.message for w in collected.warnings)


def test_other_components():
    found = {c.category.value: c for c in collector().collect_other().data}
    assert set(found) == {
        "VIDEO", "AUDIO", "MICROPHONE", "WEBCAM", "KEYBOARD", "TOUCHPAD", "SECURITY"
    }  # fmt: skip
    assert found["SECURITY"].model.value == "Version: 2"
    assert found["KEYBOARD"].manufacturer.value is None


def test_denied_and_missing_queries_become_warnings():
    documents = windows_documents()
    documents["battery"] = {
        "errors": [{"source": "static", "denied": True}, {"source": "full", "denied": False}]
    }
    codes = [w.code for w in collector(documents).collect_batteries().warnings]
    assert codes == [
        Availability.PERMISSION_DENIED,
        Availability.UNAVAILABLE,
        Availability.UNAVAILABLE,
    ]


def test_bad_output_and_timeouts_are_errors():
    with pytest.raises(CommandError):
        WindowsCollector(run=lambda args: b"oops").collect_cpu()

    def slow(args):
        raise CommandTimeout("powershell.exe timed out")

    with pytest.raises(CommandTimeout):
        WindowsCollector(run=slow).collect_cpu()


def test_empty_results_invent_nothing():
    empty = collector({key: {} for key in scripts.ALL})
    assert empty.collect_system().data.model.value is None
    assert empty.collect_cpu().data.model.value is None
    for method in ("storage", "batteries", "displays", "network", "other"):
        assert getattr(empty, f"collect_{method}")().data == []


def test_single_object_is_treated_as_a_list():
    assert parsers.rows({"a": {"x": 1}}, "a") == [{"x": 1}]
