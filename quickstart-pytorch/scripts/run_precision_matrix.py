import argparse
import csv
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Iterable, List, Optional, Tuple


DATASETS = ["cifar10", "mnist", "fashionmnist"]
STRATEGIES = ["weighted_average", "gradient_accumulation", "momentum"]
MODES = ["plaintext", "mkhe"]
CLIENT_COUNTS = [10, 20, 30, 40]

ROUND_EVAL_PATTERN = re.compile(
    r"\[ROUND\s+(\d+)\].*?\{'accuracy':\s*([0-9.eE+-]+),\s*'loss':\s*([0-9.eE+-]+)\}"
)
METRIC_RECORD_PATTERN = re.compile(
    r"MetricRecord:\s*\{'accuracy':\s*([0-9.eE+-]+),\s*'loss':\s*([0-9.eE+-]+)\}"
)


@dataclass(frozen=True)
class ExperimentSpec:
    mode: str
    clients: int
    dataset: str
    strategy: str


def _split_csv(raw: str) -> List[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


def _split_int_csv(raw: str) -> List[int]:
    return [int(token) for token in _split_csv(raw)]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run plaintext/MKHE experiment matrix and record logs/status"
    )
    parser.add_argument("--datasets", default=",".join(DATASETS), help="Comma-separated datasets")
    parser.add_argument("--strategies", default=",".join(STRATEGIES), help="Comma-separated strategies")
    parser.add_argument("--modes", default=",".join(MODES), help="Comma-separated modes: plaintext,mkhe")
    parser.add_argument(
        "--clients",
        default=",".join(str(v) for v in CLIENT_COUNTS),
        help="Comma-separated participant counts",
    )
    parser.add_argument("--num-rounds", type=int, default=12)
    parser.add_argument("--local-epochs", type=int, default=2)
    parser.add_argument("--lr", type=float, default=0.005)
    parser.add_argument(
        "--mkhe-backend-urls",
        default="http://127.0.0.1:8082/api/v1,http://127.0.0.1:8083/api/v1,http://127.0.0.1:8084/api/v1,http://127.0.0.1:8085/api/v1",
        help="Comma-separated MKHE backend base URLs; MKHE runs are distributed across these URLs in round-robin order",
    )
    parser.add_argument(
        "--parallel-workers",
        type=int,
        default=2,
        help="Max parallel workers for small client-count batches",
    )
    parser.add_argument(
        "--parallel-workers-large",
        type=int,
        default=1,
        help="Max parallel workers for large client-count batches",
    )
    parser.add_argument(
        "--large-client-threshold",
        type=int,
        default=100,
        help="Use --parallel-workers-large when clients >= this threshold",
    )
    parser.add_argument(
        "--min-free-gb",
        type=float,
        default=30.0,
        help="Pause launching new runs until free disk space is above this threshold",
    )
    parser.add_argument(
        "--disk-check-interval-sec",
        type=int,
        default=30,
        help="Sleep seconds between disk-space checks when free space is low",
    )
    parser.add_argument(
        "--ray-tmp-root",
        type=pathlib.Path,
        default=None,
        help="Root dir for per-run Ray temp dirs (default: /tmp/flwr_ray_tmp)",
    )
    parser.add_argument(
        "--keep-ray-tmp",
        action="store_true",
        help="Keep per-run Ray temp directories for debugging",
    )
    parser.add_argument(
        "--retries",
        type=int,
        default=1,
        help="Retry times when a run fails (default 1 means up to 2 attempts)",
    )
    parser.add_argument(
        "--out-dir",
        type=pathlib.Path,
        default=None,
        help="Output directory (default: outputs/result/<timestamp>_precision_matrix)",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Skip experiments already recorded in run_status.csv with exit_code=0",
    )
    parser.add_argument("--max-runs", type=int, default=0, help="Run at most N experiments (0 means all)")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def _build_run_config(
    spec: ExperimentSpec,
    args: argparse.Namespace,
    mkhe_backend_url: Optional[str] = None,
) -> str:
    mkhe_enabled = "true" if spec.mode == "mkhe" else "false"
    items = [
        f'ds="{spec.dataset}"',
        f'st="{spec.strategy}"',
        f"mkhe-enabled={mkhe_enabled}",
        'mkhe-client-ids=""',
        f"num-server-rounds={int(args.num_rounds)}",
        f"local-epochs={int(args.local_epochs)}",
        f"learning-rate={float(args.lr)}",
    ]
    if spec.mode == "mkhe" and mkhe_backend_url:
        items.append(f'mkhe-backend-url="{mkhe_backend_url}"')
    return " ".join(items)


