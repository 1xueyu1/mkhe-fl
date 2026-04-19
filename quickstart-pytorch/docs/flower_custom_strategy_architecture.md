# 当前自定义 Flower 聚合框架代码架构说明

## 1. 文档目的

本文档基于当前仓库中已经实现的代码，系统整理 `pytorchexample/` 目录下的客户端、服务端、任务定义和自定义聚合策略实现，重点回答以下问题：

- 当前这套自定义 Flower 框架的整体架构是什么。
- `pytorchexample/` 目录中每个文件承担什么职责。
- 服务端与客户端在 Flower 分布式训练中的关系是什么。
- 一次完整的分布式训练在当前实现里是如何执行的。
- 三种策略是如何被组织、选择和执行的。
- MKHE 安全聚合后端在训练链路中处于什么位置。

这不是对 Flower 官方概念的泛泛介绍，而是对当前项目现有代码的一份“面向实现”的技术说明。

---

## 2. 代码目录总览

当前核心目录如下：

```text
pytorchexample/
├── __init__.py
├── client_app.py
├── server_app.py
├── strategy_mkhe.py
├── strategy_weighted_average.py
├── strategy_gradient_accumulation.py
├── strategy_momentum.py
└── task.py
```

这 8 个文件可以分成 4 组：

1. 包入口
- `__init__.py`

2. Flower 运行入口
- `client_app.py`
- `server_app.py`

3. 自定义聚合策略层
- `strategy_mkhe.py`
- `strategy_weighted_average.py`
- `strategy_gradient_accumulation.py`
- `strategy_momentum.py`

4. 任务与模型定义层
- `task.py`

此外，还有一个非常重要但不在该目录内的关联配置文件：

- `pyproject.toml`

它决定了 Flower 启动时使用哪个 `ServerApp`、哪个 `ClientApp`，以及默认的数据集、策略、训练轮数、MKHE 开关等运行配置。因此，严格来说，这套框架的“实际入口”是 `pyproject.toml + server_app.py + client_app.py` 的组合，而不只是某一个 Python 文件。

---

## 3. 整体架构

### 3.1 架构分层

当前实现可以拆成五层：

1. Flower 编排层
- Flower Simulation Engine 或 Deployment Engine 负责拉起 `ServerApp` 和多个 `ClientApp`。
- `server_app.py` 是联邦训练控制中心。
- `client_app.py` 是每个客户端节点的本地执行逻辑。

2. 任务定义层
- `task.py` 定义模型 `Net`、数据加载、训练函数和评估函数。

3. 策略层
- `strategy_mkhe.py` 实现统一的 MKHE 自定义安全聚合主策略。
- 三个策略包装文件分别固定不同的聚合方式：
  - `weighted_average`
  - `gradient_accumulation`
  - `momentum`

4. 安全聚合后端交互层
- 策略与客户端通过 HTTP 调用 Go 后端的 MKHE API。
- 后端负责密钥初始化、加密、同态聚合、解密、轮次清理和实验追踪。

5. 实验观测层
- `strategy_mkhe.py` 记录分轮次聚合与评估指标。
- 指标通过 Flower Result 与后端 `/experiments/event` 统一沉淀。

### 3.2 逻辑关系图

```mermaid
flowchart TD
    A[flwr run .] --> B[Flower Runtime]
    B --> C[ServerApp server_app.py]
    B --> D1[ClientApp client_app.py - client 0]
    B --> D2[ClientApp client_app.py - client 1]
    B --> D3[ClientApp client_app.py - client N]

    C --> E[Strategy Selection]
    E --> F1[MKHEWeightedAverageStrategy]
    E --> F2[MKHEGradientAccumulationStrategy]
    E --> F3[MKHEMomentumStrategy]
    F1 --> G[MKHEStrategy]
    F2 --> G
    F3 --> G

    C --> H[global_evaluate]
    D1 --> I[task.py model/data/train/test]
    D2 --> I
    D3 --> I
    C --> J[MKHE Backend HTTP API]
    D1 --> J
    D2 --> J
    D3 --> J
   G --> K[Metrics Logging]
```

### 3.3 设计核心思想

这套实现最关键的设计不是“把 Flower 改写了一遍”，而是：

- 保留 Flower 的轮次调度、消息通信和客户端编排能力。
- 在服务端聚合阶段引入自定义的安全聚合逻辑。
- 在客户端训练结束后，不直接返回明文参数，而是可选地改为返回密文标识和元数据。
- 在服务端收到客户端回传后，不使用 Flower 默认的明文聚合，而是通过 MKHE 后端执行加密聚合与解密，再在服务端应用具体策略规则。

因此，本项目的本质是：

**以 Flower 为联邦编排框架，以 `MKHEStrategy` 为自定义聚合控制器，以 MKHE 后端为安全聚合执行器。**

---

