"""Platform-neutral value cleaning and unit formatting."""

from __future__ import annotations

import math
import re

# Strings some firmware returns instead of leaving a field blank.
_PLACEHOLDERS = {
    "",
    "0",
    "none",
    "n/a",
    "unknown",
    "not specified",
    "not available",
    "default string",
    "to be filled by o.e.m.",
    "system serial number",
    "system product name",
    "system manufacturer",
    "no dimm",
    "(null)",
}

GB = 1000**3
GIB = 1024**3


def clean_text(value: object) -> str | None:
    """Trim and collapse whitespace; firmware placeholders become None."""
    if value is None:
        return None
    text = re.sub(r"\s+", " ", str(value).replace("\x00", "")).strip()
    return None if text.lower() in _PLACEHOLDERS else text


def positive_int(value: object) -> int | None:
    """Return a positive integer, or None when the value is not one."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = int(str(value).strip())
    except ValueError:
        return None
    return number if number > 0 else None


def format_storage_size(size_bytes: int) -> str:
    """Decimal units, as drives are sold (512 GB, 1 TB)."""
    gigabytes = round(size_bytes / GB)
    return f"{gigabytes} GB" if gigabytes < 1000 else f"{round(size_bytes / (1000 * GB), 2):g} TB"


def format_memory_size(size_bytes: int) -> str:
    """Binary units, as memory is sold (16 GB means 16 GiB)."""
    return f"{size_bytes / GIB:g} GB"


def format_ghz(hertz: int) -> str:
    return f"{hertz / 1e9:.2f} GHz"


def battery_health_percent(full_charge: int | None, design: int | None) -> float | None:
    """Full-charge / design capacity * 100. Not the charge level. Uncapped."""
    if not full_charge or not design:
        return None
    return round(full_charge / design * 100, 1)


def diagonal_inches(width_mm: float, height_mm: float) -> float | None:
    """Diagonal from physical dimensions, or None if they are not plausible."""
    if width_mm <= 0 or height_mm <= 0:
        return None
    inches = math.hypot(width_mm, height_mm) / 25.4
    return round(inches, 1) if 5 <= inches <= 120 else None


def decode_edid_vendor(vendor_id: int) -> str | None:
    """Decode a 16-bit EDID/PNP manufacturer id to its three-letter code."""
    letters = [(vendor_id >> shift) & 0x1F for shift in (10, 5, 0)]
    if not all(1 <= letter <= 26 for letter in letters):
        return None
    return "".join(chr(64 + letter) for letter in letters)


def normalize_resolution(text: str) -> str | None:
    match = re.search(r"(\d{3,5})\s*x\s*(\d{3,5})", text)
    return f"{match[1]}x{match[2]}" if match else None


def wifi_generation(phy_modes: str) -> str | None:
    """Newest 802.11 amendment, in the sample's style ('AX')."""
    for mode in ("be", "ax", "ac", "n", "g", "a", "b"):
        if re.search(rf"(?<![a-z]){mode}(?![a-z])", phy_modes.lower()):
            return mode.upper()
    return None
