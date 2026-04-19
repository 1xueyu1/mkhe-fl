#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

PYTHON_BIN="${PYTHON_BIN:-$(command -v python)}"
if [[ -z "${PYTHON_BIN}" ]]; then
  echo "python not found"
  exit 1
fi

if ! "${PYTHON_BIN}" - <<'PY' >/dev/null 2>&1
import importlib.util
import sys
sys.exit(0 if importlib.util.find_spec('flask') else 1)
PY
then
  echo "[gui_demo] Flask not found, installing..."
  "${PYTHON_BIN}" -m pip install flask
fi

HOST="${GUI_DEMO_HOST:-0.0.0.0}"
PORT="${GUI_DEMO_PORT:-7860}"

echo "[gui_demo] start on http://${HOST}:${PORT}"
cd "${PROJECT_ROOT}"
exec "${PYTHON_BIN}" gui_demo/app.py
