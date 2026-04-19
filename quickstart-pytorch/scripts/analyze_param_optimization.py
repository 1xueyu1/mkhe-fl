import argparse
import ast
import csv
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import matplotlib.pyplot as plt


ANSI_ESCAPE_RE = re.compile(r"\x1B\[[0-?]*[ -/]*[@-~]")
MKHE_METRIC_RE = re.compile(r"训练聚合指标:\s*(\{[^\n]*\})")
MKHE_SLOTS_RE = re.compile(r"MKHE 初始化完成:\s*slots=([0-9]+)")
MKHE_FINISH_RE = re.compile(r"MKHEFedAvg\s*执行完成，用时\s*([0-9.]+)s")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Analyze parameter optimization matrix results and generate comparison plots"
    )
    parser.add_argument(
        "--base-dir",
        type=Path,
        required=True,
        help="Directory containing run_status.csv",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Output directory (default: <base-dir>/analysis_param)",
    )
    parser.add_argument(
        "--baseline-case",
        default="baseline_14",
        help="Baseline case id for relative comparison",
    )
    parser.add_argument(
        "--target-security-bits",
        type=int,
        default=128,
        help="Feasibility boundary: minimum security bits",
    )
    parser.add_argument(
        "--target-accuracy-min",
        type=float,
        default=0.70,
        help="Feasibility boundary: minimum final accuracy",
    )
    parser.add_argument(
        "--strategies",
        default="",
        help="Optional comma-separated strategy whitelist (e.g., weighted_average,momentum)",
    )
    return parser.parse_args()


def _to_int(value: object, default: int = 0) -> int:
    try:
        return int(float(str(value)))
    except (TypeError, ValueError):
        return default


def _to_float(value: object, default: float = math.nan) -> float:
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return default


def _safe_mean(values: List[float]) -> float:
    clean = [v for v in values if not math.isnan(v)]
    if not clean:
        return math.nan
    return sum(clean) / len(clean)


def _safe_min(values: List[float]) -> float:
    clean = [v for v in values if not math.isnan(v)]
    if not clean:
        return math.nan
    return min(clean)


def _safe_max(values: List[float]) -> float:
    clean = [v for v in values if not math.isnan(v)]
    if not clean:
        return math.nan
    return max(clean)


