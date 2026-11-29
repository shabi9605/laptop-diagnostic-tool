"""Safely persist exactly one JSON report per scan inside the report directory."""

from __future__ import annotations

import json
import os
import re
import secrets
from datetime import datetime
from pathlib import Path

from app.models.report import AikenReport
from app.services.schema_validator import validate_report

_REPORT_ID = re.compile(r"\d{8}-\d{6}-[0-9a-f]{8}")


class InvalidReportId(ValueError):
    pass


def new_report_id(now: datetime) -> str:
    return f"{now:%Y%m%d-%H%M%S}-{secrets.token_hex(4)}"


class ReportWriter:
    def __init__(self, directory: Path) -> None:
        self._directory = directory

    @property
    def directory(self) -> Path:
        return self._directory

    def path_for(self, report_id: str) -> Path:
        """Resolve an id to a path. Strict ids make traversal impossible."""
        if not _REPORT_ID.fullmatch(report_id):
            raise InvalidReportId("Malformed report id")
        return self._directory / f"report-{report_id}.json"

    def write(self, report_id: str, report: AikenReport) -> Path:
        """Validate, then write atomically. Rewriting an id replaces that scan's file."""
        path = self.path_for(report_id)
        document = report.model_dump()
        validate_report(document)
        self._directory.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        os.replace(temporary, path)
        return path
