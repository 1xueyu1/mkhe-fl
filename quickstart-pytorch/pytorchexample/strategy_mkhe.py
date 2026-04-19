import json
import io
import os
import socket
import time
from logging import INFO
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple, cast
from http import client as http_client
from urllib import error, request

import torch

from flwr.app import ArrayRecord, ConfigRecord, Message, MetricRecord, RecordDict
from flwr.common import log
from flwr.serverapp import Grid
from flwr.serverapp.strategy import FedAvg, Result
from flwr.serverapp.strategy.strategy_utils import log_strategy_start_info

SUPPORTED_AGGREGATION_METHODS = {
    "weighted_average",
    "gradient_accumulation",
    "momentum",
}


def _to_bool(value: object, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def _metric_to_float(value: object, default: float = 0.0) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, list) and value:
        first = value[0]
        if isinstance(first, (int, float)):
            return float(first)
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return default


def _metric_to_int(value: object, default: int = 0) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, list) and value:
        first = value[0]
        if isinstance(first, (int, float, bool)):
            return int(first)
    try:
        return int(float(str(value)))
    except (TypeError, ValueError):
        return default


class MKHEStrategy(FedAvg):
    """基于 API_DOC 的 MKHE 安全聚合策略，支持多种模型更新规则。"""

    AGGREGATION_METHOD = "weighted_average"
    AGGREGATE_ENDPOINT = "/aggregate/weighted"
    AGGREGATION_METHOD_ID = 0

    def __init__(
        self,
        *args,
        mkhe_backend_url: Optional[str] = None,
        mkhe_client_ids: Optional[List[str]] = None,
        mkhe_log_n: int = 14,
        mkhe_param_profile: str = "",
        mkhe_q_levels: int = 0,
        mkhe_scale_bits: int = 0,
        mkhe_security_bits: int = 128,
        mkhe_average_domain: str = "ciphertext",
        mkhe_prune_inputs: bool = False,
        mkhe_prune_partial_inputs: bool = False,
        mkhe_decrypt_mode: str = "centralized",
        aggregation_method: Optional[str] = None,
        agg_server_lr: float = 1.0,
        agg_momentum_beta: float = 0.9,
        agg_accum_steps: int = 2,
        mkhe_experiment_enabled: bool = False,
        mkhe_experiment_id: Optional[str] = None,
        mkhe_experiment_name: Optional[str] = None,
        mkhe_experiment_description: Optional[str] = None,
        mkhe_experiment_tags: Optional[List[str]] = None,
        mkhe_experiment_auto_start: bool = True,
        mkhe_experiment_auto_stop: bool = True,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.mkhe_backend_url = mkhe_backend_url
        self.mkhe_client_ids = mkhe_client_ids
        self.mkhe_log_n = mkhe_log_n
        self.mkhe_param_profile = str(mkhe_param_profile or "").strip()
        self.mkhe_q_levels = max(0, int(mkhe_q_levels))
        self.mkhe_scale_bits = max(0, int(mkhe_scale_bits))
        self.mkhe_security_bits = max(128, int(mkhe_security_bits or 128))
        self.mkhe_average_domain = str(mkhe_average_domain or "ciphertext").strip().lower()
        if self.mkhe_average_domain not in {"ciphertext", "plaintext"}:
            self.mkhe_average_domain = "ciphertext"
        self.mkhe_prune_inputs = _to_bool(mkhe_prune_inputs, default=False)
        self.mkhe_prune_partial_inputs = _to_bool(mkhe_prune_partial_inputs, default=False)
        self.mkhe_decrypt_mode = mkhe_decrypt_mode
        requested_method = aggregation_method or self.AGGREGATION_METHOD
        self.aggregation_method = self._normalize_aggregation_method(requested_method)
        if self.aggregation_method != "weighted_average" and self.mkhe_average_domain == "plaintext":
            log(INFO, "策略 %s 不支持 plaintext 均值域，自动回退为 ciphertext", self.aggregation_method)
            self.mkhe_average_domain = "ciphertext"
        self.agg_server_lr = float(agg_server_lr)
        self.agg_momentum_beta = float(agg_momentum_beta)
        self.agg_accum_steps = max(1, int(agg_accum_steps))
        self.mkhe_experiment_enabled = _to_bool(mkhe_experiment_enabled, default=False)
        self.mkhe_experiment_id = mkhe_experiment_id
        self.mkhe_experiment_name = mkhe_experiment_name
        self.mkhe_experiment_description = mkhe_experiment_description
        self.mkhe_experiment_tags = mkhe_experiment_tags or []
        self.mkhe_experiment_auto_start = _to_bool(mkhe_experiment_auto_start, default=True)
        self.mkhe_experiment_auto_stop = _to_bool(mkhe_experiment_auto_stop, default=True)
        self.mkhe_http_timeout_sec = float(os.environ.get("MKHE_HTTP_TIMEOUT_SEC", "30"))
        self.mkhe_http_max_retries = max(1, int(os.environ.get("MKHE_HTTP_MAX_RETRIES", "3")))
        self.mkhe_http_retry_backoff_sec = max(
            0.0, float(os.environ.get("MKHE_HTTP_RETRY_BACKOFF_SEC", "0.5"))
        )

        self.save_path: Optional[Path] = None
        self.train_config: Optional[ConfigRecord] = None
        self._mkhe_initialized = False
        self._experiment_started_by_strategy = False
        self._momentum_buffer: Dict[str, torch.Tensor] = {}
        self._grad_accumulator: Dict[str, torch.Tensor] = {}
        self._grad_accum_count = 0
        self.best_acc_so_far = 0.0
        self._force_legacy_aggregate_endpoint = False

    @staticmethod
    def _flatten_state_dict(state_dict: Dict[str, torch.Tensor]) -> Tuple[List[float], List[dict]]:
        flat_weights: List[float] = []
        tensor_meta: List[dict] = []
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

    def _strategy_aggregate_endpoint(self) -> str:
        return self.AGGREGATE_ENDPOINT

    def _strategy_aggregate_payload(
        self,
        server_round: int,
        cipher_groups: List[List[str]],
        client_count: int,
        current_cipher_ids: List[str],
    ) -> Dict[str, object]:
        return {
            "round": int(server_round),
            "cipher_groups": cipher_groups,
            "client_count": int(client_count),
            "current_cipher_ids": current_cipher_ids,
            "average_domain": self.mkhe_average_domain,
            "prune_inputs": bool(self.mkhe_prune_inputs),
            "server_lr": float(self.agg_server_lr),
        }

    def _strategy_metric_id(self) -> int:
        return int(self.AGGREGATION_METHOD_ID)

    def _effective_q_levels(self) -> int:
        if self.mkhe_q_levels > 0:
            return int(self.mkhe_q_levels)

        profile = (self.mkhe_param_profile or "").strip().lower()
        log_n = int(self.mkhe_log_n)
        if log_n >= 15:
            return 12 if profile == "compact" else 14
        return 5 if profile == "compact" else 6

    def _cipher_bytes_per_item(self) -> float:
        # Approximate CKKS ciphertext size:
        # 2 polynomials * N coeffs * (#Q moduli) * 8 bytes.
        poly_degree = float(2 ** int(self.mkhe_log_n))
        q_levels = float(max(1, self._effective_q_levels()))
        return 2.0 * poly_degree * q_levels * 8.0

    def _estimate_key_memory_bytes(self, participant_count: int) -> float:
        # Approximate memory of secret-key shares + shared public/evaluation key material.
        # Key material scales with polynomial degree and modulus chain length.
        poly_degree = float(2 ** int(self.mkhe_log_n))
        q_levels = float(max(1, self._effective_q_levels()))
        per_client_secret_share = poly_degree * q_levels * 8.0
        shared_key_material = poly_degree * q_levels * 8.0 * 4.0
        return float(participant_count) * per_client_secret_share + shared_key_material

    def set_save_path(self, path: Path):
        self.save_path = path

    def _update_best_acc(
        self,
        current_round: int,
        eval_metrics: MetricRecord,
        arrays: ArrayRecord,
    ) -> None:
        if self.save_path is None:
            return

        accuracy = _metric_to_float(eval_metrics.get("accuracy"), default=-1.0)
        if accuracy <= self.best_acc_so_far:
            return

        self.best_acc_so_far = accuracy
        self.save_path.mkdir(parents=True, exist_ok=True)
        file_name = f"best_round_{current_round:03d}_acc_{accuracy:.4f}.pt"
        model_path = self.save_path / file_name
        torch.save(arrays.to_torch_state_dict(), model_path)
        log(INFO, "保存新的最佳全局模型: %s", model_path)

    @staticmethod
    def _normalize_aggregation_method(method: str) -> str:
        normalized = str(method or "weighted_average").strip().lower()
        alias_map = {
            "weighted": "weighted_average",
            "fedavg": "weighted_average",
            "grad_accum": "gradient_accumulation",
            "gradient": "gradient_accumulation",
            "momentum_adaptive": "momentum",
        }
        normalized = alias_map.get(normalized, normalized)
        if normalized not in SUPPORTED_AGGREGATION_METHODS:
            supported = ", ".join(sorted(SUPPORTED_AGGREGATION_METHODS))
            raise ValueError(
                f"Unsupported aggregation method '{method}', choose from: {supported}"
            )
        return normalized

    @staticmethod
    def _clone_state_dict(state_dict: Dict[str, torch.Tensor]) -> Dict[str, torch.Tensor]:
        return {
            name: tensor.detach().cpu().float().clone()
            for name, tensor in state_dict.items()
        }

    def _mkhe_request(
        self,
        endpoint: str,
        payload: Optional[dict] = None,
        method: str = "POST",
        include_experiment: bool = True,
    ) -> dict:
        base_url = (
            self.mkhe_backend_url
            or os.environ.get("MKHE_BACKEND_URL")
            or "http://localhost:8082/api/v1"
        )
        url = f"{base_url.rstrip('/')}/{endpoint.lstrip('/')}"

        req_body = None
        headers: Dict[str, str] = {}
        request_payload = dict(payload or {})

        if include_experiment and self.mkhe_experiment_id:
            request_payload.setdefault("experiment_id", self.mkhe_experiment_id)
            headers["X-Experiment-ID"] = self.mkhe_experiment_id

        if payload is not None:
            req_body = json.dumps(request_payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif request_payload:
            req_body = json.dumps(request_payload).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = request.Request(url=url, data=req_body, headers=headers, method=method)

        raw: Optional[str] = None
        last_exc: Optional[Exception] = None
        for attempt in range(1, self.mkhe_http_max_retries + 1):
            try:
                with request.urlopen(req, timeout=self.mkhe_http_timeout_sec) as resp:
                    raw = resp.read().decode("utf-8")
                break
            except error.HTTPError as exc:
                detail = exc.read().decode("utf-8") if exc.fp else str(exc)
                retriable = int(exc.code) >= 500 or int(exc.code) == 429
                if retriable and attempt < self.mkhe_http_max_retries:
                    sleep_s = self.mkhe_http_retry_backoff_sec * float(attempt)
                    log(
                        INFO,
                        "MKHE 请求重试 %s %s: HTTP %s (attempt=%d/%d, sleep=%.2fs)",
                        method,
                        endpoint,
                        exc.code,
                        attempt,
                        self.mkhe_http_max_retries,
                        sleep_s,
                    )
                    if sleep_s > 0:
                        time.sleep(sleep_s)
                    continue
                raise RuntimeError(f"MKHE 后端 HTTP 错误: {exc.code}, 详情: {detail}") from exc
            except (
                error.URLError,
                TimeoutError,
                ConnectionError,
                socket.timeout,
                ConnectionResetError,
                BrokenPipeError,
                http_client.RemoteDisconnected,
                http_client.CannotSendRequest,
                http_client.ResponseNotReady,
                http_client.HTTPException,
                OSError,
            ) as exc:
                last_exc = exc
                if attempt < self.mkhe_http_max_retries:
                    sleep_s = self.mkhe_http_retry_backoff_sec * float(attempt)
                    log(
                        INFO,
                        "MKHE 请求重试 %s %s: %s (attempt=%d/%d, sleep=%.2fs)",
                        method,
                        endpoint,
                        str(exc),
                        attempt,
                        self.mkhe_http_max_retries,
                        sleep_s,
                    )
                    if sleep_s > 0:
                        time.sleep(sleep_s)
                    continue
                raise RuntimeError(f"MKHE 后端不可达: {exc}") from exc

        if raw is None:
            raise RuntimeError(f"MKHE 请求失败且未返回响应: {last_exc}")

        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            preview = raw[:256].replace("\n", " ")
            raise RuntimeError(f"MKHE 后端返回非 JSON 响应: {preview}") from exc

        if int(parsed.get("code", -1)) != 0:
            raise RuntimeError(f"MKHE 后端错误: {parsed.get('message', 'unknown error')}")

        data = parsed.get("data")
        if data is None:
            return {}
        if isinstance(data, dict):
            return data
        return {"value": data}

    def _start_experiment_if_needed(self) -> None:
        if not self.mkhe_experiment_enabled:
            return

        if self.mkhe_experiment_id:
            log(INFO, "使用外部提供的实验 ID: %s", self.mkhe_experiment_id)
            return

        if not self.mkhe_experiment_auto_start:
            log(INFO, "实验追踪已启用，但未配置自动创建实验且未提供 experiment_id")
            self.mkhe_experiment_enabled = False
            return

        payload: Dict[str, object] = {}
        if self.mkhe_experiment_name:
            payload["name"] = self.mkhe_experiment_name
        if self.mkhe_experiment_description:
            payload["description"] = self.mkhe_experiment_description
        if self.mkhe_experiment_tags:
            tag_map: Dict[str, str] = {}
            for raw_tag in self.mkhe_experiment_tags:
                token = str(raw_tag).strip()
                if not token:
                    continue
                if "=" in token:
                    key, value = token.split("=", 1)
                    tag_map[key.strip()] = value.strip()
                else:
                    tag_map[token] = "true"
            if tag_map:
                payload["tags"] = tag_map

        try:
            resp = self._mkhe_request(
                "/experiments/start",
                payload,
                include_experiment=False,
            )
            experiment_id = (
                resp.get("experiment_id")
                or resp.get("id")
                or (resp.get("experiment") or {}).get("experiment_id")
                or (resp.get("experiment") or {}).get("id")
            )
            if not experiment_id:
                raise RuntimeError("/experiments/start 响应中未找到 experiment_id")
            self.mkhe_experiment_id = str(experiment_id)
            self._experiment_started_by_strategy = True
            log(INFO, "实验追踪已启动: experiment_id=%s", self.mkhe_experiment_id)
        except Exception as exc:
            log(INFO, "启动实验追踪失败，将继续训练但不写实验事件: %s", exc)
            self.mkhe_experiment_enabled = False

    def _stop_experiment_if_needed(self) -> None:
        if not self.mkhe_experiment_enabled:
            return
        if not self.mkhe_experiment_id:
            return
        if not self.mkhe_experiment_auto_stop:
            return
        if not self._experiment_started_by_strategy:
            return

        try:
            self._mkhe_request(
                "/experiments/stop",
                {"experiment_id": self.mkhe_experiment_id},
                include_experiment=False,
            )
            log(INFO, "实验追踪已停止: experiment_id=%s", self.mkhe_experiment_id)
        except Exception as exc:
            log(INFO, "停止实验追踪失败: %s", exc)

    def _record_experiment_event(
        self,
        operation: str,
        round_num: int,
        status: str = "success",
        client_id: Optional[str] = None,
        duration_ms: Optional[float] = None,
        input_cipher_count: Optional[int] = None,
        output_cipher_count: Optional[int] = None,
        weight_count: Optional[int] = None,
        metrics: Optional[Dict[str, float]] = None,
        metadata: Optional[Dict[str, str]] = None,
        error_message: Optional[str] = None,
    ) -> None:
        if not self.mkhe_experiment_enabled or not self.mkhe_experiment_id:
            return

        payload: Dict[str, object] = {
            "experiment_id": self.mkhe_experiment_id,
            "round": int(round_num),
            "operation": operation,
            "status": status,
        }

        if client_id:
            payload["client_id"] = client_id
        if duration_ms is not None:
            payload["duration_ms"] = float(duration_ms)
        if input_cipher_count is not None:
            payload["input_cipher_count"] = int(input_cipher_count)
        if output_cipher_count is not None:
            payload["output_cipher_count"] = int(output_cipher_count)
        if weight_count is not None:
            payload["weight_count"] = int(weight_count)
        if metrics:
            payload["metrics"] = metrics
        if metadata:
            payload["metadata"] = metadata
        if error_message:
            payload["error"] = error_message

        try:
            self._mkhe_request(
                "/experiments/event",
                payload,
                include_experiment=False,
            )
        except Exception as exc:
            log(INFO, "写入实验事件失败(operation=%s, round=%s): %s", operation, round_num, exc)

    def _build_default_client_ids(self) -> List[str]:
        if self.mkhe_client_ids:
            return list(self.mkhe_client_ids)

        env_client_ids = os.environ.get("MKHE_CLIENT_IDS", "").strip()
        if env_client_ids:
            return [cid.strip() for cid in env_client_ids.split(",") if cid.strip()]

        fallback_num_clients = int(os.environ.get("MKHE_NUM_CLIENTS", "10"))
        log(INFO, "未提供 mkhe_client_ids，默认使用 client_0..client_%s", fallback_num_clients - 1)
        return [f"client_{idx}" for idx in range(fallback_num_clients)]

    def _init_mkhe_system(self) -> None:
        if self._mkhe_initialized:
            return

        client_ids = self._build_default_client_ids()
        init_payload = {
            "logN": int(self.mkhe_log_n),
            "client_ids": client_ids,
            "security_bits": int(self.mkhe_security_bits),
        }
        if self.mkhe_param_profile:
            init_payload["param_profile"] = self.mkhe_param_profile
        if self.mkhe_q_levels > 0:
            init_payload["q_levels"] = int(self.mkhe_q_levels)
        if self.mkhe_scale_bits > 0:
            init_payload["scale_bits"] = int(self.mkhe_scale_bits)

        init_resp = self._mkhe_request(
            "/system/init",
            init_payload,
        )
        log(
            INFO,
            "MKHE 初始化完成: slots=%s, max_level=%s, logN=%s, q_levels=%s, scale_bits=%s, profile=%s, registered_count=%s",
            init_resp.get("slots"),
            init_resp.get("max_level"),
            init_resp.get("logN"),
            init_resp.get("q_levels"),
            init_resp.get("scale_bits"),
            init_resp.get("param_profile"),
            init_resp.get("registered_count"),
        )
        self._mkhe_initialized = True

    @staticmethod
    def _build_cipher_groups(client_payloads: List[dict]) -> List[List[str]]:
        first_cipher_ids = client_payloads[0].get("cipher_ids", [])
        chunk_count = len(first_cipher_ids)
        groups: List[List[str]] = []

        for chunk_idx in range(chunk_count):
            group: List[str] = []
            for payload in client_payloads:
                cipher_ids = payload.get("cipher_ids", [])
                if len(cipher_ids) != chunk_count:
                    raise ValueError("所有客户端返回的 chunk_count 必须一致")
                group.append(cipher_ids[chunk_idx])
            groups.append(group)

        return groups

    @staticmethod
    def _restore_state_dict_from_weights(
        flat_weights: List[float], tensor_meta: List[dict]
    ) -> Dict[str, torch.Tensor]:
        state_dict: Dict[str, torch.Tensor] = {}
        cursor = 0

        for meta in tensor_meta:
            name = meta["name"]
            shape = meta["shape"]
            numel = int(meta["numel"])
            segment = flat_weights[cursor: cursor + numel]
            if len(segment) != numel:
                raise ValueError("解密后的权重长度与 tensor_meta 不匹配")
            state_dict[name] = torch.tensor(segment, dtype=torch.float32).view(*shape)
            cursor += numel

        return state_dict

    def _decrypt_aggregated(
        self,
        server_round: int,
        aggregated_cipher_ids: List[str],
        weight_count: int,
        participant_count: int,
        participant_client_ids: List[str],
    ) -> Tuple[List[float], Dict[str, float]]:
        mode = (self.mkhe_decrypt_mode or "centralized").lower()
        divide_by = 0.0
        if (
            self.aggregation_method == "weighted_average"
            and self.mkhe_average_domain == "plaintext"
            and participant_count > 1
        ):
            divide_by = float(participant_count)

        if mode == "distributed":
            current_ids = list(aggregated_cipher_ids)
            partial_total_ms = 0.0
            partial_calls = 0
            for client_id in participant_client_ids:
                t_partial_start = time.time()
                partial = self._mkhe_request(
                    "/decrypt/partial",
                    {
                        "round": int(server_round),
                        "cipher_ids": current_ids,
                        "client_id": client_id,
                        "prune_input": bool(self.mkhe_prune_partial_inputs),
                    },
                )
                partial_total_ms += (time.time() - t_partial_start) * 1000.0
                partial_calls += 1
                current_ids = partial.get("cipher_ids", current_ids)

            t_final_start = time.time()
            final = self._mkhe_request(
                "/decrypt/final",
                {
                    "round": int(server_round),
                    "cipher_ids": current_ids,
                    "weight_count": int(weight_count),
                    "divide_by": float(divide_by),
                },
            )
            final_ms = (time.time() - t_final_start) * 1000.0
            decrypt_breakdown = {
                "decrypt_mode_distributed": 1.0,
                "central_decrypt_ms": 0.0,
                "partial_decrypt_ms": float(partial_total_ms),
                "partial_decrypt_calls": float(partial_calls),
                "partial_decrypt_avg_ms": float(partial_total_ms / partial_calls) if partial_calls > 0 else 0.0,
                "final_decrypt_ms": float(final_ms),
            }
            return final.get("weights", []), decrypt_breakdown

        t_central_start = time.time()
        central = self._mkhe_request(
            "/decrypt",
            {
                "round": int(server_round),
                "cipher_ids": aggregated_cipher_ids,
                "weight_count": int(weight_count),
                "divide_by": float(divide_by),
            },
        )
        central_ms = (time.time() - t_central_start) * 1000.0
        decrypt_breakdown = {
            "decrypt_mode_distributed": 0.0,
            "central_decrypt_ms": float(central_ms),
            "partial_decrypt_ms": 0.0,
            "partial_decrypt_calls": 0.0,
            "partial_decrypt_avg_ms": 0.0,
            "final_decrypt_ms": 0.0,
        }
        return central.get("weights", []), decrypt_breakdown

    def _finish_round(self, server_round: int) -> None:
        self._mkhe_request("/cipher/cleanup", {"round": int(server_round)})
        self._mkhe_request("/round/advance", {})

    def _aggregate_train_mkhe(
        self,
        server_round: int,
        replies: Iterable[Message],
        current_global_arrays: ArrayRecord,
    ) -> Tuple[Optional[ArrayRecord], Optional[MetricRecord]]:
        if not replies:
            return None, None

        client_payloads: List[dict] = []
        total_examples = 0
        weighted_train_loss_sum = 0.0
        weighted_local_train_ms_sum = 0.0
        weighted_local_encrypt_ms_sum = 0.0
        weighted_payload_bytes_sum = 0.0

        for msg in replies:
            if not msg.has_content():
                log(INFO, "[ROUND %s] 跳过空客户端回复", server_round)
                continue

            content: RecordDict = msg.content
            arrays = cast(ArrayRecord, content["arrays"])
            if "mkhe_payload" not in arrays:
                raise ValueError("MKHE-FedAvg 协议要求 ArrayRecord 包含 key='mkhe_payload'")

            payload_bytes: bytes = arrays["mkhe_payload"].data
            payload_obj = json.loads(payload_bytes.decode("utf-8"))
            client_payloads.append(payload_obj)

            metrics = content.get("metrics")
            if metrics:
                metric_record = cast(MetricRecord, metrics)
                num_examples = _metric_to_int(
                    metric_record.get(
                        "num-examples",
                        metric_record.get("num_examples", 0),
                    )
                )
                train_loss = _metric_to_float(metric_record.get("train_loss", 0.0))
                local_train_ms = _metric_to_float(metric_record.get("local_train_ms", 0.0))
                local_encrypt_ms = _metric_to_float(metric_record.get("local_encrypt_ms", 0.0))
                model_payload_bytes = _metric_to_float(metric_record.get("model_payload_bytes", 0.0))
                if num_examples > 0:
                    total_examples += num_examples
                    weighted_train_loss_sum += train_loss * num_examples
                    weighted_local_train_ms_sum += local_train_ms * num_examples
                    weighted_local_encrypt_ms_sum += local_encrypt_ms * num_examples
                    weighted_payload_bytes_sum += model_payload_bytes * num_examples

        if not client_payloads:
            return None, None

        current_state = self._clone_state_dict(current_global_arrays.to_torch_state_dict())
        cipher_groups = self._build_cipher_groups(client_payloads)
        client_count = len(client_payloads)
        participant_client_ids = [
            payload["client_id"]
            for payload in client_payloads
            if isinstance(payload.get("client_id"), str) and payload.get("client_id")
        ]

        current_flat_weights, _ = self._flatten_state_dict(current_state)
        encrypt_client_id = (
            participant_client_ids[0]
            if participant_client_ids
            else (self.mkhe_client_ids[0] if self.mkhe_client_ids else "client_0")
        )

        current_encrypt_resp = self._mkhe_request(
            "/encrypt",
            {
                "client_id": str(encrypt_client_id),
                "weights": current_flat_weights,
                "round": int(server_round),
                "weight_count": int(len(current_flat_weights)),
            },
        )
        current_cipher_ids = current_encrypt_resp.get("cipher_ids", [])
        if not current_cipher_ids:
            raise RuntimeError("/encrypt(当前全局模型) 返回缺少 cipher_ids")

        aggregate_endpoint = self._strategy_aggregate_endpoint()
        if self._force_legacy_aggregate_endpoint and aggregate_endpoint != "/aggregate":
            aggregate_endpoint = "/aggregate"
        strategy_payload = self._strategy_aggregate_payload(
            server_round=server_round,
            cipher_groups=cipher_groups,
            client_count=client_count,
            current_cipher_ids=current_cipher_ids,
        )

        t_round_start = time.time()
        t_aggregate_start = time.time()
        try:
            aggregate_resp = self._mkhe_request(
                aggregate_endpoint,
                strategy_payload,
            )
        except RuntimeError as exc:
            # Backward compatibility: some backend deployments only expose /aggregate.
            if aggregate_endpoint != "/aggregate" and "HTTP 错误: 404" in str(exc):
                self._force_legacy_aggregate_endpoint = True
                log(INFO, "聚合接口 %s 不可用，回退到 /aggregate: %s", aggregate_endpoint, exc)
                legacy_resp = self._mkhe_request(
                    "/aggregate",
                    {
                        "round": int(server_round),
                        "cipher_groups": cipher_groups,
                        "average": True,
                        "client_count": int(client_count),
                        "average_domain": self.mkhe_average_domain,
                        "prune_inputs": bool(self.mkhe_prune_inputs),
                    },
                )
                aggregate_resp = {
                    "updated_cipher_ids": legacy_resp.get("aggregated_cipher_ids", []),
                    "aggregated_cipher_ids": legacy_resp.get("aggregated_cipher_ids", []),
                    "applied": True,
                    "buffered_steps": 0,
                    "average_domain": legacy_resp.get("average_domain", self.mkhe_average_domain),
                    "deferred_divide_by": legacy_resp.get("deferred_divide_by", 0.0),
                }
            else:
                raise
        aggregate_ms = (time.time() - t_aggregate_start) * 1000.0

        updated_cipher_ids = aggregate_resp.get("updated_cipher_ids", [])
        if not updated_cipher_ids:
            raise RuntimeError(f"{aggregate_endpoint} 返回缺少 updated_cipher_ids")

        reference = client_payloads[0]
        weight_count = int(reference.get("weight_count", 0))
        tensor_meta = reference.get("tensor_meta", [])

        decrypted_weights, decrypt_breakdown = self._decrypt_aggregated(
            server_round,
            updated_cipher_ids,
            weight_count,
            client_count,
            participant_client_ids,
        )
        decrypt_ms = (
            _metric_to_float(decrypt_breakdown.get("central_decrypt_ms", 0.0))
            + _metric_to_float(decrypt_breakdown.get("partial_decrypt_ms", 0.0))
            + _metric_to_float(decrypt_breakdown.get("final_decrypt_ms", 0.0))
        )
        round_mkhe_ms = (time.time() - t_round_start) * 1000.0

        state_dict = self._restore_state_dict_from_weights(decrypted_weights, tensor_meta)
        strategy_metrics = {
            "strategy_applied": float(1.0 if _to_bool(aggregate_resp.get("applied", True), default=True) else 0.0),
            "strategy_pending": float(0.0 if _to_bool(aggregate_resp.get("applied", True), default=True) else 1.0),
            "strategy_buffer_count": float(_metric_to_int(aggregate_resp.get("buffered_steps", 0))),
        }
        server_update_ms = 0.0

        client_input_cipher_count = sum(len(payload.get("cipher_ids", [])) for payload in client_payloads)
        avg_train_loss = (
            weighted_train_loss_sum / total_examples if total_examples > 0 else 0.0
        )
        avg_local_train_ms = (
            weighted_local_train_ms_sum / total_examples if total_examples > 0 else 0.0
        )
        avg_local_encrypt_ms = (
            weighted_local_encrypt_ms_sum / total_examples if total_examples > 0 else 0.0
        )
        avg_payload_bytes = (
            weighted_payload_bytes_sum / total_examples if total_examples > 0 else 0.0
        )

        input_cipher_count = int(client_input_cipher_count + len(current_cipher_ids))
        output_cipher_count = int(len(updated_cipher_ids))

        cipher_bytes_per_item = self._cipher_bytes_per_item()
        upload_bytes = float(client_input_cipher_count) * cipher_bytes_per_item
        download_bytes = float(output_cipher_count) * cipher_bytes_per_item
        total_bytes = upload_bytes + download_bytes

        cipher_memory_bytes = float(input_cipher_count + output_cipher_count) * cipher_bytes_per_item
        key_memory_bytes = self._estimate_key_memory_bytes(client_count)
        secure_memory_bytes = cipher_memory_bytes + key_memory_bytes

        estimated_cipher_ref_bytes = float(cipher_memory_bytes)
        encrypted_compute_ms = float(aggregate_ms + decrypt_ms)

        round_metric_payload = {
            "participant_count": int(client_count),
            "input_cipher_count": input_cipher_count,
            "output_cipher_count": output_cipher_count,
            "weight_count": int(weight_count),
            "avg_train_loss": float(avg_train_loss),
            "client_train_ms": float(avg_local_train_ms),
            "client_encrypt_ms": float(avg_local_encrypt_ms),
            "client_payload_bytes": float(avg_payload_bytes),
            "aggregate_ms": float(aggregate_ms),
            "decrypt_ms": float(decrypt_ms),
            "central_decrypt_ms": _metric_to_float(decrypt_breakdown.get("central_decrypt_ms", 0.0)),
            "partial_decrypt_ms": _metric_to_float(decrypt_breakdown.get("partial_decrypt_ms", 0.0)),
            "partial_decrypt_calls": _metric_to_float(decrypt_breakdown.get("partial_decrypt_calls", 0.0)),
            "partial_decrypt_avg_ms": _metric_to_float(decrypt_breakdown.get("partial_decrypt_avg_ms", 0.0)),
            "final_decrypt_ms": _metric_to_float(decrypt_breakdown.get("final_decrypt_ms", 0.0)),
            "decrypt_mode_distributed": _metric_to_float(decrypt_breakdown.get("decrypt_mode_distributed", 0.0)),
            "server_update_ms": float(server_update_ms),
            "encrypted_compute_ms": encrypted_compute_ms,
            "upload_bytes": float(upload_bytes),
            "download_bytes": float(download_bytes),
            "total_bytes": float(total_bytes),
            "estimated_cipher_ref_bytes": float(estimated_cipher_ref_bytes),
            "cipher_memory_bytes": float(cipher_memory_bytes),
            "key_memory_bytes": float(key_memory_bytes),
            "secure_memory_bytes": float(secure_memory_bytes),
            "mkhe_round_ms": float(round_mkhe_ms),
            "aggregation_method_id": float(self._strategy_metric_id()),
            "agg_server_lr": float(self.agg_server_lr),
            "average_domain_plaintext": float(1.0 if self.mkhe_average_domain == "plaintext" else 0.0),
            "prune_inputs_enabled": float(1.0 if self.mkhe_prune_inputs else 0.0),
            "prune_partial_inputs_enabled": float(1.0 if self.mkhe_prune_partial_inputs else 0.0),
        }
        round_metric_payload.update(strategy_metrics)

        round_metrics = MetricRecord(round_metric_payload)
        return ArrayRecord(state_dict), round_metrics

    def start(
        self,
        grid: Grid,
        initial_arrays: ArrayRecord,
        num_rounds: int = 3,
        timeout: float = 3600,
        train_config: Optional[ConfigRecord] = None,
        evaluate_config: Optional[ConfigRecord] = None,
        evaluate_fn: Optional[
            Callable[[int, ArrayRecord], Optional[MetricRecord]]
        ] = None,
    ) -> Result:
        train_config = ConfigRecord() if train_config is None else train_config
        evaluate_config = ConfigRecord() if evaluate_config is None else evaluate_config

        self.train_config = train_config
        self._start_experiment_if_needed()
        self._init_mkhe_system()

        dataset_name = str(train_config.get("dataset", "unknown"))

        log(
            INFO,
            (
                "启动 MKHE 策略: dataset=%s, method=%s, server_lr=%.4f, "
                "momentum_beta=%.4f, accum_steps=%s, decrypt_mode=%s"
            ),
            dataset_name,
            self.aggregation_method,
            self.agg_server_lr,
            self.agg_momentum_beta,
            self.agg_accum_steps,
            self.mkhe_decrypt_mode,
        )
        log_strategy_start_info(
            num_rounds, initial_arrays, train_config, evaluate_config
        )

        result = Result()
        arrays = initial_arrays
        t_start = time.time()

        try:
            if evaluate_fn is not None:
                try:
                    init_eval = evaluate_fn(0, arrays)
                    if init_eval is not None:
                        result.evaluate_metrics_serverapp[0] = init_eval
                        init_eval_dict = dict(init_eval)
                        log(INFO, "[ROUND 0] 初始评估: %s", init_eval_dict)
                        self._update_best_acc(0, init_eval, arrays)
                        self._record_experiment_event(
                            operation="accuracy_eval",
                            round_num=0,
                            status="success",
                            metrics={
                                "accuracy": _metric_to_float(init_eval_dict.get("accuracy", 0.0)),
                                "loss": _metric_to_float(init_eval_dict.get("loss", 0.0)),
                            },
                        )
                except Exception as exc:
                    log(INFO, "[ROUND 0] 初始评估失败: %s", exc)

            for current_round in range(1, num_rounds + 1):
                log(INFO, "")
                log(INFO, "[ROUND %s/%s]", current_round, num_rounds)

                current_train_config = ConfigRecord(dict(train_config or ConfigRecord()))
                current_train_config["server_round"] = int(current_round)
                current_train_config["aggregation-method"] = self.aggregation_method
                if self.mkhe_experiment_id:
                    current_train_config["mkhe_experiment_id"] = self.mkhe_experiment_id

                train_messages = self.configure_train(
                    current_round,
                    arrays,
                    current_train_config,
                    grid,
                )

                train_replies = grid.send_and_receive(
                    messages=train_messages,
                    timeout=timeout,
                )
                round_metrics_dict: Optional[Dict[str, object]] = None
                agg_eval_dict: Optional[Dict[str, object]] = None
                eval_dict: Optional[Dict[str, object]] = None

                try:
                    aggregated_arrays, round_metrics = self._aggregate_train_mkhe(
                        current_round,
                        train_replies,
                        arrays,
                    )
                except Exception as exc:
                    self._record_experiment_event(
                        operation="round_secure_aggregate",
                        round_num=current_round,
                        status="failed",
                        error_message=str(exc),
                        metadata={
                            "decrypt_mode": self.mkhe_decrypt_mode,
                            "aggregation_method": self.aggregation_method,
                        },
                    )
                    raise

                if aggregated_arrays is not None:
                    arrays = aggregated_arrays
                    result.arrays = arrays

                if round_metrics is not None:
                    result.train_metrics_clientapp[current_round] = round_metrics
                    round_metrics_dict = dict(round_metrics)
                    log(INFO, "\t└──> 训练聚合指标: %s", round_metrics_dict)
                    self._record_experiment_event(
                        operation="round_secure_aggregate",
                        round_num=current_round,
                        status="success",
                        duration_ms=_metric_to_float(round_metrics_dict.get("mkhe_round_ms", 0.0)),
                        input_cipher_count=_metric_to_int(round_metrics_dict.get("input_cipher_count", 0)),
                        output_cipher_count=_metric_to_int(round_metrics_dict.get("output_cipher_count", 0)),
                        weight_count=_metric_to_int(round_metrics_dict.get("weight_count", 0)),
                        metrics={
                            "avg_train_loss": _metric_to_float(round_metrics_dict.get("avg_train_loss", 0.0)),
                            "client_train_ms": _metric_to_float(round_metrics_dict.get("client_train_ms", 0.0)),
                            "client_encrypt_ms": _metric_to_float(round_metrics_dict.get("client_encrypt_ms", 0.0)),
                            "client_payload_bytes": _metric_to_float(round_metrics_dict.get("client_payload_bytes", 0.0)),
                            "aggregate_ms": _metric_to_float(round_metrics_dict.get("aggregate_ms", 0.0)),
                            "decrypt_ms": _metric_to_float(round_metrics_dict.get("decrypt_ms", 0.0)),
                            "central_decrypt_ms": _metric_to_float(round_metrics_dict.get("central_decrypt_ms", 0.0)),
                            "partial_decrypt_ms": _metric_to_float(round_metrics_dict.get("partial_decrypt_ms", 0.0)),
                            "partial_decrypt_calls": _metric_to_float(round_metrics_dict.get("partial_decrypt_calls", 0.0)),
                            "partial_decrypt_avg_ms": _metric_to_float(round_metrics_dict.get("partial_decrypt_avg_ms", 0.0)),
                            "final_decrypt_ms": _metric_to_float(round_metrics_dict.get("final_decrypt_ms", 0.0)),
                            "decrypt_mode_distributed": _metric_to_float(round_metrics_dict.get("decrypt_mode_distributed", 0.0)),
                            "server_update_ms": _metric_to_float(round_metrics_dict.get("server_update_ms", 0.0)),
                            "encrypted_compute_ms": _metric_to_float(round_metrics_dict.get("encrypted_compute_ms", 0.0)),
                            "upload_bytes": _metric_to_float(round_metrics_dict.get("upload_bytes", 0.0)),
                            "download_bytes": _metric_to_float(round_metrics_dict.get("download_bytes", 0.0)),
                            "total_bytes": _metric_to_float(round_metrics_dict.get("total_bytes", 0.0)),
                            "cipher_memory_bytes": _metric_to_float(round_metrics_dict.get("cipher_memory_bytes", 0.0)),
                            "key_memory_bytes": _metric_to_float(round_metrics_dict.get("key_memory_bytes", 0.0)),
                            "secure_memory_bytes": _metric_to_float(round_metrics_dict.get("secure_memory_bytes", 0.0)),
                            "estimated_cipher_ref_bytes": _metric_to_float(
                                round_metrics_dict.get("estimated_cipher_ref_bytes", 0.0)
                            ),
                        },
                        metadata={
                            "decrypt_mode": self.mkhe_decrypt_mode,
                            "aggregation_method": self.aggregation_method,
                        },
                    )

                current_evaluate_config = ConfigRecord(dict(evaluate_config))
                current_evaluate_config["server_round"] = int(current_round)
                current_evaluate_config["server-round"] = int(current_round)
                if train_config is not None and "dataset" in train_config:
                    current_evaluate_config.setdefault("dataset", train_config["dataset"])
                if self.mkhe_experiment_id:
                    current_evaluate_config["mkhe_experiment_id"] = self.mkhe_experiment_id

                evaluate_messages = self.configure_evaluate(
                    current_round,
                    arrays,
                    current_evaluate_config,
                    grid,
                )
                evaluate_replies = grid.send_and_receive(
                    messages=evaluate_messages,
                    timeout=timeout,
                )

                agg_evaluate_metrics = self.aggregate_evaluate(
                    current_round,
                    evaluate_replies,
                )
                if agg_evaluate_metrics is not None:
                    result.evaluate_metrics_clientapp[current_round] = agg_evaluate_metrics
                    agg_eval_dict = dict(agg_evaluate_metrics)
                    log(INFO, "\t└──> 联邦评估聚合指标: %s", agg_eval_dict)
                    self._record_experiment_event(
                        operation="federated_evaluate",
                        round_num=current_round,
                        status="success",
                        metrics={
                            "fed_accuracy": _metric_to_float(agg_eval_dict.get("accuracy", 0.0)),
                            "fed_loss": _metric_to_float(
                                agg_eval_dict.get("test_loss", agg_eval_dict.get("loss", 0.0))
                            ),
                            "fed_num_examples": _metric_to_float(
                                agg_eval_dict.get("num-examples", agg_eval_dict.get("num_examples", 0.0))
                            ),
                        },
                        metadata={
                            "stage": "client_app_evaluate",
                            "aggregation_method": self.aggregation_method,
                        },
                    )

                if evaluate_fn is not None:
                    try:
                        eval_res = evaluate_fn(current_round, arrays)
                        if eval_res is not None:
                            result.evaluate_metrics_serverapp[current_round] = eval_res
                            eval_dict = dict(eval_res)
                            log(INFO, "[ROUND %s] 评估: %s", current_round, eval_dict)
                            self._update_best_acc(current_round, eval_res, arrays)
                            self._record_experiment_event(
                                operation="accuracy_eval",
                                round_num=current_round,
                                status="success",
                                metrics={
                                    "accuracy": _metric_to_float(eval_dict.get("accuracy", 0.0)),
                                    "loss": _metric_to_float(eval_dict.get("loss", 0.0)),
                                },
                            )
                    except Exception as exc:
                        log(INFO, "[ROUND %s] 评估失败: %s", current_round, exc)

                try:
                    self._finish_round(current_round)
                except Exception as exc:
                    log(INFO, "[ROUND %s] 轮次收尾调用失败: %s", current_round, exc)
                    self._record_experiment_event(
                        operation="round_finish",
                        round_num=current_round,
                        status="failed",
                        error_message=str(exc),
                    )

            total_seconds = time.time() - t_start
            log(INFO, "MKHEFedAvg 执行完成，用时 %.2fs", total_seconds)
            log(INFO, "")
            log(INFO, "最终结果汇总:")
            log(INFO, "")
            for line in io.StringIO(str(result)):
                log(INFO, "\t%s", line.strip("\n"))
            log(INFO, "")
            self._record_experiment_event(
                operation="training_complete",
                round_num=num_rounds,
                status="success",
                duration_ms=total_seconds * 1000.0,
                metadata={
                    "decrypt_mode": self.mkhe_decrypt_mode,
                    "aggregation_method": self.aggregation_method,
                },
            )
            return result
        finally:
            self._stop_experiment_if_needed()

    def aggregate_train(
        self,
        server_round: int,
        replies: Iterable[Message],
    ) -> Tuple[Optional[ArrayRecord], Optional[MetricRecord]]:
        raise NotImplementedError(
            "Use _aggregate_train_mkhe(server_round, replies, current_global_arrays) in this strategy"
        )