## 4. 各模块详细说明

## 4.1 `__init__.py`

内容非常简单，只声明包本身。

作用：

- 让 `pytorchexample` 成为可导入 Python 包。
- 使 `pyproject.toml` 中的 `pytorchexample.server_app:app`、`pytorchexample.client_app:app` 这类引用成立。

虽然它没有业务逻辑，但它是 Flower 组件可被正确发现和加载的基础。

---

## 4.2 `task.py`

`task.py` 是整个项目的“任务定义层”，负责把联邦学习里与具体模型和数据有关的内容统一抽象出来。

它承担四类职责：

1. 模型定义
2. 数据集名称归一化与数据预处理
3. 客户端数据划分与加载
4. 本地训练与评估函数

### 4.2.1 模型 `Net`

当前模型是一个简单 CNN：

- `conv1`: `3 -> 6`, kernel `5x5`
- `pool`: `2x2` 最大池化
- `conv2`: `6 -> 16`, kernel `5x5`
- `fc1`: `16*5*5 -> 120`
- `fc2`: `120 -> 84`
- `fc3`: `84 -> 10`

这个模型原生面向 CIFAR-10 的 `3x32x32` 输入。

### 4.2.2 为什么 MNIST/FashionMNIST 也能复用同一个模型

当前代码没有为 MNIST 和 FashionMNIST 单独定义灰度模型，而是通过变换把灰度图适配成 CIFAR 风格输入：

- 先 `Resize((32, 32))`
- 再 `ToTensor()`
- 然后 `repeat(3, 1, 1)` 把单通道复制成 3 通道
- 最后使用与 CIFAR 一致的三通道归一化

这意味着当前实现的一个重要工程取舍是：

**用统一模型结构服务三种数据集，通过输入变换而不是模型分支来做兼容。**

这样做的优点：

- 策略层完全不需要关心模型差异。
- 密文聚合的参数形状在所有数据集上保持统一范式。
- 服务端和客户端的参数结构完全一致。

### 4.2.3 数据集名称规范化

函数 `normalize_dataset_name` 将外部传入的字符串归一化到内部支持的三类：

- `cifar10`
- `mnist`
- `fashionmnist`

同时支持若干别名：

- `cifar-10 -> cifar10`
- `fashion-mnist -> fashionmnist`
- `fmnist -> fashionmnist`

这保证了不同运行命令写法不会影响底层逻辑。

### 4.2.4 本地数据目录兼容处理

对于 MNIST/FashionMNIST，代码并没有直接依赖在线下载，而是先尝试把已有的本地原始数据整理到 torchvision 期望的目录结构：

- `_prepare_mnist_like_layout`
- `_copy_if_exists`
- `_extract_gz_if_needed`

这是一个很重要的工程细节：

**当前代码优先适配仓库内已有数据，而不是强依赖联网下载。**

### 4.2.5 客户端数据划分 `load_data`

`load_data` 负责联邦场景下的客户端本地数据分区，逻辑如下：

1. 加载完整训练集。
2. 用固定随机种子 `42` 打乱索引。
3. 按 `num_partitions` 做 IID 均分。
4. 取当前 `partition_id` 对应切片。
5. 再把该客户端本地分区做 `8:2` 划分：
   - 80% 作为本地训练集
   - 20% 作为本地测试集

因此当前数据划分机制的特点是：

- 是 **IID 划分**，不是 Non-IID。
- 每个客户端有独立 train/test split。
- 可复现，因为随机种子固定。

### 4.2.6 服务器集中测试集 `load_centralized_dataset`

`load_centralized_dataset` 返回完整测试集的 DataLoader，用于服务端中心化评估。

这和客户端本地测试集不同：

- 客户端评估反映本地数据分布上的效果。
- 服务端评估反映全局统一测试集上的效果。

这也是为什么当前系统同时保留：

- `eval/federated/*`
- `eval/server/*`

两套指标。

### 4.2.7 本地训练 `train`

当前本地训练逻辑：

- 优化器：`SGD`
- 学习率：由外部配置传入
- 动量：固定 `0.9`
- 损失函数：`CrossEntropyLoss`

训练函数只返回一个标量：`avg_trainloss`。

这说明当前系统的客户端训练目标相对简单：

- 不返回梯度
- 不返回本地额外状态
- 只依赖模型参数训练后的结果和平均损失

### 4.2.8 模型评估 `test`

`test` 是客户端/服务端通用评估函数：

- 输入模型和测试集
- 输出平均 loss 与 accuracy

这使得本地评估与中心评估使用同一套指标计算逻辑，避免了指标定义不一致。

---

## 4.3 `client_app.py`

`client_app.py` 是 Flower 客户端节点的执行入口。它定义了两个 Flower hook：

- `@app.train()`
- `@app.evaluate()`

同时还承担了 MKHE 客户端侧的对接逻辑。

