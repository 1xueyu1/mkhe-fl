#!/usr/bin/env bash
set -euo pipefail

# Usage:
#   backend/run_backend_pool.sh [instances] [base_port]
# Example:
#   backend/run_backend_pool.sh 1 8082

INSTANCES="${1:-1}"
BASE_PORT="${2:-8082}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
STATE_DIR="${REPO_ROOT}/.backend_pool"

mkdir -p "${STATE_DIR}"

POOL_ID="${POOL_ID:-$(date +%Y%m%d-%H%M%S)}"
PID_FILE="${STATE_DIR}/pids_${POOL_ID}.txt"
META_FILE="${STATE_DIR}/meta_${POOL_ID}.txt"
LATEST_FILE="${STATE_DIR}/latest"

: > "${PID_FILE}"
: > "${META_FILE}"
echo "${POOL_ID}" > "${LATEST_FILE}"

BACKEND_GOMAXPROCS="${BACKEND_GOMAXPROCS:-1}"

echo "Starting ${INSTANCES} backend instances"
echo "Pool ID: ${POOL_ID}"
echo "Base port: ${BASE_PORT}"
echo "GOMAXPROCS per backend: ${BACKEND_GOMAXPROCS}"

for ((i=0; i<INSTANCES; i++)); do
  idx=$((i + 1))
  port=$((BASE_PORT + i))
  instance_id="backend-${idx}"
  experiment_dir="${REPO_ROOT}/experiment_logs/${instance_id}-${POOL_ID}"
  log_file="${experiment_dir}/backend.log"

  mkdir -p "${experiment_dir}"

  (
    cd "${REPO_ROOT}"
    MKHE_PORT="${port}" \
    MKHE_INSTANCE_ID="${instance_id}" \
    MKHE_EXPERIMENT_DIR="${experiment_dir}" \
    GOMAXPROCS="${BACKEND_GOMAXPROCS}" \
    go run ./backend
  ) > "${log_file}" 2>&1 &

  pid=$!
  echo "${pid}" >> "${PID_FILE}"
  echo "${instance_id},${port},${pid},${experiment_dir},${log_file}" >> "${META_FILE}"

  echo "  - ${instance_id}: pid=${pid}, url=http://127.0.0.1:${port}/api/v1"
done

echo
echo "PID file: ${PID_FILE}"
echo "META file: ${META_FILE}"
echo "Latest pool marker: ${LATEST_FILE}"
echo
echo "Stop all instances: backend/stop_backend_pool.sh"
echo "Stop this pool: backend/stop_backend_pool.sh ${POOL_ID}"
