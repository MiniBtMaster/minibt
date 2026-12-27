"""订单流指标 Phase A：CVD / Delta（纯函数，可单独测试）。

数据来源优先级：
1. K 线 frame 自带买卖量列（如 `buy_volume` / `sell_volume`、`taker_buy_volume` + `volume` 等）；
2. 实时逐笔 tick（由 desk 的 `_book_ticks` 提供：每笔带 `stamp` / `price` /
   `volume` / `direction` 或买卖一档）；
3. 都没有 → 明确返回「不可用」表格项（不伪造数据）。

CVD = 累计（买量 − 卖量）；Delta = 单根 K 线的（买量 − 卖量）。
"""
from __future__ import annotations

import bisect
from typing import Any, Callable

import numpy as np
import pandas as pd

KEYS = ('CVD', 'DELTA', 'LIQUIDITY')

CATALOG = [
    {'key': 'CVD', 'label': 'CVD 累计成交量差', 'overlay': False,
     'pane': 'CVD', 'params': []},
    {'key': 'DELTA', 'label': 'Delta 成交量差', 'overlay': False,
     'pane': 'DELTA', 'params': []},
    {'key': 'LIQUIDITY', 'label': 'Liquidity Heatmap 盘口热力',
     'overlay': True, 'pane': 'LIQUIDITY', 'params': []},
]

#: 买卖量列别名（小写比较 ✓）
BUY_COLUMNS = (
    'buy_volume', 'buy_vol', 'taker_buy_volume', 'taker_buy_base_volume',
    'taker_buy', 'up_volume', 'buy_qty', 'buy_lots',
)
SELL_COLUMNS = (
    'sell_volume', 'sell_vol', 'taker_sell_volume', 'taker_sell_base_volume',
    'taker_sell', 'down_volume', 'sell_qty', 'sell_lots',
)

UNAVAILABLE_REASON = (
    '行情源缺少逐笔买卖方向 / 买卖量字段（CVD / Delta 不可用）')
LIQUIDITY_REASON = (
    '缺少逐笔盘口买卖价 / 挂单量（Liquidity Heatmap 不可用）')


