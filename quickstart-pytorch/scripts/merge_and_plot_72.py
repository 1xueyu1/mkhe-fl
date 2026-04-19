import argparse
import ast
import csv
import math
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import matplotlib.pyplot as plt


EXPECTED_DATASETS = ["cifar10", "mnist", "fashionmnist"]
EXPECTED_STRATEGIES = ["weighted_average", "gradient_accumulation", "momentum"]
EXPECTED_MODES = ["plaintext", "mkhe"]

ANSI_ESCAPE_RE = re.compile(r"\x1B\[[0-?]*[ -/]*[@-~]")
MKHE_METRIC_RE = re.compile(r"训练聚合指标:\s*(\{[^\n]*\})")
PLAIN_AGG_RE = re.compile(r"aggregate_train:\s*Received\s+\d+\s+results")
ARRAY_MB_RE = re.compile(r"ArrayRecord\s*\(([0-9.]+)\s*MB\)")
MKHE_SLOTS_RE = re.compile(r"MKHE 初始化完成:\s*slots=([0-9]+)")
MKHE_FINISH_RE = re.compile(r"MKHEFedAvg\s*执行完成，用时\s*([0-9.]+)s")
PLAIN_FINISH_RE = re.compile(r"Strategy execution finished in\s*([0-9.]+)s")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Merge 72-run results and generate comparison plots"
    )
    parser.add_argument(
        "--base-dir",
        type=Path,
        required=True,
        help="Base directory containing either shard_c*/run_status.csv or run_status.csv",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Output directory (default: <base-dir>/analysis_72)",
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


def read_status_csv(path: Path) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(
                {
                    "index": _to_int(row.get("index", "")),
                    "mode": str(row.get("mode", "")).strip(),
                    "clients": _to_int(row.get("clients", "")),
                    "dataset": str(row.get("dataset", "")).strip(),
                    "strategy": str(row.get("strategy", "")).strip(),
                    "exit_code": str(row.get("exit_code", "")).strip(),
                    "final_round": _to_int(row.get("final_round", "")),
                    "final_accuracy": _to_float(row.get("final_accuracy", "")),
                    "final_loss": _to_float(row.get("final_loss", "")),
                    "log_path": str(row.get("log_path", "")).strip(),
                }
            )
    return rows


def merge_rows(base_dir: Path) -> List[Dict[str, object]]:
    status_files = sorted(base_dir.glob("shard_c*/run_status.csv"))
    if not status_files:
        flat_status = base_dir / "run_status.csv"
        if flat_status.exists():
            status_files = [flat_status]
    if not status_files:
        raise RuntimeError(f"No run_status.csv found under: {base_dir}")

    merged: Dict[Tuple[str, int, str, str], Dict[str, object]] = {}
    for status_file in status_files:
        for row in read_status_csv(status_file):
            key = (
                str(row["mode"]),
                int(row["clients"]),
                str(row["dataset"]),
                str(row["strategy"]),
            )
            prev = merged.get(key)
            if prev is None or int(row["index"]) >= int(prev["index"]):
                merged[key] = row

    return sorted(
        merged.values(),
        key=lambda r: (
            int(r["clients"]),
            str(r["dataset"]),
            str(r["strategy"]),
            str(r["mode"]),
        ),
    )


def write_master_csv(rows: List[Dict[str, object]], out_csv: Path) -> None:
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "mode",
                "clients",
                "dataset",
                "strategy",
                "exit_code",
                "final_round",
                "final_accuracy",
                "final_loss",
                "log_path",
            ]
        )
        for r in rows:
            writer.writerow(
                [
                    r["mode"],
                    r["clients"],
                    r["dataset"],
                    r["strategy"],
                    r["exit_code"],
                    r["final_round"],
                    f"{float(r['final_accuracy']):.6f}",
                    f"{float(r['final_loss']):.6f}",
                    r["log_path"],
                ]
            )


def _avg(values: List[float]) -> float:
    if not values:
        return math.nan
    return sum(values) / len(values)


def build_index(rows: List[Dict[str, object]]) -> Dict[Tuple[str, int, str, str], Dict[str, object]]:
    return {
        (
            str(r["mode"]),
            int(r["clients"]),
            str(r["dataset"]),
            str(r["strategy"]),
        ): r
        for r in rows
    }


def _safe_mean(values: List[float]) -> float:
    clean = [v for v in values if not math.isnan(v)]
    if not clean:
        return math.nan
    return sum(clean) / len(clean)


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


def _count_plain_rounds(clean_log_text: str, fallback: int = 0) -> int:
    rounds = len(PLAIN_AGG_RE.findall(clean_log_text))
    if rounds > 0:
        return rounds
    return max(0, int(fallback))


def _estimate_plaintext_comm_bytes(array_bytes: float, clients: int) -> Tuple[float, float, float]:
    upload = float(array_bytes) * float(clients)
    download = float(array_bytes) * float(clients)
    return upload, download, upload + download


def _cipher_bytes_per_item_from_slots(slots: float) -> float:
    # Approximate ciphertext bytes with CKKS slots: bytes ~= 32 * slots.
    return float(slots) * 32.0


