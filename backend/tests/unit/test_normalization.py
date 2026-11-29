import pytest

from app.services import normalization as n


@pytest.mark.parametrize("value", [None, "", "  ", "To Be Filled By O.E.M.", "Default string"])
def test_placeholders_become_none(value):
    assert n.clean_text(value) is None


def test_text_is_trimmed():
    assert n.clean_text("  A \x00 B ") == "A B"


@pytest.mark.parametrize(
    ("full", "design", "expected"),
    [(3752, 3685, 101.8), (4623, 4629, 99.9), (None, 1, None), (1, 0, None)],
)
def test_battery_health(full, design, expected):
    assert n.battery_health_percent(full, design) == expected


def test_edid_vendor():
    assert n.decode_edid_vendor(0x610) == "APP"
    assert n.decode_edid_vendor(0) is None


def test_diagonal():
    assert n.diagonal_inches(290.57, 188.97) == 13.6
    assert n.diagonal_inches(0, 10) is None


@pytest.mark.parametrize(
    ("modes", "expected"),
    [("802.11 a/b/g/n/ac/ax", "AX"), ("802.11 a/b/g/n/ac", "AC"), ("802.11 be", "BE"), ("", None)],
)
def test_wifi_generation(modes, expected):
    assert n.wifi_generation(modes) == expected
