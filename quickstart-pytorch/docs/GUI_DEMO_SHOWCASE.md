# GUI Demo Showcase

## 目标

该页面用于完整展示联邦学习框架运行流程，支持以下演示点：

- 可选参数：数据集、聚合策略、参与方数量、模式（MKHE/明文）
- 流程可视化：初始化 -> 训练 -> 加密 -> 聚合 -> 解密 -> 评估推进
- 可点击流程节点弹窗：展示该阶段关键指标与原始事件/日志片段
- 关键指标：accuracy/loss、聚合耗时、解密耗时、通信开销
- 密钥管理：logN、slots、参与方、密钥内存估计、安全内存
- 实验事件：后端 experiment 事件列表
- 实时日志：Flower 运行日志滚动展示
- 离线回放：选择历史 run 目录后回放，无需重新训练

页面位置：

- `gui_demo/templates/index.html`
- `gui_demo/static/style.css`
- `gui_demo/static/app.js`
- `gui_demo/app.py`

## 启动方式

在 quickstart-pytorch 根目录执行：

```bash
bash scripts/run_gui_demo.sh
```

默认地址：

- http://127.0.0.1:7860

可选环境变量：

- `PYTHON_BIN`：指定 Python 解释器
- `GUI_DEMO_HOST`：默认 `0.0.0.0`
- `GUI_DEMO_PORT`：默认 `7860`

## 使用步骤

1. 先启动 MKHE backend pool（若演示 MKHE 模式）
2. 打开 GUI 页面，选择 dataset/strategy/clients
3. 点击“启动演示”
4. 观察流程状态、折线图、密钥管理和日志
5. 点击任意流程节点，查看该阶段的指标和原始事件

## 回放模式

在页面左侧“离线回放”区域可直接选择历史目录。

支持两类目录：

- `outputs/gui_demo/<run_id>`（包含 `flwr_run.log`）
- `outputs/result/<matrix_dir>`（包含 `run_status.csv`，自动选取最新成功记录）

操作方式：

1. 在“历史目录”下拉框选择目录
2. 点击“加载回放”
3. 页面状态切换为 `REPLAY`，可像在线运行一样查看流程与指标
4. 点击“退出回放”返回普通模式

## 说明

- 若选择 `plaintext` 模式，加密与解密步骤会在流程中标记为 `SKIPPED`。
- 页面会自动轮询状态和日志（3 秒一次）。
- 每次运行会在 `outputs/gui_demo/<run_id>/` 下生成 `flwr_run.log` 与 `run_manifest.json`。