### 4.3.1 文件职责

该文件的职责可以概括为：

1. 读取 Flower 下发的模型参数和训练配置
2. 调用 `task.py` 完成本地训练
3. 按模式决定返回明文还是密文元数据
4. 在评估阶段对本地测试集进行推理并返回指标

### 4.3.2 Flower 客户端输入输出结构

客户端从 Flower 消息 `Message` 中读取：

- `content["arrays"]`: 当前全局模型参数
- `content["config"]` 或 `content["configs"]`: 配置信息

这里有一个兼容处理细节：

**客户端同时兼容 `config` 与 `configs` 两种 key。**

这是一种面向 Flower 版本差异的兼容设计。

### 4.3.3 训练阶段的两条路径

客户端训练逻辑有两条分支：

#### 路径 A：明文训练返回

当 `mkhe-enabled=false` 时：

- 客户端照常本地训练。
- 直接返回 `ArrayRecord(model.state_dict())`。
- 同时返回：
  - `num_examples`
  - `train_loss`

这条路径对应普通 FedAvg 风格训练。

#### 路径 B：MKHE 安全聚合返回

当 `mkhe-enabled=true` 时：

1. 客户端先训练出本地模型参数。
2. 用 `_flatten_state_dict` 将 `state_dict` 拉平成一维 `float` 序列。
3. 同时构造 `tensor_meta`，记录每个张量的：
   - 名称 `name`
   - 原始形状 `shape`
   - 展平长度 `numel`
4. 调用 MKHE 后端 `/encrypt`：
   - 发送 `client_id`
   - 发送 `weights`
   - 发送 `round`
   - 发送 `weight_count`
5. 后端返回：
   - `cipher_ids`
   - `chunk_count`
6. 客户端把这些信息封装到 `mkhe_payload` 中。
7. 最终不是返回模型张量，而是返回一个带 `opaque bytes` 的 `ArrayRecord`：
   - key 为 `mkhe_payload`
   - data 为序列化后的 JSON bytes

这个设计非常关键，因为它意味着：

**在 MKHE 模式下，Flower 的消息通道传的不是模型权重本身，而是“密文引用与结构元信息”。**

### 4.3.4 为什么客户端需要 `tensor_meta`

因为加密前参数被拉平成一维向量，而服务端解密后需要恢复成 PyTorch `state_dict`，所以必须保留：

- 每个参数名
- 每个参数的 shape
- 每个参数的元素个数

否则服务端只拿到一串浮点数，无法知道应如何恢复为卷积核和全连接层权重。

### 4.3.5 客户端实验事件记录

客户端在 MKHE 模式下还会通过 `/experiments/event` 额外写入 `client_train` 事件，记录：

- `train_loss`
- `num_examples`
- `local_train_ms`
- `output_cipher_count`

这补齐了服务端看不到的“客户端本地训练耗时”维度。

### 4.3.6 评估阶段

`@app.evaluate()` 的逻辑更直观：

1. 读取服务端下发的模型参数。
2. 加载当前客户端自己的测试 split。
3. 调用 `task.test`。
4. 返回：
   - `test_loss`
   - `accuracy`
   - `num-examples`

这使服务端可以做联邦式评估聚合。

### 4.3.7 客户端在整个系统中的角色

当前客户端不是一个复杂的“自带策略节点”，而是一个标准的本地执行单元：

- 负责训练
- 负责本地评估
- 在 MKHE 模式下负责把本地结果加密上传

真正的策略判断和服务器端更新规则不在客户端，而在服务端策略层。

---

## 4.4 `server_app.py`

`server_app.py` 是整个联邦训练的编排入口。

它负责：

1. 读取运行配置
2. 构建初始全局模型
3. 选择使用哪一个策略类
4. 启动 Flower 轮次流程
5. 提供中心化评估函数

### 4.4.1 核心入口

`app = ServerApp()` 声明服务端组件。

`@app.main()` 修饰的 `main(grid, context)` 是 Flower 运行时调用的服务端主入口。

### 4.4.2 运行配置解析

服务端从 `context.run_config` 读取大量参数，主要分为五类：

1. 基础训练参数
- `num-server-rounds`
- `learning-rate`

2. 数据集与策略选择参数
- `dataset`
- `ds`
- `aggregation-method`
- `strategy`
- `st`

3. 自定义聚合超参数
- `aggregation-server-lr`
- `aggregation-momentum-beta`
- `aggregation-accum-steps`

4. MKHE 后端连接参数
- `mkhe-backend-url`
- `mkhe-logN`
- `mkhe-decrypt-mode`
- `mkhe-client-ids`
- `mkhe-enabled`

5. 实验追踪参数
- `mkhe-experiment-enable`
- `mkhe-experiment-id`
- `mkhe-experiment-name`
- `mkhe-experiment-description`
- `mkhe-experiment-tags`
- `mkhe-experiment-auto-start`
- `mkhe-experiment-auto-stop`

