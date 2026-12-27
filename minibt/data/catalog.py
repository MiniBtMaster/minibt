# -*- coding: utf-8 -*-
"""``DataCatalog`` / ``BarStore`` 原型（对应计划 P1-2 的第一步）。

本轮先做三件事（不破坏现有 ``LocalDatas/DataString``）：
1. **统一缓存键**：复用 ``data.tools._load_dataframe`` 的
   ``(realpath, mtime_ns, size)`` LRU 缓存；
2. **统一时间规范化/列别名**：``datetime/date/time`` + 数值秒/纳秒 + 本地 naive；
3. **数据指纹**：稳定的 ``sha256:...``（列名 + dtype + 数值规范化字节）。
"""
from __future__ import annotations

import hashlib
import os
import threading
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ..contracts.data import BarSchema, DataRequest
from ..contracts.errors import DataError, DataNotFoundError
from .tools import (_ALIASES, _load_dataframe, clear_dataframe_cache,
                    get_csv_path, list_csv_names)

__all__ = ['BarStore', 'DataCatalog', 'normalize_bar_frame',
           'fingerprint_dataframe', 'fingerprint_file',
           'parquet_available', 'write_parquet_cache', 'load_parquet_cache',
           'clear_data_catalog_cache', 'clear_parquet_cache']


def _rename_aliases(frame: pd.DataFrame) -> pd.DataFrame:
    """把常见列别名统一成 canonical 名（保留已有 canonical 列）✓"""
    names = {str(col).lower(): col for col in frame.columns}
    rename: dict[Any, str] = {}
    for canonical, aliases in _ALIASES.items():
        if canonical in frame.columns or canonical in names:
            continue
        for alias in aliases:
            if alias in names:
                rename[names[alias]] = canonical
                break
    if rename:
        frame = frame.rename(columns=rename)
    return frame


def normalize_bar_frame(frame: pd.DataFrame,
                        schema: BarSchema | None = None,
                        *,
                        copy: bool = True,
                        require_all: bool = True) -> pd.DataFrame:
    """规范化 K 线 DataFrame：列别名 + datetime 类型 + 基础列校验 ✓

    ``require_all=False``：缺少 OHLCV 列时填空 ``NaN``（desk datahub 兼容旧行为）。
    """
    if frame is None:
        raise ValueError('normalize_bar_frame: frame 不能为空')
    schema = schema or BarSchema()
    out = frame.copy(deep=True) if copy else frame
    out = _rename_aliases(out)
    time_col = schema.time
    if time_col not in out.columns:
        # 旧数据可能没有 datetime：从 index 恢复
        if isinstance(out.index, (pd.DatetimeIndex, pd.Index)):
            out = out.reset_index()
            out = _rename_aliases(out)
    if time_col not in out.columns:
        raise DataError(
            f'K 线数据缺少时间列 {time_col!r}（现有列：{list(out.columns)}）',
            hint='CSV 第一列/时间列需为 datetime（或 date/time/timestamp 别名）')
    if not pd.api.types.is_datetime64_any_dtype(out[time_col]):
        from .tools import _time_column_to_datetime
        try:
            out[time_col] = _time_column_to_datetime(out[time_col])
        except Exception:                                        # noqa: BLE001
            out[time_col] = pd.to_datetime(out[time_col], errors='coerce')
    missing = [col for col in schema.columns if col not in out.columns]
    if missing and require_all:
        raise DataError(
            f'K 线数据缺少列：{missing}（现有列：{list(out.columns)}）',
            hint='至少需要 datetime/open/high/low/close/volume 六列')
    if missing:
        for col in missing:
            out[col] = np.nan
    return out


