#!/usr/bin/env python3
"""Run MKHE backend parameter/optimization sweep and generate comparison plots.

This script exercises backend endpoints directly:
  /system/init -> /encrypt -> /aggregate -> /decrypt -> /cipher/cleanup

It compares multiple parameter choices (LogN, Q-levels, scale bits) and
optimization switches (average_domain, prune_inputs) under the same synthetic
workload and outputs CSV + PNG artifacts.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Tuple
from urllib import error, request


@dataclass(frozen=True)
class CaseSpec:
    name: str
    log_n: int
    param_profile: str
    q_levels: int
    scale_bits: int
    security_bits: int
    average_domain: str
    prune_inputs: bool
    prune_partial_inputs: bool


CASE_LIBRARY: Dict[str, CaseSpec] = {
    "baseline_14": CaseSpec(
        name="baseline_14",
        log_n=14,
        param_profile="compat439",
        q_levels=0,
        scale_bits=52,
        security_bits=128,
        average_domain="ciphertext",
        prune_inputs=False,
        prune_partial_inputs=False,
    ),
    "compact_14_opt": CaseSpec(
        name="compact_14_opt",
        log_n=14,
        param_profile="compact",
        q_levels=5,
        scale_bits=50,
        security_bits=128,
        average_domain="plaintext",
        prune_inputs=True,
        prune_partial_inputs=True,
    ),
    "secure_15": CaseSpec(
        name="secure_15",
        log_n=15,
        param_profile="default880",
        q_levels=0,
        scale_bits=54,
        security_bits=128,
        average_domain="ciphertext",
        prune_inputs=False,
        prune_partial_inputs=False,
    ),
    "compact_15_opt": CaseSpec(
        name="compact_15_opt",
        log_n=15,
        param_profile="compact",
        q_levels=12,
        scale_bits=52,
        security_bits=128,
        average_domain="plaintext",
        prune_inputs=True,
        prune_partial_inputs=True,
    ),
}


def _api_call(base_url: str, endpoint: str, method: str = "POST", payload: Dict | None = None) -> Dict:
    url = base_url.rstrip("/") + endpoint
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = request.Request(url, data=data, headers=headers, method=method)
    try:
        with request.urlopen(req, timeout=120) as resp:
            raw = resp.read().decode("utf-8")
    except error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"HTTP {exc.code} {url}: {body}") from exc
    except error.URLError as exc:
        raise RuntimeError(f"request failed {url}: {exc}") from exc

    try:
        obj = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"invalid JSON from {url}: {raw[:200]}") from exc

    if obj.get("code") != 0:
        raise RuntimeError(f"backend error at {endpoint}: {obj.get('message')}")
    return obj.get("data") or {}


def _build_weights(client_index: int, weight_count: int) -> List[float]:
    # Deterministic synthetic model vector with moderate dynamic range.
    bias = (client_index + 1) * 0.0003
    return [((idx % 257) * 0.0007) + bias for idx in range(weight_count)]


def _mean_vectors(vectors: List[List[float]]) -> List[float]:
    if not vectors:
        return []
    size = len(vectors[0])
    out = [0.0] * size
    inv_n = 1.0 / float(len(vectors))
    for vec in vectors:
        for i, value in enumerate(vec):
            out[i] += value
    for i in range(size):
        out[i] *= inv_n
    return out


def _rmse_and_max_abs(a: List[float], b: List[float]) -> Tuple[float, float]:
    if len(a) != len(b):
        raise RuntimeError(f"vector length mismatch: {len(a)} != {len(b)}")
    if not a:
        return 0.0, 0.0
    sq = 0.0
    max_abs = 0.0
    for i in range(len(a)):
        d = a[i] - b[i]
        sq += d * d
        ad = abs(d)
        if ad > max_abs:
            max_abs = ad
    return math.sqrt(sq / float(len(a))), max_abs


def _status(base_url: str) -> Dict:
    return _api_call(base_url, "/system/status", method="GET")


def run_single_case(
    base_url: str,
    case: CaseSpec,
    participants: int,
    weight_count: int,
    round_id: int,
) -> Dict[str, float | int | str]:
    client_ids = [f"client_{i}" for i in range(participants)]

    init_resp = _api_call(
        base_url,
        "/system/init",
        payload={
            "logN": case.log_n,
            "client_ids": client_ids,
            "param_profile": case.param_profile,
            "q_levels": int(case.q_levels),
            "scale_bits": int(case.scale_bits),
            "security_bits": int(case.security_bits),
        },
    )

    vectors = [_build_weights(i, weight_count) for i in range(participants)]
    expected_avg = _mean_vectors(vectors)

    encrypt_cipher_ids: List[List[str]] = []
    t0 = time.perf_counter()
    for idx, cid in enumerate(client_ids):
        enc_resp = _api_call(
            base_url,
            "/encrypt",
            payload={
                "client_id": cid,
                "weights": vectors[idx],
                "round": round_id,
                "weight_count": weight_count,
                "layer_tag": "benchmark",
            },
        )
        encrypt_cipher_ids.append(list(enc_resp.get("cipher_ids", [])))
    encrypt_ms = (time.perf_counter() - t0) * 1000.0

    if not encrypt_cipher_ids or not encrypt_cipher_ids[0]:
        raise RuntimeError("encrypt returned empty cipher_ids")

    chunk_count = len(encrypt_cipher_ids[0])
    for ids in encrypt_cipher_ids:
        if len(ids) != chunk_count:
            raise RuntimeError("inconsistent chunk count across participants")

    groups: List[List[str]] = []
    for chunk_idx in range(chunk_count):
        groups.append([encrypt_cipher_ids[p][chunk_idx] for p in range(participants)])

    status_after_encrypt = _status(base_url)

    t1 = time.perf_counter()
    agg_resp = _api_call(
        base_url,
        "/aggregate",
        payload={
            "round": round_id,
            "cipher_groups": groups,
            "average": True,
            "client_count": participants,
            "average_domain": case.average_domain,
            "prune_inputs": bool(case.prune_inputs),
        },
    )
    aggregate_ms = (time.perf_counter() - t1) * 1000.0

    aggregated_ids = list(agg_resp.get("aggregated_cipher_ids", []))
    if not aggregated_ids:
        raise RuntimeError("aggregate returned empty aggregated_cipher_ids")

    status_after_aggregate = _status(base_url)

    divide_by = float(agg_resp.get("deferred_divide_by", 0.0) or 0.0)
    t2 = time.perf_counter()
    dec_resp = _api_call(
        base_url,
        "/decrypt",
        payload={
            "cipher_ids": aggregated_ids,
            "weight_count": weight_count,
            "divide_by": divide_by,
        },
    )
    decrypt_ms = (time.perf_counter() - t2) * 1000.0

    got_weights = [float(v) for v in dec_resp.get("weights", [])]
    rmse, max_abs_err = _rmse_and_max_abs(got_weights, expected_avg)

    # Cleanup all ciphertexts created during this run.
    _api_call(base_url, "/cipher/cleanup", payload={"round": 0})

    n = float(2 ** case.log_n)
    bytes_per_cipher = 2.0 * n * 8.0
    input_cipher_count = float(participants * chunk_count)
    output_cipher_count = float(len(aggregated_ids))
    upload_bytes = input_cipher_count * bytes_per_cipher
    download_bytes = output_cipher_count * bytes_per_cipher
    total_bytes = upload_bytes + download_bytes
    cipher_memory_bytes = (input_cipher_count + output_cipher_count) * bytes_per_cipher
    key_memory_bytes = (float(participants) + 4.0) * n * 16.0
    secure_memory_bytes = cipher_memory_bytes + key_memory_bytes

    return {
        "case": case.name,
        "participants": participants,
        "weight_count": weight_count,
        "logN": int(init_resp.get("logN", case.log_n)),
        "q_levels": int(init_resp.get("q_levels", case.q_levels)),
        "scale_bits": int(init_resp.get("scale_bits", case.scale_bits)),
        "security_bits": int(init_resp.get("security_bits", case.security_bits)),
        "param_profile": str(init_resp.get("param_profile", case.param_profile)),
        "slots": int(init_resp.get("slots", 0)),
        "max_level": int(init_resp.get("max_level", 0)),
        "average_domain": str(agg_resp.get("average_domain", case.average_domain)),
        "deferred_divide_by": divide_by,
        "prune_inputs": int(1 if case.prune_inputs else 0),
        "prune_partial_inputs": int(1 if case.prune_partial_inputs else 0),
        "encrypt_ms": encrypt_ms,
        "aggregate_ms": aggregate_ms,
        "decrypt_ms": decrypt_ms,
        "total_ms": encrypt_ms + aggregate_ms + decrypt_ms,
        "rmse": rmse,
        "max_abs_err": max_abs_err,
        "cipher_bytes_per_item": bytes_per_cipher,
        "input_cipher_count": input_cipher_count,
        "output_cipher_count": output_cipher_count,
        "upload_bytes": upload_bytes,
        "download_bytes": download_bytes,
        "total_bytes": total_bytes,
        "cipher_memory_bytes": cipher_memory_bytes,
        "key_memory_bytes": key_memory_bytes,
        "secure_memory_bytes": secure_memory_bytes,
        "cipher_count_after_encrypt": float(status_after_encrypt.get("cipher_count", 0)),
        "cipher_count_after_aggregate": float(status_after_aggregate.get("cipher_count", 0)),
    }


def write_csv(path: Path, rows: List[Dict]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as fp:
        writer = csv.DictWriter(fp, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def summarize_rows(rows: List[Dict]) -> List[Dict]:
    grouped: Dict[Tuple[str, int], List[Dict]] = {}
    for row in rows:
        key = (str(row["case"]), int(row["participants"]))
        grouped.setdefault(key, []).append(row)

    out: List[Dict] = []
    for (case_name, participants), items in sorted(grouped.items(), key=lambda x: (x[0][0], x[0][1])):
        ref = items[0]

        def avg(metric: str) -> float:
            return float(statistics.fmean(float(it[metric]) for it in items))

        out.append(
            {
                "case": case_name,
                "participants": participants,
                "runs": len(items),
                "logN": int(ref["logN"]),
                "q_levels": int(ref["q_levels"]),
                "scale_bits": int(ref["scale_bits"]),
                "security_bits": int(ref["security_bits"]),
                "param_profile": ref["param_profile"],
                "average_domain": ref["average_domain"],
                "prune_inputs": int(ref["prune_inputs"]),
                "encrypt_ms": avg("encrypt_ms"),
                "aggregate_ms": avg("aggregate_ms"),
                "decrypt_ms": avg("decrypt_ms"),
                "total_ms": avg("total_ms"),
                "rmse": avg("rmse"),
                "max_abs_err": avg("max_abs_err"),
                "upload_bytes": avg("upload_bytes"),
                "download_bytes": avg("download_bytes"),
                "total_bytes": avg("total_bytes"),
                "secure_memory_bytes": avg("secure_memory_bytes"),
                "cipher_count_after_encrypt": avg("cipher_count_after_encrypt"),
                "cipher_count_after_aggregate": avg("cipher_count_after_aggregate"),
            }
        )
    return out


def plot_summary(summary_rows: List[Dict], output_dir: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    def series(metric: str) -> Dict[str, Tuple[List[int], List[float]]]:
        grouped: Dict[str, List[Dict]] = {}
        for row in summary_rows:
            grouped.setdefault(str(row["case"]), []).append(row)
        out: Dict[str, Tuple[List[int], List[float]]] = {}
        for case_name, rows in grouped.items():
            rows = sorted(rows, key=lambda r: int(r["participants"]))
            xs = [int(r["participants"]) for r in rows]
            ys = [float(r[metric]) for r in rows]
            out[case_name] = (xs, ys)
        return out

    charts = [
        ("total_ms", "Total Latency per Round", "Latency (ms)", "latency_total_ms.png", False),
        ("aggregate_ms", "Aggregate Latency", "Latency (ms)", "latency_aggregate_ms.png", False),
        ("rmse", "Numerical Error (RMSE)", "RMSE", "accuracy_rmse.png", True),
        (
            "total_bytes",
            "Estimated Communication Bytes per Round",
            "Bytes",
            "communication_bytes.png",
            False,
        ),
        (
            "secure_memory_bytes",
            "Estimated Secure Memory Footprint",
            "Bytes",
            "memory_secure_bytes.png",
            False,
        ),
    ]

    for metric, title, ylabel, filename, log_y in charts:
        plt.figure(figsize=(10, 6))
        for case_name, (xs, ys) in series(metric).items():
            plt.plot(xs, ys, marker="o", linewidth=2, label=case_name)
        plt.title(title)
        plt.xlabel("Participants")
        plt.ylabel(ylabel)
        if log_y:
            plt.yscale("log")
        plt.grid(alpha=0.3)
        plt.legend()
        plt.tight_layout()
        plt.savefig(output_dir / filename, dpi=180)
        plt.close()


def write_report(summary_rows: List[Dict], output_path: Path, baseline_case: str) -> None:
    by_case_part: Dict[Tuple[str, int], Dict] = {}
    for row in summary_rows:
        by_case_part[(str(row["case"]), int(row["participants"]))] = row

    participants = sorted({int(r["participants"]) for r in summary_rows})
    cases = sorted({str(r["case"]) for r in summary_rows})

    lines: List[str] = []
    lines.append("# MKHE Backend Parameter Sweep Report")
    lines.append("")
    lines.append("## Scope")
    lines.append("- Compare parameter and optimization choices with fixed security target (>=128-bit).")
    lines.append("- Metrics: encrypt/aggregate/decrypt latency, RMSE, communication bytes, estimated secure memory.")
    lines.append("")

    lines.append("## Cases")
    for case_name in cases:
        sample = next(r for r in summary_rows if str(r["case"]) == case_name)
        lines.append(
            "- "
            + f"{case_name}: logN={sample['logN']}, q_levels={sample['q_levels']}, scale_bits={sample['scale_bits']}, "
            + f"profile={sample['param_profile']}, average_domain={sample['average_domain']}, prune_inputs={sample['prune_inputs']}"
        )
    lines.append("")

    lines.append("## Baseline Delta vs " + baseline_case)
    for part in participants:
        base = by_case_part.get((baseline_case, part))
        if base is None:
            continue
        lines.append(f"### Participants={part}")
        for case_name in cases:
            if case_name == baseline_case:
                continue
            cur = by_case_part.get((case_name, part))
            if cur is None:
                continue

            def pct(metric: str) -> float:
                b = float(base[metric])
                c = float(cur[metric])
                if b == 0:
                    return 0.0
                return (c - b) / b * 100.0

            lines.append(
                "- "
                + f"{case_name}: total_ms {pct('total_ms'):+.2f}%, aggregate_ms {pct('aggregate_ms'):+.2f}%, "
                + f"total_bytes {pct('total_bytes'):+.2f}%, secure_memory_bytes {pct('secure_memory_bytes'):+.2f}%, "
                + f"rmse={float(cur['rmse']):.3e}"
            )
        lines.append("")

    output_path.write_text("\n".join(lines), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run MKHE backend parameter sweep")
    parser.add_argument("--base-url", default="http://127.0.0.1:8082/api/v1", help="Backend API base URL")
    parser.add_argument("--cases", default="baseline_14,compact_14_opt,secure_15,compact_15_opt", help="Comma-separated case names")
    parser.add_argument("--participants", default="10,20,30,40", help="Comma-separated participant counts")
    parser.add_argument("--repeats", type=int, default=2, help="Repeats per case/participant")
    parser.add_argument("--weight-count", type=int, default=20000, help="Synthetic model weight count")
    parser.add_argument("--out-dir", default="backend/analysis_param_sweep", help="Output directory")
    parser.add_argument("--baseline-case", default="baseline_14", help="Baseline case name for delta report")
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    case_names = [c.strip() for c in str(args.cases).split(",") if c.strip()]
    participants = [int(x.strip()) for x in str(args.participants).split(",") if x.strip()]

    selected_cases: List[CaseSpec] = []
    for name in case_names:
        if name not in CASE_LIBRARY:
            raise SystemExit(f"Unknown case: {name}. Available: {sorted(CASE_LIBRARY.keys())}")
        selected_cases.append(CASE_LIBRARY[name])

    # Health check
    _api_call(args.base_url, "/health", method="GET")

    raw_rows: List[Dict] = []
    for case in selected_cases:
        for part in participants:
            for run_idx in range(args.repeats):
                row = run_single_case(
                    base_url=args.base_url,
                    case=case,
                    participants=part,
                    weight_count=int(args.weight_count),
                    round_id=run_idx + 1,
                )
                row["repeat"] = run_idx + 1
                raw_rows.append(row)
                print(
                    f"[done] case={case.name} participants={part} repeat={run_idx+1} "
                    f"total_ms={row['total_ms']:.2f} rmse={row['rmse']:.3e}"
                )

    summary_rows = summarize_rows(raw_rows)

    raw_csv = out_dir / "raw_runs.csv"
    summary_csv = out_dir / "summary_by_case_participants.csv"
    report_md = out_dir / "REPORT_param_sweep.md"

    write_csv(raw_csv, raw_rows)
    write_csv(summary_csv, summary_rows)
    plot_summary(summary_rows, out_dir)
    write_report(summary_rows, report_md, args.baseline_case)

    print("\nArtifacts:")
    print(f"- {raw_csv}")
    print(f"- {summary_csv}")
    print(f"- {report_md}")
    print(f"- {out_dir / 'latency_total_ms.png'}")
    print(f"- {out_dir / 'latency_aggregate_ms.png'}")
    print(f"- {out_dir / 'accuracy_rmse.png'}")
    print(f"- {out_dir / 'communication_bytes.png'}")
    print(f"- {out_dir / 'memory_secure_bytes.png'}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
