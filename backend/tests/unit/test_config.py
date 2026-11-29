import sys
from pathlib import Path

import pytest

from app.core import config


@pytest.fixture(autouse=True)
def no_override(monkeypatch):
    monkeypatch.delenv("LDT_REPORT_DIR", raising=False)


def package(monkeypatch, folder):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(folder / "laptop-diagnostic"))


def test_packaged_reports_stay_next_to_the_program(monkeypatch, tmp_path):
    package(monkeypatch, tmp_path)
    assert config.report_directory() == tmp_path.resolve() / "reports"
    assert list(tmp_path.iterdir()) == []  # checking leaves nothing behind


def test_read_only_media_falls_back_to_the_home_folder(monkeypatch, tmp_path):
    package(monkeypatch, tmp_path / "missing")
    assert config.report_directory() == Path.home() / "LaptopDiagnostic" / "reports"


def test_override_wins(monkeypatch, tmp_path):
    package(monkeypatch, tmp_path)
    monkeypatch.setenv("LDT_REPORT_DIR", str(tmp_path / "x"))
    assert config.report_directory() == (tmp_path / "x").resolve()


def test_checkout_uses_the_project_folder(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert config.report_directory().name == "reports"
