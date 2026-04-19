# 参数优化实验分析报告

## 可行性边界
- 目标安全等级: >= 128-bit
- 实验最小 security_bits: 128 (PASS)
- 目标最小精度(accuracy): >= 0.7000
- 实验最小 final_accuracy: 0.182800 (FAIL)

## 参数压缩/调度压缩/系统压缩对照
- 参数压缩: logN, q_levels, scale_bits
- 调度压缩: mkhe_average_domain (ciphertext/plaintext)
- 系统压缩: mkhe_prune_inputs, mkhe_prune_partial_inputs

## 各参数方案总体表现

- baseline_14 [dataset=cifar10, strategy=gradient_accumulation]: acc=0.347400, round_ms=13482.92, aggregate_ms=1344.76, decrypt_ms=955.96, comm_bytes=327155712.00, secure_mem=362545152.00
- compact_14_opt [dataset=cifar10, strategy=gradient_accumulation]: acc=0.364550, round_ms=13285.00, aggregate_ms=1258.22, decrypt_ms=873.08, comm_bytes=272629760.00, secure_mem=302120960.00
- compact_15_opt [dataset=cifar10, strategy=gradient_accumulation]: acc=0.330700, round_ms=17466.25, aggregate_ms=3646.60, decrypt_ms=2151.76, comm_bytes=654311424.00, secure_mem=770703360.00
- secure_15 [dataset=cifar10, strategy=gradient_accumulation]: acc=0.358400, round_ms=17418.75, aggregate_ms=3569.11, decrypt_ms=2154.15, comm_bytes=763363328.00, secure_mem=899153920.00
- baseline_14 [dataset=cifar10, strategy=momentum]: acc=0.475300, round_ms=14229.17, aggregate_ms=1444.76, decrypt_ms=1580.87, comm_bytes=327155712.00, secure_mem=362545152.00
- compact_14_opt [dataset=cifar10, strategy=momentum]: acc=0.461150, round_ms=14143.75, aggregate_ms=1398.82, decrypt_ms=1614.99, comm_bytes=272629760.00, secure_mem=302120960.00
- compact_15_opt [dataset=cifar10, strategy=momentum]: acc=0.455375, round_ms=19106.46, aggregate_ms=3537.09, decrypt_ms=3957.30, comm_bytes=654311424.00, secure_mem=770703360.00
- secure_15 [dataset=cifar10, strategy=momentum]: acc=0.469225, round_ms=21243.54, aggregate_ms=4799.68, decrypt_ms=4639.96, comm_bytes=763363328.00, secure_mem=899153920.00
- baseline_14 [dataset=cifar10, strategy=weighted_average]: acc=0.454400, round_ms=13829.79, aggregate_ms=1203.67, decrypt_ms=1427.49, comm_bytes=327155712.00, secure_mem=362545152.00
- compact_14_opt [dataset=cifar10, strategy=weighted_average]: acc=0.468450, round_ms=14091.88, aggregate_ms=1293.96, decrypt_ms=1599.28, comm_bytes=272629760.00, secure_mem=302120960.00
- compact_15_opt [dataset=cifar10, strategy=weighted_average]: acc=0.462025, round_ms=19889.17, aggregate_ms=3737.88, decrypt_ms=4475.42, comm_bytes=654311424.00, secure_mem=770703360.00
- secure_15 [dataset=cifar10, strategy=weighted_average]: acc=0.464875, round_ms=20410.42, aggregate_ms=3845.39, decrypt_ms=4757.26, comm_bytes=763363328.00, secure_mem=899153920.00
- baseline_14 [dataset=fashionmnist, strategy=gradient_accumulation]: acc=0.797300, round_ms=11298.96, aggregate_ms=1067.08, decrypt_ms=829.03, comm_bytes=327155712.00, secure_mem=362545152.00
- compact_14_opt [dataset=fashionmnist, strategy=gradient_accumulation]: acc=0.804425, round_ms=11418.54, aggregate_ms=1159.90, decrypt_ms=918.96, comm_bytes=272629760.00, secure_mem=302120960.00
- compact_15_opt [dataset=fashionmnist, strategy=gradient_accumulation]: acc=0.802475, round_ms=15190.62, aggregate_ms=3106.19, decrypt_ms=1997.77, comm_bytes=654311424.00, secure_mem=770703360.00
- secure_15 [dataset=fashionmnist, strategy=gradient_accumulation]: acc=0.806950, round_ms=15348.12, aggregate_ms=3166.18, decrypt_ms=2061.70, comm_bytes=763363328.00, secure_mem=899153920.00
- baseline_14 [dataset=fashionmnist, strategy=momentum]: acc=0.842250, round_ms=12250.42, aggregate_ms=1348.80, decrypt_ms=1550.41, comm_bytes=327155712.00, secure_mem=362545152.00
- compact_14_opt [dataset=fashionmnist, strategy=momentum]: acc=0.844475, round_ms=11968.33, aggregate_ms=1232.39, decrypt_ms=1388.07, comm_bytes=272629760.00, secure_mem=302120960.00
- compact_15_opt [dataset=fashionmnist, strategy=momentum]: acc=0.838450, round_ms=17556.25, aggregate_ms=3553.41, decrypt_ms=3875.68, comm_bytes=654311424.00, secure_mem=770703360.00
- secure_15 [dataset=fashionmnist, strategy=momentum]: acc=0.838525, round_ms=17754.17, aggregate_ms=3597.80, decrypt_ms=3999.63, comm_bytes=763363328.00, secure_mem=899153920.00
- baseline_14 [dataset=fashionmnist, strategy=weighted_average]: acc=0.843975, round_ms=11697.92, aggregate_ms=1030.92, decrypt_ms=1332.77, comm_bytes=327155712.00, secure_mem=362545152.00
- compact_14_opt [dataset=fashionmnist, strategy=weighted_average]: acc=0.846875, round_ms=12016.67, aggregate_ms=1191.17, decrypt_ms=1464.83, comm_bytes=272629760.00, secure_mem=302120960.00
- compact_15_opt [dataset=fashionmnist, strategy=weighted_average]: acc=0.841700, round_ms=16962.71, aggregate_ms=2838.16, decrypt_ms=3994.29, comm_bytes=654311424.00, secure_mem=770703360.00
- secure_15 [dataset=fashionmnist, strategy=weighted_average]: acc=0.846275, round_ms=17028.12, aggregate_ms=3052.99, decrypt_ms=3884.92, comm_bytes=763363328.00, secure_mem=899153920.00
- baseline_14 [dataset=mnist, strategy=gradient_accumulation]: acc=0.968075, round_ms=11515.00, aggregate_ms=1230.66, decrypt_ms=972.83, comm_bytes=327155712.00, secure_mem=362545152.00
- compact_14_opt [dataset=mnist, strategy=gradient_accumulation]: acc=0.968950, round_ms=11393.96, aggregate_ms=1192.44, decrypt_ms=895.58, comm_bytes=272629760.00, secure_mem=302120960.00
- compact_15_opt [dataset=mnist, strategy=gradient_accumulation]: acc=0.972675, round_ms=16466.25, aggregate_ms=3884.44, decrypt_ms=2378.57, comm_bytes=654311424.00, secure_mem=770703360.00
- secure_15 [dataset=mnist, strategy=gradient_accumulation]: acc=0.970500, round_ms=16177.92, aggregate_ms=3712.15, decrypt_ms=2302.46, comm_bytes=763363328.00, secure_mem=899153920.00
- baseline_14 [dataset=mnist, strategy=momentum]: acc=0.980875, round_ms=12108.12, aggregate_ms=1338.02, decrypt_ms=1401.19, comm_bytes=327155712.00, secure_mem=362545152.00
- compact_14_opt [dataset=mnist, strategy=momentum]: acc=0.981400, round_ms=12167.92, aggregate_ms=1371.26, decrypt_ms=1436.72, comm_bytes=272629760.00, secure_mem=302120960.00
- compact_15_opt [dataset=mnist, strategy=momentum]: acc=0.980850, round_ms=17390.21, aggregate_ms=3456.72, decrypt_ms=3828.48, comm_bytes=654311424.00, secure_mem=770703360.00
- secure_15 [dataset=mnist, strategy=momentum]: acc=0.980375, round_ms=17802.29, aggregate_ms=3650.66, decrypt_ms=3967.43, comm_bytes=763363328.00, secure_mem=899153920.00
- baseline_14 [dataset=mnist, strategy=weighted_average]: acc=0.982725, round_ms=11849.17, aggregate_ms=1137.90, decrypt_ms=1435.18, comm_bytes=327155712.00, secure_mem=362545152.00
- compact_14_opt [dataset=mnist, strategy=weighted_average]: acc=0.980300, round_ms=11868.96, aggregate_ms=1109.12, decrypt_ms=1374.82, comm_bytes=272629760.00, secure_mem=302120960.00
- compact_15_opt [dataset=mnist, strategy=weighted_average]: acc=0.980600, round_ms=17839.38, aggregate_ms=3328.23, decrypt_ms=4329.21, comm_bytes=654311424.00, secure_mem=770703360.00
- secure_15 [dataset=mnist, strategy=weighted_average]: acc=0.980350, round_ms=18001.67, aggregate_ms=3537.67, decrypt_ms=4250.08, comm_bytes=763363328.00, secure_mem=899153920.00

