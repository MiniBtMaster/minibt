"""M5B Phase B 续：多档盘口快照落盘 + Liquidity Heatmap 聚合 ✓

* `BookStore`：按合约 + 交易日写 JSONL（5 档 asks/bids，价格 + 挂单量），
  支持按日 / 时间范围回读；与逐笔 TickStore 分离，避免把逐笔文件写肿；
* `aggregate_book_liquidity()`：把盘口快照按 K 线时间桶聚合为
  时间 × 价格 矩阵（总 / 买 / 卖分开），无盘口返回 None；
* 大矩阵有行数 / 档数上限，防止 payload 与绘制过大。
"""
from __future__ import annotations

import bisect
import json
import os
import re
import threading
import time
from typing import Any


def _now() -> float:
    return time.time()


def _num(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float('inf'), float('-inf')):
        return None
    return number


def _safe_name(symbol: str) -> str:
    text = re.sub(r'[^\w\u4e00-\u9fff.-]+', '_', str(symbol or 'book'))
    return text.strip('_') or 'book'


def _stamp_of(value: Any, default: float) -> int:
    number = _num(value)
    if number is None or number <= 0:
        return int(default)
    if number > 1e14:
        number /= 1_000_000_000
    elif number > 1e11:
        number /= 1000.0
    return int(number)


def _day_of(stamp: int) -> str:
    try:
        return time.strftime('%Y%m%d', time.localtime(int(stamp)))
    except Exception:                                            # noqa: BLE001
        return time.strftime('%Y%m%d')


def _iso_of(stamp: int) -> str:
    try:
        return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(int(stamp)))
    except Exception:                                            # noqa: BLE001
        return ''


def _levels_from_rows(rows: Any, limit: int = 5) -> list[list[float]]:
    out: list[list[float]] = []
    for row in rows or []:
        if isinstance(row, dict):
            price = _num(row.get('price'))
            volume = _num(row.get('volume'))
        elif isinstance(row, (list, tuple)) and len(row) >= 2:
            price = _num(row[0])
            volume = _num(row[1])
        else:
            continue
        if price is None or price <= 0:
            continue
        out.append([round(float(price), 8),
                    round(max(0.0, float(volume or 0.0)), 6)])
        if len(out) >= limit:
            break
    return out


def normalize_snapshot(row: Any) -> dict[str, Any] | None:
    if not isinstance(row, dict):
        return None
    stamp = _stamp_of(row.get('stamp') or row.get('time'), _now())
    asks = _levels_from_rows(row.get('asks'))
    bids = _levels_from_rows(row.get('bids'))
    if not asks and not bids:
        return None
    return {
        'stamp': int(stamp),
        'datetime': str(row.get('datetime') or '') or _iso_of(stamp),
        'asks': asks,
        'bids': bids,
    }


def _snapshot_key(row: dict[str, Any]) -> str:
    return json.dumps(
        [row.get('stamp'), row.get('asks'), row.get('bids')],
        ensure_ascii=False, separators=(',', ':'))


class BookStore:
    """多档盘口 JSONL 存储（按合约 + 交易日分区，去重）✓"""

    MAX_SEEN_FILES = 8

    def __init__(self, folder: str = ''):
        self.folder = str(folder or '') or self.default_folder()
        self._lock = threading.RLock()
        self._seen: dict[str, set[str]] = {}
        self._error = ''

    @staticmethod
    def default_folder() -> str:
        try:
            from .datahub import datas_dir
            base = datas_dir()
        except Exception:                                        # noqa: BLE001
            base = os.path.join(os.path.expanduser('~'), '.minibt', 'datas')
        folder = os.path.join(base, 'books')
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError:
            ...
        return folder

    def symbol_folder(self, symbol: str) -> str:
        return os.path.join(self.folder, _safe_name(symbol))

    def path_for(self, symbol: str, day: str) -> str:
        day = str(day or '').replace('-', '') or time.strftime('%Y%m%d')
        return os.path.join(self.symbol_folder(symbol), f'{day}.jsonl')

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {'folder': self.folder,
                    'files_cached': len(self._seen),
                    'error': self._error}

    def _seen_for(self, path: str) -> set[str]:
        seen = self._seen.get(path)
        if seen is not None:
            return seen
        seen = set()
        if os.path.isfile(path):
            try:
                with open(path, 'r', encoding='utf-8', errors='replace') as fh:
                    for line in fh:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            item = json.loads(line)
                        except ValueError:
                            continue
                        if isinstance(item, dict):
                            seen.add(_snapshot_key(item))
            except OSError:
                ...
        self._seen[path] = seen
        if len(self._seen) > self.MAX_SEEN_FILES:
            oldest = next(iter(self._seen))
            if oldest != path:
                self._seen.pop(oldest, None)
        return seen

    def append(self, symbol: str, snapshots: list[Any], *,
               now: float | None = None) -> int:
        symbol = str(symbol or '')
        if not symbol or not snapshots:
            return 0
        default = _now() if now is None else float(now)
        grouped: dict[str, list[dict[str, Any]]] = {}
        for raw in snapshots:
            row = normalize_snapshot(raw)
            if row is None:
                continue
            if not raw.get('stamp') and not raw.get('time'):
                row['stamp'] = int(default)
                row['datetime'] = row.get('datetime') or _iso_of(row['stamp'])
            grouped.setdefault(_day_of(int(row['stamp'])), []).append(row)
        if not grouped:
            return 0
        written = 0
        with self._lock:
            for day in sorted(grouped):
                items = sorted(grouped[day], key=lambda item: item['stamp'])
                path = self.path_for(symbol, day)
                try:
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    seen = self._seen_for(path)
                    fresh = []
                    for row in items:
                        key = _snapshot_key(row)
                        if key in seen:
                            continue
                        seen.add(key)
                        fresh.append(row)
                    if not fresh:
                        continue
                    with open(path, 'a', encoding='utf-8') as handle:
                        for row in fresh:
                            handle.write(json.dumps(row, ensure_ascii=False,
                                                    separators=(',', ':'))
                                         + '\n')
                        handle.flush()
                    written += len(fresh)
                except Exception as error:                       # noqa: BLE001
                    self._error = repr(error)
        return written

    def days(self, symbol: str) -> list[str]:
        folder = self.symbol_folder(symbol)
        if not os.path.isdir(folder):
            return []
        out = []
        for name in os.listdir(folder):
            if name.endswith('.jsonl'):
                day = name[:-6]
                if day.isdigit():
                    out.append(day)
        return sorted(out)

    def _read_day(self, symbol: str, day: str) -> list[dict[str, Any]]:
        path = self.path_for(symbol, day)
        if not os.path.isfile(path):
            return []
        rows: list[dict[str, Any]] = []
        try:
            with open(path, 'r', encoding='utf-8', errors='replace') as handle:
                for line in handle:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(row, dict):
                        rows.append(row)
        except OSError:
            return []
        return rows

    def query(self, symbol: str, day: str = '', *, start: int = 0,
              end: int = 0, limit: int = 0) -> list[dict[str, Any]]:
        symbol = str(symbol or '')
        if not symbol:
            return []
        day = str(day or '').replace('-', '')
        days = [day] if day else self.days(symbol)
        rows: list[dict[str, Any]] = []
        for item in days:
            rows.extend(self._read_day(symbol, item))
        if start:
            rows = [row for row in rows
                    if int(row.get('stamp') or 0) >= int(start)]
        if end:
            rows = [row for row in rows
                    if int(row.get('stamp') or 0) <= int(end)]
        rows.sort(key=lambda row: int(row.get('stamp') or 0))
        if limit and limit > 0:
            rows = rows[-int(limit):]
        return rows


