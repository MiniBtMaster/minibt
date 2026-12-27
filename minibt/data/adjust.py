# -*- coding: utf-8 -*-
"""复权公共解析（库侧 / desk 共用，避免两套 sidecar 解析口径）✓"""
from __future__ import annotations

import json
import os

FACTOR_ALIASES = ('adj_factor', 'adjust_factor', 'factor')


def normalize_mode(mode: object) -> str:
    text = str(mode or 'none').strip().lower()
    return text if text in ('none', 'qfq', 'hfq') else 'none'


def factor_column(frame) -> str:
    if frame is None or not hasattr(frame, 'columns'):
        return ''
    for name in frame.columns:
        if str(name).strip().lower() in FACTOR_ALIASES:
            return str(name)
    return ''


def sidecar_candidates(path: str) -> list[str]:
    base = str(path or '')
    if not base:
        return []
    stem, _ext = os.path.splitext(base)
    return [base + '.adjust.json', stem + '.adjust.json',
            stem + '.adj.json']


def sidecar_path(path: str) -> str:
    for candidate in sidecar_candidates(path):
        if os.path.isfile(candidate):
            return candidate
    return ''


def sidecar_mtime(path: str) -> float:
    side = sidecar_path(path)
    if not side:
        return 0.0
    try:
        return float(os.path.getmtime(side))
    except OSError:
        return 0.0


def load_sidecar_events(path: str) -> list[tuple[str, float]]:
    """读取旁路除权因子文件 → ``[(date, factor), ...]``（按日期排序）✓"""
    side = sidecar_path(path)
    if not side:
        return []
    try:
        with open(side, encoding='utf-8') as handle:
            raw = json.load(handle)
    except Exception:                                            # noqa: BLE001
        return []
    rows = raw
    if isinstance(raw, dict):
        rows = (raw.get('factors') or raw.get('events')
                or raw.get('adjust') or raw.get('data') or [])
    if not isinstance(rows, list):
        return []
    out: list[tuple[str, float]] = []
    for item in rows:
        date = ''
        factor = None
        if isinstance(item, dict):
            date = str(item.get('date') or item.get('datetime')
                       or item.get('time') or '').strip()
            factor = item.get('factor')
            if factor is None:
                factor = item.get('adj_factor', item.get('adjust_factor'))
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            date = str(item[0] or '').strip()
            factor = item[1]
        if not date or factor is None:
            continue
        try:
            value = float(factor)
        except (TypeError, ValueError):
            continue
        if value > 0:
            out.append((date, value))
    out.sort(key=lambda row: row[0])
    return out


def sidecar_factor_series(frame, path: str):
    """把旁路事件对齐到 frame 日期，返回按行索引的因子 Series（缺失=1.0）✓"""
    events = load_sidecar_events(path)
    if not events:
        return None
    try:
        import pandas as pd
    except Exception:                                            # noqa: BLE001
        return None
    dates = pd.to_datetime(frame['datetime'], errors='coerce')
    out = pd.Series(1.0, index=frame.index, dtype='float64')
    for date_text, value in events:
        try:
            stamp = pd.to_datetime(date_text)
        except Exception:                                        # noqa: BLE001
            continue
        out.loc[dates >= stamp] = value
    return out


def adjust_price_frame(frame, mode: object, path: str = ''):
    """按 mode 对 OHLC 应用复权（库侧/desk 唯一计算公式）✓

    * 优先 CSV 因子列（``adj_factor/adjust_factor/factor``）；
    * 否则读旁路 ``.adjust.json``（通过 ``path`` 对齐日期）；
    * qfq：``price * f / f_last``；hfq：``price * f``；空/缺失因子按 1.0。
    """
    clean = normalize_mode(mode)
    if clean == 'none' or frame is None or not hasattr(frame, 'columns'):
        return frame
    try:
        import pandas as pd
    except Exception:                                            # noqa: BLE001
        return frame
    col = factor_column(frame)
    if col:
        factors = pd.to_numeric(frame[col], errors='coerce')
    elif path:
        factors = sidecar_factor_series(frame, path)
    else:
        factors = None
    if factors is None:
        return frame
    try:
        factors = pd.to_numeric(factors, errors='coerce')
        factors = factors.ffill().bfill().where(lambda s: s > 0, 1.0)
        base = float(factors.iloc[-1]) if len(factors) else 1.0
        if clean == 'qfq':
            ratio = factors / (base if base > 0 else 1.0)
        else:
            ratio = factors
        out = frame.copy()
        for name in ('open', 'high', 'low', 'close'):
            if name in out.columns:
                out[name] = pd.to_numeric(out[name], errors='coerce') * ratio
        return out
    except Exception:                                            # noqa: BLE001
        return frame
