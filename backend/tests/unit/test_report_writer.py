import json
from datetime import datetime

import pytest

from app.models.report import AikenReport
from app.services.report_writer import InvalidReportId, ReportWriter, new_report_id

NOW = datetime(2026, 1, 2, 3, 4, 5)
REPORT = AikenReport(Audited="2026/01/02 03:04:05", sprgrddata=[])


def test_ids_are_unique_within_one_second():
    assert len({new_report_id(NOW) for _ in range(200)}) == 200


@pytest.mark.parametrize("bad", ["../../etc/passwd", "", "a/b", "20260102-030405-0000000g", "x\n"])
def test_unsafe_ids_are_rejected(tmp_path, bad):
    with pytest.raises(InvalidReportId):
        ReportWriter(tmp_path).path_for(bad)


def test_rewrite_leaves_one_file(tmp_path):
    writer, report_id = ReportWriter(tmp_path), new_report_id(NOW)
    path = writer.write(report_id, REPORT)
    writer.write(report_id, REPORT)
    assert list(tmp_path.iterdir()) == [path]
    assert json.loads(path.read_text())["ProductType"] == "LAPTOP"
