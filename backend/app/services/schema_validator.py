"""Validate reports against the strict JSON Schema derived from the sample."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from jsonschema import Draft202012Validator

from app.core.config import SCHEMA_PATH


class ReportValidationError(ValueError):
    """The report does not match the contract. Carries paths only, never values."""


@lru_cache(maxsize=1)
def _validator() -> Draft202012Validator:
    return Draft202012Validator(json.loads(SCHEMA_PATH.read_text(encoding="utf-8")))


def validate_report(document: dict[str, Any]) -> None:
    errors = list(_validator().iter_errors(document))
    if errors:
        details = "; ".join(f"{e.json_path} ({e.validator})" for e in errors[:5])
        raise ReportValidationError(f"Report does not match the Aiken schema: {details}")