def fingerprint_dataframe(frame: pd.DataFrame,
                          schema: BarSchema | None = None,
                          *, decimals: int = 8) -> str:
    """稳定 DataFrame 指纹：列名/顺序 + dtype + 规范化数值字节 ✓"""
    if frame is None:
        return 'sha256:empty'
    schema = schema or BarSchema()
    frame = _rename_aliases(frame.copy(deep=False))
    digest = hashlib.sha256()
    digest.update(('|'.join(map(str, frame.columns)) + ';').encode('utf-8'))
    digest.update(str(len(frame)).encode('utf-8'))
    for col in frame.columns:
        series = frame[col]
        digest.update(('|' + str(col) + ':' + str(series.dtype) + ';').encode('utf-8'))
        try:
            if pd.api.types.is_datetime64_any_dtype(series):
                values = series.astype('datetime64[ns]').astype('int64').to_numpy(dtype=np.int64)
                digest.update(values.tobytes())
            elif pd.api.types.is_numeric_dtype(series):
                arr = series.to_numpy(dtype='float64', copy=True)
                arr = np.where(np.isfinite(arr), np.round(arr, decimals), np.nan)
                digest.update(arr.tobytes())
            else:
                hashed = pd.util.hash_pandas_object(series.astype(str), index=False)
                digest.update(hashed.to_numpy(dtype=np.uint64).tobytes())
        except Exception:                                        # noqa: BLE001
            hashed = pd.util.hash_pandas_object(series.astype(str), index=False)
            digest.update(hashed.to_numpy(dtype=np.uint64).tobytes())
    return 'sha256:' + digest.hexdigest()


_FILE_FP_CACHE: dict[tuple[str, int, int], str] = {}
_FILE_FP_LOCK = threading.Lock()


def fingerprint_file(path: str | Path, *, chunk_size: int = 1 << 20) -> str:
    """文件内容指纹（按 realpath/mtime_ns/size 缓存；改文件自动失效）✓"""
    real = os.path.realpath(str(path))
    stat = os.stat(real)
    key = (real, stat.st_mtime_ns, stat.st_size)
    with _FILE_FP_LOCK:
        cached = _FILE_FP_CACHE.get(key)
    if cached is not None:
        return cached
    digest = hashlib.sha256()
    with open(real, 'rb') as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b''):
            digest.update(chunk)
    value = 'sha256:' + digest.hexdigest()
    with _FILE_FP_LOCK:
        _FILE_FP_CACHE[key] = value
    return value


def parquet_available() -> bool:
    """是否可用 Parquet 列式缓存（pyarrow / fastparquet 任一即可）✓"""
    try:
        import importlib.util
        return bool(importlib.util.find_spec('pyarrow')
                    or importlib.util.find_spec('fastparquet'))
    except Exception:                                            # noqa: BLE001
        return False


def _parquet_cache_dir() -> Path:
    env = os.environ.get('MINIBT_PARQUET_CACHE_DIR', '').strip()
    if env:
        return Path(env)
    try:
        from .._parts.paths import user_dir
        return Path(user_dir()) / 'cache' / 'parquet'
    except Exception:                                            # noqa: BLE001
        return Path.home() / '.minibt' / 'cache' / 'parquet'


def _parquet_cache_path(path: str) -> Path:
    real = os.path.realpath(str(path))
    stat = os.stat(real)
    key = hashlib.sha1(
        f'{real}|{stat.st_mtime_ns}|{stat.st_size}'.encode('utf-8')).hexdigest()
    stem = Path(real).stem
    return _parquet_cache_dir() / f'{stem}-{key[:16]}.parquet'


def write_parquet_cache(path: str | Path, frame: pd.DataFrame | None = None) -> str:
    """把 CSV 的规范化结果写入可选 Parquet 缓存（无 pyarrow 时抛 ImportError）✓"""
    if not parquet_available():
        raise ImportError('Parquet 缓存需要 pyarrow 或 fastparquet：'
                          'pip install pyarrow')
    source = Path(path)
    if frame is None:
        frame = _load_dataframe(str(source), source.name)
        if frame is None:
            raise FileNotFoundError(str(source))
    target = _parquet_cache_path(str(source))
    target.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(target, index=False)
    return str(target)


def load_parquet_cache(path: str | Path) -> pd.DataFrame | None:
    """读取可选 Parquet 缓存（不存在 / 文件已变 / 无依赖 → None）✓"""
    try:
        target = _parquet_cache_path(str(path))
    except OSError:
        return None
    if not target.is_file():
        return None
    try:
        frame = pd.read_parquet(target)
        frame = normalize_bar_frame(frame)
        return frame
    except Exception:                                            # noqa: BLE001
        return None


def clear_parquet_cache() -> None:
    folder = _parquet_cache_dir()
    if not folder.is_dir():
        return
    for item in folder.glob('*.parquet'):
        try:
            item.unlink()
        except OSError:
            ...


