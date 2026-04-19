# MKHE Backend Parameter Sweep Report

## Scope
- Compare parameter and optimization choices with fixed security target (>=128-bit).
- Metrics: encrypt/aggregate/decrypt latency, RMSE, communication bytes, estimated secure memory.

## Cases
- baseline_14: logN=14, q_levels=6, scale_bits=52, profile=compat439, average_domain=ciphertext, prune_inputs=0
- compact_14_opt: logN=14, q_levels=5, scale_bits=50, profile=compact, average_domain=plaintext, prune_inputs=1
- compact_15_opt: logN=15, q_levels=12, scale_bits=52, profile=compact, average_domain=plaintext, prune_inputs=1
- secure_15: logN=15, q_levels=14, scale_bits=54, profile=default880, average_domain=ciphertext, prune_inputs=0

## Baseline Delta vs baseline_14
### Participants=10
- compact_14_opt: total_ms -17.65%, aggregate_ms -45.97%, total_bytes +0.00%, secure_memory_bytes +0.00%, rmse=1.050e-11
- compact_15_opt: total_ms +113.15%, aggregate_ms +84.17%, total_bytes +33.33%, secure_memory_bytes +53.19%, rmse=5.256e-12
- secure_15: total_ms +162.07%, aggregate_ms +190.89%, total_bytes +33.33%, secure_memory_bytes +53.19%, rmse=1.546e-12

### Participants=20
- compact_14_opt: total_ms -4.53%, aggregate_ms +27.68%, total_bytes +0.00%, secure_memory_bytes +0.00%, rmse=7.437e-12
- compact_15_opt: total_ms +149.97%, aggregate_ms +294.98%, total_bytes +33.33%, secure_memory_bytes +51.72%, rmse=3.681e-12
- secure_15: total_ms +196.25%, aggregate_ms +365.00%, total_bytes +33.33%, secure_memory_bytes +51.72%, rmse=1.497e-12

### Participants=30
- compact_14_opt: total_ms -15.05%, aggregate_ms -28.88%, total_bytes +0.00%, secure_memory_bytes +0.00%, rmse=6.014e-12
- compact_15_opt: total_ms +124.77%, aggregate_ms +106.50%, total_bytes +33.33%, secure_memory_bytes +51.18%, rmse=3.033e-12
- secure_15: total_ms +178.16%, aggregate_ms +213.44%, total_bytes +33.33%, secure_memory_bytes +51.18%, rmse=1.626e-12

### Participants=40
- compact_14_opt: total_ms -21.15%, aggregate_ms -36.83%, total_bytes +0.00%, secure_memory_bytes +0.00%, rmse=5.220e-12
- compact_15_opt: total_ms +93.05%, aggregate_ms +53.59%, total_bytes +33.33%, secure_memory_bytes +50.90%, rmse=2.626e-12
- secure_15: total_ms +194.69%, aggregate_ms +252.59%, total_bytes +33.33%, secure_memory_bytes +50.90%, rmse=1.796e-12
