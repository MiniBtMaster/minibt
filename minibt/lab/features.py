"""特征集 / 标签 / 处理器（``minibt.lab.features``）

把「表达式 → 多列特征 → 训练用长表」这一步封装好：处理器只按 **fit 区间**
统计，避免未来函数（qlib ``DataHandlerLP`` 的轻量版）。

```python
from minibt.lab import Panel, FeatureSet, ZScoreNorm, CSRankNorm

panel = Panel.from_local({'pp2701': 'DCE_pp2701_60', 'l2701': 'DCE_l2701_60'})

fs = FeatureSet(
    features={
        'mom20': 'Ref($close, -20) / $close - 1',
        'rsi14': 'RSI($close, 14)',
        'volratio': '$volume / Mean($volume, 20)',
        'rank_mom': 'CSRank(Ref($close, -5) / $close - 1)',
    },
    label='Ref($close, -2) / Ref($close, -1) - 1',
    processors=[ZScoreNorm(), CSRankNorm()],
)
data = fs.fit_transform(panel, fit_range=('2026-01-01', '2026-06-30'),
                        segments={'train': ('2026-01-01', '2026-06-30'),
                                  'test': ('2026-07-01', '2026-12-31')})
X_train, y_train = data.split('train')
```

约定：

* 特征表达式里**不允许** ``Ref(x, 负数)``（未来数据），label 里允许；
* 处理器按「特征 × 标的」统计（ZScore 类）或按「当天截面」（CS 类）；
* 长表索引固定为 ``(datetime, instrument)``。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

import numpy as np
import pandas as pd

from .expr import Expression
from .panel import FactorFrame, Panel

__all__ = ['FeatureData', 'FeatureSet', 'Processor', 'Fillna', 'ProcessInf',
           'ZScoreNorm', 'RobustZScoreNorm', 'MinMaxNorm', 'CSRankNorm',
           'CSZScoreNorm', 'PROCESSORS']

Wide = dict[str, pd.DataFrame]


def _as_wide(value, panel: Panel, allow_future: bool) -> pd.DataFrame:
    """字符串 / 可调用 / FactorFrame / DataFrame → 宽表 ✓"""
    if isinstance(value, str):
        return Expression(value).evaluate(panel, allow_future=allow_future)
    if isinstance(value, FactorFrame):
        return value.values.reindex(index=panel.dates,
                                    columns=panel.instruments)
    if isinstance(value, pd.DataFrame):
        return value.reindex(index=panel.dates, columns=panel.instruments)
    if callable(value):
        result = value(panel)
        if isinstance(result, FactorFrame):
            return result.values
        if isinstance(result, pd.Series):
            return result.to_frame()
        if isinstance(result, pd.DataFrame):
            return result
        raise TypeError('特征函数必须返回 DataFrame / Series / FactorFrame')
    raise TypeError(f'不支持的特征定义：{type(value).__name__}')


def _stack(frame: pd.DataFrame) -> pd.Series:
    try:
        return frame.stack(future_stack=True)
    except TypeError:                                     # pandas < 2.1
        return frame.stack(dropna=False)


def _to_long(frames: Wide, panel: Panel) -> pd.DataFrame:
    pieces = []
    for name, frame in frames.items():
        series = _stack(frame.reindex(index=panel.dates,
                                      columns=panel.instruments))
        series.name = name
        pieces.append(series)
    out = pd.concat(pieces, axis=1)
    out.index.names = ['datetime', 'instrument']
    return out


def _slice_wide(frame: pd.DataFrame, fit_range) -> pd.DataFrame:
    if not fit_range:
        return frame
    start, end = fit_range
    part = frame
    if start:
        part = part[part.index >= pd.Timestamp(start)]
    if end:
        part = part[part.index <= pd.Timestamp(end)]
    return part


# ---------------------------------------------------------------------------
# 处理器（fit/transform 都吃 ``{特征名: 宽表}`` ✓）
# ---------------------------------------------------------------------------
class Processor:
    """处理器基类：``fit`` 只看训练段，``transform`` 作用于全段 ✓"""

    def fit(self, wide: Wide) -> 'Processor':                # noqa: D401
        return self

    def transform(self, wide: Wide) -> Wide:
        return wide

    def fit_transform(self, fit_wide: Wide, wide: Wide) -> Wide:
        return self.fit(fit_wide).transform(wide)

    def _fit_each(self, wide: Wide, getter):
        """每个特征记一份统计量（``{特征: 统计量}`` ✓）"""
        return {name: getter(frame) for name, frame in wide.items()}


class Fillna(Processor):
    def __init__(self, value: float = 0.0):
        self.value = value

    def transform(self, wide):
        return {name: frame.fillna(self.value) for name, frame in wide.items()}


class ProcessInf(Processor):
    def transform(self, wide):
        return {name: frame.replace([np.inf, -np.inf], np.nan)
                for name, frame in wide.items()}


class ZScoreNorm(Processor):
    """按列（标的）z-score：mean/std 只在 fit 段统计 ✓"""

    def __init__(self, clip: float | None = None):
        self.clip = clip
        self.stats: dict[str, tuple[pd.Series, pd.Series]] = {}

    def fit(self, wide):
        self.stats = self._fit_each(
            wide, lambda frame: (frame.mean(axis=0),
                                 frame.std(axis=0, ddof=1)
                                 .replace(0.0, np.nan)))
        return self

    def transform(self, wide):
        out = {}
        for name, frame in wide.items():
            mean, std = self.stats.get(name, (None, None))
            if mean is None:
                out[name] = frame
                continue
            value = frame.sub(mean, axis=1).div(std, axis=1)
            if self.clip:
                value = value.clip(-abs(self.clip), abs(self.clip))
            out[name] = value
        return out


class RobustZScoreNorm(Processor):
    """median / MAD（1.4826 倍）标准化；对极端值更稳 ✓"""

    def __init__(self, clip: float = 3.0):
        self.clip = clip
        self.stats: dict[str, tuple[pd.Series, pd.Series]] = {}

    def fit(self, wide):
        def getter(frame):
            median = frame.median(axis=0)
            mad = frame.sub(median, axis=1).abs().median(axis=0)
            return median, (mad * 1.4826).replace(0.0, np.nan)

        self.stats = self._fit_each(wide, getter)
        return self

    def transform(self, wide):
        out = {}
        for name, frame in wide.items():
            median, mad = self.stats.get(name, (None, None))
            if median is None:
                out[name] = frame
                continue
            out[name] = frame.sub(median, axis=1).div(mad, axis=1).clip(
                -abs(self.clip), abs(self.clip))
        return out


class MinMaxNorm(Processor):
    def __init__(self, feature_range=(-1.0, 1.0)):
        self.feature_range = feature_range
        self.stats: dict[str, tuple[pd.Series, pd.Series]] = {}

    def fit(self, wide):
        self.stats = self._fit_each(
            wide, lambda frame: (frame.min(axis=0), frame.max(axis=0)))
        return self

    def transform(self, wide):
        low, high = self.feature_range
        out = {}
        for name, frame in wide.items():
            min_, max_ = self.stats.get(name, (None, None))
            if min_ is None:
                out[name] = frame
                continue
            span = (max_ - min_).replace(0.0, np.nan)
            out[name] = (frame.sub(min_, axis=1).div(span, axis=1)
                         * (high - low) + low)
        return out


class CSRankNorm(Processor):
    """截面排名（0~1），不需要 fit ✓"""

    def transform(self, wide):
        return {name: frame.rank(axis=1, pct=True)
                for name, frame in wide.items()}


class CSZScoreNorm(Processor):
    """截面 z-score（按当天）✓"""

    def transform(self, wide):
        out = {}
        for name, frame in wide.items():
            mean = frame.mean(axis=1)
            std = frame.std(axis=1, ddof=0).replace(0.0, np.nan)
            out[name] = frame.sub(mean, axis=0).div(std, axis=0)
        return out


#: 名字 → 处理器类（配置文件里用名字即可 ✓）
PROCESSORS: dict[str, type[Processor]] = {
    'fillna': Fillna,
    'process_inf': ProcessInf,
    'zscore': ZScoreNorm,
    'robust_zscore': RobustZScoreNorm,
    'minmax': MinMaxNorm,
    'cs_rank': CSRankNorm,
    'cs_zscore': CSZScoreNorm,
}


# ---------------------------------------------------------------------------
# 特征数据 / 特征集
# ---------------------------------------------------------------------------
@dataclass
class FeatureData:
    """长表特征 + 标签 + 分段（``prepare`` / ``split`` ✓）"""

    features: pd.DataFrame
    label: pd.Series | None = None
    segments: dict[str, tuple] = field(default_factory=dict)
    panel: Panel | None = None

    def __post_init__(self) -> None:
        self.features.index.names = ['datetime', 'instrument']
        if self.label is not None:
            self.label.index.names = ['datetime', 'instrument']

    def _dates(self) -> pd.Index:
        return self.features.index.get_level_values('datetime')

    def mask(self, segment: str) -> np.ndarray:
        if segment not in self.segments:
            raise KeyError(f'没有分段 {segment!r}：{list(self.segments)}')
        start, end = self.segments[segment]
        dates = self._dates()
        keep = np.ones(len(dates), dtype=bool)
        if start:
            keep &= dates >= pd.Timestamp(start)
        if end:
            keep &= dates <= pd.Timestamp(end)
        return keep

    def prepare(self, segment: str = 'train', col_set=('feature',)):
        """取某一段的数据（``col_set`` 可以是字符串或序列 ✓）"""
        mask = self.mask(segment)
        single = isinstance(col_set, str)
        sets = [col_set] if single else list(col_set)
        pieces = []
        for name in sets:
            if name == 'feature':
                pieces.append(self.features.loc[mask])
            elif name == 'label':
                if self.label is None:
                    raise ValueError('这个 FeatureData 没有 label')
                pieces.append(self.label.loc[mask].rename('label'))
            else:
                raise ValueError(f'col_set 只能是 feature / label：{name!r}')
        return pieces[0] if single else tuple(pieces)

    def split(self, segment: str = 'train'):
        """→ ``(X, y)``（没有 label 时 y 为 None ✓）"""
        features = self.prepare(segment, 'feature')
        label = (self.prepare(segment, 'label')
                 if self.label is not None else None)
        return features, label

    def to_frame(self) -> pd.DataFrame:
        frame = self.features.copy()
        if self.label is not None:
            frame['label'] = self.label.reindex(frame.index)
        return frame


class FeatureSet:
    """特征 + 标签 + 处理器（fit 只看训练段 ✓）"""

    def __init__(self, features: dict[str, object], label=None,
                 processors: Iterable[object] | None = None,
                 dropna: bool = True):
        if not features:
            raise ValueError('features 不能为空')
        self.features = dict(features)
        self.label = label
        self.processors = list(processors or [])
        self.dropna = bool(dropna)
        self._fitted = False

    # ------------------------------------------------------------ 求值
    def evaluate(self, panel: Panel) -> Wide:
        """只算特征（不套处理器）✓"""
        return {name: _as_wide(value, panel, allow_future=False)
                for name, value in self.features.items()}

    def _label_wide(self, panel: Panel) -> pd.DataFrame | None:
        """标签是**宽表**（每个标的一个值）✓"""
        if self.label is None:
            return None
        return _as_wide(self.label, panel, allow_future=True)

    # ------------------------------------------------------------ fit / transform
    def fit(self, panel: Panel, fit_range=None) -> 'FeatureSet':
        wide = self.evaluate(panel)
        fit_wide = {name: _slice_wide(frame, fit_range)
                    for name, frame in wide.items()}
        for processor in self.processors:
            processor.fit(fit_wide)
        self._fitted = True
        return self

    def transform(self, panel: Panel, segments=None) -> FeatureData:
        wide = self.evaluate(panel)
        for processor in self.processors:
            wide = processor.transform(wide)
        features = _to_long(wide, panel)

        label = self._label_wide(panel)
        label_long = None
        if label is not None:
            label_long = _stack(label.reindex(
                index=panel.dates, columns=panel.instruments)).rename('label')
            label_long.index.names = ['datetime', 'instrument']
        if self.dropna:
            # 标签缺失 + 特征缺失（指标预热 / 停牌）都丢掉，模型才吃得下 ✓
            mask = features.notna().all(axis=1)
            if label_long is not None:
                mask &= label_long.notna()
            features = features.loc[mask]
            if label_long is not None:
                label_long = label_long.loc[mask]
        return FeatureData(features=features, label=label_long,
                           segments=dict(segments or {}), panel=panel)

    def fit_transform(self, panel: Panel, fit_range=None, segments=None,
                      ) -> FeatureData:
        self.fit(panel, fit_range=fit_range)
        return self.transform(panel, segments=segments)
