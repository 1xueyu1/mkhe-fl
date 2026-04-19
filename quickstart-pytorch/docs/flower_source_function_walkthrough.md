# Flower 自定义框架源码逐函数说明

## 1. 文档定位

这是一份面向当前项目源码的“逐函数解释文档”。

目标：

1. 从实现层面解释每个核心函数在做什么。
2. 重点深挖三种策略（`weighted_average`、`gradient_accumulation`、`momentum`）在代码中的真实执行逻辑。
3. 串起客户端、服务端、策略、MKHE 后端之间的调用关系。

配套参考：

- `docs/flower_custom_strategy_architecture.md` 偏系统架构。
- 本文偏“代码函数级细节”。

---

## 2. 关键文件与函数索引

## 2.1 `pytorchexample/server_app.py`

### 函数清单

1. `_normalize_strategy_name(value)`
2. `_to_bool(value, default=False)`
3. `_to_int(value, default)`
4. `_to_float(value, default)`
5. `main(grid, context)`
6. `global_evaluate(server_round, arrays)`

### 文件职责

- Flower 服务端入口。
- 负责运行配置解析、策略实例化、训练启动。
- 提供中心化全局评估函数。

---

## 2.2 `pytorchexample/client_app.py`

### 函数清单

1. `_to_bool(value, default=False)`
2. `_to_int(value, default)`
3. `_to_float(value, default)`
4. `_loader_dataset_size(loader)`
5. `_mkhe_request(base_url, endpoint, payload=None, method="POST")`
6. `_record_experiment_event(base_url, payload)`
7. `_resolve_server_round(base_url, round_from_message)`
8. `_resolve_experiment_id(base_url, candidate)`
9. `_flatten_state_dict(state_dict)`
10. `train(msg, context)`
11. `evaluate(msg, context)`

### 文件职责

- Flower 客户端入口。
- 执行本地训练和本地评估。
- 在 MKHE 模式下调用后端加密并返回密文元数据。

---

## 2.3 `pytorchexample/task.py`

### 类/函数清单

1. `class Net(nn.Module)`
   - `__init__`
   - `forward`
2. `normalize_dataset_name(dataset_name)`
3. `_copy_if_exists(src, dst)`
4. `_extract_gz_if_needed(src_gz, dst_plain)`
5. `_prepare_mnist_like_layout(dataset_key)`
6. `_load_train_dataset(dataset_name)`
7. `_load_test_dataset(dataset_name)`
8. `load_data(partition_id, num_partitions, batch_size, dataset_name="cifar10")`
9. `load_centralized_dataset(dataset_name="cifar10")`
10. `train(net, trainloader, epochs, lr, device)`
11. `test(net, testloader, device)`

### 文件职责

- 任务定义层：模型、数据、训练、评估。

---

## 2.4 `pytorchexample/strategy_mkhe.py`

### 全局辅助函数

1. `_to_bool`
2. `_metric_to_float`
3. `_metric_to_int`

### `class MKHEStrategy(FedAvg)` 内部方法

1. `__init__`
2. `set_save_path`
3. `_update_best_acc`
4. `_normalize_aggregation_method`
5. `_clone_state_dict`
6. `_apply_aggregation_method`
7. `_mkhe_request`
8. `_start_experiment_if_needed`
9. `_stop_experiment_if_needed`
10. `_record_experiment_event`
11. `_build_default_client_ids`
12. `_init_mkhe_system`
13. `_build_cipher_groups`
14. `_restore_state_dict_from_weights`
15. `_decrypt_aggregated`
16. `_finish_round`
17. `_aggregate_train_mkhe`
18. `start`
19. `aggregate_train`（显式禁用默认路径）

### 文件职责

- 自定义安全聚合主策略核心。
- 同时承担：后端通信、训练主循环、策略更新、运行指标记录、实验追踪。

---

## 2.5 三个策略包装文件

1. `pytorchexample/strategy_weighted_average.py`
   - `class MKHEWeightedAverageStrategy`
   - `__init__`
2. `pytorchexample/strategy_gradient_accumulation.py`
   - `class MKHEGradientAccumulationStrategy`
   - `__init__`
3. `pytorchexample/strategy_momentum.py`
   - `class MKHEMomentumStrategy`
   - `__init__`

