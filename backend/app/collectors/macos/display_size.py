"""Physical display size from CoreGraphics (read-only queries)."""

from __future__ import annotations

import ctypes

from app.services.normalization import diagonal_inches

_LIBRARY = "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"
_MAX_DISPLAYS = 16
# CoreGraphics assumes 72 dpi when a display has no EDID size; that is not a measurement.
_FALLBACK_PX_PER_MM = 72 / 25.4


class _CGSize(ctypes.Structure):
    _fields_ = [("width", ctypes.c_double), ("height", ctypes.c_double)]


def is_assumed_size(pixels_wide: int, width_mm: float) -> bool:
    return width_mm > 0 and abs(pixels_wide / width_mm - _FALLBACK_PX_PER_MM) < 0.01


def read_display_sizes() -> dict[tuple[int, int], float]:
    """Map (EDID vendor, product) to diagonal inches. Empty without a GUI session."""
    cg = ctypes.CDLL(_LIBRARY)
    cg.CGDisplayScreenSize.restype = _CGSize
    cg.CGDisplayPixelsWide.restype = ctypes.c_size_t
    ids = (ctypes.c_uint32 * _MAX_DISPLAYS)()
    count = ctypes.c_uint32()
    if cg.CGGetOnlineDisplayList(_MAX_DISPLAYS, ids, ctypes.byref(count)) != 0:
        return {}
    sizes = {}
    for index in range(count.value):
        display = ctypes.c_uint32(ids[index])
        size = cg.CGDisplayScreenSize(display)
        if is_assumed_size(cg.CGDisplayPixelsWide(display), size.width):
            continue
        inches = diagonal_inches(size.width, size.height)
        if inches is not None:
            key = (cg.CGDisplayVendorNumber(display), cg.CGDisplayModelNumber(display))
            sizes[key] = inches
    return sizes