def extract_overhead_row(run_row: Dict[str, object]) -> Dict[str, object]:
    mode = str(run_row["mode"])
    clients = int(run_row["clients"])
    dataset = str(run_row["dataset"])
    strategy = str(run_row["strategy"])
    log_path = Path(str(run_row.get("log_path", "")))

    clean_log = _read_clean_log(log_path)
    array_match = ARRAY_MB_RE.search(clean_log)
    model_bytes = float(array_match.group(1)) * 1024.0 * 1024.0 if array_match else math.nan
    slots_match = MKHE_SLOTS_RE.search(clean_log)
    mkhe_slots = float(slots_match.group(1)) if slots_match else math.nan
    cipher_bytes_per_item = (
        _cipher_bytes_per_item_from_slots(mkhe_slots)
        if not math.isnan(mkhe_slots)
        else math.nan
    )

    total_seconds = math.nan
    rounds_observed = 0
    avg_client_train_ms = math.nan
    avg_client_encrypt_ms = math.nan
    avg_aggregate_ms = math.nan
    avg_decrypt_ms = math.nan
    avg_central_decrypt_ms = math.nan
    avg_partial_decrypt_ms = math.nan
    avg_final_decrypt_ms = math.nan
    avg_partial_decrypt_calls = math.nan
    avg_partial_decrypt_avg_ms = math.nan
    avg_decrypt_mode_distributed = math.nan
    avg_round_secure_ms = math.nan
    avg_upload_bytes = math.nan
    avg_download_bytes = math.nan
    avg_comm_bytes = math.nan
    avg_input_cipher_count = math.nan
    avg_output_cipher_count = math.nan
    avg_cipher_ref_bytes = math.nan
    avg_cipher_memory_bytes = math.nan
    avg_key_memory_bytes = math.nan
    avg_secure_memory_bytes = math.nan

    if mode == "mkhe":
        rounds = _parse_mkhe_round_metrics(clean_log)
        rounds_observed = len(rounds)
        total_match = MKHE_FINISH_RE.search(clean_log)
        if total_match:
            total_seconds = _to_float(total_match.group(1), math.nan)

        avg_client_train_ms = _safe_mean([r.get("client_train_ms", math.nan) for r in rounds])
        avg_client_encrypt_ms = _safe_mean([r.get("client_encrypt_ms", math.nan) for r in rounds])
        avg_aggregate_ms = _safe_mean([r.get("aggregate_ms", math.nan) for r in rounds])
        avg_decrypt_ms = _safe_mean([r.get("decrypt_ms", math.nan) for r in rounds])
        avg_central_decrypt_ms = _safe_mean([r.get("central_decrypt_ms", math.nan) for r in rounds])
        avg_partial_decrypt_ms = _safe_mean([r.get("partial_decrypt_ms", math.nan) for r in rounds])
        avg_final_decrypt_ms = _safe_mean([r.get("final_decrypt_ms", math.nan) for r in rounds])
        avg_partial_decrypt_calls = _safe_mean([r.get("partial_decrypt_calls", math.nan) for r in rounds])
        avg_partial_decrypt_avg_ms = _safe_mean([r.get("partial_decrypt_avg_ms", math.nan) for r in rounds])
        avg_decrypt_mode_distributed = _safe_mean([r.get("decrypt_mode_distributed", math.nan) for r in rounds])
        avg_round_secure_ms = _safe_mean([r.get("mkhe_round_ms", math.nan) for r in rounds])
        avg_input_cipher_count = _safe_mean([r.get("input_cipher_count", math.nan) for r in rounds])
        avg_output_cipher_count = _safe_mean([r.get("output_cipher_count", math.nan) for r in rounds])
        avg_cipher_ref_bytes = _safe_mean([r.get("estimated_cipher_ref_bytes", math.nan) for r in rounds])
        avg_upload_bytes = _safe_mean([r.get("upload_bytes", math.nan) for r in rounds])
        avg_download_bytes = _safe_mean([r.get("download_bytes", math.nan) for r in rounds])
        avg_comm_bytes = _safe_mean([r.get("total_bytes", math.nan) for r in rounds])
        avg_cipher_memory_bytes = _safe_mean([r.get("cipher_memory_bytes", math.nan) for r in rounds])
        avg_key_memory_bytes = _safe_mean([r.get("key_memory_bytes", math.nan) for r in rounds])
        avg_secure_memory_bytes = _safe_mean([r.get("secure_memory_bytes", math.nan) for r in rounds])

        if math.isnan(avg_upload_bytes) and not math.isnan(cipher_bytes_per_item) and not math.isnan(avg_input_cipher_count):
            client_upload_cipher_count = max(avg_input_cipher_count - avg_output_cipher_count, 0.0)
            avg_upload_bytes = client_upload_cipher_count * cipher_bytes_per_item
        if math.isnan(avg_download_bytes) and not math.isnan(cipher_bytes_per_item) and not math.isnan(avg_output_cipher_count):
            avg_download_bytes = avg_output_cipher_count * cipher_bytes_per_item
        if math.isnan(avg_comm_bytes) and not math.isnan(avg_upload_bytes) and not math.isnan(avg_download_bytes):
            avg_comm_bytes = avg_upload_bytes + avg_download_bytes

        if math.isnan(avg_cipher_memory_bytes):
            if not math.isnan(avg_cipher_ref_bytes):
                avg_cipher_memory_bytes = avg_cipher_ref_bytes
            elif not math.isnan(cipher_bytes_per_item) and not math.isnan(avg_input_cipher_count):
                avg_cipher_memory_bytes = (avg_input_cipher_count + avg_output_cipher_count) * cipher_bytes_per_item

        if math.isnan(avg_key_memory_bytes) and not math.isnan(mkhe_slots):
            avg_key_memory_bytes = (float(clients) + 4.0) * float(mkhe_slots) * 16.0
        if math.isnan(avg_secure_memory_bytes) and not math.isnan(avg_cipher_memory_bytes) and not math.isnan(avg_key_memory_bytes):
            avg_secure_memory_bytes = avg_cipher_memory_bytes + avg_key_memory_bytes
    else:
        rounds_observed = len(PLAIN_AGG_RE.findall(clean_log))
        total_match = PLAIN_FINISH_RE.search(clean_log)
        if total_match:
            total_seconds = _to_float(total_match.group(1), math.nan)

        avg_client_train_ms = math.nan
        avg_client_encrypt_ms = 0.0
        avg_aggregate_ms = 0.0
        avg_decrypt_ms = 0.0
        avg_central_decrypt_ms = 0.0
        avg_partial_decrypt_ms = 0.0
        avg_final_decrypt_ms = 0.0
        avg_partial_decrypt_calls = 0.0
        avg_partial_decrypt_avg_ms = 0.0
        avg_decrypt_mode_distributed = 0.0
        if not math.isnan(model_bytes):
            upload, download, total = _estimate_plaintext_comm_bytes(model_bytes, clients)
            avg_upload_bytes = upload
            avg_download_bytes = download
            avg_comm_bytes = total
        avg_cipher_memory_bytes = 0.0
        avg_key_memory_bytes = 0.0
        avg_secure_memory_bytes = 0.0

    avg_round_total_ms = math.nan
    if rounds_observed > 0 and not math.isnan(total_seconds):
        avg_round_total_ms = total_seconds * 1000.0 / float(rounds_observed)

    return {
        "mode": mode,
        "clients": clients,
        "dataset": dataset,
        "strategy": strategy,
        "rounds_observed": rounds_observed,
        "model_bytes": model_bytes,
        "total_seconds": total_seconds,
        "avg_round_total_ms": avg_round_total_ms,
        "avg_client_train_ms": avg_client_train_ms,
        "avg_client_encrypt_ms": avg_client_encrypt_ms,
        "avg_aggregate_ms": avg_aggregate_ms,
        "avg_decrypt_ms": avg_decrypt_ms,
        "avg_central_decrypt_ms": avg_central_decrypt_ms,
        "avg_partial_decrypt_ms": avg_partial_decrypt_ms,
        "avg_final_decrypt_ms": avg_final_decrypt_ms,
        "avg_partial_decrypt_calls": avg_partial_decrypt_calls,
        "avg_partial_decrypt_avg_ms": avg_partial_decrypt_avg_ms,
        "avg_decrypt_mode_distributed": avg_decrypt_mode_distributed,
        "avg_round_secure_ms": avg_round_secure_ms,
        "avg_upload_bytes_per_round": avg_upload_bytes,
        "avg_download_bytes_per_round": avg_download_bytes,
        "avg_comm_bytes_per_round": avg_comm_bytes,
        "avg_input_cipher_count": avg_input_cipher_count,
        "avg_output_cipher_count": avg_output_cipher_count,
        "avg_estimated_cipher_ref_bytes": avg_cipher_ref_bytes,
        "avg_cipher_memory_bytes": avg_cipher_memory_bytes,
        "avg_key_memory_bytes": avg_key_memory_bytes,
        "avg_secure_memory_bytes": avg_secure_memory_bytes,
        "log_path": str(log_path),
    }


