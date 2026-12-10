"""时间 / 周期工具（从 `minibt.utils` 拆出来的第 2 批 ✓）

**叶子模块**：只依赖标准库 + pandas，不 import 任何 minibt 子模块 →
`utils → 本模块` 是向下依赖 ✓

| 名字 | 作用 |
| --- | --- |
| `PROGRAM_START` | 程序启动时间戳（「本次会话」曲线区间起点） |
| `cyclestring(cycle)` | 周期秒数 → `5M` / `1H` / `1D` 这种短串 |
| `get_cycle(datetime)` | 从时间序列**反推**K 线周期（秒），带缓存 |
"""
from __future__ import annotations

import time as _time
from collections import Counter

import pandas as pd

__all__ = ['PROGRAM_START', 'cyclestring', 'get_cycle']

CYCLE_S = 1
CYCLE_M = 60
CYCLE_H = 3600
CYCLE_D = 86400

#: **程序启动时间**（`utils` 是最早被导入的模块之一）——
#: 「账户」页的「本次会话」曲线区间用它作起点 ✓
PROGRAM_START = _time.time()


def cyclestring(cycle) -> str:
    """周期转字符串（`300` → `5M`，`3600` → `1H`，`86400` → `1D`）✓"""
    assert cycle > 0
    return cycle < 60 and f"{cycle}S" or (
        cycle < 3600 and f"{int(cycle/60)}M" or (
            cycle < 86400 and f"{int(cycle/3600)}H" or f"{int(cycle/86400)}D"
        )
    )


# 缓存字典，用于存储 get_cycle 函数的结果
_get_cycle_cache: dict = {}


def get_cycle(datetime: pd.Series) -> int:
    """## 获取时间序列周期（总秒数）

    Args:
        datetime (pd.Series): 时间序列

    Returns:
        int: 时间序列周期（秒），异常时返回 0
    """
    # 优化：添加缓存机制，避免重复计算
    # 使用时间序列的哈希值作为缓存键
    try:
        # 计算缓存键：使用时间序列的前几个值和长度作为哈希基础
        cache_key = hash((len(datetime), tuple(
            datetime[:5].values), tuple(datetime[-5:].values)))
        if cache_key in _get_cycle_cache:
            return _get_cycle_cache[cache_key]
    except Exception:  # noqa: BLE001
        # 如果哈希计算失败，继续执行计算
        pass

    # 1. 基础类型检查
    if not pd.api.types.is_datetime64_any_dtype(datetime):
        print("警告：时间序列不是datetime类型，返回周期0")
        return 0

    # 2. 计算时间差（处理空数据/单条数据）
    if len(datetime) < 2:
        print("警告：时间序列长度不足2，无法计算周期，返回0")
        return 0

    # 3. 计算相邻时间差（填充最后一个值避免空值）
    time_diff = datetime.diff().bfill()

    # 4. 过滤掉0值/NaT值的时间差
    valid_diff = time_diff[(time_diff > pd.Timedelta(0)) & (time_diff.notna())]
    if valid_diff.empty:
        print("警告：无有效时间差数据，返回周期0")
        return 0

    # 5. 统计最频繁的时间差（避免Counter取多值问题）
    # 转换为总秒数后统计，避免Timedelta精度问题
    diff_seconds = valid_diff.dt.total_seconds()
    most_common_diff = Counter(diff_seconds).most_common(1)
    if not most_common_diff:
        return 0
    cycle = int(most_common_diff[0][0])  # 取最频繁的时间差作为周期

    # 缓存结果
    try:
        if cache_key not in _get_cycle_cache:  # noqa: F821
            _get_cycle_cache[cache_key] = cycle  # noqa: F821
    except Exception:  # noqa: BLE001
        pass

    return cycle
