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
CLIENT_COUNTS = [10, 20, 30, 40]

ROUND_EVAL_PATTERN = re.compile(
    r"\[ROUND\s+(\d+)\].*?\{'accuracy':\s*([0-9.eE+-]+),\s*'loss':\s*([0-9.eE+-]+)\}"
)
METRIC_RECORD_PATTERN = re.compile(
    r"MetricRecord:\s*\{'accuracy':\s*([0-9.eE+-]+),\s*'loss':\s*([0-9.eE+-]+)\}"
)
MKHE_FINISH_RE = re.compile(r"MKHEFedAvg\s*执行完成，用时\s*([0-9.]+)s")


@dataclass(frozen=True)
class ParamCase:
    case_id: str
    mkhe_log_n: int
    mkhe_param_profile: str
    mkhe_q_levels: int
    mkhe_scale_bits: int
    mkhe_security_bits: int
    mkhe_average_domain: str
    mkhe_prune_inputs: bool
    mkhe_prune_partial_inputs: bool


CASE_LIBRARY: Dict[str, ParamCase] = {
    "baseline_14": ParamCase(
        case_id="baseline_14",
        mkhe_log_n=14,
        mkhe_param_profile="compat439",
        mkhe_q_levels=0,
        mkhe_scale_bits=52,
        mkhe_security_bits=128,
        mkhe_average_domain="ciphertext",
        mkhe_prune_inputs=False,
        mkhe_prune_partial_inputs=False,
    ),
    "compact_14_opt": ParamCase(
        case_id="compact_14_opt",
        mkhe_log_n=14,
        mkhe_param_profile="compact",
        mkhe_q_levels=5,
        mkhe_scale_bits=50,
        mkhe_security_bits=128,
        mkhe_average_domain="plaintext",
        mkhe_prune_inputs=True,
        mkhe_prune_partial_inputs=True,
    ),
    "secure_15": ParamCase(
        case_id="secure_15",
        mkhe_log_n=15,
        mkhe_param_profile="default880",
        mkhe_q_levels=0,
        mkhe_scale_bits=54,
        mkhe_security_bits=128,
        mkhe_average_domain="ciphertext",
        mkhe_prune_inputs=False,
        mkhe_prune_partial_inputs=False,
    ),
    "compact_15_opt": ParamCase(
        case_id="compact_15_opt",
        mkhe_log_n=15,
        mkhe_param_profile="compact",
        mkhe_q_levels=12,
        mkhe_scale_bits=52,
        mkhe_security_bits=128,
        mkhe_average_domain="plaintext",
        mkhe_prune_inputs=True,
        mkhe_prune_partial_inputs=True,
    ),
}


@dataclass(frozen=True)
class ExperimentSpec:
    clients: int
    dataset: str
    strategy: str
    case: ParamCase


def _split_csv(raw: str) -> List[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


def _split_int_csv(raw: str) -> List[int]:
    return [int(token) for token in _split_csv(raw)]


def _to_bool_str(value: bool) -> str:
    return "true" if value else "false"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run MKHE parameter optimization experiment matrix and record logs/status"
    )
    parser.add_argument("--datasets", default=",".join(DATASETS), help="Comma-separated datasets")
    parser.add_argument("--strategies", default=",".join(STRATEGIES), help="Comma-separated strategies")
    parser.add_argument(
        "--clients",
        default=",".join(str(v) for v in CLIENT_COUNTS),
        help="Comma-separated participant counts",
    )
    parser.add_argument(
        "--cases",
        default="baseline_14,compact_14_opt,secure_15,compact_15_opt",
        help="Comma-separated case ids",
    )
    parser.add_argument(
        "--case-file",
        type=pathlib.Path,
        default=None,
        help=(
            "Optional CSV file for additional/override case definitions. "
            "Columns: case_id,mkhe_log_n,mkhe_param_profile,mkhe_q_levels,"
            "mkhe_scale_bits,mkhe_security_bits,mkhe_average_domain,"
            "mkhe_prune_inputs,mkhe_prune_partial_inputs"
        ),
    )
    parser.add_argument("--num-rounds", type=int, default=12)
    parser.add_argument("--local-epochs", type=int, default=2)
    parser.add_argument("--lr", type=float, default=0.005)
    parser.add_argument(
        "--mkhe-backend-urls",
        default="http://127.0.0.1:8082/api/v1,http://127.0.0.1:8083/api/v1,http://127.0.0.1:8084/api/v1,http://127.0.0.1:8085/api/v1",
        help="Comma-separated MKHE backend base URLs; runs are distributed in round-robin",
    )
    parser.add_argument(
        "--flwr-bin",
        default="",
        help="Optional path to flwr executable. If empty, auto-detect.",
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
        help="Output directory (default: outputs/result/<timestamp>_param_opt_matrix)",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Skip experiments already recorded in run_status.csv with exit_code=0",
    )
    parser.add_argument("--max-runs", type=int, default=0, help="Run at most N experiments (0 means all)")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def _parse_bool(
    raw: str,
    *,
    field_name: str,
    row_no: int,
    default: Optional[bool] = None,
) -> bool:
    token = str(raw).strip().lower()
    if token == "":
        if default is not None:
            return default
        raise ValueError(f"{field_name} is empty")
    if token in {"1", "true", "yes", "y", "on"}:
        return True
    if token in {"0", "false", "no", "n", "off"}:
        return False
    raise ValueError(f"invalid boolean '{raw}' for {field_name} at row {row_no}")


