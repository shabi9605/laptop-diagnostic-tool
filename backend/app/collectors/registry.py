"""Select the collector from the detected OS. There is no manual override."""

from __future__ import annotations

import platform
from dataclasses import dataclass

from app.collectors.base import HardwareCollector


@dataclass(frozen=True)
class PlatformInfo:
    system: str
    os_name: str
    os_version: str
    architecture: str


def detect_platform() -> PlatformInfo:
    system = platform.system()
    if system == "Darwin":
        return PlatformInfo(system, "macOS", platform.mac_ver()[0], platform.machine())
    return PlatformInfo(system, system or "Unknown", platform.release(), platform.machine())


def get_collector(info: PlatformInfo) -> HardwareCollector | None:
    """Return the collector for this OS, or None when it is unsupported."""
    if info.system == "Darwin":
        from app.collectors.macos.collector import MacOSCollector

        return MacOSCollector()
    return None