## 相对基线(baseline_14)分参与方对比

### Dataset=cifar10, Strategy=gradient_accumulation
#### Participants=10
- compact_14_opt: round_ms -0.03%, aggregate_ms -1.35%, decrypt_ms -4.63%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.013200
- compact_15_opt: round_ms +11.32%, aggregate_ms +267.06%, decrypt_ms +146.62%, comm_bytes +100.00%, secure_mem +113.59%, accuracy_gap +0.016800
- secure_15: round_ms +11.46%, aggregate_ms +216.16%, decrypt_ms +144.97%, comm_bytes +133.33%, secure_mem +149.19%, accuracy_gap +0.013100

#### Participants=20
- compact_14_opt: round_ms -1.13%, aggregate_ms -12.32%, decrypt_ms -10.37%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.008900
- compact_15_opt: round_ms +24.66%, aggregate_ms +169.69%, decrypt_ms +153.68%, comm_bytes +100.00%, secure_mem +112.77%, accuracy_gap +0.010500
- secure_15: round_ms +20.70%, aggregate_ms +136.97%, decrypt_ms +135.37%, comm_bytes +133.33%, secure_mem +148.23%, accuracy_gap +0.042500

#### Participants=30
- compact_14_opt: round_ms -4.77%, aggregate_ms -15.97%, decrypt_ms -17.30%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.056700
- compact_15_opt: round_ms +29.18%, aggregate_ms +130.27%, decrypt_ms +118.68%, comm_bytes +100.00%, secure_mem +112.45%, accuracy_gap +0.016900
- secure_15: round_ms +33.42%, aggregate_ms +144.57%, decrypt_ms +137.18%, comm_bytes +133.33%, secure_mem +147.86%, accuracy_gap +0.006000

