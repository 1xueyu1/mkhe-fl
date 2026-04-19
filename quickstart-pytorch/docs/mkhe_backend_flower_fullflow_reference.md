# MKHE + Flower 全流程自定义策略对接参考

本文档基于 Flower 教程中的策略全流程（训练、联邦评估、中心评估）整理，结合当前项目的 MKHE 安全聚合实现，给 Go 后端程序提供对接参考。

## 1. 目标

- 恢复并完整覆盖联邦学习分布式训练流程：
  - 客户端训练阶段
  - 客户端联邦评估阶段
  - 服务器中心评估阶段
- 保持 MKHE 后端安全聚合能力（密文聚合、解密、轮次推进、实验追踪）
- 统一 Flower 策略抽象与后端 API 契约，便于后端独立联调

## 2. 代码落点

- 策略主逻辑: pytorchexample/strategy_mkhe.py
- 三策略文件:
  - pytorchexample/strategy_weighted_average.py
  - pytorchexample/strategy_gradient_accumulation.py
  - pytorchexample/strategy_momentum.py
- 服务器入口与配置注入: pytorchexample/server_app.py
- 客户端训练/评估消息处理: pytorchexample/client_app.py

## 3. Flower 轮次全流程（与教程一致）

每一轮 current_round 执行以下阶段：

1. 客户端训练阶段（ClientApp train）
- Server 通过 configure_train 下发全局模型与训练配置
- Client 在本地训练后：
  - 明文模式：回传模型参数
  - MKHE 模式：调用后端 /encrypt，回传 mkhe_payload（cipher_ids、tensor_meta 等）
- Server 在策略中调用 _aggregate_train_mkhe：
  - /aggregate 密文聚合
  - /decrypt 或 /decrypt/partial + /decrypt/final 解密
  - 应用策略更新（weighted_average / gradient_accumulation / momentum）

2. 客户端联邦评估阶段（ClientApp evaluate）
- Server 通过 configure_evaluate 下发最新全局模型与评估配置
- Client 在本地测试集评估并回传 metrics（accuracy、test_loss、num-examples）
- Server 通过 aggregate_evaluate 聚合联邦评估指标

3. 服务器中心评估阶段（Server evaluate_fn）
- Server 使用集中测试集执行 global_evaluate
- 记录 accuracy/loss
- 若 accuracy 创新高，保存 checkpoint

4. 轮次收尾
- 调用 /cipher/cleanup 清理轮次密文
- 调用 /round/advance 推进后端轮次

## 4. 后端 API 对接点

策略中会调用以下后端接口（默认 base URL: http://localhost:8082/api/v1）：

- /experiments/start
- /experiments/event
- /experiments/stop
- /system/init
- /aggregate
- /decrypt
- /decrypt/partial
- /decrypt/final
- /cipher/cleanup
- /round/advance

客户端侧还会调用：

- /encrypt
- /system/status（server_round 回退）
- /experiments/active（experiment_id 回退）

## 5. 关键消息契约

### 5.1 客户端 train 回包（MKHE）

arrays["mkhe_payload"] 中包含序列化 JSON，核心字段：

- client_id: string
- round: int
- experiment_id: string
- weight_count: int
- chunk_count: int
- cipher_ids: string[]
- tensor_meta: [{name, shape, numel}, ...]

metrics 中至少包含：

- num-examples
- train_loss

### 5.2 客户端 evaluate 回包

metrics 中至少包含：

- accuracy
- test_loss
- num-examples

## 6. 策略更新规则

- weighted_average
  - 直接使用解密后的平均模型作为新全局模型
- gradient_accumulation
  - 维护跨轮更新累积缓冲
  - 达到 agg_accum_steps 后再按 agg_server_lr 应用
- momentum
  - 维护动量缓存 velocity
  - velocity = beta * velocity + update
  - global += agg_server_lr * velocity

## 7. 运行配置建议

可通过 run-config 或环境变量传入：

- dataset: cifar10 | mnist | fashionmnist
- mkhe-enabled: true | false
- aggregation-method: weighted_average | gradient_accumulation | momentum
- aggregation-server-lr: float
- aggregation-momentum-beta: float
- aggregation-accum-steps: int
- mkhe-backend-url: string
- mkhe-decrypt-mode: centralized | distributed
- mkhe-experiment-enable: bool

简短参数别名：

- ds: dataset 的简写
- st: strategy 的简写

示例：

```bash
flwr run . --run-config 'ds="mnist" st="momentum"'
```

## 8. 结果与观测

策略会记录三类指标：

- 训练聚合指标（密文聚合耗时、解密耗时、轮次耗时等）
- 联邦评估聚合指标（客户端 evaluate 聚合结果）
- 中心评估指标（服务器集中测试 accuracy/loss）

并同步到：

- Flower Result（train_metrics_clientapp / evaluate_metrics_clientapp / evaluate_metrics_serverapp）
- 本地运行日志文件
- MKHE /experiments/event

## 9. 后端联调检查清单

- /system/init 返回 registered_count 与 client_ids 对齐
- /encrypt 输出 cipher_ids 与 chunk_count 正常
- /aggregate 返回 aggregated_cipher_ids
- /decrypt 输出 weights 长度等于 weight_count
- /cipher/cleanup 与 /round/advance 在每轮结束可正常执行
- /experiments/event 可写入三阶段事件：round_secure_aggregate、federated_evaluate、accuracy_eval

## 10. 常见问题

- 联邦评估无数据：检查 fraction_evaluate 是否为 0（会跳过 configure_evaluate）
- Message content is None：客户端异常退出或超时导致空回复，策略中应跳过空消息
- 数据集离线加载失败：确认 data 目录原始文件布局符合 torchvision 预期
- /tmp 空间不足：Ray 会告警并可能影响对象创建，建议预留磁盘空间
