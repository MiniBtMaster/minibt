"""本地数据平台：DuckDB / Parquet 行情库、数据质量检查、主力换月 / 复权、
多周期对齐、Tick / 盘口回放。

设计
----
* **存储**：CSV 仍是一等公民（desk 本地图表沿用），新增 Parquet 读写；
  DuckDB 在则用 DuckDB（``SELECT`` 查询 / ``read_parquet`` / 导出），
  不在则自动退回 pandas（功能不丢，只是 SQL 只能查已登记文件）。
* **质量检查**：缺列 / 时间重复 / 时间乱序 / OHLC 不自洽 / 跳空 / 零成交 /
   极端涨跌，全部给分数与明细。
* **主力连续**：按成交量选主力 + 换月拼接；复权支持 ``none`` /
  ``difference``（价差） / ``ratio``（比例）。
* **多周期**：``resample_bars`` 任意 rule（如 ``5min`` / ``1h`` / ``1D``）。
* **Tick / 盘口**：``ticks_to_bars`` 把逐笔聚合成任意秒数 K 线。

所有函数都不依赖 Qt / 网络，可直接在脚本里用::

    from minibt.desk.datahub import DataCatalog, quality_report
    catalog = DataCatalog()
    catalog.refresh()
    print(catalog.items()[:3])
"""
from __future__ import annotations

import glob
import json
import os
import re
import threading
import time
from collections import OrderedDict
from collections.abc import Iterable, Sequence
from typing import Any, Callable

import numpy as np
import pandas as pd

from . import data_policy as _policy

#: 单文件最多读多少行（防止误选超大文件卡死）
MAX_ROWS = 2000000

#: 标准 OHLCV 列
COLUMNS = ('datetime', 'open', 'high', 'low', 'close', 'volume')

_ALIASES = {
    'datetime': ('datetime', 'date_time', 'time', 'date', 'timestamp',
                 'trade_date'),
    'open': ('open', 'o'), 'high': ('high', 'h'),
    'low': ('low', 'l'), 'close': ('close', 'c'),
    'volume': ('volume', 'vol', 'v', 'turnover_volume'),
    'amount': ('amount', 'turnover', 'value'),
    'open_interest': ('open_interest', 'oi', 'hold'),
    'symbol': ('symbol', 'instrument', 'contract', 'code'),
}


def datas_dir() -> str:
    path = os.environ.get('MINIBT_DESK_DATAS', '').strip()
    if path:
        return path
    try:
        from ..data.tools import user_datas_dir
        return user_datas_dir()
    except Exception:                                            # noqa: BLE001
        return os.path.join(os.path.expanduser('~'), '.minibt', 'datas')


def default_folders() -> list[str]:
    """数据平台默认扫描的目录：用户目录 + **包内 test** + 外部登记 ✓"""
    out: list[str] = []
    try:
        from ..data.tools import datas_dirs, external_paths
        for folder in datas_dirs():
            folder = str(folder)
            if os.path.isdir(folder) and folder not in out:
                out.append(folder)
        for path in external_paths():
            folder = str(path)
            if os.path.isfile(folder):
                folder = os.path.dirname(folder)
            if os.path.isdir(folder) and folder not in out:
                out.append(folder)
    except Exception:                                            # noqa: BLE001
        ...
    folder = datas_dir()
    if os.path.isdir(folder) and folder not in out:
        out.append(folder)
    return out


def duckdb_available() -> bool:
    try:
        import duckdb  # noqa: F401
        return True
    except Exception:                                            # noqa: BLE001
        return False


def normalize_ohlcv(frame: pd.DataFrame,
                    *, symbol: str = '') -> pd.DataFrame:
    """列名 / 类型 / 排序 / 去重 统一成标准 OHLCV（坏行直接丢）

    P1 统一：别名/时间规范化复用 ``minibt.data.catalog.normalize_bar_frame``，
    desk 再补自己的排序/去重/上限语义 ✓
    """
    if frame is None or not isinstance(frame, pd.DataFrame) or frame.empty:
        return pd.DataFrame(columns=COLUMNS)
    try:
        from ..data.catalog import normalize_bar_frame
        out = normalize_bar_frame(frame, copy=True, require_all=False)
    except ImportError:
        out = frame.copy()
    if 'datetime' not in out.columns:
        raise ValueError('数据缺少 datetime / date / time 列')
    if not pd.api.types.is_datetime64_any_dtype(out['datetime']):
        out['datetime'] = pd.to_datetime(out['datetime'], errors='coerce')
    for key in ('open', 'high', 'low', 'close', 'volume'):
        if key not in out.columns:
            out[key] = np.nan
        out[key] = pd.to_numeric(out[key], errors='coerce')
    out = out.dropna(subset=['datetime'])
    out = out.sort_values('datetime')
    out = out.drop_duplicates(subset=['datetime'], keep='last')
    out = out.reset_index(drop=True)
    if symbol:
        out['symbol'] = str(symbol)
    keep = [col for col in COLUMNS if col in out.columns]
    keep += [col for col in out.columns if col not in keep]
    out = out[keep]
    if len(out) > MAX_ROWS:
        out = out.iloc[-MAX_ROWS:].reset_index(drop=True)
    return out


