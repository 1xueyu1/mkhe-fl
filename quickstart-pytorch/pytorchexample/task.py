"""Core task definitions for model, dataset loading, train and evaluation."""

from pathlib import Path
import gzip
import os
import shutil

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader, Dataset, Subset
from torchvision import datasets
from torchvision.transforms import Compose, Lambda, Normalize, Resize, ToTensor


# ============================================================
# 1. 定义神经网络模型（简单 CNN）
# ============================================================
class Net(nn.Module):
    """
    模型定义：简单的卷积神经网络（CNN）

    改编自 PyTorch 官方教程：
    "PyTorch: A 60 Minute Blitz"

    适用于 CIFAR-10（3 通道，32x32）
    """

    def __init__(self):
        super(Net, self).__init__()

        # 第一层卷积：输入 3 通道，输出 6 通道
        self.conv1 = nn.Conv2d(3, 6, 5)

        # 最大池化层：2x2
        self.pool = nn.MaxPool2d(2, 2)

        # 第二层卷积：输入 6 通道，输出 16 通道
        self.conv2 = nn.Conv2d(6, 16, 5)

        # 全连接层
        self.fc1 = nn.Linear(16 * 5 * 5, 120)
        self.fc2 = nn.Linear(120, 84)
        self.fc3 = nn.Linear(84, 10)  # CIFAR-10 共 10 类

    def forward(self, x):
        """
        前向传播逻辑
        """
        x = self.pool(F.relu(self.conv1(x)))
        x = self.pool(F.relu(self.conv2(x)))

        # 展平张量以输入全连接层
        x = x.view(-1, 16 * 5 * 5)

        x = F.relu(self.fc1(x))
        x = F.relu(self.fc2(x))

        # 输出 logits（未做 softmax）
        return self.fc3(x)


SUPPORTED_DATASETS = ("cifar10", "mnist", "fashionmnist")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = PROJECT_ROOT / "data"

DATASET_ALIASES = {
    "cifar10": "cifar10",
    "cifar-10": "cifar10",
    "mnist": "mnist",
    "fashionmnist": "fashionmnist",
    "fashion-mnist": "fashionmnist",
    "fmnist": "fashionmnist",
}

_COLOR_TRANSFORMS = Compose(
    [
        ToTensor(),
        Normalize((0.5, 0.5, 0.5), (0.5, 0.5, 0.5)),
    ]
)

_GRAY_TO_COLOR_TRANSFORMS = Compose(
    [
        Resize((32, 32)),
        ToTensor(),
        Lambda(lambda x: x.repeat(3, 1, 1)),
        Normalize((0.5, 0.5, 0.5), (0.5, 0.5, 0.5)),
    ]
)


def normalize_dataset_name(dataset_name: str) -> str:
    key = str(dataset_name or "cifar10").strip().lower()
    normalized = DATASET_ALIASES.get(key)
    if normalized is None:
        supported = ", ".join(SUPPORTED_DATASETS)
        raise ValueError(f"Unsupported dataset '{dataset_name}', choose from: {supported}")
    return normalized


def _copy_if_exists(src: Path, dst: Path) -> None:
    if src.exists() and not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def _extract_gz_if_needed(src_gz: Path, dst_plain: Path) -> None:
    if dst_plain.exists() or not src_gz.exists():
        return

    dst_plain.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dst_plain.with_name(f"{dst_plain.name}.tmp.{os.getpid()}")
    try:
        with gzip.open(src_gz, "rb") as gz_file, tmp_path.open("wb") as out_file:
            shutil.copyfileobj(gz_file, out_file)
        os.replace(tmp_path, dst_plain)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


def _prepare_mnist_like_layout(dataset_key: str) -> None:
    data_root = DATA_ROOT

    if dataset_key == "mnist":
        src_root = data_root / "mnist"
        dst_root = data_root / "MNIST" / "raw"
    elif dataset_key == "fashionmnist":
        src_root = data_root / "fashion-mnist"
        dst_root = data_root / "FashionMNIST" / "raw"
    else:
        return

    files = [
        "train-images-idx3-ubyte",
        "train-labels-idx1-ubyte",
        "t10k-images-idx3-ubyte",
        "t10k-labels-idx1-ubyte",
        "train-images-idx3-ubyte.gz",
        "train-labels-idx1-ubyte.gz",
        "t10k-images-idx3-ubyte.gz",
        "t10k-labels-idx1-ubyte.gz",
    ]

    for file_name in files:
        _copy_if_exists(src_root / file_name, dst_root / file_name)

    for plain_name in [
        "train-images-idx3-ubyte",
        "train-labels-idx1-ubyte",
        "t10k-images-idx3-ubyte",
        "t10k-labels-idx1-ubyte",
    ]:
        _extract_gz_if_needed(dst_root / f"{plain_name}.gz", dst_root / plain_name)


def _load_train_dataset(dataset_name: str) -> Dataset:
    dataset_key = normalize_dataset_name(dataset_name)

    if dataset_key == "cifar10":
        return datasets.CIFAR10(
            root=str(DATA_ROOT),
            train=True,
            download=False,
            transform=_COLOR_TRANSFORMS,
        )

    _prepare_mnist_like_layout(dataset_key)

    if dataset_key == "mnist":
        return datasets.MNIST(
            root=str(DATA_ROOT),
            train=True,
            download=False,
            transform=_GRAY_TO_COLOR_TRANSFORMS,
        )

    return datasets.FashionMNIST(
        root=str(DATA_ROOT),
        train=True,
        download=False,
        transform=_GRAY_TO_COLOR_TRANSFORMS,
    )


