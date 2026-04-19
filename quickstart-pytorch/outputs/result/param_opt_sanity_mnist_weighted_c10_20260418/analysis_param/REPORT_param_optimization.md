# 参数优化实验分析报告

## 可行性边界
- 目标安全等级: >= 128-bit
- 实验最小 security_bits: 128 (PASS)
- 目标最小精度(accuracy): >= 0.7000
- 实验最小 final_accuracy: 0.987100 (PASS)

## 参数压缩/调度压缩/系统压缩对照
- 参数压缩: logN, q_levels, scale_bits
- 调度压缩: mkhe_average_domain (ciphertext/plaintext)
- 系统压缩: mkhe_prune_inputs, mkhe_prune_partial_inputs

## 各参数方案总体表现

- baseline_14 [dataset=mnist, strategy=weighted_average]: acc=0.987500, round_ms=10984.17, aggregate_ms=223.88, decrypt_ms=537.35, comm_bytes=138412032.00, secure_mem=162004992.00
- compact_14_opt [dataset=mnist, strategy=weighted_average]: acc=0.987400, round_ms=11031.67, aggregate_ms=202.65, decrypt_ms=514.56, comm_bytes=115343360.00, secure_mem=135004160.00
- compact_15_opt [dataset=mnist, strategy=weighted_average]: acc=0.989600, round_ms=11854.17, aggregate_ms=469.85, decrypt_ms=1192.48, comm_bytes=276824064.00, secure_mem=346030080.00
- compact_q5_14 [dataset=mnist, strategy=weighted_average]: acc=0.987400, round_ms=10887.50, aggregate_ms=201.74, decrypt_ms=533.30, comm_bytes=115343360.00, secure_mem=135004160.00
- plain_14 [dataset=mnist, strategy=weighted_average]: acc=0.988200, round_ms=11012.50, aggregate_ms=200.48, decrypt_ms=492.20, comm_bytes=138412032.00, secure_mem=162004992.00
- profile_compact_14 [dataset=mnist, strategy=weighted_average]: acc=0.989800, round_ms=10858.33, aggregate_ms=175.57, decrypt_ms=485.79, comm_bytes=115343360.00, secure_mem=135004160.00
- prune_both_14 [dataset=mnist, strategy=weighted_average]: acc=0.988200, round_ms=11080.83, aggregate_ms=187.35, decrypt_ms=493.33, comm_bytes=138412032.00, secure_mem=162004992.00
- prune_inputs_14 [dataset=mnist, strategy=weighted_average]: acc=0.988700, round_ms=11000.00, aggregate_ms=169.61, decrypt_ms=486.88, comm_bytes=138412032.00, secure_mem=162004992.00
- q3_14 [dataset=mnist, strategy=weighted_average]: acc=0.987600, round_ms=10883.33, aggregate_ms=164.52, decrypt_ms=458.97, comm_bytes=69206016.00, secure_mem=81002496.00
- q5_14 [dataset=mnist, strategy=weighted_average]: acc=0.989000, round_ms=10868.33, aggregate_ms=184.33, decrypt_ms=490.33, comm_bytes=115343360.00, secure_mem=135004160.00
- scale50_14 [dataset=mnist, strategy=weighted_average]: acc=0.988700, round_ms=10893.33, aggregate_ms=188.69, decrypt_ms=502.20, comm_bytes=138412032.00, secure_mem=162004992.00
- scale54_14 [dataset=mnist, strategy=weighted_average]: acc=0.988800, round_ms=10926.67, aggregate_ms=171.77, decrypt_ms=476.57, comm_bytes=138412032.00, secure_mem=162004992.00
- secure_15 [dataset=mnist, strategy=weighted_average]: acc=0.989000, round_ms=12004.17, aggregate_ms=480.48, decrypt_ms=1217.79, comm_bytes=322961408.00, secure_mem=403701760.00
- secure_15_plain [dataset=mnist, strategy=weighted_average]: acc=0.987100, round_ms=11855.00, aggregate_ms=459.33, decrypt_ms=1208.00, comm_bytes=322961408.00, secure_mem=403701760.00

## 相对基线(baseline_14)分参与方对比

### Dataset=mnist, Strategy=weighted_average
#### Participants=10
- compact_14_opt: round_ms +0.43%, aggregate_ms -9.49%, decrypt_ms -4.24%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap -0.000100
- compact_15_opt: round_ms +7.92%, aggregate_ms +109.86%, decrypt_ms +121.92%, comm_bytes +100.00%, secure_mem +113.59%, accuracy_gap +0.002100
- compact_q5_14: round_ms -0.88%, aggregate_ms -9.89%, decrypt_ms -0.75%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap -0.000100
- plain_14: round_ms +0.26%, aggregate_ms -10.45%, decrypt_ms -8.40%, comm_bytes +0.00%, secure_mem +0.00%, accuracy_gap +0.000700
- profile_compact_14: round_ms -1.15%, aggregate_ms -21.58%, decrypt_ms -9.60%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.002300
- prune_both_14: round_ms +0.88%, aggregate_ms -16.32%, decrypt_ms -8.19%, comm_bytes +0.00%, secure_mem +0.00%, accuracy_gap +0.000700
- prune_inputs_14: round_ms +0.14%, aggregate_ms -24.24%, decrypt_ms -9.39%, comm_bytes +0.00%, secure_mem +0.00%, accuracy_gap +0.001200
- q3_14: round_ms -0.92%, aggregate_ms -26.52%, decrypt_ms -14.59%, comm_bytes -50.00%, secure_mem -50.00%, accuracy_gap +0.000100
- q5_14: round_ms -1.05%, aggregate_ms -17.67%, decrypt_ms -8.75%, comm_bytes -16.67%, secure_mem -16.67%, accuracy_gap +0.001500
- scale50_14: round_ms -0.83%, aggregate_ms -15.72%, decrypt_ms -6.54%, comm_bytes +0.00%, secure_mem +0.00%, accuracy_gap +0.001200
- scale54_14: round_ms -0.52%, aggregate_ms -23.28%, decrypt_ms -11.31%, comm_bytes +0.00%, secure_mem +0.00%, accuracy_gap +0.001300
- secure_15: round_ms +9.29%, aggregate_ms +114.61%, decrypt_ms +126.63%, comm_bytes +133.33%, secure_mem +149.19%, accuracy_gap +0.001500
- secure_15_plain: round_ms +7.93%, aggregate_ms +105.16%, decrypt_ms +124.80%, comm_bytes +133.33%, secure_mem +149.19%, accuracy_gap -0.000400

