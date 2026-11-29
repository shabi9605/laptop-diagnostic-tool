import json
from datetime import datetime

import pytest

from app.models.hardware import (
    AdapterKind,
    BatteryInfo,
    CpuInfo,
    DisplayInfo,
    HardwareSnapshot,
    MemoryInfo,
    MemoryModule,
    NetworkAdapter,
    StorageDevice,
    found,
)
from app.models.scan import InventoryInput
from app.services.aiken_mapper import map_report
from app.services.schema_validator import ReportValidationError, validate_report

NOW = datetime(2026, 1, 2, 3, 4, 5)


def r(value):
    return found(value, "test")


def build(snapshot, inventory=None):
    report = map_report(snapshot, inventory or InventoryInput(), NOW).model_dump()
    validate_report(report)
    return report


def of(report, category):
    return [c for c in report["sprgrddata"] if c["Category"] == category]


def test_key_names_and_order_match_the_sample(sample_report):
    report = build(HardwareSnapshot(cpu=CpuInfo(model=r("M4"))))
    assert list(report) == list(sample_report)
    assert list(report["sprgrddata"][0]) == list(sample_report["sprgrddata"][0])


def test_sample_is_valid_only_without_erasure(sample_report):
    with pytest.raises(ReportValidationError):
        validate_report(sample_report)
    for component in sample_report["sprgrddata"]:
        component.pop("Erasure", None)
    validate_report(sample_report)


@pytest.mark.parametrize("change", [{"Extra": "x"}, {"Grade": None}, {"Audited": "2026-01-02"}])
def test_schema_rejects_contract_violations(change):
    with pytest.raises(ReportValidationError):
        validate_report(build(HardwareSnapshot()) | change)


def test_validation_error_does_not_leak_values():
    report = build(HardwareSnapshot()) | {"SerialNumber": ["SECRET"]}
    with pytest.raises(ReportValidationError) as error:
        validate_report(report)
    assert "SECRET" not in str(error.value)


def test_empty_snapshot_is_valid_and_invents_nothing():
    report = build(HardwareSnapshot())
    assert report["sprgrddata"] == []
    assert {v for k, v in report.items() if k not in {"ProductType", "Audited", "sprgrddata"}} == {
        ""
    }
    assert report["Audited"] == "2026/01/02 03:04:05"


def test_inventory_values_are_passed_through():
    report = build(HardwareSnapshot(), InventoryInput(unit_id="7", lot_id="8", user="op"))
    assert (report["UnitID"], report["LotID"], report["User"]) == ("7", "8", "op")
    assert report["Grade"] == ""


def test_each_module_drive_and_adapter_gets_its_own_entry():
    snapshot = HardwareSnapshot(
        memory=MemoryInfo(
            modules=[
                MemoryModule(size_bytes=r(8 * 1024**3), speed_mhz=r(3200), memory_type=r("DDR4")),
                MemoryModule(size_bytes=r(16 * 1024**3)),
            ]
        ),
        storage=[
            StorageDevice(device="a", size_bytes=r(512110190592), power_on_hours=r(2953)),
            StorageDevice(device="b", size_bytes=r(1000204886016)),
        ],
        network=[NetworkAdapter(kind=kind) for kind in AdapterKind],
    )
    report = build(snapshot)
    ram = of(report, "RAM")
    assert [(m["Size"], m["Speed"]) for m in ram] == [("8 GB", "3200 MHz"), ("16 GB", "")]
    storage = of(report, "STORAGE")
    assert [(d["Size"], d["Info3"]) for d in storage] == [("512 GB", "Hours: 2,953"), ("1 TB", "")]
    assert [a["Info1"] for a in of(report, "NETWORK")] == ["WIFI", "BLUETOOTH", "LAN"]


@pytest.mark.parametrize(
    ("passed", "info2", "tested"),
    [
        (True, "SMART: OK", "Working"),
        (False, "SMART: FAILED", "Failed"),
        (None, "SMART: Not available", "Not Applicable"),
    ],
)
def test_smart_is_never_inferred(passed, info2, tested):
    drive = StorageDevice(device="a", smart_passed=r(passed))
    entry = of(build(HardwareSnapshot(storage=[drive])), "STORAGE")[0]
    assert (entry["Info2"], entry["Tested"]) == (info2, tested)


def test_external_drives_and_displays_are_not_part_of_the_laptop():
    snapshot = HardwareSnapshot(
        storage=[StorageDevice(device="usb", internal=False)],
        displays=[DisplayInfo(internal=False), DisplayInfo(internal=None)],
    )
    assert build(snapshot)["sprgrddata"] == []


def test_battery_health_is_not_the_charge_level():
    battery = BatteryInfo(
        design_capacity_mah=r(4000),
        full_charge_capacity_mah=r(3200),
        health_percent=r(80.0),
        charge_percent=r(55),
        cycle_count=r(0),
    )
    entry = of(build(HardwareSnapshot(batteries=[battery])), "BATTERY")[0]
    assert entry["Size"] == "80 %"
    assert entry["Info1"] == "Charge: 55%"
    assert entry["Info2"] == "Cycles: 0"
    assert entry["Info3"] == "Design capacity: 4000 mAh - Current capacity: 3200 mAh"
    assert entry["Tested"] == "Not Applicable"


def test_detection_alone_is_never_working():
    snapshot = HardwareSnapshot(
        cpu=CpuInfo(model=r("X")), network=[NetworkAdapter(kind=AdapterKind.WIFI)]
    )
    assert {c["Tested"] for c in build(snapshot)["sprgrddata"]} == {"Not Applicable"}
    assert "Erasure" not in json.dumps(build(snapshot))
