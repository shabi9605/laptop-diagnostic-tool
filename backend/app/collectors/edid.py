"""Parse EDID, the display's own description, shared by Linux and Windows."""

from __future__ import annotations

from app.models.hardware import DisplayInfo, found
from app.services import normalization as norm

_HEADER = b"\x00\xff\xff\xff\xff\xff\xff\x00"


def parse_edid(data: bytes, internal: bool | None, source: str = "EDID") -> DisplayInfo | None:
    """Return the display, or None when the block is not valid EDID."""
    if len(data) < 128 or data[:8] != _HEADER or sum(data[:128]) % 256 != 0:
        return None
    vendor = int.from_bytes(data[8:10], "big")
    product = int.from_bytes(data[10:12], "little")
    # Byte 16 = 0xFF means byte 17 is a model year; otherwise it is the manufacture year.
    year = 1990 + data[17] if data[17] >= 16 else None
    width = height = 0
    millimetres = (data[21] * 10, data[22] * 10)
    timing = data[54:72]
    if timing[0] or timing[1]:  # first descriptor is the preferred (native) timing
        width = timing[2] | (timing[4] & 0xF0) << 4
        height = timing[5] | (timing[7] & 0xF0) << 4
        exact = (timing[12] | (timing[14] & 0xF0) << 4, timing[13] | (timing[14] & 0x0F) << 8)
        if all(exact):  # millimetres; bytes 21-22 are only whole centimetres
            millimetres = exact
    return DisplayInfo(
        manufacturer=found(norm.decode_edid_vendor(vendor), source),
        model=found(f"{product:04X}", source),
        resolution=found(f"{width}x{height}" if width and height else None, source),
        diagonal_inches=found(norm.diagonal_inches(*millimetres), source),
        year=found(year, source),
        internal=internal,
    )
