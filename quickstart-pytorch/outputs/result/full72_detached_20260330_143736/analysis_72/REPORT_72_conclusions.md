# 72组实验结论报告（论文可用）

## 1. 明密文精度差距统计

- 平均绝对差距: 0.0206
- 最大绝对差距: 0.1211
- 最小绝对差距: 0.0002
- 分策略平均绝对差距:
  - gradient_accumulation: 0.0476
  - momentum: 0.0084
  - weighted_average: 0.0056

## 2. 数据集排名与敏感性

按 MKHE 平均精度排序（高到低）:
- 1. mnist: mkhe=0.9770, plaintext=0.9817, |gap|=0.0047
- 2. fashionmnist: mkhe=0.8328, plaintext=0.8403, |gap|=0.0075
- 3. cifar10: mkhe=0.4291, plaintext=0.4662, |gap|=0.0371

## 3. 参与方数量增长趋势

- 参与方规模增长下，明文与密文平均精度如下:
  - clients=10: plaintext=0.8082, mkhe=0.7945, |gap|=0.0137
  - clients=20: plaintext=0.7749, mkhe=0.7584, |gap|=0.0166
  - clients=30: plaintext=0.7426, mkhe=0.7262, |gap|=0.0165
  - clients=40: plaintext=0.7252, mkhe=0.7062, |gap|=0.0190

## 附件

- gap_stats.csv
- dataset_ranking.csv
- clients_trend.csv
- plot_gap_distribution.png
- plot_clients_trend_overlay.png