#### Participants=40
- compact_14_opt: round_ms +0.25%, aggregate_ms +3.03%, decrypt_ms -1.86%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap -0.010200
- compact_15_opt: round_ms +45.86%, aggregate_ms +193.29%, decrypt_ms +110.80%, comm_bytes +100.00%, secure_mem +112.29%, accuracy_gap -0.111000
- secure_15: round_ms +43.77%, aggregate_ms +188.06%, decrypt_ms +105.80%, comm_bytes +133.33%, secure_mem +147.67%, accuracy_gap -0.017600

### Dataset=cifar10, Strategy=momentum
#### Participants=10
- compact_14_opt: round_ms -1.17%, aggregate_ms -3.78%, decrypt_ms -7.98%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap -0.019600
- compact_15_opt: round_ms +18.97%, aggregate_ms +351.60%, decrypt_ms +207.90%, comm_bytes +100.00%, secure_mem +113.59%, accuracy_gap -0.010000
- secure_15: round_ms +15.75%, aggregate_ms +268.89%, decrypt_ms +173.42%, comm_bytes +133.33%, secure_mem +149.19%, accuracy_gap +0.003400

#### Participants=20
- compact_14_opt: round_ms -1.23%, aggregate_ms -14.30%, decrypt_ms -1.05%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.009400
- compact_15_opt: round_ms +25.50%, aggregate_ms +145.49%, decrypt_ms +177.06%, comm_bytes +100.00%, secure_mem +112.77%, accuracy_gap +0.009500
- secure_15: round_ms +32.33%, aggregate_ms +187.49%, decrypt_ms +217.35%, comm_bytes +133.33%, secure_mem +148.23%, accuracy_gap -0.000300

