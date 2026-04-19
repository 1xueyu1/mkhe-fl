"""
pytorchexample: 一个基于 Flower / PyTorch 的服务器端应用
该文件定义了 ServerApp 以及 FedAvg 聚合与全局评估逻辑
"""

import torch
import os
from datetime import datetime
from logging import INFO

# 开发约定：运行本项目默认使用已创建的 Anaconda 环境 `flower`，不自动新建环境。

# Flower 服务器端所需的核心组件
from flwr.app import ArrayRecord, ConfigRecord, Context, MetricRecord
from flwr.common import log
from flwr.serverapp import Grid, ServerApp
from flwr.serverapp.strategy import FedAvg
from pytorchexample.strategy_mkhe import MKHEStrategy
from pytorchexample.strategy_gradient_accumulation import (
    MKHEGradientAccumulationStrategy,
)
from pytorchexample.strategy_momentum import MKHEMomentumStrategy
from pytorchexample.strategy_weighted_average import MKHEWeightedAverageStrategy
from pathlib import Path

# 从 task.py 中导入模型结构、集中式测试数据和评估函数
from pytorchexample.task import Net, load_centralized_dataset, test


_ACTIVE_DATASET = "cifar10"
PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _normalize_strategy_name(value: object) -> str:
    normalized = str(value or "weighted_average").strip().lower()
    alias_map = {
        "weighted": "weighted_average",
        "fedavg": "weighted_average",
        "wa": "weighted_average",
        "grad": "gradient_accumulation",
        "grad_accum": "gradient_accumulation",
        "ga": "gradient_accumulation",
        "mom": "momentum",
    }
    return alias_map.get(normalized, normalized)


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


# ============================================================
# 创建 Flower ServerApp 实例
# ServerApp 负责整体联邦学习流程的调度与聚合
# ============================================================
app = ServerApp()


