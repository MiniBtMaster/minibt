"""画线联动预警的几何计算（纯函数，和前端 drawing-alert.ts 同口径 ✓）

支持 Talyx `ALERT_TOOLS` 对应画线：
趋势线 / 射线 / 延长线 / 水平线 / 水平射线 / 平行通道 / 价格通道。
"""
from __future__ import annotations

from typing import Any

DRAWING_ALERT_TYPES = frozenset({
    'TrendLine', 'TrendRay', 'ExtendedLine', 'HorizontalLine',
    'RayLine', 'ParallelChannel', 'PriceChannel', 'VolumeProfile',
})

DRAWING_ALERT_LABELS = {
    'TrendLine': '趋势线',
    'TrendRay': '射线',
    'ExtendedLine': '延长线',
    'HorizontalLine': '水平线',
    'RayLine': '水平射线',
    'ParallelChannel': '平行通道',
    'PriceChannel': '价格通道',
    'VolumeProfile': '成交量分布',
}


def is_drawing_alert_type(value: Any) -> bool:
    return str(value or '') in DRAWING_ALERT_TYPES


def drawing_alert_label(value: Any) -> str:
    key = str(value or '')
    return DRAWING_ALERT_LABELS.get(key, key or '画线')


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and number not in (float('inf'),
                                                           float('-inf')) else None


def drawing_line_price(drawing: dict[str, Any] | None,
                       now_time: float | None = None,
                       now_logical: float | None = None) -> float | None:
    """画线在指定时间 / bar 序号处的价格；无法计算 / 不在有效区间返回 None ✓"""
    if not isinstance(drawing, dict):
        return None
    kind = str(drawing.get('type') or '')
    if not is_drawing_alert_type(kind):
        return None
    raw_points = drawing.get('points') or []
    points = [item for item in raw_points if isinstance(item, dict)]
    if not points:
        return None
    p1 = points[0]
    price1 = _finite(p1.get('price'))
    if price1 is None:
        return None
    if kind in ('HorizontalLine', 'RayLine'):
        return price1
    if len(points) < 2:
        return None
    p2 = points[1]
    price2 = _finite(p2.get('price'))
    if price2 is None:
        return None
    segment = kind in ('TrendLine', 'ParallelChannel', 'PriceChannel')
    is_ray = kind == 'TrendRay'
    eps = 1e-6

    t1 = _finite(p1.get('time'))
    t2 = _finite(p2.get('time'))
    now = _finite(now_time)
    if t1 is not None and t2 is not None and now is not None \
            and abs(t2 - t1) > eps:
        if segment and (now < min(t1, t2) - eps or now > max(t1, t2) + eps):
            return None
        if is_ray:
            direction = t2 - t1
            if (now - t1) * direction < -eps:
                return None
        ratio = (now - t1) / (t2 - t1)
        return price1 + (price2 - price1) * ratio

    l1 = _finite(p1.get('logical'))
    l2 = _finite(p2.get('logical'))
    logical = _finite(now_logical)
    if l1 is not None and l2 is not None and logical is not None \
            and abs(l2 - l1) > eps:
        if segment and (logical < min(l1, l2) - eps
                        or logical > max(l1, l2) + eps):
            return None
        if is_ray:
            direction = l2 - l1
            if (logical - l1) * direction < -eps:
                return None
        ratio = (logical - l1) / (l2 - l1)
        return price1 + (price2 - price1) * ratio
    return None


def dynamic_crossed(cross: str, prev_last: Any, prev_target: Any,
                    last: float, target: float) -> bool:
    """动态目标穿越：目标价（画线）本身移动时也用相对位置判断 ✓"""
    if last != last or target != target:
        return False
    try:
        last_value = float(last)
        target_value = float(target)
    except (TypeError, ValueError):
        return False
    tol = max(1e-9, abs(target_value) * 0.0005)
    has_prev = prev_last is not None and prev_target is not None
    if not has_prev:
        return abs(last_value - target_value) <= tol
    try:
        p = float(prev_last)
        t = float(prev_target)
    except (TypeError, ValueError):
        return False
    if p != p or t != t:
        return False
    before = p - t
    after = last_value - target_value
    if cross == '上穿':
        return before < 0 and after >= 0
    if cross == '下穿':
        return before > 0 and after <= 0
    return before * after <= 0 or abs(after) <= tol


def _num_point_time(point: dict[str, Any]) -> float | None:
    return _finite(point.get('time')) if isinstance(point, dict) else None