def _load_case_library(
    base_cases: Dict[str, ParamCase],
    case_file: Optional[pathlib.Path],
) -> Dict[str, ParamCase]:
    merged = dict(base_cases)
    if case_file is None:
        return merged

    case_path = case_file.expanduser().resolve()
    if not case_path.exists():
        raise FileNotFoundError(f"Case file not found: {case_path}")

    required_columns = [
        "case_id",
        "mkhe_log_n",
        "mkhe_param_profile",
        "mkhe_q_levels",
        "mkhe_scale_bits",
        "mkhe_security_bits",
        "mkhe_average_domain",
        "mkhe_prune_inputs",
        "mkhe_prune_partial_inputs",
    ]

    with case_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError(f"Case file has no header: {case_path}")

        missing = [col for col in required_columns if col not in reader.fieldnames]
        if missing:
            raise ValueError(
                f"Case file missing columns {missing}: {case_path}"
            )

        for row_no, row in enumerate(reader, start=2):
            case_id = str(row.get("case_id", "")).strip()
            if not case_id:
                continue

            try:
                mkhe_log_n = int(str(row.get("mkhe_log_n", "")).strip())
                mkhe_param_profile = str(row.get("mkhe_param_profile", "")).strip()
                if not mkhe_param_profile:
                    raise ValueError("mkhe_param_profile is empty")

                mkhe_q_levels_raw = str(row.get("mkhe_q_levels", "")).strip()
                mkhe_q_levels = int(mkhe_q_levels_raw) if mkhe_q_levels_raw else 0

                mkhe_scale_bits_raw = str(row.get("mkhe_scale_bits", "")).strip()
                mkhe_scale_bits = int(mkhe_scale_bits_raw) if mkhe_scale_bits_raw else 52

                mkhe_security_bits_raw = str(row.get("mkhe_security_bits", "")).strip()
                mkhe_security_bits = int(mkhe_security_bits_raw) if mkhe_security_bits_raw else 128

                mkhe_average_domain = str(row.get("mkhe_average_domain", "")).strip().lower()
                if not mkhe_average_domain:
                    mkhe_average_domain = "ciphertext"
                if mkhe_average_domain not in {"ciphertext", "plaintext"}:
                    raise ValueError(
                        f"invalid mkhe_average_domain '{mkhe_average_domain}'"
                    )

                mkhe_prune_inputs = _parse_bool(
                    str(row.get("mkhe_prune_inputs", "")),
                    field_name="mkhe_prune_inputs",
                    row_no=row_no,
                    default=False,
                )
                mkhe_prune_partial_inputs = _parse_bool(
                    str(row.get("mkhe_prune_partial_inputs", "")),
                    field_name="mkhe_prune_partial_inputs",
                    row_no=row_no,
                    default=False,
                )

            except ValueError as exc:
                raise ValueError(f"Invalid case at row {row_no} in {case_path}: {exc}") from exc

            merged[case_id] = ParamCase(
                case_id=case_id,
                mkhe_log_n=mkhe_log_n,
                mkhe_param_profile=mkhe_param_profile,
                mkhe_q_levels=mkhe_q_levels,
                mkhe_scale_bits=mkhe_scale_bits,
                mkhe_security_bits=mkhe_security_bits,
                mkhe_average_domain=mkhe_average_domain,
                mkhe_prune_inputs=mkhe_prune_inputs,
                mkhe_prune_partial_inputs=mkhe_prune_partial_inputs,
            )

    return merged