# ============================================================
# ServerApp 的主入口函数
# ============================================================
@app.main()
def main(grid: Grid, context: Context) -> None:
    """
    服务器端主函数，用于配置并启动联邦学习流程

    参数：
    - grid: Flower 的计算与通信拓扑，管理所有客户端节点
    - context: Flower 运行时上下文，包含运行配置
    """

    # --------------------------------------------------------
    # 1. 读取服务器运行配置
    # --------------------------------------------------------

    global _ACTIVE_DATASET

    # 服务器端总训练轮数（即联邦学习的 round 数）
    num_rounds = _to_int(context.run_config.get("num-server-rounds", 3), 3)

    # 客户端本地训练使用的学习率（下发给客户端）
    lr = _to_float(context.run_config.get("learning-rate", 0.01), 0.01)

    dataset_name = str(
        context.run_config.get("ds")
        or context.run_config.get("dataset")
        or "cifar10"
    )
    aggregation_method = _normalize_strategy_name(
        context.run_config.get("st")
        or context.run_config.get("strategy")
        or context.run_config.get("aggregation-method")
        or "weighted_average"
    )
    agg_server_lr = float(context.run_config.get("aggregation-server-lr", 1.0))
    agg_momentum_beta = float(context.run_config.get("aggregation-momentum-beta", 0.9))
    agg_accum_steps = int(context.run_config.get("aggregation-accum-steps", 2))
    _ACTIVE_DATASET = dataset_name

    mkhe_backend_url = str(
        context.run_config.get("mkhe-backend-url")
        or os.environ.get("MKHE_BACKEND_URL")
        or "http://localhost:8082/api/v1"
    )
    mkhe_log_n = int(
        context.run_config.get("mkhe-logN")
        or os.environ.get("MKHE_LOG_N", 14)
    )
    mkhe_param_profile = str(
        context.run_config.get("mkhe-param-profile")
        or os.environ.get("MKHE_PARAM_PROFILE", "")
    ).strip()
    mkhe_q_levels = _to_int(
        context.run_config.get("mkhe-q-levels")
        or os.environ.get("MKHE_Q_LEVELS"),
        0,
    )
    mkhe_scale_bits = _to_int(
        context.run_config.get("mkhe-scale-bits")
        or os.environ.get("MKHE_SCALE_BITS"),
        0,
    )
    mkhe_security_bits = _to_int(
        context.run_config.get("mkhe-security-bits")
        or os.environ.get("MKHE_SECURITY_BITS", 128),
        128,
    )
    mkhe_average_domain = str(
        context.run_config.get("mkhe-average-domain")
        or os.environ.get("MKHE_AVERAGE_DOMAIN", "ciphertext")
    ).strip()
    mkhe_prune_inputs = _to_bool(
        context.run_config.get("mkhe-prune-inputs")
        or os.environ.get("MKHE_PRUNE_INPUTS"),
        default=False,
    )
    mkhe_prune_partial_inputs = _to_bool(
        context.run_config.get("mkhe-prune-partial-inputs")
        or os.environ.get("MKHE_PRUNE_PARTIAL_INPUTS"),
        default=False,
    )
    mkhe_decrypt_mode = str(
        context.run_config.get("mkhe-decrypt-mode")
        or os.environ.get("MKHE_DECRYPT_MODE", "centralized")
    )
    mkhe_client_ids_cfg = (
        context.run_config.get("mkhe-client-ids")
        or os.environ.get("MKHE_CLIENT_IDS", "")
    )
    mkhe_client_ids = [
        cid.strip() for cid in str(mkhe_client_ids_cfg).split(",") if cid.strip()
    ]

    mkhe_experiment_enabled = _to_bool(
        context.run_config.get("mkhe-experiment-enable")
        or os.environ.get("MKHE_EXPERIMENT_ENABLE"),
        default=True,
    )
    mkhe_experiment_id = str(
        context.run_config.get("mkhe-experiment-id")
        or os.environ.get("MKHE_EXPERIMENT_ID")
        or None
    ) if (
        context.run_config.get("mkhe-experiment-id")
        or os.environ.get("MKHE_EXPERIMENT_ID")
    ) else None
    mkhe_experiment_name = str(
        context.run_config.get("mkhe-experiment-name")
        or os.environ.get("MKHE_EXPERIMENT_NAME")
        or None
    ) if (
        context.run_config.get("mkhe-experiment-name")
        or os.environ.get("MKHE_EXPERIMENT_NAME")
    ) else None
    mkhe_experiment_description = str(
        context.run_config.get("mkhe-experiment-description")
        or os.environ.get("MKHE_EXPERIMENT_DESCRIPTION")
        or None
    ) if (
        context.run_config.get("mkhe-experiment-description")
        or os.environ.get("MKHE_EXPERIMENT_DESCRIPTION")
    ) else None
    mkhe_experiment_tags_cfg = (
        context.run_config.get("mkhe-experiment-tags")
        or os.environ.get("MKHE_EXPERIMENT_TAGS")
        or ""
    )
    mkhe_experiment_tags = [
        tag.strip() for tag in str(mkhe_experiment_tags_cfg).split(",") if tag.strip()
    ]
    mkhe_experiment_auto_start = _to_bool(
        context.run_config.get("mkhe-experiment-auto-start")
        or os.environ.get("MKHE_EXPERIMENT_AUTO_START"),
        default=True,
    )
    mkhe_experiment_auto_stop = _to_bool(
        context.run_config.get("mkhe-experiment-auto-stop")
        or os.environ.get("MKHE_EXPERIMENT_AUTO_STOP"),
        default=True,
    )

    mkhe_enabled = _to_bool(
        context.run_config.get("mkhe-enabled")
        if "mkhe-enabled" in context.run_config
        else os.environ.get("MKHE_ENABLED"),
        default=True,
    )
    save_best_checkpoints = _to_bool(
        context.run_config.get("save-best-checkpoints")
        if "save-best-checkpoints" in context.run_config
        else os.environ.get("SAVE_BEST_CHECKPOINTS"),
        default=False,
    )

    # --------------------------------------------------------
    # 2. 初始化全局模型
    # --------------------------------------------------------

    # 创建全局模型实例
    global_model = Net()

    # 将模型参数封装为 ArrayRecord，用于在 Flower 中传输
    arrays = ArrayRecord(global_model.state_dict())

    # --------------------------------------------------------
    # 3. 初始化 FedAvg 聚合策略
    # --------------------------------------------------------

    if mkhe_enabled:
        strategy_cls_map = {
            "weighted_average": MKHEWeightedAverageStrategy,
            "gradient_accumulation": MKHEGradientAccumulationStrategy,
            "momentum": MKHEMomentumStrategy,
        }
        strategy_cls = strategy_cls_map.get(aggregation_method)
        if strategy_cls is None:
            supported = ", ".join(sorted(strategy_cls_map.keys()))
            raise ValueError(
                f"Unsupported aggregation strategy '{aggregation_method}', supported: {supported}"
            )
        strategy = strategy_cls(
            mkhe_backend_url=mkhe_backend_url,
            mkhe_client_ids=mkhe_client_ids if mkhe_client_ids else None,
            mkhe_log_n=mkhe_log_n,
            mkhe_param_profile=mkhe_param_profile,
            mkhe_q_levels=mkhe_q_levels,
            mkhe_scale_bits=mkhe_scale_bits,
            mkhe_security_bits=mkhe_security_bits,
            mkhe_average_domain=mkhe_average_domain,
            mkhe_prune_inputs=mkhe_prune_inputs,
            mkhe_prune_partial_inputs=mkhe_prune_partial_inputs,
            mkhe_decrypt_mode=mkhe_decrypt_mode,
            agg_server_lr=agg_server_lr,
            agg_momentum_beta=agg_momentum_beta,
            agg_accum_steps=max(1, agg_accum_steps),
            mkhe_experiment_enabled=mkhe_experiment_enabled,
            mkhe_experiment_id=mkhe_experiment_id,
            mkhe_experiment_name=mkhe_experiment_name,
            mkhe_experiment_description=mkhe_experiment_description,
            mkhe_experiment_tags=mkhe_experiment_tags,
            mkhe_experiment_auto_start=mkhe_experiment_auto_start,
            mkhe_experiment_auto_stop=mkhe_experiment_auto_stop,
        )
    else:
        strategy = FedAvg()

    log(
        INFO,
        "服务端运行配置: dataset=%s strategy=%s mkhe_enabled=%s rounds=%s logN=%s profile=%s q_levels=%s scale_bits=%s avg_domain=%s",
        dataset_name,
        aggregation_method,
        mkhe_enabled,
        num_rounds,
        mkhe_log_n,
        mkhe_param_profile or "default",
        mkhe_q_levels,
        mkhe_scale_bits,
        mkhe_average_domain or "ciphertext",
    )

    # --------------------------------------------------------
    # 4. 启动联邦学习流程
    # --------------------------------------------------------

    # start() 会驱动整个联邦学习过程：
    # - 下发全局模型
    # - 调用客户端 train / evaluate
    # - 聚合客户端更新
    if isinstance(strategy, MKHEStrategy) and save_best_checkpoints:
        run_dir = datetime.now().strftime("%Y-%m-%d/%H-%M-%S")
        save_path = PROJECT_ROOT / "outputs" / run_dir / "checkpoints"
        save_path.mkdir(parents=True, exist_ok=True)
        strategy.set_save_path(save_path)
        log(INFO, "已启用最佳轮次 checkpoint 保存: %s", save_path)
    elif isinstance(strategy, MKHEStrategy):
        log(INFO, "已关闭最佳轮次 checkpoint 保存，仅记录实验指标与日志")
    result = strategy.start(
        grid=grid,                     # 客户端拓扑
        initial_arrays=arrays,          # 初始全局模型参数
        train_config=ConfigRecord({     # 下发给客户端的训练配置
            "lr": lr,
            "mkhe-enabled": mkhe_enabled,
            "dataset": dataset_name,
        }),
        evaluate_config=ConfigRecord({  # 下发给客户端的联邦评估配置
            "mkhe-enabled": mkhe_enabled,
            "dataset": dataset_name,
        }),
        num_rounds=num_rounds,          # 联邦训练轮数
        evaluate_fn=global_evaluate,    # 服务器端集中评估函数
    )

    # --------------------------------------------------------
    # 5. 保存最终聚合后的模型
    # --------------------------------------------------------
    # print("\nSaving final model to disk...")

    # 从聚合结果中取出最终模型参数
    # state_dict = result.arrays.to_torch_state_dict()

    # 将模型权重保存到磁盘
    # torch.save(state_dict, "final_model.pt")


# ============================================================
# 服务器端集中式评估函数
# ============================================================
def global_evaluate(server_round: int, arrays: ArrayRecord) -> MetricRecord:
    """
    使用服务器端的集中测试数据对全局模型进行评估

    参数：
    - server_round: 当前联邦学习轮数
    - arrays: 当前全局模型参数（ArrayRecord 形式）

    返回：
    - MetricRecord：评估指标（如 loss / accuracy）
    """

    # --------------------------------------------------------
    # 1. 加载全局模型参数
    # --------------------------------------------------------
    model = Net()
    model.load_state_dict(arrays.to_torch_state_dict())

    device = torch.device("cpu")
    model.to(device)

    # --------------------------------------------------------
    # 2. 加载集中式测试数据集
    # --------------------------------------------------------
    test_dataloader = load_centralized_dataset(_ACTIVE_DATASET)

    # --------------------------------------------------------
    # 3. 在测试集上评估全局模型
    # --------------------------------------------------------
    test_loss, test_acc = test(
        model,
        test_dataloader,
        device
    )

    # --------------------------------------------------------
    # 4. 返回评估结果给 Flower 框架
    # --------------------------------------------------------
    return MetricRecord({
        "accuracy": test_acc,
        "loss": test_loss
    })
