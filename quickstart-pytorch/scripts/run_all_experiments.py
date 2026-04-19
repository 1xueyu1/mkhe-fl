import argparse
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run all dataset/strategy combinations and log results"
    )
    parser.add_argument(
        "--datasets",
        default="cifar10,mnist,fashionmnist",
        help="Comma-separated datasets",
    )
    parser.add_argument(
        "--strategies",
        default="weighted_average,gradient_accumulation,momentum",
        help="Comma-separated aggregation strategies",
    )
    parser.add_argument(
        "--modes",
        default="mkhe,plaintext",
        help="Comma-separated modes: mkhe/plaintext",
    )
    parser.add_argument("--clients", type=int, default=10)
    parser.add_argument("--num-rounds", type=int, default=12)
    parser.add_argument("--local-epochs", type=int, default=2)
    parser.add_argument("--lr", type=float, default=0.005)
    parser.add_argument("--federation", default="")
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / "outputs" / "experiment_log.csv",
        help="CSV path for logged results",
    )
    parser.add_argument(
        "--skip-plot",
        action="store_true",
        help="Skip plotting after all runs",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only print commands without executing",
    )
    return parser.parse_args()


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _run(cmd: list[str], dry_run: bool = False, cwd: Path = PROJECT_ROOT) -> None:
    print("[CMD]", " ".join(cmd))
    if dry_run:
        return
    subprocess.run(cmd, check=True, cwd=str(cwd))


def main() -> None:
    args = parse_args()
    if not args.output.is_absolute():
        args.output = (PROJECT_ROOT / args.output).resolve()

    datasets = _split_csv(args.datasets)
    strategies = _split_csv(args.strategies)
    modes = _split_csv(args.modes)

    for dataset in datasets:
        for strategy in strategies:
            for mode in modes:
                if mode not in {"mkhe", "plaintext"}:
                    raise ValueError(f"Unsupported mode '{mode}', use mkhe/plaintext")
                if mode == "plaintext" and strategy != "weighted_average":
                    # Plaintext baseline follows standard FedAvg only.
                    continue

                mkhe_enabled = "true" if mode == "mkhe" else "false"
                run_config = (
                    f"dataset={dataset} "
                    f"aggregation-method={strategy} "
                    f"mkhe-enabled={mkhe_enabled} "
                    f"num-server-rounds={args.num_rounds} "
                    f"local-epochs={args.local_epochs} "
                    f"learning-rate={args.lr}"
                )

                flwr_cmd = ["flwr", "run", "."]
                if args.federation:
                    flwr_cmd.append(args.federation)
                flwr_cmd.extend(["--run-config", run_config])
                _run(flwr_cmd, dry_run=args.dry_run, cwd=PROJECT_ROOT)

                log_cmd = [
                    sys.executable,
                    str(PROJECT_ROOT / "scripts" / "log_run.py"),
                    dataset,
                    mode,
                    strategy,
                    str(args.clients),
                    str(args.num_rounds),
                    str(args.local_epochs),
                    str(args.lr),
                    "--output",
                    str(args.output),
                ]
                _run(log_cmd, dry_run=args.dry_run, cwd=PROJECT_ROOT)

    if not args.skip_plot:
        plot_cmd = [
            sys.executable,
            str(PROJECT_ROOT / "scripts" / "plot_runs.py"),
            "--input",
            str(args.output),
            "--out-dir",
            str(PROJECT_ROOT / "outputs" / "plots"),
        ]
        _run(plot_cmd, dry_run=args.dry_run, cwd=PROJECT_ROOT)


if __name__ == "__main__":
    main()
