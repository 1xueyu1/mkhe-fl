#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 2 ]]; then
  echo "Usage: $0 <dataset: cifar10|mnist|fashionmnist> <strategy: weighted_average|gradient_accumulation|momentum> [extra run-config]"
  exit 1
fi

DATASET="$1"
STRATEGY="$2"
EXTRA_CONFIG="${3:-}"

case "$DATASET" in
  cifar10|mnist|fashionmnist) ;;
  *) echo "Unsupported dataset: $DATASET"; exit 2 ;;
esac

case "$STRATEGY" in
  weighted_average|gradient_accumulation|momentum) ;;
  *) echo "Unsupported strategy: $STRATEGY"; exit 3 ;;
esac

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

mkdir -p "${PROJECT_ROOT}/outputs/result"
TS="$(date +%Y%m%d_%H%M%S)"
LOG="${PROJECT_ROOT}/outputs/result/${TS}_${DATASET}_${STRATEGY}.log"

RUN_CONFIG="ds=\"${DATASET}\" st=\"${STRATEGY}\""
if [[ -n "$EXTRA_CONFIG" ]]; then
  RUN_CONFIG="${RUN_CONFIG} ${EXTRA_CONFIG}"
fi

{
  echo "===== RUN START $(date '+%F %T') dataset=${DATASET} strategy=${STRATEGY} mode=mkhe ====="
  echo "RUN_CONFIG=${RUN_CONFIG}"
  (
    cd "${PROJECT_ROOT}"
    env PATH="/root/anaconda3/envs/flower/bin:${PATH}" flwr run . --run-config "${RUN_CONFIG}"
  )
  STATUS=$?
  echo "===== RUN END $(date '+%F %T') dataset=${DATASET} strategy=${STRATEGY} exit=${STATUS} ====="
  echo "LOG_PATH=${LOG}"
  exit ${STATUS}
} |& tee "${LOG}"
