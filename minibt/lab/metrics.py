"""显著性 / 过拟合检验（minibt.lab.metrics）

为什么需要这一层：回测夏普是"挑出来的"，试的参数越多越虚高。
这里放 López de Prado 那一套**统计校正**工具，供流水线做硬门槛：

- ``probabilistic_sharpe_ratio``  PSR：这个夏普本身有多显著
- ``deflated_sharpe_ratio``      DSR：考虑"试了 N 组参数"之后的显著性
- ``pbo_cscv``                   PBO：样本内最优在样本外掉队的概率
- ``bootstrap_ci``               分块 bootstrap 置信区间

约定（很重要，写错方向就全错）：

* ``sharpe_ratio(..., annualize=False)`` 得到的是**单期**夏普；
  PSR / DSR 的公式都吃单期值，年化只用于展示。
* ``trial_sharpes`` 也必须是**单期**夏普（同一批参数扫描的结果）。
* 收益率是**简单收益率**（``pct_change``），不是对数收益。

只用 numpy / pandas / 标准库，不引入 scipy（``statistics.NormalDist`` 够了 ✓）。
"""
from __future__ import annotations

import math
from itertools import combinations
from statistics import NormalDist

import numpy as np
import pandas as pd

__all__ = [
    'normal_cdf', 'normal_ppf',
    'equity_to_returns', 'cumulative_returns', 'max_drawdown',
    'sharpe_ratio', 'probabilistic_sharpe_ratio',
    'expected_max_sharpe', 'deflated_sharpe_ratio',
    'pbo_cscv', 'bootstrap_ci',
]

_NORMAL = NormalDist()
#: 欧拉-马歇罗尼常数（期望最大夏普公式里用 ✓）
_EULER = 0.5772156649015329


# ---------------------------------------------------------------------------
# 基础分布 / 序列工具
# ---------------------------------------------------------------------------
def normal_cdf(value: float) -> float:
    """标准正态 CDF（Φ）"""
    return float(_NORMAL.cdf(float(value)))


def normal_ppf(probability: float) -> float:
    """标准正态分位数（Φ⁻¹）；``0 < p < 1``，越界返回 ``nan``"""
    probability = float(probability)
    if not 0.0 < probability < 1.0:
        return float('nan')
    return float(_NORMAL.inv_cdf(probability))


def _clean(values) -> np.ndarray:
    """转成一维 float 数组：丢掉 NaN / inf（先转 Series 保证顺序 ✓）"""
    array = np.asarray(pd.Series(values) if not isinstance(values, pd.Series) else values,
                       dtype=float).reshape(-1)
    return array[np.isfinite(array)]


def _clean_series(values) -> pd.Series:
    series = values if isinstance(values, pd.Series) else pd.Series(values, dtype=float)
    series = series.astype(float)
    return series.replace([np.inf, -np.inf], np.nan).dropna()


def equity_to_returns(equity) -> pd.Series:
    """净值（权益）序列 → 简单收益率序列（去掉第一个 NaN ✓）"""
    return _clean_series(equity).pct_change().dropna()


def cumulative_returns(returns) -> pd.Series:
    """简单收益率序列 → 累计净值（起始 1.0 写成 0% 收益的曲线 ✓）"""
    return (1.0 + _clean_series(returns)).cumprod() - 1.0


def max_drawdown(values, is_equity: bool = False) -> float:
    """最大回撤（负数，例如 ``-0.18``）；默认入参是收益率 ✓

    注意：收益率序列会先拼上起始净值 1.0 再算回撤 —— 否则「第一根收益为负」
    时基准（cummax）本身是负数，``曲线 / 基准 - 1`` 会出现 ``-inf`` ✗。
    """
    series = _clean_series(values)
    if series.empty:
        return float('nan')
    if is_equity:
        curve = series
    else:
        curve = pd.concat([pd.Series([1.0]), (1.0 + series).cumprod()],
                          ignore_index=True)
    peak = curve.cummax()
    drawdown = curve / peak.replace(0.0, np.nan) - 1.0
    return float(drawdown.min())


