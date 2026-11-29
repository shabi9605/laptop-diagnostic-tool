"""Launcher: start the local server and open the UI, or scan once from a terminal."""

from __future__ import annotations

import argparse
import logging
import socket
import sys
import threading
import webbrowser

import uvicorn

from app.collectors.registry import detect_platform, get_collector
from app.core.config import APP_NAME, APP_VERSION, DEFAULT_PORT, HOST, STATIC_DIR, report_directory
from app.main import create_app
from app.models.scan import InventoryInput
from app.services.report_writer import ReportWriter
from app.services.scan_service import ScanService


def _port() -> int:
    """The default port, or any free one if it is taken."""
    for candidate in (DEFAULT_PORT, 0):
        with socket.socket() as sock:
            try:
                sock.bind((HOST, candidate))
            except OSError:
                continue
            return int(sock.getsockname()[1])
    raise RuntimeError("No free local port")


def scan_once() -> int:
    info = detect_platform()
    collector = get_collector(info)
    if collector is None:
        print(f"{info.os_name} is not supported yet.", file=sys.stderr)
        return 2
    writer = ReportWriter(report_directory())
    service = ScanService(collector, writer)
    state = service.state(service.start(InventoryInput(), background=False).scan_id)
    if state.report_id is None:
        print(f"Scan failed: {state.error}", file=sys.stderr)
        return 1
    for warning in service.result(state.scan_id).warnings:
        print(f"[{warning.severity}] {warning.message}", file=sys.stderr)
    print(writer.path_for(state.report_id))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog=APP_NAME, description="Read-only laptop diagnostic")
    parser.add_argument("--version", action="version", version=APP_VERSION)
    parser.add_argument("--scan-once", action="store_true", help="scan, save a report and exit")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    if args.scan_once:
        return scan_once()

    port = _port()
    url = f"http://{HOST}:{port}/"
    print(f"{APP_NAME} {APP_VERSION} - {url}  (Ctrl+C to stop)")
    if not STATIC_DIR.is_dir():
        print("UI is not built yet: run scripts/build_frontend.sh", file=sys.stderr)
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    uvicorn.run(create_app(), host=HOST, port=port, log_level="warning", access_log=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
