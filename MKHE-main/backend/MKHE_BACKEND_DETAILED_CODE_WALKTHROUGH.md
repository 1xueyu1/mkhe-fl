# MKHE 后端源码级详解（面向 Flower 全流程对接）

本文档基于当前仓库代码，按“模块 -> 关键结构 -> 核心流程 -> 接口 -> Flower 通信 -> 三策略实现细节”的顺序，系统讲解后端实现。

目标读者：
- 需要把 Flower 训练、联邦评估、中心评估与 MKHE 后端完整打通的人
- 需要二次开发聚合策略、实验统计、评估逻辑的人

---

## 1. 仓库全局结构（与后端相关）

从仓库根目录看，和后端最相关的部分有：

- Go 模块配置： [go.mod](../go.mod)
- 同态加密实现： [mkckks](../mkckks) 、 [mkrlwe](../mkrlwe)
- 后端服务： [backend/main.go](main.go) 、 [backend/service.go](service.go) 、 [backend/types.go](types.go) 、 [backend/experiment.go](experiment.go)
- 后端测试： [backend/backend_test.go](backend_test.go) 、 [backend/experiment_test.go](experiment_test.go)
- 后端绘图脚本： [backend/plot_experiment.py](plot_experiment.py)
- 后端/Flower 对接文档： [backend/mkhe_backend_flower_fullflow_reference.md](mkhe_backend_flower_fullflow_reference.md)

