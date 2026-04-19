#!/usr/bin/env python3
from __future__ import annotations

import ast
import csv
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import mean
from typing import Any, Dict, List, Optional
from urllib import error as url_error
from urllib import request as url_request
from urllib.parse import urlparse

from flask import Flask, jsonify, render_template, request as flask_request


DATASETS = ["cifar10", "mnist", "fashionmnist"]
STRATEGIES = ["weighted_average", "gradient_accumulation", "momentum"]
CLIENT_OPTIONS = [10, 20, 30, 40]
MODES = ["mkhe", "plaintext"]
DECRYPT_MODES = ["distributed", "centralized"]
LOGN_OPTIONS = [14, 15]
DEFAULT_BACKEND_URL = "http://127.0.0.1:8082/api/v1"

ROUND_HEADER_RE = re.compile(r"\[ROUND\s+(\d+)(?:/(\d+))?\]")
ROUND_EVAL_RE = re.compile(
    r"\[ROUND\s+(\d+)\].*?\{'accuracy':\s*([0-9.eE+-]+),\s*'loss':\s*([0-9.eE+-]+)\}"
)
TRAIN_METRIC_RE = re.compile(r"训练聚合指标:\s*(\{.*\})")
EXPERIMENT_ID_RE = re.compile(r"experiment_id=([A-Za-z0-9\-]+)")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RUN_ROOT = PROJECT_ROOT / "outputs" / "gui_demo"
RUN_ROOT.mkdir(parents=True, exist_ok=True)

OUTPUTS_GUI_ROOT = PROJECT_ROOT / "outputs" / "gui_demo"
OUTPUTS_RESULT_ROOT = PROJECT_ROOT / "outputs" / "result"


@dataclass
class RunConfig:
    dataset: str
    strategy: str
    clients: int
    mode: str
    rounds: int
    local_epochs: int
    learning_rate: float
    decrypt_mode: str
    log_n: int
    backend_url: str


@dataclass
class DemoRun:
    run_id: str
    created_at: str
    config: RunConfig
    federation: str
    run_config: str
    command: List[str]
    log_path: Path
    out_dir: Path
    process: subprocess.Popen[str]
    log_file: Any
    experiment_id: Optional[str] = None


@dataclass
class ReplaySource:
    source_id: str
    source_kind: str
    source_path: Path
    label: str
    note: str
    created_at: str
    config: RunConfig
    run_config: str
    command: str
    log_path: Path
    choice_id: str = ""
    experiment_id: Optional[str] = None


app = Flask(__name__, template_folder="templates", static_folder="static")

RUN_LOCK = threading.Lock()
REPLAY_LOCK = threading.Lock()
ACTIVE_RUN: Optional[DemoRun] = None
ACTIVE_REPLAY: Optional[ReplaySource] = None


def _safe_int(value: object, default: int) -> int:
    try:
        return int(float(str(value)))
    except (TypeError, ValueError):
        return default


def _safe_float(value: object, default: float) -> float:
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return default


def _normalize_backend_url(raw: str) -> str:
    value = (raw or "").strip() or DEFAULT_BACKEND_URL
    if not value.startswith("http://") and not value.startswith("https://"):
        value = "http://" + value

    parsed = urlparse(value)
    if not parsed.scheme or not parsed.netloc:
        raise ValueError("后端地址格式无效")
    if any(ch in value for ch in ['"', "'", " "]):
        raise ValueError("后端地址包含非法字符")

    cleaned = value.rstrip("/")
    if not cleaned.endswith("/api/v1"):
        if cleaned.endswith("/api"):
            cleaned = cleaned + "/v1"
        else:
            cleaned = cleaned + "/api/v1"
    return cleaned


def _validate_payload(payload: Dict[str, Any]) -> RunConfig:
    dataset = str(payload.get("dataset", "cifar10")).strip().lower()
    strategy = str(payload.get("strategy", "weighted_average")).strip().lower()
    mode = str(payload.get("mode", "mkhe")).strip().lower()
    decrypt_mode = str(payload.get("decrypt_mode", "distributed")).strip().lower()

    clients = int(payload.get("clients", 10))
    rounds = int(payload.get("rounds", 12))
    local_epochs = int(payload.get("local_epochs", 2))
    learning_rate = float(payload.get("learning_rate", 0.005))
    log_n = int(payload.get("log_n", 14))
    backend_url = _normalize_backend_url(str(payload.get("backend_url", DEFAULT_BACKEND_URL)))

    if dataset not in DATASETS:
        raise ValueError(f"不支持的数据集: {dataset}")
    if strategy not in STRATEGIES:
        raise ValueError(f"不支持的策略: {strategy}")
    if mode not in MODES:
        raise ValueError(f"不支持的模式: {mode}")
    if clients not in CLIENT_OPTIONS:
        raise ValueError(f"参与方数量需为 {CLIENT_OPTIONS}")
    if decrypt_mode not in DECRYPT_MODES:
        raise ValueError(f"解密模式需为 {DECRYPT_MODES}")
    if rounds <= 0:
        raise ValueError("轮次数必须大于 0")
    if local_epochs <= 0:
        raise ValueError("本地 epoch 必须大于 0")
    if learning_rate <= 0:
        raise ValueError("学习率必须大于 0")
    if log_n not in LOGN_OPTIONS:
        raise ValueError(f"logN 仅支持 {LOGN_OPTIONS}")

    return RunConfig(
        dataset=dataset,
        strategy=strategy,
        clients=clients,
        mode=mode,
        rounds=rounds,
        local_epochs=local_epochs,
        learning_rate=learning_rate,
        decrypt_mode=decrypt_mode,
        log_n=log_n,
        backend_url=backend_url,
    )


def _config_from_mapping(mapping: Dict[str, Any]) -> RunConfig:
    dataset = str(mapping.get("dataset", "mnist")).strip().lower() or "mnist"
    strategy = str(mapping.get("strategy", "weighted_average")).strip().lower() or "weighted_average"
    mode = str(mapping.get("mode", "mkhe")).strip().lower() or "mkhe"
    decrypt_mode = str(mapping.get("decrypt_mode", "distributed")).strip().lower() or "distributed"

    if dataset not in DATASETS:
        dataset = "mnist"
    if strategy not in STRATEGIES:
        strategy = "weighted_average"
    if mode not in MODES:
        mode = "mkhe"
    if decrypt_mode not in DECRYPT_MODES:
        decrypt_mode = "distributed"

    clients = max(1, _safe_int(mapping.get("clients", 10), 10))
    rounds = max(1, _safe_int(mapping.get("rounds", 12), 12))
    local_epochs = max(1, _safe_int(mapping.get("local_epochs", 2), 2))
    learning_rate = max(1e-6, _safe_float(mapping.get("learning_rate", 0.005), 0.005))
    log_n = _safe_int(mapping.get("log_n", 14), 14)
    if log_n not in LOGN_OPTIONS:
        log_n = 14

    backend_url_raw = str(mapping.get("backend_url", DEFAULT_BACKEND_URL))
    try:
        backend_url = _normalize_backend_url(backend_url_raw)
    except ValueError:
        backend_url = DEFAULT_BACKEND_URL

    return RunConfig(
        dataset=dataset,
        strategy=strategy,
        clients=clients,
        mode=mode,
        rounds=rounds,
        local_epochs=local_epochs,
        learning_rate=learning_rate,
        decrypt_mode=decrypt_mode,
        log_n=log_n,
        backend_url=backend_url,
    )


def _resolve_flwr_exec() -> str:
    candidates = [
        shutil.which("flwr"),
        str(Path(sys.executable).with_name("flwr")),
        "/root/anaconda3/envs/flower/bin/flwr",
        "/root/miniconda3/envs/flower/bin/flwr",
    ]
    for item in candidates:
        if not item:
            continue
        path = Path(item)
        if path.exists() and os.access(path, os.X_OK):
            return str(path)
    raise RuntimeError("未找到 flwr 可执行文件，请先激活 flower 环境")