def _detect_flwr_bin(user_defined: str) -> str:
    candidates: List[str] = []
    if user_defined:
        candidates.append(user_defined)

    env_bin = os.environ.get("FLWR_BIN", "").strip()
    if env_bin:
        candidates.append(env_bin)

    from_path = shutil.which("flwr")
    if from_path:
        candidates.append(from_path)

    candidates.extend(
        [
            "/root/miniconda3/envs/flower/bin/flwr",
            "/root/miniconda3/bin/flwr",
            str(pathlib.Path(sys.executable).with_name("flwr")),
        ]
    )

    for candidate in candidates:
        p = pathlib.Path(candidate).expanduser()
        if p.exists() and os.access(str(p), os.X_OK):
            return str(p.resolve())

    raise RuntimeError(
        "Cannot find flwr executable. Use --flwr-bin or set FLWR_BIN."
    )


def _build_run_config(
    spec: ExperimentSpec,
    args: argparse.Namespace,
    mkhe_backend_url: str,
) -> str:
    case = spec.case
    items = [
        f'ds="{spec.dataset}"',
        f'st="{spec.strategy}"',
        "mkhe-enabled=true",
        'mkhe-client-ids=""',
        f"num-server-rounds={int(args.num_rounds)}",
        f"local-epochs={int(args.local_epochs)}",
        f"learning-rate={float(args.lr)}",
        f'mkhe-backend-url="{mkhe_backend_url}"',
        f"mkhe-logN={int(case.mkhe_log_n)}",
        f'mkhe-param-profile="{case.mkhe_param_profile}"',
        f"mkhe-q-levels={int(case.mkhe_q_levels)}",
        f"mkhe-scale-bits={int(case.mkhe_scale_bits)}",
        f"mkhe-security-bits={int(case.mkhe_security_bits)}",
        f'mkhe-average-domain="{case.mkhe_average_domain}"',
        f"mkhe-prune-inputs={_to_bool_str(case.mkhe_prune_inputs)}",
        f"mkhe-prune-partial-inputs={_to_bool_str(case.mkhe_prune_partial_inputs)}",
    ]
    return " ".join(items)


def _build_command(
    spec: ExperimentSpec,
    args: argparse.Namespace,
    mkhe_backend_url: str,
    flwr_bin: str,
) -> List[str]:
    federation = f"local-simulation-{spec.clients}"
    run_config = _build_run_config(spec, args, mkhe_backend_url=mkhe_backend_url)
    return [flwr_bin, "run", ".", federation, "--run-config", run_config]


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


def _parse_final_metrics(log_path: pathlib.Path, default_round: int) -> Tuple[Optional[int], Optional[float], Optional[float], Optional[float]]:
    best_round: Optional[int] = None
    best_acc: Optional[float] = None
    best_loss: Optional[float] = None
    last_metric_acc: Optional[float] = None
    last_metric_loss: Optional[float] = None
    total_seconds: Optional[float] = None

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

            finish_match = MKHE_FINISH_RE.search(line)
            if finish_match:
                total_seconds = float(finish_match.group(1))

    if best_round is None and last_metric_acc is not None and last_metric_loss is not None:
        return default_round, last_metric_acc, last_metric_loss, total_seconds

    return best_round, best_acc, best_loss, total_seconds


def _spec_key(spec: ExperimentSpec) -> str:
    return "|".join(
        [
            spec.case.case_id,
            str(spec.clients),
            spec.dataset,
            spec.strategy,
        ]
    )