def _num(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not np.isfinite(number):
        return None
    return number


def _get(item: Any, key: str, default: Any = None) -> Any:
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def frame_stamps(frame: pd.DataFrame) -> list[int]:
    if frame is None or not isinstance(frame, pd.DataFrame) or frame.empty:
        return []
    if 'datetime' not in frame.columns:
        return []
    from .protocol import frame_seconds
    try:
        return [int(value) for value in frame_seconds(frame['datetime'])]
    except Exception:                                            # noqa: BLE001
        return []


def _column_map(frame: pd.DataFrame) -> dict[str, Any]:
    return {str(name).strip().lower(): name for name in frame.columns}


def frame_orderflow(frame: pd.DataFrame) -> dict[str, Any] | None:
    """从 K 线 frame 的买卖量列计算每根 Delta / CVD；没有则 None ✓"""
    if frame is None or not isinstance(frame, pd.DataFrame) or frame.empty:
        return None
    columns = _column_map(frame)
    buy_col = next((columns[name] for name in BUY_COLUMNS
                    if name in columns), None)
    sell_col = next((columns[name] for name in SELL_COLUMNS
                     if name in columns), None)
    volume_col = columns.get('volume')
    if buy_col is None and sell_col is None:
        return None
    try:
        total = (frame[volume_col].astype(float)
                 if volume_col is not None else None)
        if buy_col is not None and sell_col is not None:
            buy = frame[buy_col].astype(float)
            sell = frame[sell_col].astype(float)
        elif buy_col is not None and total is not None:
            buy = frame[buy_col].astype(float)
            sell = total - buy
        elif sell_col is not None and total is not None:
            sell = frame[sell_col].astype(float)
            buy = total - sell
        else:
            return None
    except Exception:                                            # noqa: BLE001
        return None
    buy_values = buy.fillna(0.0).to_numpy(dtype=float)
    sell_values = sell.fillna(0.0).to_numpy(dtype=float)
    if len(buy_values) == 0:
        return None
    stamps = frame_stamps(frame)
    if len(stamps) != len(buy_values):
        stamps = [0] * len(buy_values)
    delta = buy_values - sell_values
    return {
        'source': 'frame',
        'stamps': stamps,
        'buy': buy_values,
        'sell': sell_values,
        'delta': delta,
        'cvd': np.cumsum(delta),
    }


def tick_side(item: Any, price: Any = None,
              previous_price: Any = None) -> str:
    """单笔方向：显式 direction/side 优先，其次买卖一，再比上一笔价 ✓"""
    for key in ('direction', 'side', 'action', 'signal'):
        text = str(_get(item, key, '') or '').strip().lower()
        if text in ('买', 'buy', 'b', 'long', '多', '多头'):
            return 'buy'
        if text in ('卖', 'sell', 's', 'short', '空', '空头'):
            return 'sell'
    price_value = (_num(price) if price is not None else
                   _num(_get(item, 'price') if _get(item, 'price') is not None
                        else _get(item, 'last_price')))
    if price_value is None:
        return ''
    ask = _num(_get(item, 'ask_price1'))
    bid = _num(_get(item, 'bid_price1'))
    if ask is not None and price_value >= ask:
        return 'buy'
    if bid is not None and price_value <= bid:
        return 'sell'
    prev = _num(previous_price)
    if prev is not None:
        if price_value > prev:
            return 'buy'
        if price_value < prev:
            return 'sell'
    return ''


def _tick_stamp(item: Any) -> int:
    from .protocol import to_seconds
    for key in ('stamp', 'time', 'datetime', 'timestamp', 'at', 'date'):
        value = _get(item, key)
        if value in (None, ''):
            continue
        if key in ('stamp', 'timestamp') and isinstance(
                value, (int, float)) and not isinstance(value, bool):
            number = float(value)
            seconds = (int(number) // 1_000_000_000
                       if number > 1e14 else int(number))
            if seconds > 0:
                return seconds
            continue
        try:
            seconds = int(to_seconds(value))
        except Exception:                                        # noqa: BLE001
            seconds = 0
        if seconds > 0:
            return seconds
    return 0


def _tick_volume(item: Any) -> float:
    for key in ('volume', 'delta_volume', 'trade_volume', 'qty', 'size',
                'what'):
        value = _num(_get(item, key))
        if value is not None and value > 0:
            return value
    return 0.0


def aggregate_ticks(ticks: list[Any],
                    bar_stamps: list[int]) -> dict[str, Any] | None:
    """逐笔成交 → 按 K 线时间桶聚合买卖量 / Delta / CVD ✓"""
    stamps = [int(value) for value in (bar_stamps or []) if int(value or 0) > 0]
    if not stamps or not ticks:
        return None
    prepared: list[tuple[int, Any]] = []
    for item in ticks:
        stamp = _tick_stamp(item)
        if stamp > 0:
            prepared.append((stamp, item))
    if not prepared:
        return None
    prepared.sort(key=lambda row: row[0])
    buy = np.zeros(len(stamps), dtype=float)
    sell = np.zeros(len(stamps), dtype=float)
    used = 0
    unknown = 0
    previous_price: float | None = None
    for stamp, item in prepared:
        price = _get(item, 'price')
        if price is None:
            price = _get(item, 'last_price')
        side = tick_side(item, price=price, previous_price=previous_price)
        if _num(price) is not None:
            previous_price = _num(price)
        volume = _tick_volume(item)
        if side == '' or volume <= 0:
            if side == '' and volume > 0:
                unknown += 1
            continue
        index = bisect.bisect_right(stamps, stamp) - 1
        if index < 0:
            continue
        if index >= len(stamps):
            index = len(stamps) - 1
        if side == 'buy':
            buy[index] += volume
        else:
            sell[index] += volume
        used += 1
    if used <= 0:
        return None
    active = np.nonzero((buy + sell) > 0)[0]
    if len(active) == 0:
        return None
    start = int(active[0])
    last = int(active[-1])
    buy = buy[start:last + 1]
    sell = sell[start:last + 1]
    delta = buy - sell
    return {
        'source': 'ticks',
        'stamps': stamps[start:last + 1],
        'buy': buy,
        'sell': sell,
        'delta': delta,
        'cvd': np.cumsum(delta),
        'ticks_used': int(used),
        'ticks_unknown': int(unknown),
        'bars_total': len(stamps),
        'bars_covered': int(last - start + 1),
    }



def _book_level_points(item: Any) -> list[tuple[float, float]]:
    """从一条逐笔 / 盘口记录里取买卖档位 (price, weight) ✓

    支持 `bid1/ask1`、`bid_price1/ask_price1`、`bid1..bid5` 多档；
    挂单量缺失时按 1 笔样本计（只表示该价位有挂单，不伪造数量）。
    """
    out: list[tuple[float, float]] = []
    for level in range(1, 6):
        for side in ('bid', 'ask'):
            price = None
            for key in (f'{side}{level}', f'{side}_price{level}',
                        f'{side}{level}_price'):
                value = _num(_get(item, key))
                if value is not None and value > 0:
                    price = value
                    break
            if price is None:
                continue
            weight = None
            for key in (f'{side}_volume{level}', f'{side}_vol{level}',
                        f'{side}_size{level}', f'{side}vol{level}'):
                value = _num(_get(item, key))
                if value is not None and value >= 0:
                    weight = value
                    break
            if weight is None or weight <= 0:
                weight = 1.0
            out.append((price, float(weight)))
    return out


def aggregate_liquidity(ticks: list[Any],
                        bar_stamps: list[int], *,
                        bins: int = 48) -> dict[str, Any] | None:
    """逐笔盘口 → 时间 × 价格 流动性热力矩阵 ✓

    每个时间桶内把买卖档位按价格分箱累加挂单量；没有盘口价时返回 None，
    由调用方给出「不可用」提示（不伪造数据）。
    """
    stamps = [int(value) for value in (bar_stamps or [])
              if int(value or 0) > 0]
    if not stamps or not ticks:
        return None
    prepared: list[tuple[int, Any]] = []
    for item in ticks:
        stamp = _tick_stamp(item)
        if stamp > 0:
            prepared.append((stamp, item))
    if not prepared:
        return None
    prepared.sort(key=lambda row: row[0])
    points: list[tuple[int, float, float]] = []
    for stamp, item in prepared:
        levels = _book_level_points(item)
        if not levels:
            continue
        index = bisect.bisect_right(stamps, stamp) - 1
        if index < 0:
            continue
        if index >= len(stamps):
            index = len(stamps) - 1
        for price, weight in levels:
            points.append((index, price, weight))
    if not points:
        return None
    prices = [row[1] for row in points]
    lo = min(prices)
    hi = max(prices)
    if hi <= lo:
        hi = lo + 0.01
    count = max(4, min(128, int(bins or 48)))
    width = (hi - lo) / count
    active = sorted({row[0] for row in points})
    first = active[0]
    last = active[-1]
    matrix = [[0.0] * count for _ in range(last - first + 1)]
    for index, price, weight in points:
        bucket = int((price - lo) / width)
        if bucket < 0:
            bucket = 0
        if bucket >= count:
            bucket = count - 1
        matrix[index - first][bucket] += float(weight)
    times = stamps[first:last + 1]
    total = 0.0
    for row in matrix:
        total += sum(row)
    return {
        'source': 'ticks',
        'stamps': times,
        'times': times,
        'matrix': [[round(float(value), 6) for value in row]
                   for row in matrix],
        'lo': round(float(lo), 8),
        'hi': round(float(hi), 8),
        'bins': count,
        'samples': len(points),
        'total': round(total, 6),
    }


def liquidity_unavailable_item(reason: str = LIQUIDITY_REASON) -> dict[str, Any]:
    return {
        'key': 'LIQUIDITY',
        'label': 'Liquidity Heatmap',
        'overlay': True,
        'kind': 'table',
        'position': 'top-left',
        'color': '#90a4ae',
        'headings': ['指标', '状态'],
        'rows': [['Liquidity Heatmap', '不可用']],
        'data': [],
        'status': 'unavailable',
        'reason': reason,
    }


def compute_orderflow(frame: pd.DataFrame, keys: list[str] | tuple[str, ...],
                      *, ticks: list[Any] | None = None) \
        -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """返回 (state, meta)；state 为 None 表示数据源不可用 ✓"""
    wanted = []
    for key in keys or []:
        name = str(key or '').upper()
        if name in KEYS and name not in wanted:
            wanted.append(name)
    state = frame_orderflow(frame)
    if state is None and ticks:
        state = aggregate_ticks(ticks, frame_stamps(frame))
    if state is None:
        return None, {
            'available': False, 'reason': UNAVAILABLE_REASON,
            'keys': wanted,
        }
    stamps = state.get('stamps') or []
    meta = {
        'available': True,
        'source': state.get('source') or '',
        'keys': wanted,
        'bars': len(stamps),
        'from': int(stamps[0]) if stamps else 0,
        'to': int(stamps[-1]) if stamps else 0,
    }
    for key in ('ticks_used', 'ticks_unknown', 'bars_total', 'bars_covered'):
        if key in state:
            meta[key] = state[key]
    return state, meta


def unavailable_item(keys: list[str] | tuple[str, ...],
                     reason: str = UNAVAILABLE_REASON) -> dict[str, Any]:
    names = [str(key).upper() for key in keys or [] if str(key or '')]
    rows = [[('CVD' if key == 'CVD' else 'Delta'), '不可用']
            for key in names]
    return {
        'key': names[0] if names else 'CVD',
        'label': '订单流',
        'overlay': True,
        'kind': 'table',
        'position': 'top-left',
        'color': '#90a4ae',
        'headings': ['指标', '状态'],
        'rows': rows or [['订单流', '不可用']],
        'data': [],
        'status': 'unavailable',
        'reason': reason,
    }


def build_items(symbol: str, frame: pd.DataFrame,
                keys: list[str] | tuple[str, ...], *,
                tick_provider: Callable[[], list[Any]] | None = None,
                book_provider: Callable[[], list[Any]] | None = None,
                limit: int = 600, tail_rows: int = 0,
                liquidity_bins: int = 48
                ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """按选中的 CVD / DELTA / LIQUIDITY 生成 indicator items ✓"""
    del symbol
    wanted = []
    for key in keys or []:
        name = str(key or '').upper()
        if name in KEYS and name not in wanted:
            wanted.append(name)
    if not wanted:
        return [], {'available': False, 'reason': '未选择订单流指标',
                    'keys': []}
    stamps = frame_stamps(frame)
    ticks_cache: list[Any] | None = None
    ticks_loaded = False

    def load_ticks() -> list[Any]:
        nonlocal ticks_cache, ticks_loaded
        if ticks_loaded:
            return list(ticks_cache or [])
        ticks_loaded = True
        if callable(tick_provider):
            try:
                ticks_cache = list(tick_provider() or [])
            except Exception:                                    # noqa: BLE001
                ticks_cache = []
        else:
            ticks_cache = []
        return list(ticks_cache or [])

    flow_keys = [key for key in wanted if key in ('CVD', 'DELTA')]
    want_liquidity = 'LIQUIDITY' in wanted
    state = frame_orderflow(frame)
    if state is None and flow_keys:
        ticks = load_ticks()
        if ticks:
            state = aggregate_ticks(ticks, stamps)
    items: list[dict[str, Any]] = []
    meta: dict[str, Any] = {
        'available': False, 'source': '', 'keys': wanted,
        'bars': 0, 'from': 0, 'to': 0,
    }
    flow_failed = False
    if flow_keys:
        if state is None:
            flow_failed = True
            items.append(unavailable_item(flow_keys))
            meta = {
                'available': False, 'reason': UNAVAILABLE_REASON,
                'keys': list(flow_keys),
            }
            if not want_liquidity:
                return items, meta
        else:
            f_stamps = state.get('stamps')
            if f_stamps is None:
                f_stamps = []
            buy = state.get('buy')
            sell = state.get('sell')
            delta = state.get('delta')
            cvd = state.get('cvd')
            buy = [] if buy is None else buy
            sell = [] if sell is None else sell
            delta = [] if delta is None else delta
            cvd = [] if cvd is None else cvd
            meta = {
                'available': True,
                'source': state.get('source') or '',
                'keys': list(wanted),
                'bars': len(f_stamps),
                'from': int(f_stamps[0]) if f_stamps else 0,
                'to': int(f_stamps[-1]) if f_stamps else 0,
            }
            for key in ('ticks_used', 'ticks_unknown', 'bars_total',
                        'bars_covered'):
                if key in state:
                    meta[key] = state[key]
            take = int(limit or 0)
        if state is not None:
            for key in flow_keys:
                if key == 'CVD':
                    data = [[int(stamp), round(float(value), 4)]
                            for stamp, value in zip(f_stamps, cvd)
                            if _num(value) is not None]
                    item = {
                        'key': 'CVD', 'label': 'CVD', 'overlay': False,
                        'pane': 'CVD', 'kind': 'line', 'color': '#26a69a',
                        'source': 'CVD', 'data': data,
                    }
                else:
                    data = [[int(stamp), round(float(value), 4)]
                            for stamp, value in zip(f_stamps, delta)
                            if _num(value) is not None]
                    item = {
                        'key': 'DELTA', 'label': 'Delta', 'overlay': False,
                        'pane': 'DELTA', 'kind': 'hist', 'base': 0,
                        'color': '#26a69a', 'upColor': '#26a69a',
                        'downColor': '#ef5350', 'source': 'DELTA',
                        'data': data,
                    }
                if take > 0:
                    item['data'] = item['data'][-take:]
                if int(tail_rows or 0) > 0:
                    item['data'] = item['data'][-int(tail_rows):]
                items.append(item)
    if want_liquidity:
        liq_state = None
        if callable(book_provider):
            try:
                snaps = list(book_provider() or [])
            except Exception:                                    # noqa: BLE001
                snaps = []
            if snaps:
                from . import liquidity as _liquidity
                liq_state = _liquidity.aggregate_book_liquidity(
                    snaps, stamps, bins=liquidity_bins)
        if liq_state is None:
            liq_state = aggregate_liquidity(load_ticks(), stamps,
                                            bins=liquidity_bins)
        if liq_state is None:
            items.append(liquidity_unavailable_item())
            if not flow_keys:
                meta = {'available': False, 'reason': LIQUIDITY_REASON,
                        'keys': ['LIQUIDITY']}
            else:
                meta['liquidity'] = {'available': False,
                                     'reason': LIQUIDITY_REASON}
        else:
            bid_matrix = liq_state.get('bid_matrix') or []
            ask_matrix = liq_state.get('ask_matrix') or []
            item = {
                'key': 'LIQUIDITY', 'label': 'Liquidity Heatmap',
                'overlay': True, 'kind': 'heatmap',
                'source': 'LIQUIDITY', 'color': '#42a5f5',
                'heatTimes': liq_state['times'],
                'heatMatrix': liq_state['matrix'],
                'heatBidMatrix': bid_matrix,
                'heatAskMatrix': ask_matrix,
                'heatLo': liq_state['lo'], 'heatHi': liq_state['hi'],
                'heatBins': liq_state['bins'],
                'heatStyle': {
                    'color': '#42a5f5', 'alpha': 0.55,
                    'buyColor': '#26a69a', 'sellColor': '#ef5350',
                    'split': bool(bid_matrix and ask_matrix),
                },
                'data': [],
            }
            items.append(item)
            liq_source = str(liq_state.get('source') or 'ticks')
            liq_meta = {
                'available': True, 'source': liq_source,
                'times': len(liq_state['times']),
                'bins': liq_state['bins'],
                'samples': liq_state['samples'],
                'lo': liq_state['lo'], 'hi': liq_state['hi'],
            }
            if not flow_keys or flow_failed:
                meta = {
                    'available': True, 'source': liq_source,
                    'keys': list(wanted),
                    'bars': len(liq_state['times']),
                    'from': int(liq_state['times'][0]),
                    'to': int(liq_state['times'][-1]),
                    'liquidity': liq_meta,
                }
                if flow_failed:
                    meta['reason'] = UNAVAILABLE_REASON
            else:
                meta['liquidity'] = liq_meta
    return items, meta


def book_summary(asks: list[dict[str, Any]] | None,
                 bids: list[dict[str, Any]] | None
                 ) -> dict[str, Any]:
    """盘口多档汇总（DOM 梯子用：总量 / 失衡 / 点差）✓"""
    def _levels(rows):
        out = []
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            volume = _num(row.get('volume'))
            price = _num(row.get('price'))
            if volume is None or volume < 0:
                continue
            out.append((price, volume))
        return out

    ask_rows = _levels(asks)
    bid_rows = _levels(bids)
    ask_total = float(sum(volume for _price, volume in ask_rows))
    bid_total = float(sum(volume for _price, volume in bid_rows))
    total = ask_total + bid_total
    imbalance = round((bid_total - ask_total) / total, 6) if total > 0 else None
    ask_one = next((price for price, _volume in ask_rows
                    if price is not None and price > 0), None)
    bid_one = next((price for price, _volume in bid_rows
                    if price is not None and price > 0), None)
    spread = (round(ask_one - bid_one, 8)
              if ask_one is not None and bid_one is not None
              and ask_one >= bid_one else None)
    return {
        'bid_total': round(bid_total, 6),
        'ask_total': round(ask_total, 6),
        'imbalance': imbalance,
        'spread': spread,
        'bid_levels': len(bid_rows),
        'ask_levels': len(ask_rows),
    }
