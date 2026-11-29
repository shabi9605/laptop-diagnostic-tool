"""Scan lifecycle and API request/response models."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models.hardware import HardwareSnapshot, ScanWarning
from app.models.report import AikenReport

OperatorText = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=64, pattern=r"^[^\x00-\x1f\x7f]*$")
]


class InventoryInput(BaseModel):
    """Values hardware cannot supply. All optional; blank stays blank in the report."""

    model_config = ConfigDict(extra="forbid")

    unit_id: OperatorText = ""
    lot_id: OperatorText = ""
    grade: OperatorText = ""
    user: OperatorText = ""


class ScanStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    COMPLETED_WITH_WARNINGS = "completed_with_warnings"
    FAILED = "failed"


class StageStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    ERROR = "error"


class Stage(BaseModel):
    key: str
    label: str
    status: StageStatus = StageStatus.PENDING


class KeyboardTest(BaseModel):
    passed: bool
    received: int
    expected: int
    missing: list[str]


class ScanState(BaseModel):
    scan_id: str
    status: ScanStatus
    started_at: datetime
    finished_at: datetime | None = None
    stages: list[Stage]
    warning_count: int = 0
    report_id: str | None = None
    error: str | None = None

    @property
    def is_active(self) -> bool:
        return self.status is ScanStatus.RUNNING


class ScanResult(BaseModel):
    scan_id: str
    status: ScanStatus
    hardware: HardwareSnapshot
    warnings: list[ScanWarning]
    report_id: str
    report: AikenReport
    keyboard_test: KeyboardTest | None = None


class KeyboardTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    received: list[Annotated[str, StringConstraints(max_length=32)]] = Field(max_length=256)
