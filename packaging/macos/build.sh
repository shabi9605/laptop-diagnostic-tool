#!/bin/sh
# Build a self-contained folder: dist/laptop-diagnostic/laptop-diagnostic
# Builds for the architecture of this Mac only. Unsigned and not notarized.
set -eu
cd "$(dirname "$0")/../.."
sh scripts/build_frontend.sh
.venv/bin/pyinstaller --noconfirm --clean --log-level WARN --name laptop-diagnostic \
  --paths backend --specpath build \
  --add-data "$PWD/backend/app/static:app/static" \
  --add-data "$PWD/backend/app/schemas:app/schemas" \
  --hidden-import app.collectors.macos.collector \
  --collect-submodules uvicorn \
  packaging/launcher.py
