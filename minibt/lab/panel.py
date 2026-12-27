"""面板数据模型：多标的 × 多字段（``minibt.lab.panel``）

minibt 原来的数据是**单标的**（``KLine`` / ``IndFrame``）。qlib 那套因子分析
（IC / 分组 / 多空 / 组合）要求**横截面**：同一天多个标的的同一字段。

这里给出一个轻量、够用的面板模型：

```python
from minibt.lab import Panel

# 1) 多合约 CSV（LocalDatas 名或路径）
panel = Panel.from_local({'pp2701': 'DCE_pp2701_60', 'l2701': 'DCE_l2701_60'})

# 2) 长表（datetime, instrument, open/high/low/close/volume）
panel = Panel.from_long(df)

# 3) 每个标的一个 DataFrame
panel = Panel.from_frames({'pp2701': df1, 'l2701': df2})

panel['close']          # dates × instruments
panel.dates, panel.instruments, panel.shape
panel.slice('2026-01-01', '2026-06-30')
panel.to_long()         # 回到长表
```

约定：

* 所有字段都是**宽表**（index=datetime、columns=instrument），行列对齐；
* 内部只做 ``float64``（因子计算够用；A 股 5000×10 年请自行分块）；
* 面板**不负责**复权 / 换月拼接 —— 那是数据层的事，这里只要求输入已经对齐。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Mapping

import numpy as np
import pandas as pd

__all__ = ['Panel', 'FactorFrame', 'DEFAULT_FIELDS', 'instruments_to_codes']

#: 默认字段（有就带上，没有就跳过 ✓）
DEFAULT_FIELDS = ('open', 'high', 'low', 'close', 'volume', 'amount', 'vwap')

_TIME_COLUMNS = ('datetime', 'date_time', 'tradetime', 'timestamp', 'date', 'time')
_INSTRUMENT_COLUMNS = ('instrument', 'symbol', 'securityid', 'code', 'contract')


def instruments_to_codes(instruments: Iterable[str]) -> dict[str, int]:
    """标的 → 整数编码（``minibt.factor.panel`` 要求数值 ``securityid`` ✓）"""
    return {str(name): index for index, name in enumerate(instruments)}


def _to_datetime_index(frame: pd.DataFrame) -> pd.DataFrame:
    """有 time 列就把第一列时间设成索引并排序（没有就要求已有 DatetimeIndex）"""
    frame = frame.copy()
    for column in _TIME_COLUMNS:
        if column not in frame.columns:
            continue
        times = pd.to_datetime(frame[column], errors='coerce')
        if times.notna().sum() == 0:
            continue
        frame = frame.drop(columns=[column])
        frame.index = pd.Index(times, name='datetime')
        frame = frame[~frame.index.isna()]
        return frame.sort_index()
    if not isinstance(frame.index, pd.DatetimeIndex):
        try:
            frame.index = pd.to_datetime(frame.index)
        except (TypeError, ValueError):
            pass
    return frame.sort_index()


def _numeric(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.select_dtypes(include=[np.number]).astype(float)


def _stack(frame: pd.DataFrame) -> pd.Series:
    """``DataFrame.stack``（保留 NaN；pandas 2.1+ 用 future_stack 免告警 ✓）"""
    try:
        return frame.stack(future_stack=True)
    except TypeError:                                     # pandas < 2.1
        return frame.stack(dropna=False)


@dataclass
class Panel:
    """多标的多字段面板（每个字段一张 ``dates × instruments`` 宽表）"""

    fields: dict[str, pd.DataFrame] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.fields:
            raise ValueError('Panel 至少需要一个字段')
        reference = next(iter(self.fields.values()))
        for name, frame in self.fields.items():
            if not isinstance(frame, pd.DataFrame):
                raise TypeError(f'字段 {name!r} 必须是 DataFrame')
            if not frame.index.equals(reference.index):
                frame = frame.reindex(reference.index)
                self.fields[name] = frame
            if list(frame.columns) != list(reference.columns):
                frame = frame.reindex(columns=reference.columns)
                self.fields[name] = frame
        self.fields = {name: frame.astype(float)
                       for name, frame in self.fields.items()}

    # ------------------------------------------------------------ 构造
    @classmethod
    def from_frames(cls, frames: Mapping[str, pd.DataFrame],
                    fields: Iterable[str] | None = None) -> 'Panel':
        """``{instrument: DataFrame}`` → Panel（每个 DataFrame 的 index 是时间）"""
        prepared: dict[str, pd.DataFrame] = {}
        for name, frame in frames.items():
            if not isinstance(frame, pd.DataFrame) or frame.empty:
                continue
            prepared[str(name)] = _to_datetime_index(frame)
        if not prepared:
            raise ValueError('from_frames 没有可用数据')

        wanted = list(fields) if fields else None
        if wanted is None:
            available = None
            for frame in prepared.values():
                columns = set(_numeric(frame).columns)
                available = columns if available is None else (available & columns)
            available = available or set()
            wanted = [item for item in DEFAULT_FIELDS if item in available]
            if not wanted:
                raise ValueError('各标的之间没有共同的数值字段；请显式传 fields=[...]')

        dates = sorted(set().union(*(frame.index for frame in prepared.values())))
        dates = pd.DatetimeIndex(dates, name='datetime')
        instruments = sorted(prepared)
        out: dict[str, pd.DataFrame] = {}
        for name in wanted:
            columns = {}
            for instrument, frame in prepared.items():
                numeric = _numeric(frame)
                if name in numeric.columns:
                    columns[instrument] = numeric[name].reindex(dates)
            if columns:
                out[name] = pd.DataFrame(columns).reindex(
                    index=dates, columns=instruments)
        if 'close' not in out:
            raise ValueError('Panel 需要 close 字段（用于收益 / 因子对齐）')
        return cls(fields=out)

    @classmethod
    def from_long(cls, frame: pd.DataFrame, fields: Iterable[str] | None = None,
                  datetime: str = 'datetime',
                  instrument: str = 'instrument') -> 'Panel':
        """长表 → Panel（``datetime`` / ``instrument`` 列名可改 ✓）"""
        if frame is None or frame.empty:
            raise ValueError('from_long 收到空表')
        if datetime not in frame.columns:
            for candidate in _TIME_COLUMNS:
                if candidate in frame.columns:
                    datetime = candidate
                    break
        if instrument not in frame.columns:
            for candidate in _INSTRUMENT_COLUMNS:
                if candidate in frame.columns:
                    instrument = candidate
                    break
        if datetime not in frame.columns or instrument not in frame.columns:
            raise ValueError(f'长表需要 {datetime!r} 和 {instrument!r} 两列')

        data = frame.copy()
        data[datetime] = pd.to_datetime(data[datetime], errors='coerce')
        data = data.dropna(subset=[datetime])
        data[instrument] = data[instrument].astype(str)

        wanted = list(fields) if fields else [
            item for item in DEFAULT_FIELDS
            if item in data.columns and pd.api.types.is_numeric_dtype(data[item])]
        if 'close' not in wanted:
            raise ValueError('长表需要数值型的 close 列')
        out = {}
        for name in wanted:
            out[name] = data.pivot_table(
                index=datetime, columns=instrument, values=name,
                aggfunc='last').sort_index()
        return cls(fields=out)

    @classmethod
    def from_local(cls, names: Mapping[str, str] | Iterable[str],
                   fields: Iterable[str] | None = None) -> 'Panel':
        """``LocalDatas`` 名 / CSV 路径 → Panel ✓

        Args:
            names: ``{'pp2701': 'DCE_pp2701_60'}`` 或 ``['DCE_pp2701_60', ...]``
            （字符串既可以是 LocalDatas 名，也可以是 CSV 路径）
        """
        from ..data.tools import get_csv_path

        if isinstance(names, Mapping):
            mapping = {str(key): str(value) for key, value in names.items()}
        else:
            mapping = {}
            for item in names:
                text = str(item)
                key = text.rsplit('/', 1)[-1].rsplit('\\', 1)[-1]
                key = key[:-4] if key.lower().endswith('.csv') else key
                mapping[key] = text

        frames = {}
        for instrument, source in mapping.items():
            path = source if os.path.isfile(source) else (get_csv_path(source) or '')
            if not path or not isinstance(path, str):
                raise FileNotFoundError(f'找不到数据：{source}')
            frame = cls._read_table(path)
            frame = _to_datetime_index(frame)
            frames[instrument] = frame
        return cls.from_frames(frames, fields=fields)

    @classmethod
    def from_source(cls, source, fields: Iterable[str] | None = None) -> 'Panel':
        """任意数据源 → Panel（工作流 / 脚本用 ✓）

        支持：

        * ``Panel``（原样返回）
        * 长表 ``DataFrame``（datetime / instrument 列）
        * ``{'paths': {...}}`` / ``{'names': {...}}``
        * ``{'rows': [...]}``
        * ``{'path': ...}`` / 路径字符串 / ``LocalDatas`` 名
        """
        if isinstance(source, cls):
            return source
        if isinstance(source, pd.DataFrame):
            return cls.from_long(source, fields=fields)
        if isinstance(source, dict):
            for key in ('paths', 'names', 'instruments'):
                if isinstance(source.get(key), dict):
                    return cls.from_local(source[key], fields=fields)
            for key in ('rows', 'records'):
                if isinstance(source.get(key), list):
                    return cls.from_long(pd.DataFrame(source[key]),
                                         fields=fields)
            if source.get('path'):
                return cls.from_frames(
                    {str(source.get('name') or 'instrument'):
                     cls._read_table(str(source['path']))}, fields=fields)
            raise ValueError('数据源要写 {paths} / {path} / {rows} 之一')
        if isinstance(source, str):
            if os.path.isfile(source):
                return cls.from_frames({Path(source).stem:
                                        cls._read_table(source)}, fields=fields)
            from ..data.tools import get_csv_path
            path = get_csv_path(source)
            if not path:
                raise FileNotFoundError(f'找不到数据：{source}')
            return cls.from_frames({source: cls._read_table(path)},
                                   fields=fields)
        raise TypeError(f'不支持的数据源：{type(source).__name__}')

    @staticmethod
    def _read_table(path: str) -> pd.DataFrame:
        text = str(path)
        if text.lower().endswith(('.parquet', '.pq')):
            return pd.read_parquet(text)
        # ★ 通达信 .day / .lc5 / .lc1 是 32 字节二进制，不能当 CSV 读 ✓
        try:
            from ..data.tdx import is_tdx_file, read_tdx
            if is_tdx_file(text):
                return read_tdx(text)
        except Exception:                                        # noqa: BLE001
            pass
        return pd.read_csv(text)

    # ------------------------------------------------------------ 基本属性
    @property
    def dates(self) -> pd.DatetimeIndex:
        return next(iter(self.fields.values())).index

    @property
    def instruments(self) -> list[str]:
        return [str(item) for item in next(iter(self.fields.values())).columns]

    @property
    def shape(self) -> tuple[int, int]:
        frame = next(iter(self.fields.values()))
        return (len(frame), frame.shape[1])

    def field_names(self) -> list[str]:
        return list(self.fields)

    def __getitem__(self, name: str) -> pd.DataFrame:
        try:
            return self.fields[name]
        except KeyError as error:
            raise KeyError(f'Panel 没有字段 {name!r}：{list(self.fields)}') from error

    def __contains__(self, name: str) -> bool:
        return name in self.fields

    def __repr__(self) -> str:
        rows, columns = self.shape
        return (f'Panel({rows} 行 × {columns} 标的, '
                f'字段={self.field_names()})')

    # ------------------------------------------------------------ 变换
    def slice(self, start=None, end=None) -> 'Panel':
        """按时间截取 ✓"""
        fields = {}
        for name, frame in self.fields.items():
            part = frame
            if start is not None:
                part = part[part.index >= pd.Timestamp(start)]
            if end is not None:
                part = part[part.index <= pd.Timestamp(end)]
            fields[name] = part
        return Panel(fields=fields)

    def reindex(self, dates=None, instruments=None) -> 'Panel':
        return Panel(fields={
            name: frame.reindex(index=dates, columns=instruments)
            for name, frame in self.fields.items()})

    def dropna(self, how: str = 'all') -> 'Panel':
        """按 close 去掉整行 / 整列（默认只去掉整行全空）"""
        close = self.fields['close']
        if how in ('all', 'rows'):
            keep = close.notna().any(axis=1)
            dates = close.index[keep]
        else:
            dates = close.index
        if how in ('all', 'cols'):
            instruments = close.columns[close.notna().any(axis=0)]
        else:
            instruments = close.columns
        return self.reindex(dates=dates, instruments=instruments)

    def to_long(self, fields: Iterable[str] | None = None) -> pd.DataFrame:
        """Panel → 长表（``datetime`` / ``instrument`` + 各字段 ✓）"""
        names = list(fields) if fields else self.field_names()
        pieces = []
        for name in names:
            stacked = _stack(self.fields[name])
            stacked.name = name
            pieces.append(stacked)
        frame = pd.concat(pieces, axis=1)
        frame.index.names = ['datetime', 'instrument']
        return frame.reset_index()

    def close(self) -> pd.DataFrame:
        return self.fields['close']

    def returns(self, periods: int = 1) -> pd.DataFrame:
        """未来 h 期收益（``close.shift(-h)/close - 1``，末尾为 NaN ✓）"""
        close = self.fields['close']
        return close.shift(-int(periods)) / close - 1.0

    def align(self, factor: 'FactorFrame') -> 'FactorFrame':
        """把因子对齐到面板的 dates × instruments ✓"""
        values = factor.values.reindex(index=self.dates,
                                       columns=self.instruments)
        return FactorFrame(values=values, name=factor.name)


@dataclass
class FactorFrame:
    """因子宽表（dates × instruments，一行一天、一列一个标的 ✓）"""

    values: pd.DataFrame
    name: str = ''

    def __post_init__(self) -> None:
        frame = self.values
        if not isinstance(frame, pd.DataFrame):
            raise TypeError('FactorFrame.values 必须是 DataFrame')
        frame = frame.astype(float)
        frame = frame.sort_index()
        frame.index = pd.Index(frame.index, name='datetime')
        frame.columns = [str(item) for item in frame.columns]
        self.values = frame

    def __repr__(self) -> str:
        rows, columns = self.values.shape
        return f'FactorFrame({self.name!r}: {rows} 行 × {columns} 标的)'

    @property
    def dates(self) -> pd.DatetimeIndex:
        return self.values.index

    @property
    def instruments(self) -> list[str]:
        return list(self.values.columns)

    def to_long(self) -> pd.Series:
        """宽表 → ``MultiIndex(datetime, instrument)`` 的 Series ✓"""
        series = _stack(self.values).rename(self.name or 'factor')
        series.index.names = ['datetime', 'instrument']
        return series.sort_index()

    def shift(self, periods: int = 0) -> 'FactorFrame':
        return FactorFrame(self.values.shift(int(periods)),
                           name=self.name)

    def cs_rank(self) -> 'FactorFrame':
        """截面排名（0~1，按当天）✓"""
        return FactorFrame(self.values.rank(axis=1, pct=True),
                           name=f'{self.name}_csrank')

    def cs_zscore(self) -> 'FactorFrame':
        """截面标准化（按当天）✓"""
        mean = self.values.mean(axis=1)
        std = self.values.std(axis=1, ddof=0)
        return FactorFrame(self.values.sub(mean, axis=0).div(std, axis=0),
                           name=f'{self.name}_csz')

    def quantile_groups(self, n_groups: int = 5) -> pd.DataFrame:
        """每日截面分组（1 = 分数最高，n = 最低）✓

        与 qlib ``_group_return`` 的口径一致：先按 score 降序，再等数量切组
        （用 ``rank`` 实现，容忍并列）。
        """
        n_groups = max(2, int(n_groups))
        ranks = self.values.rank(axis=1, ascending=False, method='first')
        counts = self.values.notna().sum(axis=1)
        groups = ranks.sub(1).mul(n_groups).div(counts, axis=0)
        groups = np.floor(groups) + 1
        groups = groups.clip(upper=n_groups)
        return groups.where(self.values.notna())

    def align_to(self, dates, instruments) -> 'FactorFrame':
        return FactorFrame(self.values.reindex(index=dates, columns=instruments),
                           name=self.name)