def _load_test_dataset(dataset_name: str) -> Dataset:
    dataset_key = normalize_dataset_name(dataset_name)

    if dataset_key == "cifar10":
        return datasets.CIFAR10(
            root=str(DATA_ROOT),
            train=False,
            download=False,
            transform=_COLOR_TRANSFORMS,
        )

    _prepare_mnist_like_layout(dataset_key)

    if dataset_key == "mnist":
        return datasets.MNIST(
            root=str(DATA_ROOT),
            train=False,
            download=False,
            transform=_GRAY_TO_COLOR_TRANSFORMS,
        )

    return datasets.FashionMNIST(
        root=str(DATA_ROOT),
        train=False,
        download=False,
        transform=_GRAY_TO_COLOR_TRANSFORMS,
    )


# ============================================================
# 3. 客户端本地数据加载（联邦场景）
# ============================================================
def load_data(
    partition_id: int,
    num_partitions: int,
    batch_size: int,
    dataset_name: str = "cifar10",
):
    """
    为单个客户端加载其本地数据分区（IID 切分）

    参数：
    - partition_id: 当前客户端编号
    - num_partitions: 客户端总数
    - batch_size: 训练 batch 大小

    返回：
    - trainloader: 客户端本地训练数据
    - testloader: 客户端本地测试数据
    """

    dataset = _load_train_dataset(dataset_name)

    # --------------------------------------------------------
    # IID 数据划分
    # --------------------------------------------------------
    num_samples = len(dataset)
    indices = np.arange(num_samples)

    # 固定随机种子，保证可复现实验
    np.random.seed(42)
    np.random.shuffle(indices)

    # 每个客户端的数据量
    partition_size = num_samples // num_partitions

    # 当前客户端的数据索引范围
    start = partition_id * partition_size
    end = start + partition_size
    part_indices = indices[start:end]

    # 取出该客户端的数据子集
    partition = Subset(dataset, part_indices)

    # --------------------------------------------------------
    # 训练 / 测试集 8:2 划分
    # --------------------------------------------------------
    split = int(0.8 * len(partition))

    train_subset = Subset(partition, range(0, split))
    test_subset = Subset(partition, range(split, len(partition)))

    # 构造 DataLoader
    trainloader = DataLoader(
        train_subset,
        batch_size=batch_size,
        shuffle=True
    )

    testloader = DataLoader(
        test_subset,
        batch_size=batch_size
    )

    return trainloader, testloader


# ============================================================
# 4. 服务器端集中式测试数据
# ============================================================
def load_centralized_dataset(dataset_name: str = "cifar10"):
    """
    加载完整的 CIFAR-10 测试集（服务器端使用）

    用于评估全局模型性能
    """

    test_dataset = _load_test_dataset(dataset_name)

    return DataLoader(
        test_dataset,
        batch_size=128
    )


# ============================================================
# 5. 客户端本地训练逻辑
# ============================================================
def train(net, trainloader, epochs, lr, device):
    """
    在客户端本地数据上训练模型

    参数：
    - net: 神经网络模型
    - trainloader: 本地训练数据
    - epochs: 本地训练轮数
    - lr: 学习率
    - device: 运行设备（CPU / GPU）

    返回：
    - avg_trainloss: 平均训练损失
    """

    # 将模型移动到指定设备
    net.to(device)

    # 定义损失函数与优化器
    criterion = torch.nn.CrossEntropyLoss().to(device)
    optimizer = torch.optim.SGD(
        net.parameters(),
        lr=lr,
        momentum=0.9
    )

    net.train()
    running_loss = 0.0

    # 多轮本地训练
    for _ in range(epochs):
        for images, labels in trainloader:
            images = images.to(device)
            labels = labels.to(device)

            optimizer.zero_grad()
            loss = criterion(net(images), labels)
            loss.backward()
            optimizer.step()

            running_loss += loss.item()

    # 计算平均训练损失
    avg_trainloss = running_loss / len(trainloader)
    return avg_trainloss


# ============================================================
# 6. 模型评估逻辑（客户端 / 服务器通用）
# ============================================================
def test(net, testloader, device):
    """
    在测试集上评估模型性能

    参数：
    - net: 神经网络模型
    - testloader: 测试数据
    - device: 运行设备

    返回：
    - loss: 平均测试损失
    - accuracy: 测试准确率
    """

    net.to(device)
    criterion = torch.nn.CrossEntropyLoss()

    correct = 0
    loss = 0.0

    # 评估阶段不计算梯度
    with torch.no_grad():
        for images, labels in testloader:
            images = images.to(device)
            labels = labels.to(device)

            outputs = net(images)
            loss += criterion(outputs, labels).item()

            # 统计预测正确的样本数
            correct += (
                torch.max(outputs.data, 1)[1] == labels
            ).sum().item()

    accuracy = correct / len(testloader.dataset)
    loss = loss / len(testloader)

    return loss, accuracy
