"""M5 Phase B：逐笔 / 盘口按天分区落盘 + Footprint 聚合。

设计取舍：
* 逐笔文件按**合约目录 + 交易日**分区：
  ``<datahub.datas_dir()>/ticks/<safe_symbol>/<YYYYMMDD>.csv``；
  字段固定 ``stamp,datetime,price,volume,direction,bid1,ask1``，
  先写盘后读回、不依赖数据库；
* 同一合约同一天按 ``(stamp, price, volume, direction)`` 去重，重复拉取
  同一段分笔不会把文件写爆；
* Footprint 是**纯函数**（不依赖 desk 实例）：按 K 线时间桶聚合买卖量，
  计算每根 K 线的价位分布、POC、买卖失衡与连续不平衡（stacked）；
* 没有逐笔数据时返回 ``available=False``，前端自动回退普通 K 线
  （不伪造数据）。
"""
from __future__ import annotations

import bisect
import csv
import os
import re
import threading
import time
from typing import Any

from . import orderflow as _orderflow

#: 落盘字段（顺序固定 = CSV 列顺序）
TICK_FIELDS = (
    'stamp', 'datetime', 'price', 'volume', 'direction', 'bid1', 'ask1',
)

#: 默认 K 线时间桶（秒）
DEFAULT_BAR_SECONDS = 60
#: 默认失衡倍数（买卖量相差 >= ratio 倍）
DEFAULT_IMBALANCE_RATIO = 3.0
#: 默认连续不平衡档数
DEFAULT_MIN_IMBALANCE_RUN = 2

FOOTPRINT_REASON = '缺少逐笔成交数据（Footprint 回退普通 K 线）'
NO_DATA_REASON = '没有逐笔成交数据'


def _safe_name(symbol: str) -> str:
    text = re.sub(r'[^\w\u4e00-\u9fff.-]+', '_', str(symbol or 'tick'))
    return text.strip('_') or 'tick'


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


def _num(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float('inf'), float('-inf')):
        return None
    return number


def normalize_tick(row: Any) -> dict[str, Any] | None:
    """把任意 tick 行整理成落盘字段（需要 stamp > 0 与有效价格）✓"""
    if not isinstance(row, dict):
        return None
    stamp = _orderflow._tick_stamp(row)
    if stamp <= 0:
        return None
    price = _num(row.get('price'))
    if price is None:
        price = _num(row.get('last_price'))
    if price is None or price <= 0:
        return None
    volume = _num(row.get('volume'))
    if volume is None or volume < 0:
        volume = 0.0
    direction = str(row.get('direction') or row.get('side') or '').strip()
    bid = _num(row.get('bid1'))
    if bid is None:
        bid = _num(row.get('bid_price1'))
    ask = _num(row.get('ask1'))
    if ask is None:
        ask = _num(row.get('ask_price1'))
    return {
        'stamp': int(stamp),
        'datetime': str(row.get('datetime') or '') or _iso_of(stamp),
        'price': round(price, 8),
        'volume': round(volume, 8),
        'direction': direction,
        'bid1': round(bid, 8) if bid is not None else '',
        'ask1': round(ask, 8) if ask is not None else '',
    }


def _tick_key(row: dict[str, Any]) -> tuple:
    return (
        int(row.get('stamp') or 0),
        round(float(row.get('price') or 0), 8),
        round(float(row.get('volume') or 0), 8),
        str(row.get('direction') or ''),
    )