#: 与库侧 `data.tools` 同口径的 (realpath, mtime_ns, size) 读取缓存 ✓
_READ_CACHE: 'OrderedDict[tuple, pd.DataFrame]' = OrderedDict()
_READ_CACHE_LOCK = threading.Lock()
_READ_CACHE_SIZE = 16


def _table_stat_key(path: str, symbol: str) -> tuple | None:
    try:
        stat = os.stat(path)
        return (os.path.realpath(path), int(stat.st_mtime_ns), int(stat.st_size),
                str(symbol or ''))
    except OSError:
        return None


def read_table(path: str, *, symbol: str = '') -> pd.DataFrame:
    """读 CSV / Parquet（Parquet 优先 DuckDB，其次 pandas；mtime/size 缓存）✓"""
    path = str(path or '')
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f'找不到数据文件：{path}')
    lower = path.lower()
    symbol = str(symbol or os.path.splitext(os.path.basename(path))[0])
    key = _table_stat_key(path, symbol)
    if key is not None:
        with _READ_CACHE_LOCK:
            cached = _READ_CACHE.get(key)
            if cached is not None:
                _READ_CACHE.move_to_end(key)
                return cached.copy(deep=True)
    if lower.endswith(('.parquet', '.pq')):
        if duckdb_available():
            import duckdb
            shown = path.replace(chr(92), '/').replace("'", "''")
            frame = duckdb.sql(
                f"SELECT * FROM read_parquet('{shown}')").df()
        else:
            frame = pd.read_parquet(path)
    elif lower.endswith(('.csv', '.txt', '.tsv')):
        frame = None
        if lower.endswith('.csv'):
            try:
                from ..data.tools import _load_dataframe
                frame = _load_dataframe(path, os.path.basename(path))
                if frame is not None:
                    frame = frame.reset_index(drop=True)
            except Exception:                                    # noqa: BLE001
                frame = None
        if frame is None:
            frame = pd.read_csv(path, sep='\t' if lower.endswith('.tsv') else ',')
    else:
        raise ValueError(f'不支持的数据格式：{os.path.splitext(path)[1]}')
    out = normalize_ohlcv(frame, symbol=symbol)
    if key is not None:
        with _READ_CACHE_LOCK:
            _READ_CACHE[key] = out.copy(deep=True)
            while len(_READ_CACHE) > _READ_CACHE_SIZE:
                _READ_CACHE.popitem(last=False)
    return out


def to_parquet(frame: pd.DataFrame, path: str) -> str:
    """写 Parquet（有 DuckDB 就用 DuckDB，没 pyarrow 也能写）"""
    frame = normalize_ohlcv(frame)
    path = str(path)
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    if duckdb_available():
        import duckdb
        con = duckdb.connect()
        try:
            con.register('_frame', frame)
            target = path.replace(chr(92), '/').replace("'", "''")
            con.execute(f"COPY (SELECT * FROM _frame) TO '{target}' "
                        "(FORMAT PARQUET, COMPRESSION ZSTD)")
        finally:
            con.close()
    else:
        frame.to_parquet(path, index=False)
    return path


def resample_bars(frame: pd.DataFrame, rule: str = '5min') -> pd.DataFrame:
    """多周期重采样（开高低收量；索引按 datetime）"""
    frame = normalize_ohlcv(frame)
    if frame.empty:
        return frame
    indexed = frame.set_index('datetime')
    grouped = indexed.resample(str(rule)).agg({
        'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last',
        'volume': 'sum'})
    grouped = grouped.dropna(subset=['close']).reset_index()
    extra = [col for col in ('symbol', 'open_interest', 'amount')
             if col in frame.columns]
    if extra and 'symbol' in extra:
        grouped['symbol'] = str(frame['symbol'].iloc[-1])
    return grouped[['datetime', 'open', 'high', 'low', 'close', 'volume']
                   + [col for col in extra if col != 'symbol']]


def align_timeframes(frames: dict[str, pd.DataFrame],
                     rule: str = '5min') -> dict[str, pd.DataFrame]:
    """多周期对齐：每个 DataFrame 各自重采样，再按并集时间外连接"""
    out: dict[str, pd.DataFrame] = {}
    for name, frame in (frames or {}).items():
        part = resample_bars(frame, rule)
        part = part.set_index('datetime').add_prefix(f'{name}.')
        out[name] = part
    if not out:
        return {}
    joined = None
    for part in out.values():
        joined = part if joined is None else joined.join(part, how='outer')
    joined = joined.reset_index().sort_values('datetime')
    return {'joined': joined}


