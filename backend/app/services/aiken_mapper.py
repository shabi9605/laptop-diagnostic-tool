"""Map the normalized snapshot to the Aiken report. No OS-specific logic here."""

from __future__ import annotations

from datetime import datetime

from app.models.hardware import HardwareSnapshot, Reading
from app.models.report import AikenComponent, AikenReport, TestedStatus
from app.models.scan import InventoryInput, KeyboardTest
from app.services import normalization as norm

AUDITED_FORMAT = "%Y/%m/%d %H:%M:%S"


def _s(reading: Reading[str]) -> str:
    return reading.value or ""


def _upper(reading: Reading[str]) -> str:
    """The sample upper-cases manufacturer and model."""
    return _s(reading).upper()


def _n(reading: Reading[int]) -> str:
    return "" if reading.value is None else str(reading.value)


def map_report(
    snapshot: HardwareSnapshot,
    inventory: InventoryInput,
    audited_at: datetime,
    keyboard_test: KeyboardTest | None = None,
) -> AikenReport:
    """Build the report. Absent values are empty strings, matching the sample."""
    system = snapshot.system
    components = [
        *_board(snapshot),
        *_cpu(snapshot),
        *_ram(snapshot),
        *_battery(snapshot),
        *_other(snapshot, keyboard_test),
        *_lcd(snapshot),
        *_network(snapshot),
        *_storage(snapshot),
    ]
    return AikenReport(
        UnitID=inventory.unit_id,
        LotID=inventory.lot_id,
        Manufacturer=_upper(system.manufacturer),
        Model=_upper(system.model),
        PartNumber=_s(system.part_number),
        SerialNumber=_s(system.serial),
        Grade=inventory.grade,
        User=inventory.user,
        Audited=audited_at.strftime(AUDITED_FORMAT),
        sprgrddata=components,
    )


def _board(snapshot: HardwareSnapshot) -> list[AikenComponent]:
    system = snapshot.system
    total = snapshot.memory.total_bytes.value
    slots = system.memory_slots.value
    entry = AikenComponent(
        Category="BOARD",
        Manufacturer=_upper(system.board_manufacturer),
        Model=_upper(system.board_model),
        Serial=_s(system.board_serial),
        Size=norm.format_memory_size(total) if total else "",
        Info1=_s(system.firmware),
        Info2=_s(system.uuid),
        Info3=f"RAM slots: {slots}" if slots is not None else "",
    )
    has_data = entry.Manufacturer or entry.Model or entry.Serial or entry.Info1 or entry.Info2
    return [entry] if has_data else []


def _cpu(snapshot: HardwareSnapshot) -> list[AikenComponent]:
    cpu = snapshot.cpu
    if cpu is None:
        return []
    threads = cpu.logical_cores.value
    return [
        AikenComponent(
            Category="CPU",
            Manufacturer=_upper(cpu.vendor),
            Model=_upper(cpu.model),
            Size=_n(cpu.physical_cores),
            Speed=norm.format_ghz(cpu.base_speed_hz.value) if cpu.base_speed_hz.value else "",
            Info1=f"Threads: {threads}" if threads else "",
            Info2=_s(cpu.generation),
            Info3=_s(cpu.core_layout),
        )
    ]


def _ram(snapshot: HardwareSnapshot) -> list[AikenComponent]:
    return [
        AikenComponent(
            Category="RAM",
            Manufacturer=_upper(module.manufacturer),
            Model=_upper(module.part_number),
            Serial=_s(module.serial),
            Size=norm.format_memory_size(module.size_bytes.value)
            if module.size_bytes.value
            else "",
            Speed=f"{module.speed_mhz.value} MHz" if module.speed_mhz.value else "",
            Info1=_s(module.memory_type),
            Info2="Soldered" if module.soldered else "",
            Info3=_s(module.slot),
        )
        for module in snapshot.memory.modules
    ]