Go 模块依赖说明见 [go.mod](../go.mod#L1)：
- 模块名： `mk-lattigo`
- 语言版本： `go 1.13`
- 关键依赖：`lattigo/v2`（CKKS 原语）

---

## 2. 后端总体分层架构

### 2.1 HTTP 接入层

在 [backend/main.go](main.go#L89) 到 [backend/main.go](main.go#L614) 中实现。

职责：
- 接收 Flower/客户端请求
- 参数校验
- 调用 Service 或 ExperimentTracker
- 把结果包装成统一响应结构 `Response`
- 写入实验事件（自动埋点）

### 2.2 加密与聚合核心层（HEService）

定义在 [backend/service.go](service.go#L98) 的 `HEService`。

职责：
- 初始化多方密钥和 CKKS 参数
- 模型加密（自动分 chunk）
- 同态聚合（sum/avg）
- 集中式解密与分布式解密
- 三种服务器聚合策略更新（weighted_average / gradient_accumulation / momentum）
- 联邦评估聚合
- 中心评估 best accuracy 跟踪

### 2.3 实验追踪层（ExperimentTracker）

定义在 [backend/experiment.go](experiment.go#L68) 的 `ExperimentTracker`。

职责：
- 实验生命周期（start/stop/active/list）
- 事件持久化（events.jsonl）
- 汇总统计（summary.json）
- 导出 CSV
- 提供画图数据
- 跨实验策略对比（strategy-compare）

### 2.4 类型契约层（types.go）

定义了全部 API 的请求/响应结构，集中在 [backend/types.go](types.go)。

好处：
- 接口契约集中可查
- handler/service 共享强类型结构
- Flower 侧按此构造 JSON，避免字段漂移

---

## 3. 模块逐段讲解

## 3.1 types.go：接口契约与数据模型

核心结构按功能分组：

1. 通用响应
- [backend/types.go](types.go#L7) `Response`

2. 系统与客户端管理
- `InitRequest/InitResponse`
- `SystemStatusResponse`
- `RegisterClientRequest/Response`

3. 训练主链路（加密/聚合/解密）
- [backend/types.go](types.go#L89) `AggregateRequest`
- `EncryptModelRequest/Response`
- `DecryptRequest/Response`
- `PartialDecryptRequest/Response`
- `FinalDecryptRequest`

4. 三策略更新 API
- [backend/types.go](types.go#L117) `AggregateUpdateRequest`
- [backend/types.go](types.go#L131) `AggregateUpdateResponse`

5. Evaluate API（你这次恢复的重点）
- 客户端评估聚合：
  - [backend/types.go](types.go#L152) `EvaluateClientMetric`
  - [backend/types.go](types.go#L159) `FederatedEvaluateRequest`
  - [backend/types.go](types.go#L169) `FederatedEvaluateResponse`
- 服务器中心评估：
  - [backend/types.go](types.go#L186) `ServerEvaluateRequest`
  - [backend/types.go](types.go#L198) `ServerEvaluateResponse`

6. 实验追踪
- 事件上报： [backend/types.go](types.go#L336) `ExperimentEventRequest`
- 事件实体：`ExperimentEvent`
- summary/list/events/plot-data 结构体
- 策略对比结果结构体

---

## 3.2 service.go：加密、聚合、解密、策略、评估

### 3.2.1 核心状态结构

- 密文条目： [backend/service.go](service.go#L72) `CipherEntry`
  - 存密文对象、客户端、轮次、层标签、chunk 索引

- 策略状态： [backend/service.go](service.go#L81) `AggregationState`
  - `AccumBuffer`：梯度累加缓冲
  - `Velocity`：动量向量
  - `AccumSteps`：已累加步数

- 中心评估最优状态： [backend/service.go](service.go#L87) `ServerEvalBestState`
  - `BestAccuracy`、`BestRound`、`CheckpointPath`

- 主服务： [backend/service.go](service.go#L98) `HEService`
  - HE 组件、联邦状态、策略状态、评估最优状态

### 3.2.2 初始化与客户端注册

- 初始化入口： [backend/service.go](service.go#L146) `Init`
  - 根据 `logN` 选择参数
  - 构建 keygen/encryptor/decryptor/evaluator
  - 为初始客户端生成密钥并注册
  - 重置：轮次、密文存储、策略状态、评估状态

- 客户端注册：
  - 内部生成密钥： [backend/service.go](service.go#L192) `registerClientUnsafe`
  - 对外接口： [backend/service.go](service.go#L207) `RegisterClient`

### 3.2.3 加密流程（自动分 chunk）

- 实现： [backend/service.go](service.go#L237) `EncryptModel`

逻辑：
1. 校验系统已初始化、客户端公钥存在
2. 计算 `chunkCount = ceil(len(weights)/slots)`
3. 每个 chunk：
   - 把 float64 转 complex128（虚部 0）
   - 编码到 message
   - 用客户端公钥加密
   - 生成 cipher_id 存入内存
4. 返回 `cipher_ids` 和 `chunk_count`

这正对应 Flower 客户端训练后“明文权重 -> 密文引用”的上传流程。

### 3.2.4 同态聚合（sum / average）

- 实现： [backend/service.go](service.go#L299) `Aggregate`

逻辑：
1. 输入是 `cipher_groups`（按 chunk 对齐）
2. 每组先取首个密文拷贝为 `result`
3. 对其余密文逐个 `AddNew`
4. 若 `average=true`，再乘 `1/N` 并 `Rescale`
5. 每个 chunk 生成一个聚合密文 ID

这一步完成 MKHE 的密态聚合核心。

### 3.2.5 三策略更新（后端明文策略层）

- 实现： [backend/service.go](service.go#L404) `ApplyAggregationStrategy`

输入本质：
- 当前全局权重 `w_t` (`current_weights`)
- 本轮密态聚合+解密得到的平均权重 `w_avg` (`averaged_weights`)

统一先计算：
- $\delta_t = w_{avg} - w_t$

#### A. Weighted Average

代码分支：`case AggregationMethodWeightedAverage`

- 更新：$w_{t+1} = w_{avg}$
- 行为：直接替换
- 返回：`Applied=true`

#### B. Gradient Accumulation

代码分支：`case AggregationMethodGradientAccum`

- 维护缓冲：`AccumBuffer += delta_t`
- 计步：`AccumSteps++`
- 到阈值 `accum_steps` 时应用：
  - $w_{t+1} = w_t + \eta \cdot \sum \delta$
  - 清空缓冲、步数归零
- 未到阈值时：
  - `Applied=false`
  - 全局参数不更新

#### C. Momentum

代码分支：`case AggregationMethodMomentum`

- 速度更新：$v_t = \beta v_{t-1} + \delta_t$
- 参数更新：$w_{t+1} = w_t + \eta v_t$

#### 辅助机制

- 状态键：同一个 `state_key` 共享一套 buffer/velocity
- 重置：`reset_state=true` 可清状态
- 诊断指标：返回并记录 `delta_l2`、`velocity_l2`、`buffer_l2` 等

### 3.2.6 evaluate 实现（你要求恢复的部分）

#### 1) 联邦评估聚合

- 实现： [backend/service.go](service.go#L517) `AggregateFederatedEvaluate`

逻辑：
1. 过滤 `num_examples <= 0` 的客户端
2. 按样本数做加权平均：
   - $accuracy = \frac{\sum a_i n_i}{\sum n_i}$
   - $test\_loss = \frac{\sum l_i n_i}{\sum n_i}$
3. 同时给出客户端精度分布统计：
   - 最小精度、最大精度、标准差

这对应 Flower 的 `aggregate_evaluate` 阶段。

#### 2) 中心评估记录

- 实现： [backend/service.go](service.go#L589) `RecordServerEvaluate`

逻辑：
1. 按 state key（优先 `state_key`，否则 `dataset|strategy`）区分一条实验线
2. 比较当前 `accuracy` 与历史 best
3. 更新 `BestAccuracy/BestRound/CheckpointPath`
4. 返回：是否新 best、提升值 `improvement`

这对应 Flower `evaluate_fn` 阶段。

### 3.2.7 解密与轮次管理

- 集中式解密： [backend/service.go](service.go#L643) `Decrypt`
- 分布式部分解密： [backend/service.go](service.go#L681) `PartialDecrypt`
- 分布式最终解密： [backend/service.go](service.go#L734) `FinalDecrypt`
- 清理密文： [backend/service.go](service.go#L813) `Cleanup`
- 推进轮次： [backend/service.go](service.go#L832) `AdvanceRound`
- 状态查询： [backend/service.go](service.go#L845) `GetStatus`

---

## 3.3 main.go：所有接口 handler 实现逻辑

### 3.3.1 统一模式

几乎所有 handler 都是同一模板：
1. 校验 HTTP method
2. 解析 JSON 请求
3. 校验关键参数
4. 调 service/tracker
5. 自动记录事件（成功/失败）
6. 返回统一 `Response`

### 3.3.2 训练主链路接口

- 初始化： [backend/main.go](main.go#L89) `initHandler`
- 加密： [backend/main.go](main.go#L173) `encryptModelHandler`
- 聚合： [backend/main.go](main.go#L206) `aggregateHandler`
- 策略更新： [backend/main.go](main.go#L239) `aggregateUpdateHandler`
- 解密： [backend/main.go](main.go#L413) `decryptHandler`
- 分布式解密： [backend/main.go](main.go#L441) 、 [backend/main.go](main.go#L469)
- 清理与轮次： [backend/main.go](main.go#L531) 、 [backend/main.go](main.go#L553)

### 3.3.3 evaluate 接口

- 联邦评估聚合： [backend/main.go](main.go#L300) `federatedEvaluateHandler`
  - 事件名：`federated_evaluate`
  - 会写入 accuracy/test_loss/client_count/num_examples 等指标

- 中心评估记录： [backend/main.go](main.go#L359) `serverEvaluateHandler`
  - 事件名：`accuracy_eval`
  - 会写入 accuracy/loss/best_accuracy/is_best/improvement

### 3.3.4 路由注册全表

注册集中在 [backend/main.go](main.go#L582)。

核心新增 evaluate 路由：
- [backend/main.go](main.go#L594) `/api/v1/evaluate/federated`
- [backend/main.go](main.go#L595) `/api/v1/evaluate/server`

---

## 3.4 experiment.go：实验追踪、统计、导出、对比

### 3.4.1 生命周期

- 启动实验： [backend/experiment.go](experiment.go#L95)
- 停止实验： [backend/experiment.go](experiment.go#L137)
- 当前 active： [backend/experiment.go](experiment.go#L176)
- 实验列表： [backend/experiment.go](experiment.go#L182)

### 3.4.2 事件写入

- 记录事件入口： [backend/experiment.go](experiment.go#L257) `RecordEvent`

关键处理：
- 自动补 event_id/timestamp
- 归一化 operation/status
- 深拷贝 metrics/metadata
- append 到内存并落盘 events.jsonl
- 增量更新 summary

### 3.4.3 聚合统计

- 事件累加器更新： [backend/experiment.go](experiment.go#L881) `applyEventLocked`
- 构造 summary： [backend/experiment.go](experiment.go#L925) `buildSummaryLocked`

统计维度：
- 按 operation：count/success/failure/avg/max duration
- 按 round：event_count/avg_duration/output_cipher_count/weight_count

### 3.4.4 手动事件与详情接口

- 手动写事件： [backend/experiment.go](experiment.go#L1221) `experimentsManualEventHandler`
- 详情路由： [backend/experiment.go](experiment.go#L1266) `experimentsDetailHandler`
  - 支持：summary/events/events.csv/plot-data

### 3.4.5 自动事件归属逻辑

- experiment_id 解析优先级： [backend/experiment.go](experiment.go#L1021) `resolveExperimentID`
  1) 请求体
  2) Header `X-Experiment-ID`
  3) Query
  4) active 实验

- 自动埋点：
  - 简单版本： [backend/experiment.go](experiment.go#L1039) `recordServiceEvent`
  - 扩展版本： [backend/experiment.go](experiment.go#L1057) `recordServiceEventWithDetails`

### 3.4.6 策略对比

- 聚合实现： [backend/experiment.go](experiment.go#L510) `BuildStrategyComparison`
- HTTP 接口： [backend/experiment.go](experiment.go#L1095) `experimentsStrategyCompareHandler`

对比维度包括：
- 精度：avg_accuracy, best_accuracy
- 损失：兼容 `loss` 与 `test_loss`
- 耗时：aggregate/decrypt/server_update/encrypted_compute/mkhe_round
- 通信体量：input/output cipher count, estimated_cipher_ref_bytes

---

## 3.5 测试覆盖解读

### 3.5.1 backend_test.go

代表性测试：
- 初始化/注册/加密/聚合/解密链路
- 分布式解密完整流程
- 大模型分 chunk
- 三策略更新逻辑
- evaluate 两个新增能力：
  - 联邦评估聚合测试： [backend/backend_test.go](backend_test.go#L824)
  - 中心评估 best 跟踪测试： [backend/backend_test.go](backend_test.go#L868)

### 3.5.2 experiment_test.go

代表性测试：
- 实验生命周期 start/record/summary/stop
- 重启恢复
- 策略对比统计

---

## 4. 接口实现逻辑总览（按训练时间顺序）

下面是实际联邦训练一轮最典型链路（MKHE 模式）：

1. 训练前
- `POST /experiments/start`（可选）
- `POST /system/init`

2. 客户端训练后
- 每个客户端 `POST /encrypt`，得到 `cipher_ids`

3. 服务端聚合
- `POST /aggregate`（密态 sum/avg）
- `POST /decrypt` 或分布式 `partial` + `final`

4. 策略更新
- `POST /aggregate/update`

5. 评估阶段
- 联邦评估：`POST /evaluate/federated`
- 中心评估：`POST /evaluate/server`

6. 轮次收尾
- `POST /cipher/cleanup`
- `POST /round/advance`

7. 实验观测
- `GET /experiments/{id}/summary`
- `GET /experiments/{id}/plot-data`
- `GET /experiments/strategy-compare`

---

## 5. 与 Flower 的通信过程与逻辑（逐阶段）

## 5.1 Fit 阶段（客户端训练）

Flower Client 端：
- 拿到 server 下发参数后本地训练
- 训练完将模型 flatten
- 调后端 `/encrypt`
- 把 `cipher_ids` 和张量元信息回传给 Flower Server

Flower Server 端：
- 收集所有客户端回包
- 按 chunk 重新组织为 `cipher_groups`
- 调 `/aggregate` + `/decrypt`
- 得到 `w_avg`
- 调 `/aggregate/update` 执行当前策略更新，生成 `w_{t+1}`

## 5.2 Evaluate 阶段（联邦评估）

Flower Server 发 evaluate 指令后，客户端返回 `accuracy/test_loss/num_examples`。

Server 将这些客户端指标打包调用：
- `/evaluate/federated`

后端返回加权后的全局联邦评估结果（并给出 min/max/std），并自动写事件 `federated_evaluate`。

## 5.3 Server Evaluate 阶段（中心评估）

Flower Server 自己在中心验证集评估后调用：
- `/evaluate/server`

后端负责：
- 按 state key 维护 best accuracy
- 返回是否刷新最优、提升值
- 自动写事件 `accuracy_eval`

这使你可以把“最佳模型刷新”逻辑与实验追踪统一到后端。

---

## 6. 三种策略在后端源码中的详细实现

策略核心入口： [backend/service.go](service.go#L404) `ApplyAggregationStrategy`

统一输入：
- `current_weights` = $w_t$
- `averaged_weights` = $w_{avg}$
- `delta` 统一计算为：$\delta_t = w_{avg} - w_t$

### 6.1 Weighted Average

代码分支：`AggregationMethodWeightedAverage`

实现：
- 直接 `copy(updated, wAvg)`
- `appliedUpdate = delta`

数学形式：
- $w_{t+1} = w_{avg}$

特点：
- 与 FedAvg 对齐
- 没有跨轮状态依赖
- 稳定且直观

### 6.2 Gradient Accumulation

代码分支：`AggregationMethodGradientAccum`

实现细节：
1. `AccumBuffer += delta`
2. `AccumSteps++`
3. 若 `AccumSteps >= accum_steps`：
   - `stepUpdate = server_lr * AccumBuffer`
   - `updated = current + stepUpdate`
   - 清空缓冲，步数归零
4. 否则：
   - `Applied=false`
   - 仅缓存，不更新参数

数学形式：
- 缓冲阶段：$B_t = B_{t-1} + \delta_t$
- 触发更新时：$w_{t+1} = w_t + \eta B_t$

特点：
- 对抖动更新有平滑作用
- 可降低每轮即时更新敏感性
- 代价是更新延迟

### 6.3 Momentum

代码分支：`AggregationMethodMomentum`

实现细节：
1. `Velocity = beta*Velocity + delta`
2. `stepUpdate = server_lr * Velocity`
3. `updated = current + stepUpdate`

数学形式：
- $v_t = \beta v_{t-1} + \delta_t$
- $w_{t+1} = w_t + \eta v_t$

特点：
- 对方向一致的更新会累加“惯性”
- 非 IID 情况下通常更稳
- 需要合适的 `beta` 和 `server_lr`

### 6.4 策略状态管理设计

- 状态按 `state_key` 隔离
- 维度变化时自动重建 buffer/velocity
- 支持 `reset_state` 手动清空
- 返回并上报多个 L2 指标，便于调参和诊断

对应辅助代码：
- 状态分配： [backend/service.go](service.go#L361)
- 向量范数： [backend/service.go](service.go#L377)

---

## 7. evaluate 与三策略如何在训练中协同

每轮中建议这样协同：

1. MKHE 聚合解密得到 $w_{avg}$
2. 用 `/aggregate/update` 计算 $w_{t+1}$（三策略之一）
3. 用新全局模型下发下一轮
4. 评估阶段：
   - `/evaluate/federated` 汇总客户端评估
   - `/evaluate/server` 记录中心评估并更新 best
5. 所有指标进入 ExperimentTracker，后续可按策略比较

这样你就形成了完整闭环：
- 训练行为（策略）
- 评估行为（联邦 + 中心）
- 观测行为（事件、统计、对比）

---

## 8. 常见扩展点（面向你后续二开）

1. 在 `AggregateUpdateRequest` 增加自适应策略参数
- 例如 second moment、自适应学习率等

2. 在 `FederatedEvaluateResponse` 加入更多分布统计
- P50/P90、加权方差、离群检测

3. 在 `RecordServerEvaluate` 加 checkpoint 元数据
- 模型版本号、文件 hash、存储 URI

4. 在 `BuildStrategyComparison` 里增加按轮对齐比较
- 同 round 对齐的横向曲线，不只是全局平均

5. 增加 HTTP 集成测试
- 当前以 service 级单测为主，可新增 handler 级别测试

---

## 9. 一句话总结

当前后端已经不是“只做加密聚合”的工具服务，而是一个完整的联邦训练后端中枢：
- 训练链路：加密 -> 聚合 -> 解密 -> 策略更新
- 评估链路：联邦评估聚合 + 中心评估 best 跟踪
- 观测链路：事件持久化 + 统计 + 策略对比 + 绘图数据

这与你的 Flower 全流程策略框架（train/evaluate/server-evaluate）已经在接口语义上对齐，可直接作为联调与实验分析基础。