这三个文件本质是“配置型子类”，只负责固定 `aggregation_method`，具体算法实现都在 `MKHEStrategy._apply_aggregation_method`。

---

## 3. 服务端逐函数说明（`server_app.py`）

## 3.1 `_normalize_strategy_name`

作用：把外部策略输入（包括缩写/别名）归一化。

典型映射：

- `fedavg`、`wa` -> `weighted_average`
- `ga`、`grad` -> `gradient_accumulation`
- `mom` -> `momentum`

意义：

- 运行命令更灵活。
- 内部策略识别保持统一。

## 3.2 `_to_bool` / `_to_int` / `_to_float`

作用：容错解析运行配置。

意义：

- 避免 run-config 字符串导致类型错误。
- 统一默认值行为。

## 3.3 `main(grid, context)`

这是服务端主入口，核心步骤：

1. 读取运行配置：数据集、轮次、学习率、策略名、MKHE 配置。
2. 初始化全局模型 `Net` 并转为 `ArrayRecord`。
3. 根据 `mkhe-enabled` 和策略名选择策略类。
4. 调用 `strategy.start(...)` 驱动联邦训练主流程。
5. 在 MKHE 模式下设置 checkpoint 保存路径。

注意点：

- `dataset` 解析优先 `ds`。
- `strategy` 解析优先 `st`。
- `mkhe-enabled=false` 时回退 Flower 默认 `FedAvg`。

## 3.4 `global_evaluate`

作用：服务端中心化评估。

流程：

1. 从 `arrays` 恢复模型参数。
2. 加载服务器侧完整测试集。
3. 调用 `task.test` 计算全局 loss/accuracy。
4. 返回 `MetricRecord`。

意义：

- 提供统一测试集口径的全局指标。

---

## 4. 客户端逐函数说明（`client_app.py`）

## 4.1 `_mkhe_request`

作用：客户端访问 MKHE 后端 API 的统一 HTTP 封装。

行为：

- 自动 JSON 编码/解码。
- 抛出可读错误（HTTP 错误和业务错误）。
- 返回 `data` 字段。

## 4.2 `_resolve_server_round`

作用：保证客户端拿到有效 round。

策略：

- 消息里有 round 就直接用。
- 消息里缺失时回退查询后端 `/system/status`。
- 失败再回退 1。

## 4.3 `_resolve_experiment_id`

作用：保证客户端事件能归属到正确实验。

策略：

- 优先用外部传入 id。
- 否则查 `/experiments/active`。

## 4.4 `_flatten_state_dict`

作用：把 PyTorch `state_dict` 转成：

1. 扁平权重列表 `flat_weights`
2. 张量恢复元信息 `tensor_meta`

这是 MKHE 模式下“加密上传 + 服务端恢复”的桥梁。

## 4.5 `train(msg, context)`

这是客户端训练主函数，有两条路径：

### 路径 A：明文（`mkhe-enabled=false`）

- 本地训练完成后直接返回模型参数 `state_dict`。

### 路径 B：MKHE（`mkhe-enabled=true`）

- 展平模型参数。
- 调后端 `/encrypt`。
- 返回 `mkhe_payload`（密文 ID + 元信息）。

附加行为：

- 写 `client_train` 事件到实验系统。

## 4.6 `evaluate(msg, context)`

作用：客户端本地评估。

返回：

- `test_loss`
- `accuracy`
- `num-examples`

---

## 5. 任务层逐函数说明（`task.py`）

## 5.1 `Net`

简单 CNN，统一用于 CIFAR10/MNIST/FashionMNIST（后两者通过输入变换适配为 3x32x32）。

## 5.2 `normalize_dataset_name`

作用：统一别名，防止外部配置写法差异影响加载逻辑。

## 5.3 `_prepare_mnist_like_layout` + `_copy_if_exists` + `_extract_gz_if_needed`

作用：把仓库已有 MNIST/FashionMNIST 数据组织成 torchvision 预期目录结构。

意义：

- 减少在线下载依赖。
- 保持数据加载稳定。

## 5.4 `_load_train_dataset` / `_load_test_dataset`

作用：按数据集名返回对应 Dataset，并应用统一预处理。

## 5.5 `load_data`

作用：客户端本地数据切分。

特点：

