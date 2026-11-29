#!/bin/sh
# Create the environment on first use, build the UI if missing, then start the app.
set -eu
cd "$(dirname "$0")/.."
if [ ! -x .venv/bin/python ]; then
  "${PYTHON:-python3}" -c 'import sys; sys.exit(sys.version_info < (3, 12))' ||
    { echo "Python 3.12 or newer is required (set PYTHON=...)." >&2; exit 1; }
  "${PYTHON:-python3}" -m venv .venv
  .venv/bin/python -m pip install -q -r requirements/base.txt
fi
[ -d backend/app/static ] || sh scripts/build_frontend.sh
PYTHONPATH=backend exec .venv/bin/python -m app "$@"