### 4.4.3 短参数设计

当前代码支持短参数：

- `ds`: 数据集
- `st`: 策略

并且解析顺序是：

1. 先读 `ds` / `st`
2. 再读 `dataset` / `strategy`
3. 最后回退到默认值

这保证了命令：

```bash
flwr run . --run-config 'ds="mnist" st="momentum"'
```

能够覆盖默认配置。

### 4.4.4 策略别名规范化

函数 `_normalize_strategy_name` 负责把多个别名统一成三个内部标识：

- `weighted_average`
- `gradient_accumulation`
- `momentum`

例如：

- `fedavg -> weighted_average`
- `wa -> weighted_average`
- `ga -> gradient_accumulation`
- `mom -> momentum`

这让命令层的写法更灵活，但内部策略实现保持单一。

### 4.4.5 策略类选择

如果 `mkhe_enabled` 为真，则服务端通过映射表选择：

- `weighted_average -> MKHEWeightedAverageStrategy`
- `gradient_accumulation -> MKHEGradientAccumulationStrategy`
- `momentum -> MKHEMomentumStrategy`

如果 `mkhe_enabled` 为假，则直接回退到 Flower 自带的 `FedAvg()`。

这意味着当前系统并不总是强制使用 MKHE 策略，而是保留了普通 FedAvg 基线模式。

### 4.4.6 服务端下发给客户端的配置

调用 `strategy.start(...)` 时，服务端会构造两份配置：

#### `train_config`

- `lr`
- `mkhe-enabled`
- `dataset`

#### `evaluate_config`

- `mkhe-enabled`
- `dataset`

这说明服务端明确地把“当前数据集”和“是否启用 MKHE”广播给客户端。

### 4.4.7 全局评估 `global_evaluate`

`global_evaluate(server_round, arrays)` 的执行逻辑：

1. 用当前全局参数恢复一个 `Net()`。
2. 加载 `_ACTIVE_DATASET` 对应的完整测试集。
3. 在 CPU 上执行 `task.test`。
4. 返回 `MetricRecord({"accuracy": ..., "loss": ...})`。

这部分是服务端统一评估口径的关键。

---

## 4.5 `strategy_mkhe.py`

这是整个框架最核心的文件。

它不是简单继承 Flower `FedAvg` 后改一点点，而是实现了完整的：

- MKHE 后端通信
- 三种聚合规则
- 轮次主循环
- 评估与收尾
- 运行指标记录
- 实验事件追踪

### 4.5.1 类定位

`MKHEStrategy(FedAvg)` 的含义不是“完全使用 Flower 默认 FedAvg”，而是：

- 复用 Flower 策略接口与消息调度入口
- 但重写聚合流程
- 尤其是重写 `start()`，把核心训练循环掌握在自己手里

实际上，文件末尾还显式把 `aggregate_train` 设为 `NotImplementedError`，表明当前策略不走默认 `FedAvg.aggregate_train` 路径，而是走自定义 `_aggregate_train_mkhe(...)`。

### 4.5.2 初始化阶段状态

构造函数里维护了多类状态：

1. MKHE 配置
- 后端 URL
- client ids
- logN
- decrypt mode

2. 聚合策略配置
- `aggregation_method`
- `agg_server_lr`
- `agg_momentum_beta`
- `agg_accum_steps`

3. 实验与日志配置
- experiment enabled / id / name / tags
- auto start / stop

4. 训练过程状态
- `_mkhe_initialized`
- `_experiment_started_by_strategy`
- `_momentum_buffer`
- `_grad_accumulator`
- `_grad_accum_count`
- `best_acc_so_far`

这些状态说明：

**`MKHEStrategy` 既是策略执行器，也是轮次状态机。**

### 4.5.3 策略标准化与参数保护

函数 `_normalize_aggregation_method` 对策略名进行规范化，并限制只允许三种内部策略。

如果传入未支持的策略，直接抛异常。这是对运行配置错误的主动防御。

### 4.5.4 运行指标设计

当前实现已经移除第三方实验平台记录逻辑，保留两条主观测链路：

- Flower Result 中的 `train_metrics_clientapp` / `evaluate_metrics_clientapp` / `evaluate_metrics_serverapp`
- 后端实验事件接口 `/experiments/event`

训练可观测数据仍按命名空间组织：

- `train/*`
- `comm/*`
- `strategy/*`
- `eval/federated/*`
- `eval/server/*`
- 兼容主指标 `accuracy/loss/avg_train_loss`

这说明当前日志设计是结构化的，不是随意把不同阶段的数字写到同一组 key 里。

### 4.5.5 三种服务器端更新规则

真正的“策略差异”集中在 `_apply_aggregation_method(...)`。

这里有一个很重要的理解点：

