import sys

import pytest

from app.collectors.command import (
    CommandError,
    CommandNotFound,
    CommandPermissionDenied,
    CommandTimeout,
    parse_json,
    run_command,
)
from app.collectors.smartctl import parse_smart


def py(code):
    return [sys.executable, "-c", code]


def test_success():
    assert run_command(py("print('ok')")).strip() == b"ok"


def test_missing_tool():
    with pytest.raises(CommandNotFound):
        run_command(["/nonexistent/tool"])


def test_timeout():
    with pytest.raises(CommandTimeout):
        run_command(py("import time; time.sleep(5)"), timeout=0.2)


def test_permission_denied():
    with pytest.raises(CommandPermissionDenied):
        run_command(py("import sys; sys.exit('Permission denied')"))


def test_failure_hides_output():
    with pytest.raises(CommandError) as error:
        run_command(py("import sys; print('SERIAL1'); sys.exit(3)"))
    assert "SERIAL1" not in str(error.value)


def test_nonzero_allowed_for_bitmask_tools():
    assert run_command(py("import sys; print(1); sys.exit(4)"), allow_nonzero=True)


def test_bad_json():
    with pytest.raises(CommandError):
        parse_json(b"not json", "tool")


def test_smart_parsing():
    data = parse_smart({"smart_status": {"passed": True}, "power_on_time": {"hours": 0}})
    assert data.passed is True and data.power_on_hours == 0


def test_smart_without_data_is_an_error_not_ok():
    with pytest.raises(CommandError):
        parse_smart({})
    message = {"smartctl": {"messages": [{"string": "Permission denied"}]}}
    with pytest.raises(CommandPermissionDenied):
        parse_smart(message)
