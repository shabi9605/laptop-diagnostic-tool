from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.services.report_writer import InvalidReportId, ReportWriter

router = APIRouter(prefix="/api/reports")


class ReportMetadata(BaseModel):
    report_id: str
    filename: str
    size_bytes: int
    modified_at: datetime


def _path(request: Request, report_id: str) -> Path:
    writer: ReportWriter = request.app.state.writer
    try:
        path = writer.path_for(report_id)
    except InvalidReportId:
        raise HTTPException(404, "Report not found.") from None
    if not path.is_file():
        raise HTTPException(404, "Report not found.")
    return path


@router.get("/{report_id}")
def report_metadata(request: Request, report_id: str) -> ReportMetadata:
    path = _path(request, report_id)
    stat = path.stat()
    return ReportMetadata(
        report_id=report_id,
        filename=path.name,
        size_bytes=stat.st_size,
        modified_at=datetime.fromtimestamp(stat.st_mtime),
    )


@router.get("/{report_id}/download")
def download_report(request: Request, report_id: str) -> FileResponse:
    path = _path(request, report_id)
    return FileResponse(path, media_type="application/json", filename=path.name)