def sharpe_ratio(returns, periods: int = 252, rf: float = 0.0,
                 annualize: bool = True) -> float:
    """夏普比率（默认年化；做 DSR / PSR 时传 ``annualize=False`` ✓）

    Args:
        returns: 单期简单收益率
        periods: 每年期数（日线 252 / 60 分钟约 252*4 / 1 分钟约 252*240）
        rf: 年化无风险利率（内部按 ``rf/periods`` 折算到单期）
        annualize: True → 乘 ``sqrt(periods)``
    """
    array = _clean(returns)
    if array.size < 2:
        return float('nan')
    excess = array - rf / float(periods)
    std = float(np.std(excess, ddof=1))
    if not np.isfinite(std) or std == 0.0:
        return float('nan')
    ratio = float(np.mean(excess)) / std
    return ratio * math.sqrt(periods) if annualize else ratio


# ---------------------------------------------------------------------------
# PSR / DSR
# ---------------------------------------------------------------------------
def probabilistic_sharpe_ratio(sharpe: float, n_obs: int, skew: float = 0.0,
                               kurtosis: float = 3.0,
                               benchmark: float = 0.0) -> float:
    """PSR：``P(真实夏普 > benchmark)``（Bailey & López de Prado, 2012 ✓）

    Args:
        sharpe: **单期**夏普（年化值要除以 ``sqrt(periods)`` 再用）
        n_obs: 观测数（收益率的根数）
        skew: 收益率偏度
        kurtosis: 收益率**峰度**（正态 = 3；pandas 的 ``kurt()`` 是超额峰度，要 +3）
        benchmark: 对比基准的**单期**夏普（0 = 有没有正夏普）

    Returns:
        0~1 的概率；``>= 0.95`` 一般视为显著
    """
    sharpe = float(sharpe)
    n_obs = int(n_obs)
    if not np.isfinite(sharpe) or n_obs < 2:
        return float('nan')
    denominator = 1.0 - float(skew) * sharpe + (float(kurtosis) - 1.0) / 4.0 * sharpe ** 2
    if denominator <= 0.0 or not np.isfinite(denominator):
        return float('nan')
    z = (sharpe - float(benchmark)) * math.sqrt(n_obs - 1) / math.sqrt(denominator)
    return normal_cdf(z)


def expected_max_sharpe(n_trials: int, var_sr: float) -> float:
    """N 次独立尝试下「最大夏普」的期望（纯运气能到多高 ✓）

    公式（Bailey & López de Prado）::

        E[max SR] ≈ sqrt(var_sr) * ((1-γ)·Φ⁻¹(1-1/N) + γ·Φ⁻¹(1-1/(N·e)))

    Args:
        n_trials: 尝试次数 N（试了多少组参数 / 多少个策略）
        var_sr: 各次尝试**单期**夏普的方差

    Returns:
        期望最大单期夏普（N=1 → 0，即没有"挑选"就没有虚高 ✓）
    """
    n_trials = int(n_trials)
    if n_trials <= 1:
        return 0.0
    var_sr = float(var_sr)
    if not np.isfinite(var_sr) or var_sr <= 0.0:
        return 0.0
    z1 = normal_ppf(1.0 - 1.0 / n_trials)
    z2 = normal_ppf(1.0 - 1.0 / (n_trials * math.e))
    return math.sqrt(var_sr) * ((1.0 - _EULER) * z1 + _EULER * z2)