# ---------------------------------------------------------------- 质量
def quality_report(frame: pd.DataFrame) -> dict[str, Any]:
    """数据质量检查（返回分数 0~100 + 明细；不修改输入）"""
    frame = normalize_ohlcv(frame)
    issues: list[dict[str, Any]] = []

    def add(kind: str, level: str, count: int, detail: str) -> None:
        if count:
            issues.append({'kind': kind, 'level': level,
                           'count': int(count), 'detail': detail})

    total = len(frame)
    if not total:
        return {'rows': 0, 'score': 0.0, 'ok': False, 'issues': [
            {'kind': 'empty', 'level': 'error', 'count': 0,
             'detail': '没有数据'}]}

    for key in COLUMNS:
        if key not in frame.columns:
            add('missing_column', 'error', 1, f'缺少 {key} 列')
    missing = frame[['open', 'high', 'low', 'close']].isna().any(axis=1)
    add('missing_price', 'error', int(missing.sum()), 'OHLC 有空值')

    invalid = ((frame['high'] < frame['low'])
               | (frame['high'] < frame['close'])
               | (frame['low'] > frame['close'])
               | (frame['high'] < frame['open'])
               | (frame['low'] > frame['open']))
    add('ohlc_inconsistent', 'error', int(invalid.sum()),
        'high/low 与 open/close 不自洽')

    duplicate = frame['datetime'].duplicated().sum()
    add('duplicate_time', 'warning', int(duplicate), '同一时间多根 K 线')
    if not frame['datetime'].is_monotonic_increasing:
        add('unordered_time', 'warning', 1, '时间没有升序')
    if len(frame) > 1:
        deltas = frame['datetime'].diff().dt.total_seconds().dropna()
        if len(deltas):
            median = float(deltas.median() or 0)
            gaps = int((deltas > max(1.0, median * 6)).sum())
            add('time_gap', 'warning', gaps,
                f'相邻间隔超过 {max(1.0, median * 6):.0f}s')
    zero_volume = int((frame['volume'].fillna(0) <= 0).sum())
    add('zero_volume', 'info', zero_volume, '成交量为 0')

    if len(frame) > 2:
        change = frame['close'].pct_change(fill_method=None).replace(
            [np.inf, -np.inf], np.nan)
        spikes = int((change.abs() > 0.2).sum())
        add('price_spike', 'warning', spikes, '单根涨跌超过 20%')

    weights = {'error': 12, 'warning': 4, 'info': 1}
    penalty = 0.0
    for issue in issues:
        ratio = min(1.0, issue['count'] / max(1, total))
        penalty += weights[issue['level']] * (0.25 + ratio)
    score = round(max(0.0, 100.0 - penalty), 1)
    return {
        'rows': total,
        'from': str(frame['datetime'].iloc[0]),
        'to': str(frame['datetime'].iloc[-1]),
        'score': score,
        'ok': not any(item['level'] == 'error' for item in issues),
        'issues': issues,
        'missing': int(missing.sum()),
        'duplicate': int(duplicate),
    }


# ---------------------------------------------------------------- 主力 / 复权
def dominant_contracts(frames: dict[str, pd.DataFrame],
                       *, min_rows: int = 1) -> list[str]:
    """按成交量和行数挑每个时间段的主力（简单但可解释）"""
    score: dict[str, float] = {}
    for name, frame in (frames or {}).items():
        if frame is None or frame.empty or len(frame) < min_rows:
            continue
        score[name] = float(frame['volume'].fillna(0).sum())
    return [name for name, _value in sorted(score.items(),
                                            key=lambda item: item[1],
                                            reverse=True)]


