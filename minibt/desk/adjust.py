"""K 线价格复权（不复权 / 前复权 / 后复权）。

支持两类除权因子来源：

1. CSV 里直接带因子列：``adj_factor`` / ``adjust_factor`` / ``factor``
   （每行一个累计后复权因子，最新一根通常最大）；
2. 同名旁路文件：``<file>.csv.adjust.json`` / ``<stem>.adjust.json`` /
   ``<stem>.adj.json``，格式::

       {"factors": [{"date": "2024-06-01", "factor": 1.02}, ...]}

   （也接受 ``events`` / ``adjust`` / ``data`` 字段与 ``[date, factor]``
   二元数组；因子按日期向后生效，早于第一条记录的 K 线因子为 1）。

公式（累计后复权因子 ``f``，最后一根因子 ``f_last``）：

* ``qfq``（前复权）：``price * f / f_last``
* ``hfq``（后复权）：``price * f``

只调整 OHLC，成交量保持原样；原始缓存帧不会被修改。
"""
from __future__ import annotations

import json
import os

from ..data.adjust import (FACTOR_ALIASES, adjust_price_frame, factor_column,
                           load_sidecar_events, normalize_mode,
                           sidecar_candidates as _sidecar_candidates,
                           sidecar_mtime, sidecar_path, sidecar_factor_series)


def attach_sidecar_factors(frame, path: str):
    """给 frame 附加 ``adj_factor`` 列（如果 CSV 没有因子列且有旁路文件）。"""
    if frame is None or not hasattr(frame, 'columns') or frame.empty:
        return frame
    if factor_column(frame):
        return frame
    series = sidecar_factor_series(frame, path)
    if series is None:
        return frame
    try:
        out = frame.copy()
        out['adj_factor'] = series.to_numpy()
        return out
    except Exception:                                            # noqa: BLE001
        return frame


def has_adjust_factor(frame) -> bool:
    col = factor_column(frame)
    if not col or frame is None or getattr(frame, 'empty', True):
        return False
    try:
        import pandas as pd
        values = pd.to_numeric(frame[col], errors='coerce').dropna()
        return bool((values > 0).any())
    except Exception:                                            # noqa: BLE001
        return False


def apply_adjust(frame, mode: object):
    """按 ''none'' / ''qfq'' / ''hfq'' 返回调整后的副本（共享实现）✓"""
    return adjust_price_frame(frame, mode)


def adjust_audit(frame, path: str = '', mode: object = 'none') -> dict:
    """复权读取可审计：模式 / 因子来源 / 首尾因子与比例 ✓

    不修改价格，也不发起任何 I/O（除了检查旁路因子文件是否存在）。
    """
    clean = normalize_mode(mode)
    col = factor_column(frame)
    events = load_sidecar_events(path)
    rows = 0
    if frame is not None and hasattr(frame, 'empty'):
        try:
            rows = int(len(frame))
        except Exception:                                        # noqa: BLE001
            rows = 0
    has_csv = has_adjust_factor(frame)
    source = 'csv' if has_csv else ('sidecar' if events else '')
    sidecar = sidecar_path(path) if path else ''
    formula = {'none': '不复权',
               'qfq': 'price * f / f_last',
               'hfq': 'price * f'}.get(clean, '')
    audit = {
        'mode': clean,
        'rows': rows,
        'available': bool(has_csv or events),
        'applied': bool(clean != 'none' and (has_csv or events)),
        'source': source,
        'factor_column': col if has_csv else '',
        'sidecar': sidecar,
        'sidecar_events': int(len(events)),
        'formula': formula,
        'first_factor': None,
        'last_factor': None,
        'base_factor': 1.0,
        'ratio_first': 1.0,
        'ratio_last': 1.0,
        'changed_count': 0,
        'first_date': '',
        'last_date': '',
    }
    first = last = None
    if has_csv:
        try:
            import pandas as pd
            factors = pd.to_numeric(frame[col], errors='coerce')
            factors = factors.ffill().bfill().where(lambda s: s > 0, 1.0)
            if len(factors):
                first = float(factors.iloc[0])
                last = float(factors.iloc[-1])
                audit['changed_count'] = int(
                    (factors.diff().fillna(0) != 0).sum())
        except Exception:                                        # noqa: BLE001
            ...
    elif events:
        first = float(events[0][1])
        last = float(events[-1][1])
        audit['changed_count'] = max(0, int(len(events)) - 1)
        audit['first_date'] = str(events[0][0])
        audit['last_date'] = str(events[-1][0])
    if first is not None and last is not None:
        audit['first_factor'] = first
        audit['last_factor'] = last
        base = last if (clean == 'qfq' and last > 0) else 1.0
        audit['base_factor'] = base if base > 0 else 1.0
        if clean == 'qfq':
            audit['ratio_first'] = (first / base) if base else 1.0
            audit['ratio_last'] = (last / base) if base else 1.0
        elif clean == 'hfq':
            audit['ratio_first'] = first
            audit['ratio_last'] = last
    return audit


def apply_adjust_audited(frame, mode: object, path: str = ''):
    """同 `apply_adjust`，同时返回复权审计信息 ✓"""
    audit = adjust_audit(frame, path=path, mode=mode)
    return apply_adjust(frame, mode), audit
