#!/usr/bin/env bash
#
# DARK RECON SUITE - run wrapper
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if command -v python3 >/dev/null 2>&1; then
  PY="python3"
elif command -v python >/dev/null 2>&1; then
  PY="python"
else
  echo "[x] Python was not found. Run ./install.sh first." >&2
  exit 1
fi

exec "$PY" "$SCRIPT_DIR/dark_recon_suite.py" "$@"