# ---------------------------------------------------------------- 落盘
class TickStore:
    """逐笔 CSV 存储：按合约 + 交易日分区，同一天去重 ✓"""

    MAX_SEEN_FILES = 16

    def __init__(self, folder: str = ''):
        self.folder = str(folder or '') or self.default_folder()
        self._lock = threading.RLock()
        self._seen: dict[str, set[tuple]] = {}
        self._error = ''

    @staticmethod
    def default_folder() -> str:
        try:
            from .datahub import datas_dir
            base = datas_dir()
        except Exception:                                        # noqa: BLE001
            base = os.path.join(os.path.expanduser('~'), '.minibt', 'datas')
        folder = os.path.join(base, 'ticks')
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError:
            ...
        return folder

    def symbol_folder(self, symbol: str) -> str:
        return os.path.join(self.folder, _safe_name(symbol))

    def path_for(self, symbol: str, day: str) -> str:
        day = str(day or '').replace('-', '') or time.strftime('%Y%m%d')
        return os.path.join(self.symbol_folder(symbol), f'{day}.csv')

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                'folder': self.folder,
                'files_cached': len(self._seen),
                'error': self._error,
            }

    def _seen_for(self, path: str) -> set[tuple]:
        seen = self._seen.get(path)
        if seen is not None:
            return seen
        seen = set()
        if os.path.isfile(path):
            try:
                with open(path, 'r', newline='', encoding='utf-8') as handle:
                    reader = csv.DictReader(handle)
                    for row in reader:
                        try:
                            key = (
                                int(float(row.get('stamp') or 0)),
                                round(float(row.get('price') or 0), 8),
                                round(float(row.get('volume') or 0), 8),
                                str(row.get('direction') or ''),
                            )
                        except (TypeError, ValueError):
                            continue
                        seen.add(key)
            except OSError:
                ...
        self._seen[path] = seen
        if len(self._seen) > self.MAX_SEEN_FILES:
            oldest = next(iter(self._seen))
            if oldest != path:
                self._seen.pop(oldest, None)
        return seen

    def append(self, symbol: str, rows: list[Any]) -> int:
        """写入一批逐笔（无效 / 重复行跳过；返回实际写入条数）✓"""
        symbol = str(symbol or '')
        if not symbol or not rows:
            return 0
        grouped: dict[str, list[dict[str, Any]]] = {}
        for raw in rows:
            row = normalize_tick(raw)
            if row is None:
                continue
            grouped.setdefault(_day_of(row['stamp']), []).append(row)
        if not grouped:
            return 0
        written = 0
        with self._lock:
            for day in sorted(grouped):
                items = sorted(grouped[day], key=lambda item: item['stamp'])
                path = self.path_for(symbol, day)
                try:
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    new = not os.path.isfile(path) or os.path.getsize(path) == 0
                    seen = self._seen_for(path)
                    fresh = []
                    for row in items:
                        key = _tick_key(row)
                        if key in seen:
                            continue
                        seen.add(key)
                        fresh.append(row)
                    if not fresh and not new:
                        continue
                    with open(path, 'a', newline='', encoding='utf-8') as handle:
                        writer = csv.writer(handle)
                        if new:
                            writer.writerow(TICK_FIELDS)
                        for row in fresh:
                            writer.writerow([row.get(field, '')
                                             for field in TICK_FIELDS])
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
            if not name.endswith('.csv'):
                continue
            day = name[:-4]
            if day.isdigit():
                out.append(day)
        return sorted(out)

    def _read_day(self, symbol: str, day: str) -> list[dict[str, Any]]:
        path = self.path_for(symbol, day)
        if not os.path.isfile(path):
            return []
        rows: list[dict[str, Any]] = []
        try:
            with open(path, 'r', newline='', encoding='utf-8') as handle:
                reader = csv.DictReader(handle)
                for row in reader:
                    stamp = _num(row.get('stamp'))
                    price = _num(row.get('price'))
                    if stamp is None or stamp <= 0 or price is None:
                        continue
                    volume = _num(row.get('volume'))
                    bid = _num(row.get('bid1'))
                    ask = _num(row.get('ask1'))
                    rows.append({
                        'stamp': int(stamp),
                        'datetime': str(row.get('datetime') or ''),
                        'price': price,
                        'volume': volume if volume is not None else 0.0,
                        'direction': str(row.get('direction') or ''),
                        'bid1': bid if bid is not None else None,
                        'ask1': ask if ask is not None else None,
                    })
        except OSError:
            return []
        return rows

    def query(self, symbol: str, day: str = '', *, start: int = 0,
              end: int = 0, limit: int = 0) -> list[dict[str, Any]]:
        """读回逐笔（按时间升序；limit>0 取最后 limit 条）✓"""
        symbol = str(symbol or '')
        if not symbol:
            return []
        day = str(day or '').replace('-', '')
        days = [day] if day else self.days(symbol)
        rows: list[dict[str, Any]] = []
        for item in days:
            rows.extend(self._read_day(symbol, item))
        if start:
            rows = [row for row in rows if row['stamp'] >= int(start)]
        if end:
            rows = [row for row in rows if row['stamp'] <= int(end)]
        rows.sort(key=lambda row: row['stamp'])
        if limit and limit > 0:
            rows = rows[-int(limit):]
        return rows


