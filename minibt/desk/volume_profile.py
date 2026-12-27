"""成交量分布：逐笔 / intrabar 真实价格分布（P3 补齐数据源部分 ✓）

与前端 `buildVolumeProfile` 输出同结构；逐笔价格直接按价格分档累积买/卖量。
"""
from __future__ import annotations

import csv
import datetime as _dt
import math
from typing import Any

from . import orderflow as _orderflow


def _num(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float('inf'), float('-inf')):
        return None
    return number


def build_tick_volume_profile(
    ticks: list[Any] | None,
    from_ts: float | int,
    to_ts: float | int,
    bins: int = 24,
    value_area_percent: float = 70,
) -> dict[str, Any] | None:
    """逐笔成交 → POC / VAH / VAL / 分布（与前端 VolumeProfileResult 同口径）✓"""
    start = min(float(from_ts or 0), float(to_ts or 0))
    end = max(float(from_ts or 0), float(to_ts or 0))
    if not (end > 0):
        return None
    rows: list[tuple[int, float, float, str]] = []
    previous_price: float | None = None
    ordered = sorted(
        (item for item in (ticks or [])
         if _orderflow._tick_stamp(item) > 0),
        key=lambda item: _orderflow._tick_stamp(item))
    for item in ordered:
        stamp = _orderflow._tick_stamp(item)
        if stamp < start or stamp > end:
            continue
        price = _num(_orderflow._get(item, 'price'))
        if price is None:
            price = _num(_orderflow._get(item, 'last_price'))
        if price is None or price <= 0:
            continue
        volume = _orderflow._tick_volume(item)
        if volume < 0:
            volume = 0.0
        side = _orderflow.tick_side(
            item, price=price, previous_price=previous_price)
        if not side:
            side = 'buy' if (previous_price is None
                             or price >= previous_price) else 'sell'
        previous_price = price
        rows.append((int(stamp), float(price), float(volume), side))
    if not rows:
        return None
    rows.sort(key=lambda row: row[0])
    bottom = min(row[1] for row in rows)
    top = max(row[1] for row in rows)
    total_all = sum(row[2] for row in rows)
    if not (total_all > 0):
        return None
    rows_count = max(1, min(500, int(round(_num(bins) or 24))))
    percent = max(1.0, min(100.0, _num(value_area_percent) or 70))
    up = [0.0] * rows_count
    down = [0.0] * rows_count
    if not (top > bottom):
        for _stamp, price, volume, side in rows:
            if volume <= 0:
                continue
            if side == 'buy':
                up[0] += volume
            else:
                down[0] += volume
        total = up[0] + down[0]
        if not (total > 0):
            return None
        return {
            'bins': [{'low': bottom, 'high': top, 'volume': total,
                      'upVolume': up[0], 'downVolume': down[0]}],
            'bottom': bottom, 'top': top, 'step': 0,
            'peakVolume': total, 'totalVolume': total,
            'pocIndex': 0, 'pocPrice': bottom,
            'valueAreaFrom': 0, 'valueAreaTo': 0,
            'valueAreaLow': bottom, 'valueAreaHigh': top,
            'barCount': len(rows), 'tickCount': len(rows),
            'source': 'ticks',
        }
    step = (top - bottom) / rows_count
    for _stamp, price, volume, side in rows:
        if volume <= 0:
            continue
        index = int((price - bottom) / step)
        index = min(rows_count - 1, max(0, index))
        if side == 'buy':
            up[index] += volume
        else:
            down[index] += volume
    volumes = [up[i] + down[i] for i in range(rows_count)]
    total = sum(volumes)
    if not (total > 0):
        return None
    poc_index = max(range(rows_count), key=lambda i: volumes[i])
    target = total * percent / 100.0
    left_i = right_i = poc_index
    inside = volumes[poc_index]
    while inside < target and (left_i > 0 or right_i < rows_count - 1):
        below = volumes[left_i - 1] if left_i > 0 else -1.0
        above = volumes[right_i + 1] if right_i < rows_count - 1 else -1.0
        if above >= below:
            right_i += 1
            inside += above
        else:
            left_i -= 1
            inside += below
    price_at = lambda row: bottom + row * step  # noqa: E731
    return {
        'bins': [
            {
                'low': price_at(index),
                'high': price_at(index + 1),
                'volume': volumes[index],
                'upVolume': up[index],
                'downVolume': down[index],
            }
            for index in range(rows_count)
        ],
        'bottom': bottom, 'top': top, 'step': step,
        'peakVolume': volumes[poc_index], 'totalVolume': total,
        'pocIndex': poc_index,
        'pocPrice': price_at(poc_index + 0.5),
        'valueAreaFrom': left_i, 'valueAreaTo': right_i,
        'valueAreaLow': price_at(left_i),
        'valueAreaHigh': price_at(right_i + 1),
        'barCount': len(rows), 'tickCount': len(rows),
        'source': 'ticks',
    }


