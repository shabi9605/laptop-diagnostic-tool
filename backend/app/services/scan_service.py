"""Scan orchestration and in-memory job state."""

from __future__ import annotations

import logging
import threading
import uuid
from collections.abc import Callable
from datetime import datetime

from app.collectors.base import Collected, HardwareCollector
from app.collectors.command import CommandError
from app.core.keyboard import EXPECTED_CODES
from app.models.hardware import Availability, HardwareSnapshot, ScanWarning, Severity
from app.models.scan import (
    InventoryInput,
    KeyboardTest,
    ScanResult,
    ScanState,
    ScanStatus,
    Stage,
    StageStatus,
)
from app.services.aiken_mapper import map_report
from app.services.report_writer import ReportWriter, new_report_id

logger = logging.getLogger(__name__)

# (snapshot attribute, label, collector method)
STAGES: list[tuple[str, str, str]] = [
    ("system", "System, board and firmware", "collect_system"),
    ("cpu", "Processor", "collect_cpu"),
    ("memory", "Memory", "collect_memory"),
    ("storage", "Storage and SMART", "collect_storage"),
    ("batteries", "Battery", "collect_batteries"),
    ("displays", "Display", "collect_displays"),
    ("network", "Network adapters", "collect_network"),
    ("other", "Graphics, audio, camera, input, ports", "collect_other"),
]
REPORT_STAGE = "report"


class ScanInProgress(Exception):
    pass


class ScanNotFound(Exception):
    pass


class ScanNotReady(Exception):
    pass


class KeyboardNotDetected(Exception):
    pass


class _Job:
    def __init__(self, state: ScanState, inventory: InventoryInput) -> None:
        self.state = state
        self.inventory = inventory
        self.snapshot = HardwareSnapshot()
        self.warnings: list[ScanWarning] = []
        self.audited_at = state.started_at
        self.result: ScanResult | None = None


class ScanService:
    def __init__(
        self,
        collector: HardwareCollector,
        writer: ReportWriter,
        clock: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._collector = collector
        self._writer = writer
        self._clock = clock
        self._jobs: dict[str, _Job] = {}
        self._lock = threading.Lock()

    def start(self, inventory: InventoryInput, background: bool = True) -> ScanState:
        """Begin a scan. Only one may run at a time."""
        with self._lock:
            if any(job.state.is_active for job in self._jobs.values()):
                raise ScanInProgress
            stages = [Stage(key=key, label=label) for key, label, _ in STAGES]
            stages.append(Stage(key=REPORT_STAGE, label="Validate and save report"))
            state = ScanState(
                scan_id=uuid.uuid4().hex,
                status=ScanStatus.RUNNING,
                started_at=self._clock(),
                stages=stages,
            )
            job = _Job(state, inventory)
            self._jobs[state.scan_id] = job
            initial = state.model_copy(deep=True)
        if background:
            threading.Thread(target=self._run, args=(job,), daemon=True).start()
        else:
            self._run(job)
        return initial

    def state(self, scan_id: str) -> ScanState:
        with self._lock:
            return self._job(scan_id).state.model_copy(deep=True)

    def result(self, scan_id: str) -> ScanResult:
        with self._lock:
            job = self._job(scan_id)
            if job.result is None:
                raise ScanNotReady
            return job.result.model_copy(deep=True)

    def submit_keyboard_test(self, scan_id: str, received: list[str]) -> ScanResult:
        """Record the test and rewrite this scan's report file."""
        with self._lock:
            job = self._job(scan_id)
            if job.result is None:
                raise ScanNotReady
            if not any(item.category == "KEYBOARD" for item in job.snapshot.other):
                raise KeyboardNotDetected
            seen = set(received)
            absent = [code for code in EXPECTED_CODES if code not in seen]
            test = KeyboardTest(
                passed=not absent,
                received=len(EXPECTED_CODES) - len(absent),
                expected=len(EXPECTED_CODES),
                missing=absent,
            )
            report = map_report(job.snapshot, job.inventory, job.audited_at, test)
            self._writer.write(job.result.report_id, report)
            job.result = job.result.model_copy(update={"report": report, "keyboard_test": test})
            return job.result.model_copy(deep=True)

    # -- internals ---------------------------------------------------------

    def _job(self, scan_id: str) -> _Job:
        try:
            return self._jobs[scan_id]
        except KeyError:
            raise ScanNotFound from None

    def _set_stage(self, job: _Job, index: int, status: StageStatus) -> None:
        with self._lock:
            job.state.stages[index].status = status

    def _run(self, job: _Job) -> None:
        try:
            failures = sum(self._collect(job, i, *stage) for i, stage in enumerate(STAGES))
            if failures == len(STAGES):
                raise RuntimeError("No hardware information could be read")
            self._finish(job)
        except Exception as exc:
            logger.exception("Scan failed")
            with self._lock:
                for stage in job.state.stages:
                    if stage.status is StageStatus.RUNNING:
                        stage.status = StageStatus.ERROR
                job.state.error = (
                    f"{exc}"
                    if isinstance(exc, (RuntimeError, ValueError))
                    else ("The report could not be created.")
                )
                job.state.finished_at = self._clock()
                job.state.status = ScanStatus.FAILED

    def _collect(self, job: _Job, index: int, key: str, label: str, method: str) -> bool:
        """Run one area in isolation. Returns True when it failed."""
        self._set_stage(job, index, StageStatus.RUNNING)
        try:
            collected: Collected[object] = getattr(self._collector, method)()
        except Exception as exc:
            code = Availability.COLLECTION_ERROR
            message = "could not be read (unexpected error)"
            if isinstance(exc, CommandError):
                code, message = exc.availability, str(exc)
            # Type only: exception text could contain serial numbers.
            logger.warning("Collector %s failed: %s", key, type(exc).__name__)
            job.warnings.append(ScanWarning(area=key, code=code, message=f"{label}: {message}"))
            self._set_stage(job, index, StageStatus.ERROR)
            return True
        setattr(job.snapshot, key, collected.data)
        job.warnings.extend(collected.warnings)
        self._set_stage(job, index, StageStatus.DONE)
        return False

    def _finish(self, job: _Job) -> None:
        index = len(STAGES)
        self._set_stage(job, index, StageStatus.RUNNING)
        job.audited_at = self._clock()
        report = map_report(job.snapshot, job.inventory, job.audited_at)
        report_id = new_report_id(job.audited_at)
        self._writer.write(report_id, report)
        warned = any(w.severity is Severity.WARNING for w in job.warnings)
        status = ScanStatus.COMPLETED_WITH_WARNINGS if warned else ScanStatus.COMPLETED
        with self._lock:
            job.result = ScanResult(
                scan_id=job.state.scan_id,
                status=status,
                hardware=job.snapshot,
                warnings=job.warnings,
                report_id=report_id,
                report=report,
            )
            job.state.stages[index].status = StageStatus.DONE
            job.state.warning_count = len(job.warnings)
            job.state.report_id = report_id
            job.state.finished_at = self._clock()
            job.state.status = status