#### Participants=30
- compact_14_opt: round_ms +2.47%, aggregate_ms +11.53%, decrypt_ms +14.66%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap -0.030000
- compact_15_opt: round_ms +38.56%, aggregate_ms +148.64%, decrypt_ms +177.30%, comm_bytes +100.00%, secure_mem +112.45%, accuracy_gap -0.019500
- secure_15: round_ms +60.98%, aggregate_ms +254.92%, decrypt_ms +260.17%, comm_bytes +133.33%, secure_mem +147.86%, accuracy_gap -0.018000

#### Participants=40
- compact_14_opt: round_ms -2.28%, aggregate_ms -7.99%, decrypt_ms -1.87%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap -0.016400
- compact_15_opt: round_ms +45.71%, aggregate_ms +123.68%, decrypt_ms +118.31%, comm_bytes +100.00%, secure_mem +112.29%, accuracy_gap -0.059700
- secure_15: round_ms +71.04%, aggregate_ms +229.33%, decrypt_ms +153.89%, comm_bytes +133.33%, secure_mem +147.67%, accuracy_gap -0.009400

### Dataset=cifar10, Strategy=weighted_average
#### Participants=10
- compact_14_opt: round_ms +1.03%, aggregate_ms +13.31%, decrypt_ms +8.72%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.016100
- compact_15_opt: round_ms +13.51%, aggregate_ms +340.13%, decrypt_ms +218.48%, comm_bytes +100.00%, secure_mem +113.59%, accuracy_gap +0.003500
- secure_15: round_ms +16.23%, aggregate_ms +410.42%, decrypt_ms +229.41%, comm_bytes +133.33%, secure_mem +149.19%, accuracy_gap +0.011200

#### Participants=20
- compact_14_opt: round_ms -0.25%, aggregate_ms -3.39%, decrypt_ms +4.10%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.004000
- compact_15_opt: round_ms +32.55%, aggregate_ms +220.19%, decrypt_ms +236.24%, comm_bytes +100.00%, secure_mem +112.77%, accuracy_gap -0.000800
- secure_15: round_ms +24.10%, aggregate_ms +154.35%, decrypt_ms +175.50%, comm_bytes +133.33%, secure_mem +148.23%, accuracy_gap +0.005800

#### Participants=30
- compact_14_opt: round_ms +1.24%, aggregate_ms +2.92%, decrypt_ms +5.38%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.003200
- compact_15_opt: round_ms +71.28%, aggregate_ms +308.41%, decrypt_ms +291.10%, comm_bytes +100.00%, secure_mem +112.45%, accuracy_gap +0.018100
- secure_15: round_ms +47.09%, aggregate_ms +169.38%, decrypt_ms +217.18%, comm_bytes +133.33%, secure_mem +147.86%, accuracy_gap +0.005500

#### Participants=40
- compact_14_opt: round_ms +4.47%, aggregate_ms +13.03%, decrypt_ms +20.04%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.032900
- compact_15_opt: round_ms +47.97%, aggregate_ms +139.48%, decrypt_ms +152.96%, comm_bytes +100.00%, secure_mem +112.29%, accuracy_gap +0.009700
- secure_15: round_ms +84.09%, aggregate_ms +256.23%, decrypt_ms +266.64%, comm_bytes +133.33%, secure_mem +147.67%, accuracy_gap +0.019400

### Dataset=fashionmnist, Strategy=gradient_accumulation
#### Participants=10
- compact_14_opt: round_ms +1.20%, aggregate_ms +21.08%, decrypt_ms +1.27%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.009500
- compact_15_opt: round_ms +11.52%, aggregate_ms +296.65%, decrypt_ms +178.15%, comm_bytes +100.00%, secure_mem +113.59%, accuracy_gap -0.000300
- secure_15: round_ms +9.71%, aggregate_ms +258.64%, decrypt_ms +158.70%, comm_bytes +133.33%, secure_mem +149.19%, accuracy_gap +0.014000

