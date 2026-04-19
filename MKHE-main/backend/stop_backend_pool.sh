#!/usr/bin/env bash
set -euo pipefail

# Usage:
#   backend/stop_backend_pool.sh [pool_id]
# Example:
#   backend/stop_backend_pool.sh 20260320-101500
#   backend/stop_backend_pool.sh            # stop latest pool

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
STATE_DIR="${REPO_ROOT}/.backend_pool"
LATEST_FILE="${STATE_DIR}/latest"

pool_id="${1:-}"

if [[ -z "${pool_id}" ]]; then
  if [[ ! -f "${LATEST_FILE}" ]]; then
    echo "No latest pool marker found at ${LATEST_FILE}" >&2
    exit 1
  fi
  pool_id="$(cat "${LATEST_FILE}")"
fi

PID_FILE="${STATE_DIR}/pids_${pool_id}.txt"
META_FILE="${STATE_DIR}/meta_${pool_id}.txt"

if [[ ! -f "${PID_FILE}" ]]; then
  echo "PID file not found: ${PID_FILE}" >&2
  exit 1
fi

echo "Stopping backend pool: ${pool_id}"

while IFS= read -r pid; do
  [[ -z "${pid}" ]] && continue

  if kill -0 "${pid}" 2>/dev/null; then
    kill "${pid}" 2>/dev/null || true
    echo "  - sent TERM to pid ${pid}"
  else
    echo "  - pid ${pid} already stopped"
  fi
done < "${PID_FILE}"

sleep 1

while IFS= read -r pid; do
  [[ -z "${pid}" ]] && continue

  if kill -0 "${pid}" 2>/dev/null; then
    kill -9 "${pid}" 2>/dev/null || true
    echo "  - sent KILL to pid ${pid}"
  fi
done < "${PID_FILE}"

rm -f "${PID_FILE}" "${META_FILE}"

echo "Done. Removed ${PID_FILE} and ${META_FILE}"
