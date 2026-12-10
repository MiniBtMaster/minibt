"""Walk-forward（滚动样本外）验证（minibt.lab.walkforward）

为什么必须做：一次性「拿全历史调参 → 看全历史收益」= 自己骗自己。
标准做法是**滚动切窗**：

```text
训练窗（调参）  测试窗（不调参，只跑）
[0 ---- 500)   [500 - 600)
[100 -- 600)   [600 - 700)     ← step = 100
...
```

所有测试窗的收益拼起来 = **样本外曲线**，它才是可交易的期望。

用法（不依赖 Bt，任何"给训练段 / 测试段 → 返回测试段收益"的函数都行）::

    from minibt.lab import walk_forward

    result = walk_forward(
        df,
        run=lambda train, test, win: my_backtest(train, test),
        train=500, test=100, step=100,
    )
    result.summary()            # 样本外夏普 / 回撤 / 窗口数
    result.param_stability()    # 每窗最优参数的波动（越稳越好 ✓）

和参数优化一起用（每个训练窗内选参，再在下一窗跑 ✓）::

    result = walk_forward_optimize(
        df, optimize=my_optimize, backtest=my_backtest,
        train=500, test=100, step=100)
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .metrics import max_drawdown, sharpe_ratio

__all__ = ['Window', 'make_windows', 'WalkForwardResult', 'walk_forward',
           'walk_forward_optimize']


@dataclass(frozen=True)
class Window:
    """一个滚动窗口（用**位置下标**，不依赖具体时间类型 ✓）"""

    index: int
    train_start: int
    train_end: int
    test_start: int
    test_end: int

    @property
    def train_size(self) -> int:
        return self.train_end - self.train_start

    @property
    def test_size(self) -> int:
        return self.test_end - self.test_start

    def split(self, data):
        """按位置切出 ``(train_part, test_part)``（DataFrame / Series 都行 ✓）"""
        return (data.iloc[self.train_start:self.train_end],
                data.iloc[self.test_start:self.test_end])

    def to_dict(self, index=None) -> dict:
        """窗口 → dict（给了 ``index`` 就顺带写四个时间戳 ✓）"""
        record = {
            'window': self.index,
            'train_start': self.train_start,
            'train_end': self.train_end,
            'test_start': self.test_start,
            'test_end': self.test_end,
            'train_size': self.train_size,
            'test_size': self.test_size,
        }
        if index is not None:
            record.update({
                'train_start_time': str(index[self.train_start]),
                'train_end_time': str(index[self.train_end - 1]),
                'test_start_time': str(index[self.test_start]),
                'test_end_time': str(index[self.test_end - 1]),
            })
        return record


def make_windows(n_samples: int, train: int, test: int, step: int | None = None,
                 mode: str = 'rolling') -> list[Window]:
    """生成滚动窗口列表 ✓

    Args:
        n_samples: 总样本数（bar 数）
        train: 训练窗长度
        test: 测试窗长度
        step: 每次向前滚多少（默认 = ``test``，即测试窗互不重叠 ✓）
        mode: ``'rolling'``（训练窗跟着滑）/ ``'anchored'``
            （训练窗从 0 开始，只增不减 ✓）

    Returns:
        ``list[Window]``（可能为空 = 数据不够一个窗口）
    """
    n_samples, train, test = int(n_samples), int(train), int(test)
    if train < 1 or test < 1:
        raise ValueError('train / test 必须是正整数')
    if step is None:
        step = test
    step = int(step)
    if step < 1:
        raise ValueError('step 必须 >= 1')
    if mode not in ('rolling', 'anchored'):
        raise ValueError("mode 只能是 'rolling' 或 'anchored'")

    windows: list[Window] = []
    k = 0
    while True:
        if mode == 'rolling':
            train_start = k * step
            train_end = train_start + train
        else:
            train_start = 0
            train_end = train + k * step
        test_start = train_end
        test_end = test_start + test
        if test_end > n_samples:
            break
        windows.append(Window(k, train_start, train_end, test_start, test_end))
        k += 1
    return windows


def _to_returns(values, length: int, index, label: str) -> pd.Series:
    """把回调返回值统一成「长度 = 测试窗」的收益序列 ✓"""
    if isinstance(values, pd.Series):
        series = values.astype(float)
        if len(series) != length:
            raise ValueError(f'{label} 返回长度 {len(series)} != 测试窗 {length}')
        if series.index.equals(pd.RangeIndex(len(series))):
            series = pd.Series(series.to_numpy(), index=index)
        return series
    array = np.asarray(values, dtype=float).reshape(-1)
    if array.size != length:
        raise ValueError(f'{label} 返回长度 {array.size} != 测试窗 {length}')
    return pd.Series(array, index=index)


@dataclass
class WalkForwardResult:
    """样本外结果（窗口表 + 拼接收益 + 参数稳定性 ✓）"""

    windows: list[dict]
    oos_returns: pd.Series
    periods: int = 252

    # ------------------------------------------------------------------
    def windows_frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.windows)

    def summary(self) -> dict:
        returns = self.oos_returns.dropna()
        if returns.empty:
            return {'n_windows': len(self.windows), 'n_obs': 0,
                    'sharpe': float('nan'), 'total_return': float('nan'),
                    'max_drawdown': float('nan')}
        per_window = [item.get('sharpe', float('nan')) for item in self.windows
                      if np.isfinite(item.get('sharpe', float('nan')))]
        compounded = float(np.prod(1.0 + returns.to_numpy()) - 1.0)
        return {
            'n_windows': len(self.windows),
            'n_obs': int(returns.size),
            'total_return': compounded,
            'sharpe': sharpe_ratio(returns, periods=self.periods),
            'max_drawdown': max_drawdown(returns),
            'positive_window_ratio': (
                float(np.mean(np.asarray(per_window) > 0)) if per_window else float('nan')
            ),
            'mean_window_sharpe': (float(np.mean(per_window)) if per_window
                                   else float('nan')),
        }

    def param_stability(self) -> pd.DataFrame:
        """每窗选出的参数 → 均值 / 标准差 / 变异系数（越小越稳 ✓）"""
        rows = []
        for item in self.windows:
            params = item.get('params') or {}
            if params:
                rows.append(dict(params))
        if not rows:
            return pd.DataFrame()
        frame = pd.DataFrame(rows)
        numeric = frame.select_dtypes(include=[np.number])
        if numeric.empty:
            return pd.DataFrame()
        out = pd.DataFrame({
            'mean': numeric.mean(),
            'std': numeric.std(ddof=1),
            'min': numeric.min(),
            'max': numeric.max(),
        })
        out['cv'] = out['std'] / out['mean'].replace(0.0, np.nan)
        return out

    def to_frame(self) -> pd.DataFrame:
        return self.windows_frame()

    def save(self, directory, stem: str = 'walkforward') -> list[str]:
        root = Path(directory)
        root.mkdir(parents=True, exist_ok=True)
        paths = []
        oos_path = root / f'{stem}_oos.csv'
        self.oos_returns.rename('returns').to_csv(oos_path, encoding='utf-8-sig')
        paths.append(str(oos_path))
        windows_path = root / f'{stem}_windows.csv'
        self.windows_frame().to_csv(windows_path, index=False, encoding='utf-8-sig')
        paths.append(str(windows_path))
        payload = {'summary': self.summary(), 'windows': self.windows}
        stability = self.param_stability()
        payload['param_stability'] = (
            stability.reset_index().rename(columns={'index': 'param'})
            .to_dict(orient='records') if not stability.empty else [])
        json_path = root / f'{stem}.json'
        json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2,
                                        default=str), encoding='utf-8')
        paths.append(str(json_path))
        return paths


def walk_forward(data, run, train: int, test: int, step: int | None = None,
                 mode: str = 'rolling', periods: int = 252) -> WalkForwardResult:
    """执行 walk-forward ✓

    Args:
        data: DataFrame / Series（按位置切窗，索引原样保留）
        run: ``run(train_part, test_part, window) -> 收益``
            返回值可以是 Series / ndarray（长度 = 测试窗），也可以是
            ``{'returns': ..., 'params': {...}, 'metrics': {...}}``
        train / test / step / mode: 见 :func:`make_windows`
        periods: 年化期数（写进窗口指标 ✓）

    Returns:
        :class:`WalkForwardResult`
    """
    if not hasattr(data, 'iloc'):
        raise TypeError('data 必须是 DataFrame 或 Series（需要 .iloc ✓）')
    index = data.index
    windows = make_windows(len(data), train=train, test=test, step=step, mode=mode)
    records: list[dict] = []
    pieces: list[pd.Series] = []

    for window in windows:
        train_part, test_part = window.split(data)
        output = run(train_part, test_part, window)
        if isinstance(output, dict):
            returns = _to_returns(output.get('returns', []), window.test_size,
                                  test_part.index, 'run()["returns"]')
            params = dict(output.get('params') or {})
            metrics = dict(output.get('metrics') or {})
        else:
            returns = _to_returns(output, window.test_size, test_part.index,
                                  'run()')
            params, metrics = {}, {}

        record = window.to_dict(index)
        record.update({
            'params': params,
            'sharpe': sharpe_ratio(returns, periods=periods),
            'total_return': float(np.prod(1.0 + returns.fillna(0.0).to_numpy()) - 1.0),
            'metrics': metrics,
        })
        records.append(record)
        pieces.append(returns)

    oos = (pd.concat(pieces).sort_index() if pieces
           else pd.Series(dtype=float))
    if not oos.empty:
        oos = oos[~oos.index.duplicated(keep='first')].sort_index()
        oos.name = 'returns'
    return WalkForwardResult(windows=records, oos_returns=oos, periods=periods)


def walk_forward_optimize(data, optimize, backtest, train: int, test: int,
                          step: int | None = None, mode: str = 'rolling',
                          periods: int = 252) -> WalkForwardResult:
    """walk-forward + 每个训练窗内选参（标准 WF-Opt ✓）

    Args:
        optimize: ``optimize(train_part) -> dict``（参数字典）
        backtest: ``backtest(train_part, test_part, params) -> 收益``
            （也可以返回 dict，同 :func:`walk_forward` ✓）
        其余参数同 :func:`walk_forward`

    Returns:
        :class:`WalkForwardResult`（每个窗口的 ``params`` 就是该窗最优参数 ✓）
    """

    def _run(train_part, test_part, window):
        params = optimize(train_part)
        output = backtest(train_part, test_part, params)
        if isinstance(output, dict):
            merged = dict(output)
            merged.setdefault('params', params)
            return merged
        return {'returns': output, 'params': params}

    return walk_forward(data, _run, train=train, test=test, step=step,
                        mode=mode, periods=periods)
