"""面板因子评估（``minibt.lab.panel_factor``）

qlib 那套「因子 → 截面评估」的数值层（**先做数值，图在后面**）：

```text
IC / Rank IC        每日截面相关
分组收益            Group1..N（按分数降序等数量分组）
long-short          Group1 - GroupN
long-average        Group1 - 全市场均值
累计收益            组收益 cumsum
月度 IC             IC 按年月平均
IC 分布 / Q-Q       直方图数据 + 正态分位
自相关              score 与 lag 前的秩相关
换手                Top / Bottom 分组的成员变化
```

单标的（只有 1 个 instrument）自动退化成**时序模式**：滚动 IC + 时序分位分组，
``report.mode`` 会标成 ``'time-series'``（避免把两种口径混在一起 ✗）。

用法::

    from minibt.lab import Panel, evaluate_panel_factor

    panel = Panel.from_local({'pp2701': 'DCE_pp2701_60', 'l2701': 'DCE_l2701_60'})
    factor = panel['close'].pct_change(20)        # 一个简单的动量因子
    report = evaluate_panel_factor(factor, panel=panel, horizon=1)
    report.summary()
    report.save('strategy-lab/factor_eval')
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .panel import FactorFrame, Panel

__all__ = ['PanelFactorReport', 'evaluate_panel_factor']

_GROUPS = 5


def _as_wide(value) -> pd.DataFrame:
    if isinstance(value, FactorFrame):
        return value.values
    if isinstance(value, pd.Series):
        return value.to_frame()
    if isinstance(value, pd.DataFrame):
        return value
    raise TypeError(f'需要宽表 / FactorFrame，收到 {type(value).__name__}')


def _row_corr(left: pd.DataFrame, right: pd.DataFrame,
              method: str = 'pearson', min_obs: int = 5) -> pd.Series:
    """按行（每天）算截面相关（自动跳过 NaN ✓）"""
    left, right = left.align(right, join='inner')
    mask = left.notna() & right.notna()
    left = left.where(mask)
    right = right.where(mask)
    if method == 'spearman':
        left = left.rank(axis=1)
        right = right.rank(axis=1)
    count = mask.sum(axis=1)
    left_mean = left.mean(axis=1)
    right_mean = right.mean(axis=1)
    left_dev = left.sub(left_mean, axis=0)
    right_dev = right.sub(right_mean, axis=0)
    cov = (left_dev * right_dev).sum(axis=1)
    left_var = (left_dev * left_dev).sum(axis=1)
    right_var = (right_dev * right_dev).sum(axis=1)
    denominator = np.sqrt(left_var * right_var)
    corr = cov / denominator.replace(0.0, np.nan)
    return corr.where(count >= int(min_obs)).replace([np.inf, -np.inf], np.nan)


def _group_returns(factor: pd.DataFrame, label: pd.DataFrame,
                   n_groups: int = _GROUPS) -> pd.DataFrame:
    groups = FactorFrame(factor, name='factor').quantile_groups(n_groups)
    out: dict[str, pd.Series] = {}
    for index in range(1, n_groups + 1):
        out[f'Group{index}'] = label.where(groups == index).mean(axis=1)
    out['long-short'] = out['Group1'] - out[f'Group{n_groups}']
    out['long-average'] = out['Group1'] - label.mean(axis=1)
    return pd.DataFrame(out)


def _monthly_ic(ic: pd.Series) -> pd.DataFrame:
    clean = ic.dropna()
    if clean.empty:
        return pd.DataFrame()
    grouped = clean.groupby([clean.index.year, clean.index.month]).mean()
    grouped.index.names = ['year', 'month']
    return grouped.unstack('month')


def _ic_distribution(values, n_bins: int = 20) -> dict:
    clean = pd.Series(values).dropna().to_numpy(dtype=float)
    if clean.size < 2:
        return {}
    low, high = float(clean.min()), float(clean.max())
    span = high - low
    if span <= 0:
        edges = np.array([low - 0.5, low + 0.5])
    else:
        edges = np.linspace(low, high, int(n_bins) + 1)
    counts, edges = np.histogram(clean, bins=edges)
    return {
        'bins': ((edges[:-1] + edges[1:]) / 2).tolist(),
        'counts': counts.tolist(),
        'edges': edges.tolist(),
        'mean': float(clean.mean()),
        'std': float(clean.std(ddof=1)) if clean.size > 1 else float('nan'),
        'min': low,
        'max': high,
        'n': int(clean.size),
    }


def _qq(values) -> dict:
    """Q-Q：标准化后的观测分位 vs 正态理论分位（qlib 用 ``fit=True`` ✓）"""
    clean = np.sort(pd.Series(values).dropna().to_numpy(dtype=float))
    n = clean.size
    if n < 3:
        return {}
    from statistics import NormalDist

    normal = NormalDist()
    probabilities = (np.arange(1, n + 1) - 0.5) / n
    theoretical = np.array([normal.inv_cdf(float(item))
                            for item in probabilities])
    std = clean.std(ddof=1)
    observed = (clean - clean.mean()) / std if std else clean * 0.0
    return {
        'theoretical': theoretical.tolist(),
        'observed': observed.tolist(),
        'line': [[float(theoretical.min()), float(theoretical.min())],
                 [float(theoretical.max()), float(theoretical.max())]],
        'n': int(n),
    }


def _autocorr(factor: pd.DataFrame, lag: int = 1,
              min_obs: int = 5) -> pd.Series:
    return _row_corr(factor, factor.shift(int(lag)), method='spearman',
                     min_obs=min_obs)


def _turnover(factor: pd.DataFrame, quantile: float = 0.2,
              lag: int = 1) -> pd.DataFrame:
    instruments = int(factor.shape[1])
    size = max(1, int(instruments * float(quantile)))
    current_rank = factor.rank(axis=1, ascending=False, method='first')
    previous_rank = factor.shift(int(lag)).rank(
        axis=1, ascending=False, method='first')
    top_now = current_rank <= size
    top_prev = previous_rank <= size
    bottom_now = current_rank > instruments - size
    bottom_prev = previous_rank > instruments - size
    top = 1.0 - (top_now & top_prev).sum(axis=1) / size
    bottom = 1.0 - (bottom_now & bottom_prev).sum(axis=1) / size
    return pd.DataFrame({'Top': top, 'Bottom': bottom})


def _summary(ic: pd.Series, rank_ic: pd.Series,
             group_returns: pd.DataFrame | None, mode: str) -> dict:
    ic = ic.dropna()
    rank_ic = rank_ic.dropna()
    ic_std = float(ic.std(ddof=1)) if len(ic) > 1 else float('nan')
    rank_std = float(rank_ic.std(ddof=1)) if len(rank_ic) > 1 else float('nan')
    summary = {
        'mode': mode,
        'n_days': int(len(ic)),
        'ic_mean': float(ic.mean()) if len(ic) else float('nan'),
        'ic_std': ic_std,
        'icir': float(ic.mean() / ic_std) if ic_std else float('nan'),
        'positive_ic_ratio': float((ic > 0).mean()) if len(ic) else float('nan'),
        'rank_ic_mean': float(rank_ic.mean()) if len(rank_ic) else float('nan'),
        'rank_icir': (float(rank_ic.mean() / rank_std) if rank_std
                      else float('nan')),
    }
    if group_returns is not None and not group_returns.empty:
        long_short = group_returns['long-short'].dropna()
        ls_std = float(long_short.std(ddof=1)) if len(long_short) > 1 else 0.0
        summary.update({
            'long_short_mean': float(long_short.mean()) if len(long_short)
            else float('nan'),
            'long_short_ir': (float(long_short.mean() / ls_std) if ls_std
                              else float('nan')),
        })
    return summary


@dataclass
class PanelFactorReport:
    """面板因子评估结果（数值部分）✓"""

    name: str
    mode: str
    ic: pd.Series
    rank_ic: pd.Series
    group_returns: pd.DataFrame = field(default_factory=pd.DataFrame)
    group_cum: pd.DataFrame = field(default_factory=pd.DataFrame)
    monthly_ic: pd.DataFrame = field(default_factory=pd.DataFrame)
    layered: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))
    ic_distribution: dict = field(default_factory=dict)
    qq: dict = field(default_factory=dict)
    autocorr: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))
    turnover: pd.DataFrame = field(default_factory=pd.DataFrame)
    summary: dict = field(default_factory=dict)
    meta: dict = field(default_factory=dict)

    # ------------------------------------------------------------------
    def to_frame(self) -> pd.DataFrame:
        """IC / Rank IC 表（index = 日期）✓"""
        return pd.DataFrame({'ic': self.ic, 'rank_ic': self.rank_ic})

    def layered_frame(self) -> pd.DataFrame:
        if self.layered.empty:
            return pd.DataFrame()
        return self.layered.to_frame('mean_return')

    def save(self, directory, prefix: str | None = None) -> list[str]:
        """落盘：JSON + IC CSV + 分组累计 CSV + 月度 IC CSV ✓"""
        root = Path(directory)
        root.mkdir(parents=True, exist_ok=True)
        stem = prefix or f'panel_factor_{self.name}'
        paths: list[str] = []

        payload = {
            'name': self.name,
            'mode': self.mode,
            'summary': self.summary,
            'ic_distribution': self.ic_distribution,
            'qq': self.qq,
            'monthly_ic': {
                'years': [str(item) for item in self.monthly_ic.index],
                'months': [int(item) for item in self.monthly_ic.columns],
                'values': self.monthly_ic.to_numpy().tolist(),
            } if not self.monthly_ic.empty else {},
            'layered': {str(key): float(value)
                        for key, value in self.layered.items()},
            'meta': self.meta,
        }
        json_path = root / f'{stem}.json'
        json_path.write_text(json.dumps(payload, ensure_ascii=False,
                                        indent=2), encoding='utf-8')
        paths.append(str(json_path))

        paths.append(self._save_csv(self.to_frame(), root / f'{stem}_ic.csv'))
        if not self.group_cum.empty:
            paths.append(self._save_csv(self.group_cum,
                                        root / f'{stem}_group_cum.csv'))
        if not self.turnover.empty:
            paths.append(self._save_csv(self.turnover,
                                        root / f'{stem}_turnover.csv'))
        return paths

    @staticmethod
    def _save_csv(frame: pd.DataFrame, path: Path) -> str:
        frame.to_csv(path, encoding='utf-8-sig')
        return str(path)


def evaluate_panel_factor(factor, label=None, panel: Panel | None = None,
                          horizon: int = 1, n_groups: int = _GROUPS,
                          lag: int = 0, min_obs: int = 0,
                          quantile: float = 0.2,
                          ic_window: int = 60,
                          name: str = 'factor') -> PanelFactorReport:
    """评估一个因子（面板 = 截面模式；单标的 = 时序模式 ✓）

    Args:
        factor: 宽表 / ``FactorFrame`` / ``Series``（列 = 标的，index = 日期）
        label: 未来收益宽表；不给就用 ``panel.returns(horizon)``
        panel: 给了才能自动算 label（``close`` 的 ``horizon`` 期收益）
        horizon: label 的持有期（bar 数）
        n_groups: 分组数（默认 5）
        lag: 因子滞后几根再用（0 = 当天信号预测未来 ✓）
        min_obs: 当天至少多少个标的才算 IC
        quantile: 换手的 Top / Bottom 比例（默认 20%）
        ic_window: **单标的模式**下滚动 IC 的窗口
        name: 因子名（写台账用）
    """
    wide = _as_wide(factor)
    if label is None:
        if panel is None:
            raise ValueError('label 和 panel 至少给一个')
        label_wide = panel.returns(horizon)
    else:
        label_wide = _as_wide(label)

    instruments = [item for item in wide.columns
                   if item in label_wide.columns]
    # 分组数不能超过标的数（2 个标的切 5 组会有一半空组 ✗）
    n_groups = max(2, min(int(n_groups), len(instruments)))
    dates = wide.index.intersection(label_wide.index)
    wide = wide.reindex(index=dates, columns=instruments)
    label_wide = label_wide.reindex(index=dates, columns=instruments)
    if lag:
        wide = wide.shift(int(lag))

    mode = 'cross-section' if len(instruments) > 1 else 'time-series'
    # 当天至少要有几个标的才算 IC：2 个标的时不能要求 5 个 ✗
    if not min_obs:
        min_obs = max(2, min(5, len(instruments)))
    min_obs = max(2, int(min_obs))
    meta = {'n_instruments': len(instruments), 'n_dates': len(dates),
            'horizon': int(horizon), 'lag': int(lag),
            'n_groups': int(n_groups), 'quantile': float(quantile),
            'min_obs': int(min_obs)}

    if mode == 'cross-section':
        ic = _row_corr(wide, label_wide, 'pearson', min_obs)
        rank_ic = _row_corr(wide, label_wide, 'spearman', min_obs)
        group_returns = _group_returns(wide, label_wide, n_groups)
        group_cum = group_returns.cumsum()
        layered = group_returns[[f'Group{index}'
                                 for index in range(1, n_groups + 1)]].mean()
        monthly = _monthly_ic(ic)
        autocorr = _autocorr(wide, 1, min_obs)
        turnover = _turnover(wide, quantile, 1)
    else:
        series = wide.iloc[:, 0]
        target = label_wide.iloc[:, 0]
        window = max(5, int(ic_window))
        ic = (series.rolling(window, min_periods=window).corr(target)
              .replace([np.inf, -np.inf], np.nan))
        rank_ic = (series.rank().rolling(window, min_periods=window)
                   .corr(target.rank())
                   .replace([np.inf, -np.inf], np.nan))
        pair = pd.DataFrame({'factor': series, 'label': target}).dropna()
        if pair.shape[0] >= n_groups * 2 and pair['factor'].nunique() >= n_groups:
            buckets = pd.qcut(pair['factor'].rank(method='first'), n_groups,
                              labels=False)
            layered = pair['label'].groupby(buckets).mean()
            layered.index = [f'Group{int(item) + 1}' for item in layered.index]
        else:
            layered = pd.Series(dtype=float)
        group_returns = pd.DataFrame()
        group_cum = pd.DataFrame()
        monthly = _monthly_ic(ic)
        autocorr = (series.rank().rolling(window, min_periods=window)
                    .corr(series.shift(1).rank())
                    .replace([np.inf, -np.inf], np.nan))
        turnover = pd.DataFrame()

    summary = _summary(ic, rank_ic,
                       group_returns if mode == 'cross-section' else None,
                       mode)
    if mode == 'time-series' and not layered.empty:
        summary['long_short_mean'] = float(layered.iloc[-1] - layered.iloc[0])
    distribution = _ic_distribution(ic)
    qq = _qq(ic)

    return PanelFactorReport(
        name=name, mode=mode, ic=ic.rename('ic'), rank_ic=rank_ic.rename('rank_ic'),
        group_returns=group_returns, group_cum=group_cum,
        monthly_ic=monthly, layered=layered,
        ic_distribution=distribution, qq=qq,
        autocorr=autocorr.rename('autocorr'), turnover=turnover,
        summary=summary, meta=meta)