#### Participants=20
- compact_14_opt: round_ms -2.07%, aggregate_ms -4.74%, decrypt_ms -2.57%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.001800
- compact_15_opt: round_ms +22.31%, aggregate_ms +189.19%, decrypt_ms +163.91%, comm_bytes +100.00%, secure_mem +112.77%, accuracy_gap +0.011800
- secure_15: round_ms +21.16%, aggregate_ms +196.22%, decrypt_ms +139.06%, comm_bytes +133.33%, secure_mem +148.23%, accuracy_gap +0.003600

#### Participants=30
- compact_14_opt: round_ms -0.77%, aggregate_ms -6.25%, decrypt_ms +3.43%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.004400
- compact_15_opt: round_ms +38.39%, aggregate_ms +160.21%, decrypt_ms +140.30%, comm_bytes +100.00%, secure_mem +112.45%, accuracy_gap -0.001200
- secure_15: round_ms +41.48%, aggregate_ms +154.40%, decrypt_ms +178.82%, comm_bytes +133.33%, secure_mem +147.86%, accuracy_gap +0.005200

#### Participants=40
- compact_14_opt: round_ms +5.25%, aggregate_ms +23.82%, decrypt_ms +24.14%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.012800
- compact_15_opt: round_ms +61.06%, aggregate_ms +203.85%, decrypt_ms +122.11%, comm_bytes +100.00%, secure_mem +112.29%, accuracy_gap +0.010400
- secure_15: round_ms +65.86%, aggregate_ms +222.68%, decrypt_ms +130.31%, comm_bytes +133.33%, secure_mem +147.67%, accuracy_gap +0.015800

### Dataset=fashionmnist, Strategy=momentum
#### Participants=10
- compact_14_opt: round_ms -0.87%, aggregate_ms -21.12%, decrypt_ms -3.08%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.007600
- compact_15_opt: round_ms +9.86%, aggregate_ms +120.39%, decrypt_ms +134.43%, comm_bytes +100.00%, secure_mem +113.59%, accuracy_gap -0.001700
- secure_15: round_ms +11.17%, aggregate_ms +131.60%, decrypt_ms +137.70%, comm_bytes +133.33%, secure_mem +149.19%, accuracy_gap -0.009600

#### Participants=20
- compact_14_opt: round_ms -1.89%, aggregate_ms -5.19%, decrypt_ms -14.20%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.001600
- compact_15_opt: round_ms +32.70%, aggregate_ms +223.27%, decrypt_ms +162.91%, comm_bytes +100.00%, secure_mem +112.77%, accuracy_gap -0.003300
- secure_15: round_ms +31.85%, aggregate_ms +222.61%, decrypt_ms +164.81%, comm_bytes +133.33%, secure_mem +148.23%, accuracy_gap -0.001200

#### Participants=30
- compact_14_opt: round_ms +0.52%, aggregate_ms -4.50%, decrypt_ms +3.90%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.006700
- compact_15_opt: round_ms +51.81%, aggregate_ms +156.40%, decrypt_ms +169.63%, comm_bytes +100.00%, secure_mem +112.45%, accuracy_gap -0.003000
- secure_15: round_ms +52.09%, aggregate_ms +154.64%, decrypt_ms +174.61%, comm_bytes +133.33%, secure_mem +147.86%, accuracy_gap +0.002600

#### Participants=40
- compact_14_opt: round_ms -6.05%, aggregate_ms -10.55%, decrypt_ms -18.82%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap -0.007000
- compact_15_opt: round_ms +69.23%, aggregate_ms +156.46%, decrypt_ms +136.25%, comm_bytes +100.00%, secure_mem +112.29%, accuracy_gap -0.007200
- secure_15: round_ms +74.03%, aggregate_ms +162.94%, decrypt_ms +149.14%, comm_bytes +133.33%, secure_mem +147.67%, accuracy_gap -0.006700

### Dataset=fashionmnist, Strategy=weighted_average
#### Participants=10
- compact_14_opt: round_ms -0.11%, aggregate_ms -6.03%, decrypt_ms -6.61%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.006000
- compact_15_opt: round_ms +10.97%, aggregate_ms +197.69%, decrypt_ms +167.60%, comm_bytes +100.00%, secure_mem +113.59%, accuracy_gap +0.003300
- secure_15: round_ms +10.06%, aggregate_ms +191.60%, decrypt_ms +165.78%, comm_bytes +133.33%, secure_mem +149.19%, accuracy_gap +0.000600

