"""Static configuration. The bind address is deliberately not configurable."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

APP_NAME = "Laptop Diagnostic"
APP_VERSION = "0.1.0"
HOST = "127.0.0.1"
DEFAULT_PORT = 8765

PACKAGE_DIR = Path(__file__).resolve().parent.parent
SCHEMA_PATH = PACKAGE_DIR / "schemas" / "aiken-report.schema.json"
STATIC_DIR = PACKAGE_DIR / "static"


def is_packaged() -> bool:
    return bool(getattr(sys, "frozen", False))


def report_directory() -> Path:
    """Where reports go: LDT_REPORT_DIR; ./reports in a checkout; packaged, a `reports`
    folder next to the program (so a USB stick keeps them), or the home folder when that
    place is read-only."""
    override = os.environ.get("LDT_REPORT_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if is_packaged():
        program = Path(sys.executable).resolve().parent
        if _is_writable(program):
            return program / "reports"
        return Path.home() / "LaptopDiagnostic" / "reports"
    return PACKAGE_DIR.parent.parent / "reports"


def _is_writable(directory: Path) -> bool:
    """Try it: permission bits are not reliable on Windows or read-only media."""
    try:
        with tempfile.TemporaryFile(dir=directory):
            return True
    except OSError:
        return False
