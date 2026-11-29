"""Normalized, platform-neutral hardware model. Units are explicit in field names."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class Availability(StrEnum):
    DETECTED = "detected"
    UNAVAILABLE = "unavailable"
    UNSUPPORTED = "unsupported"
    PERMISSION_DENIED = "permission_denied"
    COLLECTION_ERROR = "collection_error"


class Reading[T](BaseModel):
    """One collected value plus where it came from, or why it is missing."""

    value: T | None = None
    status: Availability = Availability.UNAVAILABLE
    source: str = ""


def found[T](value: T | None, source: str) -> Reading[T]:
    """Detected when a usable value exists, otherwise unavailable."""
    if value is None or value == "":
        return Reading(source=source)
    return Reading(value=value, status=Availability.DETECTED, source=source)


class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"


class ScanWarning(BaseModel):
    area: str
    code: Availability
    message: str
    severity: Severity = Severity.WARNING


def _t() -> Reading[str]:
    return Reading[str]()


def _i() -> Reading[int]:
    return Reading[int]()


def _f() -> Reading[float]:
    return Reading[float]()


def _b() -> Reading[bool]:
    return Reading[bool]()


class SystemInfo(BaseModel):
    manufacturer: Reading[str] = Field(default_factory=_t)
    model: Reading[str] = Field(default_factory=_t)
    serial: Reading[str] = Field(default_factory=_t)
    part_number: Reading[str] = Field(default_factory=_t)
    uuid: Reading[str] = Field(default_factory=_t)
    board_manufacturer: Reading[str] = Field(default_factory=_t)
    board_model: Reading[str] = Field(default_factory=_t)
    board_serial: Reading[str] = Field(default_factory=_t)
    firmware: Reading[str] = Field(default_factory=_t)
    memory_slots: Reading[int] = Field(default_factory=_i)


class CpuInfo(BaseModel):
    vendor: Reading[str] = Field(default_factory=_t)
    model: Reading[str] = Field(default_factory=_t)
    physical_cores: Reading[int] = Field(default_factory=_i)
    logical_cores: Reading[int] = Field(default_factory=_i)
    base_speed_hz: Reading[int] = Field(default_factory=_i)
    generation: Reading[str] = Field(default_factory=_t)
    core_layout: Reading[str] = Field(default_factory=_t)


class MemoryModule(BaseModel):
    size_bytes: Reading[int] = Field(default_factory=_i)
    memory_type: Reading[str] = Field(default_factory=_t)
    speed_mhz: Reading[int] = Field(default_factory=_i)
    manufacturer: Reading[str] = Field(default_factory=_t)
    part_number: Reading[str] = Field(default_factory=_t)
    serial: Reading[str] = Field(default_factory=_t)
    slot: Reading[str] = Field(default_factory=_t)
    soldered: bool = False


class MemoryInfo(BaseModel):
    total_bytes: Reading[int] = Field(default_factory=_i)
    modules: list[MemoryModule] = Field(default_factory=list)


class StorageDevice(BaseModel):
    device: str
    model: Reading[str] = Field(default_factory=_t)
    vendor: Reading[str] = Field(default_factory=_t)
    serial: Reading[str] = Field(default_factory=_t)
    size_bytes: Reading[int] = Field(default_factory=_i)
    media_type: Reading[str] = Field(default_factory=_t)
    smart_passed: Reading[bool] = Field(default_factory=_b)
    power_on_hours: Reading[int] = Field(default_factory=_i)
    internal: bool | None = None


class BatteryInfo(BaseModel):
    manufacturer: Reading[str] = Field(default_factory=_t)
    model: Reading[str] = Field(default_factory=_t)
    serial: Reading[str] = Field(default_factory=_t)
    capacity_unit: Literal["mAh", "mWh"] = "mAh"
    design_capacity: Reading[int] = Field(default_factory=_i)
    full_charge_capacity: Reading[int] = Field(default_factory=_i)
    charge_percent: Reading[int] = Field(default_factory=_i)
    health_percent: Reading[float] = Field(default_factory=_f)
    cycle_count: Reading[int] = Field(default_factory=_i)
    os_condition: Reading[str] = Field(default_factory=_t)


class DisplayInfo(BaseModel):
    manufacturer: Reading[str] = Field(default_factory=_t)
    model: Reading[str] = Field(default_factory=_t)
    resolution: Reading[str] = Field(default_factory=_t)
    diagonal_inches: Reading[float] = Field(default_factory=_f)
    year: Reading[int] = Field(default_factory=_i)
    internal: bool | None = None


class AdapterKind(StrEnum):
    WIFI = "WIFI"
    BLUETOOTH = "BLUETOOTH"
    LAN = "LAN"


class NetworkAdapter(BaseModel):
    kind: AdapterKind
    manufacturer: Reading[str] = Field(default_factory=_t)
    model: Reading[str] = Field(default_factory=_t)
    capability: Reading[str] = Field(default_factory=_t)


class OtherCategory(StrEnum):
    VIDEO = "VIDEO"
    AUDIO = "AUDIO"
    MICROPHONE = "MICROPHONE"
    WEBCAM = "WEBCAM"
    KEYBOARD = "KEYBOARD"
    TOUCHPAD = "TOUCHPAD"
    PORT = "PORT"
    SECURITY = "SECURITY"
    COA = "COA"


class OtherComponent(BaseModel):
    category: OtherCategory
    manufacturer: Reading[str] = Field(default_factory=_t)
    model: Reading[str] = Field(default_factory=_t)
    count: int | None = None
    info1: str = ""
    info2: str = ""


class HardwareSnapshot(BaseModel):
    system: SystemInfo = Field(default_factory=SystemInfo)
    cpu: CpuInfo | None = None
    memory: MemoryInfo = Field(default_factory=MemoryInfo)
    storage: list[StorageDevice] = Field(default_factory=list)
    batteries: list[BatteryInfo] = Field(default_factory=list)
    displays: list[DisplayInfo] = Field(default_factory=list)
    network: list[NetworkAdapter] = Field(default_factory=list)
    other: list[OtherComponent] = Field(default_factory=list)