def _split_csv_arg(value: str) -> List[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _slug(value: str) -> str:
    out = re.sub(r"[^a-zA-Z0-9]+", "_", value.strip())
    return out.strip("_") or "group"


def _read_clean_log(log_path: Path) -> str:
    if not log_path.exists():
        return ""
    raw = log_path.read_text(encoding="utf-8", errors="ignore")
    return ANSI_ESCAPE_RE.sub("", raw)


def _parse_mkhe_round_metrics(clean_log_text: str) -> List[Dict[str, float]]:
    metrics: List[Dict[str, float]] = []
    for match in MKHE_METRIC_RE.finditer(clean_log_text):
        text = match.group(1)
        try:
            obj = ast.literal_eval(text)
        except (SyntaxError, ValueError):
            continue
        if not isinstance(obj, dict):
            continue
        parsed: Dict[str, float] = {}
        for key, value in obj.items():
            try:
                parsed[str(key)] = float(value)
            except (TypeError, ValueError):
                continue
        metrics.append(parsed)
    return metrics


def _cipher_bytes_per_item_from_slots(slots: float) -> float:
    return float(slots) * 32.0


def read_status_rows(path: Path) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(
                {
                    "index": _to_int(row.get("index", "")),
                    "case_id": str(row.get("case_id", "")).strip(),
                    "mkhe_log_n": _to_int(row.get("mkhe_log_n", "")),
                    "mkhe_param_profile": str(row.get("mkhe_param_profile", "")).strip(),
                    "mkhe_q_levels": _to_int(row.get("mkhe_q_levels", "")),
                    "mkhe_scale_bits": _to_int(row.get("mkhe_scale_bits", "")),
                    "mkhe_security_bits": _to_int(row.get("mkhe_security_bits", "")),
                    "mkhe_average_domain": str(row.get("mkhe_average_domain", "")).strip(),
                    "mkhe_prune_inputs": _to_int(row.get("mkhe_prune_inputs", "")),
                    "mkhe_prune_partial_inputs": _to_int(row.get("mkhe_prune_partial_inputs", "")),
                    "clients": _to_int(row.get("clients", "")),
                    "dataset": str(row.get("dataset", "")).strip(),
                    "strategy": str(row.get("strategy", "")).strip(),
                    "exit_code": str(row.get("exit_code", "")).strip(),
                    "final_round": _to_int(row.get("final_round", "")),
                    "final_accuracy": _to_float(row.get("final_accuracy", "")),
                    "final_loss": _to_float(row.get("final_loss", "")),
                    "total_seconds": _to_float(row.get("total_seconds", "")),
                    "log_path": str(row.get("log_path", "")).strip(),
                }
            )
    return rows


def merge_rows(base_dir: Path) -> List[Dict[str, object]]:
    status_files = sorted(base_dir.glob("shard_*/run_status.csv"))
    if not status_files:
        flat = base_dir / "run_status.csv"
        if flat.exists():
            status_files = [flat]
    if not status_files:
        raise RuntimeError(f"No run_status.csv found in {base_dir}")

    merged: Dict[Tuple[str, int, str, str], Dict[str, object]] = {}
    for status_file in status_files:
        for row in read_status_rows(status_file):
            key = (
                str(row["case_id"]),
                int(row["clients"]),
                str(row["dataset"]),
                str(row["strategy"]),
            )
            # Keep the most recently observed row in file order.
            # This is robust when retry runs use a different index space
            # (for example, rerunning a single key with idx=1).
            merged[key] = row

    return sorted(
        merged.values(),
        key=lambda r: (
            str(r["case_id"]),
            int(r["clients"]),
            str(r["dataset"]),
            str(r["strategy"]),
        ),
    )


def extract_overhead_row(run_row: Dict[str, object]) -> Dict[str, object]:
    case_id = str(run_row["case_id"])
    clients = int(run_row["clients"])
    dataset = str(run_row["dataset"])
    strategy = str(run_row["strategy"])
    log_path = Path(str(run_row.get("log_path", "")))

    clean_log = _read_clean_log(log_path)
    slots_match = MKHE_SLOTS_RE.search(clean_log)
    mkhe_slots = float(slots_match.group(1)) if slots_match else math.nan
    cipher_bytes_per_item = (
        _cipher_bytes_per_item_from_slots(mkhe_slots)
        if not math.isnan(mkhe_slots)
        else math.nan
    )

    rounds = _parse_mkhe_round_metrics(clean_log)
    rounds_observed = len(rounds)

    total_seconds = _to_float(run_row.get("total_seconds", math.nan), math.nan)
    if math.isnan(total_seconds):
        total_match = MKHE_FINISH_RE.search(clean_log)
        if total_match:
            total_seconds = _to_float(total_match.group(1), math.nan)

    avg_client_train_ms = _safe_mean([r.get("client_train_ms", math.nan) for r in rounds])
    avg_client_encrypt_ms = _safe_mean([r.get("client_encrypt_ms", math.nan) for r in rounds])
    avg_aggregate_ms = _safe_mean([r.get("aggregate_ms", math.nan) for r in rounds])
    avg_decrypt_ms = _safe_mean([r.get("decrypt_ms", math.nan) for r in rounds])
    avg_round_secure_ms = _safe_mean([r.get("mkhe_round_ms", math.nan) for r in rounds])
    avg_upload_bytes = _safe_mean([r.get("upload_bytes", math.nan) for r in rounds])
    avg_download_bytes = _safe_mean([r.get("download_bytes", math.nan) for r in rounds])
    avg_comm_bytes = _safe_mean([r.get("total_bytes", math.nan) for r in rounds])
    avg_cipher_memory_bytes = _safe_mean([r.get("cipher_memory_bytes", math.nan) for r in rounds])
    avg_key_memory_bytes = _safe_mean([r.get("key_memory_bytes", math.nan) for r in rounds])
    avg_secure_memory_bytes = _safe_mean([r.get("secure_memory_bytes", math.nan) for r in rounds])
    avg_input_cipher_count = _safe_mean([r.get("input_cipher_count", math.nan) for r in rounds])
    avg_output_cipher_count = _safe_mean([r.get("output_cipher_count", math.nan) for r in rounds])

    if math.isnan(avg_upload_bytes) and not math.isnan(cipher_bytes_per_item) and not math.isnan(avg_input_cipher_count):
        avg_upload_bytes = max(avg_input_cipher_count - avg_output_cipher_count, 0.0) * cipher_bytes_per_item
    if math.isnan(avg_download_bytes) and not math.isnan(cipher_bytes_per_item) and not math.isnan(avg_output_cipher_count):
        avg_download_bytes = avg_output_cipher_count * cipher_bytes_per_item
    if math.isnan(avg_comm_bytes) and not math.isnan(avg_upload_bytes) and not math.isnan(avg_download_bytes):
        avg_comm_bytes = avg_upload_bytes + avg_download_bytes

    if math.isnan(avg_cipher_memory_bytes) and not math.isnan(cipher_bytes_per_item) and not math.isnan(avg_input_cipher_count):
        avg_cipher_memory_bytes = (avg_input_cipher_count + avg_output_cipher_count) * cipher_bytes_per_item
    if math.isnan(avg_key_memory_bytes) and not math.isnan(mkhe_slots):
        avg_key_memory_bytes = (float(clients) + 4.0) * float(mkhe_slots) * 16.0
    if math.isnan(avg_secure_memory_bytes) and not math.isnan(avg_cipher_memory_bytes) and not math.isnan(avg_key_memory_bytes):
        avg_secure_memory_bytes = avg_cipher_memory_bytes + avg_key_memory_bytes

    avg_round_total_ms = math.nan
    if rounds_observed > 0 and not math.isnan(total_seconds):
        avg_round_total_ms = total_seconds * 1000.0 / float(rounds_observed)

    return {
        "case_id": case_id,
        "mkhe_log_n": int(run_row["mkhe_log_n"]),
        "mkhe_param_profile": str(run_row["mkhe_param_profile"]),
        "mkhe_q_levels": int(run_row["mkhe_q_levels"]),
        "mkhe_scale_bits": int(run_row["mkhe_scale_bits"]),
        "mkhe_security_bits": int(run_row["mkhe_security_bits"]),
        "mkhe_average_domain": str(run_row["mkhe_average_domain"]),
        "mkhe_prune_inputs": int(run_row["mkhe_prune_inputs"]),
        "mkhe_prune_partial_inputs": int(run_row["mkhe_prune_partial_inputs"]),
        "clients": clients,
        "dataset": dataset,
        "strategy": strategy,
        "final_accuracy": _to_float(run_row.get("final_accuracy", math.nan), math.nan),
        "final_loss": _to_float(run_row.get("final_loss", math.nan), math.nan),
        "rounds_observed": rounds_observed,
        "total_seconds": total_seconds,
        "avg_round_total_ms": avg_round_total_ms,
        "avg_client_train_ms": avg_client_train_ms,
        "avg_client_encrypt_ms": avg_client_encrypt_ms,
        "avg_aggregate_ms": avg_aggregate_ms,
        "avg_decrypt_ms": avg_decrypt_ms,
        "avg_round_secure_ms": avg_round_secure_ms,
        "avg_upload_bytes_per_round": avg_upload_bytes,
        "avg_download_bytes_per_round": avg_download_bytes,
        "avg_comm_bytes_per_round": avg_comm_bytes,
        "avg_input_cipher_count": avg_input_cipher_count,
        "avg_output_cipher_count": avg_output_cipher_count,
        "avg_cipher_memory_bytes": avg_cipher_memory_bytes,
        "avg_key_memory_bytes": avg_key_memory_bytes,
        "avg_secure_memory_bytes": avg_secure_memory_bytes,
        "log_path": str(log_path),
    }


def extract_round_overhead_rows(run_row: Dict[str, object]) -> List[Dict[str, object]]:
    log_path = Path(str(run_row.get("log_path", "")))
    clean_log = _read_clean_log(log_path)
    rounds = _parse_mkhe_round_metrics(clean_log)

    rows: List[Dict[str, object]] = []
    for round_idx, metric in enumerate(rounds, start=1):
        rows.append(
            {
                "case_id": str(run_row["case_id"]),
                "mkhe_log_n": int(run_row["mkhe_log_n"]),
                "mkhe_param_profile": str(run_row["mkhe_param_profile"]),
                "mkhe_q_levels": int(run_row["mkhe_q_levels"]),
                "mkhe_scale_bits": int(run_row["mkhe_scale_bits"]),
                "mkhe_security_bits": int(run_row["mkhe_security_bits"]),
                "mkhe_average_domain": str(run_row["mkhe_average_domain"]),
                "mkhe_prune_inputs": int(run_row["mkhe_prune_inputs"]),
                "mkhe_prune_partial_inputs": int(run_row["mkhe_prune_partial_inputs"]),
                "clients": int(run_row["clients"]),
                "dataset": str(run_row["dataset"]),
                "strategy": str(run_row["strategy"]),
                "round": round_idx,
                "final_accuracy": _to_float(run_row.get("final_accuracy", math.nan), math.nan),
                "final_loss": _to_float(run_row.get("final_loss", math.nan), math.nan),
                "client_encrypt_ms": _to_float(metric.get("client_encrypt_ms", math.nan), math.nan),
                "aggregate_ms": _to_float(metric.get("aggregate_ms", math.nan), math.nan),
                "decrypt_ms": _to_float(metric.get("decrypt_ms", math.nan), math.nan),
                "round_secure_ms": _to_float(metric.get("mkhe_round_ms", math.nan), math.nan),
                "upload_bytes": _to_float(metric.get("upload_bytes", math.nan), math.nan),
                "download_bytes": _to_float(metric.get("download_bytes", math.nan), math.nan),
                "total_bytes": _to_float(metric.get("total_bytes", math.nan), math.nan),
                "cipher_memory_bytes": _to_float(metric.get("cipher_memory_bytes", math.nan), math.nan),
                "key_memory_bytes": _to_float(metric.get("key_memory_bytes", math.nan), math.nan),
                "secure_memory_bytes": _to_float(metric.get("secure_memory_bytes", math.nan), math.nan),
                "log_path": str(log_path),
            }
        )

    return rows


def write_csv(rows: List[Dict[str, object]], out_csv: Path, columns: List[str]) -> None:
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in columns})


