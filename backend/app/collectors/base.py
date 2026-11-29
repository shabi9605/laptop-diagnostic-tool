"""The interface every platform collector implements."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field

from app.collectors.command import CommandError
from app.models.hardware import (
    Availability,
    BatteryInfo,
    CpuInfo,
    DisplayInfo,
    MemoryInfo,
    NetworkAdapter,
    OtherComponent,
    ScanWarning,
    Severity,
    StorageDevice,
    SystemInfo,
)


@dataclass
class Collected[T]:
    data: T
    warnings: list[ScanWarning] = field(default_factory=list)


class HardwareCollector(ABC):
    """Read-only. Methods may raise; the scan service isolates each one."""

    @abstractmethod
    def collect_system(self) -> Collected[SystemInfo]: ...

    @abstractmethod
    def collect_cpu(self) -> Collected[CpuInfo]: ...

    @abstractmethod
    def collect_memory(self) -> Collected[MemoryInfo]: ...

    @abstractmethod
    def collect_storage(self) -> Collected[list[StorageDevice]]: ...

    @abstractmethod
    def collect_batteries(self) -> Collected[list[BatteryInfo]]: ...

    @abstractmethod
    def collect_displays(self) -> Collected[list[DisplayInfo]]: ...

    @abstractmethod
    def collect_network(self) -> Collected[list[NetworkAdapter]]: ...

    @abstractmethod
    def collect_other(self) -> Collected[list[OtherComponent]]: ...


def warn(area: str, code: Availability, message: str) -> ScanWarning:
    return ScanWarning(area=area, code=code, message=message)


def info(area: str, message: str) -> ScanWarning:
    """An expected platform limit, not a problem."""
    return ScanWarning(
        area=area, code=Availability.UNSUPPORTED, message=message, severity=Severity.INFO
    )


def optional[T](area: str, action: Callable[[], T], fallback: T, warnings: list[ScanWarning]) -> T:
    """Run one sub-step; on failure record a warning and carry on."""
    try:
        return action()
    except CommandError as exc:
        warnings.append(warn(area, exc.availability, str(exc)))
        return fallback