#### Participants=20
- compact_14_opt: round_ms +1.70%, aggregate_ms -1.05%, decrypt_ms +9.09%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.007800
- compact_15_opt: round_ms +30.36%, aggregate_ms +180.99%, decrypt_ms +196.06%, comm_bytes +100.00%, secure_mem +112.77%, accuracy_gap +0.005200
- secure_15: round_ms +30.99%, aggregate_ms +200.57%, decrypt_ms +202.04%, comm_bytes +133.33%, secure_mem +148.23%, accuracy_gap +0.011300

#### Participants=30
- compact_14_opt: round_ms -0.93%, aggregate_ms +5.88%, decrypt_ms -3.18%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.001800
- compact_15_opt: round_ms +55.00%, aggregate_ms +186.31%, decrypt_ms +214.05%, comm_bytes +100.00%, secure_mem +112.45%, accuracy_gap -0.011500
- secure_15: round_ms +53.20%, aggregate_ms +200.08%, decrypt_ms +194.01%, comm_bytes +133.33%, secure_mem +147.86%, accuracy_gap -0.003300

#### Participants=40
- compact_14_opt: round_ms +9.05%, aggregate_ms +28.20%, decrypt_ms +22.55%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap -0.004000
- compact_15_opt: round_ms +75.93%, aggregate_ms +165.00%, decrypt_ms +198.83%, comm_bytes +100.00%, secure_mem +112.29%, accuracy_gap -0.006100
- secure_15: round_ms +79.70%, aggregate_ms +193.02%, decrypt_ms +191.38%, comm_bytes +133.33%, secure_mem +147.67%, accuracy_gap +0.000600

### Dataset=mnist, Strategy=gradient_accumulation
#### Participants=10
- compact_14_opt: round_ms -0.09%, aggregate_ms +4.12%, decrypt_ms -3.05%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap -0.001700
- compact_15_opt: round_ms +14.80%, aggregate_ms +315.77%, decrypt_ms +188.69%, comm_bytes +100.00%, secure_mem +113.59%, accuracy_gap +0.000000
- secure_15: round_ms +11.50%, aggregate_ms +260.52%, decrypt_ms +159.84%, comm_bytes +133.33%, secure_mem +149.19%, accuracy_gap +0.002100

#### Participants=20
- compact_14_opt: round_ms -3.56%, aggregate_ms -21.39%, decrypt_ms -12.32%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap -0.000800
- compact_15_opt: round_ms +27.93%, aggregate_ms +184.09%, decrypt_ms +164.04%, comm_bytes +100.00%, secure_mem +112.77%, accuracy_gap +0.003300
- secure_15: round_ms +20.25%, aggregate_ms +122.54%, decrypt_ms +133.13%, comm_bytes +133.33%, secure_mem +148.23%, accuracy_gap +0.001000

#### Participants=30
- compact_14_opt: round_ms +0.42%, aggregate_ms +1.98%, decrypt_ms +6.46%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.005100
- compact_15_opt: round_ms +58.32%, aggregate_ms +243.64%, decrypt_ms +200.63%, comm_bytes +100.00%, secure_mem +112.45%, accuracy_gap +0.009000
- secure_15: round_ms +60.17%, aggregate_ms +266.47%, decrypt_ms +192.68%, comm_bytes +133.33%, secure_mem +147.86%, accuracy_gap +0.003600

#### Participants=40
- compact_14_opt: round_ms -1.10%, aggregate_ms +0.02%, decrypt_ms -15.83%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.000900
- compact_15_opt: round_ms +65.18%, aggregate_ms +199.69%, decrypt_ms +93.56%, comm_bytes +100.00%, secure_mem +112.29%, accuracy_gap +0.006100
- secure_15: round_ms +63.73%, aggregate_ms +185.60%, decrypt_ms +99.70%, comm_bytes +133.33%, secure_mem +147.67%, accuracy_gap +0.003000

