#!/bin/sh
# Lint, type-check and test everything. Needs requirements/dev.txt and npm ci.
set -eu
cd "$(dirname "$0")/.."
.venv/bin/ruff check backend scripts packaging
.venv/bin/ruff format --check backend scripts packaging
.venv/bin/mypy
.venv/bin/pytest -q
cd frontend && npm test && npm run build