def build_overhead_rows(rows: List[Dict[str, object]]) -> List[Dict[str, object]]:
    return [extract_overhead_row(r) for r in rows]


def extract_round_overhead_rows(run_row: Dict[str, object]) -> List[Dict[str, object]]:
    mode = str(run_row["mode"])
    clients = int(run_row["clients"])
    dataset = str(run_row["dataset"])
    strategy = str(run_row["strategy"])
    log_path = Path(str(run_row.get("log_path", "")))

    clean_log = _read_clean_log(log_path)
    array_match = ARRAY_MB_RE.search(clean_log)
    model_bytes = float(array_match.group(1)) * 1024.0 * 1024.0 if array_match else math.nan
    slots_match = MKHE_SLOTS_RE.search(clean_log)
    mkhe_slots = float(slots_match.group(1)) if slots_match else math.nan
    cipher_bytes_per_item = (
        _cipher_bytes_per_item_from_slots(mkhe_slots)
        if not math.isnan(mkhe_slots)
        else math.nan
    )

    rows: List[Dict[str, object]] = []
    if mode == "mkhe":
        round_metrics = _parse_mkhe_round_metrics(clean_log)
        for round_idx, metric in enumerate(round_metrics, start=1):
            input_cipher_count = _to_float(metric.get("input_cipher_count", math.nan), math.nan)
            output_cipher_count = _to_float(metric.get("output_cipher_count", math.nan), math.nan)

            upload_bytes = _to_float(metric.get("upload_bytes", math.nan), math.nan)
            download_bytes = _to_float(metric.get("download_bytes", math.nan), math.nan)
            total_bytes = _to_float(metric.get("total_bytes", math.nan), math.nan)

            if math.isnan(upload_bytes) and not math.isnan(cipher_bytes_per_item) and not math.isnan(input_cipher_count):
                upload_bytes = max(input_cipher_count - output_cipher_count, 0.0) * cipher_bytes_per_item
            if math.isnan(download_bytes) and not math.isnan(cipher_bytes_per_item) and not math.isnan(output_cipher_count):
                download_bytes = output_cipher_count * cipher_bytes_per_item
            if math.isnan(total_bytes) and not math.isnan(upload_bytes) and not math.isnan(download_bytes):
                total_bytes = upload_bytes + download_bytes

            cipher_memory_bytes = _to_float(metric.get("cipher_memory_bytes", math.nan), math.nan)
            key_memory_bytes = _to_float(metric.get("key_memory_bytes", math.nan), math.nan)
            secure_memory_bytes = _to_float(metric.get("secure_memory_bytes", math.nan), math.nan)

            if math.isnan(cipher_memory_bytes) and not math.isnan(cipher_bytes_per_item) and not math.isnan(input_cipher_count):
                cipher_memory_bytes = (input_cipher_count + output_cipher_count) * cipher_bytes_per_item
            if math.isnan(key_memory_bytes) and not math.isnan(mkhe_slots):
                key_memory_bytes = (float(clients) + 4.0) * float(mkhe_slots) * 16.0
            if math.isnan(secure_memory_bytes) and not math.isnan(cipher_memory_bytes) and not math.isnan(key_memory_bytes):
                secure_memory_bytes = cipher_memory_bytes + key_memory_bytes

            central_decrypt_ms = _to_float(metric.get("central_decrypt_ms", 0.0), 0.0)
            partial_decrypt_ms = _to_float(metric.get("partial_decrypt_ms", 0.0), 0.0)
            final_decrypt_ms = _to_float(metric.get("final_decrypt_ms", 0.0), 0.0)
            decrypt_ms = _to_float(metric.get("decrypt_ms", math.nan), math.nan)
            if math.isnan(decrypt_ms):
                decrypt_ms = central_decrypt_ms + partial_decrypt_ms + final_decrypt_ms

            rows.append(
                {
                    "mode": mode,
                    "clients": clients,
                    "dataset": dataset,
                    "strategy": strategy,
                    "round": round_idx,
                    "client_encrypt_ms": _to_float(metric.get("client_encrypt_ms", math.nan), math.nan),
                    "aggregate_ms": _to_float(metric.get("aggregate_ms", math.nan), math.nan),
                    "decrypt_ms": decrypt_ms,
                    "central_decrypt_ms": central_decrypt_ms,
                    "partial_decrypt_ms": partial_decrypt_ms,
                    "partial_decrypt_calls": _to_float(metric.get("partial_decrypt_calls", 0.0), 0.0),
                    "partial_decrypt_avg_ms": _to_float(metric.get("partial_decrypt_avg_ms", 0.0), 0.0),
                    "final_decrypt_ms": final_decrypt_ms,
                    "decrypt_mode_distributed": _to_float(metric.get("decrypt_mode_distributed", math.nan), math.nan),
                    "round_secure_ms": _to_float(metric.get("mkhe_round_ms", math.nan), math.nan),
                    "round_total_ms": _to_float(metric.get("mkhe_round_ms", math.nan), math.nan),
                    "upload_bytes": upload_bytes,
                    "download_bytes": download_bytes,
                    "total_bytes": total_bytes,
                    "input_cipher_count": input_cipher_count,
                    "output_cipher_count": output_cipher_count,
                    "cipher_memory_bytes": cipher_memory_bytes,
                    "key_memory_bytes": key_memory_bytes,
                    "secure_memory_bytes": secure_memory_bytes,
                    "log_path": str(log_path),
                }
            )
        return rows

    total_seconds = math.nan
    total_match = PLAIN_FINISH_RE.search(clean_log)
    if total_match:
        total_seconds = _to_float(total_match.group(1), math.nan)
    rounds_observed = _count_plain_rounds(clean_log, fallback=_to_int(run_row.get("final_round", 0), 0))
    if rounds_observed <= 0:
        return rows

    upload_bytes = math.nan
    download_bytes = math.nan
    total_bytes = math.nan
    if not math.isnan(model_bytes):
        upload_bytes, download_bytes, total_bytes = _estimate_plaintext_comm_bytes(model_bytes, clients)

    round_total_ms = math.nan
    if not math.isnan(total_seconds):
        round_total_ms = total_seconds * 1000.0 / float(rounds_observed)

    for round_idx in range(1, rounds_observed + 1):
        rows.append(
            {
                "mode": mode,
                "clients": clients,
                "dataset": dataset,
                "strategy": strategy,
                "round": round_idx,
                "client_encrypt_ms": 0.0,
                "aggregate_ms": 0.0,
                "decrypt_ms": 0.0,
                "central_decrypt_ms": 0.0,
                "partial_decrypt_ms": 0.0,
                "partial_decrypt_calls": 0.0,
                "partial_decrypt_avg_ms": 0.0,
                "final_decrypt_ms": 0.0,
                "decrypt_mode_distributed": 0.0,
                "round_secure_ms": 0.0,
                "round_total_ms": round_total_ms,
                "upload_bytes": upload_bytes,
                "download_bytes": download_bytes,
                "total_bytes": total_bytes,
                "input_cipher_count": math.nan,
                "output_cipher_count": math.nan,
                "cipher_memory_bytes": 0.0,
                "key_memory_bytes": 0.0,
                "secure_memory_bytes": 0.0,
                "log_path": str(log_path),
            }
        )

    return rows


