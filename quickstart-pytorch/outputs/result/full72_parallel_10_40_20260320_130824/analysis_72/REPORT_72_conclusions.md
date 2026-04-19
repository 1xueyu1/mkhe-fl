# 72组实验结论报告（论文可用）

## 1. 明密文精度差距统计

- 平均绝对差距: 0.0244
- 最大绝对差距: 0.1275
- 最小绝对差距: 0.0004
- 分策略平均绝对差距:
  - gradient_accumulation: 0.0493
  - momentum: 0.0186
  - weighted_average: 0.0054

## 2. 数据集排名与敏感性

按 MKHE 平均精度排序（高到低）:
- 1. mnist: mkhe=0.9768, plaintext=0.9812, |gap|=0.0044
- 2. fashionmnist: mkhe=0.8204, plaintext=0.8398, |gap|=0.0194
- 3. cifar10: mkhe=0.4212, plaintext=0.4603, |gap|=0.0391

## 3. 参与方数量增长趋势

- 参与方规模增长下，明文与密文平均精度如下:
  - clients=10: plaintext=0.8064, mkhe=0.7849, |gap|=0.0216
  - clients=20: plaintext=0.7691, mkhe=0.7457, |gap|=0.0234
  - clients=30: plaintext=0.7449, mkhe=0.7218, |gap|=0.0231
  - clients=40: plaintext=0.7212, mkhe=0.7055, |gap|=0.0157

## 附件

- gap_stats.csv
- dataset_ranking.csv
- clients_trend.csv
- plot_gap_distribution.png
- plot_clients_trend_overlay.png