def _parse_stamp_value(raw: Any) -> int | None:
    """时间戳解析：秒 / 毫秒 / 常见日期字符串 ✓"""
    text = str(raw if raw is not None else '').strip().strip('"').strip("'")
    if not text:
        return None
    number = _num(text)
    if number is not None:
        value = float(number)
        if value <= 0:
            return None
        if value > 1e12:
            value /= 1000.0
        elif value > 1e11:
            value /= 1000.0
        return int(value)
    normalized = text.replace('/', '-').replace('T', ' ')
    if normalized.endswith('Z'):
        normalized = normalized[:-1] + '+00:00'
    for fmt in ('%Y-%m-%d %H:%M:%S.%f', '%Y-%m-%d %H:%M:%S',
                '%Y-%m-%d %H:%M', '%Y-%m-%d',
                '%Y%m%d%H%M%S', '%Y%m%d'):
        try:
            parsed = _dt.datetime.strptime(normalized, fmt)
        except ValueError:
            continue
        return int(parsed.timestamp())
    try:
        parsed = _dt.datetime.fromisoformat(normalized)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=_dt.timezone.utc)
        return int(parsed.timestamp())
    except ValueError:
        return None


def _parse_side_value(raw: Any) -> str:
    text = str(raw if raw is not None else '').strip().lower()
    if not text:
        return ''
    if text in ('buy', 'b', 'bid', 'long', '1', '多', '买', '买盘', 'up'):
        return 'BUY'
    if text in ('sell', 's', 'ask', 'short', '-1', '空', '卖', '卖盘', 'down'):
        return 'SELL'
    return ''


def parse_tick_csv(text: str) -> list[dict[str, Any]]:
    """CSV 逐笔解析：表头 time/stamp/price/volume/direction（兼容别名）✓

    无表头时按 `time,price,volume[,direction]` 读取。时间支持秒/毫秒/ISO。
    """
    source = str(text or '').replace('\ufeff', '').strip()
    if not source:
        return []
    lines = [line for line in source.splitlines() if line.strip()]
    if not lines:
        return []
    sample = lines[0]
    delimiter = ',' if ',' in sample else (
        ';' if ';' in sample else ('\t' if '\t' in sample else ','))
    try:
        rows = list(csv.reader(lines, delimiter=delimiter))
    except Exception:                                            # noqa: BLE001
        return []
    if not rows:
        return []
    first = [str(cell).strip().lower() for cell in rows[0]]
    aliases = {
        'time': ('stamp', 'time', 'timestamp', 'datetime', 'date', 'ts'),
        'price': ('price', 'last', 'last_price', 'close', 'p'),
        'volume': ('volume', 'vol', 'qty', 'quantity', 'size', 'amount', 'v'),
        'side': ('direction', 'side', 'dir', 'bs', 'buy_sell'),
    }
    def pick(names: tuple[str, ...], pool: list[str]) -> int:
        for name in names:
            if name in pool:
                return pool.index(name)
        return -1
    has_header = any(name in first for names in aliases.values()
                     for name in names)
    if has_header:
        headers = first
        data_rows = rows[1:]
    else:
        headers = ['time', 'price', 'volume', 'direction'][:len(first)]
        data_rows = rows
    time_i = pick(aliases['time'], headers)
    price_i = pick(aliases['price'], headers)
    volume_i = pick(aliases['volume'], headers)
    side_i = pick(aliases['side'], headers)
    if price_i < 0:
        price_i = 1 if len(headers) > 1 else -1
    if time_i < 0:
        time_i = 0 if len(headers) > 1 else -1
    if volume_i < 0:
        volume_i = 2 if len(headers) > 2 else -1
    out: list[dict[str, Any]] = []
    for row in data_rows:
        if not row:
            continue
        def cell(index: int) -> Any:
            return row[index] if 0 <= index < len(row) else ''
        stamp = _parse_stamp_value(cell(time_i)) if time_i >= 0 else None
        price = _num(cell(price_i)) if price_i >= 0 else None
        if stamp is None or stamp <= 0 or price is None or price <= 0:
            continue
        volume = _num(cell(volume_i)) if volume_i >= 0 else 0.0
        if volume is None or volume < 0:
            volume = 0.0
        side = _parse_side_value(cell(side_i)) if side_i >= 0 else ''
        out.append({
            'stamp': int(stamp), 'price': float(price),
            'volume': float(volume), 'direction': side,
        })
    out.sort(key=lambda item: item['stamp'])
    return out