def deflated_sharpe_ratio(returns, trial_sharpes=None, var_sr: float | None = None,
                          n_trials: int | None = None,
                          periods: int = 252) -> dict:
    """DSR：扣除"多重尝试"之后的夏普显著性 ✓

    Args:
        returns: 被检验策略的收益率（单期简单收益率）
        trial_sharpes: 参数扫描 / 多策略得到的**单期**夏普序列
            （给了就自动取 ``n_trials=len``、``var_sr=样本方差``）
        var_sr: 直接给单期夏普方差（不想传 ``trial_sharpes`` 时用）
        n_trials: 尝试次数（默认 1 = 不校正）
        periods: 年化期数（只影响输出里的年化字段）

    Returns:
        dict：
            - ``sharpe_annual`` / ``sharpe_period``：年化 / 单期夏普
            - ``n_trials`` / ``var_sr``：校正参数
            - ``sr_benchmark_annual``：运气基准（年化）
            - ``dsr``：``P(真实夏普 > 运气基准)``，``>= 0.95`` 判显著
            - ``significant``：``dsr >= 0.95``
    """
    series = _clean_series(returns)
    sharpe_period = sharpe_ratio(series, periods=periods, annualize=False)
    n_obs = int(series.size)
    result = {
        'sharpe_annual': float('nan'),
        'sharpe_period': sharpe_period,
        'n_obs': n_obs,
        'n_trials': int(n_trials or 1),
        'var_sr': float('nan'),
        'sr_benchmark_annual': float('nan'),
        'sr_benchmark_period': float('nan'),
        'psr': float('nan'),
        'dsr': float('nan'),
        'significant': False,
    }
    if not np.isfinite(sharpe_period) or n_obs < 10:
        return result

    if trial_sharpes is not None:
        trials = _clean(trial_sharpes)
        if n_trials is None:
            n_trials = trials.size
        if var_sr is None and trials.size > 1:
            var_sr = float(np.var(trials, ddof=1))
    n_trials = int(n_trials or 1)
    if var_sr is None:
        # 没有跨尝试方差时，退化成"没有挑选校正"（DSR == PSR(0)）
        var_sr = 0.0

    skew = float(series.skew())
    kurtosis = float(series.kurt()) + 3.0      # pandas 是超额峰度 → 还原成峰度
    benchmark_period = expected_max_sharpe(n_trials, var_sr)
    dsr = probabilistic_sharpe_ratio(
        sharpe_period, n_obs, skew=skew, kurtosis=kurtosis,
        benchmark=benchmark_period)
    psr = probabilistic_sharpe_ratio(
        sharpe_period, n_obs, skew=skew, kurtosis=kurtosis, benchmark=0.0)

    result.update({
        'sharpe_annual': sharpe_period * math.sqrt(periods),
        'n_trials': n_trials,
        'var_sr': float(var_sr),
        'sr_benchmark_period': float(benchmark_period),
        'sr_benchmark_annual': float(benchmark_period) * math.sqrt(periods),
        'psr': float(psr),
        'dsr': float(dsr),
        'significant': bool(np.isfinite(dsr) and dsr >= 0.95),
    })
    return result


# ---------------------------------------------------------------------------
# PBO（CSCV）
# ---------------------------------------------------------------------------
def _column_sharpe(matrix: np.ndarray) -> np.ndarray:
    """按列算夏普（不做年化；分母为 0 / 无数据 → nan ✓）"""
    mean = np.nanmean(matrix, axis=0)
    std = np.nanstd(matrix, axis=0, ddof=1)
    with np.errstate(divide='ignore', invalid='ignore'):
        ratio = mean / std
    ratio[~np.isfinite(ratio)] = np.nan
    return ratio