def build_round_overhead_rows(rows: List[Dict[str, object]]) -> List[Dict[str, object]]:
    round_rows: List[Dict[str, object]] = []
    for row in rows:
        round_rows.extend(extract_round_overhead_rows(row))
    return round_rows


def write_round_overhead_csv(rows: List[Dict[str, object]], out_csv: Path) -> None:
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    columns = [
        "mode",
        "clients",
        "dataset",
        "strategy",
        "round",
        "client_encrypt_ms",
        "aggregate_ms",
        "decrypt_ms",
        "central_decrypt_ms",
        "partial_decrypt_ms",
        "partial_decrypt_calls",
        "partial_decrypt_avg_ms",
        "final_decrypt_ms",
        "decrypt_mode_distributed",
        "round_secure_ms",
        "round_total_ms",
        "upload_bytes",
        "download_bytes",
        "total_bytes",
        "input_cipher_count",
        "output_cipher_count",
        "cipher_memory_bytes",
        "key_memory_bytes",
        "secure_memory_bytes",
        "log_path",
    ]
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in columns})


def write_compute_participants_only(overhead_rows: List[Dict[str, object]], out_csv: Path) -> None:
    clients = sorted({int(r["clients"]) for r in overhead_rows})
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "clients",
                "mkhe_client_encrypt_ms",
                "mkhe_aggregate_ms",
                "mkhe_decrypt_ms",
                "mkhe_central_decrypt_ms",
                "mkhe_partial_decrypt_ms",
                "mkhe_final_decrypt_ms",
                "mkhe_round_secure_ms",
                "plaintext_round_total_ms",
                "mkhe_extra_vs_plain_ms",
                "mkhe_vs_plain_ratio",
            ]
        )
        for c in clients:
            mkhe_rows = _filter_overhead(overhead_rows, mode="mkhe", clients=c)
            plain_rows = _filter_overhead(overhead_rows, mode="plaintext", clients=c)

            mkhe_encrypt = _mean_metric(mkhe_rows, "avg_client_encrypt_ms")
            mkhe_aggregate = _mean_metric(mkhe_rows, "avg_aggregate_ms")
            mkhe_decrypt = _mean_metric(mkhe_rows, "avg_decrypt_ms")
            mkhe_central_decrypt = _mean_metric(mkhe_rows, "avg_central_decrypt_ms")
            mkhe_partial_decrypt = _mean_metric(mkhe_rows, "avg_partial_decrypt_ms")
            mkhe_final_decrypt = _mean_metric(mkhe_rows, "avg_final_decrypt_ms")
            mkhe_round_secure = _mean_metric(mkhe_rows, "avg_round_secure_ms")
            plain_round_total = _mean_metric(plain_rows, "avg_round_total_ms")

            extra_ms = math.nan
            ratio = math.nan
            if not math.isnan(mkhe_round_secure) and not math.isnan(plain_round_total):
                extra_ms = mkhe_round_secure - plain_round_total
                if plain_round_total > 0:
                    ratio = mkhe_round_secure / plain_round_total

            writer.writerow(
                [
                    c,
                    mkhe_encrypt,
                    mkhe_aggregate,
                    mkhe_decrypt,
                    mkhe_central_decrypt,
                    mkhe_partial_decrypt,
                    mkhe_final_decrypt,
                    mkhe_round_secure,
                    plain_round_total,
                    extra_ms,
                    ratio,
                ]
            )


def write_comm_roundwise_table(round_rows: List[Dict[str, object]], out_csv: Path) -> None:
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "dataset",
                "strategy",
                "clients",
                "mode",
                "round",
                "upload_bytes_per_round",
                "download_bytes_per_round",
                "comm_bytes_per_round",
                "input_cipher_count",
                "output_cipher_count",
                "cipher_memory_bytes",
                "key_memory_bytes",
                "secure_memory_bytes",
                "log_path",
            ]
        )
        for row in round_rows:
            writer.writerow(
                [
                    row.get("dataset", ""),
                    row.get("strategy", ""),
                    row.get("clients", ""),
                    row.get("mode", ""),
                    row.get("round", ""),
                    row.get("upload_bytes", ""),
                    row.get("download_bytes", ""),
                    row.get("total_bytes", ""),
                    row.get("input_cipher_count", ""),
                    row.get("output_cipher_count", ""),
                    row.get("cipher_memory_bytes", ""),
                    row.get("key_memory_bytes", ""),
                    row.get("secure_memory_bytes", ""),
                    row.get("log_path", ""),
                ]
            )