class TickRecorder:
    """逐笔录制器（与报价录制器分开：这里写的是逐笔 tick / 盘口）✓"""

    def __init__(self, folder: str = ''):
        self.store = TickStore(folder)
        self._lock = threading.RLock()
        self._running = False
        self._symbols: set[str] = set()
        self._rows = 0
        self._started = 0.0
        self._error = ''

    @property
    def running(self) -> bool:
        return self._running

    def start(self, symbols: Any = None) -> dict[str, Any]:
        with self._lock:
            if isinstance(symbols, str):
                symbols = [item.strip() for item in
                           symbols.replace('，', ',').split(',')
                           if item.strip()]
            self._symbols = {str(item) for item in (symbols or [])
                             if str(item)}
            self._rows = 0
            self._started = time.time()
            self._error = ''
            self._running = True
            return self.status()

    def stop(self) -> dict[str, Any]:
        with self._lock:
            self._running = False
            return self.status()

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                'running': self._running,
                'symbols': len(self._symbols),
                'rows': int(self._rows),
                'since': self._started,
                'folder': self.store.folder,
                'error': self._error,
            }

    def accepts(self, symbol: str) -> bool:
        symbol = str(symbol or '')
        if not symbol:
            return False
        with self._lock:
            if not self._running:
                return False
            return not self._symbols or symbol in self._symbols

    def target_symbols(self, fallback: list[str] | None = None) -> list[str]:
        with self._lock:
            if self._symbols:
                return sorted(self._symbols)
        return [str(item) for item in (fallback or []) if str(item)]

    def capture(self, symbol: str, rows: list[Any]) -> int:
        if not self.accepts(symbol):
            return 0
        try:
            written = self.store.append(symbol, rows)
        except Exception as error:                               # noqa: BLE001
            with self._lock:
                self._error = repr(error)
            return 0
        if written:
            with self._lock:
                self._rows += written
        return written


# ---------------------------------------------------------------- Footprint
def infer_price_step(prices: list[float], price_step: float = 0.0) -> float:
    step = _num(price_step)
    if step is not None and step > 0:
        return float(step)
    unique = sorted({round(float(price), 8) for price in prices or []
                     if _num(price) is not None and float(price) > 0})
    if len(unique) >= 2:
        diffs = [b - a for a, b in zip(unique, unique[1:])
                 if b - a > 1e-12]
        if diffs:
            return float(min(diffs))
    return 0.01


def _level_price(price: float, step: float) -> float:
    if step <= 0:
        return round(price, 8)
    return round(round(price / step) * step, 8)