def pbo_cscv(performance, n_splits: int = 10) -> dict:
    """PBO（Probability of Backtest Overfitting），CSCV 实现 ✓

    做法（Bailey, Borwein, López de Prado & Zhu, 2017）：

    1. 把 T 行收益切成 S 块（S 取偶数，默认 10）；
    2. 枚举所有 ``C(S, S/2)`` 种「一半做样本内 / 一半做样本外」；
    3. 每次在样本内选夏普最高的那组参数，看它在样本外的排名 ω；
    4. ``logit(ω) <= 0``（即样本外掉到后 50%）算一次过拟合；
    5. ``PBO = 过拟合次数 / 组合数``。

    Args:
        performance: ``(T, N)`` 的收益率矩阵（每列一组参数），
            DataFrame 时用列名做参数标识
        n_splits: 切块数 S（偶数，``>= 4``）

    Returns:
        dict：``pbo``（越小越好，``<= 0.1`` 视为低风险）、``n_splits``、
        ``n_combos``、``n_trials``、``median_oos_rank``、``logits``
    """
    if isinstance(performance, pd.DataFrame):
        values = performance.to_numpy(dtype=float)
    else:
        values = np.asarray(performance, dtype=float)
    if values.ndim != 2:
        raise ValueError('performance 必须是二维 (T, N)：每列一组参数')
    values = values[np.isfinite(values).all(axis=1)]  # 丢掉含 NaN 的行
    n_obs, n_trials = values.shape
    if n_trials < 2:
        raise ValueError('PBO 至少需要 2 组参数（N >= 2）')
    splits = int(min(max(4, n_splits), n_obs))
    if splits % 2:
        splits -= 1
    if splits < 4:
        raise ValueError('观测数太少，PBO 至少需要 4 个块（T >= 4）')

    blocks = np.array_split(np.arange(n_obs), splits)
    combos = list(combinations(range(splits), splits // 2))
    logits: list[float] = []
    ranks: list[float] = []
    for combo in combos:
        inside = set(combo)
        is_index = np.concatenate([blocks[i] for i in combo])
        oos_index = np.concatenate([blocks[i] for i in range(splits)
                                    if i not in inside])
        is_sharpe = _column_sharpe(values[is_index])
        oos_sharpe = _column_sharpe(values[oos_index])
        if not np.isfinite(is_sharpe).any() or not np.isfinite(oos_sharpe).any():
            continue
        best = int(np.nanargmax(is_sharpe))
        percentile = pd.Series(oos_sharpe).rank(pct=True, method='average').to_numpy()
        omega = float(percentile[best])
        omega = min(max(omega, 1e-6), 1.0 - 1e-6)
        logits.append(math.log(omega / (1.0 - omega)))
        ranks.append(omega)
    if not logits:
        raise ValueError('所有切分的样本内 / 样本外都没有有效夏普，检查数据长度')

    logit_array = np.asarray(logits)
    return {
        'pbo': float(np.mean(logit_array <= 0.0)),
        'n_splits': splits,
        'n_combos': len(logits),
        'n_trials': n_trials,
        'n_obs': n_obs,
        'median_oos_rank': float(np.median(ranks)),
        'logits': [round(float(value), 6) for value in logits],
    }


# ---------------------------------------------------------------------------
# bootstrap
# ---------------------------------------------------------------------------
def bootstrap_ci(values, stat=None, n_boot: int = 1000, alpha: float = 0.05,
                 seed: int = 0, block_size: int | None = None,
                 periods: int = 252) -> dict:
    """Bootstrap 置信区间（默认统计量 = 年化夏普 ✓）

    Args:
        values: 收益率序列
        stat: 可调用 ``stat(1d array) -> float``；默认年化夏普
        n_boot: 重采样次数
        alpha: 显著性水平（0.05 → 95% 区间）
        seed: 随机种子（固定 → 可复现 ✓）
        block_size: 块长；``None`` 用 iid 抽样。收益率有自相关时应给块长
            （比如 10~20 根），否则区间会偏窄 ✓
        periods: 年化期数

    Returns:
        dict：``estimate`` / ``low`` / ``high`` / ``n_boot`` / ``alpha``
    """
    array = _clean(values)
    if array.size < 2:
        return {'estimate': float('nan'), 'low': float('nan'),
                'high': float('nan'), 'n_boot': 0, 'alpha': float(alpha)}
    stat_fn = stat or (lambda sample: sharpe_ratio(sample, periods=periods))
    rng = np.random.default_rng(seed)
    n = array.size
    samples = np.empty(int(n_boot), dtype=float)
    for i in range(int(n_boot)):
        if block_size and 1 < int(block_size) <= n:
            size = int(block_size)
            n_blocks = int(math.ceil(n / size))
            starts = rng.integers(0, n, size=n_blocks)
            index = np.concatenate([(np.arange(start, start + size) % n)
                                    for start in starts])[:n]
            sample = array[index]
        else:
            sample = array[rng.integers(0, n, size=n)]
        samples[i] = stat_fn(sample)
    samples = samples[np.isfinite(samples)]
    if samples.size == 0:
        return {'estimate': float(stat_fn(array)), 'low': float('nan'),
                'high': float('nan'), 'n_boot': 0, 'alpha': float(alpha)}
    low, high = np.percentile(samples, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return {
        'estimate': float(stat_fn(array)),
        'low': float(low),
        'high': float(high),
        'n_boot': int(samples.size),
        'alpha': float(alpha),
    }
