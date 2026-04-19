# 72组实验结果整理（中文索引）

## 1. 完整性

- 批次目录: outputs/result/full72_detached_20260330_143736
- 有效记录: 72
- 期望记录: 72
- 缺失记录: 0
- 运行状态文件: outputs/result/full72_detached_20260330_143736/run_status.csv

## 2. 关键结论（本次运行）

- 明密文平均绝对精度差距: 0.0206
- 最大绝对差距: 0.1211
- 最小绝对差距: 0.0002
- 分策略平均绝对差距:
  - weighted_average: 0.0056
  - momentum: 0.0084
  - gradient_accumulation: 0.0476
- 模式平均精度:
  - plaintext: 0.762739
  - mkhe: 0.746317

## 3. 核心实验数据表

- 全量合并结果: outputs/result/full72_detached_20260330_143736/analysis_72/merged_72_results.csv
- 明密文差距明细: outputs/result/full72_detached_20260330_143736/analysis_72/gap_stats.csv
- 数据集排名: outputs/result/full72_detached_20260330_143736/analysis_72/dataset_ranking.csv
- 参与方趋势: outputs/result/full72_detached_20260330_143736/analysis_72/clients_trend.csv
- 总结报告: outputs/result/full72_detached_20260330_143736/analysis_72/REPORT_72_conclusions.md

## 4. 你之前要求的开销数据（已整理）

### 4.1 计算开销（按参与方）

- 参与方线性统计表: outputs/result/full72_detached_20260330_143736/analysis_72/overhead/compute_by_clients_only.csv
- 线性分析表: outputs/result/full72_detached_20260330_143736/analysis_72/overhead/compute_linearity.csv
- 轮级原始开销: outputs/result/full72_detached_20260330_143736/analysis_72/overhead/round_overhead_records.csv

### 4.2 通信开销（策略 × 参与方 × 数据集）

- 轮级通信表: outputs/result/full72_detached_20260330_143736/analysis_72/overhead/comm_roundwise_by_strategy_dataset_clients.csv
- 聚合通信+内存表: outputs/result/full72_detached_20260330_143736/analysis_72/overhead/comm_memory_by_strategy_dataset_clients.csv
- 总开销记录表: outputs/result/full72_detached_20260330_143736/analysis_72/overhead/overhead_records.csv

## 5. 对比图（可直接用于报告）

### 5.1 全局精度对比图

- 明文 vs 密文总对比: outputs/result/full72_detached_20260330_143736/analysis_72/plot_plain_vs_mkhe.png
- 按数据集对比: outputs/result/full72_detached_20260330_143736/analysis_72/plot_dataset_comparison.png
- 按参与方对比: outputs/result/full72_detached_20260330_143736/analysis_72/plot_clients_comparison.png
- 差距分布图: outputs/result/full72_detached_20260330_143736/analysis_72/plot_gap_distribution.png
- 参与方趋势图: outputs/result/full72_detached_20260330_143736/analysis_72/plot_clients_trend_overlay.png

### 5.2 开销对比图

- 计算开销线性图: outputs/result/full72_detached_20260330_143736/analysis_72/overhead/plot_compute_linearity.png
- 通信开销总对比: outputs/result/full72_detached_20260330_143736/analysis_72/overhead/plot_comm_vs_clients_by_strategy.png
- 按数据集通信图:
  - outputs/result/full72_detached_20260330_143736/analysis_72/overhead/plot_comm_strategy_cifar10.png
  - outputs/result/full72_detached_20260330_143736/analysis_72/overhead/plot_comm_strategy_mnist.png
  - outputs/result/full72_detached_20260330_143736/analysis_72/overhead/plot_comm_strategy_fashionmnist.png

### 5.3 分策略图

- weighted_average: outputs/result/full72_detached_20260330_143736/analysis_72/by_strategy/weighted_average/
- gradient_accumulation: outputs/result/full72_detached_20260330_143736/analysis_72/by_strategy/gradient_accumulation/
- momentum: outputs/result/full72_detached_20260330_143736/analysis_72/by_strategy/momentum/

## 6. 建议优先引用文件

- 论文总表优先: merged_72_results.csv + gap_stats.csv + comm_memory_by_strategy_dataset_clients.csv
- 论文总图优先: plot_plain_vs_mkhe.png + plot_clients_comparison.png + plot_compute_linearity.png + plot_comm_vs_clients_by_strategy.png
