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


# Platforms checked on real hardware. Extend only after a real-device test.
_VERIFIED = {("Darwin", "arm64")}


def is_verified(info: PlatformInfo) -> bool:
    return (info.system, info.architecture) in _VERIFIED


def detect_platform() -> PlatformInfo:
    system = platform.system()
    if system == "Darwin":
        return PlatformInfo(system, "macOS", platform.mac_ver()[0], platform.machine())
    if system == "Linux":
        return PlatformInfo(system, "Linux", _linux_name(), platform.machine())
    return PlatformInfo(system, system or "Unknown", platform.release(), platform.machine())


def _linux_name() -> str:
    try:
        return platform.freedesktop_os_release().get("PRETTY_NAME", platform.release())
    except OSError:
        return platform.release()


def get_collector(info: PlatformInfo) -> HardwareCollector | None:
    """Return the collector for this OS, or None when it is unsupported."""
    if info.system == "Darwin":
        from app.collectors.macos.collector import MacOSCollector

        return MacOSCollector()
    if info.system == "Linux":
        from app.collectors.linux.collector import LinuxCollector

        return LinuxCollector()
    if info.system == "Windows":
        from app.collectors.windows.collector import WindowsCollector

        return WindowsCollector()
    return None
