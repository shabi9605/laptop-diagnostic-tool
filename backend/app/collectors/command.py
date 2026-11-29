"""Run fixed, read-only commands with timeouts. Never uses a shell."""

from __future__ import annotations

import json
import plistlib
import subprocess
from collections.abc import Callable, Sequence
from typing import Any

from app.models.hardware import Availability

DEFAULT_TIMEOUT = 20.0


class CommandError(Exception):
    """A command could not supply data. Messages never include command output."""

    availability = Availability.COLLECTION_ERROR


class CommandNotFound(CommandError):
    availability = Availability.UNSUPPORTED


class CommandTimeout(CommandError):
    availability = Availability.COLLECTION_ERROR


class CommandPermissionDenied(CommandError):
    availability = Availability.PERMISSION_DENIED


type Runner = Callable[[Sequence[str]], bytes]


def run_command(
    args: Sequence[str],
    timeout: float = DEFAULT_TIMEOUT,
    allow_nonzero: bool = False,
) -> bytes:
    """Return stdout. `allow_nonzero` is for tools with bitmask exit codes (smartctl)."""
    tool = args[0].rsplit("/", 1)[-1]
    try:
        result = subprocess.run(  # noqa: S603 - fixed argument arrays, no shell
            list(args),
            capture_output=True,
            timeout=timeout,
            check=False,
            stdin=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except FileNotFoundError as exc:
        raise CommandNotFound(f"{tool} is not installed") from exc
    except PermissionError as exc:
        raise CommandPermissionDenied(f"{tool} could not be run: permission denied") from exc
    except subprocess.TimeoutExpired as exc:
        raise CommandTimeout(f"{tool} timed out after {timeout:g}s") from exc
    except OSError as exc:
        raise CommandError(f"{tool} could not be run") from exc
    if result.returncode != 0 and not allow_nonzero:
        stderr = result.stderr.decode(errors="replace").lower()
        if "permission denied" in stderr or "not permitted" in stderr or "must be root" in stderr:
            raise CommandPermissionDenied(f"{tool} needs elevated permission")
        raise CommandError(f"{tool} exited with code {result.returncode}")
    return result.stdout


def parse_json(data: bytes, tool: str) -> Any:
    try:
        return json.loads(data)
    except ValueError as exc:
        raise CommandError(f"{tool} returned unreadable output") from exc


def parse_plist(data: bytes, tool: str) -> Any:
    if not data.strip():
        return []
    try:
        return plistlib.loads(data)
    except Exception as exc:  # plistlib raises several unrelated types
        raise CommandError(f"{tool} returned unreadable output") from exc
