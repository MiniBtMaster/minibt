"""多策略 / 多因子加权（``minibt.lab.allocation``）

组合层的最后一块：把多个策略（或多因子）的收益 / 信号合成一个组合。

```text
多个策略收益序列 → 权重（等权 / 风险平价 / 最小风险 / 最大夏普 / HRP / NCO …）
                → 约束（单资产上下限 / 换手上限 / 交易成本）→ 组合净值
多个因子信号     → 截面排名加权 → 合成分数 → 交给 PortfolioBacktest
```

```python
from minibt.lab import allocation

result = allocation.allocate(returns, method='risk_parity',
                             window=60, rebalance=20)
result.metrics            # 组合收益 / 夏普 / 回撤 / 换手 / 成本
result.weights            # 每日权重（ffill）
result.report_normal      # 可接 report.portfolio_report（图 7）
```

权重估计全部只用**过去 window 根**收益，并且 ``weights.shift(1)`` 才用于
计算当日收益 → **下一收盘执行（point-in-time，无未来函数）** ✓

方法：

| 方法 | 权重 |
| --- | --- |
| `equal` | 等权 |
| `inverse_vol` | `w ∝ 1/σ`（朴素风险平价） |
| `min_variance` | 最小组合方差（带上下限的二次规划） |
| `max_return` | 最大预期收益（按收益排序 + 约束分配） |
| `max_utility` | 最大效用 `μ·w - λ/2 · wΣw` |
| `max_sharpe` | 最大夏普（投影梯度上升） |
| `risk_parity` | 等风险贡献（ERC，迭代求解） |
| `risk_budget` | 指定风险预算（`budgets`） |
| `max_diversification` | 最大分散化比率 `(w·σ) / sqrt(wΣw)` |
| `benchmark_tracking` | 基准跟踪（最小化主动收益方差；`benchmark` / `benchmark_weights`） |
| `hrp` | 层次风险平价（单链接聚类 + 递归二分） |
| `herc` | 层次等风险贡献（递归按 sqrt 方差分配） |
| `schur` | Schur 补 / 精度矩阵对角配置 |
| `nco` | 嵌套聚类优化（簇内最小方差 + 簇间最小方差） |
| `custom` | 自定义 `allocation.py`（`allocate(returns, **params)` / `weights(...)`） |

约束参数：``min_weight`` / ``max_weight``（标量、dict 或按列列表）、
``turnover_limit``（单边换手上限，0~1）、``cost``（单边成本率）、
``allow_short``（默认 False）。
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .metrics import max_drawdown, sharpe_ratio

__all__ = [
    'METHODS', 'METHOD_LABELS', 'method_catalog', 'normalize_method',
    'equal_weights', 'inverse_volatility', 'risk_parity',
    'risk_budget_weights', 'rolling_weights', 'allocate',
    'AllocationResult', 'combine_signals', 'combine_portfolios',
    'custom_weights',
]

METHODS = (
    'equal', 'inverse_vol', 'min_variance', 'max_return', 'max_utility',
    'max_sharpe', 'risk_parity', 'risk_budget', 'max_diversification',
    'benchmark_tracking', 'hrp', 'herc', 'schur', 'nco', 'custom',
)

METHOD_LABELS = {
    'equal': '等权',
    'inverse_vol': '逆波动',
    'min_variance': '最小风险',
    'max_return': '最大收益',
    'max_utility': '最大效用',
    'max_sharpe': '最大夏普',
    'risk_parity': '风险平价',
    'risk_budget': '风险预算',
    'max_diversification': '最大分散',
    'benchmark_tracking': '基准跟踪',
    'hrp': 'HRP',
    'herc': 'HERC',
    'schur': 'Schur',
    'nco': 'NCO',
    'custom': '自定义 allocation.py',
}

_METHOD_ALIASES = {
    'eq': 'equal', 'ew': 'equal', 'equal_weight': 'equal',
    'inv_vol': 'inverse_vol', 'inverse_volatility': 'inverse_vol',
    'vol': 'inverse_vol',
    'min_risk': 'min_variance', 'min_vol': 'min_variance',
    'min_volatility': 'min_variance', 'minvar': 'min_variance',
    'return': 'max_return', 'max_ret': 'max_return',
    'utility': 'max_utility', 'mean_variance': 'max_utility',
    'sharpe': 'max_sharpe',
    'erc': 'risk_parity', 'equal_risk': 'risk_parity',
    'budget': 'risk_budget',
    'max_div': 'max_diversification', 'diversification':
        'max_diversification', 'max_diversify': 'max_diversification',
    'tracking': 'benchmark_tracking', 'benchmark': 'benchmark_tracking',
    'index_tracking': 'benchmark_tracking',
    'custom_file': 'custom',
}


def normalize_method(method: Any) -> str:
    """方法别名 / 大小写 → 规范方法名 ✓"""
    text = str(method or 'equal').strip().lower()
    text = text.replace('-', '_').replace(' ', '_')
    text = _METHOD_ALIASES.get(text, text)
    if text not in METHODS:
        raise ValueError(f'未知方法 {method!r}；可用：{", ".join(METHODS)}')
    return text


def method_catalog() -> list[dict[str, Any]]:
    """前端下拉框用：方法 key / 中文 label / 是否需要额外参数 ✓"""
    return [{
        'key': key,
        'label': METHOD_LABELS.get(key, key),
        'needs_budget': key == 'risk_budget',
        'needs_benchmark': key == 'benchmark_tracking',
        'needs_file': key == 'custom',
    } for key in METHODS]


def _clean(returns: pd.DataFrame) -> pd.DataFrame:
    frame = returns.copy().astype(float)
    return frame.replace([np.inf, -np.inf], np.nan)


def _normalize(weights: pd.Series) -> pd.Series:
    weights = weights.astype(float).clip(lower=0.0)
    total = float(weights.sum())
    if total <= 0 or not np.isfinite(total):
        return pd.Series(1.0 / max(1, len(weights)), index=weights.index)
    return weights / total


def _valid_columns(frame: pd.DataFrame) -> list[str]:
    return [str(column) for column in frame.columns
            if frame[column].notna().any()]


# ---------------------------------------------------------------------------
# 约束：上下限 / 换手上限 / 投影
# ---------------------------------------------------------------------------
def _bound_vector(columns: list[str], value: Any,
                  default: float) -> np.ndarray:
    n = len(columns)
    if value is None:
        return np.full(n, float(default))
    if isinstance(value, dict):
        return np.array([float(value.get(column, default))
                         for column in columns], dtype=float)
    if isinstance(value, pd.Series):
        return np.array([float(value.get(column, default))
                         for column in columns], dtype=float)
    if isinstance(value, (list, tuple, np.ndarray)):
        array = np.asarray(value, dtype=float).reshape(-1)
        if len(array) != n:
            raise ValueError(f'权重上下限长度必须是 {n}')
        return array
    return np.full(n, float(value))


def _bounds_arrays(columns: list[str], min_weight: Any, max_weight: Any,
                   allow_short: bool) -> tuple[np.ndarray, np.ndarray]:
    lower = _bound_vector(columns, min_weight, 0.0)
    upper = _bound_vector(columns, max_weight, 1.0)
    if not allow_short:
        lower = np.maximum(lower, 0.0)
    if np.any(lower > upper + 1e-12):
        raise ValueError('min_weight 不能大于 max_weight')
    if float(lower.sum()) > 1.0 + 1e-9 or float(upper.sum()) < 1.0 - 1e-9:
        raise ValueError('权重上下限与权重和=1 冲突（检查 min/max weight）')
    return lower, upper


def _project_box_simplex(values: np.ndarray, lower: np.ndarray,
                         upper: np.ndarray, total: float = 1.0
                         ) -> np.ndarray:
    """欧氏投影：min ||w - values||² s.t. sum(w)=total, lower<=w<=upper ✓"""
    values = np.asarray(values, dtype=float).reshape(-1)
    lower = np.asarray(lower, dtype=float).reshape(-1)
    upper = np.asarray(upper, dtype=float).reshape(-1)
    if np.any(lower > upper + 1e-12):
        raise ValueError('min_weight 不能大于 max_weight')
    if lower.sum() > total + 1e-9 or upper.sum() < total - 1e-9:
        raise ValueError('权重上下限与权重和冲突')
    low = float(np.min(values - upper)) - 1.0
    high = float(np.max(values - lower)) + 1.0
    for _ in range(100):
        mid = 0.5 * (low + high)
        projected = np.clip(values - mid, lower, upper)
        if float(projected.sum()) > total:
            low = mid
        else:
            high = mid
    return np.clip(values - 0.5 * (low + high), lower, upper)


def _constrain_weights(raw: pd.Series, columns: list[str],
                       min_weight: Any, max_weight: Any,
                       allow_short: bool) -> pd.Series:
    lower, upper = _bounds_arrays(columns, min_weight, max_weight, allow_short)
    values = raw.reindex(columns).fillna(0.0).to_numpy(dtype=float)
    projected = _project_box_simplex(values, lower, upper)
    return pd.Series(projected, index=columns)


def _limit_turnover(target: pd.Series, previous: pd.Series,
                    limit: Any) -> pd.Series:
    """单边换手上限：``0.5 × sum(|Δw|)`` 不超过 limit ✓"""
    if limit is None:
        return target
    try:
        cap = float(limit)
    except (TypeError, ValueError):
        return target
    if not math.isfinite(cap) or cap < 0:
        return target
    if cap >= 1.0 or previous is None:
        return target
    aligned = previous.reindex(target.index).fillna(0.0)
    delta = float((target - aligned).abs().sum())
    one_way = 0.5 * delta
    if one_way <= cap + 1e-12 or one_way <= 0:
        return target
    alpha = cap / one_way
    return aligned + alpha * (target - aligned)


# ---------------------------------------------------------------------------
# 基础加权
# ---------------------------------------------------------------------------
def equal_weights(returns: pd.DataFrame) -> pd.Series:
    """等权（只给有数据的列）✓"""
    frame = _clean(returns)
    valid = frame.columns[frame.notna().any(axis=0)]
    if len(valid) == 0:
        raise ValueError('没有可用的收益序列')
    return pd.Series(1.0 / len(valid), index=valid)


def inverse_volatility(returns: pd.DataFrame) -> pd.Series:
    """``w ∝ 1/σ``（朴素风险平价）✓"""
    frame = _clean(returns)
    vol = frame.std(ddof=1).replace(0.0, np.nan)
    vol = vol[vol.notna()]
    if vol.empty:
        return equal_weights(frame)
    return _normalize(1.0 / vol)


def risk_parity(returns: pd.DataFrame, budgets=None,
                max_iter: int = 2000, tol: float = 1e-8) -> pd.Series:
    """等风险贡献（ERC）权重（迭代求解，不依赖 scipy ✓）"""
    frame = _clean(returns)
    usable = frame.dropna(how='any')
    if len(usable) < 3:
        return equal_weights(frame)
    columns = list(usable.columns)
    covariance = np.cov(usable.to_numpy().T, ddof=1)
    covariance = np.atleast_2d(covariance)
    # 数值稳定：加一点点 ridge（协方差奇异时也能迭代）
    covariance = covariance + np.eye(len(columns)) * 1e-12
    vols = np.sqrt(np.clip(np.diag(covariance), 1e-18, None))
    weights = 1.0 / vols
    weights /= weights.sum()

    if budgets is None:
        budget = np.full(len(columns), 1.0 / len(columns))
    else:
        budget = np.asarray(budgets, dtype=float)
        if budget.size != len(columns):
            raise ValueError(f'budgets 长度必须是 {len(columns)}')
        budget = budget / budget.sum()

    for _ in range(int(max_iter)):
        marginal = covariance @ weights
        contribution = weights * marginal
        total = float(contribution.sum())
        if total <= 0:
            break
        target = total * budget
        ratio = target / np.maximum(contribution, 1e-18)
        # 阻尼更新，避免震荡
        weights = weights * np.power(ratio, 0.5)
        weights = np.clip(weights, 1e-12, None)
        weights /= weights.sum()
        if np.max(np.abs(contribution / total - budget)) < float(tol):
            break
    return pd.Series(weights, index=columns)


def risk_budget_weights(returns: pd.DataFrame, budgets) -> pd.Series:
    """按风险预算分配（budgets 可以是 dict / list / Series ✓）"""
    frame = _clean(returns)
    usable = frame.dropna(how='any')
    if isinstance(budgets, dict):
        values = [float(budgets.get(column, 0.0)) for column in usable.columns]
    elif isinstance(budgets, pd.Series):
        values = [float(budgets.get(column, 0.0)) for column in usable.columns]
    else:
        values = list(budgets)
    return risk_parity(frame, budgets=values)


# ---------------------------------------------------------------------------
# 统计 / 协方差
# ---------------------------------------------------------------------------
def _stats(frame: pd.DataFrame):
    clean = _clean(frame)
    valid = _valid_columns(clean)
    if not valid:
        raise ValueError('没有可用的收益序列')
    subset = clean[valid]
    complete = subset.dropna(how='any')
    data = complete if len(complete) >= 2 else subset.fillna(0.0)
    arr = data.to_numpy(dtype=float)
    n = len(valid)
    mean = arr.mean(axis=0) if len(arr) else np.zeros(n)
    if len(arr) > 1:
        cov = np.atleast_2d(np.cov(arr.T, ddof=1))
    else:
        cov = np.zeros((n, n))
    cov = np.nan_to_num(cov, nan=0.0, posinf=0.0, neginf=0.0)
    cov = cov + np.eye(n) * 1e-12
    return valid, mean, cov, data


def _solve_qp(cov: np.ndarray, linear: np.ndarray,
              lower: np.ndarray, upper: np.ndarray,
              max_iter: int = 3000, tol: float = 1e-11) -> np.ndarray:
    """min 0.5 wᵀΣw - linearᵀw，带箱式约束 + 权重和=1（投影梯度）✓"""
    n = len(linear)
    if n == 0:
        return np.zeros(0)
    x = _project_box_simplex(np.full(n, 1.0 / n), lower, upper)
    try:
        eigenvalues = np.linalg.eigvalsh(cov)
        lip = max(float(eigenvalues[-1]), 1e-12)
    except Exception:                                        # noqa: BLE001
        lip = 1.0
    step = 1.0 / lip
    for _ in range(int(max_iter)):
        gradient = cov @ x - linear
        candidate = _project_box_simplex(x - step * gradient,
                                         lower, upper)
        if float(np.max(np.abs(candidate - x))) < tol:
            x = candidate
            break
        x = candidate
    return x


def _greedy_max_return(mean: np.ndarray, lower: np.ndarray,
                       upper: np.ndarray) -> np.ndarray:
    """线性目标最大收益：按预期收益从高到低填满上下限 ✓"""
    _n = len(mean)
    weights = lower.copy()
    remaining = 1.0 - float(weights.sum())
    order = np.argsort(-np.asarray(mean, dtype=float),
                       kind='stable')
    for index in order:
        if remaining <= 1e-15:
            break
        room = max(0.0, float(upper[index] - weights[index]))
        add = min(room, remaining)
        weights[index] += add
        remaining -= add
    if remaining > 1e-9:
        # 理论上 upper.sum() >= 1 已保证；做最后兜底
        free = np.maximum(upper - weights, 0.0)
        total = float(free.sum())
        if total > 0:
            weights += free * (remaining / total)
    return weights


def _max_sharpe(mu: np.ndarray, cov: np.ndarray, lower: np.ndarray,
                upper: np.ndarray, max_iter: int = 800) -> np.ndarray:
    """最大夏普（投影梯度 + 回溯线搜索）✓"""
    n = len(mu)
    if n == 0:
        return np.zeros(0)
    scale = max(float(np.sqrt(np.mean(np.diag(cov)))), 1e-12)
    cov_n = cov / (scale * scale)
    mu_n = np.asarray(mu, dtype=float) / scale
    x = _project_box_simplex(np.full(n, 1.0 / n), lower, upper)

    def objective(weights: np.ndarray) -> float:
        variance = max(float(weights @ cov_n @ weights), 1e-18)
        return float(mu_n @ weights) / math.sqrt(variance)

    current = objective(x)
    for _ in range(int(max_iter)):
        variance = max(float(x @ cov_n @ x), 1e-18)
        sigma = math.sqrt(variance)
        numerator = float(mu_n @ x)
        gradient = (mu_n / sigma
                    - (numerator / (variance * sigma)) * (cov_n @ x))
        norm = float(np.linalg.norm(gradient))
        if norm < 1e-12:
            break
        direction = gradient / norm
        step = 0.5
        improved = False
        for _ in range(24):
            candidate = _project_box_simplex(x + step * direction,
                                             lower, upper)
            value = objective(candidate)
            if value > current + 1e-12:
                x, current = candidate, value
                improved = True
                break
            step *= 0.5
        if not improved:
            break
    return x


def _max_diversification(cov: np.ndarray, lower: np.ndarray,
                         upper: np.ndarray, max_iter: int = 800
                         ) -> np.ndarray:
    """最大分散化：``(w·σ) / sqrt(wΣw)`` ✓"""
    n = len(cov)
    if n == 0:
        return np.zeros(0)
    vols = np.sqrt(np.clip(np.diag(cov), 1e-18, None))
    x = _project_box_simplex(np.full(n, 1.0 / n), lower, upper)

    def objective(weights: np.ndarray) -> float:
        variance = max(float(weights @ cov @ weights), 1e-18)
        return float(weights @ vols) / math.sqrt(variance)

    current = objective(x)
    for _ in range(int(max_iter)):
        variance = max(float(x @ cov @ x), 1e-18)
        sigma = math.sqrt(variance)
        numerator = float(x @ vols)
        gradient = (vols / sigma
                    - (numerator / (variance * sigma)) * (cov @ x))
        norm = float(np.linalg.norm(gradient))
        if norm < 1e-12:
            break
        direction = gradient / norm
        step = 0.5
        improved = False
        for _ in range(24):
            candidate = _project_box_simplex(x + step * direction,
                                             lower, upper)
            value = objective(candidate)
            if value > current + 1e-12:
                x, current = candidate, value
                improved = True
                break
            step *= 0.5
        if not improved:
            break
    return x


def _benchmark_linear(data: pd.DataFrame, columns: list[str],
                      benchmark: Any, benchmark_weights: Any) -> np.ndarray:
    """基准跟踪：返回 QP 的线性项（使 0.5wΣw - c·w 最小化跟踪误差）✓"""
    n = len(columns)
    if benchmark_weights is not None:
        values = _bound_vector(columns, benchmark_weights, 0.0)
        total = float(np.abs(values).sum())
        if total <= 0:
            values = np.full(n, 1.0 / max(1, n))
        else:
            values = values / float(values.sum()) if values.sum() != 0 \
                else values / total
        cov_series = data[columns].cov().to_numpy(dtype=float)
        cov_series = np.nan_to_num(cov_series, nan=0.0)
        return cov_series @ values
    if benchmark is None:
        raise ValueError(
            'benchmark_tracking 需要 benchmark 列名 / Series 或 benchmark_weights')
    if isinstance(benchmark, str):
        if benchmark not in data.columns:
            raise ValueError(f'benchmark 列 {benchmark!r} 不在收益序列中')
        bench = data[benchmark].astype(float)
    elif isinstance(benchmark, pd.Series):
        bench = benchmark.reindex(data.index).astype(float)
    else:
        array = np.asarray(benchmark, dtype=float).reshape(-1)
        if len(array) != len(data):
            raise ValueError('benchmark 序列长度与收益不一致')
        bench = pd.Series(array, index=data.index)
    valid = bench.dropna()
    if len(valid) < 2:
        raise ValueError('benchmark_tracking 的基准数据不足')
    rows = valid.index
    arr = data.loc[rows, columns].to_numpy(dtype=float)
    bench_values = valid.to_numpy(dtype=float)
    # min (1/T) Σ (w·R - b)² → Q=Σ, c=(Rᵀb)/T
    return (arr.T @ bench_values) / len(rows)


def _corr_distance(cov: np.ndarray) -> np.ndarray:
    vols = np.sqrt(np.clip(np.diag(cov), 1e-18, None))
    corr = cov / np.outer(vols, vols)
    corr = np.clip(np.nan_to_num(corr, nan=0.0), -1.0, 1.0)
    np.fill_diagonal(corr, 1.0)
    distance = np.sqrt(np.clip((1.0 - corr) / 2.0, 0.0, 1.0))
    np.fill_diagonal(distance, 0.0)
    return distance


def _cluster_tree(cov: np.ndarray) -> dict[str, Any]:
    """单链接层次聚类树（纯 numpy，不依赖 scipy）✓"""
    n = len(cov)
    distance = _corr_distance(cov)
    nodes: list[dict[str, Any]] = [{
        'index': index, 'members': [index],
        'left': None, 'right': None} for index in range(n)]
    active = list(range(n))
    while len(active) > 1:
        best: tuple[float, int, int] | None = None
        for left_pos in range(len(active)):
            left_node = nodes[active[left_pos]]
            for right_pos in range(left_pos + 1, len(active)):
                right_node = nodes[active[right_pos]]
                dist = min(float(distance[x, y])
                           for x in left_node['members']
                           for y in right_node['members'])
                if best is None or dist < best[0] - 1e-15:
                    best = (dist, left_pos, right_pos)
        if best is None:
            break
        _dist, left_pos, right_pos = best
        left_node = nodes[active[left_pos]]
        right_node = nodes[active[right_pos]]
        node = {
            'index': None,
            'members': list(left_node['members'])
                       + list(right_node['members']),
            'left': left_node,
            'right': right_node,
        }
        nodes.append(node)
        active = [index for pos, index in enumerate(active)
                  if pos not in (left_pos, right_pos)]
        active.append(len(nodes) - 1)
    return nodes[active[0]] if active else {'index': 0, 'members': [0]}


def _cluster_variance(cov: np.ndarray, members: list[int]
                      ) -> tuple[float, np.ndarray]:
    indices = list(members)
    sub_cov = cov[np.ix_(indices, indices)]
    vols = np.sqrt(np.clip(np.diag(sub_cov), 1e-18, None))
    inv = np.where(vols > 0, 1.0 / vols, 0.0)
    if float(inv.sum()) <= 0:
        inv = np.full(len(indices), 1.0 / max(1, len(indices)))
    else:
        inv = inv / float(inv.sum())
    return float(inv @ sub_cov @ inv), inv


def _hierarchical_weights(node: dict[str, Any], cov: np.ndarray,
                          mode: str = 'hrp') -> dict[int, float]:
    if node.get('index') is not None:
        return {int(node['index']): 1.0}
    left = node.get('left')
    right = node.get('right')
    if not isinstance(left, dict) or not isinstance(right, dict):
        return {}
    var_left, _ = _cluster_variance(cov, left['members'])
    var_right, _ = _cluster_variance(cov, right['members'])
    if mode == 'herc':
        root_left = math.sqrt(max(var_left, 0.0))
        root_right = math.sqrt(max(var_right, 0.0))
        total = root_left + root_right
        alpha = (root_right / total) if total > 0 else 0.5
    else:
        total = var_left + var_right
        alpha = (var_right / total) if total > 0 else 0.5
    out: dict[int, float] = {}
    for index, weight in _hierarchical_weights(left, cov, mode).items():
        out[index] = out.get(index, 0.0) + alpha * weight
    for index, weight in _hierarchical_weights(right, cov, mode).items():
        out[index] = out.get(index, 0.0) + (1.0 - alpha) * weight
    return out


def _nco_weights(cov: np.ndarray, n: int,
                 n_clusters: Any = None) -> np.ndarray:
    """Nested Clustered Optimization：簇内最小方差 + 簇间最小方差 ✓"""
    if n <= 1:
        return np.ones(max(1, n))
    k = int(n_clusters or max(2, min(4, n)))
    k = max(2, min(k, n))
    tree = _cluster_tree(cov)
    nodes = [tree]
    while len(nodes) < k:
        candidates = [pos for pos, node in enumerate(nodes)
                      if node.get('left') is not None]
        if not candidates:
            break
        pos = max(candidates,
                  key=lambda item: len(nodes[item].get('members') or []))
        node = nodes.pop(pos)
        nodes.extend([node['left'], node['right']])
    clusters = [sorted(node.get('members') or []) for node in nodes]
    intra_list: list[np.ndarray] = []
    for members in clusters:
        size = len(members)
        if size <= 1:
            intra_list.append(np.ones(size))
            continue
        sub_cov = cov[np.ix_(members, members)]
        intra = _solve_qp(sub_cov, np.zeros(size), np.zeros(size),
                          np.ones(size))
        total = float(intra.sum())
        intra_list.append(intra / total if total > 0
                          else np.full(size, 1.0 / size))
    cluster_count = len(clusters)
    if cluster_count <= 1:
        full = np.zeros(n)
        for index in clusters[0]:
            full[index] = intra_list[0][list(clusters[0]).index(index)]
        return full / full.sum() if full.sum() > 0 else np.full(n, 1.0 / n)
    cluster_cov = np.zeros((cluster_count, cluster_count))
    for i in range(cluster_count):
        for j in range(cluster_count):
            wi = intra_list[i]
            wj = intra_list[j]
            cluster_cov[i, j] = float(
                wi @ cov[np.ix_(clusters[i], clusters[j])] @ wj)
    cluster_cov = cluster_cov + np.eye(cluster_count) * 1e-12
    cluster_weights = _solve_qp(cluster_cov, np.zeros(cluster_count),
                                np.zeros(cluster_count),
                                np.ones(cluster_count))
    full = np.zeros(n)
    for ci, members in enumerate(clusters):
        for local, asset in enumerate(members):
            full[asset] = cluster_weights[ci] * intra_list[ci][local]
    total = float(full.sum())
    return full / total if total > 0 else np.full(n, 1.0 / n)


def _schur_weights(cov: np.ndarray) -> np.ndarray:
    """Schur 补 / 精度矩阵：条件方差的逆平方根（∝ sqrt(precision_ii)）✓"""
    n = len(cov)
    if n == 0:
        return np.zeros(0)
    trace = float(np.trace(cov))
    ridge = max(1e-12, trace * 1e-8) if trace > 0 else 1e-12
    regularized = cov + np.eye(n) * ridge
    try:
        precision = np.linalg.pinv(regularized)
    except Exception:                                        # noqa: BLE001
        precision = np.eye(n)
    diagonal = np.clip(np.diag(precision), 0.0, None)
    raw = np.sqrt(diagonal + 1e-18)
    total = float(raw.sum())
    return raw / total if total > 0 else np.full(n, 1.0 / n)


def custom_weights(returns: pd.DataFrame, path: str = '',
                   params: dict[str, Any] | None = None) -> pd.Series:
    """加载用户自定义 ``allocation.py``：``allocate(returns, **params)`` ✓"""
    file_path = str(path or '').strip()
    if not file_path or not os.path.isfile(file_path):
        raise ValueError(f'自定义 allocation.py 不存在：{path!r}')
    digest = hashlib.sha1(file_path.encode('utf-8')).hexdigest()[:8]
    spec = importlib.util.spec_from_file_location(
        f'minibt_custom_allocation_{digest}', file_path)
    if spec is None or spec.loader is None:
        raise ValueError(f'无法加载自定义 allocation.py：{file_path}')
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as error:                               # noqa: BLE001
        raise ValueError(f'自定义 allocation.py 导入失败：{error}') from error
    func = (getattr(module, 'allocate', None)
            or getattr(module, 'allocate_weights', None)
            or getattr(module, 'weights', None))
    if not callable(func):
        raise ValueError(
            '自定义 allocation.py 需要 allocate(returns, **params) '
            '或 weights(...) 函数')
    result = func(returns.copy(), **dict(params or {}))
    if isinstance(result, pd.DataFrame):
        result = result.iloc[-1]
    if isinstance(result, dict):
        return pd.Series({str(key): float(value)
                          for key, value in result.items()}, dtype=float)
    if isinstance(result, pd.Series):
        return result.astype(float)
    array = np.asarray(result, dtype=float).reshape(-1)
    if len(array) != len(returns.columns):
        raise ValueError(
            f'自定义权重数量 {len(array)} 与收益列数 {len(returns.columns)} 不一致')
    return pd.Series(array, index=returns.columns, dtype=float)


def _estimate(history: pd.DataFrame, method: str, budgets=None, *,
              min_weight: Any = None, max_weight: Any = None,
              allow_short: bool = False, risk_aversion: float = 2.0,
              rf: float = 0.0, periods: int = 252,
              benchmark: Any = None, benchmark_weights: Any = None,
              custom_file: str = '',
              custom_params: dict[str, Any] | None = None,
              n_clusters: Any = None) -> pd.Series:
    method = normalize_method(method)
    frame = _clean(history)
    if method == 'equal':
        raw = equal_weights(frame)
        return _constrain_weights(raw, list(raw.index),
                                  min_weight, max_weight, allow_short)
    if method == 'inverse_vol':
        raw = inverse_volatility(frame)
        return _constrain_weights(raw, list(raw.index),
                                  min_weight, max_weight, allow_short)
    if method == 'risk_parity':
        raw = risk_parity(frame)
        return _constrain_weights(raw, list(raw.index),
                                  min_weight, max_weight, allow_short)
    if method == 'risk_budget':
        if budgets is None:
            raise ValueError('risk_budget 需要 budgets')
        raw = risk_budget_weights(frame, budgets)
        return _constrain_weights(raw, list(raw.index),
                                  min_weight, max_weight, allow_short)
    if method == 'custom':
        columns = _valid_columns(frame)
        if not columns:
            raise ValueError('没有可用的收益序列')
        raw = custom_weights(frame, custom_file, custom_params or {})
        raw = raw.reindex(columns).fillna(0.0).astype(float)
        total = float(raw.sum())
        if abs(total) <= 1e-12:
            raise ValueError('自定义 allocation.py 返回的权重之和为 0')
        raw = raw / total
        return _constrain_weights(raw, columns, min_weight, max_weight,
                                  allow_short)

    columns, mean, cov, data = _stats(frame)
    n = len(columns)
    lower, upper = _bounds_arrays(columns, min_weight, max_weight,
                                  allow_short)
    risk_free = float(rf or 0.0) / max(1.0, float(periods or 252))
    if method == 'min_variance':
        weights = _solve_qp(cov, np.zeros(n), lower, upper)
    elif method == 'max_return':
        weights = _greedy_max_return(mean, lower, upper)
    elif method == 'max_utility':
        aversion = float(risk_aversion if risk_aversion is not None else 2.0)
        if aversion <= 0:
            weights = _greedy_max_return(mean, lower, upper)
        else:
            weights = _solve_qp(aversion * cov, mean, lower, upper)
    elif method == 'max_sharpe':
        weights = _max_sharpe(mean - risk_free, cov, lower, upper)
    elif method == 'max_diversification':
        weights = _max_diversification(cov, lower, upper)
    elif method == 'benchmark_tracking':
        linear = _benchmark_linear(
            data, columns, benchmark, benchmark_weights)
        weights = _solve_qp(cov, linear, lower, upper)
    elif method in ('hrp', 'herc'):
        tree = _cluster_tree(cov)
        mapping = _hierarchical_weights(tree, cov, method)
        weights = np.zeros(n)
        for index, value in mapping.items():
            if 0 <= int(index) < n:
                weights[int(index)] = float(value)
    elif method == 'schur':
        weights = _schur_weights(cov)
    elif method == 'nco':
        weights = _nco_weights(cov, n, n_clusters)
    else:                                                    # pragma: no cover
        raise ValueError(f'未知方法 {method!r}')
    raw = pd.Series(weights, index=columns, dtype=float)
    return _constrain_weights(raw, columns, min_weight, max_weight,
                              allow_short)


def rolling_weights(returns: pd.DataFrame, method: str = 'equal',
                    window: int = 60, rebalance: int = 1,
                    budgets=None, min_periods: int | None = None, *,
                    min_weight: Any = None, max_weight: Any = None,
                    allow_short: bool = False,
                    turnover_limit: Any = None,
                    risk_aversion: float = 2.0, rf: float = 0.0,
                    periods: int = 252, benchmark: Any = None,
                    benchmark_weights: Any = None, custom_file: str = '',
                    custom_params: dict[str, Any] | None = None,
                    n_clusters: Any = None) -> pd.DataFrame:
    """滚动估计权重（只用**过去** window 根，防未来函数 ✓）

    约束在每期估计后应用：单资产上下限 → 换手上限（相对上一期实际权重）✓
    """
    frame = _clean(returns)
    if frame.empty:
        raise ValueError('returns 为空')
    window = max(2, int(window))
    rebalance = max(1, int(rebalance))
    periods_count = int(min_periods or window)
    periods_count = max(2, min(periods_count, len(frame)))

    out = pd.DataFrame(np.nan, index=frame.index, columns=frame.columns)
    previous: pd.Series | None = None
    for index in range(periods_count - 1, len(frame), rebalance):
        history = frame.iloc[max(0, index - window + 1):index + 1]
        weights = _estimate(
            history, method, budgets, min_weight=min_weight,
            max_weight=max_weight, allow_short=allow_short,
            risk_aversion=risk_aversion, rf=rf, periods=periods,
            benchmark=benchmark, benchmark_weights=benchmark_weights,
            custom_file=custom_file, custom_params=custom_params,
            n_clusters=n_clusters)
        weights = weights.reindex(frame.columns).fillna(0.0)
        if turnover_limit is not None and previous is not None:
            weights = _limit_turnover(weights, previous, turnover_limit)
        out.iloc[index] = weights.to_numpy(dtype=float)
        previous = weights.copy()
    return out.ffill()


def _metrics(net: pd.Series, periods: int = 252) -> dict:
    net = net.dropna()
    n = max(1, len(net))
    total = float((1.0 + net).prod() - 1.0)
    annual = (-1.0 if total <= -1.0
              else (1.0 + total) ** (periods / n) - 1.0)
    return {
        'n_days': int(n),
        'total_return': total,
        'annual_return': annual,
        'sharpe': float(sharpe_ratio(net, periods=periods)),
        'max_drawdown': float(max_drawdown(net)),
    }


@dataclass
class AllocationResult:
    """多策略组合结果 ✓"""

    weights: pd.DataFrame
    gross: pd.Series
    costs: pd.Series
    turnover: pd.Series
    net: pd.Series
    metrics: dict = field(default_factory=dict)
    method: str = 'equal'
    bench: pd.Series | None = None
    constraints: dict = field(default_factory=dict)

    def report_normal(self) -> pd.DataFrame:
        """可接 ``report.portfolio_report``（图 7）✓"""
        bench = (self.bench if self.bench is not None
                 else self.gross.rolling(1).mean())
        return pd.DataFrame({
            'bench': bench.reindex(self.net.index).fillna(0.0),
            'return': self.gross.reindex(self.net.index).fillna(0.0),
            'cost': self.costs.reindex(self.net.index).fillna(0.0),
            'turnover': self.turnover.reindex(self.net.index).fillna(0.0),
        })

    def report_data(self) -> pd.DataFrame:
        from .portfolio import build_report_data

        return build_report_data(self.report_normal())

    def save(self, directory, stem: str = 'allocation') -> list[str]:
        root = Path(directory)
        root.mkdir(parents=True, exist_ok=True)
        paths = []
        for name, frame in (('weights', self.weights),
                            ('returns', pd.DataFrame({
                                'gross': self.gross, 'cost': self.costs,
                                'net': self.net}))):
            path = root / f'{stem}_{name}.csv'
            frame.to_csv(path, encoding='utf-8-sig')
            paths.append(str(path))
        meta = root / f'{stem}.json'
        meta.write_text(json.dumps({
            'method': self.method, 'metrics': self.metrics,
            'constraints': self.constraints,
        }, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
        paths.append(str(meta))
        return paths

    def __repr__(self) -> str:
        return (f'AllocationResult({self.method}, {len(self.net)} 天, '
                f'{self.weights.shape[1]} 个策略)')


def allocate(returns: pd.DataFrame, method: str = 'equal',
             window: int = 60, rebalance: int = 1,
             cost: float = 0.0, budgets=None, periods: int = 252, *,
             min_weight: Any = None, max_weight: Any = None,
             turnover_limit: Any = None, risk_aversion: float = 2.0,
             rf: float = 0.0, benchmark: Any = None,
             benchmark_weights: Any = None, allow_short: bool = False,
             custom_file: str = '',
             custom_params: dict[str, Any] | None = None,
             n_clusters: Any = None) -> AllocationResult:
    """多策略收益 → 组合净值（含约束 / 交易成本）✓

    Args:
        returns: 每个策略一列（日期 × 策略）
        method: 见 :data:`METHODS`
        window: 估计权重的回看根数
        rebalance: 调仓间隔（bar 数）
        cost: 单边成本率（按 traded notional = sum(|Δw|) 计算）
        budgets: ``risk_budget`` 的风险预算（dict / list）
        periods: 年化周期数
        min_weight / max_weight: 单资产下限 / 上限（标量 / dict / list）
        turnover_limit: 单边换手上限 ``0.5×sum(|Δw|)``（0~1）
        risk_aversion: ``max_utility`` 风险厌恶系数 λ
        rf: 年化无风险利率（max_sharpe 用）
        benchmark: 基准收益列名 / Series（benchmark_tracking）
        benchmark_weights: 基准权重 dict / Series / list
        allow_short: 允许负权重（默认 False）
        custom_file / custom_params: 自定义 ``allocation.py``
        n_clusters: NCO 聚类簇数
    """
    method = normalize_method(method)
    frame = _clean(returns)
    weights = rolling_weights(
        frame, method=method, window=window, rebalance=rebalance,
        budgets=budgets, min_weight=min_weight, max_weight=max_weight,
        allow_short=allow_short, turnover_limit=turnover_limit,
        risk_aversion=risk_aversion, rf=rf, periods=periods,
        benchmark=benchmark, benchmark_weights=benchmark_weights,
        custom_file=custom_file, custom_params=custom_params,
        n_clusters=n_clusters)
    # ★ 下一收盘执行：当期权重只作用于下一根收益（point-in-time ✓）
    applied = weights.shift(1).fillna(0.0)
    gross = (applied * frame).sum(axis=1)
    delta = weights.diff().abs().sum(axis=1)
    # 第一次建仓也要算换手（diff 在首行是 NaN ✗）
    first = weights.notna().any(axis=1) & weights.shift(1).isna().all(axis=1)
    delta = delta.where(~first, weights.sum(axis=1))
    changed = delta > 1e-12          # 只在真正调仓的 bar 计换手 ✓
    turnover = delta.where(changed, 0.0).fillna(0.0)
    turnover_oneway = 0.5 * turnover
    costs = turnover * float(cost)
    net = gross - costs
    metrics = _metrics(net, periods)
    last = (weights.iloc[-1].dropna()
            if len(weights) else pd.Series(dtype=float))
    metrics.update({
        'turnover_mean': float(turnover.mean()),
        'turnover_oneway_mean': float(turnover_oneway.mean()),
        'cost_total': float(costs.sum()),
        'n_strategies': int(frame.shape[1]),
        'max_weight': float(last.max()) if len(last) else 0.0,
        'min_weight': float(last.min()) if len(last) else 0.0,
        'effective_n': (float(1.0 / max(float((last ** 2).sum()), 1e-18))
                        if len(last) else 0.0),
        'execution': 'next_close',
    })
    if turnover_limit is not None:
        metrics['turnover_limit'] = float(turnover_limit)
    if benchmark_weights is not None:
        try:
            vector = _bound_vector(list(frame.columns),
                                   benchmark_weights, 0.0)
            bench = pd.Series(frame.to_numpy(dtype=float) @ vector,
                              index=frame.index)
        except Exception:                                    # noqa: BLE001
            bench = None
    elif isinstance(benchmark, str) and benchmark in frame.columns:
        bench = frame[benchmark].astype(float)
    elif isinstance(benchmark, pd.Series):
        bench = benchmark.reindex(frame.index).fillna(0.0).astype(float)
    else:
        bench = None
    if bench is None:
        bench = frame.mean(axis=1)
    return AllocationResult(
        weights=weights, gross=gross, costs=costs, turnover=turnover,
        net=net, metrics=metrics, method=method, bench=bench,
        constraints={
            'min_weight': _jsonable_bound(min_weight),
            'max_weight': _jsonable_bound(max_weight),
            'turnover_limit': turnover_limit,
            'allow_short': bool(allow_short),
            'risk_aversion': float(risk_aversion),
            'rf': float(rf),
            'n_clusters': n_clusters,
        })


def _jsonable_bound(value: Any) -> Any:
    if value is None or isinstance(value, (int, float)):
        return value
    if isinstance(value, dict):
        return {str(key): item for key, item in value.items()}
    if isinstance(value, pd.Series):
        return {str(key): item for key, item in value.to_dict().items()}
    if isinstance(value, (list, tuple, np.ndarray)):
        return list(value)
    return str(value)


# ---------------------------------------------------------------------------
# 多因子 / 多信号合成
# ---------------------------------------------------------------------------
def combine_signals(signals: dict[str, pd.DataFrame],
                    weights: dict[str, float] | None = None,
                    method: str = 'csrank') -> pd.DataFrame:
    """多个因子信号 → 合成分数（默认截面排名加权 ✓）

    Args:
        signals: ``{name: 宽表(dates × instruments)}``
        weights: 每个信号的权重（默认等权）
        method: ``csrank``（截面排名）/ ``raw``（原值）
    """
    if not signals:
        raise ValueError('signals 不能为空')
    frames = {}
    for name, value in signals.items():
        frame = value.values if hasattr(value, 'values') and not isinstance(
            value, pd.DataFrame) else value
        frame = pd.DataFrame(frame).astype(float)
        if method == 'csrank':
            frame = frame.rank(axis=1, pct=True)
        elif method != 'raw':
            raise ValueError("method 只能是 'csrank' 或 'raw'")
        frames[str(name)] = frame
    if weights is None:
        weight_map = {name: 1.0 for name in signals}
    else:
        weight_map = {str(key): float(value)
                      for key, value in weights.items()}
    total = sum(weight_map.values())
    if total <= 0:
        raise ValueError('weights 之和必须 > 0')
    output = None
    for name, frame in frames.items():
        weight = weight_map.get(name, 0.0) / total
        piece = frame * weight
        output = piece if output is None else output.add(piece, fill_value=0.0)
    return output


def combine_portfolios(results: dict, method: str = 'equal',
                       window: int = 60, rebalance: int = 1,
                       cost: float = 0.0, **kwargs: Any) -> AllocationResult:
    """多个 ``PortfolioResult`` / 收益序列 → 组合 ✓"""
    series = {}
    for name, item in results.items():
        if isinstance(item, pd.Series):
            series[str(name)] = item.astype(float)
        else:
            normal = getattr(item, 'report_normal', None)
            if normal is None:
                raise TypeError(f'{name} 不是 PortfolioResult / Series')
            series[str(name)] = (
                normal['return'].fillna(0.0) - normal['cost'].fillna(0.0))
    frame = pd.concat(series, axis=1)
    return allocate(frame, method=method, window=window,
                    rebalance=rebalance, cost=cost, **kwargs)
