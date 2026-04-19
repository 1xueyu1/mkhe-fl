# MKHE-CKKS Paper-to-System Crosswalk and Optimization Plan

## 1) Feasibility Boundaries

- Security target: >= 128-bit (enforced by init option `security_bits`, currently validated as >=128)
- Accuracy target: RMSE <= 1e-8 against plaintext FedAvg reference
- Workload used for backend sweep: synthetic vector length = 20000, participants in {10,20,30,40}

## 2) Paper Method Crosswalk

| Paper | Optimization layer | Mapping in this system | Observable metrics | Main bottleneck addressed | Expected gain | Main risk |
|---|---|---|---|---|---|---|
| Full RNS Variant of Approximate HE (SAC 2018 / ePrint 2018/931) | Arithmetic kernel efficiency | Parameter profile and Q/scale controls at init (`param_profile`, `q_levels`, `scale_bits`) | `encrypt_ms`, `aggregate_ms`, `decrypt_ms`, `total_ms`, `rmse` | High per-op cost from large N/long Q/over-conservative scale | Lower compute latency with bounded error | Too-short Q or too-small scale may reduce numeric stability |
| ELASM (USENIX Security 2024) | Execution scheduling | Deferred averaging in plaintext domain (`average_domain=plaintext`, `deferred_divide_by`) to avoid ciphertext-domain rescale in averaging path | `aggregate_ms`, `total_ms`, `deferred_divide_by`, `rmse` | Extra rescale/alignment cost in ciphertext pipeline | Lower aggregate time and end-to-end latency | Only semantically safe for weighted-average path unless strategy math is redesigned |
| Auto parameter selection (Expert Systems with Applications 2023) | Automatic tuning / multi-objective choice | Case sweep harness selecting parameter/optimization combinations and comparing latency, error, comm, memory | `summary_by_case_participants.csv` columns across latency, error, comm, memory | Manual trial-and-error parameter search | Reproducible parameter decision process | Model mismatch between synthetic benchmark and full FL runtime |
| CKKS parameter guideline (Scitepress 2025) | Engineering practice | Security-first boundary + parameter compression + scheduling + system memory controls | `security_bits`, `q_levels`, `scale_bits`, `total_bytes`, `secure_memory_bytes`, cipher-count after stages | Over-parameterization and intermediate-state memory growth | Better resource footprint and predictable scaling | Requires documenting scope/assumptions for reproducibility |

## 3) Implemented Changes

### Backend API and core
- Added init-time tuning options: `param_profile`, `q_levels`, `scale_bits`, `security_bits`.
- Added aggregate scheduling controls: `average_domain` (`ciphertext` or `plaintext`) and `prune_inputs`.
- Added decrypt controls: `divide_by` for deferred plaintext averaging.
- Added partial decrypt optimization: `prune_input` and no-op skip when client ID is not in ciphertext IDSet.

### Strategy/runtime wiring (quickstart)
- Added run-config passthrough for all above controls.
- Added strategy-side safety fallback: non-weighted strategies force ciphertext averaging when plaintext averaging is requested.
- Added metric annotations for optimization toggles in round payload.

## 4) Experiments and Artifacts

Sweep script:
- `backend/run_param_sweep.py`

Artifacts:
- `backend/analysis_param_sweep_20260417/raw_runs.csv`
- `backend/analysis_param_sweep_20260417/summary_by_case_participants.csv`
- `backend/analysis_param_sweep_20260417/REPORT_param_sweep.md`
- `backend/analysis_param_sweep_20260417/latency_total_ms.png`
- `backend/analysis_param_sweep_20260417/latency_aggregate_ms.png`
- `backend/analysis_param_sweep_20260417/accuracy_rmse.png`
- `backend/analysis_param_sweep_20260417/communication_bytes.png`
- `backend/analysis_param_sweep_20260417/memory_secure_bytes.png`

## 5) Key Result Snapshot

Compared with baseline_14, compact_14_opt (q-level/scale compression + plaintext deferred averaging + prune inputs) shows:
- Total latency improved by about 4.5% to 21.2% depending on participants.
- Aggregate stage improved strongly for most participant counts (except one outlier at 20 participants).
- Cipher count after aggregate dropped sharply (e.g., from 123 to 3 at 40 participants).
- RMSE increased but remained tiny (~1e-11), within a strict practical accuracy boundary.

## 6) Notes

- This sweep is backend micro-benchmarking through backend APIs, not a full Flower end-to-end retraining matrix.
- For thesis-quality final evidence, run a smaller end-to-end matrix with these new run-config options and merge with existing analysis pipeline.