def aggregate_book_liquidity(snapshots: list[Any],
                             bar_stamps: list[int], *,
                             bins: int = 48,
                             max_rows: int = 240) -> dict[str, Any] | None:
    """多档盘口快照 → 时间 × 价格 流动性矩阵（总 / 买 / 卖）✓"""
    stamps = [int(value) for value in (bar_stamps or [])
              if int(value or 0) > 0]
    if not stamps or not snapshots:
        return None
    prepared: list[tuple[int, dict[str, Any]]] = []
    for raw in snapshots:
        row = normalize_snapshot(raw)
        if row is None:
            continue
        if raw is not row and isinstance(raw, dict) and raw.get('stamp'):
            # 保留原始 stamp（可能是毫秒 / 纳秒字符串）→ 统一转秒
            row['stamp'] = _stamp_of(raw.get('stamp'), row.get('stamp'))
        prepared.append((int(row['stamp']), row))
    if not prepared:
        return None
    prepared.sort(key=lambda pair: pair[0])
    points: list[tuple[int, float, float, str]] = []
    for stamp, row in prepared:
        index = bisect.bisect_right(stamps, stamp) - 1
        if index < 0:
            continue
        if index >= len(stamps):
            index = len(stamps) - 1
        for side, levels in (('bid', row.get('bids') or []),
                             ('ask', row.get('asks') or [])):
            for level in levels:
                if not isinstance(level, (list, tuple)) or len(level) < 2:
                    continue
                price = _num(level[0])
                volume = _num(level[1])
                if price is None or price <= 0:
                    continue
                weight = float(volume) if volume is not None and volume > 0 \
                    else 1.0
                points.append((index, float(price), weight, side))
    if not points:
        return None
    prices = [point[1] for point in points]
    lo = min(prices)
    hi = max(prices)
    if hi <= lo:
        hi = lo + 0.01
    count = max(4, min(64, int(bins or 48)))
    width = (hi - lo) / count
    active = sorted({point[0] for point in points})
    first = active[0]
    last = active[-1]
    if max_rows and last - first + 1 > int(max_rows):
        first = last - int(max_rows) + 1
    rows = last - first + 1
    total = [[0.0] * count for _ in range(rows)]
    bid = [[0.0] * count for _ in range(rows)]
    ask = [[0.0] * count for _ in range(rows)]
    for index, price, weight, side in points:
        if index < first or index > last:
            continue
        bucket = int((price - lo) / width)
        if bucket < 0:
            bucket = 0
        if bucket >= count:
            bucket = count - 1
        row_index = index - first
        total[row_index][bucket] += weight
        (bid if side == 'bid' else ask)[row_index][bucket] += weight
    times = stamps[first:last + 1]
    total_sum = sum(sum(row) for row in total)
    return {
        'source': 'books',
        'times': times,
        'matrix': [[round(float(value), 6) for value in row]
                   for row in total],
        'bid_matrix': [[round(float(value), 6) for value in row]
                       for row in bid],
        'ask_matrix': [[round(float(value), 6) for value in row]
                       for row in ask],
        'lo': round(float(lo), 8),
        'hi': round(float(hi), 8),
        'bins': count,
        'samples': len(points),
        'total': round(float(total_sum), 6),
    }
