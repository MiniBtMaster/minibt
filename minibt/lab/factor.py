"""因子有效性评估（minibt.lab.factor）

回答一个很朴素的问题：**这个指标到底有没有预测力？**

不先看「策略赚不赚钱」，先看三件事（alphalens 的思路）：

1. **IC**：因子值与未来收益的相关性（默认 Spearman / 秩相关）
2. **ICIR**：IC 的均值 / 标准差——稳不稳定
3. **分层收益**：因子分 5 档，未来收益是否单调
4. **衰减**：预测力能撑几根 bar（horizon = 1/2/3/5/10）

用法（单标的、时间序列）::

    from minibt.lab import evaluate_factor

    report = evaluate_factor(df['rsi14'], price=df['close'], name='rsi14')
    report.summary()        # 判定：有效 / 无效 + 原因
    report.to_frame()       # IC / ICIR 表
    report.save('strategy-lab/factor_eval')

约定：因子序列与价格按**同一索引**对齐；未来收益用
``price[t+h] / price[t] - 1``（末尾 h 根自动为 NaN，不会未来函数 ✓）。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

__all__ = [
    'forward_returns', 'factor_correlation', 'quantile_turnover',
    'FactorReport', 'evaluate_factor',
]


def _as_series(values, name: str = 'value') -> pd.Series:
    series = values if isinstance(values, pd.Series) else pd.Series(values, dtype=float)
    series = series.astype(float).replace([np.inf, -np.inf], np.nan)
    series.name = series.name or name
    return series


def forward_returns(price, horizon: int = 1) -> pd.Series:
    """未来 h 根收益：``price[t+h] / price[t] - 1``（末尾 h 根是 NaN ✓）"""
    series = _as_series(price, 'price')
    horizon = int(horizon)
    if horizon < 1:
        raise ValueError('horizon 必须 >= 1')
    return series.shift(-horizon) / series - 1.0


def _rolling_ic(factor: pd.Series, target: pd.Series, window: int,
                method: str = 'spearman') -> pd.Series:
    """滚动 IC（默认秩相关 = 先 rank 再算 Pearson ✓）"""
    if method == 'spearman':
        left, right = factor.rank(method='average'), target.rank(method='average')
    elif method == 'pearson':
        left, right = factor, target
    else:
        raise ValueError("method 只能是 'spearman' 或 'pearson'")
    min_periods = max(5, int(window) // 2)
    return left.rolling(int(window), min_periods=min_periods).corr(right)


def _ic_stats(ic: pd.Series) -> dict:
    clean = ic.replace([np.inf, -np.inf], np.nan).dropna()
    n = int(clean.size)
    if n < 2:
        return {'ic': float('nan'), 'ic_std': float('nan'), 'icir': float('nan'),
                'positive_ratio': float('nan'), 'n': n, 't_stat': float('nan')}
    mean = float(clean.mean())
    std = float(clean.std(ddof=1))
    icir = mean / std if std else float('nan')
    return {
        'ic': mean,
        'ic_std': std,
        'icir': icir,
        'positive_ratio': float((clean > 0).mean()),
        'n': n,
        't_stat': icir * float(np.sqrt(n - 1)) if np.isfinite(icir) else float('nan'),
    }


def quantile_turnover(factor, n_groups: int = 5) -> pd.Series:
    """分层换手率：每根 bar 有多少比例的标的「换出」了原来的组 ✓

    单标的时序因子用它看「信号翻来翻去有多频繁」；值越高 → 交易成本越高。
    """
    series = _as_series(factor, 'factor')
    valid = series.dropna()
    if valid.empty:
        return pd.Series(dtype=float)
    groups = pd.qcut(valid.rank(method='first'), int(n_groups),
                     labels=False, duplicates='drop')
    turnover = {}
    for group in sorted(pd.unique(groups.dropna())):
        membership = (groups == group).astype(float)
        size = membership.sum()
        if size <= 0:
            continue
        left = ((membership.shift(1) == 1.0) & (membership == 0.0)).astype(float)
        turnover[int(group)] = float(left.sum() / size)
    return pd.Series(turnover, name='turnover').sort_index()


@dataclass
class FactorReport:
    """因子评估结果（IC 表 + 分层 + 衰减 + 判定 ✓）"""

    name: str
    ic: pd.DataFrame
    layered: dict[int, pd.Series] = field(default_factory=dict)
    monotonicity: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))
    turnover: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))
    verdict: dict = field(default_factory=dict)
    meta: dict = field(default_factory=dict)

    # ------------------------------------------------------------------
    def to_frame(self) -> pd.DataFrame:
        """IC / ICIR 表（index = horizon）"""
        return self.ic.copy()

    def layered_frame(self) -> pd.DataFrame:
        """分层收益表（index = 档位，columns = horizon）"""
        if not self.layered:
            return pd.DataFrame()
        return pd.DataFrame(self.layered).sort_index()

    def summary(self) -> dict:
        """判定摘要（可直接打印 / 落盘 ✓）"""
        return {
            'name': self.name,
            'passed': bool(self.verdict.get('passed', False)),
            'reasons': list(self.verdict.get('reasons', [])),
            'primary_horizon': self.verdict.get('primary_horizon'),
            'primary_ic': self.verdict.get('primary_ic'),
            'primary_icir': self.verdict.get('primary_icir'),
            'monotonicity': self.verdict.get('monotonicity'),
            'turnover': float(self.turnover.mean()) if len(self.turnover) else float('nan'),
        }

    def to_dict(self) -> dict:
        return {
            'name': self.name,
            'meta': dict(self.meta),
            'ic': self.ic.reset_index().to_dict(orient='records'),
            'monotonicity': {int(k): float(v) for k, v in self.monotonicity.items()},
            'turnover': {int(k): float(v) for k, v in self.turnover.items()},
            'summary': self.summary(),
        }

    def save(self, directory, prefix: str | None = None) -> list[str]:
        """落盘：``<prefix>.json`` + ``<prefix>_ic.csv`` + ``<prefix>_layered.csv`` ✓"""
        root = Path(directory)
        root.mkdir(parents=True, exist_ok=True)
        stem = prefix or f'factor_{self.name}'
        paths = []
        json_path = root / f'{stem}.json'
        json_path.write_text(json.dumps(self.to_dict(), ensure_ascii=False,
                                        indent=2), encoding='utf-8')
        paths.append(str(json_path))
        ic_path = root / f'{stem}_ic.csv'
        self.ic.to_csv(ic_path, encoding='utf-8-sig')
        paths.append(str(ic_path))
        layered = self.layered_frame()
        if not layered.empty:
            layered_path = root / f'{stem}_layered.csv'
            layered.to_csv(layered_path, encoding='utf-8-sig')
            paths.append(str(layered_path))
        return paths


def evaluate_factor(factor, price=None, returns=None, name: str = 'factor',
                    horizons=(1, 2, 3, 5, 10), n_groups: int = 5,
                    ic_window: int = 60, method: str = 'spearman',
                    min_abs_ic: float = 0.03, min_icir: float = 0.3,
                    min_monotonic: float = 0.6) -> FactorReport:
    """评估一个因子（单标的时序）✓

    Args:
        factor: 因子值序列（列如 ``df['rsi14']``）
        price: 价格序列（给了就自动算未来收益）
        returns: 也可以直接给**下一根**的收益率（只评估 horizon=1）
        name: 因子名（写台账用）
        horizons: 要评估的未来收益周期
        n_groups: 分层档数（默认 5）
        ic_window: 滚动 IC 窗口（bar 数）
        method: ``'spearman'``（默认）/ ``'pearson'``
        min_abs_ic / min_icir / min_monotonic: 判定门槛
            （``|IC| >= 0.03``、``ICIR >= 0.3``、分层单调性 >= 0.6 ✓）

    Returns:
        :class:`FactorReport`
    """
    factor_series = _as_series(factor, name)
    if price is None and returns is None:
        raise ValueError('price 和 returns 至少给一个')
    if price is not None:
        price_series = _as_series(price, 'price')
    else:
        price_series = None
        horizons = (1,)

    rows = {}
    layered: dict[int, pd.Series] = {}
    monotonicity: dict[int, float] = {}
    index = factor_series.index
    for horizon in horizons:
        if price_series is not None:
            target = forward_returns(price_series, horizon)
        else:
            target = _as_series(returns, 'returns')
        target = target.reindex(index)
        stats = _ic_stats(_rolling_ic(factor_series, target, ic_window, method))
        stats['horizon'] = int(horizon)
        rows[int(horizon)] = stats

        # 分层收益：全局分档（单标的时序因子的常规做法 ✓）
        pair = pd.concat([factor_series, target], axis=1).dropna()
        if pair.shape[0] >= n_groups * 2 and pair.iloc[:, 0].nunique() >= n_groups:
            ranks = pair.iloc[:, 0].rank(method='first')
            groups = pd.qcut(ranks, int(n_groups), labels=False, duplicates='drop')
            means = pair.iloc[:, 1].groupby(groups).mean()
            means.index = [int(item) for item in means.index]
            layered[int(horizon)] = means
            if means.size >= 2:
                monotonicity[int(horizon)] = float(
                    pd.Series(means.to_numpy()).corr(
                        pd.Series(np.arange(means.size, dtype=float)),
                        method='spearman'))
        else:
            layered[int(horizon)] = pd.Series(dtype=float)

    ic_frame = pd.DataFrame.from_dict(rows, orient='index')
    ic_frame.index.name = 'horizon'
    ic_frame = ic_frame[['ic', 'ic_std', 'icir', 'positive_ratio', 'n', 't_stat']]

    turnover = quantile_turnover(factor_series, n_groups)

    # ---- 判定（以第一个 horizon 为主；horizon=1 最贴近实盘 ✓）----
    primary = int(horizons[0])
    primary_stats = rows[primary]
    reasons: list[str] = []
    ic_value = primary_stats.get('ic', float('nan'))
    icir_value = primary_stats.get('icir', float('nan'))
    monotonic = float(monotonicity.get(primary, float('nan')))
    passed = True
    if not np.isfinite(ic_value) or abs(ic_value) < min_abs_ic:
        passed = False
        reasons.append(f'|IC|={ic_value:.4f} < {min_abs_ic}')
    if not np.isfinite(icir_value) or abs(icir_value) < min_icir:
        passed = False
        reasons.append(f'|ICIR|={icir_value:.4f} < {min_icir}')
    direction = float(np.sign(ic_value)) if np.isfinite(ic_value) else 1.0
    if not np.isfinite(monotonic) or monotonic * direction < min_monotonic:
        passed = False
        reasons.append(f'分层单调性={monotonic:.3f} < {min_monotonic}（方向应'
                       f'{"正" if direction > 0 else "负"}相关）')
    verdict = {
        'passed': bool(passed),
        'reasons': reasons,
        'primary_horizon': primary,
        'primary_ic': float(ic_value),
        'primary_icir': float(icir_value),
        'monotonicity': float(monotonic),
        'thresholds': {'min_abs_ic': min_abs_ic, 'min_icir': min_icir,
                       'min_monotonic': min_monotonic},
    }
    return FactorReport(
        name=name,
        ic=ic_frame,
        layered=layered,
        monotonicity=pd.Series(monotonicity, name='monotonicity').sort_index(),
        turnover=turnover,
        verdict=verdict,
        meta={'n_obs': int(factor_series.notna().sum()),
              'ic_window': int(ic_window), 'method': method,
              'horizons': [int(item) for item in horizons]},
    )


def factor_correlation(factors, threshold: float = 0.8,
                       method: str = 'spearman') -> tuple[pd.DataFrame, list[dict]]:
    """因子相关性 + 高相关因子对（用于台账里「只留一个」✓）

    Args:
        factors: DataFrame（每列一个因子）
        threshold: ``|相关系数| >= threshold`` 视为高相关
        method: ``'spearman'``（默认）/ ``'pearson'``

    Returns:
        ``(corr_matrix, pairs)``，``pairs`` 每项：
        ``{'left':..., 'right':..., 'corr':...}``
    """
    frame = factors if isinstance(factors, pd.DataFrame) else pd.DataFrame(factors)
    frame = frame.replace([np.inf, -np.inf], np.nan)
    corr = frame.corr(method=method)
    pairs = []
    columns = list(corr.columns)
    for i, left in enumerate(columns):
        for right in columns[i + 1:]:
            value = corr.at[left, right]
            if np.isfinite(value) and abs(value) >= float(threshold):
                pairs.append({'left': left, 'right': right, 'corr': float(value)})
    pairs.sort(key=lambda item: -abs(item['corr']))
    return corr, pairs