def summarize_case_clients(overhead_rows: List[Dict[str, object]]) -> List[Dict[str, object]]:
    groups: Dict[Tuple[str, int, str, str], List[Dict[str, object]]] = defaultdict(list)
    for row in overhead_rows:
        key = (
            str(row["case_id"]),
            int(row["clients"]),
            str(row["dataset"]),
            str(row["strategy"]),
        )
        groups[key].append(row)

    summary: List[Dict[str, object]] = []
    for (case_id, clients, dataset, strategy), rows in sorted(
        groups.items(),
        key=lambda x: (x[0][2], x[0][3], x[0][0], x[0][1]),
    ):
        ref = rows[0]

        def mean(key: str) -> float:
            return _safe_mean([_to_float(r.get(key, math.nan), math.nan) for r in rows])

        def min_v(key: str) -> float:
            return _safe_min([_to_float(r.get(key, math.nan), math.nan) for r in rows])

        def max_v(key: str) -> float:
            return _safe_max([_to_float(r.get(key, math.nan), math.nan) for r in rows])

        summary.append(
            {
                "case_id": case_id,
                "clients": clients,
                "dataset": dataset,
                "strategy": strategy,
                "mkhe_log_n": int(ref["mkhe_log_n"]),
                "mkhe_param_profile": str(ref["mkhe_param_profile"]),
                "mkhe_q_levels": int(ref["mkhe_q_levels"]),
                "mkhe_scale_bits": int(ref["mkhe_scale_bits"]),
                "mkhe_security_bits": int(ref["mkhe_security_bits"]),
                "mkhe_average_domain": str(ref["mkhe_average_domain"]),
                "mkhe_prune_inputs": int(ref["mkhe_prune_inputs"]),
                "mkhe_prune_partial_inputs": int(ref["mkhe_prune_partial_inputs"]),
                "records": len(rows),
                "avg_final_accuracy": mean("final_accuracy"),
                "min_final_accuracy": min_v("final_accuracy"),
                "max_final_accuracy": max_v("final_accuracy"),
                "avg_final_loss": mean("final_loss"),
                "avg_round_total_ms": mean("avg_round_total_ms"),
                "avg_client_encrypt_ms": mean("avg_client_encrypt_ms"),
                "avg_aggregate_ms": mean("avg_aggregate_ms"),
                "avg_decrypt_ms": mean("avg_decrypt_ms"),
                "avg_comm_bytes_per_round": mean("avg_comm_bytes_per_round"),
                "avg_secure_memory_bytes": mean("avg_secure_memory_bytes"),
            }
        )

    return summary