def write_overhead_csv(rows: List[Dict[str, object]], out_csv: Path) -> None:
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    columns = [
        "mode",
        "clients",
        "dataset",
        "strategy",
        "rounds_observed",
        "model_bytes",
        "total_seconds",
        "avg_round_total_ms",
        "avg_client_train_ms",
        "avg_client_encrypt_ms",
        "avg_aggregate_ms",
        "avg_decrypt_ms",
        "avg_central_decrypt_ms",
        "avg_partial_decrypt_ms",
        "avg_final_decrypt_ms",
        "avg_partial_decrypt_calls",
        "avg_partial_decrypt_avg_ms",
        "avg_decrypt_mode_distributed",
        "avg_round_secure_ms",
        "avg_upload_bytes_per_round",
        "avg_download_bytes_per_round",
        "avg_comm_bytes_per_round",
        "avg_input_cipher_count",
        "avg_output_cipher_count",
        "avg_estimated_cipher_ref_bytes",
        "avg_cipher_memory_bytes",
        "avg_key_memory_bytes",
        "avg_secure_memory_bytes",
        "log_path",
    ]
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in columns})


def plot_mode_comparison(indexed: Dict[Tuple[str, int, str, str], Dict[str, object]], out_path: Path) -> None:
    clients = sorted({k[1] for k in indexed.keys()})
    plain_vals: List[float] = []
    mkhe_vals: List[float] = []
    for c in clients:
        p_accs: List[float] = []
        m_accs: List[float] = []
        for ds in EXPECTED_DATASETS:
            for st in EXPECTED_STRATEGIES:
                p = indexed.get(("plaintext", c, ds, st))
                m = indexed.get(("mkhe", c, ds, st))
                if p is not None:
                    p_accs.append(float(p["final_accuracy"]))
                if m is not None:
                    m_accs.append(float(m["final_accuracy"]))
        plain_vals.append(_avg(p_accs))
        mkhe_vals.append(_avg(m_accs))

    fig, ax = plt.subplots(figsize=(8, 4.8))
    ax.plot(clients, plain_vals, marker="o", linewidth=2, label="plaintext")
    ax.plot(clients, mkhe_vals, marker="o", linewidth=2, label="mkhe")
    ax.set_ylim(0.0, 1.0)
    ax.set_xlabel("Participants")
    ax.set_ylabel("Average Final Accuracy")
    ax.set_title("Plaintext vs MKHE (avg over datasets+strategies)")
    ax.grid(alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_path, dpi=220)
    plt.close(fig)


def plot_dataset_comparison(indexed: Dict[Tuple[str, int, str, str], Dict[str, object]], out_path: Path) -> None:
    x = list(range(len(EXPECTED_DATASETS)))
    plain_vals: List[float] = []
    mkhe_vals: List[float] = []

    for ds in EXPECTED_DATASETS:
        p_accs: List[float] = []
        m_accs: List[float] = []
        for c in sorted({k[1] for k in indexed.keys()}):
            for st in EXPECTED_STRATEGIES:
                p = indexed.get(("plaintext", c, ds, st))
                m = indexed.get(("mkhe", c, ds, st))
                if p is not None:
                    p_accs.append(float(p["final_accuracy"]))
                if m is not None:
                    m_accs.append(float(m["final_accuracy"]))
        plain_vals.append(_avg(p_accs))
        mkhe_vals.append(_avg(m_accs))

    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    ax.plot(x, plain_vals, marker="o", linewidth=2, label="plaintext")
    ax.plot(x, mkhe_vals, marker="o", linewidth=2, label="mkhe")
    ax.set_xticks(x)
    ax.set_xticklabels(EXPECTED_DATASETS)
    ax.set_ylim(0.0, 1.0)
    ax.set_xlabel("Dataset")
    ax.set_ylabel("Average Final Accuracy")
    ax.set_title("Dataset Comparison (avg over clients+strategies)")
    ax.grid(alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_path, dpi=220)
    plt.close(fig)


def plot_clients_comparison(indexed: Dict[Tuple[str, int, str, str], Dict[str, object]], out_path: Path) -> None:
    clients = sorted({k[1] for k in indexed.keys()})
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8), sharey=True)

    for ax_idx, mode in enumerate(EXPECTED_MODES):
        ax = axes[ax_idx]
        for ds in EXPECTED_DATASETS:
            vals: List[float] = []
            for c in clients:
                ds_vals: List[float] = []
                for st in EXPECTED_STRATEGIES:
                    row = indexed.get((mode, c, ds, st))
                    if row is not None:
                        ds_vals.append(float(row["final_accuracy"]))
                vals.append(_avg(ds_vals))
            ax.plot(clients, vals, marker="o", linewidth=2, label=ds)

        ax.set_title(f"{mode}: Accuracy vs Participants")
        ax.set_xlabel("Participants")
        ax.set_ylim(0.0, 1.0)
        ax.grid(alpha=0.25)
        ax.legend()

    axes[0].set_ylabel("Average Final Accuracy (avg over strategies)")
    fig.tight_layout()
    fig.savefig(out_path, dpi=220)
    plt.close(fig)


def _strategy_index(
    indexed: Dict[Tuple[str, int, str, str], Dict[str, object]],
    strategy: str,
) -> Dict[Tuple[str, int, str, str], Dict[str, object]]:
    return {
        key: value
        for key, value in indexed.items()
        if key[3] == strategy
    }


def plot_mode_comparison_by_strategy(
    indexed: Dict[Tuple[str, int, str, str], Dict[str, object]],
    strategy: str,
    out_path: Path,
) -> None:
    clients = sorted({k[1] for k in indexed.keys()})
    plain_vals: List[float] = []
    mkhe_vals: List[float] = []
    for c in clients:
        p_accs: List[float] = []
        m_accs: List[float] = []
        for ds in EXPECTED_DATASETS:
            p = indexed.get(("plaintext", c, ds, strategy))
            m = indexed.get(("mkhe", c, ds, strategy))
            if p is not None:
                p_accs.append(float(p["final_accuracy"]))
            if m is not None:
                m_accs.append(float(m["final_accuracy"]))
        plain_vals.append(_avg(p_accs))
        mkhe_vals.append(_avg(m_accs))

    fig, ax = plt.subplots(figsize=(8, 4.8))
    ax.plot(clients, plain_vals, marker="o", linewidth=2, label="plaintext")
    ax.plot(clients, mkhe_vals, marker="o", linewidth=2, label="mkhe")
    ax.set_ylim(0.0, 1.0)
    ax.set_xlabel("Participants")
    ax.set_ylabel("Average Final Accuracy")
    ax.set_title(f"Plaintext vs MKHE ({strategy}, avg over datasets)")
    ax.grid(alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_path, dpi=220)
    plt.close(fig)


