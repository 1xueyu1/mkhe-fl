# Flower + MKHE 项目总览、使用说明与实验阶段

更新时间：2026-03-30

## 1. 文档目标

这份文档用于统一回答三个问题：

1. 这个项目的完整框架是什么（Flower 侧 + Go MKHE 后端）。
2. 现在应该如何运行（单次实验、全量矩阵、结果合并）。
3. 当前实验推进到了哪个阶段，下一步重点是什么。

## 2. 项目框架总览

项目由两个仓库目录协同构成：

- `MKHE-main`（Go）
  - 负责同态加密后端：密钥初始化、加密、密文聚合、解密、实验追踪。
  - 关键入口：`backend/main.go`。
- `quickstart-pytorch`（Flower + PyTorch）
  - 负责联邦训练编排与策略：客户端训练、服务端聚合、评估、批量实验脚本、可视化分析。
  - 关键入口：`pytorchexample/server_app.py`、`pytorchexample/client_app.py`、`pytorchexample/strategy_mkhe.py`。

### 2.1 端到端执行链路

1. 启动 Go 后端池（默认 4 个实例：8082-8085）。
2. Flower Server 按策略调度训练轮次。
3. Client 本地训练后：
   - 明文模式：直接返回模型参数。
   - MKHE 模式：调用 `/encrypt`，返回 `cipher_ids`。
4. Server 调用后端聚合与解密：
   - `/aggregate` 或 `/aggregate/{weighted|gradient|momentum}`
   - `/decrypt` 或 `/decrypt/partial` + `/decrypt/final`
5. 每轮收尾：`/cipher/cleanup` + `/round/advance`。
6. 实验记录写入 `experiment_logs` 与 `outputs/result`，再由分析脚本合并成 72 组总报表和图。

## 3. 运行说明（可直接执行）

## 3.1 环境准备

建议先激活 Flower 环境（本机目录为 `miniconda3`）：

```bash
source /root/miniconda3/bin/activate flower
cd /root/quickstart-pytorch
pip install -e .
```

## 3.2 启动/停止 MKHE 后端池

在 `quickstart-pytorch` 目录下直接用脚本管理后端：

```bash
cd /root/quickstart-pytorch
scripts/stop_backend_pool.sh || true
scripts/run_backend_pool.sh 4 8082
```

停止：

```bash
cd /root/quickstart-pytorch
scripts/stop_backend_pool.sh
```

如果你的后端仓库不是 `/root/MKHE-main`，先设置：

```bash
export MKHE_BACKEND_REPO=/your/path/to/MKHE-main
```

## 3.3 单次实验（快速联调）

```bash
cd /root/quickstart-pytorch
bash scripts/run_one_experiment.sh mnist momentum
```

也可以直接调用 Flower：

```bash
cd /root/quickstart-pytorch
flwr run . --run-config 'ds="mnist" st="momentum" mkhe-enabled=true mkhe-backend-url="http://127.0.0.1:8082/api/v1"'
```

## 3.4 72 组全量矩阵

```bash
cd /root/quickstart-pytorch
PYTHON_BIN="${PYTHON_BIN:-$(command -v python)}"
OUT_DIR="outputs/result/full72_rerun_multi_$(date +%Y%m%d_%H%M%S)"

"${PYTHON_BIN}" scripts/run_precision_matrix.py \
  --clients 10,20,30,40 \
  --datasets cifar10,mnist,fashionmnist \
  --strategies weighted_average,gradient_accumulation,momentum \
  --modes plaintext,mkhe \
  --num-rounds 12 \
  --local-epochs 2 \
  --lr 0.005 \
  --out-dir "${OUT_DIR}"

"${PYTHON_BIN}" scripts/merge_and_plot_72.py \
  --base-dir "${OUT_DIR}"
```

## 3.5 关键结果文件

- 原始运行状态：`outputs/result/<run_dir>/shard_*/run_status.csv`
- 合并后的 72 组结果：`outputs/result/<run_dir>/analysis_72/merged_72_results.csv`
- 72 组汇总结论：`outputs/result/<run_dir>/analysis_72/REPORT_72_conclusions.md`
- 通信/内存开销表：`outputs/result/<run_dir>/analysis_72/overhead/comm_memory_by_strategy_dataset_clients.csv`

## 4. 当前实验阶段（基于仓库现有产物）

## 4.1 已完成阶段

### 阶段 A：框架打通（已完成）

Flower 三种策略（weighted_average / gradient_accumulation / momentum）已经与 Go 后端联通，支持：

- 明文与 MKHE 双模式切换。
- 多客户端规模（10/20/30/40）运行。
- 训练、评估、通信开销、实验事件的统一记录。

### 阶段 B：72 组矩阵实验（已完成）

已存在完整批次：

- `outputs/result/full72_parallel_10_40_20260320_130824`

完成度证据：

- `analysis_72/README_72_summary.md` 显示：有效记录 72、期望 72、缺失 0。
- `analysis_72/merged_72_results.csv` 共 72 行，且 `exit_code` 全部为 0。

### 阶段 C：结果分析与图表（已完成）

在同一完整批次目录下，已经生成：

- 精度差距报告、数据集排名、参与方趋势图。
- 按策略/按数据集/按参与方的对比图。
- 通信量、计算耗时线性趋势、内存估算表与图。

已提炼的代表性结论（来自 `REPORT_72_conclusions.md`）：

- 明密文平均绝对精度差距：0.0244。
- 分策略差距：
  - weighted_average：0.0054（最稳定）
  - momentum：0.0186
  - gradient_accumulation：0.0493（差距最大）
- 数据集层面：MNIST 差距最小，CIFAR10 差距最大。

## 4.2 当前正在推进但未完成的阶段

### 阶段 D：重跑/复现实验（进行中，当前中断）

以下目录目前没有形成有效 run_status 记录（0 行）：

- `outputs/result/full72_rerun_multi_20260327_042939`
- `outputs/result/full72_detached_20260327`
- `outputs/result/full72_parallel_10_40_20260327_044708/shard_c10`
- `outputs/result/full72_parallel_10_40_20260327_044735/shard_c10,c20,c30,c40`

同时可看到中断信号：

- `full72_parallel_10_40_20260327_044708` 的日志出现 `ActorUnavailableError`（Ray actor keepalive timeout）。
- `MKHE-main/experiment_logs/backend-1-20260327-041206/backend.log` 出现 `bind: address already in use`（端口占用）。

结论：

- 项目已越过“可运行验证”和“主要结果产出”阶段。
- 当前处于“复现实验稳定性修复阶段”（主要问题是资源/端口/Ray 运行稳定性，而非算法链路缺失）。

## 5. 下一步建议（按优先级）

1. 先做运行稳定性收敛：
   - 每次重跑前固定执行 `scripts/stop_backend_pool.sh || true`。
   - 清理历史 Ray 临时目录，确保磁盘空间与 socket 路径长度可控。
2. 先串行验证再扩并发：
   - 先单 shard（例如 clients=10）跑通 18 组，再扩到 4 shard 并行。
3. 保留并对比“完整批次”和“重跑批次”：
   - 以 `full72_parallel_10_40_20260320_130824` 作为稳定基线。
   - 重跑批次只作为复现实验，不覆盖基线目录。

---

如果需要，我可以继续把这份文档拆成两份：

- 面向新成员的 5 分钟快速上手版
- 面向论文/答辩的实验阶段与结论版（带图索引）
