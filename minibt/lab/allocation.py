"""多策略 / 多因子加权（``minibt.lab.allocation``）

组合层的最后一块：把多个策略（或多因子）的收益 / 信号合成一个组合。

```text
多个策略收益序列 → 权重（等权 / 等风险 / 风险预算）→ 组合净值
多个因子信号     → 截面排名加权 → 合成分数 → 交给 PortfolioBacktest
```

```python
from minibt.lab import allocation

result = allocation.allocate(returns, method='risk_parity',
                             window=60, rebalance=20)
result.metrics            # 组合收益 / 夏普 / 回撤 / 换手
result.weights            # 每日权重（ffill）
result.report_normal      # 可接 report.portfolio_report（图 7）
```

方法：

| 方法 | 权重 |
| --- | --- |
| `equal` | 等权 |
| `inverse_vol` | `w ∝ 1/σ`（朴素风险平价） |
| `risk_parity` | 等风险贡献（ERC，迭代求解） |
| `risk_budget` | 指定风险预算（`budgets`） |
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .metrics import max_drawdown, sharpe_ratio

__all__ = ['equal_weights', 'inverse_volatility', 'risk_parity',
           'risk_budget_weights', 'rolling_weights', 'allocate',
           'AllocationResult', 'combine_signals', 'combine_portfolios']

METHODS = ('equal', 'inverse_vol', 'risk_parity', 'risk_budget')


def _clean(returns: pd.DataFrame) -> pd.DataFrame:
    frame = returns.copy().astype(float)
    return frame.replace([np.inf, -np.inf], np.nan)


def _normalize(weights: pd.Series) -> pd.Series:
    weights = weights.astype(float).clip(lower=0.0)
    total = float(weights.sum())
    if total <= 0 or not np.isfinite(total):
        return pd.Series(1.0 / max(1, len(weights)), index=weights.index)
    return weights / total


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


def _estimate(history: pd.DataFrame, method: str, budgets=None) -> pd.Series:
    method = str(method).lower()
    if method == 'equal':
        return equal_weights(history)
    if method in ('inverse_vol', 'inv_vol'):
        return inverse_volatility(history)
    if method in ('risk_parity', 'erc'):
        return risk_parity(history)
    if method in ('risk_budget', 'budget'):
        if budgets is None:
            raise ValueError('risk_budget 需要 budgets')
        return risk_budget_weights(history, budgets)
    raise ValueError(f'未知方法 {method!r}：{METHODS}')


def rolling_weights(returns: pd.DataFrame, method: str = 'equal',
                    window: int = 60, rebalance: int = 1,
                    budgets=None, min_periods: int | None = None) -> pd.DataFrame:
    """滚动估计权重（只用**过去** window 根，防未来函数 ✓）"""
    frame = _clean(returns)
    if frame.empty:
        raise ValueError('returns 为空')
    window = max(2, int(window))
    rebalance = max(1, int(rebalance))
    periods = int(min_periods or window)
    periods = max(2, min(periods, len(frame)))

    out = pd.DataFrame(np.nan, index=frame.index, columns=frame.columns)
    for index in range(periods - 1, len(frame), rebalance):
        history = frame.iloc[max(0, index - window + 1):index + 1]
        weights = _estimate(history, method, budgets)
        out.iloc[index] = weights.reindex(frame.columns).fillna(0.0)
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
        }, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
        paths.append(str(meta))
        return paths

    def __repr__(self) -> str:
        return (f'AllocationResult({self.method}, {len(self.net)} 天, '
                f'{self.weights.shape[1]} 个策略)')


def allocate(returns: pd.DataFrame, method: str = 'equal',
             window: int = 60, rebalance: int = 1,
             cost: float = 0.0, budgets=None,
             periods: int = 252) -> AllocationResult:
    """多策略收益 → 组合净值 ✓

    Args:
        returns: 每个策略一列（日期 × 策略）
        method: ``equal`` / ``inverse_vol`` / ``risk_parity`` / ``risk_budget``
        window: 估计权重的回看根数
        rebalance: 调仓间隔（bar 数）
        cost: 单边成本率（按换手计算）
        budgets: ``risk_budget`` 的风险预算（dict / list）
    """
    frame = _clean(returns)
    weights = rolling_weights(frame, method=method, window=window,
                              rebalance=rebalance, budgets=budgets)
    applied = weights.shift(1).fillna(0.0)
    gross = (applied * frame).sum(axis=1)
    delta = weights.diff().abs().sum(axis=1)
    # 第一次建仓也要算换手（diff 在首行是 NaN ✗）
    first = weights.notna().any(axis=1) & weights.shift(1).isna().all(axis=1)
    delta = delta.where(~first, weights.sum(axis=1))
    changed = delta > 1e-12          # 只在真正调仓的 bar 计换手 ✓
    turnover = delta.where(changed, 0.0).fillna(0.0)
    costs = turnover * float(cost)
    net = gross - costs
    metrics = _metrics(net, periods)
    metrics.update({
        'turnover_mean': float(turnover.mean()),
        'cost_total': float(costs.sum()),
        'n_strategies': int(frame.shape[1]),
    })
    return AllocationResult(
        weights=weights, gross=gross, costs=costs, turnover=turnover,
        net=net, metrics=metrics, method=method,
        bench=frame.mean(axis=1))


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
                       cost: float = 0.0) -> AllocationResult:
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
                    rebalance=rebalance, cost=cost)