def _build_client_ids(clients: int) -> List[str]:
    return [f"client_{idx}" for idx in range(clients)]


def _estimate_key_memory_bytes(log_n: int, participants: int) -> float:
    poly_degree = float(2 ** int(log_n))
    per_client_secret_share = poly_degree * 8.0
    shared_key_material = poly_degree * 8.0 * 4.0
    return float(participants) * per_client_secret_share + shared_key_material


def _build_run_config(cfg: RunConfig, run_id: str) -> str:
    items = [
        f'ds="{cfg.dataset}"',
        f'st="{cfg.strategy}"',
        f"mkhe-enabled={'true' if cfg.mode == 'mkhe' else 'false'}",
        f"num-server-rounds={cfg.rounds}",
        f"local-epochs={cfg.local_epochs}",
        f"learning-rate={cfg.learning_rate}",
    ]

    if cfg.mode == "mkhe":
        client_ids = ",".join(_build_client_ids(cfg.clients))
        tag_tokens = [
            "source=gui_demo",
            f"dataset={cfg.dataset}",
            f"strategy={cfg.strategy}",
            f"clients={cfg.clients}",
        ]
        items.extend(
            [
                f'mkhe-backend-url="{cfg.backend_url}"',
                f"mkhe-logN={cfg.log_n}",
                f'mkhe-decrypt-mode="{cfg.decrypt_mode}"',
                f'mkhe-client-ids="{client_ids}"',
                "mkhe-experiment-enable=true",
                "mkhe-experiment-auto-start=true",
                "mkhe-experiment-auto-stop=true",
                f'mkhe-experiment-name="gui-{run_id}"',
                f'mkhe-experiment-description="GUI walkthrough run {run_id}"',
                f'mkhe-experiment-tags="{','.join(tag_tokens)}"',
            ]
        )
    else:
        items.append("mkhe-experiment-enable=false")

    return " ".join(items)


def _backend_get(base_url: str, path: str, timeout: float = 2.0) -> Optional[Any]:
    url = f"{base_url.rstrip('/')}/{path.lstrip('/')}"
    req = url_request.Request(url=url, method="GET")
    try:
        with url_request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
        parsed = json.loads(raw)
        if isinstance(parsed, dict) and "code" in parsed:
            if int(parsed.get("code", -1)) != 0:
                return None
            return parsed.get("data")
        return parsed
    except (url_error.URLError, TimeoutError, ValueError, json.JSONDecodeError):
        return None