def _iter_specs(
    args: argparse.Namespace,
    case_library: Dict[str, ParamCase],
) -> Iterable[ExperimentSpec]:
    datasets = _split_csv(args.datasets)
    strategies = _split_csv(args.strategies)
    clients = _split_int_csv(args.clients)
    case_ids = _split_csv(args.cases)
    if len(case_ids) == 1 and case_ids[0].lower() == "all":
        case_ids = sorted(case_library.keys())
    if not case_ids:
        raise ValueError("No cases selected. Use --cases or --cases all.")

    for dataset in datasets:
        if dataset not in DATASETS:
            raise ValueError(f"Unsupported dataset '{dataset}'")
    for strategy in strategies:
        if strategy not in STRATEGIES:
            raise ValueError(f"Unsupported strategy '{strategy}'")
    for c in clients:
        if c <= 0:
            raise ValueError("clients must be positive")

    unknown = [case_id for case_id in case_ids if case_id not in case_library]
    if unknown:
        raise ValueError(
            f"Unknown cases: {unknown}. Available: {sorted(case_library.keys())}"
        )

    for c in clients:
        for dataset in datasets:
            for strategy in strategies:
                for case_id in case_ids:
                    yield ExperimentSpec(
                        clients=c,
                        dataset=dataset,
                        strategy=strategy,
                        case=case_library[case_id],
                    )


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
                    str(row.get("case_id", "")),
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
    flwr_bin: str,
    mkhe_backend_url: str,
) -> Tuple[int, str]:
    case = spec.case
    cmd = _build_command(spec, args, mkhe_backend_url=mkhe_backend_url, flwr_bin=flwr_bin)
    cmd_text = " ".join(shlex.quote(part) for part in cmd)
    base_log_name = (
        f"{idx:03d}_{case.case_id}_c{spec.clients}_{spec.dataset}_{spec.strategy}"
    )

    with io_lock:
        with command_file.open("a", encoding="utf-8") as f:
            f.write(cmd_text + "\n")
        print(
            f"[{idx}] case={case.case_id} clients={spec.clients} dataset={spec.dataset} "
            f"strategy={spec.strategy} backend={mkhe_backend_url}"
        )
        print(f"CMD: {cmd_text}")

    if args.dry_run:
        log_path = out_dir / f"{base_log_name}.log"
        with io_lock:
            _append_status(
                status_file,
                [
                    idx,
                    case.case_id,
                    case.mkhe_log_n,
                    case.mkhe_param_profile,
                    case.mkhe_q_levels,
                    case.mkhe_scale_bits,
                    case.mkhe_security_bits,
                    case.mkhe_average_domain,
                    int(case.mkhe_prune_inputs),
                    int(case.mkhe_prune_partial_inputs),
                    spec.clients,
                    spec.dataset,
                    spec.strategy,
                    "DRY_RUN",
                    "",
                    "",
                    "",
                    "",
                    str(log_path),
                    cmd_text,
                ],
            )
        return idx, "DRY_RUN"

    max_attempts = max(1, int(args.retries) + 1)
    final_code = 99
    final_log_path = out_dir / f"{base_log_name}.log"
    final_round: Optional[int] = None
    final_acc: Optional[float] = None
    final_loss: Optional[float] = None
    final_total_seconds: Optional[float] = None

    for attempt in range(1, max_attempts + 1):
        _wait_for_disk_space(args.min_free_gb, args.disk_check_interval_sec)

        suffix = "" if attempt == 1 else f"_try{attempt}"
        log_path = out_dir / f"{base_log_name}{suffix}.log"
        ray_tmp_dir = ray_tmp_root / f"p{idx:03d}{suffix}"
        ray_tmp_dir.mkdir(parents=True, exist_ok=True)

        env = os.environ.copy()
        flwr_bin_dir = str(pathlib.Path(flwr_bin).resolve().parent)
        env["PATH"] = flwr_bin_dir + os.pathsep + env.get("PATH", "")
        env["MKHE_NUM_CLIENTS"] = str(spec.clients)
        env.pop("MKHE_CLIENT_IDS", None)
        env["RAY_TMPDIR"] = str(ray_tmp_dir)

        with log_path.open("w", encoding="utf-8") as logf:
            logf.write(
                f"===== RUN START {datetime.now().isoformat(sep=' ', timespec='seconds')}"
                f" case={case.case_id} clients={spec.clients} dataset={spec.dataset} strategy={spec.strategy}"
                f" attempt={attempt}/{max_attempts} =====\n"
            )
            logf.write(f"COMMAND={cmd_text}\n")
            logf.write(f"RAY_TMPDIR={ray_tmp_dir}\n")
            logf.write(f"MKHE_BACKEND_URL={mkhe_backend_url}\n")
            logf.flush()

            proc = subprocess.run(cmd, stdout=logf, stderr=subprocess.STDOUT, env=env, check=False)

            logf.write(
                f"===== RUN END {datetime.now().isoformat(sep=' ', timespec='seconds')}"
                f" exit={proc.returncode} =====\n"
            )

        parsed_round, parsed_acc, parsed_loss, parsed_total_seconds = _parse_final_metrics(
            log_path,
            default_round=int(args.num_rounds),
        )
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
        final_total_seconds = parsed_total_seconds

        if final_code == 0:
            break

        with io_lock:
            print(
                f"[RETRY] idx={idx} case={case.case_id} clients={spec.clients} dataset={spec.dataset} "
                f"strategy={spec.strategy} attempt={attempt}/{max_attempts} failed code={final_code}"
            )

    with io_lock:
        _append_status(
            status_file,
            [
                idx,
                case.case_id,
                case.mkhe_log_n,
                case.mkhe_param_profile,
                case.mkhe_q_levels,
                case.mkhe_scale_bits,
                case.mkhe_security_bits,
                case.mkhe_average_domain,
                int(case.mkhe_prune_inputs),
                int(case.mkhe_prune_partial_inputs),
                spec.clients,
                spec.dataset,
                spec.strategy,
                final_code,
                final_round if final_round is not None else "",
                f"{final_acc:.6f}" if final_acc is not None else "",
                f"{final_loss:.6f}" if final_loss is not None else "",
                f"{final_total_seconds:.6f}" if final_total_seconds is not None else "",
                str(final_log_path),
                cmd_text,
            ],
        )

    return idx, str(final_code)


