"""
Flower / PyTorch federated learning client application.
Handles local training (with optional MKHE encryption) and evaluation.
"""

import json
import os
import time
from logging import INFO
from typing import Sized, cast
from urllib import request, error

import torch
from flwr.app import ArrayRecord, ConfigRecord, Context, Message, MetricRecord, RecordDict
from flwr.clientapp import ClientApp
from flwr.common import Array, log

from pytorchexample.task import Net, load_data
from pytorchexample.task import test as test_fn
from pytorchexample.task import train as train_fn

app = ClientApp()


def _to_bool(value: object, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def _to_int(value: object, default: int) -> int:
    try:
        return int(float(str(value)))
    except (TypeError, ValueError):
        return default


def _to_float(value: object, default: float) -> float:
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return default


def _loader_dataset_size(loader: object) -> int:
    dataset = getattr(loader, "dataset", None)
    if isinstance(dataset, Sized):
        return len(dataset)
    return 0


def _estimate_state_dict_bytes(state_dict: dict[str, torch.Tensor]) -> int:
    total = 0
    for tensor in state_dict.values():
        if isinstance(tensor, torch.Tensor):
            total += int(tensor.numel() * tensor.element_size())
    return total


def _mkhe_request(
    base_url: str,
    endpoint: str,
    payload: dict | None = None,
    method: str = "POST",
) -> dict:
    url = f"{base_url.rstrip('/')}/{endpoint.lstrip('/')}"
    body = None
    headers = {}
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = request.Request(url=url, data=body, headers=headers, method=method)

    try:
        with request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8") if exc.fp else str(exc)
        raise RuntimeError(f"MKHE backend HTTP error: {exc.code}, detail: {detail}") from exc
    except error.URLError as exc:
        raise RuntimeError(f"MKHE backend unreachable: {exc}") from exc

    parsed = json.loads(raw)
    code = int(parsed.get("code", -1))
    if code != 0:
        raise RuntimeError(f"MKHE backend error: {parsed.get('message', 'unknown error')}")
    data = parsed.get("data")
    if data is None:
        return {}
    if isinstance(data, dict):
        return data
    return {"value": data}


def _record_experiment_event(base_url: str, payload: dict) -> None:
    try:
        _mkhe_request(base_url, "/experiments/event", payload)
    except Exception as exc:  # pragma: no cover - best effort logging
        log(INFO, "Failed to write client experiment event(operation=%s): %s", payload.get("operation"), exc)


def _resolve_server_round(base_url: str, round_from_message: int) -> int:
    if round_from_message > 0:
        return round_from_message

    try:
        status = _mkhe_request(
            base_url,
            "/system/status",
            payload=None,
            method="GET",
        )
        return max(int(status.get("current_round", 0)), 1)
    except Exception as exc:  # pragma: no cover - network fallback
        log(INFO, "Failed to fetch backend current round, fallback to 1: %s", exc)
        return 1


def _resolve_experiment_id(base_url: str, candidate: str | None) -> str | None:
    if candidate:
        return str(candidate)

    try:
        active = _mkhe_request(
            base_url,
            "/experiments/active",
            payload=None,
            method="GET",
        )
        experiment_id = (
            active.get("experiment_id")
            or active.get("id")
            or (active.get("experiment") or {}).get("experiment_id")
            or (active.get("experiment") or {}).get("id")
        )
        return str(experiment_id) if experiment_id else None
    except Exception:
        return None


def _flatten_state_dict(state_dict: dict) -> tuple[list[float], list[dict]]:
    flat_weights: list[float] = []
    tensor_meta: list[dict] = []

    for name, value in state_dict.items():
        tensor = value.detach().cpu().float().contiguous()
        numel = int(tensor.numel())
        flat_weights.extend(tensor.view(-1).tolist())
        tensor_meta.append(
            {
                "name": name,
                "shape": list(tensor.shape),
                "numel": numel,
            }
        )

    return flat_weights, tensor_meta


@app.train()
def train(msg: Message, context: Context):
    """
    Client-side training with optional MKHE encryption.

    - Plaintext mode (mkhe-enabled=false): return plaintext state_dict for FedAvg.
    - MKHE mode (mkhe-enabled=true): call Go backend /encrypt and return cipher metadata.
    """

    if not msg.has_content():
        raise ValueError("Client received empty Message content")

    content: RecordDict = msg.content
    configs = content.get("config", content.get("configs", {}))

    lr = _to_float(configs.get("lr", context.run_config.get("lr", 0.01)), 0.01)
    mkhe_enabled = _to_bool(
        configs.get("mkhe-enabled", context.run_config.get("mkhe-enabled", True)),
        default=True,
    )
    dataset_name = str(configs.get("dataset", context.run_config.get("dataset", "cifar10")))

    arrays = cast(ArrayRecord, content["arrays"])
    state_dict = arrays.to_torch_state_dict()

    model = Net()
    model.load_state_dict(state_dict)
    device = torch.device("cpu")
    model.to(device)

    partition_id = int(context.node_config["partition-id"])
    num_partitions = _to_int(context.node_config["num-partitions"], 1)
    batch_size = _to_int(context.run_config.get("batch-size", 32), 32)
    server_round = _to_int(configs.get("server_round", 0), 0)
    client_id = context.node_config.get("client-id", f"client_{partition_id}")

    mkhe_backend_url = str(
        context.run_config.get("mkhe-backend-url")
        or os.environ.get("MKHE_BACKEND_URL")
        or "http://localhost:8082/api/v1"
    )
    experiment_id_raw = (
        configs.get("mkhe_experiment_id")
        or context.run_config.get("mkhe-experiment-id")
        or os.environ.get("MKHE_EXPERIMENT_ID")
    )
    experiment_id = str(experiment_id_raw) if experiment_id_raw is not None else None
    server_round = _resolve_server_round(mkhe_backend_url, server_round)
    experiment_id = _resolve_experiment_id(mkhe_backend_url, experiment_id)

    trainloader, _ = load_data(
        partition_id,
        num_partitions,
        batch_size,
        dataset_name,
    )

    train_start = time.time()
    train_loss = train_fn(
        model,
        trainloader,
        _to_int(context.run_config.get("local-epochs", 1), 1),
        lr,
        device,
    )
    local_train_ms = (time.time() - train_start) * 1000.0
    model_payload_bytes = _estimate_state_dict_bytes(model.state_dict())

    if not mkhe_enabled:
        num_train_examples = _loader_dataset_size(trainloader)
        return Message(
            content=RecordDict(
                {
                    "arrays": ArrayRecord(model.state_dict()),
                    "configs": ConfigRecord(
                        {
                            "num_examples": num_train_examples,
                        }
                    ),
                    "metrics": MetricRecord(
                        {
                            "num-examples": num_train_examples,
                            "train_loss": float(train_loss),
                            "local_train_ms": float(local_train_ms),
                            "local_encrypt_ms": float(0.0),
                            "model_payload_bytes": float(model_payload_bytes),
                        }
                    ),
                }
            ),
            reply_to=msg,
        )

    flat_weights, tensor_meta = _flatten_state_dict(model.state_dict())
    encrypt_payload = {
        "client_id": client_id,
        "weights": flat_weights,
        "round": server_round,
        "weight_count": len(flat_weights),
    }
    if experiment_id:
        encrypt_payload["experiment_id"] = str(experiment_id)

    encrypt_start = time.time()
    encrypt_resp = _mkhe_request(
        mkhe_backend_url,
        "/encrypt",
        encrypt_payload,
    )
    local_encrypt_ms = (time.time() - encrypt_start) * 1000.0

    if experiment_id:
        num_train_examples = _loader_dataset_size(trainloader)
        _record_experiment_event(
            mkhe_backend_url,
            {
                "experiment_id": str(experiment_id),
                "round": server_round,
                "operation": "client_train",
                "client_id": client_id,
                "status": "success",
                "duration_ms": float(local_train_ms),
                "weight_count": int(len(flat_weights)),
                "output_cipher_count": int(len(encrypt_resp.get("cipher_ids", []))),
                "metrics": {
                    "train_loss": float(train_loss),
                    "num_examples": float(num_train_examples),
                    "local_train_ms": float(local_train_ms),
                    "local_encrypt_ms": float(local_encrypt_ms),
                },
                "metadata": {
                    "source": "flower_client",
                },
            },
        )

    mkhe_payload = {
        "client_id": client_id,
        "round": server_round,
        "experiment_id": str(experiment_id) if experiment_id else "",
        "weight_count": len(flat_weights),
        "chunk_count": int(encrypt_resp.get("chunk_count", 0)),
        "cipher_ids": encrypt_resp.get("cipher_ids", []),
        "tensor_meta": tensor_meta,
    }
    payload_bytes = json.dumps(mkhe_payload).encode("utf-8")

    return Message(
        content=RecordDict(
            {
                "arrays": ArrayRecord(
                    {
                        "mkhe_payload": Array(
                            dtype="bytes",
                            shape=(),
                            stype="opaque",
                            data=payload_bytes,
                        )
                    }
                ),
                "configs": ConfigRecord(
                    {
                        "num_examples": _loader_dataset_size(trainloader),
                    }
                ),
                "metrics": MetricRecord(
                    {
                        "num-examples": _loader_dataset_size(trainloader),
                        "train_loss": float(train_loss),
                        "local_train_ms": float(local_train_ms),
                        "local_encrypt_ms": float(local_encrypt_ms),
                        "model_payload_bytes": float(len(payload_bytes)),
                    }
                ),
            }
        ),
        reply_to=msg,
    )


@app.evaluate()
def evaluate(msg: Message, context: Context):
    """
    Client-side evaluation on the local test split to satisfy Flower's evaluate hook.
    """

    if not msg.has_content():
        raise ValueError("Client received empty Message content for evaluation")

    content: RecordDict = msg.content
    arrays = cast(ArrayRecord, content["arrays"])

    model = Net()
    model.load_state_dict(arrays.to_torch_state_dict())
    device = torch.device("cpu")
    model.to(device)

    partition_id = int(context.node_config["partition-id"])
    num_partitions = _to_int(context.node_config["num-partitions"], 1)
    batch_size = _to_int(context.run_config.get("batch-size", 32), 32)
    dataset_name = str(
        content.get("config", content.get("configs", {})).get(
            "dataset", context.run_config.get("dataset", "cifar10")
        )
    )

    _, testloader = load_data(
        partition_id,
        num_partitions,
        batch_size,
        dataset_name,
    )

    test_loss, test_acc = test_fn(model, testloader, device)
    num_test_examples = _loader_dataset_size(testloader)

    return Message(
        content=RecordDict(
            {
                "metrics": MetricRecord(
                    {
                        "test_loss": float(test_loss),
                        "accuracy": float(test_acc),
                        "num-examples": num_test_examples,
                    }
                ),
            }
        ),
        reply_to=msg,
    )
