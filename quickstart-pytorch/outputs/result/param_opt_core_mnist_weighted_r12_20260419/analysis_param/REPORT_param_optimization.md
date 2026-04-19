# 参数优化实验分析报告

## 可行性边界
- 目标安全等级: >= 128-bit
- 实验最小 security_bits: 128 (PASS)
- 目标最小精度(accuracy): >= 0.7000
- 实验最小 final_accuracy: 0.966800 (PASS)

## 参数压缩/调度压缩/系统压缩对照
- 参数压缩: logN, q_levels, scale_bits
- 调度压缩: mkhe_average_domain (ciphertext/plaintext)
- 系统压缩: mkhe_prune_inputs, mkhe_prune_partial_inputs

## 各参数方案总体表现

- baseline_14 [dataset=mnist, strategy=weighted_average]: acc=0.982125, round_ms=23976.67, aggregate_ms=1013.24, decrypt_ms=1304.27, comm_bytes=327155712.00, secure_mem=362545152.00
- compact_14_opt [dataset=mnist, strategy=weighted_average]: acc=0.982800, round_ms=21295.42, aggregate_ms=1042.43, decrypt_ms=1350.81, comm_bytes=272629760.00, secure_mem=302120960.00
- compact_15_opt [dataset=mnist, strategy=weighted_average]: acc=0.981625, round_ms=27185.83, aggregate_ms=3138.20, decrypt_ms=4035.63, comm_bytes=654311424.00, secure_mem=770703360.00
- plain_14 [dataset=mnist, strategy=weighted_average]: acc=0.981100, round_ms=21089.58, aggregate_ms=989.68, decrypt_ms=1331.94, comm_bytes=327155712.00, secure_mem=362545152.00
- prune_both_14 [dataset=mnist, strategy=weighted_average]: acc=0.982250, round_ms=24572.50, aggregate_ms=1038.52, decrypt_ms=1355.76, comm_bytes=327155712.00, secure_mem=362545152.00
- prune_inputs_14 [dataset=mnist, strategy=weighted_average]: acc=0.981150, round_ms=25260.83, aggregate_ms=1073.41, decrypt_ms=1406.18, comm_bytes=327155712.00, secure_mem=362545152.00
- q3_14 [dataset=mnist, strategy=weighted_average]: acc=0.979450, round_ms=23793.33, aggregate_ms=1021.51, decrypt_ms=1281.33, comm_bytes=163577856.00, secure_mem=181272576.00
- q5_14 [dataset=mnist, strategy=weighted_average]: acc=0.982025, round_ms=23898.75, aggregate_ms=956.00, decrypt_ms=1283.75, comm_bytes=272629760.00, secure_mem=302120960.00
- scale50_14 [dataset=mnist, strategy=weighted_average]: acc=0.981100, round_ms=22253.75, aggregate_ms=1066.30, decrypt_ms=1403.92, comm_bytes=327155712.00, secure_mem=362545152.00
- scale54_14 [dataset=mnist, strategy=weighted_average]: acc=0.980300, round_ms=21696.67, aggregate_ms=989.70, decrypt_ms=1263.28, comm_bytes=327155712.00, secure_mem=362545152.00
- secure_15 [dataset=mnist, strategy=weighted_average]: acc=0.981650, round_ms=21842.50, aggregate_ms=2594.51, decrypt_ms=3897.18, comm_bytes=763363328.00, secure_mem=899153920.00

## 相对基线(baseline_14)分参与方对比

### Dataset=mnist, Strategy=weighted_average
#### Participants=10
- compact_14_opt: round_ms +nan%, aggregate_ms +nan%, decrypt_ms +nan%, comm_bytes +nan%, secure_mem +nan%, accuracy_gap +0.001000
- compact_15_opt: round_ms +nan%, aggregate_ms +nan%, decrypt_ms +nan%, comm_bytes +nan%, secure_mem +nan%, accuracy_gap +0.000500
- plain_14: round_ms +nan%, aggregate_ms +nan%, decrypt_ms +nan%, comm_bytes +nan%, secure_mem +nan%, accuracy_gap +0.000900
- prune_both_14: round_ms +nan%, aggregate_ms +nan%, decrypt_ms +nan%, comm_bytes +nan%, secure_mem +nan%, accuracy_gap +0.000000
- prune_inputs_14: round_ms +nan%, aggregate_ms +nan%, decrypt_ms +nan%, comm_bytes +nan%, secure_mem +nan%, accuracy_gap -0.000600
- q3_14: round_ms +nan%, aggregate_ms +nan%, decrypt_ms +nan%, comm_bytes +nan%, secure_mem +nan%, accuracy_gap +0.000900
- q5_14: round_ms +nan%, aggregate_ms +nan%, decrypt_ms +nan%, comm_bytes +nan%, secure_mem +nan%, accuracy_gap +0.000900
- scale50_14: round_ms +nan%, aggregate_ms +nan%, decrypt_ms +nan%, comm_bytes +nan%, secure_mem +nan%, accuracy_gap -0.000700
- scale54_14: round_ms +nan%, aggregate_ms +nan%, decrypt_ms +nan%, comm_bytes +nan%, secure_mem +nan%, accuracy_gap +0.000100
- secure_15: round_ms +nan%, aggregate_ms +nan%, decrypt_ms +nan%, comm_bytes +nan%, secure_mem +nan%, accuracy_gap +0.000500

