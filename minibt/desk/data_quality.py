# coding: utf-8
"""数据质量与来源标识（Data Quality / Provenance）。

为图表状态条、水印徽标、右侧面板、回测/分享报告提供统一的数据质量描述：

* 数据类别：``synthetic`` 合成样例 / ``local`` 本地数据 / ``realtime`` 实时行情 /
  ``delayed`` 延迟行情 / ``history`` 历史数据 / ``connecting`` 等待数据；
* 完整性：K 线根数、时间缺口（数量 / 缺失根数 / 前几处位置）、是否完整；
* 时效性：第一根 / 最后一根 K 线时间、末根距现在秒数、是否过旧（``stale``）；
* 来源：行情源 kind + 中文标签；``sample_*`` / 演示样例永远标记合成数据。

本模块只做纯计算（不联网、不读写文件），由后端在 `market_status` /
`local_kline` / 策略回测结果里附带，前端只负责展示。
"""
from __future__ import annotations

import math
import time
from datetime import datetime
from typing import Any

#: 合成演示数据名称（`LocalDatas.sample_*` / onboarding / docs 示例）
SYNTHETIC_SAMPLE_NAMES = frozenset({
    'sample_btc_daily', 'sample_eth_daily', 'sample_spy_daily',
    'sample_btc_1m', 'sample_stock_daily', 'onboarding_sample',
})

KIND_LABELS = {
    'synthetic': '合成样例',
    'local': '本地数据',
    'realtime': '实时行情',
    'delayed': '延迟行情',
    'history': '历史数据',
    'connecting': '等待数据',
    'unknown': '未知数据',
}

SOURCE_LABELS = {
    'futures': '天勤（期货）',
    'stocks': 'FutuOpenD（股票）',
    'crypto': '加密行情',
    'ctp': 'CTP（期货）',
    'xtp': 'XTP（交易）',
    'local': '本地 CSV',
    'backtest': '策略回测数据',
}


def is_synthetic_symbol(symbol: Any) -> bool:
    """名称是否标记为合成演示数据（`sample_*` / `onboarding_sample`）✓"""
    text = str(symbol or '').strip()
    if not text:
        return False
    text = text.replace('\\', '/').split('/')[-1]
    for suffix in ('.csv', '.parquet', '.feather', '.json'):
        if text.lower().endswith(suffix):
            text = text[:-len(suffix)]
            break
    low = text.lower()
    if low in SYNTHETIC_SAMPLE_NAMES:
        return True
    return low.startswith('sample_') or low.startswith('demo_sample_')