### Dataset=mnist, Strategy=momentum
#### Participants=10
- compact_14_opt: round_ms -1.12%, aggregate_ms -9.26%, decrypt_ms +0.51%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.000500
- compact_15_opt: round_ms +10.22%, aggregate_ms +226.30%, decrypt_ms +149.84%, comm_bytes +100.00%, secure_mem +113.59%, accuracy_gap +0.001700
- secure_15: round_ms +13.13%, aggregate_ms +239.14%, decrypt_ms +183.73%, comm_bytes +133.33%, secure_mem +149.19%, accuracy_gap +0.001800

#### Participants=20
- compact_14_opt: round_ms -2.77%, aggregate_ms -14.71%, decrypt_ms -13.66%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap -0.000500
- compact_15_opt: round_ms +24.75%, aggregate_ms +115.87%, decrypt_ms +149.07%, comm_bytes +100.00%, secure_mem +112.77%, accuracy_gap +0.001500
- secure_15: round_ms +25.23%, aggregate_ms +120.55%, decrypt_ms +146.82%, comm_bytes +133.33%, secure_mem +148.23%, accuracy_gap -0.002800

#### Participants=30
- compact_14_opt: round_ms +1.00%, aggregate_ms -5.22%, decrypt_ms +2.63%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap -0.001500
- compact_15_opt: round_ms +51.50%, aggregate_ms +142.39%, decrypt_ms +187.33%, comm_bytes +100.00%, secure_mem +112.45%, accuracy_gap -0.004900
- secure_15: round_ms +59.57%, aggregate_ms +157.58%, decrypt_ms +209.32%, comm_bytes +133.33%, secure_mem +147.86%, accuracy_gap -0.005300

#### Participants=40
- compact_14_opt: round_ms +3.97%, aggregate_ms +16.35%, decrypt_ms +10.10%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.003600
- compact_15_opt: round_ms +78.81%, aggregate_ms +178.31%, decrypt_ms +179.36%, comm_bytes +100.00%, secure_mem +112.29%, accuracy_gap +0.001600
- secure_15: round_ms +80.86%, aggregate_ms +196.34%, decrypt_ms +181.46%, comm_bytes +133.33%, secure_mem +147.67%, accuracy_gap +0.004300

### Dataset=mnist, Strategy=weighted_average
#### Participants=10
- compact_14_opt: round_ms +1.22%, aggregate_ms +0.62%, decrypt_ms -3.44%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap -0.001300
- compact_15_opt: round_ms +15.61%, aggregate_ms +336.01%, decrypt_ms +197.37%, comm_bytes +100.00%, secure_mem +113.59%, accuracy_gap +0.000500
- secure_15: round_ms +12.17%, aggregate_ms +239.10%, decrypt_ms +160.30%, comm_bytes +133.33%, secure_mem +149.19%, accuracy_gap -0.001500

#### Participants=20
- compact_14_opt: round_ms -2.88%, aggregate_ms -32.73%, decrypt_ms -7.39%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap -0.002100
- compact_15_opt: round_ms +33.37%, aggregate_ms +144.20%, decrypt_ms +221.62%, comm_bytes +100.00%, secure_mem +112.77%, accuracy_gap -0.002300
- secure_15: round_ms +32.96%, aggregate_ms +164.69%, decrypt_ms +201.01%, comm_bytes +133.33%, secure_mem +148.23%, accuracy_gap -0.002800

#### Participants=30
- compact_14_opt: round_ms +2.83%, aggregate_ms +19.67%, decrypt_ms -3.19%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap -0.002900
- compact_15_opt: round_ms +75.84%, aggregate_ms +262.60%, decrypt_ms +240.84%, comm_bytes +100.00%, secure_mem +112.45%, accuracy_gap -0.002400
- secure_15: round_ms +75.94%, aggregate_ms +285.34%, decrypt_ms +220.53%, comm_bytes +133.33%, secure_mem +147.86%, accuracy_gap -0.002100

#### Participants=40
- compact_14_opt: round_ms -0.60%, aggregate_ms -5.47%, decrypt_ms -3.77%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap -0.003400
- compact_15_opt: round_ms +69.92%, aggregate_ms +153.60%, decrypt_ms +164.79%, comm_bytes +100.00%, secure_mem +112.29%, accuracy_gap -0.004300
- secure_15: round_ms +77.70%, aggregate_ms +178.49%, decrypt_ms +183.67%, comm_bytes +133.33%, secure_mem +147.67%, accuracy_gap -0.003100