def summarize_case_overall(case_clients_rows: List[Dict[str, object]]) -> List[Dict[str, object]]:
    groups: Dict[Tuple[str, str, str], List[Dict[str, object]]] = defaultdict(list)
    for row in case_clients_rows:
        key = (
            str(row["case_id"]),
            str(row["dataset"]),
            str(row["strategy"]),
        )
        groups[key].append(row)

    summary: List[Dict[str, object]] = []
    for (case_id, dataset, strategy), rows in sorted(groups.items(), key=lambda x: (x[0][1], x[0][2], x[0][0])):
        ref = rows[0]

        def mean(key: str) -> float:
            return _safe_mean([_to_float(r.get(key, math.nan), math.nan) for r in rows])

        def min_v(key: str) -> float:
            return _safe_min([_to_float(r.get(key, math.nan), math.nan) for r in rows])

        def max_v(key: str) -> float:
            return _safe_max([_to_float(r.get(key, math.nan), math.nan) for r in rows])

        summary.append(
            {
                "case_id": case_id,
                "dataset": dataset,
                "strategy": strategy,
                "mkhe_log_n": int(ref["mkhe_log_n"]),
                "mkhe_param_profile": str(ref["mkhe_param_profile"]),
                "mkhe_q_levels": int(ref["mkhe_q_levels"]),
                "mkhe_scale_bits": int(ref["mkhe_scale_bits"]),
                "mkhe_security_bits": int(ref["mkhe_security_bits"]),
                "mkhe_average_domain": str(ref["mkhe_average_domain"]),
                "mkhe_prune_inputs": int(ref["mkhe_prune_inputs"]),
                "mkhe_prune_partial_inputs": int(ref["mkhe_prune_partial_inputs"]),
                "participants_points": len(rows),
                "avg_final_accuracy": mean("avg_final_accuracy"),
                "min_final_accuracy": min_v("min_final_accuracy"),
                "max_final_accuracy": max_v("max_final_accuracy"),
                "avg_final_loss": mean("avg_final_loss"),
                "avg_round_total_ms": mean("avg_round_total_ms"),
                "avg_client_encrypt_ms": mean("avg_client_encrypt_ms"),
                "avg_aggregate_ms": mean("avg_aggregate_ms"),
                "avg_decrypt_ms": mean("avg_decrypt_ms"),
                "avg_comm_bytes_per_round": mean("avg_comm_bytes_per_round"),
                "avg_secure_memory_bytes": mean("avg_secure_memory_bytes"),
            }
        )

    return summary


def _lines_by_case(rows: List[Dict[str, object]], metric_key: str) -> Dict[str, Tuple[List[int], List[float]]]:
    grouped: Dict[str, List[Dict[str, object]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["case_id"])].append(row)

    out: Dict[str, Tuple[List[int], List[float]]] = {}
    for case_id, items in grouped.items():
        items = sorted(items, key=lambda r: int(r["clients"]))
        xs = [int(r["clients"]) for r in items]
        ys = [_to_float(r.get(metric_key, math.nan), math.nan) for r in items]
        out[case_id] = (xs, ys)

    return out


def plot_lines_by_clients(rows: List[Dict[str, object]], metric_key: str, title: str, y_label: str, out_path: Path) -> None:
    series = _lines_by_case(rows, metric_key)
    fig, ax = plt.subplots(figsize=(9.2, 5.2))
    for case_id in sorted(series.keys()):
        xs, ys = series[case_id]
        ax.plot(xs, ys, marker="o", linewidth=2, label=case_id)
    ax.set_xlabel("Participants")
    ax.set_ylabel(y_label)
    ax.set_title(title)
    ax.grid(alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_path, dpi=220)
    plt.close(fig)


def plot_tradeoff(case_overall_rows: List[Dict[str, object]], out_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8.2, 5.2))
    for row in case_overall_rows:
        x = _to_float(row.get("avg_round_total_ms", math.nan), math.nan)
        y = _to_float(row.get("avg_final_accuracy", math.nan), math.nan)
        case_id = str(row["case_id"])
        ax.scatter([x], [y], s=80)
        ax.text(x, y, case_id)

    ax.set_xlabel("Average Round Total Time (ms)")
    ax.set_ylabel("Average Final Accuracy")
    ax.set_title("Accuracy-Latency Tradeoff by Parameter Case")
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(out_path, dpi=220)
    plt.close(fig)