def _build_command(
    spec: ExperimentSpec,
    args: argparse.Namespace,
    mkhe_backend_url: Optional[str] = None,
) -> List[str]:
    flwr_exec = shutil.which("flwr")
    if not flwr_exec:
        candidate = pathlib.Path(sys.executable).with_name("flwr")
        if candidate.exists():
            flwr_exec = str(candidate)
    if not flwr_exec:
        raise RuntimeError("Cannot find 'flwr' executable in PATH or current Python environment")

    federation = f"local-simulation-{spec.clients}"
    run_config = _build_run_config(spec, args, mkhe_backend_url=mkhe_backend_url)
    return [flwr_exec, "run", ".", federation, "--run-config", run_config]


def _free_disk_gb(path: str = "/") -> float:
    usage = shutil.disk_usage(path)
    return usage.free / (1024 ** 3)


def _wait_for_disk_space(min_free_gb: float, check_interval_sec: int) -> None:
    while True:
        free_gb = _free_disk_gb("/")
        if free_gb >= min_free_gb:
            return
        print(
            f"[DISK_GUARD] low free space: {free_gb:.2f} GB < {min_free_gb:.2f} GB; "
            f"sleep {check_interval_sec}s"
        )
        time.sleep(max(1, int(check_interval_sec)))


def _looks_like_runtime_failure(log_path: pathlib.Path) -> bool:
    failure_signals = [
        "No such file or directory: 'flower-simulation'",
        "No space left on device",
        "no space left on device",
        "Traceback (most recent call last)",
        "RuntimeError",
    ]
    try:
        text = log_path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return True
    return any(signal in text for signal in failure_signals)


def _spec_key(spec: ExperimentSpec) -> str:
    return f"{spec.mode}|{spec.clients}|{spec.dataset}|{spec.strategy}"


def _iter_specs(args: argparse.Namespace) -> Iterable[ExperimentSpec]:
    datasets = _split_csv(args.datasets)
    strategies = _split_csv(args.strategies)
    modes = _split_csv(args.modes)
    clients = _split_int_csv(args.clients)

    for mode in modes:
        if mode not in {"plaintext", "mkhe"}:
            raise ValueError(f"Unsupported mode '{mode}', choose plaintext/mkhe")
    for dataset in datasets:
        if dataset not in DATASETS:
            raise ValueError(f"Unsupported dataset '{dataset}'")
    for strategy in strategies:
        if strategy not in STRATEGIES:
            raise ValueError(f"Unsupported strategy '{strategy}'")
    for c in clients:
        if c <= 0:
            raise ValueError("clients must be positive")

    for c in clients:
        for dataset in datasets:
            for strategy in strategies:
                for mode in modes:
                    yield ExperimentSpec(mode=mode, clients=c, dataset=dataset, strategy=strategy)


def _parse_final_metrics(log_path: pathlib.Path, default_round: int) -> tuple[Optional[int], Optional[float], Optional[float]]:
    best_round: Optional[int] = None
    best_acc: Optional[float] = None
    best_loss: Optional[float] = None
    last_metric_acc: Optional[float] = None
    last_metric_loss: Optional[float] = None

    with log_path.open(encoding="utf-8", errors="ignore") as f:
        for line in f:
            match = ROUND_EVAL_PATTERN.search(line)
            if match:
                rnd = int(match.group(1))
                acc = float(match.group(2))
                loss = float(match.group(3))
                if best_round is None or rnd >= best_round:
                    best_round = rnd
                    best_acc = acc
                    best_loss = loss

            metric_match = METRIC_RECORD_PATTERN.search(line)
            if metric_match:
                last_metric_acc = float(metric_match.group(1))
                last_metric_loss = float(metric_match.group(2))

    if best_round is None and last_metric_acc is not None and last_metric_loss is not None:
        return default_round, last_metric_acc, last_metric_loss

    return best_round, best_acc, best_loss