#### Participants=20
- compact_14_opt: round_ms -19.26%, aggregate_ms -16.28%, decrypt_ms -12.14%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.001600
- compact_15_opt: round_ms -3.00%, aggregate_ms +164.76%, decrypt_ms +166.47%, comm_bytes +100.00%, secure_mem +112.77%, accuracy_gap +0.000800
- plain_14: round_ms -20.62%, aggregate_ms -21.92%, decrypt_ms -5.96%, comm_bytes +0.00%, secure_mem +0.00%, accuracy_gap +0.002300
- prune_both_14: round_ms -5.30%, aggregate_ms -14.15%, decrypt_ms -13.46%, comm_bytes +0.00%, secure_mem +0.00%, accuracy_gap -0.000900
- prune_inputs_14: round_ms +4.60%, aggregate_ms -6.94%, decrypt_ms -4.39%, comm_bytes +0.00%, secure_mem +0.00%, accuracy_gap +0.000600
- q3_14: round_ms +1.35%, aggregate_ms -4.55%, decrypt_ms -7.54%, comm_bytes -50.00%, secure_mem -50.00%, accuracy_gap +0.000800
- q5_14: round_ms -6.38%, aggregate_ms -12.03%, decrypt_ms -3.59%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.003000
- scale50_14: round_ms -5.42%, aggregate_ms -12.32%, decrypt_ms -3.44%, comm_bytes +0.00%, secure_mem +0.00%, accuracy_gap +0.000200
- scale54_14: round_ms +0.49%, aggregate_ms -13.45%, decrypt_ms -7.40%, comm_bytes +0.00%, secure_mem +0.00%, accuracy_gap -0.000100
- secure_15: round_ms +9.30%, aggregate_ms +153.45%, decrypt_ms +167.53%, comm_bytes +133.33%, secure_mem +148.23%, accuracy_gap +0.002900

#### Participants=30
- compact_14_opt: round_ms -3.49%, aggregate_ms +13.86%, decrypt_ms +14.71%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.001700
- compact_15_opt: round_ms +28.99%, aggregate_ms +235.47%, decrypt_ms +239.88%, comm_bytes +100.00%, secure_mem +112.45%, accuracy_gap -0.001900
- plain_14: round_ms -3.87%, aggregate_ms +8.90%, decrypt_ms +7.85%, comm_bytes +0.00%, secure_mem +0.00%, accuracy_gap -0.000800
- prune_both_14: round_ms +9.90%, aggregate_ms +12.03%, decrypt_ms +16.29%, comm_bytes +0.00%, secure_mem +0.00%, accuracy_gap +0.003300
- prune_inputs_14: round_ms +6.08%, aggregate_ms +13.32%, decrypt_ms +16.47%, comm_bytes +0.00%, secure_mem +0.00%, accuracy_gap -0.002600
- q3_14: round_ms -2.78%, aggregate_ms +3.89%, decrypt_ms +2.34%, comm_bytes -50.00%, secure_mem -50.00%, accuracy_gap -0.001000
- q5_14: round_ms +5.45%, aggregate_ms -2.00%, decrypt_ms -0.14%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.001800
- scale50_14: round_ms -8.87%, aggregate_ms +15.29%, decrypt_ms +15.50%, comm_bytes +0.00%, secure_mem +0.00%, accuracy_gap +0.001900
- scale54_14: round_ms -19.03%, aggregate_ms +4.05%, decrypt_ms -0.12%, comm_bytes +0.00%, secure_mem +0.00%, accuracy_gap -0.001800
- secure_15: round_ms -26.24%, aggregate_ms +157.55%, decrypt_ms +220.98%, comm_bytes +133.33%, secure_mem +147.86%, accuracy_gap -0.000900

#### Participants=40
- compact_14_opt: round_ms +nan%, aggregate_ms +nan%, decrypt_ms +nan%, comm_bytes +nan%, secure_mem +nan%, accuracy_gap -0.001600
- compact_15_opt: round_ms +nan%, aggregate_ms +nan%, decrypt_ms +nan%, comm_bytes +nan%, secure_mem +nan%, accuracy_gap -0.001400
- plain_14: round_ms +nan%, aggregate_ms +nan%, decrypt_ms +nan%, comm_bytes +nan%, secure_mem +nan%, accuracy_gap -0.006500
- prune_both_14: round_ms +nan%, aggregate_ms +nan%, decrypt_ms +nan%, comm_bytes +nan%, secure_mem +nan%, accuracy_gap -0.001900
- prune_inputs_14: round_ms +nan%, aggregate_ms +nan%, decrypt_ms +nan%, comm_bytes +nan%, secure_mem +nan%, accuracy_gap -0.001300
- q3_14: round_ms +nan%, aggregate_ms +nan%, decrypt_ms +nan%, comm_bytes +nan%, secure_mem +nan%, accuracy_gap -0.011400
- q5_14: round_ms +nan%, aggregate_ms +nan%, decrypt_ms +nan%, comm_bytes +nan%, secure_mem +nan%, accuracy_gap -0.006100
- scale50_14: round_ms +nan%, aggregate_ms +nan%, decrypt_ms +nan%, comm_bytes +nan%, secure_mem +nan%, accuracy_gap -0.005500
- scale54_14: round_ms +nan%, aggregate_ms +nan%, decrypt_ms +nan%, comm_bytes +nan%, secure_mem +nan%, accuracy_gap -0.005500
- secure_15: round_ms +nan%, aggregate_ms +nan%, decrypt_ms +nan%, comm_bytes +nan%, secure_mem +nan%, accuracy_gap -0.004400

