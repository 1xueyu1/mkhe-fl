#!/usr/bin/env bash
set -euo pipefail

# Usage:
#   scripts/stop_backend_pool.sh [pool_id]
# Example:
#   scripts/stop_backend_pool.sh 20260320-101500
#   scripts/stop_backend_pool.sh            # stop latest pool
# Env:
#   MKHE_BACKEND_REPO=/root/MKHE-main

BACKEND_REPO="${MKHE_BACKEND_REPO:-/root/MKHE-main}"
REPO_ROOT="$(cd "${BACKEND_REPO}" && pwd)"
STATE_DIR="${REPO_ROOT}/.backend_pool"
LATEST_FILE="${STATE_DIR}/latest"

if [[ ! -d "${REPO_ROOT}/backend" ]]; then
  echo "Backend repo missing or invalid: ${REPO_ROOT}" >&2
  exit 2
fi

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

  child_pids="$(pgrep -P "${pid}" 2>/dev/null || true)"

  if kill -0 "${pid}" 2>/dev/null; then
    kill "${pid}" 2>/dev/null || true
    echo "  - sent TERM to pid ${pid}"
  else
    echo "  - pid ${pid} already stopped"
  fi

  if [[ -n "${child_pids}" ]]; then
    while IFS= read -r cpid; do
      [[ -z "${cpid}" ]] && continue
      if kill -0 "${cpid}" 2>/dev/null; then
        kill "${cpid}" 2>/dev/null || true
        echo "  - sent TERM to child pid ${cpid} (parent ${pid})"
      fi
    done <<< "${child_pids}"
  fi
done < "${PID_FILE}"

sleep 1

while IFS= read -r pid; do
  [[ -z "${pid}" ]] && continue

  child_pids="$(pgrep -P "${pid}" 2>/dev/null || true)"

  if kill -0 "${pid}" 2>/dev/null; then
    kill -9 "${pid}" 2>/dev/null || true
    echo "  - sent KILL to pid ${pid}"
  fi

  if [[ -n "${child_pids}" ]]; then
    while IFS= read -r cpid; do
      [[ -z "${cpid}" ]] && continue
      if kill -0 "${cpid}" 2>/dev/null; then
        kill -9 "${cpid}" 2>/dev/null || true
        echo "  - sent KILL to child pid ${cpid} (parent ${pid})"
      fi
    done <<< "${child_pids}"
  fi
done < "${PID_FILE}"

rm -f "${PID_FILE}" "${META_FILE}"

echo "Done. Removed ${PID_FILE} and ${META_FILE}"
