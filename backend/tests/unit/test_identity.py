import pytest
from synthetic import make_edid

from app.collectors.edid import parse_edid
from app.collectors.registry import PlatformInfo, get_collector, is_verified
from app.services import normalization as n


@pytest.mark.parametrize(
    ("system", "name"),
    [("Darwin", "MacOSCollector"), ("Linux", "LinuxCollector"), ("Windows", "WindowsCollector")],
)
def test_collector_is_chosen_from_the_detected_os(system, name):
    assert type(get_collector(PlatformInfo(system, system, "1", "x86_64"))).__name__ == name


def test_only_tested_platforms_are_verified():
    assert is_verified(PlatformInfo("Darwin", "macOS", "15", "arm64"))
    for system, arch in (("Darwin", "x86_64"), ("Linux", "x86_64"), ("Windows", "AMD64")):
        assert not is_verified(PlatformInfo(system, system, "1", arch))


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        ("Core i5-1145G7", "i5 11th GEN"),
        ("Core i7-8550U", "i7 8th GEN"),
        ("Core i5-10210U", "i5 10th GEN"),
        ("Core i5-1240P", "i5 12th GEN"),
        ("Core i5-3320M", "i5 3rd GEN"),
        ("Core i7-620M", None),
        ("Ryzen 5 PRO 4650U", None),
        (None, None),
    ],
)
def test_intel_generation(model, expected):
    assert n.intel_generation(model) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Dell Inc.", "Dell"),
        ("Hewlett-Packard Company Co., Ltd.", "Hewlett-Packard Company"),
        ("ASUSTeK COMPUTER INC.", "ASUS"),
        ("80CE000080CE", "Samsung"),
        ("ABCD", "ABCD"),
        ("", None),
    ],
)
def test_short_maker(raw, expected):
    assert n.short_maker(raw) == expected


def test_amd_name():
    name = n.clean_cpu_name("AMD Ryzen 5 PRO 4650U with Radeon Graphics", "AMD")
    assert name == "Ryzen 5 PRO 4650U with Radeon Graphics"


def test_unknown_maker_is_not_guessed():
    assert n.split_maker("Foo Adapter 1") == (None, "Foo Adapter 1")


def test_edid_rejects_bad_checksum_and_short_data():
    data = bytearray(make_edid())
    data[60] ^= 1
    assert parse_edid(bytes(data), True) is None
    assert parse_edid(b"", True) is None
