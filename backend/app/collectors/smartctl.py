"""Optional smartctl support, shared by every platform."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from app.collectors.command import CommandError, CommandPermissionDenied, parse_json, run_command
from app.services.normalization import clean_text

# Apps started from a file manager often have a minimal PATH.
_SEARCH = (
    "/opt/homebrew/bin",
    "/opt/homebrew/sbin",
    "/usr/local/bin",
    "/usr/local/sbin",
    "/usr/sbin",
    "/usr/bin",
)


class SmartData(BaseModel):
    passed: bool | None = None
    power_on_hours: int | None = None
    model: str | None = None
    serial: str | None = None


def find_smartctl() -> str | None:
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle and (Path(bundle) / "smartctl").is_file():
        return str(Path(bundle) / "smartctl")
    return shutil.which("smartctl") or shutil.which("smartctl", path=":".join(_SEARCH))


def read_smart(smartctl: str, device: str) -> SmartData:
    """Read attributes only (-a). Never starts a self-test or changes a setting."""
    output = run_command([smartctl, "-j", "-a", device], timeout=15, allow_nonzero=True)
    return parse_smart(parse_json(output, "smartctl"))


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