class BarStore:
    """本地 bar 存储读取器（复用 tools 的 LRU 缓存 + 规范化 + 指纹）✓"""

    def __init__(self, *, copy: bool = True,
                 schema: BarSchema | None = None):
        self.copy = bool(copy)
        self._schema = schema
        self._fingerprints: dict[tuple, str] = {}

    def clear_cache(self) -> None:
        """清空本实例缓存的切片指纹（不删除文件）✓"""
        self._fingerprints.clear()

    @staticmethod
    def resolve(symbol: str) -> str:
        text = str(symbol or '')
        if os.path.isfile(text):
            return os.path.abspath(text)
        path = get_csv_path(text)
        if os.path.isfile(path):
            return os.path.abspath(path)
        sample = ', '.join(list_csv_names()[:8])
        raise DataNotFoundError(
            f'找不到本地数据 {symbol!r}（可用：{sample or "无"}）',
            hint='把 CSV 放到 ~/.minibt/datas 或用 LocalDatas.add(path) 登记')

    @staticmethod
    def _sidecar_factors(frame: pd.DataFrame, path: str) -> pd.Series | None:
        """读取旁路 ``.adjust.json`` 因子并对齐到 frame 日期（缺失→1.0）✓"""
        from .adjust import sidecar_factor_series
        return sidecar_factor_series(frame, path)

    @classmethod
    def _apply_adjust(cls, frame: pd.DataFrame, adjust: str | None,
                      path: str = '') -> pd.DataFrame:
        from .adjust import adjust_price_frame
        return adjust_price_frame(frame, adjust, path=path)

    def load(self, symbol_or_request, *,
             schema: BarSchema | None = None,
             parquet_cache: bool | None = None) -> pd.DataFrame:
        request = (symbol_or_request
                   if isinstance(symbol_or_request, DataRequest)
                   else DataRequest(symbol=str(symbol_or_request)))
        request.validate()
        if schema is not None:
            schema.validate()
        path = self.resolve(request.symbol)
        use_cache = (str(os.environ.get('MINIBT_PARQUET_CACHE', ''))
                     .strip().lower() in ('1', 'true', 'yes', 'on')
                     if parquet_cache is None else bool(parquet_cache))
        lower = str(path).lower()
        frame = None
        if use_cache and lower.endswith(('.csv', '.txt', '.tsv')) and parquet_available():
            frame = load_parquet_cache(path)
        if frame is None:
            if lower.endswith(('.parquet', '.pq')):
                try:
                    frame = pd.read_parquet(path)
                except Exception as error:                        # noqa: BLE001
                    raise DataError(
                        f'读取 Parquet 失败：{error!r}',
                        hint='安装 pyarrow / fastparquet 后重试') from error
            elif lower.endswith(('.day', '.lc5', '.lc1')):
                from .tdx import read_tdx
                try:
                    frame = read_tdx(path)
                except Exception as error:                        # noqa: BLE001
                    raise DataError(
                        f'读取通达信文件失败：{error!r}',
                        hint='确认 .day/.lc5/.lc1 文件完整') from error
            elif lower.endswith(('.tsv', '.txt')):
                frame = pd.read_csv(path, sep='\t')
            else:
                frame = _load_dataframe(path, request.symbol)
            if frame is None:
                raise FileNotFoundError(path)
            frame = normalize_bar_frame(frame, schema, copy=not self.copy)
            if (use_cache and lower.endswith(('.csv', '.txt', '.tsv'))
                    and parquet_available()):
                try:
                    write_parquet_cache(path, frame)
                except Exception:                                # noqa: BLE001
                    ...
        else:
            frame = normalize_bar_frame(frame, schema, copy=not self.copy)
        frame = self._apply_adjust(frame, request.adjust, path)
        result = self._filter(frame, request)
        try:
            use_schema = schema or self._schema or BarSchema()
            result.attrs.update({
                'symbol': str(request.symbol),
                'source_path': path,
                'adjust': request.adjust or 'none',
                'cycle': int(request.cycle),
                'timezone': use_schema.timezone,
            })
        except Exception:                                        # noqa: BLE001
            ...
        return result

    def _filter(self, frame: pd.DataFrame, request: DataRequest) -> pd.DataFrame:
        out = frame
        time_col = 'datetime'
        if request.start is not None:
            start = pd.to_datetime(request.start)
            out = out[out[time_col] >= start]
        if request.end is not None:
            end = pd.to_datetime(request.end)
            out = out[out[time_col] <= end]
        if request.as_of is not None:
            from .pit import as_of_frame
            out = as_of_frame(out, request.as_of)
        if request.limit is not None and int(request.limit) > 0:
            out = out.iloc[-int(request.limit):]
        return out.reset_index(drop=True)

    def fingerprint(self, symbol_or_request, *,
                    schema: BarSchema | None = None, **kwargs) -> str:
        if isinstance(symbol_or_request, DataRequest):
            request = symbol_or_request
        elif kwargs:
            request = DataRequest(symbol=str(symbol_or_request), **kwargs)
        else:
            request = DataRequest(symbol=str(symbol_or_request))
        request.validate()
        if schema is not None:
            schema.validate()
        path = self.resolve(request.symbol)
        stat = os.stat(path)
        key = (os.path.realpath(path), stat.st_mtime_ns, stat.st_size,
               request.start, request.end, request.limit, request.as_of)
        cached = self._fingerprints.get(key)
        if cached is not None:
            return cached
        if (request.start is None and request.end is None
                and request.limit is None and request.as_of is None):
            # 未切片：直接哈希文件内容，避免必须解析后再算
            value = fingerprint_file(path)
        else:
            use_schema = schema or self._schema or BarSchema()
            frame = normalize_bar_frame(
                _load_dataframe(path, request.symbol), use_schema)
            frame = self._apply_adjust(frame, request.adjust, path)
            frame = self._filter(frame, request)
            value = fingerprint_dataframe(frame, use_schema)
        self._fingerprints[key] = value
        return value


