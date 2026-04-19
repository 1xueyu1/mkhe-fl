import argparse
import csv
import pathlib
from typing import Dict, List

import matplotlib.pyplot as plt


STRATEGIES = ["weighted_average", "gradient_accumulation", "momentum"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Plot experiment comparisons from CSV")
    parser.add_argument(
        "--input",
        type=pathlib.Path,
        default=pathlib.Path("outputs/experiment_log.csv"),
        help="CSV file with logged experiments",
    )
    parser.add_argument(
        "--out-dir",
        type=pathlib.Path,
        default=pathlib.Path("outputs/plots"),
        help="Directory to save plots",
    )
    return parser.parse_args()


def load_rows(csv_path: pathlib.Path) -> List[Dict[str, str]]:
    if not csv_path.exists():
        raise RuntimeError(f"Input CSV not found: {csv_path}")
    with csv_path.open() as f:
        reader = csv.DictReader(f)
        return list(reader)


def _to_float(value: object, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        if isinstance(value, (int, float)):
            return float(value)
        return float(str(value))
    except (TypeError, ValueError):
        return default


def _to_int(value: object, default: int = 0) -> int:
    try:
        if value is None or value == "":
            return default
        if isinstance(value, bool):
            return int(value)
        if isinstance(value, int):
            return value
        if isinstance(value, float):
            return int(value)
        return int(float(str(value)))
    except (TypeError, ValueError):
        return default


def group_last_round(rows: List[Dict[str, str]]) -> List[Dict[str, str]]:
    # keep the last (highest round) entry per unique config
    key_rows: Dict[tuple, Dict[str, str]] = {}
    for row in rows:
        key = (
            row.get("dataset", ""),
            row.get("mode", ""),
            row.get("strategy", ""),
            row.get("clients", ""),
            row.get("num_rounds", ""),
            row.get("local_epochs", ""),
            row.get("lr", ""),
        )
        prev = key_rows.get(key)
        if prev is None or _to_int(row.get("round", 0)) >= _to_int(prev.get("round", 0)):
            key_rows[key] = row
    return list(key_rows.values())


def _pick_best_by_dataset_mode_strategy(rows: List[Dict[str, str]]) -> Dict[tuple, Dict[str, str]]:
    best: Dict[tuple, Dict[str, str]] = {}
    for row in rows:
        key = (row.get("dataset", ""), row.get("mode", ""), row.get("strategy", ""))
        prev = best.get(key)
        if prev is None:
            best[key] = row
            continue

        curr_round = _to_int(row.get("round"))
        prev_round = _to_int(prev.get("round"))
        if curr_round > prev_round:
            best[key] = row
            continue

        if curr_round == prev_round and _to_float(row.get("accuracy")) >= _to_float(prev.get("accuracy")):
            best[key] = row

    return best


def plot_mkhe_strategy_metric(rows: List[Dict[str, str]], out_dir: pathlib.Path, metric: str, ylabel: str, file_name: str) -> None:
    best = _pick_best_by_dataset_mode_strategy(rows)
    datasets = sorted({row.get("dataset", "") for row in rows if row.get("dataset")})
    if not datasets:
        return

    width = 0.22
    x_positions = list(range(len(datasets)))
    fig, ax = plt.subplots()

    for idx, strategy in enumerate(STRATEGIES):
        values = []
        xs = []
        for dataset_idx, dataset in enumerate(datasets):
            row = best.get((dataset, "mkhe", strategy))
            xs.append(dataset_idx + (idx - 1) * width)
            values.append(_to_float(row.get(metric) if row else 0.0))

        ax.bar(xs, values, width=width, label=strategy)

    ax.set_xticks(x_positions)
    ax.set_xticklabels(datasets)
    ax.set_ylabel(ylabel)
    ax.set_title(f"MKHE comparison by strategy ({metric})")
    if metric == "accuracy":
        ax.set_ylim(0, 1.0)
    ax.legend()

    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / file_name
    fig.tight_layout()
    fig.savefig(out)
    plt.close(fig)


def plot_mode_accuracy(rows: List[Dict[str, str]], out_dir: pathlib.Path) -> None:
    datasets = sorted({row.get("dataset", "") for row in rows if row.get("dataset")})
    if not datasets:
        return

    best = _pick_best_by_dataset_mode_strategy(rows)
    mode_best: Dict[tuple, float] = {}
    for (dataset, mode, _strategy), row in best.items():
        key = (dataset, mode)
        mode_best[key] = max(mode_best.get(key, 0.0), _to_float(row.get("accuracy", 0.0)))

    width = 0.35
    x_positions = list(range(len(datasets)))
    plain = [mode_best.get((ds, "plaintext"), 0.0) for ds in datasets]
    mkhe = [mode_best.get((ds, "mkhe"), 0.0) for ds in datasets]

    fig, ax = plt.subplots()
    ax.bar([x - width / 2 for x in x_positions], plain, width=width, label="plaintext", color="#4e79a7")
    ax.bar([x + width / 2 for x in x_positions], mkhe, width=width, label="mkhe", color="#f28e2b")
    ax.set_xticks(x_positions)
    ax.set_xticklabels(datasets)
    ax.set_ylim(0, 1.0)
    ax.set_ylabel("accuracy")
    ax.set_title("Best accuracy: plaintext vs mkhe")
    ax.legend()

    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "plot_mode_dataset_acc.png"
    fig.tight_layout()
    fig.savefig(out)
    plt.close(fig)


def main() -> None:
    args = parse_args()
    rows = load_rows(args.input)
    last_rows = group_last_round(rows)

    plot_mode_accuracy(last_rows, args.out_dir)
    plot_mkhe_strategy_metric(
        last_rows,
        args.out_dir,
        metric="accuracy",
        ylabel="accuracy",
        file_name="plot_mkhe_strategy_accuracy.png",
    )
    plot_mkhe_strategy_metric(
        last_rows,
        args.out_dir,
        metric="encrypted_compute_ms",
        ylabel="encrypted_compute_ms",
        file_name="plot_mkhe_strategy_encrypted_compute_ms.png",
    )
    plot_mkhe_strategy_metric(
        last_rows,
        args.out_dir,
        metric="estimated_cipher_ref_bytes",
        ylabel="estimated_cipher_ref_bytes",
        file_name="plot_mkhe_strategy_comm_bytes.png",
    )

    print(f"plots saved to {args.out_dir}")


if __name__ == "__main__":
    main()
