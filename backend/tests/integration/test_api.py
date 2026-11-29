import json
import logging
import threading
import time

import pytest
from conftest import make_mac_collector
from fastapi.testclient import TestClient

from app.collectors.command import CommandPermissionDenied
from app.collectors.registry import PlatformInfo, get_collector
from app.core.keyboard import EXPECTED_CODES
from app.main import create_app
from app.services.report_writer import ReportWriter
from app.services.schema_validator import validate_report

MAC = PlatformInfo("Darwin", "macOS", "15", "arm64")


def client_for(tmp_path, collector=None, info=MAC):
    collector = collector or make_mac_collector()
    app = create_app(info, collector, ReportWriter(tmp_path))
    return TestClient(app, base_url="http://127.0.0.1")


@pytest.fixture
def client(tmp_path):
    return client_for(tmp_path)


def scan(client, body=None):
    response = client.post("/api/scans", json=body or {})
    assert response.status_code == 202
    scan_id = response.json()["scan_id"]
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        state = client.get(f"/api/scans/{scan_id}").json()
        if state["status"] != "running":
            return state
        time.sleep(0.01)
    raise AssertionError("scan did not finish")


def test_lifecycle_and_download(client, tmp_path):
    state = scan(client, {"unit_id": "U1"})
    assert state["status"] == "completed_with_warnings"  # smartctl is absent
    assert {s["status"] for s in state["stages"]} == {"done"}
    result = client.get(f"/api/scans/{state['scan_id']}/result").json()
    download = client.get(f"/api/reports/{state['report_id']}/download")
    assert download.json() == result["report"]
    validate_report(download.json())
    assert "Erasure" not in download.text
    assert download.json()["UnitID"] == "U1"
    assert len(list(tmp_path.iterdir())) == 1
    assert client.get(f"/api/reports/{state['report_id']}").json()["size_bytes"] > 0


def test_completed_without_warnings(tmp_path):
    from app.collectors.smartctl import SmartData

    collector = make_mac_collector(
        find_smartctl=lambda: "smartctl",
        read_smart=lambda *_: SmartData(passed=True, power_on_hours=5),
    )
    assert scan(client_for(tmp_path, collector))["status"] == "completed"


def test_one_failing_collector_gives_a_partial_report(tmp_path, caplog):
    collector = make_mac_collector()

    def broken():
        raise RuntimeError("SERIAL-123")

    def denied():
        raise CommandPermissionDenied("tool needs elevated permission")

    collector.collect_cpu = broken
    collector.collect_batteries = denied
    client = client_for(tmp_path, collector)
    with caplog.at_level(logging.DEBUG):
        state = scan(client)
    assert state["status"] == "completed_with_warnings"
    result = client.get(f"/api/scans/{state['scan_id']}/result").json()
    categories = {c["Category"] for c in result["report"]["sprgrddata"]}
    assert "CPU" not in categories and "STORAGE" in categories
    codes = {w["area"]: w["code"] for w in result["warnings"]}
    assert codes["cpu"] == "collection_error" and codes["batteries"] == "permission_denied"
    assert "SERIAL-123" not in json.dumps(result) + caplog.text


def test_total_failure(tmp_path):
    def run(args):
        raise CommandPermissionDenied("denied")

    state = scan(client_for(tmp_path, make_mac_collector(run)))
    # Optional sub-steps absorb failures, so force every area to fail.
    collector = make_mac_collector()
    for name in dir(collector):
        if name.startswith("collect_"):
            setattr(collector, name, lambda: run(None))
    state = scan(client_for(tmp_path / "x", collector))
    assert state["status"] == "failed" and state["error"]
    assert not (tmp_path / "x").exists()


def test_unwritable_report_directory_fails_the_scan(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("")
    state = scan(client_for(blocker / "reports"))
    assert state["status"] == "failed"
    assert state["stages"][-1]["status"] == "error"


def test_second_scan_is_refused_while_one_runs(tmp_path):
    release = threading.Event()
    collector = make_mac_collector()
    original = collector.collect_system

    def slow():
        release.wait(5)
        return original()

    collector.collect_system = slow
    client = client_for(tmp_path, collector)
    first = client.post("/api/scans", json={}).json()
    try:
        assert client.post("/api/scans", json={}).status_code == 409
        state = client.get(f"/api/scans/{first['scan_id']}").json()
        assert state["stages"][0]["status"] == "running"
        assert client.get(f"/api/scans/{first['scan_id']}/result").status_code == 409
    finally:
        release.set()


def test_keyboard_test_updates_the_same_report(client, tmp_path):
    state = scan(client)
    url = f"/api/scans/{state['scan_id']}/keyboard-test"

    def keyboard(response):
        entries = response.json()["report"]["sprgrddata"]
        return next(c for c in entries if c["Category"] == "KEYBOARD")

    entry = keyboard(client.post(url, json={"received": EXPECTED_CODES[1:]}))
    assert entry["Tested"] == "Failed" and "Backquote" in entry["TestComment"]
    entry = keyboard(client.post(url, json={"received": EXPECTED_CODES}))
    assert entry["Tested"] == "Working"
    files = list(tmp_path.iterdir())
    assert len(files) == 1
    assert entry in json.loads(files[0].read_text())["sprgrddata"]


def test_keyboard_test_requires_a_detected_keyboard(tmp_path):
    collector = make_mac_collector()
    from app.collectors.base import Collected

    collector.collect_other = lambda: Collected([])
    client = client_for(tmp_path, collector)
    state = scan(client)
    response = client.post(f"/api/scans/{state['scan_id']}/keyboard-test", json={"received": []})
    assert response.status_code == 409


def test_unsupported_platform(tmp_path):
    info = PlatformInfo("Plan9", "Plan 9", "4", "x86_64")
    assert get_collector(info) is None
    app = create_app(info, None, ReportWriter(tmp_path))
    client = TestClient(app, base_url="http://127.0.0.1")
    assert client.get("/api/health").json()["supported"] is False
    assert client.post("/api/scans", json={}).status_code == 501


@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({"Origin": "https://evil.example"}, 403),
        ({"Origin": "null"}, 403),
        ({"Host": "evil.example"}, 400),
        ({"Origin": "http://127.0.0.1:8765"}, 200),
    ],
)
def test_only_local_pages_can_use_the_api(client, headers, status):
    assert client.get("/api/health", headers=headers).status_code == status


def test_bad_input_and_unknown_ids(client):
    assert client.post("/api/scans", json={"os": "linux"}).status_code == 422
    assert client.post("/api/scans", json={"unit_id": "x" * 65}).status_code == 422
    assert client.get("/api/scans/nope").status_code == 404
    assert client.get("/api/reports/..%2F..%2Fetc/download").status_code == 404
    assert client.get("/api/reports/20260101-000000-00000000/download").status_code == 404
