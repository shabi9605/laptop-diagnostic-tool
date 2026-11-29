from fastapi import APIRouter, HTTPException, Request

from app.models.scan import InventoryInput, KeyboardTestRequest, ScanResult, ScanState
from app.services.scan_service import (
    KeyboardNotDetected,
    ScanInProgress,
    ScanNotFound,
    ScanNotReady,
    ScanService,
)

router = APIRouter(prefix="/api/scans")


def _service(request: Request) -> ScanService:
    service: ScanService | None = request.app.state.scans
    if service is None:
        raise HTTPException(501, "This operating system is not supported yet.")
    return service


@router.post("", status_code=202)
def start_scan(request: Request, inventory: InventoryInput) -> ScanState:
    try:
        return _service(request).start(inventory)
    except ScanInProgress:
        raise HTTPException(409, "A scan is already running.") from None


@router.get("/{scan_id}")
def scan_state(request: Request, scan_id: str) -> ScanState:
    try:
        return _service(request).state(scan_id)
    except ScanNotFound:
        raise HTTPException(404, "Scan not found.") from None


@router.get("/{scan_id}/result")
def scan_result(request: Request, scan_id: str) -> ScanResult:
    try:
        return _service(request).result(scan_id)
    except ScanNotFound:
        raise HTTPException(404, "Scan not found.") from None
    except ScanNotReady:
        raise HTTPException(409, "No result: the scan is still running or failed.") from None


@router.post("/{scan_id}/keyboard-test")
def keyboard_test(request: Request, scan_id: str, body: KeyboardTestRequest) -> ScanResult:
    try:
        return _service(request).submit_keyboard_test(scan_id, body.received)
    except ScanNotFound:
        raise HTTPException(404, "Scan not found.") from None
    except ScanNotReady:
        raise HTTPException(409, "No result: the scan is still running or failed.") from None
    except KeyboardNotDetected:
        raise HTTPException(409, "No built-in keyboard was detected.") from None