def volume_profile_level(drawing: dict[str, Any] | None,
                         bars: list[dict[str, Any]] | None,
                         level: str = 'poc') -> float | None:
    """成交量分布画线的 POC / VAH / VAL 价格（和前端 buildVolumeProfile 同口径 ✓）"""
    if not isinstance(drawing, dict):
        return None
    if str(drawing.get('type') or '') != 'VolumeProfile':
        return None
    points = [item for item in (drawing.get('points') or [])
              if isinstance(item, dict)]
    if len(points) < 2 or not bars:
        return None

    def time_of(point: dict[str, Any], bars_list: list[dict[str, Any]]) -> float | None:
        t = _num_point_time(point)
        if t is not None:
            return t
        index = _finite(point.get('logical'))
        if index is not None:
            i = int(round(index))
            if 0 <= i < len(bars_list):
                return _finite(bars_list[i].get('time'))
        return None

    from_time = time_of(points[0], bars)
    to_time = time_of(points[1], bars)
    if from_time is None or to_time is None:
        return None
    start, end = min(from_time, to_time), max(from_time, to_time)
    ranged = []
    for bar in bars:
        if not isinstance(bar, dict):
            continue
        t = _finite(bar.get('time'))
        if t is None or t < start or t > end:
            continue
        high = _finite(bar.get('high'))
        low = _finite(bar.get('low'))
        if high is None or low is None:
            continue
        ranged.append(bar)
    if not ranged:
        return None
    bottom = min(_finite(b.get('low')) for b in ranged
                 if _finite(b.get('low')) is not None)
    top = max(_finite(b.get('high')) for b in ranged
              if _finite(b.get('high')) is not None)
    if not (top > bottom):
        return bottom
    options = drawing.get('options') if isinstance(drawing.get('options'), dict) else {}
    raw_bins = _finite(options.get('bins'))
    rows = max(1, min(500, int(round(raw_bins if raw_bins is not None else 24))))
    raw_percent = _finite(options.get('valueAreaPercent'))
    percent = max(1.0, min(100.0, raw_percent if raw_percent is not None else 70))
    step = (top - bottom) / rows
    up = [0.0] * rows
    down = [0.0] * rows
    for bar in ranged:
        raw_volume = _finite(bar.get('volume'))
        volume = max(0.0, raw_volume if raw_volume is not None else 0.0)
        if volume <= 0:
            continue
        raw_low = _finite(bar.get('low'))
        raw_high = _finite(bar.get('high'))
        low = raw_low if raw_low is not None else bottom
        high = raw_high if raw_high is not None else top
        first = min(rows - 1, max(0, int((low - bottom) // step)))
        last = min(rows - 1, max(0, int((high - bottom) // step)))
        raw_close = _finite(bar.get('close'))
        raw_open = _finite(bar.get('open'))
        side = up if (raw_close if raw_close is not None else 0) >= (raw_open if raw_open is not None else 0) else down
        span = high - low
        if span <= 0:
            side[first] += volume
            continue
        density = volume / span
        for index in range(first, last + 1):
            edge_low = bottom + index * step
            edge_high = bottom + (index + 1) * step
            overlap = min(high, edge_high) - max(low, edge_low)
            if overlap > 0:
                side[index] += density * overlap
    volumes = [up[i] + down[i] for i in range(rows)]
    total = sum(volumes)
    if not (total > 0):
        return None
    poc = max(range(rows), key=lambda i: volumes[i])
    target = total * percent / 100.0
    left_i = right_i = poc
    inside = volumes[poc]
    while inside < target and (left_i > 0 or right_i < rows - 1):
        below = volumes[left_i - 1] if left_i > 0 else -1.0
        above = volumes[right_i + 1] if right_i < rows - 1 else -1.0
        if above >= below:
            right_i += 1
            inside += above
        else:
            left_i -= 1
            inside += below
    price = lambda row: bottom + row * step  # noqa: E731
    key = str(level or 'poc').lower()
    if key in ('vah', 'value_area_high', 'high'):
        return price(right_i + 1)
    if key in ('val', 'value_area_low', 'low'):
        return price(left_i)
    return price(poc + 0.5)


def _line_price_at(drawing: dict[str, Any], bars: list[dict[str, Any]],
                   index: int) -> float | None:
    kind = str(drawing.get('type') or '')
    raw_points = drawing.get('points') or []
    points = [item for item in raw_points if isinstance(item, dict)]
    prices = [_finite(point.get('price')) for point in points]
    if not prices or prices[0] is None:
        return None
    if kind == 'HorizontalLine' or len(points) == 1:
        return prices[0]
    p1, p2 = points[0], points[1]
    pr1, pr2 = prices[0], prices[1]
    if pr2 is None:
        return pr1
    l1, l2 = _finite(p1.get('logical')), _finite(p2.get('logical'))
    if l1 is not None and l2 is not None:
        if abs(l2 - l1) < 1e-9:
            return pr1
        return pr1 + (pr2 - pr1) * ((index - l1) / (l2 - l1))
    t1, t2 = _finite(p1.get('time')), _finite(p2.get('time'))
    bar = bars[index] if 0 <= index < len(bars) else {}
    stamp = _finite(bar.get('time'))
    if t1 is not None and t2 is not None and stamp is not None:
        if abs(t2 - t1) < 1e-9:
            return pr1
        return pr1 + (pr2 - pr1) * ((stamp - t1) / (t2 - t1))
    return pr1


def event_stats(drawing: dict[str, Any] | None,
                bars: list[dict[str, Any]] | None,
                tolerance_pct: float = 0.001) -> dict[str, Any] | None:
    """O8 画线事件统计：触碰次数 / 距离 / 突破后涨跌幅（与前端同口径）✓"""
    if not isinstance(drawing, dict):
        return None
    rows = [bar for bar in (bars or []) if isinstance(bar, dict)
            and _finite(bar.get('close')) is not None]
    if not rows:
        return None
    tolerance = max(0.0001, float(tolerance_pct or 0.001))
    closes = [_finite(bar.get('close')) for bar in rows]
    touch_count = 0
    touch_volume = 0.0
    total_volume = 0.0
    for index, bar in enumerate(rows):
        price = _line_price_at(drawing, rows, index)
        close = closes[index]
        if price is None or close is None:
            continue
        volume = max(0.0, _finite(bar.get('volume')) or 0.0)
        total_volume += volume
        high = _finite(bar.get('high'))
        low = _finite(bar.get('low'))
        high = high if high is not None else close
        low = low if low is not None else close
        eps = abs(price) * tolerance
        if low - eps <= price <= high + eps:
            touch_count += 1
            touch_volume += volume
    breakouts = up_breakouts = down_breakouts = 0
    moves: dict[int, list[float]] = {5: [], 10: [], 20: []}

    def side_at(index: int) -> int | None:
        price = _line_price_at(drawing, rows, index)
        close = closes[index]
        if price is None or close is None:
            return None
        eps = abs(price) * tolerance * 0.5
        if close > price + eps:
            return 1
        if close < price - eps:
            return -1
        return 0

    previous: int | None = None
    for index in range(len(rows)):
        side = side_at(index)
        if side == 0:
            continue
        if previous is not None and side is not None and side != previous:
            breakouts += 1
            direction = 1 if side > 0 else -1
            if direction > 0:
                up_breakouts += 1
            else:
                down_breakouts += 1
            base = closes[index]
            if base:
                for horizon in (5, 10, 20):
                    future_index = index + horizon
                    if future_index >= len(closes):
                        continue
                    future = closes[future_index]
                    if future is None:
                        continue
                    moves[horizon].append(
                        (future - base) / base * 100 * direction)
        previous = side
    def avg(values: list[float]) -> float | None:
        return (sum(values) / len(values)) if values else None
    last_index = len(rows) - 1
    line_price = _line_price_at(drawing, rows, last_index)
    last_price = closes[last_index]
    distance = (last_price - line_price
                if line_price is not None and last_price is not None else None)
    distance_pct = (distance / abs(line_price) * 100
                    if distance is not None and line_price else None)
    touch_volume_ratio = (
        (touch_volume / touch_count) / (total_volume / len(rows))
        if touch_count and total_volume > 0 else None)

    def fmt(value: float | None) -> str:
        if value is None:
            return '--'
        return f'{value:+.2f}%'
    pieces = [
        f'触碰 {touch_count} 次',
        f'距离 {fmt(distance_pct)}',
        f'突破 {breakouts} 次（上{up_breakouts}/下{down_breakouts}）',
    ]
    follow5, follow10, follow20 = (avg(moves[5]), avg(moves[10]),
                                   avg(moves[20]))
    if follow5 is not None:
        pieces.append(f'后5根 {fmt(follow5)}')
    if follow10 is not None:
        pieces.append(f'后10根 {fmt(follow10)}')
    if touch_volume_ratio is not None:
        pieces.append(f'触碰量能 {touch_volume_ratio:.2f}x')
    return {
        'linePrice': line_price, 'lastPrice': last_price,
        'distance': distance, 'distancePct': distance_pct,
        'touchCount': touch_count,
        'touchVolumeRatio': touch_volume_ratio,
        'breakoutCount': breakouts, 'upBreakouts': up_breakouts,
        'downBreakouts': down_breakouts,
        'followThrough5': follow5, 'followThrough10': follow10,
        'followThrough20': follow20,
        'summary': ' · '.join(pieces),
    }