def _time_seconds(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        if not math.isfinite(number) or number <= 0:
            return None
        if number > 1e17:            # 纳秒时间戳
            return number / 1e9
        if number > 1e14:            # 微秒
            return number / 1e6
        if number > 1e11:            # 毫秒
            return number / 1e3
        return number
    if hasattr(value, 'timestamp'):
        try:
            return float(value.timestamp())
        except Exception:                                        # noqa: BLE001
            return None
    text = str(value or '').strip()
    if not text:
        return None
    try:
        return _time_seconds(float(text))
    except (TypeError, ValueError):
        pass
    try:
        return float(datetime.fromisoformat(
            text.replace('Z', '+00:00')).timestamp())
    except Exception:                                            # noqa: BLE001
        return None


def _frame_times(frame: Any) -> list[float]:
    if frame is None:
        return []
    try:
        columns = getattr(frame, 'columns', None)
        values = None
        if columns is not None:
            names = [str(col) for col in columns]
            for candidate in ('datetime', 'time', 'date', 'timestamp'):
                for col, original in zip(names, columns):
                    if col.lower() == candidate:
                        series = frame[original]
                        try:
                            import pandas as _pd
                            if _pd.api.types.is_datetime64_any_dtype(series):
                                values = (series.astype('int64')
                                          / 1e9).tolist()
                            elif col.lower() in (
                                    'datetime', 'date', 'timestamp') and str(
                                        getattr(series, 'dtype', '')).startswith(
                                            ('int', 'uint', 'float')):
                                # ★ `protocol.bars_from_frame` / 本地 CSV 的
                                #   datetime 常见为 int64 纳秒 → 直接按秒换算 ✓
                                values = (series.astype('int64')
                                          / 1e9).tolist()
                            else:
                                values = _pd.to_datetime(
                                    series).astype('int64').div(1e9).tolist()
                        except Exception:                        # noqa: BLE001
                            values = series.tolist()
                        break
                if values is not None:
                    break
            if values is None:
                try:
                    index = frame.index
                    if hasattr(index, 'to_pydatetime') or str(
                            index.dtype).startswith('datetime'):
                        values = list(index)
                except Exception:                                # noqa: BLE001
                    values = None
        if values is None and hasattr(frame, '__iter__') \
                and not isinstance(frame, (str, bytes, dict)):
            values = list(frame)
    except Exception:                                            # noqa: BLE001
        return []
    out: list[float] = []
    for value in values or []:
        ts = _time_seconds(value)
        if ts is not None:
            out.append(ts)
    return out


def _bars_times(bars: Any) -> list[float]:
    if not bars:
        return []
    out: list[float] = []
    try:
        for row in bars:
            if isinstance(row, dict):
                value = row.get('time')
                if value is None:
                    value = row.get('datetime', row.get('date'))
            elif isinstance(row, (list, tuple)) and row:
                value = row[0]
            else:
                value = row
            ts = _time_seconds(value)
            if ts is not None:
                out.append(ts)
    except Exception:                                            # noqa: BLE001
        return []
    return out


def _infer_cycle(times: list[float]) -> int:
    ordered = sorted(set(times))
    diffs = [round(b - a) for a, b in zip(ordered, ordered[1:])
             if b > a]
    diffs = [diff for diff in diffs if 0 < diff <= 86400 * 10]
    if not diffs:
        return 60
    diffs.sort()
    return max(1, int(diffs[len(diffs) // 2]))


def _frame_duration(frame: Any, info: dict) -> int:
    for key in ('cycle', 'duration'):
        try:
            value = int(round(float(info.get(key) or 0)))
            if value > 0:
                return value
        except (TypeError, ValueError):
            ...
    try:
        if frame is not None and 'duration' in frame.columns \
                and len(frame):
            value = int(round(float(frame['duration'].iloc[-1])))
            if value > 0:
                return value
    except Exception:                                            # noqa: BLE001
        ...
    return 0


def detect_gaps(times: list[float], cycle_seconds: int = 0,
                max_gaps: int = 20) -> dict[str, Any]:
    """检测 K 线时间缺口：返回数量 / 缺失根数 / 前几处片段 ✓

    阈值：日线及以上允许 4 倍周期（周末 / 节假日），分钟级允许 1.5 倍周期。
    休市 / 停牌也可能形成缺口，所以文案会注明「可能是休市/停牌或缺失」。
    """
    ordered = sorted(set(float(item) for item in (times or [])
                         if float(item) > 0))
    if len(ordered) < 2:
        return {'gap_count': 0, 'missing_bars': 0, 'gaps': []}
    step = int(cycle_seconds) if cycle_seconds and cycle_seconds > 0 \
        else _infer_cycle(ordered)
    if step <= 0:
        step = 60
    factor = 4.0 if step >= 86400 else 1.5
    threshold = step * factor
    gaps: list[dict[str, Any]] = []
    missing = 0
    count = 0
    for prev, nxt in zip(ordered, ordered[1:]):
        diff = nxt - prev
        if diff <= threshold:
            continue
        count += 1
        slot = max(1, int(round(diff / step)))
        lost = max(1, slot - 1)
        missing += lost
        if len(gaps) < max_gaps:
            gaps.append({
                'from': datetime.fromtimestamp(prev).strftime(
                    '%Y-%m-%d %H:%M:%S'),
                'to': datetime.fromtimestamp(nxt).strftime(
                    '%Y-%m-%d %H:%M:%S'),
                'from_ts': prev,
                'to_ts': nxt,
                'seconds': round(diff),
                'missing': lost,
            })
    return {
        'gap_count': count,
        'missing_bars': missing,
        'gaps': gaps,
    }


def quality_for(symbol: Any, info: dict | None = None, frame: Any = None,
                bars: Any = None, feed: Any = None, local: bool = False,
                source: str = '', delayed: bool = False,
                stale: bool | None = None, now: float | None = None,
                stale_threshold: float | None = None,
                gap_limit: int = 20) -> dict[str, Any]:
    """生成一份数据质量描述（JSON 可序列化）✓"""
    info = dict(info or {})
    symbol = str(symbol or info.get('symbol') or '')
    times = _frame_times(frame)
    if not times:
        times = _bars_times(bars)
    count = len(times)
    if not count and frame is not None:
        try:
            count = int(len(frame))
        except Exception:                                        # noqa: BLE001
            count = 0
    if not count and bars:
        try:
            count = int(len(bars))
        except Exception:                                        # noqa: BLE001
            count = 0
    cycle = _frame_duration(frame, info)
    if cycle <= 0:
        cycle = _infer_cycle(times) if len(times) >= 2 else 60
    last_ts = times[-1] if times else _time_seconds(
        info.get('last_bar_time') or info.get('_kline_time'))
    first_ts = times[0] if times else None
    now_ts = float(now) if now is not None else time.time()
    age = round(max(0.0, now_ts - last_ts), 1) if last_ts else None
    gap_info = detect_gaps(times, cycle, max_gaps=gap_limit) if times \
        else {'gap_count': 0, 'missing_bars': 0, 'gaps': []}
    gap_count = int(gap_info.get('gap_count') or 0)
    gap_detected = gap_count > 0

    raw_source = str(
        getattr(feed, 'kind', '') if feed is not None else
        (source or info.get('source') or ('local' if local else '')) or '')
    source_kind = raw_source.lower()
    source_label = SOURCE_LABELS.get(
        source_kind, info.get('source_label') or raw_source or '未知来源')

    synthetic = bool(
        info.get('synthetic') or info.get('sample')
        or source_kind in ('sample', 'synthetic')
        or is_synthetic_symbol(symbol))
    is_local = bool(local or source_kind in ('local', 'csv', 'file')
                    or info.get('local'))
    delayed_flag = bool(delayed or info.get('delayed')
                        or info.get('_market_stale'))
    if stale is None:
        if stale_threshold is not None and age is not None:
            stale = age > max(float(stale_threshold), 1.0)
        else:
            stale = bool(delayed_flag) and age is not None \
                and age > max(cycle * 2.0, 60.0)
    incomplete_flag = bool(info.get('incomplete')
                           or info.get('_frame_incomplete_hold'))

    if synthetic:
        kind = 'synthetic'
    elif delayed_flag or (stale and not is_local):
        kind = 'delayed'
    elif is_local:
        kind = 'local'
    elif info.get('history_only'):
        kind = 'history'
    elif count > 0:
        kind = 'realtime'
    else:
        kind = 'connecting'
    label = KIND_LABELS.get(kind, '未知数据')

    complete = bool(count > 0 and not incomplete_flag and not stale
                    and not gap_detected and not delayed_flag)
    notes: list[str] = []
    if synthetic:
        notes.append('100% 合成演示数据，非真实行情，仅用于教程 / 测试')
    elif is_local:
        notes.append('来自本地数据文件（离线数据）')
    if delayed_flag:
        notes.append('行情延迟或停更，数据可能不是最新')
    elif stale and age is not None:
        notes.append(f'末根 K 线已过旧（约 {int(age)} 秒前）')
    if incomplete_flag:
        notes.append('当前 K 线数据不完整（可能仍在加载）')
    if gap_detected:
        notes.append(f'检测到 {gap_count} 处时间缺口'
                     f'（共缺 {int(gap_info.get("missing_bars") or 0)} 根，'
                     '可能是休市 / 停牌或数据缺失）')
    note = '；'.join(notes)

    def iso(ts: Any) -> str:
        if not ts:
            return ''
        try:
            return datetime.fromtimestamp(float(ts)).strftime(
                '%Y-%m-%d %H:%M:%S')
        except Exception:                                        # noqa: BLE001
            return ''

    return {
        'symbol': symbol,
        'kind': kind,
        'label': label,
        'synthetic': synthetic,
        'delayed': delayed_flag,
        'stale': bool(stale),
        'local': is_local,
        'source': source_kind,
        'source_label': source_label,
        'bars': int(count),
        'cycle_seconds': int(cycle),
        'first_bar_time': iso(first_ts),
        'first_bar_ts': float(first_ts) if first_ts else None,
        'last_bar_time': iso(last_ts),
        'last_bar_ts': float(last_ts) if last_ts else None,
        'age_seconds': age,
        'complete': complete,
        'incomplete': not complete,
        'gap_count': gap_count,
        'missing_bars': int(gap_info.get('missing_bars') or 0),
        'gaps': gap_info.get('gaps') or [],
        'note': note,
        'checked_at': now_ts,
    }


def describe_quality(quality: dict[str, Any] | None) -> str:
    """一行摘要（给通知 / 报告 / 日志用）✓"""
    if not isinstance(quality, dict) or not quality:
        return '数据质量未知'
    parts = [str(quality.get('label') or '未知数据')]
    source_label = str(quality.get('source_label') or '')
    if source_label:
        parts.append(f'来源: {source_label}')
    bars = int(quality.get('bars') or 0)
    if bars:
        parts.append(f'{bars} 根')
    last_time = str(quality.get('last_bar_time') or '')
    if last_time:
        parts.append(f'末根 {last_time}')
    gaps = int(quality.get('gap_count') or 0)
    if gaps:
        parts.append(f'缺口 {gaps} 处')
    if not quality.get('complete'):
        parts.append('不完整')
    return ' · '.join(parts)


__all__ = [
    'SYNTHETIC_SAMPLE_NAMES', 'KIND_LABELS', 'SOURCE_LABELS',
    'is_synthetic_symbol', 'detect_gaps', 'quality_for', 'describe_quality',
]
