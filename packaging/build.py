"""Build a self-contained folder for the current OS and architecture (unsigned).

Run with the project's .venv after building the UI. Output: dist/laptop-diagnostic/
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "backend" / "app"


def main() -> None:
    if not (APP / "static").is_dir():
        sys.exit("Build the UI first (scripts/build_frontend.sh, or npm run build in frontend).")
    PyInstaller.__main__.run(
        [
            "--noconfirm",
            "--clean",
            "--log-level=WARN",
            "--name=laptop-diagnostic",
            f"--paths={ROOT / 'backend'}",
            f"--specpath={ROOT / 'build'}",
            f"--workpath={ROOT / 'build'}",
            f"--distpath={ROOT / 'dist'}",
            f"--add-data={APP / 'static'}{os.pathsep}app/static",
            f"--add-data={APP / 'schemas'}{os.pathsep}app/schemas",
            "--collect-submodules=uvicorn",
            "--collect-submodules=app.collectors",
            str(ROOT / "packaging" / "launcher.py"),
        ]
    )


if __name__ == "__main__":
    main()
