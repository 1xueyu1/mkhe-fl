import argparse
import csv
import pathlib
import re
from typing import Dict, List, Tuple

import matplotlib.pyplot as plt


ROUND_EVAL_PATTERN = re.compile(
    r"\[ROUND\s+(\d+)\].*?\{'accuracy':\s*([0-9.eE+-]+),\s*'loss':\s*([0-9.eE+-]+)\}"
)
LOG_FILE_PATTERN = re.compile(r"(?P<index>\d+)_+(?P<rest>[a-zA-Z0-9_\-]+)\.log$")
STRATEGIES = ["weighted_average", "gradient_accumulation", "momentum"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract final metrics and convergence plots from nine-run Flower logs"
    )
    parser.add_argument(
        "--run-dir",
        type=pathlib.Path,
        default=None,
        help="Run directory like outputs/result/<timestamp>_nine_runs (defaults to latest)",
    )
    parser.add_argument(
        "--out-dir",
        type=pathlib.Path,
        default=None,
        help="Output directory for analysis artifacts (defaults to <run-dir>/analysis)",
    )
    return parser.parse_args()


def pick_latest_run_dir(base_dir: pathlib.Path) -> pathlib.Path:
    candidates = sorted(base_dir.glob("*_nine_runs"))
    if not candidates:
        raise RuntimeError(f"No *_nine_runs directory found under {base_dir}")
    return candidates[-1]


def parse_log_filename(log_path: pathlib.Path) -> Tuple[int, str, str]:
    match = LOG_FILE_PATTERN.match(log_path.name)
    if not match:
        raise RuntimeError(f"Unexpected log file name format: {log_path.name}")
    index = int(match.group("index"))
    rest = match.group("rest")

    for strategy in sorted(STRATEGIES, key=len, reverse=True):
        suffix = f"_{strategy}"
        if rest.endswith(suffix):
            dataset = rest[: -len(suffix)]
            if not dataset:
                break
            return index, dataset, strategy

    raise RuntimeError(f"Cannot split dataset/strategy from log name: {log_path.name}")


def parse_round_metrics(log_path: pathlib.Path) -> List[Dict[str, float]]:
    by_round: Dict[int, Dict[str, float]] = {}
    with log_path.open(encoding="utf-8", errors="ignore") as f:
        for line in f:
            match = ROUND_EVAL_PATTERN.search(line)
            if not match:
                continue
            rnd = int(match.group(1))
            acc = float(match.group(2))
            loss = float(match.group(3))
            # Keep the latest occurrence for the same round (if duplicated in logs).
            by_round[rnd] = {"round": rnd, "accuracy": acc, "loss": loss}
    return [by_round[r] for r in sorted(by_round.keys())]


def collect_runs(run_dir: pathlib.Path) -> List[Dict[str, object]]:
    runs: List[Dict[str, object]] = []
    for log_path in sorted(run_dir.glob("*.log")):
        index, dataset, strategy = parse_log_filename(log_path)
        metrics = parse_round_metrics(log_path)
        if not metrics:
            continue

        final = metrics[-1]
        best = max(metrics, key=lambda row: row["accuracy"])
        runs.append(
            {
                "index": index,
                "dataset": dataset,
                "strategy": strategy,
                "log_path": str(log_path),
                "final_round": int(final["round"]),
                "final_accuracy": float(final["accuracy"]),
                "final_loss": float(final["loss"]),
                "best_accuracy": float(best["accuracy"]),
                "best_round": int(best["round"]),
                "curve": metrics,
            }
        )

    runs.sort(key=lambda row: int(row["index"]))
    return runs


def write_final_table_csv(runs: List[Dict[str, object]], out_path: pathlib.Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "index",
        "dataset",
        "strategy",
        "final_round",
        "final_accuracy",
        "final_loss",
        "best_accuracy",
        "best_round",
        "log_path",
    ]
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for run in runs:
            writer.writerow(
                {
                    "index": run["index"],
                    "dataset": run["dataset"],
                    "strategy": run["strategy"],
                    "final_round": run["final_round"],
                    "final_accuracy": f"{float(run['final_accuracy']):.6f}",
                    "final_loss": f"{float(run['final_loss']):.6f}",
                    "best_accuracy": f"{float(run['best_accuracy']):.6f}",
                    "best_round": run["best_round"],
                    "log_path": run["log_path"],
                }
            )