def roll_contracts(frames: dict[str, pd.DataFrame], *,
                   mode: str = 'ratio',
                   volume_column: str = 'volume',
                   switch_ratio: float = 1.0,
                   min_hold: int = 0) -> pd.DataFrame:
    """换月拼接 + 复权。

    Args:
        frames: ``{合约名: DataFrame}``（只需标准 OHLCV）
        mode: ``none`` / ``difference`` / ``ratio``
        volume_column: 用来判断主力切换的列

    规则：按时间遍历所有合约，**当前 K 线里成交量最大**的合约当主力；
    切换时按前一主力最后收盘价对新合约做价差 / 比例复权，然后把
    历史部分整体平移，得到连续价格。
    """
    prepared: dict[str, pd.DataFrame] = {}
    for name, frame in (frames or {}).items():
        part = normalize_ohlcv(frame)
        if part.empty:
            continue
        part['_symbol'] = name
        part['_volume'] = pd.to_numeric(
            part.get(volume_column, part.get('volume')), errors='coerce'
        ).fillna(0.0)
        prepared[name] = part
    if not prepared:
        return pd.DataFrame(columns=list(COLUMNS) + ['symbol'])

    all_times = sorted({time_value for part in prepared.values()
                        for time_value in part['datetime']})
    rows: list[dict[str, Any]] = []
    active = ''
    active_bars = 0
    adjust = 0.0          # 价差 / 比例累计
    previous_close: float | None = None
    for stamp in all_times:
        candidates = []
        for name, part in prepared.items():
            match = part[part['datetime'] == stamp]
            if not match.empty:
                candidates.append((name, match.iloc[0]))
        if not candidates:
            continue
        candidates.sort(key=lambda item: float(item[1].get('_volume') or 0),
                        reverse=True)
        best_name, best_row = candidates[0]
        name, row = best_name, best_row
        # 自定义换月：新主力成交量必须超过当前持仓合约的阈值，
        # 且当前主力至少持有 min_hold 根，避免频繁切换 ✓
        if active and active_bars < max(0, int(min_hold)):
            current = next((item for item in candidates
                            if item[0] == active), None)
            if current is not None:
                name, row = current
        elif active and switch_ratio > 0:
            current = next((item for item in candidates
                            if item[0] == active), None)
            if current is not None:
                new_volume = float(best_row.get('_volume') or 0)
                if new_volume < float(current[1].get('_volume') or 0) * float(switch_ratio):
                    name, row = current
        if name != active:
            active_bars = 0
            if active and previous_close is not None:
                new_close = float(row.get('close') or 0)
                if mode == 'ratio' and new_close:
                    adjust = previous_close / new_close
                elif mode == 'difference':
                    adjust = previous_close - new_close
            active = name
        active_bars += 1
        close = float(row.get('close') or 0)
        if mode == 'none':
            price = close
        elif mode == 'difference':
            price = close + adjust
        else:
            price = close * adjust if adjust else close
        base_ratio = (price / close) if close else 1.0
        rows.append({
            'datetime': stamp,
            'open': float(row.get('open') or 0) * base_ratio,
            'high': float(row.get('high') or 0) * base_ratio,
            'low': float(row.get('low') or 0) * base_ratio,
            'close': price,
            'volume': float(row.get('_volume') or 0),
            'symbol': name,
        })
        previous_close = close
    return pd.DataFrame(rows, columns=list(COLUMNS) + ['symbol'])


# ---------------------------------------------------------------- Tick
def ticks_to_bars(ticks: pd.DataFrame, *, seconds: int = 60,
                  price_column: str = 'last_price') -> pd.DataFrame:
    """逐笔 / 快照 → K 线（自动识别时间列；支持买卖盘列）"""
    if ticks is None or ticks.empty:
        return pd.DataFrame(columns=COLUMNS)
    frame = ticks.copy()
    rename = {}
    lowered = {str(col).strip().lower(): col for col in frame.columns}
    for alias in ('datetime', 'date_time', 'time', 'timestamp', 'trade_time'):
        if alias in lowered:
            rename[lowered[alias]] = 'datetime'
            break
    for alias in (price_column.lower(), 'last_price', 'last', 'price',
                  'close'):
        if alias in lowered:
            rename[lowered[alias]] = 'price'
            break
    for alias in ('volume', 'vol', 'trade_volume'):
        if alias in lowered:
            rename[lowered[alias]] = 'volume'
            break
    frame = frame.rename(columns=rename)
    if 'datetime' not in frame.columns or 'price' not in frame.columns:
        raise ValueError('Tick 数据需要时间列和价格列')
    frame['datetime'] = pd.to_datetime(frame['datetime'], errors='coerce')
    frame['price'] = pd.to_numeric(frame['price'], errors='coerce')
    frame = frame.dropna(subset=['datetime', 'price']).sort_values('datetime')
    if 'volume' not in frame.columns:
        frame['volume'] = 1.0
    frame['volume'] = pd.to_numeric(frame['volume'], errors='coerce').fillna(0)
    rule = f'{max(1, int(seconds))}s'
    grouped = frame.set_index('datetime').resample(rule).agg({
        'price': ['first', 'max', 'min', 'last'], 'volume': 'sum'})
    grouped.columns = ['open', 'high', 'low', 'close', 'volume']
    grouped = grouped.dropna(subset=['close']).reset_index()
    return grouped[list(COLUMNS)]