def main() -> None:
    args = parse_args()
    case_library = _load_case_library(CASE_LIBRARY, args.case_file)

    out_dir = args.out_dir
    if out_dir is None:
        out_dir = pathlib.Path("outputs/result") / f"{_now_ts()}_param_opt_matrix"
    out_dir = out_dir.expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    command_file = out_dir / "commands.txt"
    status_file = out_dir / "run_status.csv"
    _ensure_status_header(status_file)

    ray_tmp_root = args.ray_tmp_root or pathlib.Path("/tmp/flwr_ray_tmp")
    ray_tmp_root = ray_tmp_root.expanduser().resolve()
    ray_tmp_root.mkdir(parents=True, exist_ok=True)

    specs = list(_iter_specs(args, case_library))
    completed = _load_completed(status_file) if args.resume else set()

    mkhe_backend_urls = _split_csv(args.mkhe_backend_urls)
    if not mkhe_backend_urls:
        raise ValueError("--mkhe-backend-urls is empty")

    flwr_bin = _detect_flwr_bin(args.flwr_bin)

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

    print(f"flwr_bin={flwr_bin}")
    if args.case_file:
        print(f"case_file={args.case_file.expanduser().resolve()}")
    print(f"case_count={len(case_library)}")
    print(f"pending={len(pending)} mkhe_backends={len(mkhe_backend_urls)}")

    for idx, spec in pending:
        mkhe_backend_url = mkhe_backend_urls[(idx - 1) % len(mkhe_backend_urls)]
        _run_single_spec(
            idx=idx,
            spec=spec,
            args=args,
            out_dir=out_dir,
            status_file=status_file,
            command_file=command_file,
            io_lock=io_lock,
            ray_tmp_root=ray_tmp_root,
            flwr_bin=flwr_bin,
            mkhe_backend_url=mkhe_backend_url,
        )
        executed += 1

    print(f"out_dir={out_dir}")
    print(f"status_file={status_file}")
    print(f"command_file={command_file}")
    print(f"executed={executed}")


if __name__ == "__main__":
    main()
