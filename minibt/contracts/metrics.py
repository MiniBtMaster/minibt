# -*- coding: utf-8 -*-
"""轻量回测指标计算（不依赖 quantstats / matplotlib / scipy.stats）。

P0-5：回测结束后打印账户信息 / 核心指标不应该先导入 2–3 秒的 quantstats。
这里用 numpy/pandas + 标准库实现 ``_compute_backtest_metrics`` 所需的数值指标；
统计报告（tearsheet/绘图）仍按需走 quantstats ✓
"""
from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np
import pandas as pd

__all__ = ['compute_return_metrics']


def _finite(value, default: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def compute_return_metrics(returns) -> dict:
    """从收益率序列计算核心指标（口径尽量与 quantstats.stats 对齐）✓

    Args:
        returns: 收益率序列（``pct_change()[1:]``，可含 NaN）

    Returns:
        dict: ``compounded / sharpe / max_drawdown / value_at_risk /
        risk_return_ratio / profit_factor / profit_ratio / avg_return /
        avg_win / avg_loss``
    """
    series = pd.Series(returns, dtype='float64').replace(
        [np.inf, -np.inf], np.nan).dropna()
    out = {
        'compounded': 0.0,
        'sharpe': 0.0,
        'max_drawdown': 0.0,
        'value_at_risk': 0.0,
        'risk_return_ratio': 0.0,
        'profit_factor': 0.0,
        'profit_ratio': 0.0,
        'avg_return': 0.0,
        'avg_win': 0.0,
        'avg_loss': 0.0,
    }
    if series.empty:
        return out

    values = series.to_numpy(dtype='float64')
    mean = float(np.mean(values))
    std = float(np.std(values, ddof=1)) if len(values) > 1 else 0.0
    out['compounded'] = _finite(np.prod(1.0 + values) - 1.0)
    out['sharpe'] = _finite(mean / std * math.sqrt(252.0)) if std > 0 else 0.0
    out['risk_return_ratio'] = _finite(mean / std) if std > 0 else 0.0

    # 最大回撤：把收益换算成净值（初始 1.0），取 peak→trough 最大跌幅（负值）
    wealth = np.concatenate(([1.0], np.cumprod(1.0 + values)))
    peaks = np.maximum.accumulate(wealth)
    with np.errstate(divide='ignore', invalid='ignore'):
        drawdowns = np.where(peaks != 0, wealth / peaks - 1.0, 0.0)
    out['max_drawdown'] = _finite(np.min(drawdowns)) if len(drawdowns) else 0.0

    # VaR（95%，正太近似；quantstats 默认 sigma=1, confidence=0.95）
    try:
        z = NormalDist().inv_cdf(0.05)
    except Exception:                                        # noqa: BLE001
        z = -1.6448536269514722
    out['value_at_risk'] = _finite(mean + std * z)

    positive = values[values > 0]
    negative = values[values < 0]
    nonzero = values[values != 0]
    gain = float(positive.sum()) if positive.size else 0.0
    loss = float(negative.sum()) if negative.size else 0.0
    out['profit_factor'] = _finite(gain / abs(loss)) if loss < 0 else (
        float(gain > 0) if gain > 0 else 0.0)
    avg_win = float(positive.mean()) if positive.size else 0.0
    avg_loss = float(negative.mean()) if negative.size else 0.0
    out['avg_return'] = _finite(nonzero.mean()) if nonzero.size else 0.0
    out['avg_win'] = _finite(avg_win)
    out['avg_loss'] = _finite(avg_loss)
    out['profit_ratio'] = (_finite(avg_win / abs(avg_loss))
                           if avg_loss != 0 else 0.0)
    return out
