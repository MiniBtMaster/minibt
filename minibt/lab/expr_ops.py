"""表达式原生算子（``minibt.lab.expr_ops``）

所有算子都作用在**宽表**（``dates × instruments``）上：

* 时序算子（Ref / Mean / Std / …）沿时间轴（``axis=0``）；
* 截面算子（CSRank / CSZScore / …）沿标的轴（``axis=1``）。

语义尽量对齐 qlib（``qlib/data/ops.py``）：

```text
Ref(x, -1)           = x.shift(1)        （负数 = 未来，只允许出现在 label）
Mean(x, 20)          = rolling(20).mean()
Std(x, 20)           = rolling(20).std(ddof=1)
Slope / Rsquare / Resi = 滚动 OLS（x = 1..N，和 qlib 一致）
Rank(x, 20)          = rolling(20).rank(pct=True)
```

速度：全部向量化（``Slope`` / ``Rsquare`` / ``Resi`` 用闭式解，不做逐窗回归）。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

__all__ = ['register_builtins', 'BUILTINS']

BUILTINS: dict[str, dict] = {}


def _register(name: str, fn, aliases=(), needs_panel: bool = False) -> None:
    BUILTINS[name] = {'fn': fn, 'needs_panel': needs_panel}
    for alias in aliases:
        BUILTINS[alias] = {'fn': fn, 'needs_panel': needs_panel}


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def _df(value) -> pd.DataFrame:
    if isinstance(value, pd.DataFrame):
        return value
    if isinstance(value, pd.Series):
        return value.to_frame()
    raise TypeError(f'这里需要宽表（DataFrame），收到 {type(value).__name__}')


def _rolling(frame: pd.DataFrame, window: int, method: str,
             min_periods: int | None = None, **kwargs) -> pd.DataFrame:
    window = int(window)
    if window < 1:
        raise ValueError(f'滚动窗口必须 >= 1：{window}')
    periods = window if min_periods is None else int(min_periods)
    rolling = frame.rolling(window, min_periods=max(1, periods))
    return getattr(rolling, method)(**kwargs)


def _time_axis(frame: pd.DataFrame) -> pd.Series:
    """全局时间下标 0..T-1（广播到所有列 ✓）"""
    return pd.Series(np.arange(len(frame), dtype=float), index=frame.index)


def _rolling_ols(frame: pd.DataFrame, window: int):
    """滚动 OLS（x = 1..N，与 qlib 一致）→ slope / intercept / rsquare / resi ✓"""
    window = int(window)
    if window < 2:
        raise ValueError('Slope / Rsquare / Resi 的窗口必须 >= 2')
    n = float(window)
    sx = n * (n + 1) / 2.0
    sxx = n * (n + 1) * (2 * n + 1) / 6.0
    t_index = _time_axis(frame)

    sy = frame.rolling(window, min_periods=window).sum()
    syy = (frame ** 2).rolling(window, min_periods=window).sum()
    sxy_global = (frame.mul(t_index, axis=0)
                  .rolling(window, min_periods=window).sum())
    # 窗口内 x = i - (t - n + 1) + 1 = i - (t - n)
    t_last = t_index.reindex(sy.index)              # 窗口最后一根的时间下标
    sxy = sxy_global.sub(sy.mul(t_last - n, axis=0))

    denominator = n * sxx - sx * sx
    slope = (n * sxy - sx * sy) / denominator
    intercept = (sy - slope * sx) / n
    y_hat = intercept + slope * n                    # 窗口最后一根的拟合值
    resi = frame - y_hat
    numerator = (n * sxy - sx * sy) ** 2
    denominator_r2 = (n * sxx - sx * sx) * (n * syy - sy * sy)
    rsquare = (numerator / denominator_r2.replace(0.0, np.nan)).clip(0.0, 1.0)
    return slope, intercept, rsquare, resi


# ---------------------------------------------------------------------------
# 时序算子
# ---------------------------------------------------------------------------
def ref(values, periods: int = 1):
    """``Ref(x, n)``：n > 0 取过去，n < 0 取未来（与 qlib ``series.shift(N)`` 一致 ✓）"""
    return _df(values).shift(int(periods))


def mean(values, window: int = 5):
    return _rolling(_df(values), window, 'mean')


def std(values, window: int = 5):
    return _rolling(_df(values), window, 'std', ddof=1)


def var(values, window: int = 5):
    return _rolling(_df(values), window, 'var', ddof=1)


def total(values, window: int = 5):
    return _rolling(_df(values), window, 'sum')


def maximum(values, window: int = 5):
    return _rolling(_df(values), window, 'max')


def minimum(values, window: int = 5):
    return _rolling(_df(values), window, 'min')


def median(values, window: int = 5):
    return _rolling(_df(values), window, 'median')


def quantile(values, window: int = 5, q: float = 0.5):
    return _rolling(_df(values), window, 'quantile', q=float(q))


def rank(values, window: int = 5):
    """滚动分位（当前值在窗口内的百分位，0~1 ✓）"""
    frame = _df(values)
    window = int(window)
    if window < 1:
        raise ValueError('Rank 窗口必须 >= 1')
    # pandas>=1.4 自带 rolling.rank(pct=True)，和 qlib 的行为一致
    return frame.rolling(window, min_periods=1).rank(pct=True)


def slope(values, window: int = 5):
    return _rolling_ols(_df(values), window)[0]


def rsquare(values, window: int = 5):
    return _rolling_ols(_df(values), window)[2]


def resi(values, window: int = 5):
    return _rolling_ols(_df(values), window)[3]


def corr(left, right, window: int = 5):
    left, right = _df(left), _df(right)
    window = int(window)
    return left.rolling(window, min_periods=window).corr(right)


def shift(values, periods: int = 1):
    return _df(values).shift(int(periods))


# ---------------------------------------------------------------------------
# 截面算子
# ---------------------------------------------------------------------------
def cs_rank(values):
    """截面排名（0~1，按当天）✓"""
    return _df(values).rank(axis=1, pct=True)


def cs_zscore(values):
    frame = _df(values)
    mean_ = frame.mean(axis=1)
    std_ = frame.std(axis=1, ddof=0)
    return frame.sub(mean_, axis=0).div(std_.replace(0.0, np.nan), axis=0)


def cs_demean(values):
    frame = _df(values)
    return frame.sub(frame.mean(axis=1), axis=0)


def cs_quantile(values, q: float = 0.5):
    """截面分位（每行一个数，广播回整行）✓"""
    frame = _df(values)
    value = frame.quantile(float(q), axis=1)
    return pd.DataFrame(np.repeat(value.to_numpy()[:, None], frame.shape[1],
                                  axis=1), index=frame.index,
                        columns=frame.columns)


# ---------------------------------------------------------------------------
# 逻辑 / 数学
# ---------------------------------------------------------------------------
def greater(left, right):
    return (_df(left) > right).astype(float)


def less(left, right):
    return (_df(left) < right).astype(float)


def where(condition, left, right):
    """``If(cond, a, b)``（三目）✓"""
    cond = _df(condition).astype(bool)
    left_frame = _df(left)
    right_frame = _df(right) if isinstance(right, (pd.DataFrame, pd.Series)) \
        else right
    return left_frame.where(cond, right_frame)


def abs_(values):
    return _df(values).abs()


def log(values):
    frame = _df(values)
    return np.log(frame.where(frame > 0))


def sign(values):
    return np.sign(_df(values))


def power(values, exponent: float = 2.0):
    return _df(values) ** float(exponent)


def add(left, right):
    return left + right


def sub(left, right):
    return left - right


def mul(left, right):
    return left * right


def div(left, right):
    return left / right


# ---------------------------------------------------------------------------
# 注册
# ---------------------------------------------------------------------------
def register_builtins() -> dict[str, dict]:
    """把原生算子注册进 ``BUILTINS``（重复调用幂等 ✓）"""
    if BUILTINS:
        return BUILTINS
    _register('Ref', ref)
    _register('Mean', mean)
    _register('Std', std)
    _register('Var', var)
    _register('Sum', total)
    _register('Max', maximum)
    _register('Min', minimum)
    _register('Med', median)
    _register('Quantile', quantile)
    _register('Rank', rank)
    _register('Slope', slope)
    _register('Rsquare', rsquare)
    _register('Resi', resi)
    _register('Corr', corr)
    _register('Delta', shift)
    _register('CSRank', cs_rank)
    _register('CSZScore', cs_zscore)
    _register('CSDemean', cs_demean)
    _register('CSQuantile', cs_quantile)
    _register('Greater', greater)
    _register('Less', less)
    _register('If', where)
    _register('Abs', abs_)
    _register('Log', log)
    _register('Sign', sign)
    _register('Power', power)
    _register('Add', add)
    _register('Sub', sub)
    _register('Mul', mul)
    _register('Div', div)
    return BUILTINS