def _mean_by_clients_for_param_delta(
    rows: List[Dict[str, object]],
    baseline_case: str,
    param_key: str,
    metric_key: str,
    delta_mode: str,
) -> Dict[str, Tuple[List[int], List[float]]]:
    baseline_lookup: Dict[Tuple[str, str, int], Dict[str, object]] = {}
    for row in rows:
        if str(row.get("case_id", "")) != baseline_case:
            continue
        base_key = (
            str(row.get("dataset", "")),
            str(row.get("strategy", "")),
            int(row.get("clients", 0)),
        )
        baseline_lookup[base_key] = row

    grouped: Dict[Tuple[str, int], List[float]] = defaultdict(list)
    for row in rows:
        base_key = (
            str(row.get("dataset", "")),
            str(row.get("strategy", "")),
            int(row.get("clients", 0)),
        )
        base = baseline_lookup.get(base_key)
        if base is None:
            continue

        cur_v = _to_float(row.get(metric_key, math.nan), math.nan)
        base_v = _to_float(base.get(metric_key, math.nan), math.nan)
        if math.isnan(cur_v) or math.isnan(base_v):
            continue

        if delta_mode == "absolute":
            delta = cur_v - base_v
        else:
            if base_v == 0:
                continue
            delta = (cur_v - base_v) / base_v * 100.0

        param_val = str(row.get(param_key, ""))
        grouped[(param_val, int(row.get("clients", 0)))].append(delta)

    param_values = sorted({key[0] for key in grouped.keys()})
    out: Dict[str, Tuple[List[int], List[float]]] = {}
    for param_val in param_values:
        clients = sorted({client for (value, client) in grouped.keys() if value == param_val})
        xs: List[int] = []
        ys: List[float] = []
        for client in clients:
            values = grouped.get((param_val, client), [])
            mean_v = _safe_mean(values)
            if math.isnan(mean_v):
                continue
            xs.append(client)
            ys.append(mean_v)
        if xs:
            out[param_val] = (xs, ys)

    return out


def plot_param_delta_lines_by_clients(
    rows: List[Dict[str, object]],
    baseline_case: str,
    param_key: str,
    param_label: str,
    metric_key: str,
    metric_label: str,
    delta_mode: str,
    out_path: Path,
) -> None:
    series = _mean_by_clients_for_param_delta(
        rows=rows,
        baseline_case=baseline_case,
        param_key=param_key,
        metric_key=metric_key,
        delta_mode=delta_mode,
    )
    if not series:
        return

    fig, ax = plt.subplots(figsize=(9.4, 5.4))
    for param_val in sorted(series.keys()):
        xs, ys = series[param_val]
        ax.plot(xs, ys, marker="o", linewidth=2, label=f"{param_label}={param_val}")

    ax.axhline(0.0, color="#999999", linewidth=1, linestyle="--")
    ax.set_xlabel("Participants")
    ax.set_ylabel(metric_label)
    ax.set_title(f"Parameter Impact on {metric_label} ({param_label}, baseline={baseline_case})")
    ax.grid(alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_path, dpi=220)
    plt.close(fig)


def _sort_param_values(values: Iterable[str]) -> List[str]:
    unique = sorted(set(values))

    def key_func(v: str) -> Tuple[int, float, str]:
        try:
            return (0, float(v), v)
        except ValueError:
            return (1, 0.0, v)

    return sorted(unique, key=key_func)


def _mean_delta_by_param(
    rows: List[Dict[str, object]],
    baseline_case: str,
    param_key: str,
    metric_key: str,
    delta_mode: str,
) -> Dict[str, float]:
    baseline_lookup: Dict[Tuple[str, str, int], Dict[str, object]] = {}
    for row in rows:
        if str(row.get("case_id", "")) != baseline_case:
            continue
        baseline_lookup[
            (
                str(row.get("dataset", "")),
                str(row.get("strategy", "")),
                int(row.get("clients", 0)),
            )
        ] = row

    grouped: Dict[str, List[float]] = defaultdict(list)
    for row in rows:
        key = (
            str(row.get("dataset", "")),
            str(row.get("strategy", "")),
            int(row.get("clients", 0)),
        )
        base = baseline_lookup.get(key)
        if base is None:
            continue

        cur_v = _to_float(row.get(metric_key, math.nan), math.nan)
        base_v = _to_float(base.get(metric_key, math.nan), math.nan)
        if math.isnan(cur_v) or math.isnan(base_v):
            continue

        if delta_mode == "absolute":
            delta = cur_v - base_v
        else:
            if base_v == 0:
                continue
            delta = (cur_v - base_v) / base_v * 100.0

        grouped[str(row.get(param_key, ""))].append(delta)

    out: Dict[str, float] = {}
    for param_value, values in grouped.items():
        out[param_value] = _safe_mean(values)
    return out


