# 参数优化推荐清单（论文表格版）

## 全局推荐（跨数据集与策略均值）

| Objective | Recommended Case | Avg Accuracy | Avg Round ms | Avg Comm Bytes | Avg Secure Mem | Params |
|---|---|---:|---:|---:|---:|---|
| accuracy_priority | compact_14_opt | 0.746731 | 12483.89 | 272629760.00 | 302120960.00 | logN=14, profile=compact, q=5, scale=50, domain=plaintext, prune=1/1 |
| latency_priority | baseline_14 | 0.743589 | 12473.50 | 327155712.00 | 362545152.00 | logN=14, profile=compat439, q=0, scale=52, domain=ciphertext, prune=0/0 |
| communication_priority | compact_14_opt | 0.746731 | 12483.89 | 272629760.00 | 302120960.00 | logN=14, profile=compact, q=5, scale=50, domain=plaintext, prune=1/1 |

## 分数据集/策略推荐

| Dataset | Strategy | Objective | Recommended Case | Avg Accuracy | Avg Round ms | Avg Comm Bytes |
|---|---|---|---|---:|---:|---:|
| cifar10 | gradient_accumulation | accuracy_priority | compact_14_opt | 0.364550 | 13285.00 | 272629760.00 |
| cifar10 | gradient_accumulation | latency_priority | compact_14_opt | 0.364550 | 13285.00 | 272629760.00 |
| cifar10 | gradient_accumulation | communication_priority | compact_14_opt | 0.364550 | 13285.00 | 272629760.00 |
| cifar10 | momentum | accuracy_priority | baseline_14 | 0.475300 | 14229.17 | 327155712.00 |
| cifar10 | momentum | latency_priority | compact_14_opt | 0.461150 | 14143.75 | 272629760.00 |
| cifar10 | momentum | communication_priority | compact_14_opt | 0.461150 | 14143.75 | 272629760.00 |
| cifar10 | weighted_average | accuracy_priority | compact_14_opt | 0.468450 | 14091.88 | 272629760.00 |
| cifar10 | weighted_average | latency_priority | baseline_14 | 0.454400 | 13829.79 | 327155712.00 |
| cifar10 | weighted_average | communication_priority | compact_14_opt | 0.468450 | 14091.88 | 272629760.00 |
| fashionmnist | gradient_accumulation | accuracy_priority | secure_15 | 0.806950 | 15348.12 | 763363328.00 |
| fashionmnist | gradient_accumulation | latency_priority | baseline_14 | 0.797300 | 11298.96 | 327155712.00 |
| fashionmnist | gradient_accumulation | communication_priority | compact_14_opt | 0.804425 | 11418.54 | 272629760.00 |
| fashionmnist | momentum | accuracy_priority | compact_14_opt | 0.844475 | 11968.33 | 272629760.00 |
| fashionmnist | momentum | latency_priority | compact_14_opt | 0.844475 | 11968.33 | 272629760.00 |
| fashionmnist | momentum | communication_priority | compact_14_opt | 0.844475 | 11968.33 | 272629760.00 |
| fashionmnist | weighted_average | accuracy_priority | compact_14_opt | 0.846875 | 12016.67 | 272629760.00 |
| fashionmnist | weighted_average | latency_priority | baseline_14 | 0.843975 | 11697.92 | 327155712.00 |
| fashionmnist | weighted_average | communication_priority | compact_14_opt | 0.846875 | 12016.67 | 272629760.00 |
| mnist | gradient_accumulation | accuracy_priority | compact_15_opt | 0.972675 | 16466.25 | 654311424.00 |
| mnist | gradient_accumulation | latency_priority | compact_14_opt | 0.968950 | 11393.96 | 272629760.00 |
| mnist | gradient_accumulation | communication_priority | compact_14_opt | 0.968950 | 11393.96 | 272629760.00 |
| mnist | momentum | accuracy_priority | compact_14_opt | 0.981400 | 12167.92 | 272629760.00 |
| mnist | momentum | latency_priority | baseline_14 | 0.980875 | 12108.12 | 327155712.00 |
| mnist | momentum | communication_priority | compact_14_opt | 0.981400 | 12167.92 | 272629760.00 |
| mnist | weighted_average | accuracy_priority | baseline_14 | 0.982725 | 11849.17 | 327155712.00 |
| mnist | weighted_average | latency_priority | baseline_14 | 0.982725 | 11849.17 | 327155712.00 |
| mnist | weighted_average | communication_priority | compact_14_opt | 0.980300 | 11868.96 | 272629760.00 |