- 固定随机种子
- IID 均分
- 客户端内再做 8:2 train/test split

## 5.6 `load_centralized_dataset`

作用：服务端中心评估时加载完整测试集。

## 5.7 `train` / `test`

作用：统一训练和评估实现。

---

## 6. `strategy_mkhe.py` 逐函数深解

这一章只讲核心行为，不重复简单工具函数。

## 6.1 初始化与状态管理

### `__init__`

保存四类状态：

1. 后端连接参数（URL、解密模式、client ids 等）
2. 策略超参数（server lr、momentum beta、accum steps）
3. 实验追踪参数
4. 运行时缓冲（最佳精度、动量缓冲、梯度累积缓冲）

核心意义：

- 让策略对象同时具备“算法状态 + 运行状态”。

### `set_save_path` + `_update_best_acc`

用于保存最佳全局模型 checkpoint。

## 6.2 策略标准化

### `_normalize_aggregation_method`

限制策略只允许 3 种；非法值直接报错。

## 6.3 可观测性

当前实现已移除第三方实验平台记录逻辑，指标通过 Flower Result 与后端实验事件接口沉淀。

统一 metric namespace 包括：

- `train/*`
- `comm/*`
- `strategy/*`
- `eval/federated/*`
- `eval/server/*`
- 兼容主指标 `accuracy/loss`

## 6.4 后端通信与实验追踪

### `_mkhe_request`

策略侧统一 HTTP 调用入口，可自动注入 `experiment_id`。

### `_start_experiment_if_needed` / `_stop_experiment_if_needed`

训练前后自动创建和停止实验。

### `_record_experiment_event`

把关键阶段事件写入后端实验日志。

## 6.5 MKHE 初始化与轮次管理

### `_build_default_client_ids`

当未配置客户端列表时，默认生成 `client_0...client_9`。

### `_init_mkhe_system`

调用后端 `/system/init`，完成 MKHE 系统初始化。

### `_finish_round`

调用：

- `/cipher/cleanup`
- `/round/advance`

实现每轮密文清理与轮次推进。

## 6.6 密文分组与参数恢复

### `_build_cipher_groups`

将客户端返回的 chunked cipher IDs 按 chunk 对齐成分组，用于后端聚合。

### `_restore_state_dict_from_weights`

将解密返回的一维权重按 `tensor_meta` 恢复回 PyTorch `state_dict`。

### `_decrypt_aggregated`

根据 `mkhe_decrypt_mode` 选择：

- `centralized`: `/decrypt`
- `distributed`: 多次 `/decrypt/partial` + `/decrypt/final`

---

## 7. 三策略核心实现详解（重点）

三种策略的真正代码入口都在：

- `MKHEStrategy._apply_aggregation_method(...)`

输入：

- `current_state`: 当前全局模型参数
- `averaged_state`: 后端安全聚合并解密得到的“平均模型”

记：

$$
u_t = \bar{w}_t - w_t
$$

其中：

- $w_t$ 是当前全局模型
- $\bar{w}_t$ 是后端解密得到的平均模型

## 7.1 Weighted Average（加权平均）

对应类：`MKHEWeightedAverageStrategy`

### 代码行为

```python
if self.aggregation_method == "weighted_average":
    return clone(averaged_state), {
        "strategy_applied": 1.0,
        "strategy_pending": 0.0,
        "server_update_norm": 0.0,
    }
```

### 含义

- 直接采用后端返回的平均模型作为新全局模型。
- 不保留缓冲，不延迟应用。

公式：

$$
w_{t+1} = \bar{w}_t
$$

### 适用场景

- 基线实验
- 与明文 FedAvg 对照
- 希望最稳定、最直接的聚合更新

---

## 7.2 Gradient Accumulation（梯度累积）

对应类：`MKHEGradientAccumulationStrategy`

### 代码行为（核心）

1. 首轮初始化 `_grad_accumulator` 为全 0 张量。
2. 每轮计算更新量 `u_t`，累加到 `_grad_accumulator`。
3. 累计计数 `_grad_accum_count += 1`。
4. 若未达到 `agg_accum_steps`：
   - 返回 `current_state`，即本轮不更新全局模型。
   - 标记 `strategy_pending=1`。
