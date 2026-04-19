# Core Parameter Impact Findings (Reduced Matrix)

- Scope: mnist + weighted_average, clients={10,40}, cases=11, rounds=12, local_epochs=2, lr=0.005
- Baseline: baseline_14 (logN=14, compat439, q_levels=0, scale=52, ciphertext, no prune)
- Comparison metric: total_seconds (full training wall-clock) + final_accuracy

## Strongest Speedups vs Baseline
- c40 q5_14: 164.67s vs 176.38s (-6.64%), acc -0.0061
- c40 scale54_14: 164.94s vs 176.38s (-6.49%), acc -0.0055
- c40 q3_14: 167.06s vs 176.38s (-5.28%), acc -0.0114
- c40 compact_14_opt: 167.89s vs 176.38s (-4.81%), acc -0.0016
- c40 plain_14: 168.15s vs 176.38s (-4.67%), acc -0.0065
- c40 prune_inputs_14: 169.22s vs 176.38s (-4.06%), acc -0.0013

## Accuracy-Constrained Speedups (acc drop <= 0.005)
- c40 compact_14_opt: -4.81%, acc -0.0016
- c40 prune_inputs_14: -4.06%, acc -0.0013
- c10 compact_14_opt: -1.33%, acc +0.0010
- c10 scale54_14: -1.19%, acc +0.0001
- c10 q3_14: -1.02%, acc +0.0009
- c40 prune_both_14: -0.92%, acc -0.0019

## Practical Recommendation
- Prefer compact_14_opt as first choice under this setup: speed -4.81% with acc delta -0.0016.