class DataCatalog:
    """统一数据入口原型：``load / fingerprint / metadata`` ✓"""

    def __init__(self, store: BarStore | None = None,
                 schema: BarSchema | None = None):
        self.schema = (schema or BarSchema()).validate()
        self.store = store or BarStore(schema=self.schema)

    def clear_cache(self) -> None:
        """清空共享解析缓存 + 文件/切片指纹缓存（测试/排障用）✓"""
        self.store.clear_cache()
        clear_data_catalog_cache()

    def resolve(self, symbol: str) -> str:
        return self.store.resolve(symbol)

    def load(self, request, *, schema: BarSchema | None = None) -> pd.DataFrame:
        use_schema = schema or self.schema
        frame = self.store.load(request, schema=use_schema)
        try:
            frame.attrs['data_fingerprint'] = fingerprint_dataframe(
                frame, use_schema)
            req = (request if isinstance(request, DataRequest)
                   else DataRequest(symbol=str(request)))
            frame.attrs.update({
                'symbol': req.symbol,
                'cycle': int(req.cycle),
                'timezone': use_schema.timezone,
                'source_path': self.resolve(req.symbol),
                'adjust': req.adjust or 'none',
            })
        except Exception:                                        # noqa: BLE001
            ...
        return frame

    def as_of(self, symbol: str, as_of, *, cycle: int = 60,
              adjust: str | None = None, schema: BarSchema | None = None,
              inclusive: bool = True) -> pd.DataFrame:
        """PIT 读取：只返回 ``<= as_of`` 的历史数据帧 ✓"""
        from .pit import as_of_frame
        frame = self.get_bars(symbol, cycle=cycle, adjust=adjust,
                              schema=schema)
        result = as_of_frame(frame, as_of, inclusive=inclusive)
        result.attrs.update(dict(getattr(frame, 'attrs', {}) or {}))
        return result

    def get_bars(self, symbol: str, *, cycle: int = 60,
                 start: str | None = None, end: str | None = None,
                 limit: int | None = None, adjust: str | None = None,
                 schema: BarSchema | None = None,
                 as_of=None) -> pd.DataFrame:
        request = DataRequest(symbol=symbol, cycle=cycle, start=start,
                              end=end, limit=limit, adjust=adjust,
                              as_of=as_of)
        return self.load(request, schema=schema)

    def fingerprint(self, symbol_or_request, *, schema: BarSchema | None = None,
                    **kwargs) -> str:
        return self.store.fingerprint(symbol_or_request,
                                      schema=schema or self.schema,
                                      **kwargs)

    def quality(self, symbol: str, **kwargs) -> dict:
        """数据质量报告：缺失/重复时间/单调性/OHLC 合法性 ✓"""
        return _quality_report(self, symbol, **kwargs)

    def metadata(self, symbol: str, **kwargs) -> dict:
        frame = self.get_bars(symbol, **kwargs)
        source_path = self.resolve(symbol)
        request = DataRequest(
            symbol=str(symbol), cycle=int(kwargs.get('cycle') or 60),
            start=kwargs.get('start'), end=kwargs.get('end'),
            limit=kwargs.get('limit'), adjust=kwargs.get('adjust'),
            as_of=kwargs.get('as_of'))
        try:
            stat = os.stat(source_path)
            size_bytes = int(stat.st_size)
            mtime_ns = int(stat.st_mtime_ns)
        except OSError:
            size_bytes = 0
            mtime_ns = 0
        return {
            'symbol': str(symbol),
            'cycle': int(kwargs.get('cycle') or 60),
            'source_path': source_path,
            'size_bytes': size_bytes,
            'mtime_ns': mtime_ns,
            'rows': int(len(frame)),
            'columns': list(frame.columns),
            'start': str(frame['datetime'].iloc[0]) if len(frame) else None,
            'end': str(frame['datetime'].iloc[-1]) if len(frame) else None,
            'fingerprint': self.fingerprint(request),
            'data_fingerprint': frame.attrs.get('data_fingerprint', ''),
            'timezone': self.schema.timezone,
            'adjust': kwargs.get('adjust') or 'none',
            **({'as_of': kwargs.get('as_of')}
               if kwargs.get('as_of') is not None else {}),
        }