def _load_completed(status_csv: pathlib.Path) -> set[str]:
    if not status_csv.exists():
        return set()

    completed: set[str] = set()
    with status_csv.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if str(row.get("exit_code", "")) != "0":
                continue
            key = "|".join(
                [
                    str(row.get("mode", "")),
                    str(row.get("clients", "")),
                    str(row.get("dataset", "")),
                    str(row.get("strategy", "")),
                ]
            )
            completed.add(key)
    return completed


def _ensure_status_header(status_csv: pathlib.Path) -> None:
    if status_csv.exists():
        return
    status_csv.parent.mkdir(parents=True, exist_ok=True)
    with status_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "index",
                "mode",
                "clients",
                "dataset",
                "strategy",
                "exit_code",
                "final_round",
                "final_accuracy",
                "final_loss",
                "log_path",
                "command",
            ]
        )


def _append_status(status_csv: pathlib.Path, row: List[object]) -> None:
    with status_csv.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(row)


def _now_ts() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _run_single_spec(
    idx: int,
    spec: ExperimentSpec,
    args: argparse.Namespace,
    out_dir: pathlib.Path,
    status_file: pathlib.Path,
    command_file: pathlib.Path,
    io_lock: threading.Lock,
    ray_tmp_root: pathlib.Path,
    mkhe_backend_url: Optional[str] = None,
) -> Tuple[int, str, int]:
    cmd = _build_command(spec, args, mkhe_backend_url=mkhe_backend_url)
    cmd_text = " ".join(shlex.quote(part) for part in cmd)
    base_log_name = f"{idx:03d}_{spec.mode}_{spec.clients}_{spec.dataset}_{spec.strategy}"

    with io_lock:
        with command_file.open("a", encoding="utf-8") as f:
            f.write(cmd_text + "\n")
        print(f"[{idx}] mode={spec.mode} clients={spec.clients} dataset={spec.dataset} strategy={spec.strategy}")
        print(f"CMD: {cmd_text}")
        if spec.mode == "mkhe":
            print(f"MKHE_BACKEND_URL: {mkhe_backend_url or 'N/A'}")

    if args.dry_run:
        log_path = out_dir / f"{base_log_name}.log"
        with io_lock:
            _append_status(
                status_file,
                [
                    idx,
                    spec.mode,
                    spec.clients,
                    spec.dataset,
                    spec.strategy,
                    "DRY_RUN",
                    "",
                    "",
                    "",
                    str(log_path),
                    cmd_text,
                ],
            )
        return idx, "DRY_RUN", 0

    max_attempts = max(1, int(args.retries) + 1)
    final_code = 99
    final_log_path = out_dir / f"{base_log_name}.log"
    final_round: Optional[int] = None
    final_acc: Optional[float] = None
    final_loss: Optional[float] = None

    for attempt in range(1, max_attempts + 1):
        _wait_for_disk_space(args.min_free_gb, args.disk_check_interval_sec)

        suffix = "" if attempt == 1 else f"_try{attempt}"
        log_path = out_dir / f"{base_log_name}{suffix}.log"
        # Keep Ray temp path short to avoid AF_UNIX socket path length limits.
        ray_tmp_dir = ray_tmp_root / f"r{idx:03d}{suffix}"
        ray_tmp_dir.mkdir(parents=True, exist_ok=True)

        env = os.environ.copy()
        flwr_bin_dir = str(pathlib.Path(cmd[0]).resolve().parent)
        env["PATH"] = flwr_bin_dir + os.pathsep + env.get("PATH", "")
        env["MKHE_NUM_CLIENTS"] = str(spec.clients)
        env.pop("MKHE_CLIENT_IDS", None)
        env["RAY_TMPDIR"] = str(ray_tmp_dir)

        with log_path.open("w", encoding="utf-8") as logf:
            logf.write(
                f"===== RUN START {datetime.now().isoformat(sep=' ', timespec='seconds')}"
                f" mode={spec.mode} clients={spec.clients} dataset={spec.dataset} strategy={spec.strategy}"
                f" attempt={attempt}/{max_attempts} =====\n"
            )
            logf.write(f"COMMAND={cmd_text}\n")
            logf.write(f"RAY_TMPDIR={ray_tmp_dir}\n")
            if spec.mode == "mkhe" and mkhe_backend_url:
                logf.write(f"MKHE_BACKEND_URL={mkhe_backend_url}\n")
            logf.flush()

            proc = subprocess.run(cmd, stdout=logf, stderr=subprocess.STDOUT, env=env, check=False)

            logf.write(
                f"===== RUN END {datetime.now().isoformat(sep=' ', timespec='seconds')}"
                f" exit={proc.returncode} =====\n"
            )

        parsed_round, parsed_acc, parsed_loss = _parse_final_metrics(log_path, default_round=int(args.num_rounds))
        effective_exit_code = int(proc.returncode)
        if effective_exit_code == 0 and (parsed_round is None or _looks_like_runtime_failure(log_path)):
            effective_exit_code = 99

        if not args.keep_ray_tmp:
            shutil.rmtree(ray_tmp_dir, ignore_errors=True)

        final_code = effective_exit_code
        final_log_path = log_path
        final_round = parsed_round
        final_acc = parsed_acc
        final_loss = parsed_loss

        if final_code == 0:
            break

        with io_lock:
            print(
                f"[RETRY] idx={idx} mode={spec.mode} clients={spec.clients} "
                f"dataset={spec.dataset} strategy={spec.strategy} "
                f"attempt={attempt}/{max_attempts} failed with code={final_code}"
            )

    with io_lock:
        _append_status(
            status_file,
            [
                idx,
                spec.mode,
                spec.clients,
                spec.dataset,
                spec.strategy,
                final_code,
                final_round if final_round is not None else "",
                f"{final_acc:.6f}" if final_acc is not None else "",
                f"{final_loss:.6f}" if final_loss is not None else "",
                str(final_log_path),
                cmd_text,
            ],
        )

    return idx, str(final_code), spec.clients


