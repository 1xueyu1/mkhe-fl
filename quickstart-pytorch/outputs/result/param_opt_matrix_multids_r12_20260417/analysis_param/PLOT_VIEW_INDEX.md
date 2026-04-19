# 图表查看索引（折线图与直方图分离）

## 正文主图（12组对照：每组包含折线图+直方图）

| Figure ID | Parameter Group | Metric Focus | Line Plot | Histogram |
|---|---|---|---|---|
| F01 | logN | latency | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_lines/plot_param_delta_logN_avg_round_total_ms.png | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_histograms/plot_param_hist_logN_avg_round_total_ms.png |
| F02 | logN | communication | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_lines/plot_param_delta_logN_avg_comm_bytes_per_round.png | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_histograms/plot_param_hist_logN_avg_comm_bytes_per_round.png |
| F03 | logN | accuracy | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_lines/plot_param_delta_logN_avg_final_accuracy.png | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_histograms/plot_param_hist_logN_avg_final_accuracy.png |
| F04 | q_levels | latency | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_lines/plot_param_delta_q_levels_avg_round_total_ms.png | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_histograms/plot_param_hist_q_levels_avg_round_total_ms.png |
| F05 | q_levels | communication | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_lines/plot_param_delta_q_levels_avg_comm_bytes_per_round.png | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_histograms/plot_param_hist_q_levels_avg_comm_bytes_per_round.png |
| F06 | q_levels | accuracy | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_lines/plot_param_delta_q_levels_avg_final_accuracy.png | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_histograms/plot_param_hist_q_levels_avg_final_accuracy.png |
| F07 | average_domain | latency | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_lines/plot_param_delta_average_domain_avg_round_total_ms.png | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_histograms/plot_param_hist_average_domain_avg_round_total_ms.png |
| F08 | average_domain | communication | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_lines/plot_param_delta_average_domain_avg_comm_bytes_per_round.png | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_histograms/plot_param_hist_average_domain_avg_comm_bytes_per_round.png |
| F09 | average_domain | accuracy | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_lines/plot_param_delta_average_domain_avg_final_accuracy.png | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_histograms/plot_param_hist_average_domain_avg_final_accuracy.png |
| F10 | prune_inputs | latency | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_lines/plot_param_delta_prune_inputs_avg_round_total_ms.png | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_histograms/plot_param_hist_prune_inputs_avg_round_total_ms.png |
| F11 | prune_inputs | communication | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_lines/plot_param_delta_prune_inputs_avg_comm_bytes_per_round.png | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_histograms/plot_param_hist_prune_inputs_avg_comm_bytes_per_round.png |
| F12 | prune_inputs | accuracy | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_lines/plot_param_delta_prune_inputs_avg_final_accuracy.png | outputs/result/param_opt_matrix_multids_r12_20260417/analysis_param/plot_param_delta_histograms/plot_param_hist_prune_inputs_avg_final_accuracy.png |

## 附录参数组（折线与直方图数量）

| Parameter Group | Line Plot Count | Histogram Count |
|---|---:|---:|
| param_profile | 6 | 6 |
| scale_bits | 6 | 6 |
| security_bits | 6 | 6 |
| prune_partial_inputs | 6 | 6 |