def plot_dataset_comparison_by_strategy(
    indexed: Dict[Tuple[str, int, str, str], Dict[str, object]],
    strategy: str,
    out_path: Path,
) -> None:
    clients = sorted({k[1] for k in indexed.keys()})
    x = list(range(len(EXPECTED_DATASETS)))

    plain_vals: List[float] = []
    mkhe_vals: List[float] = []
    for ds in EXPECTED_DATASETS:
        p_accs: List[float] = []
        m_accs: List[float] = []
        for c in clients:
            p = indexed.get(("plaintext", c, ds, strategy))
            m = indexed.get(("mkhe", c, ds, strategy))
            if p is not None:
                p_accs.append(float(p["final_accuracy"]))
            if m is not None:
                m_accs.append(float(m["final_accuracy"]))
        plain_vals.append(_avg(p_accs))
        mkhe_vals.append(_avg(m_accs))

    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    ax.plot(x, plain_vals, marker="o", linewidth=2, label="plaintext")
    ax.plot(x, mkhe_vals, marker="o", linewidth=2, label="mkhe")
    ax.set_xticks(x)
    ax.set_xticklabels(EXPECTED_DATASETS)
    ax.set_ylim(0.0, 1.0)
    ax.set_xlabel("Dataset")
    ax.set_ylabel("Average Final Accuracy")
    ax.set_title(f"Dataset Comparison ({strategy}, avg over participants)")
    ax.grid(alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_path, dpi=220)
    plt.close(fig)


def plot_clients_comparison_by_strategy(
    indexed: Dict[Tuple[str, int, str, str], Dict[str, object]],
    strategy: str,
    out_path: Path,
) -> None:
    clients = sorted({k[1] for k in indexed.keys()})
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8), sharey=True)

    for ax_idx, mode in enumerate(EXPECTED_MODES):
        ax = axes[ax_idx]
        for ds in EXPECTED_DATASETS:
            vals: List[float] = []
            for c in clients:
                row = indexed.get((mode, c, ds, strategy))
                vals.append(float(row["final_accuracy"]) if row is not None else math.nan)
            ax.plot(clients, vals, marker="o", linewidth=2, label=ds)

        ax.set_title(f"{mode}: Accuracy vs Participants ({strategy})")
        ax.set_xlabel("Participants")
        ax.set_ylim(0.0, 1.0)
        ax.grid(alpha=0.25)
        ax.legend()

    axes[0].set_ylabel("Final Accuracy")
    fig.tight_layout()
    fig.savefig(out_path, dpi=220)
    plt.close(fig)