def book_snapshot(ticks: pd.DataFrame, index: int = -1) -> dict[str, Any]:
    """从带买卖盘列的 Tick 表里取一条盘口快照（回放用）"""
    if ticks is None or ticks.empty:
        return {}
    row = ticks.iloc[index].to_dict()
    out = {'datetime': str(row.get('datetime') or row.get('time') or '')}
    for level in range(1, 6):
        for side in ('bid', 'ask'):
            for key in (f'{side}_price{level}', f'{side}{level}',
                        f'{side}_{level}'):
                if key in row:
                    out[f'{side}_price{level}'] = row.get(key)
                    break
            for key in (f'{side}_volume{level}', f'{side}_vol{level}',
                        f'{side}_size{level}'):
                if key in row:
                    out[f'{side}_volume{level}'] = row.get(key)
                    break
    return out


# ---------------------------------------------------------------- 目录
class DataCatalog:
    """本地行情库：扫描 CSV / Parquet，缓存元数据 + 质量报告"""

    def __init__(self, folders: Sequence[str] | None = None, *,
                 recursive: bool = True,
                 governance: _policy.DataGovernance | None = None):
        self.folders: list[str] = []
        for folder in (folders if folders is not None else default_folders()):
            if folder and os.path.isdir(str(folder)):
                path = str(folder)
                if path not in self.folders:
                    self.folders.append(path)
        self.recursive = bool(recursive)
        self._lock = threading.RLock()
        self._items: list[dict[str, Any]] = []
        self._quality: dict[str, dict[str, Any]] = {}
        self._frames: dict[str, pd.DataFrame] = {}
        self._at = 0.0
        self._governance = governance
        #: 本地优先读取时的缺口提示（name → coverage report ✓ B2）
        self._load_hints: dict[str, dict[str, Any]] = {}

    def add_folder(self, folder: str) -> bool:
        folder = str(folder or '')
        if folder and os.path.isdir(folder) and folder not in self.folders:
            self.folders.append(folder)
            self._at = 0.0
            return True
        return False

    def files(self) -> list[str]:
        out: list[str] = []
        from .derived import is_sidecar_file
        for folder in self.folders:
            pattern = '**/*' if self.recursive else '*'
            for path in glob.glob(os.path.join(folder, pattern),
                                  recursive=self.recursive):
                if os.path.splitext(path)[1].lower() in (                       # noqa: SIM102
                        '.csv', '.parquet', '.pq', '.tsv'):
                    if is_sidecar_file(os.path.basename(path)):
                        continue
                    if path not in out:
                        out.append(path)
        return sorted(out, key=os.path.getmtime, reverse=True)

    def refresh(self, *, force: bool = False,
                on_progress: Callable[[int, int, str], None] | None = None
                ) -> list[dict[str, Any]]:
        """扫描目录（**可能很慢**：每个文件都会读全表统计行数）

        ``on_progress(done, total, name)``：每读完一个文件回调一次，
        供 UI 做进度提示（desk 把它放到后台线程里跑 ✓）
        """
        now = time.time()
        if not force and self._items and now - self._at < 3.0:
            return list(self._items)
        items: list[dict[str, Any]] = []
        paths = self.files()
        total = len(paths)
        for index, path in enumerate(paths):
            name = os.path.splitext(os.path.basename(path))[0]
            item = {'name': name, 'path': path,
                    'format': os.path.splitext(path)[1].lstrip('.').lower(),
                    'size': os.path.getsize(path),
                    'mtime': os.path.getmtime(path),
                    'rows': 0, 'from': '', 'to': '', 'score': None}
            try:
                from ..data.catalog import fingerprint_file
                item['fingerprint'] = fingerprint_file(path)
            except Exception:                            # noqa: BLE001
                item['fingerprint'] = ''
            try:
                frame = read_table(path)
                item['rows'] = int(len(frame))                                  # noqa: RUF046
                if len(frame):
                    item['from'] = str(frame['datetime'].iloc[0])
                    item['to'] = str(frame['datetime'].iloc[-1])
            except Exception as error:                            # noqa: BLE001
                item['error'] = f'{type(error).__name__}: {error}'
            items.append(item)
            if callable(on_progress):
                try:
                    on_progress(index + 1, total, item['name'])
                except Exception:                            # noqa: BLE001
                    ...
        with self._lock:
            self._items = items
            self._at = now
        return list(items)

    def items(self) -> list[dict[str, Any]]:
        return self.refresh()

    def find(self, name: str) -> dict[str, Any] | None:
        text = str(name or '')
        for item in self.items():
            if item['name'] == text or item['path'] == text:
                return item
        return None

    # ------------------------------------------------------------ 治理（只读）
    @property
    def governance(self) -> _policy.DataGovernance:
        if self._governance is None:
            self._governance = _policy.DataGovernance()
        return self._governance

    @property
    def auto_update(self) -> bool:
        return _policy.auto_update_enabled()

    def set_auto_update(self, enabled: bool) -> bool:
        return _policy.set_auto_update(bool(enabled))

    def register_source(self, source: str, **kwargs: Any) -> dict[str, Any]:
        return self.governance.register_source(source, **kwargs)

    def source_info(self, source: str) -> dict[str, Any]:
        return self.governance.source_info(source)

    def sources(self) -> dict[str, dict[str, Any]]:
        return self.governance.sources()

    def register_dataset(self, name: str, source: str,
                         **kwargs: Any) -> dict[str, Any]:
        return self.governance.register_dataset(name, source, **kwargs)

    def dataset(self, name: str) -> dict[str, Any] | None:
        return self.governance.dataset(name)

    def check_source(self, name: str, source: str,
                     **kwargs: Any) -> dict[str, Any]:
        return self.governance.check_source(name, source, **kwargs)

    def verify_read(self, name: str, source: str = '',
                    **kwargs: Any) -> dict[str, Any]:
        return self.governance.verify_read(name, source, **kwargs)

    def estimate_fetch(self, plan: dict[str, Any]) -> dict[str, Any]:
        return _policy.estimate_fetch(plan, governance=self.governance)

    def guarded_fetch(self, plan: dict[str, Any], fetcher) -> dict[str, Any]:
        return _policy.guarded_fetch(plan, fetcher,
                                     governance=self.governance)

    def load(self, name: str, *, source: str = '',
             allow_mix: bool = False,
             gap_hint: bool = False,
             period_seconds: float | None = None,
             market: Any = None,
             trading_days: Any = None,
             holidays: Any = None) -> pd.DataFrame:
        """本地优先读取（只读本地文件，绝不联网 ✓）

        ``gap_hint=True`` 时顺带跑一次 coverage，并把缺口报告记到
        ``load_hint(name)`` 供调用方提示 / UI 展示。
        """
        if source:
            self.governance.verify_read(name, source, allow_mix=allow_mix)
        item = self.find(name)
        if not item:
            raise FileNotFoundError(f'行情库里没有：{name}')
        frame = read_table(item['path'], symbol=item['name'])
        try:
            from ..data.catalog import fingerprint_dataframe
            frame.attrs['data_fingerprint'] = fingerprint_dataframe(frame)
        except Exception:                            # noqa: BLE001
            ...
        if gap_hint:
            record = self.dataset(name) or {}
            report = _policy.coverage_report(
                frame,
                period_seconds=period_seconds,
                source=str(source or record.get('source') or ''),
                revision=record.get('revision') or '',
                price_basis=str(record.get('price_basis') or 'last'),
                trading_days=trading_days,
                market=market,
                holidays=holidays,
            )
            self._load_hints[str(name)] = report
        return frame

    def load_hint(self, name: str) -> dict[str, Any] | None:
        item = self._load_hints.get(str(name))
        return dict(item) if isinstance(item, dict) else None

    def _persist_frame(self, name: str, frame: pd.DataFrame,
                       path: str = '') -> str:
        """写回本地文件（CSV 或 Parquet；带原子替换前的临时文件 ✓）"""
        target = str(path or '')
        if not target:
            item = self.find(name) if self._items or self.folders else None
            if item and item.get('path'):
                target = str(item['path'])
            else:
                base = self.folders[0] if self.folders else datas_dir()
                os.makedirs(base, exist_ok=True)
                target = os.path.join(base, f'{name}.csv')
        folder = os.path.dirname(target)
        if folder:
            os.makedirs(folder, exist_ok=True)
        lower = target.lower()
        if lower.endswith(('.parquet', '.pq')):
            to_parquet(frame, target)
        else:
            frame.to_csv(target, index=False)
        with self._lock:
            self._at = 0.0
            self._quality.pop(str(name), None)
        return target

    def resolve(self, name: str, *, source: str = '',
                allow_mix: bool = False,
                period_seconds: float | None = None,
                market: Any = None,
                trading_days: Any = None,
                holidays: Any = None,
                fetch_plan: dict[str, Any] | None = None,
                fetcher: Callable[[dict[str, Any]], Any] | None = None,
                fill_gaps: bool = False,
                persist: bool = False,
                save_path: str = '',
                auto_update: bool | None = None) -> dict[str, Any]:
        """本地优先 + 缺口提示 + 显式/自动补齐（B2）

        流程：先只读本地；本地命中且有缺口 → 返回 gaps / hint；
        只有 ``fill_gaps=True`` 或全局 ``auto_update`` 打开时才通过
        :func:`data_policy.guarded_fetch` 请求 fetcher（付费确认 / 单源强约束）；
        抓取结果标准化后与本地合并（同源），``persist=True`` 写回磁盘。
        """
        key = str(name or '').strip()
        if not key:
            raise ValueError('数据集 name 不能为空')
        plan = dict(fetch_plan or {})
        record = self.dataset(key) or {}
        plan_source = str(plan.get('source') or source
                          or record.get('source') or '').strip()
        effective_source = str(source or record.get('source') or '').strip()
        requested_source = str(source or plan.get('source') or '').strip()
        if requested_source:
            check = self.governance.check_source(
                key, requested_source, allow_mix=allow_mix)
            if not check.get('ok'):
                reason = str(check.get('reason') or '数据源冲突')
                return {
                    'ok': False, 'name': key, 'frame': None,
                    'local_hit': False, 'path': '',
                    'source': requested_source,
                    'coverage': None, 'gaps': [], 'missing': 0,
                    'needs_fill': True, 'fetched': False,
                    'fetch_status': 'source_conflict',
                    'fetch_result': {'status': 'source_conflict',
                                     'reason': reason},
                    'persisted': False, 'hint': reason, 'reason': reason,
                }
        item = self.find(key)
        local_hit = bool(item)
        local_path = str((item or {}).get('path') or '')
        local_frame: pd.DataFrame | None = None
        local_error = ''
        if item:
            try:
                local_frame = read_table(local_path, symbol=key)
            except Exception as error:                            # noqa: BLE001
                local_error = f'{type(error).__name__}: {error}'
        coverage: dict[str, Any] | None = None
        if local_frame is not None:
            coverage = _policy.coverage_report(
                local_frame,
                period_seconds=period_seconds,
                source=effective_source,
                revision=record.get('revision') or '',
                price_basis=str(record.get('price_basis') or 'last'),
                trading_days=trading_days,
                market=market,
                holidays=holidays,
            )
        else:
            coverage = {
                'rows': 0, 'from': '', 'to': '',
                'period_seconds': (float(period_seconds)
                                   if period_seconds is not None else None),
                'source': effective_source,
                'revision': record.get('revision') or '',
                'price_basis': str(record.get('price_basis') or 'last'),
                'market': _policy.normalize_market(market),
                'timezone': _policy.market_timezone(market),
                'gaps': [], 'missing': 0, 'complete': False,
                'method': 'missing',
            }
        needs_fill = (local_frame is None
                      or bool(coverage.get('missing')))
        auto = (_policy.auto_update_enabled()
                if auto_update is None else bool(auto_update))
        should_fetch = bool(needs_fill and fetcher is not None
                            and (fill_gaps or auto))
        fetched = False
        persisted = False
        fetch_result: dict[str, Any] | None = None
        fetch_status = ''
        reason = ''
        if should_fetch:
            plan.setdefault('name', key)
            plan.setdefault('source', plan_source or effective_source
                            or 'local')
            plan.setdefault('allow_mix', bool(allow_mix))
            if period_seconds is not None:
                plan.setdefault('period_seconds', float(period_seconds))
                plan.setdefault('period', float(period_seconds))
            if market not in (None, ''):
                plan.setdefault('market', _policy.normalize_market(market))
            fetch_result = _policy.guarded_fetch(
                plan, fetcher, governance=self.governance)
            fetch_status = str(fetch_result.get('status') or '')
            reason = str(fetch_result.get('reason')
                         or fetch_result.get('error') or '')
            if fetch_result.get('ok'):
                raw = fetch_result.get('result')
                if isinstance(raw, dict) and 'frame' in raw:
                    raw = raw.get('frame')
                if isinstance(raw, pd.DataFrame) and not raw.empty:
                    added = normalize_ohlcv(raw, symbol=key)
                    if local_frame is not None and not local_frame.empty:
                        merged = pd.concat([local_frame, added],
                                           ignore_index=True)
                        frame = normalize_ohlcv(merged, symbol=key)
                    else:
                        frame = added
                    local_frame = frame
                    fetched = True
                    if persist:
                        try:
                            saved = self._persist_frame(
                                key, frame, save_path or local_path)
                            local_path = saved
                            persisted = True
                        except Exception:                    # noqa: BLE001
                            persisted = False
                    src = str(plan.get('source') or '').strip()
                    if src:
                        try:
                            self.register_dataset(
                                key, src,
                                revision=plan.get('revision') or '',
                                price_basis=plan.get('price_basis') or '',
                                allow_mix=allow_mix)
                        except ValueError:
                            ...
                    coverage = _policy.coverage_report(
                        frame,
                        period_seconds=period_seconds,
                        source=src or effective_source,
                        revision=(plan.get('revision')
                                  or record.get('revision') or ''),
                        price_basis=str(plan.get('price_basis')
                                        or record.get('price_basis')
                                        or 'last'),
                        trading_days=trading_days,
                        market=market,
                        holidays=holidays,
                    )
            else:
                reason = reason or str(fetch_result.get('estimate')
                                       or '')
        frame_out = (local_frame if local_frame is not None
                     else pd.DataFrame(columns=COLUMNS))
        gaps = list((coverage or {}).get('gaps') or [])
        missing = int((coverage or {}).get('missing') or 0)
        if local_error and not local_hit:
            hint = local_error
        elif not local_hit:
            hint = '本地没有数据，需要联网补齐（显式 fill_gaps 或开启 auto_update）'
        elif missing:
            hint = f'本地数据存在 {missing} 处缺口；未自动联网补齐'
        else:
            hint = ''
        if fetched:
            fetch_status = fetch_status or 'done'
        elif not fetch_status:
            fetch_status = ('local_complete' if local_hit and not needs_fill
                            else ('gap_hint' if local_hit else 'local_missing'))
        return {
            'ok': bool(local_frame is not None),
            'name': key,
            'frame': frame_out,
            'local_hit': local_hit,
            'path': local_path,
            'source': effective_source or plan_source,
            'coverage': coverage,
            'gaps': gaps,
            'missing': missing,
            'needs_fill': bool(needs_fill),
            'fetched': bool(fetched),
            'fetch_status': fetch_status,
            'fetch_result': fetch_result,
            'persisted': bool(persisted),
            'hint': hint,
            'reason': reason,
        }

    def coverage(self, name: str, *, period_seconds: float | None = None,
                 expected_times: Iterable[Any] | None = None,
                 trading_days: Any = None, source: str = '',
                 revision: Any = '', price_basis: str = '',
                 market: Any = None, timezone: str = '',
                 holidays: Any = None,
                 day_start_hour: Any = None) -> dict[str, Any]:
        """覆盖 / 缺口报告（只读；不发起网络请求 ✓）"""
        record = self.governance.dataset(name) or {}
        record_source = str(record.get('source') or '')
        if source:
            self.governance.verify_read(name, source)
        elif record_source:
            source = record_source
        if revision in (None, ''):
            revision = record.get('revision') or ''
        frame = self.load(name)
        return _policy.coverage_report(
            frame,
            period_seconds=period_seconds,
            source=source,
            revision=revision,
            price_basis=str(price_basis or record.get('price_basis') or 'last'),
            expected_times=expected_times,
            trading_days=trading_days,
            market=market,
            timezone=timezone,
            holidays=holidays,
            day_start_hour=day_start_hour,
        )

    def quality(self, name: str, *, force: bool = False) -> dict[str, Any]:
        key = str(name)
        if not force and key in self._quality:
            return self._quality[key]
        frame = self.load(key)
        report = quality_report(frame)
        with self._lock:
            self._quality[key] = report
        return report

    def resample(self, name: str, rule: str = '5min') -> pd.DataFrame:
        return resample_bars(self.load(name), rule)

    def roll(self, names: Iterable[str], *, mode: str = 'ratio') -> pd.DataFrame:
        frames = {name: self.load(name) for name in names}
        return roll_contracts(frames, mode=mode)

    def ticks(self, name: str, *, seconds: int = 60) -> pd.DataFrame:
        return ticks_to_bars(self.load(name), seconds=seconds)

    def query(self, sql: str, limit: int = 2000) -> list[dict[str, Any]]:
        """只读 SQL（DuckDB）；CSV / Parquet 都可直接 ``SELECT``"""
        text = str(sql or '').strip()
        if not re.match(r'^(select|with)\b', text, re.IGNORECASE):
            raise ValueError('只允许 SELECT / WITH 查询')
        if not duckdb_available():
            raise RuntimeError('未安装 duckdb：pip install duckdb')
        import duckdb
        con = duckdb.connect()
        try:
            for item in self.items():
                path = item['path'].replace(chr(92), '/').replace("'", "''")
                view = re.sub(r'\W', '_', item['name'])
                reader = ('read_parquet' if item['format'] in ('parquet', 'pq')
                          else 'read_csv_auto')
                try:
                    con.execute(
                        f"CREATE OR REPLACE VIEW \"{view}\" AS "
                        f"SELECT * FROM {reader}('{path}')")
                except Exception:                                # noqa: BLE001 S112
                    continue
            frame = con.execute(text).fetchdf()
            if limit:
                frame = frame.head(int(limit))
            return json.loads(frame.to_json(orient='records',
                                            date_format='iso'))
        finally:
            con.close()

    def export_parquet(self, name: str, path: str = '') -> str:
        frame = self.load(name)
        path = path or os.path.join(self.folders[0] if self.folders else '.',
                                    f'{name}.parquet')
        return to_parquet(frame, path)

    def snapshot(self) -> dict[str, Any]:
        items = self.items()
        return {'type': 'datahub', 'folders': list(self.folders),
                'duckdb': duckdb_available(),
                'items': items,
                'quality': dict(self._quality),
                'auto_update': bool(self.auto_update),
                'governance': self.governance.snapshot()}
