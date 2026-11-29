"""Copy a report with every identifying value replaced: redact_report.py IN OUT."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def redact(report: dict) -> dict:
    counter = 0

    def placeholder() -> str:
        nonlocal counter
        counter += 1
        return f"SAMPLE{counter:04d}"

    if report["SerialNumber"]:
        report["SerialNumber"] = placeholder()
    for key in ("UnitID", "LotID", "User"):
        if report[key]:
            report[key] = placeholder()
    for component in report["sprgrddata"]:
        if component["Serial"]:
            component["Serial"] = placeholder()
        if component["Category"] == "BOARD" and component["Info2"]:
            component["Info2"] = "00000000-0000-0000-0000-000000000000"
    return report


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    document = redact(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    Path(sys.argv[2]).write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