**MKHE 后端返回的是“解密后的平均模型状态”，而不是直接替代全局状态的最终唯一结果。最终如何更新全局模型，由服务器端策略再决定。**

设：

- 当前全局模型为 $w_t$
- 后端解密恢复的平均模型为 $\bar{w}_t$
- 更新量为 $u_t = \bar{w}_t - w_t$

#### 1. Weighted Average

逻辑：

- 直接采用解密后的平均模型。

等价于：

$$
w_{t+1} = \bar{w}_t
$$

这是最接近标准 FedAvg 的路径。

#### 2. Gradient Accumulation

逻辑：

- 先计算每轮更新量 $u_t$。
- 把它加到服务器缓冲区 `_grad_accumulator`。
- 只有当累计次数达到 `agg_accum_steps` 时，才真正应用更新。
- 应用时对累计更新取平均，再乘服务器学习率。

可写成：

$$
u_t = \bar{w}_t - w_t
$$

若尚未达到累计阈值：

$$
w_{t+1} = w_t
$$

达到阈值后：

$$
w_{t+1} = w_t + \eta \cdot \frac{1}{k}\sum_{i=1}^{k}u_i
$$

其中：

- $\eta$ 是 `agg_server_lr`
- $k$ 是当前累计步数

这是一种“服务器端延迟应用”策略。

#### 3. Momentum

逻辑：

- 使用 `_momentum_buffer` 维护速度向量。
- 每轮更新：

$$
v_t = \beta v_{t-1} + (\bar{w}_t - w_t)
$$

$$
w_{t+1} = w_t + \eta v_t
$$

其中：

- $\beta$ 是 `agg_momentum_beta`
- $\eta$ 是 `agg_server_lr`

这相当于在服务器端对聚合结果使用动量平滑。

### 4.5.6 MKHE 后端通信封装

`_mkhe_request` 是统一 HTTP 调用入口。

作用：

- 自动拼接后端 URL
- 可自动附带 `experiment_id`
- 处理 HTTP 错误与业务错误
- 标准化返回体

策略里所有后端调用都经过它。

### 4.5.7 实验追踪控制

#### `_start_experiment_if_needed`

如果开启了实验追踪且没有外部提供 `experiment_id`，则调用：

- `/experiments/start`

自动创建实验。

#### `_stop_experiment_if_needed`

如果实验是策略自己创建的，训练结束后调用：

- `/experiments/stop`

#### `_record_experiment_event`

在训练过程中持续写入事件到后端，包括：

- `round_secure_aggregate`
- `federated_evaluate`
- `accuracy_eval`
- `training_complete`
- `round_finish` 失败等

这使实验追踪统一落在后端实验日志系统中。

### 4.5.8 MKHE 系统初始化

`_init_mkhe_system` 调用：

- `/system/init`

并传入：

- `logN`
- `client_ids`

如果没有显式配置 client ids，则 `_build_default_client_ids` 会默认生成：

- `client_0 ... client_9`

### 4.5.9 客户端密文分组 `_build_cipher_groups`

由于一个模型参数向量可能超过同态加密 slot 上限，所以客户端加密结果可能被切成多个 chunk。

服务端聚合前需要把所有客户端的 chunk 按索引对齐：

- 第 0 个 chunk 放在一组
- 第 1 个 chunk 放在一组
- ...

返回结构是：

```text
[
  [client0_chunk0, client1_chunk0, ...],
  [client0_chunk1, client1_chunk1, ...],
  ...
]
```

这一步是安全聚合能够正确对齐模型参数的关键。

### 4.5.10 解密后恢复模型 `_restore_state_dict_from_weights`

解密完成后服务端得到一维浮点数组，利用客户端回传的 `tensor_meta` 恢复为：

- 参数名 -> Tensor

这一步把密文后端结果重新接入 PyTorch 模型世界。

### 4.5.11 两种解密模式 `_decrypt_aggregated`

支持两种模式：

#### centralized

调用：

- `/decrypt`

直接完成解密。

#### distributed

按参与客户端顺序调用：

- `/decrypt/partial`
- `/decrypt/partial`
- ...
- `/decrypt/final`

这体现了“分布式解密”模式下，各方逐步参与消除密钥贡献。

### 4.5.12 轮次收尾 `_finish_round`

每轮结束后执行：

- `/cipher/cleanup`
- `/round/advance`

作用：

- 清理本轮密文
- 推进后端轮次状态

### 4.5.13 核心聚合 `_aggregate_train_mkhe`

这是整个安全聚合训练最关键的函数。

执行步骤：

1. 遍历所有客户端回复。
2. 从 `ArrayRecord["mkhe_payload"]` 中解析 JSON。
3. 收集：
   - `cipher_ids`
   - `weight_count`
   - `tensor_meta`
   - `client_id`
