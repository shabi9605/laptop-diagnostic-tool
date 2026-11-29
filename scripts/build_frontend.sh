#!/bin/sh
# Build the UI into backend/app/static. Needs Node.js (build time only).
set -eu
cd "$(dirname "$0")/../frontend"
npm ci
npm run build
