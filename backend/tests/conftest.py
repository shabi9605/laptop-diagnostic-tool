from __future__ import annotations

import json
import plistlib
from collections.abc import Sequence
from pathlib import Path

import pytest

from app.collectors.command import CommandError
from app.collectors.macos.collector import MacOSCollector

FIXTURES = Path(__file__).parent / "fixtures"
MACOS = FIXTURES / "macos"
ROOT = Path(__file__).resolve().parents[2]


def fake_mac_run(args: Sequence[str]) -> bytes:
    """Replay captured (redacted) output from a real MacBook Air M4."""
    tool = args[0].rsplit("/", 1)[-1]
    if tool == "system_profiler":
        document = json.loads((MACOS / "system_profiler.json").read_text())
        return json.dumps({k: document[k] for k in args if k in document}).encode()
    if tool == "ioreg":
        if "-c" in args:
            return (MACOS / f"{args[args.index('-c') + 1]}.plist").read_bytes()
        return (MACOS / "ioreg_tree.txt").read_bytes()
    if tool == "diskutil":
        return (MACOS / f"diskutil_{args[1]}.plist").read_bytes()
    if tool == "hidutil":
        return (MACOS / "hidutil.ndjson").read_bytes()
    if tool == "sysctl":
        values = {
            "machdep.cpu.brand_string": "Apple M4",
            "hw.physicalcpu": "10",
            "hw.logicalcpu": "10",
            "hw.nperflevels": "2",
            "hw.perflevel0.name": "Performance",
            "hw.perflevel0.physicalcpu": "4",
            "hw.perflevel1.name": "Efficiency",
            "hw.perflevel1.physicalcpu": "6",
            "hw.memsize": "17179869184",
        }
        if args[1] not in values:
            raise CommandError("sysctl exited with code 1")
        return f"{args[1]}: {values[args[1]]}\n".encode()
    raise AssertionError(f"unexpected command {args}")


def make_mac_collector(run=fake_mac_run, **kwargs) -> MacOSCollector:
    kwargs.setdefault("display_sizes", lambda: {(0x610, 0xA062): 13.6})
    kwargs.setdefault("find_smartctl", lambda: None)
    return MacOSCollector(run=run, **kwargs)


@pytest.fixture
def mac_collector() -> MacOSCollector:
    return make_mac_collector()


@pytest.fixture
def sample_report() -> dict:
    return json.loads((ROOT / "aiken-report-sample.json").read_text())


@pytest.fixture
def disk_info() -> dict:
    return plistlib.loads((MACOS / "diskutil_info.plist").read_bytes())