4. 从客户端 metrics 中统计：
   - `num_examples`
   - `train_loss`
5. 构造 `cipher_groups`。
6. 调用 `/aggregate` 获取聚合密文。
7. 根据解密模式调用 `_decrypt_aggregated`。
8. 恢复解密后的平均模型 `averaged_state_dict`。
9. 调用 `_apply_aggregation_method` 应用具体策略。
10. 生成新的 `ArrayRecord`。
11. 构造一份丰富的 `MetricRecord`，其中包括：
   - 参与方数量
   - 输入/输出密文数
   - 聚合耗时
   - 解密耗时
   - 服务器更新耗时
   - 总加密计算耗时
   - 估算通信引用开销
   - 策略行为指标

换句话说，这个函数同时完成三件事：

1. 后端安全聚合
2. 策略更新应用
3. 训练过程指标生成

### 4.5.14 主训练循环 `start`

`start(...)` 是整个服务端训练主循环，逻辑顺序如下：

1. 规范化 train/evaluate config
2. 启动实验追踪
3. 初始化 MKHE 系统
4. 记录策略启动日志
5. 进行 round 0 的服务器中心评估
7. 对于每一轮 `1..num_rounds`：
   - `configure_train`
   - `grid.send_and_receive(train_messages)`
   - `_aggregate_train_mkhe(...)`
   - 记录训练聚合指标
   - `configure_evaluate`
   - `grid.send_and_receive(evaluate_messages)`
   - `aggregate_evaluate(...)`
   - 服务端 `evaluate_fn` 中心评估
   - 调用 `_finish_round`
8. 训练结束后记录：
   - `training_complete`
9. finally 中停止实验追踪

这个 `start()` 基本等价于“自定义版 Flower 服务端主循环”。

---

## 4.6 三个策略包装文件

三个文件都非常薄，只做一件事：

**把 `aggregation_method` 固定为某个值。**

### `strategy_weighted_average.py`

- 定义 `MKHEWeightedAverageStrategy`
- 在 `__init__` 中注入 `aggregation_method = "weighted_average"`

### `strategy_gradient_accumulation.py`

- 定义 `MKHEGradientAccumulationStrategy`
- 在 `__init__` 中注入 `aggregation_method = "gradient_accumulation"`

### `strategy_momentum.py`

- 定义 `MKHEMomentumStrategy`
- 在 `__init__` 中注入 `aggregation_method = "momentum"`

它们本身不重复实现聚合逻辑，而是把公共逻辑都收敛到 `MKHEStrategy`。

这样设计的好处是：

- 策略文件清晰分离
- 运行时选择更直观
- 公共代码集中维护
- 避免三份策略实现重复

---

## 5. 服务端与客户端之间的关系

### 5.1 在 Flower 中的关系

当前实现里：

- `ServerApp` 是控制平面
- `ClientApp` 是执行平面

服务端负责：

- 初始化训练
- 下发当前全局模型
- 下发训练与评估配置
- 接收客户端回传
- 执行安全聚合
- 更新全局模型
- 启动下一轮

客户端负责：

- 根据服务端给的参数加载模型
- 在本地数据上训练
- 在本地数据上评估
- 视模式返回明文参数或密文引用

### 5.2 当前实现中的信息流

#### 服务端 -> 客户端

下发内容：

- 当前全局模型参数 `arrays`
- 训练配置 `train_config`
- 评估配置 `evaluate_config`
- 当前轮次 `server_round`
- 当前策略名 `aggregation-method`
- 当前实验 ID（如有）

#### 客户端 -> 服务端

训练返回内容：

- 明文模式：训练后 `state_dict`
- MKHE 模式：`mkhe_payload` bytes
- 公共指标：`train_loss`, `num_examples`

评估返回内容：

- `test_loss`
- `accuracy`
- `num-examples`

### 5.3 谁决定策略

不是客户端决定，也不是后端决定。

**策略选择权完全在服务端。**

客户端只被动执行服务端指定的训练和上报流程。后端也只负责加密/聚合/解密，不负责决定使用哪一种服务器更新规则。

---

## 6. 分布式训练完整流程

下面按“启动阶段”和“单轮阶段”说明完整流程。

## 6.1 启动阶段

1. 执行：

```bash
flwr run .
```

2. Flower 根据 `pyproject.toml` 加载：
- `pytorchexample.server_app:app`
- `pytorchexample.client_app:app`

3. `server_app.main()` 读取运行配置。

4. 服务端根据 `mkhe-enabled` 与策略名实例化具体策略对象。

5. 策略执行：
- 启动实验追踪
- 初始化 MKHE 后端密钥系统

6. 服务端创建初始全局模型参数。

7. 进入 `strategy.start(...)` 主训练循环。

## 6.2 第 0 轮：全局初始评估

在正式训练轮次开始前，服务端会对初始模型执行一次中心化评估：