def write_round_curve_csv(runs: List[Dict[str, object]], out_path: pathlib.Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["dataset", "strategy", "round", "accuracy", "loss", "index"]
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for run in runs:
            for point in run["curve"]:  # type: ignore[index]
                writer.writerow(
                    {
                        "dataset": run["dataset"],
                        "strategy": run["strategy"],
                        "round": point["round"],
                        "accuracy": f"{point['accuracy']:.6f}",
                        "loss": f"{point['loss']:.6f}",
                        "index": run["index"],
                    }
                )


def write_final_table_markdown(runs: List[Dict[str, object]], out_path: pathlib.Path) -> None:
    lines = []
    lines.append("# Nine-run final metric comparison")
    lines.append("")
    lines.append(
        "| index | dataset | strategy | final_round | final_accuracy | final_loss | best_accuracy | best_round |"
    )
    lines.append("|---:|---|---|---:|---:|---:|---:|---:|")
    for run in runs:
        lines.append(
            "| {index} | {dataset} | {strategy} | {final_round} | {final_accuracy:.4f} | {final_loss:.4f} | {best_accuracy:.4f} | {best_round} |".format(
                index=run["index"],
                dataset=run["dataset"],
                strategy=run["strategy"],
                final_round=run["final_round"],
                final_accuracy=float(run["final_accuracy"]),
                final_loss=float(run["final_loss"]),
                best_accuracy=float(run["best_accuracy"]),
                best_round=run["best_round"],
            )
        )

    lines.append("")
    lines.append("## Best final accuracy by dataset")
    lines.append("")
    lines.append("| dataset | best_strategy | final_accuracy | final_loss |")
    lines.append("|---|---|---:|---:|")

    by_dataset: Dict[str, Dict[str, object]] = {}
    for run in runs:
        dataset = str(run["dataset"])
        prev = by_dataset.get(dataset)
        if prev is None or float(run["final_accuracy"]) > float(prev["final_accuracy"]):
            by_dataset[dataset] = run

    for dataset in sorted(by_dataset.keys()):
        winner = by_dataset[dataset]
        lines.append(
            "| {dataset} | {strategy} | {acc:.4f} | {loss:.4f} |".format(
                dataset=dataset,
                strategy=winner["strategy"],
                acc=float(winner["final_accuracy"]),
                loss=float(winner["final_loss"]),
            )
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _style_axes(ax: plt.Axes, title: str, ylabel: str) -> None:
    ax.set_title(title)
    ax.set_xlabel("Round")
    ax.set_ylabel(ylabel)
    ax.grid(alpha=0.25)


def plot_metric_by_dataset(
    runs: List[Dict[str, object]],
    metric: str,
    y_label: str,
    out_path: pathlib.Path,
) -> None:
    datasets = sorted({str(run["dataset"]) for run in runs})
    strategies = sorted({str(run["strategy"]) for run in runs})

    fig, axes = plt.subplots(1, len(datasets), figsize=(6 * len(datasets), 4.5), sharex=True)
    if len(datasets) == 1:
        axes = [axes]

    for ax, dataset in zip(axes, datasets):
        for strategy in strategies:
            run = next(
                (
                    item
                    for item in runs
                    if str(item["dataset"]) == dataset and str(item["strategy"]) == strategy
                ),
                None,
            )
            if run is None:
                continue

            curve = run["curve"]  # type: ignore[index]
            x = [int(point["round"]) for point in curve]
            y = [float(point[metric]) for point in curve]
            ax.plot(x, y, marker="o", linewidth=2, markersize=3.5, label=strategy)

        _style_axes(ax, title=dataset, ylabel=y_label)
        ax.legend(fontsize=8)

    fig.suptitle(f"Convergence ({metric}) by dataset and strategy", fontsize=13)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def main() -> None:
    args = parse_args()
    run_dir = args.run_dir or pick_latest_run_dir(pathlib.Path("outputs/result"))
    out_dir = args.out_dir or (run_dir / "analysis")

    runs = collect_runs(run_dir)
    if not runs:
        raise RuntimeError(f"No metrics parsed from logs in {run_dir}")

    write_final_table_csv(runs, out_dir / "final_metrics_table.csv")
    write_final_table_markdown(runs, out_dir / "final_metrics_table.md")
    write_round_curve_csv(runs, out_dir / "round_metrics_table.csv")

    plot_metric_by_dataset(
        runs,
        metric="accuracy",
        y_label="Accuracy",
        out_path=out_dir / "convergence_accuracy_by_dataset.png",
    )
    plot_metric_by_dataset(
        runs,
        metric="loss",
        y_label="Loss",
        out_path=out_dir / "convergence_loss_by_dataset.png",
    )

    print(f"run_dir={run_dir}")
    print(f"analysis_dir={out_dir}")
    print("artifacts:")
    print(f"- {out_dir / 'final_metrics_table.csv'}")
    print(f"- {out_dir / 'final_metrics_table.md'}")
    print(f"- {out_dir / 'round_metrics_table.csv'}")
    print(f"- {out_dir / 'convergence_accuracy_by_dataset.png'}")
    print(f"- {out_dir / 'convergence_loss_by_dataset.png'}")


if __name__ == "__main__":
    main()