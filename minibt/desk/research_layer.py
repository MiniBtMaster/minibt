"""研究结果 → 图表只读图层（M4）。

从不可变研究快照（`minibt.lab.snapshots.SnapshotStore`）生成图层补丁，复用
desk 现有的 indicator / marker 绘制能力：

* 权益曲线（副图，含可选基准）
* 回撤曲线（副图，百分比）
* 买卖点（主图 marker，来自快照 `trades` / `signals`）

所有 item 的 key 以 ``rl:`` 开头、``source`` 为 ``research:<version_id>``，
因此后端会把它和普通指标分开处理；快照只读、不触发策略重算。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd

#: 研究图层 key 前缀（`rl:<version_id>:equity` …）
READONLY_PREFIX = 'rl:'
#: 研究图层 item 的 source 前缀（`research:<version_id>`）
SOURCE_PREFIX = 'research:'

BUY_COLOR = '#26a69a'
SELL_COLOR = '#ef5350'
EQUITY_COLOR = '#26a69a'
BENCHMARK_COLOR = '#2196f3'
DRAWDOWN_COLOR = '#ef5350'


def is_research_key(key: Any) -> bool:
    """是不是研究图层的 key / source ✓"""
    text = str(key or '')
    return text.startswith((READONLY_PREFIX, SOURCE_PREFIX))


def snapshot_id_of(entry: dict[str, Any] | None) -> str:
    entry = entry or {}
    return str(entry.get('snapshotId') or entry.get('snapshot_id')
               or entry.get('version_id') or '')


def symbol_matches(expected: str, actual: str) -> bool:
    """快照品种与当前图表合约是否匹配（本地 CSV 名 / 真实合约都认 ✓）"""
    left = str(expected or '').strip()
    right = str(actual or '').strip()
    if not left or not right:
        return True
    try:
        from .strategy_runner import _same_contract, _same_underlying
        return bool(_same_contract(left, right)
                    or _same_underlying(left, right))
    except Exception:                                            # noqa: BLE001
        return (left.upper() == right.upper()
                or left.split('.')[-1].upper() == right.split('.')[-1].upper())


def _seconds(values: Any) -> list[int]:
    from .protocol import to_seconds
    out: list[int] = []
    for value in list(values or []):
        try:
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                number = float(value)
                # 纳秒时间戳（1e18 级别）↔ 已是 unix 秒（1e9 级别）✓
                seconds = (int(number) // 1_000_000_000
                           if number > 1e14 else int(number))
            else:
                seconds = int(to_seconds(value))
        except Exception:                                        # noqa: BLE001
            seconds = 0
        if seconds > 0:
            out.append(seconds)
    return out


def _floats(values: Any) -> list[float]:
    out: list[float] = []
    for value in list(values or []):
        try:
            number = float(value)
        except (TypeError, ValueError):
            number = float('nan')
        if number != number or number in (float('inf'), float('-inf')):
            out.append(float('nan'))
        else:
            out.append(number)
    return out


def _round(value: float, digits: int = 6) -> float | None:
    if value is None or not np.isfinite(value):
        return None
    return round(float(value), digits)


def _pick(*sources: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for source in sources:
        if not isinstance(source, dict):
            continue
        for key in keys:
            value = source.get(key)
            if value not in (None, '', [], {}):
                return value
    return None


def _instrument(record: dict[str, Any], payload: dict[str, Any],
                spec: dict[str, Any], params: dict[str, Any]) -> str:
    value = _pick(payload, spec, params, record,
                  keys=('instrument', 'symbol', 'contract', 'code'))
    if isinstance(value, dict):
        keys = [str(key) for key in value.keys() if str(key or '')]
        return keys[0] if keys else ''
    if isinstance(value, (list, tuple)):
        return str(value[0]) if value else ''
    return str(value or '')


def _record_payload(record: dict[str, Any]) -> dict[str, Any]:
    """快照记录 + 顶层快捷字段（兼容直接传 payload）✓"""
    payload = dict(record.get('payload') or {})
    for key in ('returns', 'equity', 'dates', 'trades', 'signals',
                'curve', 'benchmark', 'benchmark_returns',
                'benchmark_equity', 'drawdown', 'instrument', 'symbol',
                'cycle', 'period', 'timeframe', 'interval', 'adjustment'):
        if record.get(key) is not None and payload.get(key) is None:
            payload[key] = record[key]
    return payload


def _equity_series(payload: dict[str, Any]) -> tuple[pd.Series | None, list[int]]:
    """返回 (equity Series, 已对齐的 unix 秒列表)（无时间轴时时间列表为空）"""
    raw_dates = (payload.get('dates') or payload.get('times')
                 or payload.get('timestamps'))
    stamps = _seconds(raw_dates) if raw_dates else []
    equity = _floats(payload.get('equity'))
    returns = _floats(payload.get('returns'))
    if not equity:
        curve = payload.get('curve')
        if isinstance(curve, dict):
            equity = _floats(curve.get('equity') or curve.get('values'))
        elif isinstance(curve, (list, tuple)):
            equity = _floats(curve)
    if not equity and returns:
        values = [value for value in returns if np.isfinite(value)]
        if values:
            series = (1.0 + pd.Series(values, dtype=float)).cumprod()
            equity = [float(value) for value in series.to_numpy()]
    if not equity:
        return None, []
    series = pd.Series(equity, dtype=float)
    if stamps:
        if len(stamps) != len(series):
            size = min(len(stamps), len(series))
            stamps = stamps[-size:]
            series = series.iloc[-size:].reset_index(drop=True)
    return series, stamps


def _benchmark_series(payload: dict[str, Any],
                      length: int) -> list[float]:
    bench = _floats(payload.get('benchmark_equity'))
    if not bench:
        raw = payload.get('benchmark')
        if isinstance(raw, dict):
            bench = _floats(raw.get('equity') or raw.get('values'))
        elif isinstance(raw, (list, tuple)) and raw \
                and not isinstance(raw[0], (int, float)):
            values = [item.get('value') if isinstance(item, dict) else None
                      for item in raw]
            bench = _floats(values)
        elif isinstance(raw, (list, tuple)):
            bench = _floats(raw)
    if not bench:
        returns = _floats(payload.get('benchmark_returns'))
        if returns:
            series = (1.0 + pd.Series(returns, dtype=float)).cumprod()
            bench = [float(value) for value in series.to_numpy()]
    if not bench or length <= 0:
        return []
    if len(bench) != length:
        size = min(len(bench), length)
        bench = bench[-size:]
    return bench


def _drawdown_values(equity: list[float],
                     payload: dict[str, Any]) -> list[float]:
    raw = payload.get('drawdown')
    if isinstance(raw, (list, tuple)) and len(raw) == len(equity):
        values = _floats(raw)
        return [value * 100.0 if abs(value) <= 1.5 else value
                for value in values]
    series = pd.Series(equity, dtype=float)
    peak = series.cummax()
    drawdown = (series / peak - 1.0).fillna(0.0) * 100.0
    return [float(value) for value in drawdown.to_numpy()]


def _side_of(item: dict[str, Any]) -> bool | None:
    for key in ('side', 'action', 'signal', 'type', 'kind'):
        text = str(item.get(key) or '').strip().lower()
        if text in ('buy', 'long', 'b', '多', '多头', 'buy_open', 'long_open'):
            return True
        if text in ('sell', 'short', 's', '空', '空头', 'sell_open',
                    'short_open'):
            return False
    direction = item.get('direction')
    offset = str(item.get('offset') or '').strip().lower()
    if direction not in (None, ''):
        try:
            number = float(direction)
        except (TypeError, ValueError):
            number = 0.0
        if number == 0:
            return None
        long_side = number > 0
        if offset in ('close', 'closetoday', 'close_today'):
            return not long_side
        return long_side
    return None


def _trade_markers(payload: dict[str, Any]) -> tuple[list[dict[str, Any]],
                                                     list[dict[str, Any]]]:
    """从 trades / signals 抽出买卖 marker + shapeRows ✓"""
    raw = payload.get('trades')
    if not isinstance(raw, list) or not raw:
        raw = payload.get('signals')
    if not isinstance(raw, list):
        raw = []
    markers: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        side = _side_of(item)
        if side is None:
            continue
        stamp = 0
        for key in ('time', 'datetime', 'date', 'timestamp', 'at'):
            if item.get(key) not in (None, ''):
                found = _seconds([item.get(key)])
                if found:
                    stamp = found[0]
                    break
        if stamp <= 0:
            continue
        price = None
        for key in ('price', 'fill_price', 'trade_price', 'entry_price',
                    'close_price'):
            if item.get(key) not in (None, ''):
                try:
                    price = float(item[key])
                except (TypeError, ValueError):
                    price = None
                if price is not None and np.isfinite(price):
                    break
                price = None
        label = str(item.get('text') or item.get('label') or '')
        volume = item.get('volume')
        if not label and volume not in (None, ''):
            try:
                label = str(int(float(volume)))
            except (TypeError, ValueError):
                label = ''
        markers.append({
            'time': int(stamp),
            'position': 'belowBar' if side else 'aboveBar',
            'shape': 'arrowUp' if side else 'arrowDown',
            'color': BUY_COLOR if side else SELL_COLOR,
            'text': label or ('B' if side else 'S'),
            'up': bool(side),
            'size': 0,
            'glyph': 'arrow_up' if side else 'arrow_down',
            **({'price': price} if price is not None else {}),
        })
    shape_rows: list[dict[str, Any]] = []
    try:
        from ..markers import Markers
        shape_rows = Markers.series([
            {'time': item.get('time'), 'price': item.get('price'),
             'up': bool(item.get('up', True)),
             'color': item.get('color'),
             'text': item.get('text') or '',
             'shape': item.get('glyph')} for item in markers
            if item.get('price') is not None])
    except Exception:                                            # noqa: BLE001
        shape_rows = []
    return markers, shape_rows


def build_layer(record: dict[str, Any], *, chart_symbol: str = '',
                frame_times: Any = None) -> dict[str, Any]:
    """快照记录 → 只读研究图层条目（items + 描述）✓

    ``frame_times``：快照没存时间轴时（例如老回测只存了 equity/returns），
    用当前图表的 K 线时间戳按**末尾对齐**补上；两者都没有则抛 ValueError。
    """
    record = dict(record or {})
    version_id = str(record.get('version_id') or record.get('snapshot_id')
                     or record.get('snapshotId') or record.get('id') or '')
    if not version_id:
        raise ValueError('研究图层需要快照 version_id')
    payload = _record_payload(record)
    spec = record.get('spec') if isinstance(record.get('spec'), dict) else {}
    params = record.get('params') if isinstance(record.get('params'), dict) else {}
    instrument = _instrument(record, payload, spec, params)
    timeframe = str(_pick(payload, spec, params, record,
                          keys=('timeframe', 'interval')) or '')
    period = _pick(payload, spec, params, record, keys=('period', 'cycle'))
    period = '' if period in (None, '') else str(period)
    adjustment = str(_pick(payload, spec, params, record,
                           keys=('adjustment', 'adjust', 'price_basis')) or '')
    name = str(record.get('name') or version_id)
    version = str(record.get('version') or '')
    warnings: list[str] = []

    equity_series, stamps = _equity_series(payload)
    if equity_series is None:
        raise ValueError(f'快照 {version_id} 没有可用的权益 / 收益序列')
    equity = [float(value) for value in equity_series.to_numpy()]
    if not stamps:
        fallback = _seconds(frame_times) if frame_times is not None else []
        if fallback:
            if len(fallback) < len(equity):
                warnings.append(
                    f'图表 K 线（{len(fallback)} 根）少于快照权益点数'
                    f'（{len(equity)} 点），只取末尾对齐')
            stamps = fallback[-len(equity):]
            if len(stamps) < len(equity):
                equity = equity[-len(stamps):]
        else:
            raise ValueError(
                f'快照 {version_id} 缺少时间轴（dates），且当前图表没有可对齐的 K 线')

    prefix = f'{READONLY_PREFIX}{version_id}'
    source = f'{SOURCE_PREFIX}{version_id}'
    equity_pane = f'{prefix}:equity'
    drawdown_pane = f'{prefix}:drawdown'
    items: list[dict[str, Any]] = []
    panes: list[dict[str, Any]] = []

    equity_data = [[int(stamp), _round(value)]
                   for stamp, value in zip(stamps, equity)]
    items.append({
        'key': f'{prefix}:equity',
        'label': f'权益 · {name}',
        'overlay': False,
        'kind': 'line',
        'color': EQUITY_COLOR,
        'lineWidth': 1,
        'visible': True,
        'pane': equity_pane,
        'readonly': True,
        'research': True,
        'source': source,
        'data': equity_data,
    })
    panes.append({'key': equity_pane, 'title': '权益 / 基准'})

    benchmark = _benchmark_series(payload, len(equity))
    if benchmark:
        base = equity[0] if equity and np.isfinite(equity[0]) and equity[0] else 1.0
        first_bench = next((value for value in benchmark
                            if np.isfinite(value) and value != 0), None)
        scaled = ([value / first_bench * base for value in benchmark]
                  if first_bench not in (None, 0) else benchmark)
        scaled = scaled[-len(stamps):]
        if len(scaled) == len(stamps):
            items.append({
                'key': f'{prefix}:benchmark',
                'label': f'基准 · {name}',
                'overlay': False,
                'kind': 'line',
                'color': BENCHMARK_COLOR,
                'lineWidth': 1,
                'lineStyle': 2,
                'visible': True,
                'pane': equity_pane,
                'readonly': True,
                'research': True,
                'source': source,
                'data': [[int(stamp), _round(value)]
                         for stamp, value in zip(stamps, scaled)],
            })
        else:
            warnings.append('基准序列长度与权益不一致，已忽略')

    drawdown = _drawdown_values(equity, payload)[-len(stamps):]
    items.append({
        'key': f'{prefix}:drawdown',
        'label': f'回撤% · {name}',
        'overlay': False,
        'kind': 'line',
        'color': DRAWDOWN_COLOR,
        'lineWidth': 1,
        'visible': True,
        'pane': drawdown_pane,
        'readonly': True,
        'research': True,
        'source': source,
        'data': [[int(stamp), _round(value, 4)]
                 for stamp, value in zip(stamps, drawdown)],
    })
    panes.append({'key': drawdown_pane, 'title': '回撤 (%)'})

    markers, shape_rows = _trade_markers(payload)
    if markers:
        items.append({
            'key': f'{prefix}:trades',
            'label': f'交易 · {name}',
            'overlay': True,
            'kind': 'marker',
            'pane': 'main',
            'color': BUY_COLOR,
            'markers': markers,
            'shapeRows': shape_rows,
            'readonly': True,
            'research': True,
            'source': source,
            'data': [],
        })
    elif isinstance(payload.get('trades'), list) and payload.get('trades'):
        warnings.append('交易记录缺少时间/方向字段，未生成买卖点')

    metrics = record.get('metrics')
    return {
        'snapshot_id': version_id,
        'version_id': version_id,
        'snapshotId': version_id,
        'name': name,
        'version': version,
        'instrument': instrument,
        'timeframe': timeframe,
        'period': period,
        'adjustment': adjustment,
        'readonly': True,
        'source': 'snapshot',
        'created_at': str(record.get('created_at') or ''),
        'metrics': dict(metrics) if isinstance(metrics, dict) else {},
        'panes': panes,
        'items': items,
        'warnings': warnings,
        'loaded_at': datetime.now().isoformat(timespec='seconds'),
    }


def load_snapshot_layer(root: str, version_id: str, *,
                        chart_symbol: str = '', frame_times: Any = None,
                        verify: bool = False) -> dict[str, Any]:
    """从快照库读取并生成研究图层条目 ✓"""
    from ..lab.snapshots import SnapshotStore
    store = SnapshotStore(str(root))
    record = store.get(str(version_id))
    if record is None:
        raise ValueError(f'找不到快照 {version_id}')
    if verify:
        check = store.verify(str(version_id))
        if not check.get('ok'):
            raise ValueError(
                f'快照 {version_id} 校验失败：'
                f'{check.get("mismatches") or check.get("error") or "未知"}')
    return build_layer(record, chart_symbol=chart_symbol,
                       frame_times=frame_times)


def descriptor(entry: dict[str, Any], *, visible: bool = True,
               reason: str = '') -> dict[str, Any]:
    """持久化 / 推送给前端的轻量描述（不含大数组）✓"""
    entry = entry or {}
    snapshot_id = snapshot_id_of(entry)
    return {
        'snapshotId': snapshot_id,
        'name': str(entry.get('name') or ''),
        'version': str(entry.get('version') or ''),
        'instrument': str(entry.get('instrument') or ''),
        'timeframe': str(entry.get('timeframe') or ''),
        'period': str(entry.get('period') or ''),
        'adjustment': str(entry.get('adjustment') or ''),
        'readonly': True,
        'source': str(entry.get('source') or 'snapshot'),
        'visible': bool(visible),
        'reason': str(reason or ''),
        'panes': [dict(item) for item in (entry.get('panes') or [])],
        'warnings': [str(item) for item in (entry.get('warnings') or [])],
    }


def mismatch_reason(entry: dict[str, Any], symbol: str) -> str:
    instrument = str((entry or {}).get('instrument') or '')
    if not instrument or symbol_matches(instrument, symbol):
        return ''
    return f'标的不匹配：研究图层为 {instrument}，当前图表为 {symbol}'


def cell_result(layers: dict[str, Any] | None, cell: int,
                symbol: str = '') -> tuple[list[dict[str, Any]],
                                            list[dict[str, Any]]]:
    """某格图层 → `(items, descriptors)`；标的不匹配时 items 为空 ✓"""
    if not isinstance(layers, dict):
        return [], []
    index = max(0, int(cell or 0))
    entry = layers.get(index)
    if entry is None:
        entry = layers.get(str(index))
    if not isinstance(entry, dict):
        return [], []
    visible = bool(symbol_matches(entry.get('instrument'), symbol))
    reason = '' if visible else mismatch_reason(entry, symbol)
    items = [dict(item) for item in (entry.get('items') or [])] \
        if visible else []
    return items, [descriptor(entry, visible=visible, reason=reason)]


def persisted(entry: dict[str, Any]) -> dict[str, Any]:
    """布局里保存的快照引用（只存 id / 品种 / 周期等）✓"""
    entry = entry or {}
    snapshot_id = snapshot_id_of(entry)
    if not snapshot_id:
        return {}
    return {
        'snapshotId': snapshot_id,
        'instrument': str(entry.get('instrument') or ''),
        'timeframe': str(entry.get('timeframe') or ''),
        'period': str(entry.get('period') or ''),
        'adjustment': str(entry.get('adjustment') or ''),
    }


def default_root() -> str:
    from .lab_api import default_root as _lab_root
    return str(_lab_root())