def _battery(snapshot: HardwareSnapshot) -> list[AikenComponent]:
    entries = []
    for battery in snapshot.batteries:
        health, charge = battery.health_percent.value, battery.charge_percent.value
        design = battery.design_capacity.value
        full = battery.full_charge_capacity.value
        capacities = [
            f"Design capacity: {design} {battery.capacity_unit}" if design else "",
            f"Current capacity: {full} {battery.capacity_unit}" if full else "",
        ]
        tested, comment = _battery_verdict(battery.os_condition.value)
        entries.append(
            AikenComponent(
                Category="BATTERY",
                Manufacturer=_upper(battery.manufacturer),
                Model=_upper(battery.model),
                Serial=_s(battery.serial),
                # The sample shows "100 %" for 3752/3685 mAh, i.e. it caps at 100.
                Size=f"{min(round(health), 100)} %" if health is not None else "",
                Info1=f"Charge: {charge}%" if charge is not None else "",
                Info2=f"Cycles: {battery.cycle_count.value}"
                if battery.cycle_count.value is not None
                else "",
                Info3=" - ".join(filter(None, capacities)),
                Tested=tested,
                TestComment=comment,
            )
        )
    return entries


def _battery_verdict(condition: str | None) -> tuple[TestedStatus, str]:
    """The OS condition is the defined battery health check; no load test is run."""
    if condition is None:
        return "Not Applicable", ""
    note = f"OS battery condition: {condition}. No charge/discharge test run."
    return ("Working" if condition.lower() in {"good", "normal"} else "Failed"), note


def _other(snapshot: HardwareSnapshot, keyboard: KeyboardTest | None) -> list[AikenComponent]:
    entries = []
    for item in snapshot.other:
        entry = AikenComponent(
            Category=item.category.value,
            Manufacturer=_upper(item.manufacturer),
            Model=_upper(item.model),
            Size="" if item.count is None else str(item.count),
            Info1=item.info1,
            Info2=item.info2,
        )
        if entry.Category == "KEYBOARD" and keyboard is not None:
            entry.Tested = "Working" if keyboard.passed else "Failed"
            entry.TestComment = f"Key test: {keyboard.received}/{keyboard.expected} keys received"
            if keyboard.missing:
                entry.TestComment += f"; missing: {', '.join(keyboard.missing)}"
        entries.append(entry)
    return entries


def _lcd(snapshot: HardwareSnapshot) -> list[AikenComponent]:
    return [
        AikenComponent(
            Category="LCD",
            Manufacturer=_upper(display.manufacturer),
            Model=_upper(display.model),
            Size=f'{display.diagonal_inches.value:.1f}"' if display.diagonal_inches.value else "",
            Info1=_s(display.resolution),
            Info2=f"Y: {display.year.value}" if display.year.value else "",
        )
        for display in snapshot.displays
        if display.internal is True
    ]


def _network(snapshot: HardwareSnapshot) -> list[AikenComponent]:
    return [
        AikenComponent(
            Category="NETWORK",
            Manufacturer=_upper(adapter.manufacturer),
            Model=_upper(adapter.model),
            Size="1" if adapter.kind == "BLUETOOTH" else "",
            Speed=_s(adapter.capability),
            Info1=adapter.kind.value,
        )
        for adapter in snapshot.network
    ]


def _storage(snapshot: HardwareSnapshot) -> list[AikenComponent]:
    entries = []
    for drive in snapshot.storage:
        if drive.internal is False:  # external media is not part of the laptop
            continue
        passed, hours = drive.smart_passed.value, drive.power_on_hours.value
        tested: TestedStatus = "Not Applicable"
        smart = "SMART: Not available"
        comment = ""
        if passed is not None:
            tested = "Working" if passed else "Failed"
            smart = "SMART: OK" if passed else "SMART: FAILED"
            comment = "SMART overall status only; no surface test run."
        entries.append(
            AikenComponent(
                Category="STORAGE",
                Manufacturer=_upper(drive.vendor),
                Model=_upper(drive.model),
                Serial=_s(drive.serial),
                Size=norm.format_storage_size(drive.size_bytes.value)
                if drive.size_bytes.value
                else "",
                Info1=_s(drive.media_type),
                Info2=smart,
                Info3=f"Hours: {hours:,}" if hours is not None else "",
                Tested=tested,
                TestComment=comment,
            )
        )
    return entries