def _tail_lines(path: Path, tail: int) -> List[str]:
    if not path.exists():
        return []
    lines: List[str] = []
    with path.open("r", encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            lines.append(line.rstrip("\n"))
    if tail <= 0:
        return lines
    return lines[-tail:]


def _append_stage_line(container: Dict[str, List[str]], stage: str, line: str, max_items: int = 20) -> None:
    if stage not in container:
        return
    bucket = container[stage]
    bucket.append(line)
    if len(bucket) > max_items:
        del bucket[0 : len(bucket) - max_items]


def _parse_run_log(log_text: str) -> Dict[str, Any]:
    lines = log_text.splitlines()

    current_round = 0
    total_rounds = 0
    eval_points: List[Dict[str, float]] = []
    train_metrics_by_round: Dict[int, Dict[str, Any]] = {}
    experiment_id: Optional[str] = None
    error_signals: List[str] = []

    flags = {
        "init": False,
        "train": False,
        "encrypt": False,
        "aggregate": False,
        "decrypt": False,
        "evaluate": False,
        "cleanup": False,
    }

    stage_log_lines: Dict[str, List[str]] = {
        "init": [],
        "train": [],
        "encrypt": [],
        "aggregate": [],
        "decrypt": [],
        "evaluate": [],
        "cleanup": [],
    }

    for line in lines:
        if not experiment_id:
            m_exp = EXPERIMENT_ID_RE.search(line)
            if m_exp:
                experiment_id = m_exp.group(1)

        if "MKHE 系统初始化成功" in line or "/system/init" in line:
            flags["init"] = True
            _append_stage_line(stage_log_lines, "init", line)
        if "cipher/cleanup" in line or "round/advance" in line:
            flags["cleanup"] = True
            _append_stage_line(stage_log_lines, "cleanup", line)

        if "Traceback" in line or "RuntimeError" in line or "RemoteDisconnected" in line:
            error_signals.append(line.strip())

        m_header = ROUND_HEADER_RE.search(line)
        if m_header:
            round_idx = int(m_header.group(1))
            current_round = max(current_round, round_idx)
            flags["train"] = True
            _append_stage_line(stage_log_lines, "train", line)
            if m_header.group(2):
                total_rounds = max(total_rounds, int(m_header.group(2)))

        m_eval = ROUND_EVAL_RE.search(line)
        if m_eval:
            eval_points.append(
                {
                    "round": int(m_eval.group(1)),
                    "accuracy": float(m_eval.group(2)),
                    "loss": float(m_eval.group(3)),
                }
            )
            flags["evaluate"] = True
            _append_stage_line(stage_log_lines, "evaluate", line)

        if "encrypt" in line.lower() or "local_encrypt_ms" in line:
            _append_stage_line(stage_log_lines, "encrypt", line)
        if "/aggregate" in line or "aggregate_ms" in line:
            _append_stage_line(stage_log_lines, "aggregate", line)
        if "/decrypt" in line or "decrypt_ms" in line:
            _append_stage_line(stage_log_lines, "decrypt", line)

        m_train = TRAIN_METRIC_RE.search(line)
        if m_train:
            try:
                payload = ast.literal_eval(m_train.group(1))
            except (SyntaxError, ValueError):
                continue
            if not isinstance(payload, dict):
                continue

            row_round = int(
                payload.get("round")
                or payload.get("server_round")
                or current_round
                or len(train_metrics_by_round) + 1
            )
            payload["round"] = row_round
            train_metrics_by_round[row_round] = payload

            flags["train"] = True
            if float(payload.get("client_encrypt_ms", 0.0)) > 0:
                flags["encrypt"] = True
            if float(payload.get("aggregate_ms", 0.0)) > 0:
                flags["aggregate"] = True
            if float(payload.get("decrypt_ms", 0.0)) > 0:
                flags["decrypt"] = True
            if float(payload.get("mkhe_round_ms", 0.0)) > 0:
                flags["cleanup"] = True
                _append_stage_line(stage_log_lines, "cleanup", line)

    eval_points = sorted(eval_points, key=lambda item: item["round"])
    train_round_metrics = [train_metrics_by_round[k] for k in sorted(train_metrics_by_round.keys())]

    latest_eval = eval_points[-1] if eval_points else None
    latest_train = train_round_metrics[-1] if train_round_metrics else {}

    def _avg(values: List[float]) -> float:
        return mean(values) if values else 0.0

    agg_ms = [float(r.get("aggregate_ms", 0.0)) for r in train_round_metrics]
    decrypt_ms = [float(r.get("decrypt_ms", 0.0)) for r in train_round_metrics]
    encrypt_ms = [float(r.get("client_encrypt_ms", 0.0)) for r in train_round_metrics]
    total_bytes = [float(r.get("total_bytes", 0.0)) for r in train_round_metrics]

    kpis = {
        "final_accuracy": float(latest_eval["accuracy"]) if latest_eval else None,
        "final_loss": float(latest_eval["loss"]) if latest_eval else None,
        "avg_aggregate_ms": _avg(agg_ms),
        "avg_decrypt_ms": _avg(decrypt_ms),
        "avg_encrypt_ms": _avg(encrypt_ms),
        "total_comm_bytes": float(sum(total_bytes)) if total_bytes else 0.0,
        "latest_key_memory_bytes": float(latest_train.get("key_memory_bytes", 0.0)),
        "latest_secure_memory_bytes": float(latest_train.get("secure_memory_bytes", 0.0)),
        "latest_upload_bytes": float(latest_train.get("upload_bytes", 0.0)),
        "latest_download_bytes": float(latest_train.get("download_bytes", 0.0)),
    }

    return {
        "current_round": current_round,
        "total_rounds": total_rounds,
        "eval_points": eval_points,
        "train_round_metrics": train_round_metrics,
        "experiment_id": experiment_id,
        "flags": flags,
        "kpis": kpis,
        "error_signals": error_signals[-5:],
        "stage_log_lines": stage_log_lines,
    }


def _is_replay_log_viable(log_path: Path) -> bool:
    if not log_path.exists() or not log_path.is_file():
        return False

    try:
        text = log_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False

    return bool(
        ROUND_HEADER_RE.search(text)
        or ROUND_EVAL_RE.search(text)
        or TRAIN_METRIC_RE.search(text)
    )


def _compose_flow_steps(
    mode: str,
    running: bool,
    log_flags: Dict[str, bool],
    summary: Optional[Dict[str, Any]],
    force_complete: bool = False,
) -> List[Dict[str, str]]:
    op_counts: Dict[str, int] = {}
    if isinstance(summary, dict):
        for item in summary.get("operation_metrics", []):
            operation = str(item.get("operation", ""))
            count = int(item.get("count", 0))
            if operation:
                op_counts[operation] = count

    done_flags = {
        "init": bool(log_flags.get("init") or op_counts.get("system_init", 0) > 0),
        "train": bool(log_flags.get("train") or op_counts.get("round_secure_aggregate", 0) > 0),
        "encrypt": bool(log_flags.get("encrypt") or op_counts.get("encrypt", 0) > 0),
        "aggregate": bool(
            log_flags.get("aggregate")
            or op_counts.get("aggregate", 0) > 0
            or op_counts.get("round_secure_aggregate", 0) > 0
        ),
        "decrypt": bool(
            log_flags.get("decrypt")
            or op_counts.get("decrypt", 0) > 0
            or op_counts.get("partial_decrypt", 0) > 0
            or op_counts.get("final_decrypt", 0) > 0
        ),
        "evaluate": bool(log_flags.get("evaluate") or op_counts.get("accuracy_eval", 0) > 0),
        "cleanup": bool(
            log_flags.get("cleanup")
            or op_counts.get("cipher_cleanup", 0) > 0
            or op_counts.get("round_advance", 0) > 0
        ),
    }

    steps = [
        {"id": "init", "title": "初始化系统", "desc": "system/init + 参数与参与方注册"},
        {"id": "train", "title": "本地训练", "desc": "客户端并行训练并回传更新"},
        {"id": "encrypt", "title": "加密上传", "desc": "模型更新转为密文 payload"},
        {"id": "aggregate", "title": "密文聚合", "desc": "按策略在服务端执行同态聚合"},
        {"id": "decrypt", "title": "协同解密", "desc": "集中或分布式解密得到全局更新"},
        {"id": "evaluate", "title": "精度评估", "desc": "计算全局模型精度与损失"},
        {"id": "cleanup", "title": "清理与推进", "desc": "清理密文缓存并推进下一轮"},
    ]

    skipped = set()
    if mode == "plaintext":
        skipped.update({"encrypt", "decrypt"})

    pending_order = [s["id"] for s in steps if s["id"] not in skipped and not done_flags[s["id"]]]
    running_step = pending_order[0] if running and pending_order else ""

    rendered: List[Dict[str, str]] = []
    for item in steps:
        sid = item["id"]
        if sid in skipped:
            status = "skipped"
        elif done_flags[sid]:
            status = "done"
        elif sid == running_step:
            status = "running"
        else:
            status = "pending"
        rendered.append({**item, "status": status})

    if force_complete:
        for item in rendered:
            if item["status"] in {"pending", "running"}:
                item["status"] = "done"

    return rendered


def _event_to_line(event: Dict[str, Any]) -> str:
    ts = str(event.get("timestamp", ""))
    op = str(event.get("operation", "unknown"))
    rnd = event.get("round", "-")
    status = str(event.get("status", "unknown"))
    duration = _safe_float(event.get("duration_ms", 0.0), 0.0)
    err = str(event.get("error", "")).strip()
    base = f"[{ts}] op={op} round={rnd} status={status} duration={duration:.2f}ms"
    if err:
        return base + f" err={err}"
    return base


def _collect_stage_events(backend_events: List[Dict[str, Any]], stage_id: str) -> List[str]:
    op_map = {
        "init": {"system_init", "client_register"},
        "train": {"round_secure_aggregate"},
        "encrypt": {"encrypt"},
        "aggregate": {"aggregate", "round_secure_aggregate"},
        "decrypt": {"decrypt", "partial_decrypt", "final_decrypt"},
        "evaluate": {"federated_evaluate", "accuracy_eval"},
        "cleanup": {"cipher_cleanup", "round_advance"},
    }
    allowed = op_map.get(stage_id, set())
    lines: List[str] = []
    for event in backend_events:
        op = str(event.get("operation", ""))
        if op in allowed:
            lines.append(_event_to_line(event))
    return lines[:15]


def _build_stage_details(
    mode: str,
    cfg: RunConfig,
    parsed: Dict[str, Any],
    backend_events: List[Dict[str, Any]],
    backend_system_status: Optional[Dict[str, Any]],
    is_replay: bool = False,
) -> Dict[str, Dict[str, Any]]:
    train_rows: List[Dict[str, Any]] = list(parsed.get("train_round_metrics", []))
    eval_points: List[Dict[str, Any]] = list(parsed.get("eval_points", []))
    stage_log_lines: Dict[str, List[str]] = dict(parsed.get("stage_log_lines", {}))

    latest_train = train_rows[-1] if train_rows else {}
    latest_eval = eval_points[-1] if eval_points else {}
    kpis = dict(parsed.get("kpis", {}))

    latest_upload_raw = latest_train.get("upload_bytes")
    has_latest_upload = latest_upload_raw is not None and str(latest_upload_raw).strip() != ""

    def _metric(name: str, value: object) -> Dict[str, str]:
        return {"name": name, "value": str(value)}

    def _fmt_ms(value: object) -> str:
        return f"{_safe_float(value, 0.0):.2f} ms"

    def _fmt_mb(value: object) -> str:
        return f"{_safe_float(value, 0.0) / (1024 * 1024):.3f} MB"

    total_rounds = _safe_int(parsed.get("total_rounds", cfg.rounds), cfg.rounds)
    current_round = _safe_int(parsed.get("current_round", 0), 0)

    registered_ids = []
    slots = int(2 ** (cfg.log_n - 1))
    if isinstance(backend_system_status, dict):
        registered_ids = list(backend_system_status.get("registered_ids", []))
        if backend_system_status.get("slots"):
            slots = _safe_int(backend_system_status.get("slots"), slots)

    details: Dict[str, Dict[str, Any]] = {
        "init": {
            "title": "初始化系统",
            "metrics": [
                _metric("dataset", cfg.dataset),
                _metric("strategy", cfg.strategy),
                _metric("participants", cfg.clients),
                _metric("logN", cfg.log_n),
                _metric("slots", slots),
                _metric("registered", len(registered_ids) if registered_ids else cfg.clients),
            ],
        },
        "train": {
            "title": "本地训练",
            "metrics": [
                _metric("round", f"{current_round}/{total_rounds}"),
                _metric("avg_train_loss", f"{_safe_float(latest_train.get('avg_train_loss', 0.0), 0.0):.6f}"),
                _metric("client_train_ms", _fmt_ms(latest_train.get("client_train_ms", 0.0))),
                _metric("participant_count", _safe_int(latest_train.get("participant_count", cfg.clients), cfg.clients)),
            ],
        },
        "encrypt": {
            "title": "加密上传",
            "metrics": [
                _metric("client_encrypt_ms", _fmt_ms(latest_train.get("client_encrypt_ms", 0.0))),
                _metric(
                    "encrypt_total_ms(est)",
                    _fmt_ms(
                        _safe_float(latest_train.get("client_encrypt_ms", 0.0), 0.0)
                        * float(_safe_int(latest_train.get("participant_count", cfg.clients), cfg.clients))
                    ),
                ),
                _metric(
                    "upload_bytes(recorded)",
                    _fmt_mb(latest_upload_raw) if has_latest_upload else "N/A (not recorded)",
                ),
                _metric("input_cipher_count", _safe_int(latest_train.get("input_cipher_count", 0), 0)),
            ],
        },
        "aggregate": {
            "title": "密文聚合",
            "metrics": [
                _metric("aggregate_ms", _fmt_ms(latest_train.get("aggregate_ms", 0.0))),
                _metric("encrypted_compute_ms", _fmt_ms(latest_train.get("encrypted_compute_ms", 0.0))),
                _metric("output_cipher_count", _safe_int(latest_train.get("output_cipher_count", 0), 0)),
            ],
        },
        "decrypt": {
            "title": "协同解密",
            "metrics": [
                _metric("decrypt_mode", cfg.decrypt_mode),
                _metric("decrypt_ms", _fmt_ms(latest_train.get("decrypt_ms", 0.0))),
                _metric("partial_calls", _safe_int(latest_train.get("partial_decrypt_calls", 0), 0)),
                _metric("key_memory_bytes", _fmt_mb(latest_train.get("key_memory_bytes", 0.0))),
            ],
        },
        "evaluate": {
            "title": "评估模型结果",
            "metrics": [
                _metric("final_accuracy", f"{_safe_float(latest_eval.get('accuracy'), 0.0):.6f}" if latest_eval else "-"),
                _metric("final_loss", f"{_safe_float(latest_eval.get('loss'), 0.0):.6f}" if latest_eval else "-"),
                _metric("current_round", f"{current_round}/{total_rounds}"),
                _metric("participant_count", _safe_int(latest_train.get("participant_count", cfg.clients), cfg.clients)),
            ],
        },
        "cleanup": {
            "title": "清理密文与轮次推进",
            "metrics": [
                _metric("mkhe_round_ms", _fmt_ms(latest_train.get("mkhe_round_ms", 0.0))),
                _metric("latest_upload_bytes", _fmt_mb(kpis.get("latest_upload_bytes", 0.0))),
                _metric("latest_download_bytes", _fmt_mb(kpis.get("latest_download_bytes", 0.0))),
                _metric("total_comm_bytes", _fmt_mb(kpis.get("total_comm_bytes", 0.0))),
            ],
        },
    }

    if mode == "plaintext":
        details["encrypt"]["metrics"] = [_metric("note", "plaintext 模式跳过加密")]
        details["decrypt"]["metrics"] = [_metric("note", "plaintext 模式跳过解密")]
        details["cleanup"]["metrics"] = [_metric("note", "plaintext 模式无密文清理，仅推进轮次")]

    for sid, entry in details.items():
        backend_lines = _collect_stage_events(backend_events, sid)
        log_lines = list(stage_log_lines.get(sid, []))
        raw_lines = backend_lines if backend_lines else log_lines
        if is_replay and not raw_lines:
            raw_lines = [
                f"[history] 阶段 {sid} 的原始事件未在日志中保留，已依据历史轮次与聚合指标回放完整流程。"
            ]
        entry["raw_events"] = raw_lines[:18]

    return details


def _build_round_stage_details(
    mode: str,
    cfg: RunConfig,
    parsed: Dict[str, Any],
) -> List[Dict[str, Any]]:
    train_rows: List[Dict[str, Any]] = list(parsed.get("train_round_metrics", []))
    eval_points: List[Dict[str, Any]] = list(parsed.get("eval_points", []))

    if not train_rows and not eval_points:
        return []

    def _metric(name: str, value: object) -> Dict[str, str]:
        return {"name": name, "value": str(value)}

    def _fmt_ms(value: object) -> str:
        return f"{_safe_float(value, 0.0):.2f} ms"

    def _fmt_mb(value: object) -> str:
        return f"{_safe_float(value, 0.0) / (1024 * 1024):.3f} MB"

    train_by_round: Dict[int, Dict[str, Any]] = {}
    for row in train_rows:
        round_id = _safe_int(row.get("round", 0), 0)
        train_by_round[round_id] = row

    eval_by_round: Dict[int, Dict[str, Any]] = {}
    for item in eval_points:
        round_id = _safe_int(item.get("round", 0), 0)
        eval_by_round[round_id] = item

    rounds = sorted(set(train_by_round.keys()) | set(eval_by_round.keys()))
    total_rounds = _safe_int(parsed.get("total_rounds", cfg.rounds), cfg.rounds)

    snapshots: List[Dict[str, Any]] = []
    for round_id in rounds:
        row = dict(train_by_round.get(round_id, {}))
        eval_row = dict(eval_by_round.get(round_id, {}))

        participant_raw = row.get("participant_count")
        has_participants = participant_raw is not None and str(participant_raw).strip() != ""
        participants = max(1, _safe_int(participant_raw, cfg.clients))
        encrypt_avg_ms = _safe_float(row.get("client_encrypt_ms", 0.0), 0.0)
        encrypt_total_ms = encrypt_avg_ms * float(participants)
        aggregate_ms = _safe_float(row.get("aggregate_ms", 0.0), 0.0)
        decrypt_ms = _safe_float(row.get("decrypt_ms", 0.0), 0.0)
        partial_decrypt_ms = _safe_float(row.get("partial_decrypt_ms", 0.0), 0.0)
        final_decrypt_ms = _safe_float(row.get("final_decrypt_ms", 0.0), 0.0)
        mkhe_round_ms = _safe_float(row.get("mkhe_round_ms", 0.0), 0.0)
        encrypted_compute_ms = _safe_float(
            row.get("encrypted_compute_ms", aggregate_ms + decrypt_ms),
            aggregate_ms + decrypt_ms,
        )
        upload_raw = row.get("upload_bytes")
        has_upload_bytes = upload_raw is not None and str(upload_raw).strip() != ""
        upload_bytes = _safe_float(upload_raw, 0.0) if has_upload_bytes else 0.0
        download_bytes = _safe_float(row.get("download_bytes", 0.0), 0.0)
        total_bytes = _safe_float(row.get("total_bytes", upload_bytes + download_bytes), upload_bytes + download_bytes)
        secure_memory_bytes = _safe_float(row.get("secure_memory_bytes", 0.0), 0.0)

        upload_per_client_est_bytes: Optional[float] = None
        if has_upload_bytes and has_participants and participants > 0:
            upload_per_client_est_bytes = upload_bytes / float(participants)

        secure_ratio_pct = 0.0
        if mkhe_round_ms > 0:
            secure_ratio_pct = encrypted_compute_ms / mkhe_round_ms * 100.0

        accuracy = None
        loss = None
        if eval_row:
            accuracy = _safe_float(eval_row.get("accuracy"), 0.0)
            loss = _safe_float(eval_row.get("loss"), 0.0)

        statuses: Dict[str, str] = {
            "init": "done",
            "train": "pending",
            "encrypt": "pending",
            "aggregate": "pending",
            "decrypt": "pending",
            "evaluate": "pending",
            "cleanup": "pending",
        }

        if row:
            statuses["train"] = "done"
            statuses["aggregate"] = "done" if aggregate_ms > 0 else "pending"
            statuses["cleanup"] = "done" if mkhe_round_ms > 0 else "pending"
            if mode == "plaintext":
                statuses["encrypt"] = "skipped"
                statuses["decrypt"] = "skipped"
            else:
                statuses["encrypt"] = "done" if encrypt_avg_ms > 0 else "pending"
                statuses["decrypt"] = "done" if decrypt_ms > 0 else "pending"
        elif mode == "plaintext":
            statuses["encrypt"] = "skipped"
            statuses["decrypt"] = "skipped"

        if eval_row:
            statuses["evaluate"] = "done"

        flow_steps = [
            {
                "id": "init",
                "title": "初始化系统",
                "desc": "system/init + 参数与参与方注册",
                "status": statuses["init"],
            },
            {
                "id": "train",
                "title": "本地训练",
                "desc": "客户端并行训练并回传更新",
                "status": statuses["train"],
            },
            {
                "id": "encrypt",
                "title": "加密上传",
                "desc": "模型更新转为密文 payload",
                "status": statuses["encrypt"],
            },
            {
                "id": "aggregate",
                "title": "密文聚合",
                "desc": "按策略在服务端执行同态聚合",
                "status": statuses["aggregate"],
            },
            {
                "id": "decrypt",
                "title": "协同解密",
                "desc": "集中或分布式解密得到全局更新",
                "status": statuses["decrypt"],
            },
            {
                "id": "evaluate",
                "title": "精度评估",
                "desc": "计算全局模型精度与损失",
                "status": statuses["evaluate"],
            },
            {
                "id": "cleanup",
                "title": "清理与推进",
                "desc": "清理密文缓存并推进下一轮",
                "status": statuses["cleanup"],
            },
        ]

        stage_details = {
            "init": {
                "title": "初始化系统",
                "metrics": [
                    _metric("round", f"R{round_id}"),
                    _metric("dataset", cfg.dataset),
                    _metric("strategy", cfg.strategy),
                    _metric("participants", participants),
                    _metric("logN", cfg.log_n),
                ],
                "raw_events": [
                    f"[round={round_id}] dataset={cfg.dataset}, strategy={cfg.strategy}, participants={participants}, logN={cfg.log_n}"
                ],
            },
            "train": {
                "title": "本地训练",
                "metrics": [
                    _metric("avg_train_loss", f"{_safe_float(row.get('avg_train_loss', 0.0), 0.0):.6f}"),
                    _metric("client_train_ms", _fmt_ms(row.get("client_train_ms", 0.0))),
                    _metric("participant_count", participants),
                    _metric("strategy_applied", _safe_int(row.get("strategy_applied", 0), 0)),
                ],
                "raw_events": [
                    f"[round={round_id}] train_loss={_safe_float(row.get('avg_train_loss', 0.0), 0.0):.6f}, client_train_ms={_safe_float(row.get('client_train_ms', 0.0), 0.0):.2f}"
                ],
            },
            "encrypt": {
                "title": "加密上传",
                "metrics": [
                    _metric("client_encrypt_ms(avg)", _fmt_ms(encrypt_avg_ms)),
                    _metric("encrypt_total_ms(est)", _fmt_ms(encrypt_total_ms)),
                    _metric(
                        "upload_bytes(recorded)",
                        _fmt_mb(upload_bytes) if has_upload_bytes else "N/A (not recorded)",
                    ),
                    _metric(
                        "upload_per_client(est)",
                        _fmt_mb(upload_per_client_est_bytes)
                        if upload_per_client_est_bytes is not None
                        else "N/A (insufficient records)",
                    ),
                ],
                "raw_events": [
                    (
                        f"[round={round_id}] encrypt_avg_ms={encrypt_avg_ms:.2f}, participants={participants}, "
                        f"encrypt_total_est_ms={encrypt_total_ms:.2f}, upload_mb={upload_bytes/(1024*1024):.3f}"
                        if has_upload_bytes
                        else f"[round={round_id}] encrypt_avg_ms={encrypt_avg_ms:.2f}, participants={participants}, upload_bytes=N/A"
                    ),
                    (
                        f"[round={round_id}] source=train_round_metrics.upload_bytes, derived=upload_per_client(est)"
                        if has_upload_bytes and upload_per_client_est_bytes is not None
                        else f"[round={round_id}] source=train_round_metrics.upload_bytes missing, skip upload_per_client(est)"
                    ),
                ],
            },
            "aggregate": {
                "title": "密文聚合",
                "metrics": [
                    _metric("aggregate_ms", _fmt_ms(aggregate_ms)),
                    _metric("encrypted_compute_ms", _fmt_ms(encrypted_compute_ms)),
                    _metric("input_cipher_count", _safe_int(row.get("input_cipher_count", 0), 0)),
                    _metric("output_cipher_count", _safe_int(row.get("output_cipher_count", 0), 0)),
                ],
                "raw_events": [
                    f"[round={round_id}] aggregate_ms={aggregate_ms:.2f}, encrypted_compute_ms={encrypted_compute_ms:.2f}, ciphers={_safe_int(row.get('input_cipher_count', 0), 0)}->{_safe_int(row.get('output_cipher_count', 0), 0)}"
                ],
            },
            "decrypt": {
                "title": "协同解密",
                "metrics": [
                    _metric("decrypt_ms(total)", _fmt_ms(decrypt_ms)),
                    _metric("partial_decrypt_ms", _fmt_ms(partial_decrypt_ms)),
                    _metric("final_decrypt_ms", _fmt_ms(final_decrypt_ms)),
                    _metric("partial_calls", _safe_int(row.get("partial_decrypt_calls", 0), 0)),
                ],
                "raw_events": [
                    f"[round={round_id}] decrypt_total_ms={decrypt_ms:.2f}, partial_ms={partial_decrypt_ms:.2f}, final_ms={final_decrypt_ms:.2f}"
                ],
            },
            "evaluate": {
                "title": "精度评估",
                "metrics": [
                    _metric("accuracy", f"{accuracy:.6f}" if accuracy is not None else "-"),
                    _metric("loss", f"{loss:.6f}" if loss is not None else "-"),
                    _metric("round", f"{round_id}/{total_rounds}"),
                    _metric("secure_ratio", f"{secure_ratio_pct:.2f}%"),
                ],
                "raw_events": [
                    f"[round={round_id}] accuracy={accuracy:.6f} loss={loss:.6f}" if accuracy is not None and loss is not None else f"[round={round_id}] 暂无评估结果"
                ],
            },
            "cleanup": {
                "title": "清理与推进",
                "metrics": [
                    _metric("mkhe_round_ms", _fmt_ms(mkhe_round_ms)),
                    _metric("total_comm", _fmt_mb(total_bytes)),
                    _metric("secure_memory", _fmt_mb(secure_memory_bytes)),
                    _metric("secure_phase_ratio", f"{secure_ratio_pct:.2f}%"),
                ],
                "raw_events": [
                    f"[round={round_id}] mkhe_round_ms={mkhe_round_ms:.2f}, total_comm_mb={total_bytes/(1024*1024):.3f}, secure_memory_mb={secure_memory_bytes/(1024*1024):.3f}"
                ],
            },
        }

        if mode == "plaintext":
            stage_details["encrypt"]["metrics"] = [_metric("note", "plaintext 模式跳过加密")]
            stage_details["decrypt"]["metrics"] = [_metric("note", "plaintext 模式跳过解密")]
            stage_details["cleanup"]["metrics"] = [
                _metric("note", "plaintext 模式无密文清理，仅推进轮次"),
                _metric("round", f"{round_id}/{total_rounds}"),
            ]

        snapshots.append(
            {
                "round": round_id,
                "label": f"R{round_id}",
                "summary": {
                    "accuracy": accuracy,
                    "loss": loss,
                    "encrypt_total_ms_est": encrypt_total_ms,
                    "aggregate_ms": aggregate_ms,
                    "decrypt_ms": decrypt_ms,
                    "total_comm_mb": total_bytes / (1024 * 1024),
                    "secure_ratio_pct": secure_ratio_pct,
                },
                "flow_steps": flow_steps,
                "stage_details": stage_details,
            }
        )

    return snapshots


def _run_snapshot(run: DemoRun) -> Dict[str, Any]:
    return {
        "run_id": run.run_id,
        "created_at": run.created_at,
        "federation": run.federation,
        "command": " ".join(shlex.quote(token) for token in run.command),
        "run_config": run.run_config,
        "log_path": str(run.log_path),
        "out_dir": str(run.out_dir),
        "config": {
            "dataset": run.config.dataset,
            "strategy": run.config.strategy,
            "clients": run.config.clients,
            "mode": run.config.mode,
            "rounds": run.config.rounds,
            "local_epochs": run.config.local_epochs,
            "learning_rate": run.config.learning_rate,
            "decrypt_mode": run.config.decrypt_mode,
            "log_n": run.config.log_n,
            "backend_url": run.config.backend_url,
        },
        "experiment_id": run.experiment_id,
    }


def _replay_snapshot(replay: ReplaySource) -> Dict[str, Any]:
    return {
        "run_id": replay.source_id,
        "created_at": replay.created_at,
        "federation": "replay",
        "command": replay.command,
        "run_config": replay.run_config,
        "log_path": str(replay.log_path),
        "out_dir": str(replay.source_path),
        "replay_source": {
            "kind": replay.source_kind,
            "path": str(replay.source_path.relative_to(PROJECT_ROOT)),
            "label": replay.label,
            "note": replay.note,
        },
        "config": {
            "dataset": replay.config.dataset,
            "strategy": replay.config.strategy,
            "clients": replay.config.clients,
            "mode": replay.config.mode,
            "rounds": replay.config.rounds,
            "local_epochs": replay.config.local_epochs,
            "learning_rate": replay.config.learning_rate,
            "decrypt_mode": replay.config.decrypt_mode,
            "log_n": replay.config.log_n,
            "backend_url": replay.config.backend_url,
        },
        "experiment_id": replay.experiment_id,
    }


def _start_run(cfg: RunConfig) -> DemoRun:
    flwr_exec = _resolve_flwr_exec()
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = RUN_ROOT / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    run_config = _build_run_config(cfg, run_id)
    federation = f"local-simulation-{cfg.clients}"
    command = [flwr_exec, "run", ".", federation, "--run-config", run_config]

    log_path = out_dir / "flwr_run.log"
    log_file = log_path.open("w", encoding="utf-8", buffering=1)

    env = os.environ.copy()
    env["MKHE_BACKEND_URL"] = cfg.backend_url
    flwr_bin_dir = str(Path(flwr_exec).resolve().parent)
    env["PATH"] = flwr_bin_dir + os.pathsep + env.get("PATH", "")
    process = subprocess.Popen(
        command,
        cwd=str(PROJECT_ROOT),
        stdout=log_file,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        env=env,
    )

    manifest = {
        "run_id": run_id,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "federation": federation,
        "command": command,
        "run_config": run_config,
        "config": {
            "dataset": cfg.dataset,
            "strategy": cfg.strategy,
            "clients": cfg.clients,
            "mode": cfg.mode,
            "rounds": cfg.rounds,
            "local_epochs": cfg.local_epochs,
            "learning_rate": cfg.learning_rate,
            "decrypt_mode": cfg.decrypt_mode,
            "log_n": cfg.log_n,
            "backend_url": cfg.backend_url,
        },
        "log_path": str(log_path),
    }
    (out_dir / "run_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return DemoRun(
        run_id=run_id,
        created_at=manifest["created_at"],
        config=cfg,
        federation=federation,
        run_config=run_config,
        command=command,
        log_path=log_path,
        out_dir=out_dir,
        process=process,
        log_file=log_file,
    )


def _stop_run(run: DemoRun) -> Dict[str, Any]:
    if run.process.poll() is not None:
        return {"stopped": False, "message": "当前任务已经结束"}

    run.process.terminate()
    try:
        run.process.wait(timeout=12)
    except subprocess.TimeoutExpired:
        run.process.kill()
        run.process.wait(timeout=5)

    return {
        "stopped": True,
        "message": "已停止当前运行",
        "return_code": run.process.poll(),
    }


def _resolve_allowed_dir(path_str: str) -> Path:
    if not path_str.strip():
        raise ValueError("path 不能为空")

    candidate = Path(path_str)
    if not candidate.is_absolute():
        candidate = (PROJECT_ROOT / candidate).resolve()
    else:
        candidate = candidate.resolve()

    if not candidate.exists() or not candidate.is_dir():
        raise ValueError("指定目录不存在")

    roots = [OUTPUTS_GUI_ROOT.resolve(), OUTPUTS_RESULT_ROOT.resolve()]
    if not any(str(candidate).startswith(str(root)) for root in roots):
        raise ValueError("仅允许选择 outputs/gui_demo 或 outputs/result 下的目录")

    return candidate


def _load_replay_from_gui_dir(source_dir: Path) -> Optional[ReplaySource]:
    log_path = source_dir / "flwr_run.log"
    if not log_path.exists():
        return None

    manifest_path = source_dir / "run_manifest.json"
    manifest: Dict[str, Any] = {}
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (ValueError, json.JSONDecodeError):
            manifest = {}

    cfg = _config_from_mapping(manifest.get("config", {}))
    if cfg.mode != "mkhe":
        return None
    if not _is_replay_log_viable(log_path):
        return None

    run_config = str(manifest.get("run_config", ""))
    command = manifest.get("command", [])
    if isinstance(command, list):
        command_text = " ".join(str(x) for x in command)
    else:
        command_text = str(command)

    created_at = str(manifest.get("created_at", ""))
    if not created_at:
        created_at = datetime.fromtimestamp(source_dir.stat().st_mtime).isoformat(timespec="seconds")

    source_id = str(manifest.get("run_id") or source_dir.name)
    label = f"GUI Run {source_id} | {cfg.mode}/{cfg.dataset}/{cfg.strategy}/{cfg.clients}"
    choice_id = f"gui::{source_dir.relative_to(PROJECT_ROOT)}"

    return ReplaySource(
        source_id=source_id,
        source_kind="gui_demo",
        source_path=source_dir,
        label=label,
        note="直接回放 gui_demo 单次运行日志",
        created_at=created_at,
        config=cfg,
        run_config=run_config,
        command=command_text or "replay://gui_demo",
        log_path=log_path,
        choice_id=choice_id,
    )


def _load_replays_from_matrix_dir(source_dir: Path) -> List[ReplaySource]:
    status_csv = source_dir / "run_status.csv"
    if not status_csv.exists():
        return []

    mkhe_rows: List[Dict[str, str]] = []

    with status_csv.open("r", encoding="utf-8", errors="ignore", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            if str(row.get("exit_code", "")).strip() != "0":
                continue
            if str(row.get("mode", "")).strip().lower() != "mkhe":
                continue
            log_raw = str(row.get("log_path", "")).strip()
            if not log_raw:
                continue
            mkhe_rows.append(row)

    if not mkhe_rows:
        return []

    mkhe_rows.sort(key=lambda item: _safe_int(item.get("index", -1), -1), reverse=True)

    replays: List[ReplaySource] = []
    rel_dir = str(source_dir.relative_to(PROJECT_ROOT))
    for row in mkhe_rows:
        log_raw = str(row.get("log_path", "")).strip()
        candidate = Path(log_raw)
        if not candidate.is_absolute():
            candidate = (PROJECT_ROOT / candidate).resolve()
        if not candidate.exists() or not candidate.is_file():
            continue
        if not _is_replay_log_viable(candidate):
            continue

        row_idx = _safe_int(row.get("index", -1), -1)
        cfg = _config_from_mapping(
            {
                "dataset": row.get("dataset", "mnist"),
                "strategy": row.get("strategy", "weighted_average"),
                "clients": row.get("clients", 10),
                "mode": row.get("mode", "mkhe"),
                "rounds": row.get("final_round", 12),
                "local_epochs": 2,
                "learning_rate": 0.005,
                "decrypt_mode": "distributed",
                "log_n": 14,
                "backend_url": DEFAULT_BACKEND_URL,
            }
        )

        created_at = datetime.fromtimestamp(candidate.stat().st_mtime).isoformat(timespec="seconds")
        label = (
            f"Matrix {source_dir.name} | #{row_idx} | "
            f"{cfg.mode}/{cfg.dataset}/{cfg.strategy}/{cfg.clients}"
        )
        note = "来自 run_status.csv 的 mkhe 成功记录"
        source_id = f"matrix-{source_dir.name}-{row_idx}"
        choice_id = f"matrix::{rel_dir}::idx={row_idx}"

        replays.append(
            ReplaySource(
                source_id=source_id,
                source_kind="matrix_dir",
                source_path=source_dir,
                label=label,
                note=note,
                created_at=created_at,
                config=cfg,
                run_config="replay-from-run_status",
                command=f"replay://{candidate}",
                log_path=candidate,
                choice_id=choice_id,
            )
        )

    return replays


def _load_replay_from_matrix_dir(source_dir: Path) -> Optional[ReplaySource]:
    replays = _load_replays_from_matrix_dir(source_dir)
    if not replays:
        return None
    return replays[0]


def _load_replay_source(source_dir: Path) -> ReplaySource:
    replay = _load_replay_from_gui_dir(source_dir)
    if replay is not None:
        return replay

    replay = _load_replay_from_matrix_dir(source_dir)
    if replay is not None:
        return replay

    raise ValueError("该目录不支持回放（需包含 flwr_run.log 或 run_status.csv）")


def _discover_replay_sources() -> List[ReplaySource]:
    sources: List[ReplaySource] = []

    if OUTPUTS_GUI_ROOT.exists():
        for child in OUTPUTS_GUI_ROOT.rglob("*"):
            if not child.is_dir() or not (child / "flwr_run.log").exists():
                continue
            replay = _load_replay_from_gui_dir(child)
            if replay is not None:
                sources.append(replay)

    if OUTPUTS_RESULT_ROOT.exists():
        for child in OUTPUTS_RESULT_ROOT.rglob("*"):
            if not child.is_dir() or not (child / "run_status.csv").exists():
                continue
            sources.extend(_load_replays_from_matrix_dir(child))

    sources.sort(key=lambda item: str(item.created_at), reverse=True)
    return sources


def _find_replay_source_by_choice_id(choice_id: str) -> Optional[ReplaySource]:
    target = choice_id.strip()
    if not target:
        return None

    for replay in _discover_replay_sources():
        rid = replay.choice_id or replay.source_id
        if rid == target:
            return replay
    return None


def _discover_replay_candidates() -> List[Dict[str, Any]]:
    candidates: List[Dict[str, Any]] = []

    for replay in _discover_replay_sources():
        choice_id = replay.choice_id or replay.source_id
        try:
            rel_log = str(replay.log_path.relative_to(PROJECT_ROOT))
        except ValueError:
            rel_log = str(replay.log_path)

        candidates.append(
            {
                "id": choice_id,
                "path": str(replay.source_path.relative_to(PROJECT_ROOT)),
                "log_path": rel_log,
                "kind": replay.source_kind,
                "label": replay.label,
                "note": replay.note,
                "created_at": replay.created_at,
            }
        )

    return candidates[:120]


def _collect_backend_context(
    mode: str,
    backend_url: str,
    experiment_id: Optional[str],
) -> Dict[str, Any]:
    backend_summary = None
    backend_events: List[Dict[str, Any]] = []
    backend_system_status = None
    resolved_experiment_id = experiment_id

    if mode == "mkhe":
        backend_system_status = _backend_get(backend_url, "/system/status")

        if resolved_experiment_id:
            backend_summary = _backend_get(
                backend_url,
                f"/experiments/{resolved_experiment_id}/summary",
            )
            events_resp = _backend_get(
                backend_url,
                f"/experiments/{resolved_experiment_id}/events?limit=15",
            )
            if isinstance(events_resp, dict):
                backend_events = list(events_resp.get("events", []))
        else:
            active_summary = _backend_get(backend_url, "/experiments/active")
            if isinstance(active_summary, dict) and active_summary.get("active"):
                backend_summary = active_summary
                resolved_experiment_id = str(active_summary.get("experiment_id", "") or "")
                if resolved_experiment_id:
                    events_resp = _backend_get(
                        backend_url,
                        f"/experiments/{resolved_experiment_id}/events?limit=15",
                    )
                    if isinstance(events_resp, dict):
                        backend_events = list(events_resp.get("events", []))

    return {
        "experiment_id": resolved_experiment_id,
        "summary": backend_summary,
        "events": backend_events,
        "system_status": backend_system_status,
    }


def _build_status_payload(
    cfg: RunConfig,
    run_snapshot: Dict[str, Any],
    state: str,
    running: bool,
    return_code: Optional[int],
    parsed: Dict[str, Any],
    backend_ctx: Dict[str, Any],
) -> Dict[str, Any]:
    backend_summary = backend_ctx.get("summary")
    backend_events = list(backend_ctx.get("events") or [])
    backend_system_status = backend_ctx.get("system_status")

    parsed_flags = dict(parsed.get("flags", {}))
    has_history_evidence = bool(
        _safe_int(parsed.get("current_round", 0), 0) > 0
        or parsed.get("eval_points")
        or parsed.get("train_round_metrics")
        or any(bool(v) for v in parsed_flags.values())
    )
    force_complete = (not running) and state in {"replay", "finished"} and has_history_evidence

    flow_steps = _compose_flow_steps(
        mode=cfg.mode,
        running=running,
        log_flags=parsed_flags,
        summary=backend_summary,
        force_complete=force_complete,
    )

    progress_current = _safe_int(parsed.get("current_round", 0), 0)
    progress_total = _safe_int(parsed.get("total_rounds", cfg.rounds), cfg.rounds)
    if progress_total <= 0:
        progress_total = cfg.rounds
    completion = min(1.0, float(progress_current) / float(progress_total)) if progress_total > 0 else 0.0

    key_memory_est = _estimate_key_memory_bytes(cfg.log_n, cfg.clients)
    registered_ids: List[str] = []
    slots = int(2 ** (cfg.log_n - 1))
    current_backend_round = None
    if isinstance(backend_system_status, dict):
        registered_ids = list(backend_system_status.get("registered_ids", []))
        if backend_system_status.get("slots"):
            slots = _safe_int(backend_system_status.get("slots"), slots)
        if backend_system_status.get("current_round") is not None:
            current_backend_round = _safe_int(backend_system_status.get("current_round"), 0)

    key_panel = {
        "mode": cfg.mode,
        "decrypt_mode": cfg.decrypt_mode,
        "log_n": cfg.log_n,
        "slots": slots,
        "participants": cfg.clients,
        "registered_ids": registered_ids if registered_ids else _build_client_ids(cfg.clients),
        "estimated_key_memory_bytes": key_memory_est,
        "latest_key_memory_bytes": _safe_float(parsed.get("kpis", {}).get("latest_key_memory_bytes", 0.0), 0.0),
        "latest_secure_memory_bytes": _safe_float(parsed.get("kpis", {}).get("latest_secure_memory_bytes", 0.0), 0.0),
    }

    stage_details = _build_stage_details(
        mode=cfg.mode,
        cfg=cfg,
        parsed=parsed,
        backend_events=backend_events,
        backend_system_status=backend_system_status,
        is_replay=(state == "replay"),
    )
    round_stage_details = _build_round_stage_details(
        mode=cfg.mode,
        cfg=cfg,
        parsed=parsed,
    )

    return {
        "ok": True,
        "running": running,
        "state": state,
        "return_code": return_code,
        "run": run_snapshot,
        "progress": {
            "current_round": progress_current,
            "total_rounds": progress_total,
            "completion": completion,
            "backend_current_round": current_backend_round,
        },
        "flow_steps": flow_steps,
        "kpis": parsed.get("kpis", {}),
        "eval_points": parsed.get("eval_points", []),
        "train_round_metrics": parsed.get("train_round_metrics", []),
        "key_management": key_panel,
        "stage_details": stage_details,
        "round_stage_details": round_stage_details,
        "experiment_id": backend_ctx.get("experiment_id"),
        "experiment_summary": backend_summary,
        "experiment_events": backend_events,
        "backend_system_status": backend_system_status,
        "error_signals": parsed.get("error_signals", []),
    }


@app.route("/")
def index() -> str:
    return render_template("index.html")


@app.get("/api/options")
def options() -> Any:
    return jsonify(
        {
            "datasets": DATASETS,
            "strategies": STRATEGIES,
            "clients": CLIENT_OPTIONS,
            "modes": MODES,
            "decrypt_modes": DECRYPT_MODES,
            "log_n": LOGN_OPTIONS,
            "defaults": {
                "dataset": "mnist",
                "strategy": "weighted_average",
                "clients": 10,
                "mode": "mkhe",
                "rounds": 12,
                "local_epochs": 2,
                "learning_rate": 0.005,
                "decrypt_mode": "distributed",
                "log_n": 14,
                "backend_url": DEFAULT_BACKEND_URL,
            },
        }
    )


@app.get("/api/replay/candidates")
def replay_candidates() -> Any:
    candidates = _discover_replay_candidates()
    with REPLAY_LOCK:
        active = ACTIVE_REPLAY
    active_id = ""
    active_path = ""
    if active is not None:
        active_id = active.choice_id or active.source_id
        active_path = str(active.source_path.relative_to(PROJECT_ROOT))

    return jsonify({"ok": True, "active_id": active_id, "active_path": active_path, "items": candidates})


@app.post("/api/replay/select")
def replay_select() -> Any:
    global ACTIVE_REPLAY

    payload = flask_request.get_json(silent=True) or {}
    choice_id = str(payload.get("id", "")).strip()
    path_raw = str(payload.get("path", "")).strip()

    try:
        if choice_id:
            replay = _find_replay_source_by_choice_id(choice_id)
            if replay is None:
                raise ValueError("所选回放记录不存在或已失效，请刷新列表后重试")
            source_dir = replay.source_path
        else:
            source_dir = _resolve_allowed_dir(path_raw)
            replay = _load_replay_source(source_dir)
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400

    with RUN_LOCK:
        if ACTIVE_RUN is not None and ACTIVE_RUN.process.poll() is None:
            return jsonify({"ok": False, "error": "有运行中的任务，无法切换回放模式"}), 409

    with REPLAY_LOCK:
        ACTIVE_REPLAY = replay

    return jsonify(
        {
            "ok": True,
            "message": "回放源已加载",
            "replay": {
                "id": replay.choice_id or replay.source_id,
                "path": str(source_dir.relative_to(PROJECT_ROOT)),
                "log_path": str(replay.log_path.relative_to(PROJECT_ROOT)),
                "label": replay.label,
                "kind": replay.source_kind,
                "note": replay.note,
            },
        }
    )


@app.post("/api/replay/clear")
def replay_clear() -> Any:
    global ACTIVE_REPLAY
    with REPLAY_LOCK:
        ACTIVE_REPLAY = None
    return jsonify({"ok": True, "message": "已退出回放模式"})


@app.post("/api/runs/start")
def start_run() -> Any:
    global ACTIVE_RUN, ACTIVE_REPLAY

    payload = flask_request.get_json(silent=True) or {}
    try:
        cfg = _validate_payload(payload)
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400

    with RUN_LOCK:
        if ACTIVE_RUN is not None and ACTIVE_RUN.process.poll() is None:
            return jsonify({"ok": False, "error": "已有任务在运行，请先停止"}), 409

        if ACTIVE_RUN is not None and ACTIVE_RUN.log_file:
            try:
                ACTIVE_RUN.log_file.flush()
                ACTIVE_RUN.log_file.close()
            except Exception:
                pass

        try:
            ACTIVE_RUN = _start_run(cfg)
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 500

    with REPLAY_LOCK:
        ACTIVE_REPLAY = None

    return jsonify(
        {
            "ok": True,
            "message": "运行已启动",
            "run": _run_snapshot(ACTIVE_RUN),
        }
    )


@app.post("/api/runs/stop")
def stop_run() -> Any:
    global ACTIVE_RUN

    with RUN_LOCK:
        if ACTIVE_RUN is None:
            return jsonify({"ok": False, "error": "当前无活动运行"}), 404
        result = _stop_run(ACTIVE_RUN)
        return jsonify({"ok": True, **result, "run": _run_snapshot(ACTIVE_RUN)})


@app.get("/api/runs/log")
def run_log() -> Any:
    tail = _safe_int(flask_request.args.get("tail", "120"), 120)
    tail = max(10, min(2000, tail))

    with RUN_LOCK:
        run = ACTIVE_RUN

    if run is not None:
        lines = _tail_lines(run.log_path, tail)
        return jsonify({"ok": True, "lines": lines, "log_path": str(run.log_path)})

    with REPLAY_LOCK:
        replay = ACTIVE_REPLAY

    if replay is not None:
        lines = _tail_lines(replay.log_path, tail)
        return jsonify({"ok": True, "lines": lines, "log_path": str(replay.log_path)})

    return jsonify({"ok": True, "lines": [], "log_path": ""})


@app.get("/api/runs/status")
def run_status() -> Any:
    with RUN_LOCK:
        run = ACTIVE_RUN

    if run is not None:
        running = run.process.poll() is None
        return_code = run.process.poll()

        if not running and run.log_file:
            try:
                run.log_file.flush()
                run.log_file.close()
                run.log_file = None
            except Exception:
                pass

        log_text = run.log_path.read_text(encoding="utf-8", errors="ignore") if run.log_path.exists() else ""
        parsed = _parse_run_log(log_text)

        if not run.experiment_id and parsed.get("experiment_id"):
            run.experiment_id = str(parsed["experiment_id"])

        backend_ctx = _collect_backend_context(
            mode=run.config.mode,
            backend_url=run.config.backend_url,
            experiment_id=run.experiment_id,
        )
        run.experiment_id = backend_ctx.get("experiment_id") or run.experiment_id

        state = "running" if running else ("finished" if return_code == 0 else "failed")
        payload = _build_status_payload(
            cfg=run.config,
            run_snapshot=_run_snapshot(run),
            state=state,
            running=running,
            return_code=return_code,
            parsed=parsed,
            backend_ctx=backend_ctx,
        )
        return jsonify(payload)

    with REPLAY_LOCK:
        replay = ACTIVE_REPLAY

    if replay is not None:
        if not replay.log_path.exists():
            return jsonify(
                {
                    "ok": True,
                    "running": False,
                    "state": "idle",
                    "message": "回放日志不存在，请重新选择回放源",
                }
            )

        log_text = replay.log_path.read_text(encoding="utf-8", errors="ignore")
        parsed = _parse_run_log(log_text)

        if not replay.experiment_id and parsed.get("experiment_id"):
            replay.experiment_id = str(parsed["experiment_id"])

        backend_ctx = _collect_backend_context(
            mode=replay.config.mode,
            backend_url=replay.config.backend_url,
            experiment_id=replay.experiment_id,
        )
        replay.experiment_id = backend_ctx.get("experiment_id") or replay.experiment_id

        payload = _build_status_payload(
            cfg=replay.config,
            run_snapshot=_replay_snapshot(replay),
            state="replay",
            running=False,
            return_code=0,
            parsed=parsed,
            backend_ctx=backend_ctx,
        )
        payload["message"] = "当前为离线回放模式"
        return jsonify(payload)

    return jsonify(
        {
            "ok": True,
            "running": False,
            "state": "idle",
            "message": "当前没有在运行的演示任务",
        }
    )


if __name__ == "__main__":
    host = os.environ.get("GUI_DEMO_HOST", "0.0.0.0")
    port = int(os.environ.get("GUI_DEMO_PORT", "7860"))
    app.run(host=host, port=port, debug=False)