5. 达到阈值后：
   - 对累计更新取平均
   - 乘以 `agg_server_lr`
   - 应用到当前模型
   - 清空累积缓冲和计数。

### 公式

未达到阈值：

$$
w_{t+1}=w_t
$$

达到阈值 $k$ 后：

$$
w_{t+1}=w_t + \eta \cdot \frac{1}{k}\sum_{i=1}^{k}u_i
$$

其中 $\eta=\text{agg\_server\_lr}$。

### 代码层状态信号

- `strategy_pending`: 是否处于等待应用阶段
- `strategy_buffer_count`: 累积缓冲当前计数
- `strategy_update_norm`: 本轮更新范数或应用步范数

### 适用场景

- 客户端更新噪声较大
- 希望服务器端更新更平滑
- 想减缓轮次级抖动

---

## 7.3 Momentum（动量）

对应类：`MKHEMomentumStrategy`

### 代码行为（核心）

1. 首轮初始化 `_momentum_buffer` 为全 0。
2. 每个参数更新：

```python
update = averaged - current
velocity = beta * velocity + update
step = server_lr * velocity
new_param = current + step
```

3. 返回更新后状态，并记录：

- `strategy_velocity_norm`
- `strategy_update_norm`
- `strategy_momentum_beta`

### 公式

$$
v_t = \beta v_{t-1} + u_t
$$

$$
w_{t+1}=w_t + \eta v_t
$$

### 适用场景

- 想增强方向稳定性
- 减少短期高频震荡
- 轮次较少时希望更快进入有效更新方向

---

## 7.4 三策略在同一轮中的统一位置

三种策略都不是独立训练流程，而是同一主流程中的“服务器更新插件”。

统一流水线：

1. 客户端训练并上传密文引用。
2. 后端聚合与解密得到 `averaged_state`。
3. 服务端进入 `_apply_aggregation_method`。
4. 根据策略分支得到新的 `state_dict`。

也就是说：

- 安全聚合步骤相同。
- 差异只发生在“解密后如何更新全局模型”这一层。

---

## 8. 训练主流程函数级串联

这一节按调用顺序串联关键函数：

1. `server_app.main` 解析配置并实例化策略。
2. `MKHEStrategy.start` 启动实验并初始化后端。
3. `configure_train` 下发模型与配置。
4. `client_app.train` 本地训练，按模式返回明文或 `mkhe_payload`。
5. `MKHEStrategy._aggregate_train_mkhe`：
   - 解析客户端 payload
   - `/aggregate`
   - `/decrypt` 或 `/decrypt/partial + /decrypt/final`
   - `_restore_state_dict_from_weights`
   - `_apply_aggregation_method`
6. `configure_evaluate` + `client_app.evaluate` + `aggregate_evaluate`
7. `global_evaluate`
8. `_finish_round`
9. 进入下一轮，直到训练完成。

---

## 9. 源码层调试建议（针对三策略）

## 9.1 如何确认策略真的生效

检查服务端启动日志：

- `启动 MKHE 策略: dataset=..., method=...`

检查每轮聚合指标中的字段：

- `aggregation_method_id`
- `strategy_applied`
- `strategy_pending`
- `strategy_velocity_norm`（动量）
- `strategy_buffer_count`（梯度累积）

## 9.2 常见误解

1. 误解：策略在客户端执行。
- 实际：策略更新在服务端执行。

2. 误解：`gradient_accumulation` 每轮都会更新模型。
- 实际：缓冲未满时可能不更新。

3. 误解：`momentum` 是客户端优化器动量。
- 实际：这里是服务器端全局更新动量。

## 9.3 建议重点断点位置

如果你要做源码级调试，优先看：

1. `MKHEStrategy._aggregate_train_mkhe`
2. `MKHEStrategy._apply_aggregation_method`
3. `client_app.train` 中 MKHE 分支
4. `server_app.main` 中策略选择逻辑

---

## 10. 一句话总结

从源码函数级视角看，你的三策略实现是“同一安全聚合主链路 + 服务端更新规则分支”的设计：

- `weighted_average`：直接替换
- `gradient_accumulation`：缓冲后应用
- `momentum`：速度项平滑更新

并且三者都通过 `MKHEStrategy._apply_aggregation_method` 集中实现、由三个包装类在运行时选择。