#!/usr/bin/env bash
set -euo pipefail
source /root/miniconda3/bin/activate flower
cd /root/quickstart-pytorch
PYTHON_BIN="$(command -v python)"
"$PYTHON_BIN" scripts/run_precision_matrix.py   --clients 10,20,30,40   --datasets cifar10,mnist,fashionmnist   --strategies weighted_average,gradient_accumulation,momentum   --modes plaintext,mkhe   --num-rounds 12   --local-epochs 2   --lr 0.005   --out-dir "outputs/result/full72_detached_20260330_143736"
"$PYTHON_BIN" scripts/merge_and_plot_72.py --base-dir "outputs/result/full72_detached_20260330_143736"