def write_strategy_tables(
    indexed: Dict[Tuple[str, int, str, str], Dict[str, object]],
    strategy: str,
    out_dir: Path,
) -> None:
    clients = sorted({k[1] for k in indexed.keys()})

    with (out_dir / "records.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["mode", "clients", "dataset", "strategy", "final_accuracy", "final_loss", "log_path"])
        for mode in EXPECTED_MODES:
            for c in clients:
                for ds in EXPECTED_DATASETS:
                    row = indexed.get((mode, c, ds, strategy))
                    if row is None:
                        continue
                    w.writerow(
                        [
                            mode,
                            c,
                            ds,
                            strategy,
                            f"{float(row['final_accuracy']):.6f}",
                            f"{float(row['final_loss']):.6f}",
                            str(row.get("log_path", "")),
                        ]
                    )

    with (out_dir / "dataset_comparison.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["dataset", "plaintext_avg_acc", "mkhe_avg_acc", "gap_abs"])
        for ds in EXPECTED_DATASETS:
            p_vals: List[float] = []
            m_vals: List[float] = []
            for c in clients:
                p = indexed.get(("plaintext", c, ds, strategy))
                m = indexed.get(("mkhe", c, ds, strategy))
                if p is not None:
                    p_vals.append(float(p["final_accuracy"]))
                if m is not None:
                    m_vals.append(float(m["final_accuracy"]))
            p_avg = _avg(p_vals)
            m_avg = _avg(m_vals)
            w.writerow([ds, f"{p_avg:.6f}", f"{m_avg:.6f}", f"{abs(p_avg - m_avg):.6f}"])

    with (out_dir / "clients_comparison.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["clients", "plaintext_avg_acc", "mkhe_avg_acc", "gap_abs"])
        for c in clients:
            p_vals: List[float] = []
            m_vals: List[float] = []
            for ds in EXPECTED_DATASETS:
                p = indexed.get(("plaintext", c, ds, strategy))
                m = indexed.get(("mkhe", c, ds, strategy))
                if p is not None:
                    p_vals.append(float(p["final_accuracy"]))
                if m is not None:
                    m_vals.append(float(m["final_accuracy"]))
            p_avg = _avg(p_vals)
            m_avg = _avg(m_vals)
            w.writerow([c, f"{p_avg:.6f}", f"{m_avg:.6f}", f"{abs(p_avg - m_avg):.6f}"])


def plot_all_by_strategy(
    indexed: Dict[Tuple[str, int, str, str], Dict[str, object]],
    out_dir: Path,
) -> None:
    for strategy in EXPECTED_STRATEGIES:
        strategy_index = _strategy_index(indexed, strategy)
        if not strategy_index:
            continue
        strategy_dir = out_dir / strategy
        strategy_dir.mkdir(parents=True, exist_ok=True)

        plot_mode_comparison_by_strategy(
            strategy_index,
            strategy,
            strategy_dir / "plot_plain_vs_mkhe.png",
        )
        plot_dataset_comparison_by_strategy(
            strategy_index,
            strategy,
            strategy_dir / "plot_dataset_comparison.png",
        )
        plot_clients_comparison_by_strategy(
            strategy_index,
            strategy,
            strategy_dir / "plot_clients_comparison.png",
        )
        write_strategy_tables(strategy_index, strategy, strategy_dir)


def _filter_overhead(
    rows: List[Dict[str, object]],
    *,
    mode: Optional[str] = None,
    dataset: Optional[str] = None,
    strategy: Optional[str] = None,
    clients: Optional[int] = None,
) -> List[Dict[str, object]]:
    filtered: List[Dict[str, object]] = []
    for r in rows:
        if mode is not None and str(r.get("mode")) != mode:
            continue
        if dataset is not None and str(r.get("dataset")) != dataset:
            continue
        if strategy is not None and str(r.get("strategy")) != strategy:
            continue
        if clients is not None and int(r.get("clients", 0)) != clients:
            continue
        filtered.append(r)
    return filtered


def _mean_metric(rows: List[Dict[str, object]], key: str) -> float:
    vals = [_to_float(r.get(key, math.nan), math.nan) for r in rows]
    return _safe_mean(vals)


def plot_compute_linearity(overhead_rows: List[Dict[str, object]], out_path: Path) -> None:
    clients = sorted({int(r["clients"]) for r in overhead_rows})
    fig, axes = plt.subplots(1, len(EXPECTED_STRATEGIES), figsize=(5.3 * len(EXPECTED_STRATEGIES), 4.8), sharey=True)
    axes_list = [axes] if len(EXPECTED_STRATEGIES) == 1 else list(axes)

    for ax, strategy in zip(axes_list, EXPECTED_STRATEGIES):
        mkhe_encrypt: List[float] = []
        mkhe_aggregate: List[float] = []
        mkhe_decrypt: List[float] = []
        plain_round: List[float] = []

        for c in clients:
            mkhe_rows = _filter_overhead(overhead_rows, mode="mkhe", strategy=strategy, clients=c)
            plain_rows = _filter_overhead(overhead_rows, mode="plaintext", strategy=strategy, clients=c)
            mkhe_encrypt.append(_mean_metric(mkhe_rows, "avg_client_encrypt_ms"))
            mkhe_aggregate.append(_mean_metric(mkhe_rows, "avg_aggregate_ms"))
            mkhe_decrypt.append(_mean_metric(mkhe_rows, "avg_decrypt_ms"))
            plain_round.append(_mean_metric(plain_rows, "avg_round_total_ms"))

        ax.plot(clients, mkhe_encrypt, marker="o", linewidth=2, label="MKHE client encrypt")
        ax.plot(clients, mkhe_aggregate, marker="o", linewidth=2, label="MKHE cipher aggregate")
        ax.plot(clients, mkhe_decrypt, marker="o", linewidth=2, label="MKHE multi-party decrypt")
        ax.plot(clients, plain_round, marker="x", linewidth=2, linestyle="--", label="Plaintext round total")
        ax.set_title(f"{strategy}")
        ax.set_xlabel("Participants")
        ax.grid(alpha=0.25)

    axes_list[0].set_ylabel("Average Time per Round (ms)")
    handles, labels = axes_list[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=2)
    fig.suptitle("Compute Overhead Linearity by Participants")
    fig.tight_layout(rect=[0, 0, 1, 0.92])
    fig.savefig(out_path, dpi=220)
    plt.close(fig)


def plot_comm_vs_clients_by_strategy(overhead_rows: List[Dict[str, object]], out_path: Path) -> None:
    clients = sorted({int(r["clients"]) for r in overhead_rows})
    fig, axes = plt.subplots(1, len(EXPECTED_STRATEGIES), figsize=(5.3 * len(EXPECTED_STRATEGIES), 4.8), sharey=True)
    axes_list = [axes] if len(EXPECTED_STRATEGIES) == 1 else list(axes)

    for ax, strategy in zip(axes_list, EXPECTED_STRATEGIES):
        plain_vals: List[float] = []
        mkhe_vals: List[float] = []
        for c in clients:
            plain_rows = _filter_overhead(overhead_rows, mode="plaintext", strategy=strategy, clients=c)
            mkhe_rows = _filter_overhead(overhead_rows, mode="mkhe", strategy=strategy, clients=c)
            plain_vals.append(_mean_metric(plain_rows, "avg_comm_bytes_per_round"))
            mkhe_vals.append(_mean_metric(mkhe_rows, "avg_comm_bytes_per_round"))

        ax.plot(clients, plain_vals, marker="o", linewidth=2, label="Plaintext")
        ax.plot(clients, mkhe_vals, marker="o", linewidth=2, label="MKHE")
        ax.set_title(f"{strategy}")
        ax.set_xlabel("Participants")
        ax.grid(alpha=0.25)

    axes_list[0].set_ylabel("Average Communication Bytes per Round")
    handles, labels = axes_list[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=2)
    fig.suptitle("Communication Overhead vs Participants")
    fig.tight_layout(rect=[0, 0, 1, 0.92])
    fig.savefig(out_path, dpi=220)
    plt.close(fig)


def plot_comm_dataset_strategy(overhead_rows: List[Dict[str, object]], out_dir: Path) -> None:
    x = list(range(len(EXPECTED_STRATEGIES)))
    for dataset in EXPECTED_DATASETS:
        plain_vals: List[float] = []
        mkhe_vals: List[float] = []
        for strategy in EXPECTED_STRATEGIES:
            plain_rows = _filter_overhead(overhead_rows, mode="plaintext", dataset=dataset, strategy=strategy)
            mkhe_rows = _filter_overhead(overhead_rows, mode="mkhe", dataset=dataset, strategy=strategy)
            plain_vals.append(_mean_metric(plain_rows, "avg_comm_bytes_per_round"))
            mkhe_vals.append(_mean_metric(mkhe_rows, "avg_comm_bytes_per_round"))

        fig, ax = plt.subplots(figsize=(8.6, 4.8))
        ax.plot(x, plain_vals, marker="o", linewidth=2, label="Plaintext")
        ax.plot(x, mkhe_vals, marker="o", linewidth=2, label="MKHE")
        ax.set_xticks(x)
        ax.set_xticklabels(EXPECTED_STRATEGIES, rotation=10)
        ax.set_xlabel("Aggregation Strategy")
        ax.set_ylabel("Average Communication Bytes per Round")
        ax.set_title(f"Communication Overhead by Strategy ({dataset})")
        ax.grid(alpha=0.25)
        ax.legend()
        fig.tight_layout()
        fig.savefig(out_dir / f"plot_comm_strategy_{dataset}.png", dpi=220)
        plt.close(fig)


def write_overhead_tables(overhead_rows: List[Dict[str, object]], out_dir: Path) -> None:
    clients = sorted({int(r["clients"]) for r in overhead_rows})

    with (out_dir / "compute_linearity.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "strategy",
                "clients",
                "mkhe_client_encrypt_ms",
                "mkhe_aggregate_ms",
                "mkhe_decrypt_ms",
                "mkhe_central_decrypt_ms",
                "mkhe_partial_decrypt_ms",
                "mkhe_final_decrypt_ms",
                "plaintext_round_total_ms",
            ]
        )
        for strategy in EXPECTED_STRATEGIES:
            for c in clients:
                mkhe_rows = _filter_overhead(overhead_rows, mode="mkhe", strategy=strategy, clients=c)
                plain_rows = _filter_overhead(overhead_rows, mode="plaintext", strategy=strategy, clients=c)
                writer.writerow(
                    [
                        strategy,
                        c,
                        _mean_metric(mkhe_rows, "avg_client_encrypt_ms"),
                        _mean_metric(mkhe_rows, "avg_aggregate_ms"),
                        _mean_metric(mkhe_rows, "avg_decrypt_ms"),
                        _mean_metric(mkhe_rows, "avg_central_decrypt_ms"),
                        _mean_metric(mkhe_rows, "avg_partial_decrypt_ms"),
                        _mean_metric(mkhe_rows, "avg_final_decrypt_ms"),
                        _mean_metric(plain_rows, "avg_round_total_ms"),
                    ]
                )

    write_compute_participants_only(overhead_rows, out_dir / "compute_by_clients_only.csv")

    with (out_dir / "comm_memory_by_strategy_dataset_clients.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "dataset",
                "strategy",
                "clients",
                "mode",
                "upload_bytes_per_round",
                "download_bytes_per_round",
                "comm_bytes_per_round",
                "cipher_memory_bytes",
                "key_memory_bytes",
                "secure_memory_bytes",
            ]
        )
        for dataset in EXPECTED_DATASETS:
            for strategy in EXPECTED_STRATEGIES:
                for c in clients:
                    for mode in EXPECTED_MODES:
                        rows = _filter_overhead(
                            overhead_rows,
                            mode=mode,
                            dataset=dataset,
                            strategy=strategy,
                            clients=c,
                        )
                        writer.writerow(
                            [
                                dataset,
                                strategy,
                                c,
                                mode,
                                _mean_metric(rows, "avg_upload_bytes_per_round"),
                                _mean_metric(rows, "avg_download_bytes_per_round"),
                                _mean_metric(rows, "avg_comm_bytes_per_round"),
                                _mean_metric(rows, "avg_cipher_memory_bytes"),
                                _mean_metric(rows, "avg_key_memory_bytes"),
                                _mean_metric(rows, "avg_secure_memory_bytes"),
                            ]
                        )


def write_overview(rows: List[Dict[str, object]], out_path: Path) -> None:
    success = [r for r in rows if str(r["exit_code"]) == "0" and not math.isnan(float(r["final_accuracy"]))]
    indexed = build_index(success)
    clients = sorted({k[1] for k in indexed.keys()})

    expected_total = len(EXPECTED_MODES) * len(clients) * len(EXPECTED_DATASETS) * len(EXPECTED_STRATEGIES)
    missing: List[Tuple[str, int, str, str]] = []
    for mode in EXPECTED_MODES:
        for c in clients:
            for ds in EXPECTED_DATASETS:
                for st in EXPECTED_STRATEGIES:
                    if (mode, c, ds, st) not in indexed:
                        missing.append((mode, c, ds, st))

    lines: List[str] = []
    lines.append("# 72组实验总览")
    lines.append("")
    lines.append(f"- 有效记录数: {len(success)}")
    lines.append(f"- 期望记录数: {expected_total}")
    lines.append(f"- 缺失记录数: {len(missing)}")
    lines.append(f"- 参与方规模: {', '.join(str(c) for c in clients)}")
    lines.append("")
    if missing:
        lines.append("## 缺失组合")
        lines.append("")
        for mode, c, ds, st in missing:
            lines.append(f"- {mode} | clients={c} | {ds} | {st}")
        lines.append("")

    lines.append("## 产出文件")
    lines.append("")
    lines.append("- merged_72_results.csv")
    lines.append("- plot_plain_vs_mkhe.png")
    lines.append("- plot_dataset_comparison.png")
    lines.append("- plot_clients_comparison.png")
    lines.append("- by_strategy/<strategy>/plot_plain_vs_mkhe.png")
    lines.append("- by_strategy/<strategy>/plot_dataset_comparison.png")
    lines.append("- by_strategy/<strategy>/plot_clients_comparison.png")
    lines.append("- by_strategy/<strategy>/records.csv")
    lines.append("- by_strategy/<strategy>/dataset_comparison.csv")
    lines.append("- by_strategy/<strategy>/clients_comparison.csv")
    lines.append("- overhead/overhead_records.csv")
    lines.append("- overhead/round_overhead_records.csv")
    lines.append("- overhead/compute_linearity.csv")
    lines.append("- overhead/compute_by_clients_only.csv")
    lines.append("- overhead/comm_roundwise_by_strategy_dataset_clients.csv")
    lines.append("- overhead/comm_memory_by_strategy_dataset_clients.csv")
    lines.append("- overhead/plot_compute_linearity.png")
    lines.append("- overhead/plot_comm_vs_clients_by_strategy.png")
    lines.append("- overhead/plot_comm_strategy_<dataset>.png")
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    base_dir = args.base_dir.resolve()
    out_dir = (args.out_dir or (base_dir / "analysis_72")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    merged_rows = merge_rows(base_dir)
    success_rows = [
        r
        for r in merged_rows
        if str(r["exit_code"]) == "0" and not math.isnan(float(r["final_accuracy"]))
    ]
    indexed = build_index(success_rows)

    write_master_csv(success_rows, out_dir / "merged_72_results.csv")
    plot_mode_comparison(indexed, out_dir / "plot_plain_vs_mkhe.png")
    plot_dataset_comparison(indexed, out_dir / "plot_dataset_comparison.png")
    plot_clients_comparison(indexed, out_dir / "plot_clients_comparison.png")
    plot_all_by_strategy(indexed, out_dir / "by_strategy")

    overhead_dir = out_dir / "overhead"
    overhead_dir.mkdir(parents=True, exist_ok=True)
    overhead_rows = build_overhead_rows(success_rows)
    round_overhead_rows = build_round_overhead_rows(success_rows)
    write_overhead_csv(overhead_rows, overhead_dir / "overhead_records.csv")
    write_round_overhead_csv(round_overhead_rows, overhead_dir / "round_overhead_records.csv")
    write_comm_roundwise_table(round_overhead_rows, overhead_dir / "comm_roundwise_by_strategy_dataset_clients.csv")
    write_overhead_tables(overhead_rows, overhead_dir)
    plot_compute_linearity(overhead_rows, overhead_dir / "plot_compute_linearity.png")
    plot_comm_vs_clients_by_strategy(overhead_rows, overhead_dir / "plot_comm_vs_clients_by_strategy.png")
    plot_comm_dataset_strategy(overhead_rows, overhead_dir)

    write_overview(success_rows, out_dir / "README_72_summary.md")

    print(f"analysis_dir={out_dir}")
    print(f"merged_rows={len(success_rows)}")


if __name__ == "__main__":
    main()
