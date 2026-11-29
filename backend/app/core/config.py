"""Static configuration. The bind address is deliberately not configurable."""

from __future__ import annotations

import os
import sys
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
    """LDT_REPORT_DIR, else ./reports in a checkout or ~/LaptopDiagnostic when packaged."""
    override = os.environ.get("LDT_REPORT_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if is_packaged():
        return Path.home() / "LaptopDiagnostic" / "reports"
    return PACKAGE_DIR.parent.parent / "reports"