def _build_weights_profile(
    entries: list[tuple[float, float, float]],
    bins: int,
    value_area_percent: float,
    extra: dict[str, Any],
) -> dict[str, Any] | None:
    """entries: (price, upVolume, downVolume) → 同口径分布结果 ✓"""
    if not entries:
        return None
    bottom = min(row[0] for row in entries)
    top = max(row[0] for row in entries)
    rows_count = max(1, min(500, int(round(_num(bins) or 24))))
    percent = max(1.0, min(100.0, _num(value_area_percent) or 70))
    up = [0.0] * rows_count
    down = [0.0] * rows_count
    total = sum(row[1] + row[2] for row in entries)
    if not (total > 0):
        return None
    if not (top > bottom):
        for _price, up_v, down_v in entries:
            if up_v <= 0 and down_v <= 0:
                continue
            up[0] += up_v
            down[0] += down_v
        single_total = up[0] + down[0]
        if not (single_total > 0):
            return None
        return {
            'bins': [{'low': bottom, 'high': top, 'volume': single_total,
                      'upVolume': up[0], 'downVolume': down[0]}],
            'bottom': bottom, 'top': top, 'step': 0,
            'peakVolume': single_total, 'totalVolume': single_total,
            'pocIndex': 0, 'pocPrice': bottom,
            'valueAreaFrom': 0, 'valueAreaTo': 0,
            'valueAreaLow': bottom, 'valueAreaHigh': top,
            **extra,
        }
    step = (top - bottom) / rows_count
    for price, up_v, down_v in entries:
        if up_v <= 0 and down_v <= 0:
            continue
        index = int((price - bottom) / step)
        index = min(rows_count - 1, max(0, index))
        up[index] += up_v
        down[index] += down_v
    volumes = [up[i] + down[i] for i in range(rows_count)]
    total = sum(volumes)
    if not (total > 0):
        return None
    poc_index = max(range(rows_count), key=lambda i: volumes[i])
    target = total * percent / 100.0
    left_i = right_i = poc_index
    inside = volumes[poc_index]
    while inside < target and (left_i > 0 or right_i < rows_count - 1):
        below = volumes[left_i - 1] if left_i > 0 else -1.0
        above = volumes[right_i + 1] if right_i < rows_count - 1 else -1.0
        if above >= below:
            right_i += 1
            inside += above
        else:
            left_i -= 1
            inside += below
    price_at = lambda row: bottom + row * step  # noqa: E731
    return {
        'bins': [
            {
                'low': price_at(index),
                'high': price_at(index + 1),
                'volume': volumes[index],
                'upVolume': up[index],
                'downVolume': down[index],
            }
            for index in range(rows_count)
        ],
        'bottom': bottom, 'top': top, 'step': step,
        'peakVolume': volumes[poc_index], 'totalVolume': total,
        'pocIndex': poc_index,
        'pocPrice': price_at(poc_index + 0.5),
        'valueAreaFrom': left_i, 'valueAreaTo': right_i,
        'valueAreaLow': price_at(left_i),
        'valueAreaHigh': price_at(right_i + 1),
        **extra,
    }


def build_bar_volume_profile(
    bars: list[Any] | None,
    from_ts: float | int,
    to_ts: float | int,
    bins: int = 24,
    value_area_percent: float = 70,
) -> dict[str, Any] | None:
    """低周期 K 线兜底：把每根 bar 的成交量按 high-low 均匀摊到价格档（近似）✓"""
    start = min(float(from_ts or 0), float(to_ts or 0))
    end = max(float(from_ts or 0), float(to_ts or 0))
    if not (end > 0):
        return None
    used = 0
    entries: list[tuple[float, float, float]] = []
    for raw in bars or []:
        if not isinstance(raw, dict):
            continue
        stamp = _num(raw.get('time') if raw.get('time') is not None
                     else raw.get('stamp'))
        if stamp is None or stamp < start or stamp > end:
            continue
        high = _num(raw.get('high'))
        low = _num(raw.get('low'))
        close = _num(raw.get('close'))
        open_ = _num(raw.get('open'))
        volume = _num(raw.get('volume'))
        if volume is None or volume <= 0:
            continue
        prices = [v for v in (high, low, close, open_) if v is not None and v > 0]
        if not prices:
            continue
        if high is None:
            high = max(prices)
        if low is None:
            low = min(prices)
        if high < low:
            high, low = low, high
        if open_ is None:
            open_ = low
        if close is None:
            close = high
        used += 1
        span = high - low
        if span <= 1e-12:
            up_ratio = 1.0 if close >= open_ else 0.0
            entries.append((low, volume * up_ratio,
                            volume * (1.0 - up_ratio)))
            continue
        up_ratio = max(0.0, min(1.0, (close - low) / span))
        slices = 8
        mids = [low + span * (index + 0.5) / slices
                for index in range(slices)]
        # B9：按与收盘价距离三角加权（更贴近真实 intrabar 成交密集区）✓
        weights = [1.0 / (1.0 + abs(mid - close) / span * 3.0)
                   for mid in mids]
        weight_sum = sum(weights) or 1.0
        for mid, weight in zip(mids, weights):
            part = volume * (weight / weight_sum)
            entries.append((mid, part * up_ratio,
                            part * (1.0 - up_ratio)))
    if not entries:
        return None
    result = _build_weights_profile(entries, bins, value_area_percent, {
        'barCount': used, 'tickCount': 0, 'source': 'bars',
    })
    return result