def footprint_bars(ticks: list[Any], *, bar_stamps: list[int] | None = None,
                   bar_seconds: int = DEFAULT_BAR_SECONDS,
                   price_step: float = 0.0,
                   imbalance_ratio: float = DEFAULT_IMBALANCE_RATIO,
                   min_imbalance_run: int = DEFAULT_MIN_IMBALANCE_RUN,
                   max_bars: int = 0) -> list[dict[str, Any]]:
    """逐笔 → Footprint 柱（按 K 线时间桶聚合）✓

    每根柱：
    ``time/open/high/low/close/volume/buy/sell/delta/poc/levels/
    stacked_buy/stacked_sell``；
    ``levels`` 按价格从高到低：``price/buy/sell/delta/total/imbalance``。
    """
    prepared: list[tuple[int, float, float, str]] = []
    previous_price: float | None = None
    raw_ticks = sorted(
        (item for item in (ticks or []) if _orderflow._tick_stamp(item) > 0),
        key=lambda item: _orderflow._tick_stamp(item))
    for item in raw_ticks:
        stamp = _orderflow._tick_stamp(item)
        price = _num(_orderflow._get(item, 'price'))
        if price is None:
            price = _num(_orderflow._get(item, 'last_price'))
        if price is None or price <= 0:
            continue
        side = _orderflow.tick_side(
            item, price=price, previous_price=previous_price)
        previous_price = price
        volume = _orderflow._tick_volume(item)
        if volume < 0:
            volume = 0.0
        prepared.append((int(stamp), float(price), float(volume), side))
    if not prepared:
        return []

    step = infer_price_step([row[1] for row in prepared], price_step)
    ratio = max(1.0, float(_num(imbalance_ratio) or DEFAULT_IMBALANCE_RATIO))
    min_run = max(1, int(min_imbalance_run or DEFAULT_MIN_IMBALANCE_RUN))
    seconds = max(1, int(bar_seconds or DEFAULT_BAR_SECONDS))

    stamps: list[int] = []
    if bar_stamps:
        stamps = sorted({int(value) for value in bar_stamps
                         if int(value or 0) > 0})
    buckets: dict[int, list[tuple[int, float, float, str]]] = {}
    for row in prepared:
        stamp = row[0]
        if stamps:
            index = bisect.bisect_right(stamps, stamp) - 1
            if index < 0:
                continue
            bucket = stamps[index]
        else:
            bucket = stamp - (stamp % seconds)
        buckets.setdefault(bucket, []).append(row)

    bars: list[dict[str, Any]] = []
    for bucket in sorted(buckets):
        rows = buckets[bucket]
        if not rows:
            continue
        levels_map: dict[float, list[float]] = {}
        buy_total = 0.0
        sell_total = 0.0
        volume_total = 0.0
        prices: list[float] = []
        for _stamp, price, volume, side in rows:
            prices.append(price)
            volume_total += volume
            level = _level_price(price, step)
            pair = levels_map.setdefault(level, [0.0, 0.0])
            if side == 'buy':
                pair[0] += volume
                buy_total += volume
            elif side == 'sell':
                pair[1] += volume
                sell_total += volume
        levels: list[dict[str, Any]] = []
        for level in sorted(levels_map, reverse=True):
            buy, sell = levels_map[level]
            total = buy + sell
            delta = buy - sell
            imbalance = ''
            if total > 0:
                if buy > 0 and buy >= sell * ratio:
                    imbalance = 'buy'
                elif sell > 0 and sell >= buy * ratio:
                    imbalance = 'sell'
            levels.append({
                'price': round(level, 8),
                'buy': round(buy, 6),
                'sell': round(sell, 6),
                'delta': round(delta, 6),
                'total': round(total, 6),
                'imbalance': imbalance,
            })
        poc = None
        best_total = -1.0
        for level in levels:
            total = float(level['total'])
            if total > best_total:
                best_total = total
                poc = level['price']
        run_buy = 0
        run_sell = 0
        max_buy = 0
        max_sell = 0
        for level in levels:
            side = level['imbalance']
            if side == 'buy':
                run_buy += 1
                run_sell = 0
                max_buy = max(max_buy, run_buy)
            elif side == 'sell':
                run_sell += 1
                run_buy = 0
                max_sell = max(max_sell, run_sell)
            else:
                run_buy = 0
                run_sell = 0
        first_price = prices[0]
        close_price = prices[-1]
        bars.append({
            'time': int(bucket),
            'open': round(first_price, 8),
            'high': round(max(prices), 8),
            'low': round(min(prices), 8),
            'close': round(close_price, 8),
            'volume': round(volume_total, 6),
            'buy': round(buy_total, 6),
            'sell': round(sell_total, 6),
            'delta': round(buy_total - sell_total, 6),
            'poc': poc,
            'levels': levels,
            'stacked_buy': max_buy >= min_run,
            'stacked_sell': max_sell >= min_run,
            'buy_imbalance_levels': max_buy,
            'sell_imbalance_levels': max_sell,
            'imbalance_ratio': ratio,
            'min_imbalance_run': min_run,
            'buy_ticks': sum(1 for row in rows if row[3] == 'buy'),
            'sell_ticks': sum(1 for row in rows if row[3] == 'sell'),
            'ticks': len(rows),
        })
    if max_bars and max_bars > 0:
        bars = bars[-int(max_bars):]
    return bars


def build_footprint(symbol: str, frame=None, ticks: list[Any] | None = None,
                    *, bar_seconds: int = DEFAULT_BAR_SECONDS,
                    price_step: float = 0.0,
                    imbalance_ratio: float = DEFAULT_IMBALANCE_RATIO,
                    min_imbalance_run: int = DEFAULT_MIN_IMBALANCE_RUN,
                    limit: int = 0,
                    max_bars: int = 0) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """返回 (bars, meta)；没有逐笔数据时 bars=[] 且 ``available=False`` ✓"""
    symbols = str(symbol or '')
    rows = list(ticks or [])
    bar_stamps = _orderflow.frame_stamps(frame) if frame is not None else []
    bars = footprint_bars(
        rows, bar_stamps=bar_stamps or None,
        bar_seconds=bar_seconds, price_step=price_step,
        imbalance_ratio=imbalance_ratio,
        min_imbalance_run=min_imbalance_run, max_bars=max_bars)
    if limit and limit > 0:
        bars = bars[-int(limit):]
    meta: dict[str, Any] = {
        'symbol': symbols,
        'available': bool(bars),
        'bars': len(bars),
        'ticks': len(rows),
        'bar_seconds': max(1, int(bar_seconds or DEFAULT_BAR_SECONDS)),
        'reason': '' if bars else FOOTPRINT_REASON,
    }
    if bars:
        meta['from'] = int(bars[0]['time'])
        meta['to'] = int(bars[-1]['time'])
        steps = sorted({float(level['price']) for bar in bars[-20:]
                        for level in bar.get('levels') or []})
        meta['price_step'] = infer_price_step(steps, price_step)
    return bars, meta
