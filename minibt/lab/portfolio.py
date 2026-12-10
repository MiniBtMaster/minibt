"""组合回测（``minibt.lab.portfolio``）

qlib 「信号 → 组合 → 回测」那一步的轻量实现（日频 / 任意 bar 频率均可）：

```python
from minibt import lab

panel = lab.Panel.from_local({'a': 'DCE_pp2701_60', 'b': 'DCE_l2701_60'})
signal = lab.expr.evaluate('CSRank(Ref($close, 20) / $close - 1)', panel)

result = lab.PortfolioBacktest(
    lab.PortfolioConfig(topk=1, n_drop=1)).run(panel, signal)

result.report_normal     # bench / return / cost / turnover（qlib 同名字段 ✓）
result.report_data()     # cum_* / *_mdd（图 7 直接画）
result.metrics()         # 年化 / 夏普 / 回撤 / 信息比率 / 换手
result.positions         # 每日持仓权重
```

口径（与 qlib ``TopkDropoutStrategy`` + ``report_normal`` 对齐）：

* ``shift=1``：用 T 日信号，在 T+1 日**收盘**调仓（qlib 默认口径 ✓）；
* ``return`` = 当日持仓的**毛收益**（权重按收益漂移后加权）；
* ``cost`` = 按换手计算的成本率（开仓 / 平仓 / 最小费用）；
* ``turnover`` = ``sum(|Δw|)``（买卖双边；topk50 换 5 个 ≈ 0.2 ✓）；
* 涨跌停：``|open_t / close_{t-1} - 1| >= limit_threshold`` 的标的不调仓；
* ``report_data()`` 的 ``cum_*`` / ``*_mdd`` 与 qlib ``_calculate_report_data`` 一致。

限制：权重空间撮合（不按手数取整），适合研究；实盘仍走 ``Bt`` / desk。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .panel import Panel

__all__ = ['PortfolioConfig', 'TopkDropoutStrategy', 'WeightStrategy',
           'PortfolioBacktest', 'PortfolioResult', 'build_report_data']


@dataclass
class PortfolioConfig:
    """组合回测配置 ✓"""

    topk: int = 5
    bottomk: int = 1
    long_short: bool = False
    #: 单标的最大权重（0 = 不限制）✓
    max_weight: float = 0.0
    #: 当日成交量下限（0 = 不限制）✓
    min_volume: float = 0.0
    n_drop: int = 1
    #: 调仓频率（bar 数；1 = 每根）
    rebalance: int = 1
    #: 信号滞后（T 日信号 T+shift 日调仓；qlib 默认 1 ✓）
    shift: int = 1
    #: 交易成本（比例；qlib 默认 open 0.0005 / close 0.0015）
    open_cost: float = 0.0005
    close_cost: float = 0.0015
    #: 每笔最小费用（占组合比例；0 = 不设）
    min_cost: float = 0.0
    #: 涨跌停阈值（None = 不检查）
    limit_threshold: float | None = None
    init_cash: float = 1.0
    #: 年化期数（日线 252 / 60 分钟 ≈ 252*4 / 1 分钟 ≈ 252*240）
    periods: int = 252


class Strategy:
    """策略基类：给定信号行与当前持仓 → 目标权重 ✓"""

    def target(self, signal: pd.Series, holdings: list[str],
               previous: pd.Series) -> pd.Series:
        raise NotImplementedError


class TopkDropoutStrategy(Strategy):
    """持有分数最高的 topk 个；每次最多换掉 n_drop 个 ✓"""

    def __init__(self, topk: int = 5, n_drop: int = 1,
                 bottomk: int = 1, long_short: bool = False):
        self.topk = max(1, int(topk))
        self.n_drop = max(0, int(n_drop))
        self.bottomk = max(1, int(bottomk))
        self.long_short = bool(long_short)

    def target(self, signal, holdings, previous):
        valid = signal.dropna().sort_values(ascending=False)
        if valid.empty:
            return pd.Series(dtype=float)
        top = list(valid.index[:self.topk])
        if self.long_short:
            bottom = list(valid.index[-self.bottomk:])
            names = top + [name for name in bottom
                           if name not in top]
            if not names:
                return pd.Series(dtype=float)
            weight = 1.0 / len(names)
            target = pd.Series(weight, index=names, dtype=float)
            target[bottom] = -weight
            return target
        if not holdings:
            # 空仓建仓：一次买满 topk（不是只买 n_drop 个 ✗）
            return pd.Series(1.0 / self.topk, index=top, dtype=float)
        held = [name for name in holdings if name in signal.index]
        drop_pool = [name for name in held if name not in top]
        drop_pool.sort(key=lambda name: float(signal.get(name, -np.inf)))
        sell = set(drop_pool[:self.n_drop])
        buy_pool = [name for name in valid.index
                    if name not in held and name not in sell]
        buy = list(buy_pool[:self.n_drop])
        new = [name for name in held if name not in sell] + buy
        # 只保留 topk（初始 / 异常时收敛）
        new = [name for name in new if name in valid.index][:self.topk]
        if not new:
            return pd.Series(dtype=float)
        weight = 1.0 / self.topk
        return pd.Series(weight, index=new, dtype=float)


class WeightStrategy(Strategy):
    """直接给目标权重（dates × instruments）✓"""

    def __init__(self, weights: pd.DataFrame, min_change: float = 0.0):
        self.weights = weights.astype(float)
        self.min_change = float(min_change)

    def target(self, signal, holdings, previous):
        # 回测里会把 signal 行的 name 设成信号日期 ✓
        date = getattr(signal, 'name', None)
        if date is not None and date in self.weights.index:
            return self.weights.loc[date].dropna()
        return self.weights.iloc[-1].dropna()


def build_report_data(report_normal: pd.DataFrame) -> pd.DataFrame:
    """``report_normal`` → qlib 图 7 的派生列 ✓

    输入列：``bench`` / ``return`` / ``cost`` / ``turnover``；
    输出：``cum_bench`` / ``cum_return_wo_cost`` / ``cum_return_w_cost`` /
    ``return_wo_mdd`` / ``return_w_cost_mdd`` / ``cum_ex_return_*`` /
    ``cum_ex_return_*_mdd`` / ``turnover``（与 qlib 一致）。
    """
    frame = report_normal.copy()
    for column in ('bench', 'return', 'cost', 'turnover'):
        if column not in frame.columns:
            frame[column] = 0.0

    def _mdd(series: pd.Series) -> pd.Series:
        return series - series.cummax()

    out = pd.DataFrame(index=frame.index)
    out['cum_bench'] = frame['bench'].cumsum()
    out['cum_return_wo_cost'] = frame['return'].cumsum()
    out['cum_return_w_cost'] = (frame['return'] - frame['cost']).cumsum()
    out['return_wo_mdd'] = _mdd(out['cum_return_wo_cost'])
    out['return_w_cost_mdd'] = _mdd(out['cum_return_w_cost'])
    ex_wo = (frame['return'] - frame['bench']).cumsum()
    ex_w = (frame['return'] - frame['bench'] - frame['cost']).cumsum()
    out['cum_ex_return_wo_cost'] = ex_wo
    out['cum_ex_return_w_cost'] = ex_w
    out['cum_ex_return_wo_cost_mdd'] = _mdd(ex_wo)
    out['cum_ex_return_w_cost_mdd'] = _mdd(ex_w)
    out['turnover'] = frame['turnover']
    return out.sort_index()


@dataclass
class PortfolioResult:
    """组合回测结果 ✓"""

    report_normal: pd.DataFrame
    positions: pd.DataFrame = field(default_factory=pd.DataFrame)
    trades: pd.DataFrame = field(default_factory=pd.DataFrame)
    config: PortfolioConfig = field(default_factory=PortfolioConfig)

    def report_data(self) -> pd.DataFrame:
        """图 7 用的派生列（qlib 口径 ✓）"""
        return build_report_data(self.report_normal)

    def metrics(self) -> dict:
        periods = int(self.config.periods)
        returns = self.report_normal['return'].fillna(0.0)
        costs = self.report_normal['cost'].fillna(0.0)
        net = returns - costs
        total = float((1.0 + net).prod() - 1.0)
        n = max(1, len(net))
        annual = (-1.0 if total <= -1.0
                  else (1.0 + total) ** (periods / n) - 1.0)
        std = float(net.std(ddof=1)) if n > 1 else float('nan')
        sharpe = (float(net.mean() / std * np.sqrt(periods))
                  if std else float('nan'))
        equity = (1.0 + net).cumprod()
        mdd = float((equity / equity.cummax() - 1.0).min())
        excess = (returns - self.report_normal['bench'].fillna(0.0)).fillna(0.0)
        ex_std = float(excess.std(ddof=1)) if n > 1 else float('nan')
        information_ratio = (float(excess.mean() / ex_std * np.sqrt(periods))
                             if ex_std else float('nan'))
        return {
            'total_return_w_cost': total,
            'annual_return': annual,
            'sharpe': sharpe,
            'max_drawdown': mdd,
            'information_ratio': information_ratio,
            'turnover_mean': float(self.report_normal['turnover'].mean()),
            'cost_total': float(costs.sum()),
            'n_days': int(n),
        }

    def summary(self) -> dict:
        payload = dict(self.metrics())
        payload.update({'topk': self.config.topk, 'bottomk': self.config.bottomk,
                        'long_short': self.config.long_short,
                        'max_weight': self.config.max_weight,
                        'min_volume': self.config.min_volume,
                        'n_drop': self.config.n_drop,
                        'cost': {'open': self.config.open_cost,
                                 'close': self.config.close_cost}})
        return payload

    def save(self, directory, stem: str = 'portfolio') -> list[str]:
        root = Path(directory)
        root.mkdir(parents=True, exist_ok=True)
        paths = []
        for name, frame in (('report_normal', self.report_normal),
                            ('report_data', self.report_data()),
                            ('positions', self.positions),
                            ('trades', self.trades)):
            if frame is None or frame.empty:
                continue
            path = root / f'{stem}_{name}.csv'
            frame.to_csv(path, encoding='utf-8-sig')
            paths.append(str(path))
        meta = root / f'{stem}.json'
        meta.write_text(json.dumps(self.summary(), ensure_ascii=False,
                                   indent=2, default=str), encoding='utf-8')
        paths.append(str(meta))
        return paths

    def __repr__(self) -> str:
        return (f'PortfolioResult({len(self.report_normal)} 天, '
                f'topk={self.config.topk}, n_drop={self.config.n_drop})')


class PortfolioBacktest:
    """组合回测（权重空间；qlib TopkDropout 口径 ✓）"""

    def __init__(self, config: PortfolioConfig | None = None,
                 strategy: Strategy | None = None):
        self.config = config or PortfolioConfig()
        self.strategy = strategy or TopkDropoutStrategy(
            self.config.topk, self.config.n_drop,
            self.config.bottomk, self.config.long_short)

    # ------------------------------------------------------------------
    def run(self, panel: Panel, signal: pd.DataFrame,
            benchmark=None) -> PortfolioResult:
        """执行回测

        Args:
            panel: 至少包含 ``close``（涨跌停检查需要 ``open``）
            signal: 宽表（dates × instruments），值越大越看多
            benchmark: 基准日收益（Series / 单列 DataFrame）；默认等权全市场
        """
        if 'close' not in panel:
            raise ValueError('panel 需要 close 字段')
        signal = signal.copy()
        signal = signal.reindex(index=panel.dates, columns=panel.instruments)
        close = panel['close']
        open_ = panel['open'] if 'open' in panel else close
        returns = close.pct_change()
        bench = self._benchmark(benchmark, returns)

        config = self.config
        shift = max(1, int(config.shift))
        dates = list(panel.dates)
        if len(dates) <= shift + 1:
            raise ValueError('数据太短：至少 shift + 2 根')

        weights = pd.Series(0.0, index=panel.instruments)
        holdings: list[str] = []
        equity = float(config.init_cash)
        records = []
        positions = []
        trades = []

        for index in range(shift, len(dates)):
            date = dates[index]
            day_return = returns.loc[date].reindex(panel.instruments)
            gross = float((weights * day_return.fillna(0.0)).sum())
            equity *= (1.0 + gross)
            # 权重随收益漂移（含现金部分）
            if gross > -1:
                weights = (weights * (1.0 + day_return.fillna(0.0))
                           / (1.0 + gross))

            turnover = 0.0
            cost_rate = 0.0
            rebalance_day = ((index - shift) % max(1, int(config.rebalance))
                             == 0)
            if rebalance_day and equity > 0:
                signal_date = dates[index - shift]
                signal_row = signal.loc[signal_date].copy()
                if config.min_volume and 'volume' in panel:
                    volume_row = panel['volume'].loc[
                        signal_date].reindex(panel.instruments)
                    signal_row[volume_row < float(config.min_volume)] = np.nan
                signal_row.name = signal_date
                previous = weights.copy()
                target = self.strategy.target(signal_row, holdings, previous)
                target = target.reindex(panel.instruments).fillna(0.0)
                if config.limit_threshold is not None:
                    if index == 0:
                        locked = pd.Series(False, index=panel.instruments)
                    else:
                        jump = (open_.loc[date]
                                / close.loc[dates[index - 1]] - 1.0).abs()
                        locked = jump >= float(config.limit_threshold)
                    target[locked] = previous[locked]
                # 涨跌停锁住的仓位可能让目标和 >1 → 把自由部分按比例压回去 ✓
                total = float(target.sum())
                if total > 1.0:
                    if config.limit_threshold is not None:
                        free = ~locked
                    else:
                        free = pd.Series(True, index=panel.instruments)
                    free_sum = float(target[free].sum())
                    if free_sum > 0:
                        locked_sum = float(target[~free].sum())
                        target[free] *= (1.0 - locked_sum) / free_sum
                if config.max_weight and config.max_weight > 0:
                    target = target.clip(-float(config.max_weight),
                                        float(config.max_weight))
                    total_abs = float(target.abs().sum())
                    if total_abs > 1.0:
                        target = target / total_abs
                delta = target - previous
                turnover = float(delta.abs().sum())
                if turnover > 0:
                    buy = float(delta.clip(lower=0.0).sum())
                    sell = float(-delta.clip(upper=0.0).sum())
                    cost_value = (buy * float(config.open_cost)
                                  + sell * float(config.close_cost))
                    traded = int((delta.abs() > 1e-12).sum())
                    if config.min_cost:
                        cost_value += traded * float(config.min_cost)
                    # ★ 成本率封顶 99%：净值为 0 时不能再去乘杠杆成本，
                    #   否则 equity 变负数、后面越算越离谱（实测踩到 ✗）
                    cost_rate = min(cost_value / max(equity, 1e-12), 0.99)
                    equity = max(equity * (1.0 - cost_rate), 0.0)
                    if equity <= 0:
                        # 爆仓：清仓停止交易（研究场景的硬止损）
                        weights = pd.Series(0.0, index=panel.instruments)
                        holdings = []
                    else:
                        weights = target.copy()
                        holdings = [name for name in weights.index
                                    if abs(weights[name]) > 1e-12]
                    for name in delta.index[delta.abs() > 1e-12]:
                        trades.append({
                            'datetime': date, 'instrument': name,
                            'delta': float(delta[name]),
                            'side': 'buy' if delta[name] > 0 else 'sell',
                        })
                    for name in holdings:
                        positions.append({
                            'datetime': date, 'instrument': name,
                            'weight': float(weights[name]),
                        })

            records.append({
                'datetime': date, 'bench': float(bench.get(date, 0.0)),
                'return': gross, 'cost': cost_rate,
                'turnover': turnover, 'equity': equity,
            })

        report_normal = pd.DataFrame(records).set_index('datetime')
        positions_frame = (pd.DataFrame(positions)
                           if positions else pd.DataFrame(
                               columns=['datetime', 'instrument', 'weight']))
        trades_frame = (pd.DataFrame(trades)
                        if trades else pd.DataFrame(
                            columns=['datetime', 'instrument', 'delta', 'side']))
        return PortfolioResult(report_normal=report_normal,
                               positions=positions_frame,
                               trades=trades_frame, config=config)

    # ------------------------------------------------------------------
    @staticmethod
    def _benchmark(benchmark, returns: pd.DataFrame) -> pd.Series:
        if benchmark is None:
            return returns.mean(axis=1).fillna(0.0)
        if isinstance(benchmark, pd.DataFrame):
            if benchmark.shape[1] != 1:
                raise ValueError('benchmark 只能是一列')
            benchmark = benchmark.iloc[:, 0]
        return pd.Series(benchmark).reindex(returns.index).fillna(0.0)
