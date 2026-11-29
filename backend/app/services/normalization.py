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
    return f"{round(size_bytes / GIB, 1):g} GB"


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


_MAKER_NAMES = {
    "hewlett-packard": "HP",
    "asustek computer": "ASUS",
    "genuineintel": "Intel",
    "authenticamd": "AMD",
    "advanced micro devices": "AMD",
    "sk hynix": "Hynix",
    "western digital": "WD",
    # JEDEC ids some firmware returns instead of a memory maker's name.
    "80ad": "Hynix",
    "80ce": "Samsung",
    "802c": "Micron",
    "0198": "Kingston",
    "859b": "Crucial",
}
_COMPANY_SUFFIX = re.compile(
    r"[,\s]+(inc|incorporated|corp|corporation|co|ltd|llc|gmbh|semiconductor)\.?$", re.IGNORECASE
)
_KNOWN_MAKERS = (
    "Intel",
    "AMD",
    "NVIDIA",
    "Realtek",
    "Qualcomm Atheros",
    "Qualcomm",
    "Broadcom",
    "MediaTek",
    "Samsung",
    "SK hynix",
    "Hynix",
    "Toshiba",
    "KIOXIA",
    "Micron",
    "Crucial",
    "Kingston",
    "SanDisk",
    "WDC",
    "WD",
    "Seagate",
    "Hitachi",
    "HGST",
    "LITEON",
    "Apple",
    "Conexant",
    "Marvell",
    "Killer",
)


def short_maker(value: object) -> str | None:
    """Drop company suffixes and unify common aliases ('Dell Inc.' -> 'Dell')."""
    text = clean_text(re.sub(r"\((R|TM|C)\)", "", str(value or ""), flags=re.IGNORECASE))
    while text and (shorter := _COMPANY_SUFFIX.sub("", text)) != text:
        text = shorter
    if not text:
        return None
    key = text.lower()
    if re.fullmatch(r"[0-9a-f]{12}|[0-9a-f]{4}", key):
        key = key[:4]
    return _MAKER_NAMES.get(key, text)


def split_maker(description: object) -> tuple[str | None, str | None]:
    """Split 'Intel(R) Wi-Fi 6 AX201' into maker and model. Unknown makers stay None."""
    text = clean_text(re.sub(r"\((R|TM|C)\)", "", str(description or ""), flags=re.IGNORECASE))
    if not text:
        return None, None
    for maker in _KNOWN_MAKERS:
        if re.match(rf"{re.escape(maker)}\b", text, re.IGNORECASE):
            rest = re.sub(r"^\s*(Corporation|Corp\.?|Inc\.?)\s+", "", text[len(maker) :])
            return short_maker(maker), clean_text(rest) or text
    return None, text


def system_model(
    maker: str | None, product: object, version: object, sku: object
) -> tuple[str | None, str | None]:
    """Return (model, part number). Lenovo puts the machine type in the product name."""
    name, friendly = clean_text(product), clean_text(version)
    if maker and maker.lower() == "lenovo" and friendly and name:
        return friendly, name
    return name, clean_text(sku)


def clean_cpu_name(brand: object, vendor: str | None) -> str | None:
    """'11th Gen Intel(R) Core(TM) i5-1145G7 @ 2.60GHz' -> 'Core i5-1145G7 2.60 GHz'."""
    text = re.sub(r"\((R|TM)\)", " ", str(brand or ""), flags=re.IGNORECASE)
    text = re.sub(r"^\s*\d+(st|nd|rd|th) Gen\s+", "", text, flags=re.IGNORECASE)
    if vendor:
        text = re.sub(rf"^\s*{re.escape(vendor)}\s+", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\bCPU\b|@", " ", text)
    return clean_text(re.sub(r"(\d)\s*GHz", r"\1 GHz", text, flags=re.IGNORECASE))


def base_speed_from_name(brand: object) -> int | None:
    match = re.search(r"@\s*([\d.]+)\s*GHz", str(brand or ""), re.IGNORECASE)
    return round(float(match[1]) * 1e9) if match else None


def intel_generation(model: str | None) -> str | None:
    """'i5 11th GEN', in the sample's style, from the Core i-series model number."""
    match = re.search(r"\b(i[3579])-(\d{4,5})(?!\d)", model or "", re.IGNORECASE)
    if not match:
        return None
    digits = match[2]
    generation = int(digits[:2] if len(digits) == 5 or digits[0] == "1" else digits[0])
    suffix = {2: "nd", 3: "rd"}.get(generation, "th")
    return f"{match[1].lower()} {generation}{suffix} GEN"


def wifi_generation_from_iw(listing: str) -> str | None:
    """Newest generation from `iw list` capability headings."""
    for marker, name in (("EHT ", "BE"), ("HE PHY", "AX"), ("VHT Capab", "AC"), ("HT20", "N")):
        if marker in listing:
            return name
    return None
