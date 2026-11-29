"""Optional smartctl support, shared by every platform."""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from app.collectors.base import warn
from app.collectors.command import CommandError, CommandPermissionDenied, parse_json, run_command
from app.models.hardware import Availability, ScanWarning, StorageDevice, found
from app.services.normalization import clean_text

# Apps started from a file manager often have a minimal PATH.
_SEARCH = (
    "/opt/homebrew/bin",
    "/opt/homebrew/sbin",
    "/usr/local/bin",
    "/usr/local/sbin",
    "/usr/sbin",
    "/usr/bin",
    r"C:\Program Files\smartmontools\bin",
)


class SmartData(BaseModel):
    passed: bool | None = None
    power_on_hours: int | None = None
    model: str | None = None
    serial: str | None = None


def find_smartctl() -> str | None:
    bundle = getattr(sys, "_MEIPASS", None)
    name = "smartctl.exe" if os.name == "nt" else "smartctl"
    if bundle and (Path(bundle) / name).is_file():
        return str(Path(bundle) / name)
    return shutil.which("smartctl") or shutil.which("smartctl", path=os.pathsep.join(_SEARCH))


def read_smart(smartctl: str, device: str) -> SmartData:
    """Read attributes only (-a). Never starts a self-test or changes a setting."""
    output = run_command([smartctl, "-j", "-a", device], timeout=15, allow_nonzero=True)
    return parse_smart(parse_json(output, "smartctl"))


def apply_smart(
    drive: StorageDevice,
    tool: str,
    path: str,
    warnings: list[ScanWarning],
    read: Callable[[str, str], SmartData],
) -> None:
    """Merge smartctl data into a drive; on failure keep the drive and add a warning."""
    try:
        data = read(tool, path)
    except CommandError as exc:
        drive.power_on_hours.status = exc.availability
        warnings.append(warn("storage", exc.availability, f"{drive.device}: {exc}"))
        return
    drive.power_on_hours = found(data.power_on_hours, "smartctl")
    if data.passed is not None:
        drive.smart_passed = found(data.passed, "smartctl")
    if drive.serial.value is None:
        drive.serial = found(data.serial, "smartctl")


def missing_smartctl() -> ScanWarning:
    return warn(
        "storage",
        Availability.UNSUPPORTED,
        "Power-on hours need smartctl (smartmontools), which is not installed.",
    )


def parse_smart(document: dict[str, Any]) -> SmartData:
    status = document.get("smart_status", {}).get("passed")
    hours = document.get("power_on_time", {}).get("hours")
    data = SmartData(
        passed=status if isinstance(status, bool) else None,
        power_on_hours=hours if isinstance(hours, int) else None,
        model=clean_text(document.get("model_name")),
        serial=clean_text(document.get("serial_number")),
    )
    if data.passed is None and data.power_on_hours is None:
        messages = " ".join(
            str(m.get("string", "")) for m in document.get("smartctl", {}).get("messages", [])
        ).lower()
        if "permission" in messages or "not permitted" in messages:
            raise CommandPermissionDenied("smartctl needs elevated permission")
        raise CommandError("smartctl returned no SMART data for this drive")
    return data