- 记为 round 0
- 写入 `result.evaluate_metrics_serverapp[0]`
- 如精度更优则保存 checkpoint

这一点很有价值，因为它给出了训练前基线。

## 6.3 每一轮训练阶段

设当前为第 $t$ 轮。

### 步骤 1：服务端配置训练消息

服务端调用 `configure_train(...)`，构造发送给客户端的训练消息。

内容包括：

- 当前全局模型参数
- 学习率
- 是否启用 MKHE
- 数据集名
- 当前 server round
- 策略名
- experiment id

### 步骤 2：客户端本地训练

客户端收到消息后：

1. 恢复模型参数
2. 加载自己本地的数据分区
3. 执行若干 epoch 本地训练
4. 得到本地训练损失和更新后模型

### 步骤 3：客户端返回明文或密文引用

#### 明文模式

客户端直接返回本地模型参数。

#### MKHE 模式

客户端：

1. 展平参数
2. 记录 `tensor_meta`
3. 请求后端 `/encrypt`
4. 返回 `mkhe_payload`

### 步骤 4：服务端执行安全聚合

服务端收到所有客户端回复后：

1. 解析每个客户端 `mkhe_payload`
2. 构造 `cipher_groups`
3. 调用后端 `/aggregate`
4. 调用 `/decrypt` 或 `/decrypt/partial + /decrypt/final`
5. 恢复平均模型参数

### 步骤 5：服务端应用具体策略更新规则

这一步是当前自定义聚合框架与“仅安全求平均”最大的差别：

- 如果是 `weighted_average`，直接采用平均结果
- 如果是 `gradient_accumulation`，可能先缓存不更新
- 如果是 `momentum`，则用动量缓冲更新

也就是说：

**同态后端只给出聚合后的平均状态，最终全局模型如何更新由服务端策略层决定。**

### 步骤 6：联邦评估

服务端再向客户端下发评估消息：

- 客户端在本地 test split 上评估
- 服务端通过 `aggregate_evaluate(...)` 聚合得到联邦评估指标

### 步骤 7：服务端中心评估

服务端调用 `global_evaluate(...)`：

- 在统一完整测试集上评估全局模型
- 得到 `accuracy/loss`

### 步骤 8：日志、实验追踪与收尾

服务端本轮结束时会：

- 写入 Flower Result round metrics
- 写入 experiment events
- 可保存最佳模型 checkpoint
- 调用 `/cipher/cleanup`
- 调用 `/round/advance`

### 步骤 9：下一轮继续

重复上述过程直到 `num_rounds` 结束。

## 6.4 训练结束

结束后策略会：

- 输出最终结果汇总
- 写入 `training_complete` 事件
- 停止 experiment

---

## 7. 策略选择机制

这是你当前系统里最重要的一个运行机制之一。

## 7.1 配置入口

默认配置在 `pyproject.toml`：

- `strategy = "weighted_average"`
- `st = "weighted_average"`
- `aggregation-method = "weighted_average"`

可以在运行时覆盖。

## 7.2 运行时命令

例如：

```bash
flwr run . --run-config 'ds="mnist" st="momentum"'
```

或者：

```bash
bash scripts/run_one_experiment.sh fashionmnist gradient_accumulation
```

## 7.3 解析优先级

当前代码里：

- `dataset` 优先读 `ds`
- `strategy` 优先读 `st`

即：

```text
ds > dataset > default
st > strategy > aggregation-method > default
```

## 7.4 运行时类映射

服务端根据规范化后的策略名选择具体类：

- `weighted_average -> MKHEWeightedAverageStrategy`
- `gradient_accumulation -> MKHEGradientAccumulationStrategy`
- `momentum -> MKHEMomentumStrategy`

## 7.5 策略选择和 MKHE 开关的关系

如果：

- `mkhe-enabled=true`

则使用自定义 MKHE 策略体系。

如果：

- `mkhe-enabled=false`

则直接退化为 Flower 默认 `FedAvg()`。

因此当前项目存在两条大的运行模式：

1. Plaintext FedAvg 基线
2. MKHE 自定义安全聚合模式

---

## 8. 三种策略的专业解释

## 8.1 Weighted Average

定位：

- 最接近标准 FedAvg 的服务器端更新方式。
- 适合作为基线策略。

特点：

- 无额外缓冲状态
- 无延迟应用
- 无动量
- 后端平均结果直接作为新全局参数

适合用途：

- 基准实验
- 与 plaintext FedAvg 对齐比较
- 作为其它高级策略的参照组

## 8.2 Gradient Accumulation

定位：

- 通过服务器端累计多个轮次的更新，再统一应用。

特点：

- 维护 `_grad_accumulator`
- 维护 `_grad_accum_count`
- 在累计未满时，本轮可能“安全聚合已完成，但全局模型不更新”

这类策略的意义在于：