def _quality_report(catalog: "DataCatalog", symbol: str, **kwargs) -> dict:
    frame = catalog.get_bars(symbol, **kwargs)
    rows = int(len(frame))
    missing = {}
    for col in frame.columns:
        try:
            count = int(frame[col].isna().sum())
        except Exception:                                        # noqa: BLE001
            count = 0
        if count:
            missing[str(col)] = count
    duplicate_times = 0
    non_monotonic = False
    invalid_ohlc = 0
    zero_volume = 0
    if rows:
        try:
            duplicate_times = int(frame['datetime'].duplicated().sum())
            non_monotonic = not bool(frame['datetime'].is_monotonic_increasing)
        except Exception:                                        # noqa: BLE001
            ...
        try:
            o = pd.to_numeric(frame['open'], errors='coerce')
            h = pd.to_numeric(frame['high'], errors='coerce')
            l = pd.to_numeric(frame['low'], errors='coerce')
            c = pd.to_numeric(frame['close'], errors='coerce')
            invalid_ohlc = int((
                (h < l) | (h < o) | (h < c) | (l > o) | (l > c)
            ).fillna(False).sum())
        except Exception:                                        # noqa: BLE001
            ...
        try:
            if 'volume' in frame.columns:
                vol = pd.to_numeric(frame['volume'], errors='coerce')
                zero_volume = int((vol == 0).fillna(False).sum())
        except Exception:                                        # noqa: BLE001
            ...
    return {
        'symbol': str(symbol),
        'rows': rows,
        'missing': missing,
        'missing_total': int(sum(missing.values())),
        'duplicate_times': duplicate_times,
        'non_monotonic': bool(non_monotonic),
        'invalid_ohlc': invalid_ohlc,
        'zero_volume': zero_volume,
        'fingerprint': frame.attrs.get('data_fingerprint', ''),
        'start': str(frame['datetime'].iloc[0]) if rows else None,
        'end': str(frame['datetime'].iloc[-1]) if rows else None,
        **({'as_of': kwargs.get('as_of')}
           if kwargs.get('as_of') is not None else {}),
        'ok': bool(
            rows > 0 and not missing and duplicate_times == 0
            and not non_monotonic and invalid_ohlc == 0),
    }


def clear_data_catalog_cache() -> None:
    """清空共享解析缓存 + 文件指纹缓存（测试 / 排障用）✓"""
    clear_dataframe_cache()
    with _FILE_FP_LOCK:
        _FILE_FP_CACHE.clear()
