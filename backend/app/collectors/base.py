"""The interface every platform collector implements."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from app.models.hardware import (
    BatteryInfo,
    CpuInfo,
    DisplayInfo,
    MemoryInfo,
    NetworkAdapter,
    OtherComponent,
    ScanWarning,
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