def plot_param_delta_histogram(
    rows: List[Dict[str, object]],
    baseline_case: str,
    param_key: str,
    param_label: str,
    metric_key: str,
    metric_label: str,
    delta_mode: str,
    out_path: Path,
) -> None:
    values_by_param = _mean_delta_by_param(
        rows=rows,
        baseline_case=baseline_case,
        param_key=param_key,
        metric_key=metric_key,
        delta_mode=delta_mode,
    )
    if not values_by_param:
        return

    param_values = _sort_param_values(values_by_param.keys())
    ys = [values_by_param[p] for p in param_values]
    xs = list(range(len(param_values)))

    fig, ax = plt.subplots(figsize=(9.2, 5.4))
    ax.bar(xs, ys, width=0.66, color="#5B84B1")
    ax.axhline(0.0, color="#999999", linewidth=1, linestyle="--")
    ax.set_xticks(xs)
    ax.set_xticklabels(param_values, rotation=0)
    ax.set_xlabel(param_label)
    ax.set_ylabel(metric_label)
    ax.set_title(f"Parameter Impact Histogram on {metric_label} ({param_label}, baseline={baseline_case})")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(out_path, dpi=220)
    plt.close(fig)


def write_report(
    overhead_rows: List[Dict[str, object]],
    case_clients_rows: List[Dict[str, object]],
    case_overall_rows: List[Dict[str, object]],
    out_path: Path,
    baseline_case: str,
    target_security_bits: int,
    target_accuracy_min: float,
) -> None:
    lines: List[str] = []
    lines.append("# 参数优化实验分析报告")
    lines.append("")
    lines.append("## 可行性边界")

    all_security = [_to_int(r.get("mkhe_security_bits", 0), 0) for r in overhead_rows]
    all_acc = [_to_float(r.get("final_accuracy", math.nan), math.nan) for r in overhead_rows]
    min_security = min(all_security) if all_security else 0
    min_acc = _safe_min(all_acc)

    security_ok = min_security >= target_security_bits
    accuracy_ok = (not math.isnan(min_acc)) and min_acc >= target_accuracy_min

    lines.append(f"- 目标安全等级: >= {target_security_bits}-bit")
    lines.append(f"- 实验最小 security_bits: {min_security} ({'PASS' if security_ok else 'FAIL'})")
    lines.append(f"- 目标最小精度(accuracy): >= {target_accuracy_min:.4f}")
    lines.append(f"- 实验最小 final_accuracy: {min_acc:.6f} ({'PASS' if accuracy_ok else 'FAIL'})")
    lines.append("")

    lines.append("## 参数压缩/调度压缩/系统压缩对照")
    lines.append("- 参数压缩: logN, q_levels, scale_bits")
    lines.append("- 调度压缩: mkhe_average_domain (ciphertext/plaintext)")
    lines.append("- 系统压缩: mkhe_prune_inputs, mkhe_prune_partial_inputs")
    lines.append("")

    lines.append("## 各参数方案总体表现")
    lines.append("")
    for row in sorted(case_overall_rows, key=lambda r: (str(r["dataset"]), str(r["strategy"]), str(r["case_id"]))):
        lines.append(
            "- "
            + f"{row['case_id']} [dataset={row['dataset']}, strategy={row['strategy']}]: "
            + f"acc={_to_float(row['avg_final_accuracy']):.6f}, "
            + f"round_ms={_to_float(row['avg_round_total_ms']):.2f}, "
            + f"aggregate_ms={_to_float(row['avg_aggregate_ms']):.2f}, "
            + f"decrypt_ms={_to_float(row['avg_decrypt_ms']):.2f}, "
            + f"comm_bytes={_to_float(row['avg_comm_bytes_per_round']):.2f}, "
            + f"secure_mem={_to_float(row['avg_secure_memory_bytes']):.2f}"
        )
    lines.append("")

    lines.append(f"## 相对基线({baseline_case})分参与方对比")
    lines.append("")

    combos = sorted({(str(r["dataset"]), str(r["strategy"])) for r in case_clients_rows})
    for dataset, strategy in combos:
        combo_rows = [
            r
            for r in case_clients_rows
            if str(r["dataset"]) == dataset and str(r["strategy"]) == strategy
        ]
        base_by_clients = {
            int(r["clients"]): r
            for r in combo_rows
            if str(r["case_id"]) == baseline_case
        }
        if not base_by_clients:
            continue

        lines.append(f"### Dataset={dataset}, Strategy={strategy}")

        case_ids = sorted({str(r["case_id"]) for r in combo_rows})
        for clients in sorted(base_by_clients.keys()):
            base = base_by_clients[clients]
            lines.append(f"#### Participants={clients}")
            for case_id in case_ids:
                if case_id == baseline_case:
                    continue
                cur = next(
                    (
                        r
                        for r in combo_rows
                        if str(r["case_id"]) == case_id and int(r["clients"]) == clients
                    ),
                    None,
                )
                if cur is None:
                    continue

                def pct(metric: str) -> float:
                    b = _to_float(base.get(metric, math.nan), math.nan)
                    c = _to_float(cur.get(metric, math.nan), math.nan)
                    if math.isnan(b) or b == 0 or math.isnan(c):
                        return math.nan
                    return (c - b) / b * 100.0

                acc_gap = _to_float(cur.get("avg_final_accuracy", math.nan), math.nan) - _to_float(
                    base.get("avg_final_accuracy", math.nan),
                    math.nan,
                )

                lines.append(
                    "- "
                    + f"{case_id}: round_ms {pct('avg_round_total_ms'):+.2f}%, "
                    + f"aggregate_ms {pct('avg_aggregate_ms'):+.2f}%, "
                    + f"decrypt_ms {pct('avg_decrypt_ms'):+.2f}%, "
                    + f"comm_bytes {pct('avg_comm_bytes_per_round'):+.2f}%, "
                    + f"secure_mem {pct('avg_secure_memory_bytes'):+.2f}%, "
                    + f"accuracy_gap {acc_gap:+.6f}"
                )
            lines.append("")

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    base_dir = args.base_dir.resolve()
    out_dir = (args.out_dir or (base_dir / "analysis_param")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    merged_rows = merge_rows(base_dir)
    strategy_whitelist = set(_split_csv_arg(str(args.strategies)))
    if strategy_whitelist:
        merged_rows = [r for r in merged_rows if str(r.get("strategy", "")) in strategy_whitelist]

    success_rows = [
        row
        for row in merged_rows
        if str(row.get("exit_code", "")) == "0"
        and not math.isnan(_to_float(row.get("final_accuracy", math.nan), math.nan))
    ]

    overhead_rows = [extract_overhead_row(r) for r in success_rows]
    round_overhead_rows: List[Dict[str, object]] = []
    for row in success_rows:
        round_overhead_rows.extend(extract_round_overhead_rows(row))

    case_clients_rows = summarize_case_clients(overhead_rows)
    case_overall_rows = summarize_case_overall(case_clients_rows)

    merged_columns = [
        "case_id",
        "mkhe_log_n",
        "mkhe_param_profile",
        "mkhe_q_levels",
        "mkhe_scale_bits",
        "mkhe_security_bits",
        "mkhe_average_domain",
        "mkhe_prune_inputs",
        "mkhe_prune_partial_inputs",
        "clients",
        "dataset",
        "strategy",
        "exit_code",
        "final_round",
        "final_accuracy",
        "final_loss",
        "total_seconds",
        "log_path",
    ]
    write_csv(success_rows, out_dir / "merged_param_results.csv", merged_columns)

    overhead_dir = out_dir / "overhead"
    overhead_dir.mkdir(parents=True, exist_ok=True)

    overhead_columns = [
        "case_id",
        "mkhe_log_n",
        "mkhe_param_profile",
        "mkhe_q_levels",
        "mkhe_scale_bits",
        "mkhe_security_bits",
        "mkhe_average_domain",
        "mkhe_prune_inputs",
        "mkhe_prune_partial_inputs",
        "clients",
        "dataset",
        "strategy",
        "final_accuracy",
        "final_loss",
        "rounds_observed",
        "total_seconds",
        "avg_round_total_ms",
        "avg_client_train_ms",
        "avg_client_encrypt_ms",
        "avg_aggregate_ms",
        "avg_decrypt_ms",
        "avg_round_secure_ms",
        "avg_upload_bytes_per_round",
        "avg_download_bytes_per_round",
        "avg_comm_bytes_per_round",
        "avg_input_cipher_count",
        "avg_output_cipher_count",
        "avg_cipher_memory_bytes",
        "avg_key_memory_bytes",
        "avg_secure_memory_bytes",
        "log_path",
    ]
    write_csv(overhead_rows, overhead_dir / "overhead_records.csv", overhead_columns)

    round_columns = [
        "case_id",
        "mkhe_log_n",
        "mkhe_param_profile",
        "mkhe_q_levels",
        "mkhe_scale_bits",
        "mkhe_security_bits",
        "mkhe_average_domain",
        "mkhe_prune_inputs",
        "mkhe_prune_partial_inputs",
        "clients",
        "dataset",
        "strategy",
        "round",
        "final_accuracy",
        "final_loss",
        "client_encrypt_ms",
        "aggregate_ms",
        "decrypt_ms",
        "round_secure_ms",
        "upload_bytes",
        "download_bytes",
        "total_bytes",
        "cipher_memory_bytes",
        "key_memory_bytes",
        "secure_memory_bytes",
        "log_path",
    ]
    write_csv(round_overhead_rows, overhead_dir / "round_overhead_records.csv", round_columns)

    case_clients_columns = [
        "case_id",
        "clients",
        "dataset",
        "strategy",
        "mkhe_log_n",
        "mkhe_param_profile",
        "mkhe_q_levels",
        "mkhe_scale_bits",
        "mkhe_security_bits",
        "mkhe_average_domain",
        "mkhe_prune_inputs",
        "mkhe_prune_partial_inputs",
        "records",
        "avg_final_accuracy",
        "min_final_accuracy",
        "max_final_accuracy",
        "avg_final_loss",
        "avg_round_total_ms",
        "avg_client_encrypt_ms",
        "avg_aggregate_ms",
        "avg_decrypt_ms",
        "avg_comm_bytes_per_round",
        "avg_secure_memory_bytes",
    ]
    write_csv(case_clients_rows, out_dir / "case_clients_summary.csv", case_clients_columns)

    case_overall_columns = [
        "case_id",
        "dataset",
        "strategy",
        "mkhe_log_n",
        "mkhe_param_profile",
        "mkhe_q_levels",
        "mkhe_scale_bits",
        "mkhe_security_bits",
        "mkhe_average_domain",
        "mkhe_prune_inputs",
        "mkhe_prune_partial_inputs",
        "participants_points",
        "avg_final_accuracy",
        "min_final_accuracy",
        "max_final_accuracy",
        "avg_final_loss",
        "avg_round_total_ms",
        "avg_client_encrypt_ms",
        "avg_aggregate_ms",
        "avg_decrypt_ms",
        "avg_comm_bytes_per_round",
        "avg_secure_memory_bytes",
    ]
    write_csv(case_overall_rows, out_dir / "case_overall_summary.csv", case_overall_columns)

    combo_case_clients: Dict[Tuple[str, str], List[Dict[str, object]]] = defaultdict(list)
    for row in case_clients_rows:
        combo_case_clients[(str(row["dataset"]), str(row["strategy"]))].append(row)

    combo_case_overall: Dict[Tuple[str, str], List[Dict[str, object]]] = defaultdict(list)
    for row in case_overall_rows:
        combo_case_overall[(str(row["dataset"]), str(row["strategy"]))].append(row)

    combos = sorted(combo_case_clients.keys())
    single_combo = len(combos) == 1
    for dataset, strategy in combos:
        rows = combo_case_clients[(dataset, strategy)]
        suffix = "" if single_combo else f"_{_slug(dataset)}_{_slug(strategy)}"

        plot_lines_by_clients(
            rows,
            metric_key="avg_final_accuracy",
            title=f"Final Accuracy vs Participants ({dataset}, {strategy})",
            y_label="Average Final Accuracy",
            out_path=out_dir / f"plot_accuracy_vs_clients_by_case{suffix}.png",
        )
        plot_lines_by_clients(
            rows,
            metric_key="avg_round_total_ms",
            title=f"Round Total Time vs Participants ({dataset}, {strategy})",
            y_label="Average Round Total Time (ms)",
            out_path=out_dir / f"plot_round_time_vs_clients_by_case{suffix}.png",
        )
        plot_lines_by_clients(
            rows,
            metric_key="avg_comm_bytes_per_round",
            title=f"Communication Bytes vs Participants ({dataset}, {strategy})",
            y_label="Average Communication Bytes per Round",
            out_path=out_dir / f"plot_comm_vs_clients_by_case{suffix}.png",
        )
        plot_lines_by_clients(
            rows,
            metric_key="avg_secure_memory_bytes",
            title=f"Secure Memory vs Participants ({dataset}, {strategy})",
            y_label="Estimated Secure Memory Bytes",
            out_path=out_dir / f"plot_memory_vs_clients_by_case{suffix}.png",
        )

        plot_tradeoff(
            combo_case_overall[(dataset, strategy)],
            out_dir / f"plot_tradeoff_accuracy_latency{suffix}.png",
        )

    # Parameter-wise delta plots (more granular view of optimization gains).
    # Keep line and histogram views in separate directories for easy comparison.
    param_delta_line_dir = out_dir / "plot_param_delta_lines"
    param_delta_line_dir.mkdir(parents=True, exist_ok=True)
    param_delta_hist_dir = out_dir / "plot_param_delta_histograms"
    param_delta_hist_dir.mkdir(parents=True, exist_ok=True)

    param_specs: List[Tuple[str, str]] = [
        ("mkhe_log_n", "logN"),
        ("mkhe_param_profile", "param_profile"),
        ("mkhe_q_levels", "q_levels"),
        ("mkhe_scale_bits", "scale_bits"),
        ("mkhe_security_bits", "security_bits"),
        ("mkhe_average_domain", "average_domain"),
        ("mkhe_prune_inputs", "prune_inputs"),
        ("mkhe_prune_partial_inputs", "prune_partial_inputs"),
    ]

    metric_specs: List[Tuple[str, str, str]] = [
        ("avg_final_accuracy", "Accuracy Delta", "absolute"),
        ("avg_round_total_ms", "Round Time Delta (%)", "percent"),
        ("avg_aggregate_ms", "Aggregate Time Delta (%)", "percent"),
        ("avg_decrypt_ms", "Decrypt Time Delta (%)", "percent"),
        ("avg_comm_bytes_per_round", "Communication Delta (%)", "percent"),
        ("avg_secure_memory_bytes", "Secure Memory Delta (%)", "percent"),
    ]

    for param_key, param_label in param_specs:
        for metric_key, metric_label, delta_mode in metric_specs:
            line_out_path = param_delta_line_dir / (
                f"plot_param_delta_{_slug(param_label)}_{_slug(metric_key)}.png"
            )
            plot_param_delta_lines_by_clients(
                rows=case_clients_rows,
                baseline_case=args.baseline_case,
                param_key=param_key,
                param_label=param_label,
                metric_key=metric_key,
                metric_label=metric_label,
                delta_mode=delta_mode,
                out_path=line_out_path,
            )

            hist_out_path = param_delta_hist_dir / (
                f"plot_param_hist_{_slug(param_label)}_{_slug(metric_key)}.png"
            )
            plot_param_delta_histogram(
                rows=case_clients_rows,
                baseline_case=args.baseline_case,
                param_key=param_key,
                param_label=param_label,
                metric_key=metric_key,
                metric_label=metric_label,
                delta_mode=delta_mode,
                out_path=hist_out_path,
            )

    write_report(
        overhead_rows=overhead_rows,
        case_clients_rows=case_clients_rows,
        case_overall_rows=case_overall_rows,
        out_path=out_dir / "REPORT_param_optimization.md",
        baseline_case=args.baseline_case,
        target_security_bits=int(args.target_security_bits),
        target_accuracy_min=float(args.target_accuracy_min),
    )

    print(f"analysis_dir={out_dir}")
    print(f"records={len(success_rows)}")


if __name__ == "__main__":
    main()