def main() -> None:
    args = parse_args()

    out_dir = args.out_dir
    if out_dir is None:
        out_dir = pathlib.Path("outputs/result") / f"{_now_ts()}_precision_matrix"
    out_dir = out_dir.expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    command_file = out_dir / "commands.txt"
    status_file = out_dir / "run_status.csv"
    _ensure_status_header(status_file)
    ray_tmp_root = args.ray_tmp_root or pathlib.Path("/tmp/flwr_ray_tmp")
    ray_tmp_root = ray_tmp_root.expanduser().resolve()
    ray_tmp_root.mkdir(parents=True, exist_ok=True)

    specs = list(_iter_specs(args))
    completed = _load_completed(status_file) if args.resume else set()
    mkhe_backend_urls = _split_csv(args.mkhe_backend_urls)
    if any(spec.mode == "mkhe" for spec in specs) and not mkhe_backend_urls:
        raise ValueError("mkhe mode requested but --mkhe-backend-urls is empty")

    pending: List[Tuple[int, ExperimentSpec]] = []
    planned = 0
    for idx, spec in enumerate(specs, start=1):
        key = _spec_key(spec)
        if key in completed:
            continue

        planned += 1
        if args.max_runs > 0 and planned > args.max_runs:
            break

        pending.append((idx, spec))

    io_lock = threading.Lock()
    executed = 0

    print(
        f"[SERIAL_MODE] pending={len(pending)} workers=1 mkhe_backends={len(mkhe_backend_urls)}"
    )

    for idx, spec in pending:
        mkhe_backend_url = None
        if spec.mode == "mkhe" and mkhe_backend_urls:
            mkhe_backend_url = mkhe_backend_urls[(idx - 1) % len(mkhe_backend_urls)]
        _run_single_spec(
            idx,
            spec,
            args,
            out_dir,
            status_file,
            command_file,
            io_lock,
            ray_tmp_root,
            mkhe_backend_url=mkhe_backend_url,
        )
        executed += 1

    print(f"out_dir={out_dir}")
    print(f"status_file={status_file}")
    print(f"command_file={command_file}")
    print(f"executed={executed}")


if __name__ == "__main__":
    main()