- 对 noisy update 更稳健
- 能模拟更平滑的服务器端优化过程

需要注意：

- `strategy/pending=1` 时不表示失败，而表示累计中
- 此时 round 已完成，但模型参数保持上一版本

## 8.3 Momentum

定位：

- 用服务器端动量缓冲平滑聚合更新

特点：

- 维护 `_momentum_buffer`
- 记录 `strategy_velocity_norm`
- 记录 `strategy_update_norm`

意义：

- 抑制短期波动
- 增强更新方向稳定性
- 适合噪声较大或轮次较少时的服务器端更新

---

## 9. 当前框架中的服务端与后端关系

MKHE 后端不是 Flower 节点，而是外部安全聚合服务。

它在当前实现中承担的职责是：

1. 初始化密钥系统：`/system/init`
2. 客户端权重加密：`/encrypt`
3. 同态聚合：`/aggregate`
4. 集中式解密：`/decrypt`
5. 分布式部分解密：`/decrypt/partial`
6. 最终解密：`/decrypt/final`
7. 密文清理：`/cipher/cleanup`
8. 推进轮次：`/round/advance`
9. 实验追踪：`/experiments/*`

当前系统的责任边界非常清楚：

- Flower 负责联邦编排
- PyTorch 负责模型训练
- `MKHEStrategy` 负责服务端策略控制
- Go 后端负责安全聚合密码学执行

---

## 10. 当前实现的几个关键工程特点

### 10.1 优点

1. 结构清晰
- 客户端、服务端、策略、任务定义分层明确。

2. 策略扩展方便
- 新策略只需继承 `MKHEStrategy` 或扩展 `_apply_aggregation_method`。

3. 明文与密文路径共存
- 易于做基线对照实验。

4. 多数据集统一
- 同一模型和数据接口兼容 CIFAR10、MNIST、FashionMNIST。

5. 观测能力强
- 同时有 Flower Result 指标和后端实验事件。

### 10.2 当前约束

1. 当前默认数据划分是 IID，不是 Non-IID。
2. 模型结构较简单，主要用于实验验证。
3. 所有数据集都适配到统一 CNN，而不是为不同数据集定制模型。
4. `MKHEStrategy` 的主循环较重，逻辑高度集中在一个文件中，后续若功能继续增加，可能需要继续拆分。
5. 当前自定义聚合仍建立在“后端先返回平均模型”的范式上，而不是直接在密文域实现更复杂的服务器优化器。

---

## 11. 如果把这套框架一句话讲清楚

可以概括为：

**当前项目是在 Flower 联邦编排框架之上，构建了一套以 `MKHEStrategy` 为中心的服务器端自定义安全聚合体系：客户端负责本地训练和可选加密上传，服务端负责轮次控制、聚合策略应用和全局评估，MKHE 后端负责密文聚合与解密，三种策略则在服务端对解密后的平均模型执行不同的更新规则。**

---

## 12. 推荐阅读顺序

如果要真正理解这套代码，建议按以下顺序读：

1. `task.py`
- 先搞清楚模型、数据、训练与评估。

2. `client_app.py`
- 再看客户端如何训练、如何加密上传。

3. `server_app.py`
- 再看服务端如何读配置、选策略、启动训练。

4. `strategy_mkhe.py`
- 最后深入安全聚合主流程和三种策略细节。

5. 三个包装策略文件
- 确认运行时为何能按策略名切换实现。

---

## 13. 实际运行示例

### 13.1 使用默认配置运行

```bash
flwr run .
```

### 13.2 指定数据集和策略

```bash
flwr run . --run-config 'ds="mnist" st="momentum"'
```

### 13.3 使用简化脚本运行单次实验

```bash
bash scripts/run_one_experiment.sh fashionmnist weighted_average
```

这会自动生成易区分的日志文件，例如：

```text
outputs/result/20260317_145205_mnist_momentum.log
```

---

## 14. 总结

从代码实现角度看，你当前这套自定义 Flower 聚合框架已经不是一个“简单改了 FedAvg 的例子”，而是一套比较完整的实验级联邦训练架构，具备以下能力：

- 多数据集统一训练
- Flower 服务端/客户端标准化编排
- 明文与 MKHE 两种训练模式切换
- 三种服务器端聚合更新策略切换
- 分布式解密与集中式解密切换
- 实验后端与本地日志双重观测
- 自动化日志、轮次清理和最优模型保存

如果后续你还要继续扩展，这套架构最自然的下一步是：

- 把 `strategy_mkhe.py` 再按职责拆成“后端通信、服务器优化规则、日志追踪”三个模块
- 增加 Non-IID 数据划分策略
- 为不同数据集提供更合适的模型结构
- 增加更多服务器端优化规则

但就当前实现而言，这份代码已经构成了一套完整且专业的自定义 Flower 安全聚合训练框架。