# -*- coding: utf-8 -*-
"""从策略 / 回测结果提取中立 ``ChartModel``（P1-7 第一版）。

覆盖：K 线 bars、指标 lines（含主图/副图 pane）、止损/止盈线、
权益/回撤曲线、band/span/table/VP/candles、信号与交易标记。
旧 ``Strategy._get_plot_datas`` / Bokeh / pylightcharts 逻辑暂不改动；
本模块先提供新入口与 golden JSON 校验基础。
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from ..contracts.chart import ChartModel
from ..contracts.backtest import (_extract_history_frames,
                                  _state_machine_trades)

__all__ = ['extract_chart_model']


def _to_seconds(values) -> list[int]:
    """datetime / 数值时间列 → unix 秒（int）列表 ✓"""
    if values is None:
        return []
    try:
        if isinstance(values, (pd.Series, pd.Index)):
            series = pd.Series(values)
        else:
            series = pd.Series(list(values))
        if series.empty:
            return []
        if pd.api.types.is_numeric_dtype(series):
            from ..data.tools import _time_column_to_datetime
            stamps = _time_column_to_datetime(series)
        else:
            stamps = pd.to_datetime(series, errors='coerce')
        stamps = pd.to_datetime(stamps, errors='coerce')
        if getattr(stamps.dt, 'tz', None) is not None:
            stamps = stamps.dt.tz_convert('UTC').dt.tz_localize(None)
        ns = stamps.astype('int64').to_numpy()
        out = []
        for value in ns:
            if np.isnat(np.datetime64(int(value), 'ns')):
                out.append(0)
            else:
                out.append(int(int(value) // 1_000_000_000))
        return out
    except Exception:                                            # noqa: BLE001
        return []


def _frame_value(frame, column: str, index: int = -1):
    if column not in frame.columns:
        return None
    try:
        value = frame[column].iloc[index]
    except Exception:                                            # noqa: BLE001
        return None
    try:
        number = float(value)
        if math.isfinite(number):
            return round(number, 6)
    except (TypeError, ValueError):
        pass
    return str(value)


def _bar_records_cached(kline) -> tuple[list[dict], list[int]]:
    """带缓存的 K 线记录提取（实时策略每拍同根 K 线只更新最后一行）✓

    `extract_chart_model()` 每拍都会被策略刷新调用；以前每次都把整份
    DataFrame 的 OHLCV 转成 Python 列表/dict（3000 根约 20~40ms）。这里
    在 KLine 上缓存 bars/stamps：
    * 长度 / 首尾时间 / 首根收盘未变（同根 K 线内行情变化）→ 只更新最后一根；
    * 出现新 K 线 / 长度变化 / 历史替换 → 重新完整提取。
    """
    cache = getattr(kline, '_chart_bar_records_cache', None)
    frame = getattr(kline, 'pandas_object', None)
    if frame is None:
        frame = getattr(kline, '_df', None)
    if (frame is None or not hasattr(frame, 'columns')
            or len(frame) == 0 or 'datetime' not in frame.columns):
        return [], []
    try:
        count = len(frame)
        first_dt = str(frame['datetime'].iloc[0])
        last_dt = str(frame['datetime'].iloc[-1])
        first_close = _frame_value(frame, 'close', 0)
        sig = (count, first_dt, last_dt, first_close)
    except Exception:                                            # noqa: BLE001
        return _bar_records(kline)
    if isinstance(cache, dict) and cache.get('sig') == sig:
        bars = cache.get('bars') or []
        stamps = cache.get('stamps') or []
        if bars:
            try:
                row = frame.iloc[-1]
                bar = bars[-1]
                for name in ('open', 'high', 'low', 'close', 'volume'):
                    value = _frame_value(frame, name, -1)
                    bar[name] = value
                if 'symbol' in frame.columns:
                    bar['symbol'] = (row.get('symbol').item()
                                     if hasattr(row.get('symbol'), 'item')
                                     else row.get('symbol'))
                if 'duration' in frame.columns:
                    bar['duration'] = (row.get('duration').item()
                                       if hasattr(row.get('duration'), 'item')
                                       else row.get('duration'))
                if len(stamps) >= len(bars):
                    stamps[-1] = int(stamps[-1])
            except Exception:                                    # noqa: BLE001
                pass
        return bars, stamps
    bars, stamps = _bar_records(kline)
    try:
        setattr(kline, '_chart_bar_records_cache', {
            'sig': sig, 'bars': bars, 'stamps': stamps,
        })
    except Exception:                                            # noqa: BLE001
        pass
    return bars, stamps


def _bar_records(kline) -> tuple[list[dict], list[int]]:
    """K 线 → bars / stamps（向量化提取；不再逐行 iterrows 拖慢实时策略 ✓）"""
    frame = getattr(kline, 'pandas_object', None)
    if frame is None:
        frame = getattr(kline, '_df', None)
    if frame is None or not hasattr(frame, 'columns') or len(frame) == 0:
        return [], []
    if 'datetime' not in frame.columns:
        return [], []
    stamps = _to_seconds(frame['datetime'])
    count = len(frame)
    columns = set(str(col) for col in frame.columns)

    def _nums(key: str) -> list:
        if key not in columns:
            return [None] * count
        try:
            raw = pd.to_numeric(frame[key], errors='coerce').to_numpy(
                dtype='float64')
        except Exception:                                        # noqa: BLE001
            return [None] * count
        return [float(value) if math.isfinite(value) else None
                for value in raw.tolist()]

    def _extras(key: str):
        if key not in columns:
            return None
        out = []
        for value in frame[key].tolist():
            try:
                out.append(value.item() if hasattr(value, 'item') else value)
            except Exception:                                    # noqa: BLE001
                out.append(str(value))
        return out

    try:
        dt_texts = [str(value) for value in frame['datetime'].tolist()]
    except Exception:                                            # noqa: BLE001
        dt_texts = [''] * count
    opens = _nums('open')
    highs = _nums('high')
    lows = _nums('low')
    closes = _nums('close')
    volumes = _nums('volume')
    symbols = _extras('symbol')
    durations = _extras('duration')
    bars: list[dict] = []
    for index in range(count):
        bar = {
            'time': int(stamps[index]) if index < len(stamps) else 0,
            'datetime': dt_texts[index] if index < len(dt_texts) else '',
            'open': opens[index],
            'high': highs[index],
            'low': lows[index],
            'close': closes[index],
            'volume': volumes[index],
        }
        if symbols is not None:
            bar['symbol'] = symbols[index]
        if durations is not None:
            bar['duration'] = durations[index]
        bars.append(bar)
    return bars, stamps


def _clean_style(value):
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if isinstance(item, (str, int, float, bool)) or item is None:
                if isinstance(item, float) and not math.isfinite(item):
                    out[key] = None
                else:
                    out[key] = item
            elif isinstance(item, (list, tuple)):
                out[key] = [_clean_style(x) for x in item]
        return out
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _line_isplot(plotinfo: dict, line_name: str, column: int = 0) -> bool:
    value = plotinfo.get('isplot', True) if isinstance(plotinfo, dict) else True
    if isinstance(value, bool):
        return value
    if isinstance(value, dict):
        return bool(value.get(line_name, True))
    if isinstance(value, (list, tuple)):
        return bool(value[column]) if column < len(value) else True
    return True


def _line_values(values, stamps: list[int]) -> list[list]:
    """ndarray / Series → ``[[time, value_or_None], …]``（NaN → None）✓"""
    try:
        array = np.asarray(values, dtype='float64').reshape(-1)
    except (TypeError, ValueError):
        return []
    out = []
    for index, value in enumerate(array):
        if index >= len(stamps):
            break
        number = float(value)
        out.append([int(stamps[index]),
                    number if math.isfinite(number) else None])
    return out


def _indicator_overlays_from_plot_datas(strategy, stamps: list[int],
                                         contract_index: int = 0):
    overlays: list[dict] = []
    panes: list[dict] = [{'id': 'main', 'name': 'main', 'overlap': True}]
    plot_datas = getattr(strategy, '_plot_datas', None)
    if not plot_datas or len(plot_datas) < 3 or not plot_datas[2]:
        return overlays, panes
    contract_lists = plot_datas[2]
    contract_items = (contract_lists[contract_index]
                      if 0 <= contract_index < len(contract_lists) else [])
    for item in contract_items or []:
        if not isinstance(item, (list, tuple)) or len(item) < 10:
            continue
        raw_sname = item[1]
        if isinstance(raw_sname, (list, tuple)):
            raw_sname = (item[4] or (raw_sname[0] if raw_sname else 'indicator'))
        sname = str(raw_sname or item[4] or 'indicator')
        if sname in ('stop_lines', 'stop_price', 'target_price'):
            continue
        if 'signal' in sname.lower():
            continue
        plotinfo0 = item[9] if isinstance(item[9], dict) else {}
        line_names = list(
            plotinfo0.get('lines')
            or (item[3] if len(item) > 3 else None)
            or item[2]
            or [sname])
        overlap = bool(item[5])
        values = item[7]
        plotinfo = item[9] if isinstance(item[9], dict) else {}
        linestyle = plotinfo.get('linestyle') or {}
        try:
            array = np.asarray(values, dtype='float64')
        except (TypeError, ValueError):
            continue
        if array.ndim == 1:
            array = array.reshape(-1, 1)
        pane_id = 'main' if overlap else f'sub:{sname}'
        lower_names = [str(x).lower() for x in line_names]
        # Volume Profile（category='vp' 或列名 vp0..）→ kind='vp' overlay ✓
        vp_cols = [idx for idx, nm in enumerate(lower_names)
                   if nm.startswith('vp') and nm[2:].isdigit()]
        is_vp = (str(plotinfo0.get('category') or '').lower() == 'vp'
                 or (len(vp_cols) >= 2 and len(vp_cols) == len(line_names)))
        if is_vp and vp_cols:
            try:
                matrix = array[:, vp_cols]
                vp_rows = []
                for row_idx in range(matrix.shape[0]):
                    row_vals = []
                    for value in matrix[row_idx]:
                        number = float(value)
                        row_vals.append(number if math.isfinite(number) else None)
                    vp_rows.append(row_vals)
                overlays.append({
                    'kind': 'vp',
                    'id': f'{sname}:vp',
                    'name': sname,
                    'indicator': sname,
                    'overlap': overlap,
                    'pane': pane_id,
                    'columns': [line_names[idx] for idx in vp_cols],
                    'values': vp_rows,
                    'style': _clean_style(plotinfo0.get('vpstyle') or {}),
                })
                extra_cols = [c for c in range(array.shape[1])
                              if c not in set(vp_cols)]
                for column in extra_cols:
                    line_name = (str(line_names[column])
                                 if column < len(line_names)
                                 else f'{sname}_{column}')
                    if 'signal' in line_name.lower():
                        continue
                    if not _line_isplot(plotinfo0, line_name, column):
                        continue
                    overlays.append({
                        'kind': 'indicator',
                        'id': f'{sname}:{line_name}',
                        'name': line_name,
                        'indicator': sname,
                        'overlap': overlap,
                        'pane': pane_id,
                        'values': _line_values(array[:, column], stamps),
                        'style': _clean_style(linestyle.get(line_name, {})),
                    })
                continue
            except Exception:                                    # noqa: BLE001
                ...
        if {'open', 'high', 'low', 'close'}.issubset(set(lower_names)):
            try:
                pos = {str(x).lower(): i for i, x in enumerate(line_names)}
                oi, hi, li, ci = (pos['open'], pos['high'],
                                  pos['low'], pos['close'])
                bars_values = []
                for row_idx in range(array.shape[0]):
                    if row_idx >= len(stamps):
                        break
                    row = [array[row_idx, oi], array[row_idx, hi],
                           array[row_idx, li], array[row_idx, ci]]
                    if not all(math.isfinite(float(v)) for v in row):
                        continue
                    bars_values.append([int(stamps[row_idx]),
                                        [float(v) for v in row]])
                if bars_values:
                    overlays.append({
                        'kind': 'candles',
                        'id': f'{sname}:candles',
                        'name': sname,
                        'indicator': sname,
                        'overlap': overlap,
                        'pane': pane_id,
                        'values': bars_values,
                        'style': _clean_style(plotinfo0.get('candlestyle') or {}),
                    })
                # 同指标里除 OHLC 外的其它线仍按普通指标线处理
                extra_cols = [c for c in range(array.shape[1])
                              if c not in (oi, hi, li, ci)]
                for column in extra_cols:
                    line_name = (str(line_names[column])
                                 if column < len(line_names)
                                 else f'{sname}_{column}')
                    overlays.append({
                        'kind': 'indicator',
                        'id': f'{sname}:{line_name}',
                        'name': line_name,
                        'indicator': sname,
                        'overlap': overlap,
                        'pane': pane_id,
                        'values': _line_values(array[:, column], stamps),
                        'style': _clean_style(linestyle.get(line_name, {})),
                    })
                continue
            except Exception:                                    # noqa: BLE001
                ...
        if not overlap and not any(pane['id'] == pane_id for pane in panes):
            panes.append({
                'id': pane_id,
                'name': sname,
                'overlap': False,
                'height': plotinfo.get('height'),
            })
        for column in range(min(array.shape[1], len(line_names) or 1)):
            line_name = str(line_names[column]) if column < len(line_names) else f'{sname}_{column}'
            if 'signal' in line_name.lower():
                continue
            if not _line_isplot(plotinfo0, line_name, column):
                continue
            overlays.append({
                'kind': 'indicator',
                'id': f'{sname}:{line_name}',
                'name': line_name,
                'indicator': sname,
                'overlap': overlap,
                'pane': pane_id,
                'values': _line_values(array[:, column], stamps),
                'style': _clean_style(linestyle.get(line_name, {})),
            })
    return overlays, panes


def _indicator_overlays_from_dataset(strategy, stamps: list[int],
                                     contract_index: int = 0):
    overlays: list[dict] = []
    panes: list[dict] = [{'id': 'main', 'name': 'main', 'overlap': True}]
    datasets = getattr(strategy, '_btindicatordataset', None) or {}
    for name, dataset in datasets.items():
        if name in ('stop_price', 'target_price'):
            continue
        if 'signal' in str(name).lower():
            continue
        try:
            values = np.asarray(getattr(dataset, 'values', dataset),
                                dtype='float64')
        except Exception:                                        # noqa: BLE001
            continue
        if values.ndim == 1:
            values = values.reshape(-1, 1)
        plotinfo = getattr(dataset, '_plotinfo', None)
        overlap = bool(getattr(plotinfo, 'overlap', False)) if plotinfo is not None else False
        if isinstance(overlap, dict):
            overlap = any(bool(v) for v in overlap.values())
        line_names = list(getattr(dataset, 'lines', None) or [str(name)])
        pane_id = 'main' if overlap else f'sub:{name}'
        if not overlap and not any(pane['id'] == pane_id for pane in panes):
            panes.append({'id': pane_id, 'name': str(name), 'overlap': False})
        for column in range(min(values.shape[1], len(line_names) or 1)):
            line_name = str(line_names[column]) if column < len(line_names) else f'{name}_{column}'
            overlays.append({
                'kind': 'indicator',
                'id': f'{name}:{line_name}',
                'name': line_name,
                'indicator': str(name),
                'overlap': overlap,
                'pane': pane_id,
                'values': _line_values(values[:, column], stamps),
                'style': {},
            })
    return overlays, panes


def _misc_overlays(strategy, contract_index: int = 0) -> list[dict]:
    """参考线 / 色带 / 水印（从 plotinfo 元信息提取）✓"""
    overlays: list[dict] = []
    plot_datas = getattr(strategy, '_plot_datas', None)
    if not plot_datas or len(plot_datas) < 3 or not plot_datas[2]:
        return overlays
    seen_spans = set()
    seen_bands = set()
    contract_lists = plot_datas[2]
    items0 = (contract_lists[contract_index]
              if 0 <= contract_index < len(contract_lists) else [])
    for item in (items0 or []):
        if not isinstance(item, (list, tuple)) or len(item) < 10:
            continue
        plotinfo = item[9] if isinstance(item[9], dict) else {}
        for span in (plotinfo.get('spanstyle') or []):
            if not isinstance(span, dict):
                continue
            style = _clean_style(span)
            key = repr(sorted((style or {}).items(), key=lambda kv: str(kv[0])))
            if key in seen_spans:
                continue
            seen_spans.add(key)
            overlays.append({
                'kind': 'span',
                'id': f'span:{len(overlays)}',
                'name': 'span',
                'pane': 'main',
                'values': [],
                'style': style or {},
            })
        bands_raw = plotinfo.get('bandstyle') or (
            item[12] if len(item) > 12 else []) or []
        try:
            if hasattr(bands_raw, '__iter__') and not isinstance(bands_raw, (str, dict, bytes)):
                bands_iter = list(bands_raw)
            else:
                bands_iter = [bands_raw]
        except Exception:                                        # noqa: BLE001
            bands_iter = []
        for band in bands_iter:
            if isinstance(band, dict):
                raw = dict(band)
            else:
                raw = {}
                for attr in ('lower', 'upper', 'fill_color', 'fill_alpha',
                             'line_color', 'level'):
                    value = getattr(band, attr, None)
                    if value is None and attr == 'fill_color':
                        value = getattr(band, 'color', None)
                    if value is not None and not callable(value):
                        raw[attr] = value
            if not raw:
                continue
            style = _clean_style(raw)
            key = repr(sorted((style or {}).items(), key=lambda kv: str(kv[0])))
            if key in seen_bands:
                continue
            seen_bands.add(key)
            overlays.append({
                'kind': 'band',
                'id': f'band:{len(overlays)}',
                'name': 'band',
                'pane': 'main',
                'values': [],
                'style': style or {},
            })
        table_style = plotinfo.get('tablestyle')
        if table_style:
            if isinstance(table_style, dict):
                ts = dict(table_style)
            else:
                ts = {}
                for attr in ('position', 'headings', 'rows', 'header', 'width',
                             'height', 'draggable', 'margin_x', 'margin_y'):
                    value = getattr(table_style, attr, None)
                    if value is not None:
                        ts[attr] = value
            if ts and ts.get('show', True) is not False:
                headings = list(ts.get('headings') or [])
                rows = []
                raw_rows = ts.get('rows')
                if isinstance(raw_rows, (list, tuple)):
                    for row in raw_rows:
                        if isinstance(row, (list, tuple)):
                            rows.append([str(cell) for cell in row])
                if not rows:
                    hook = plotinfo.get('table_rows')
                    if callable(hook):
                        try:
                            dynamic = hook() or []
                        except Exception:                        # noqa: BLE001
                            dynamic = []
                        for row in dynamic:
                            if isinstance(row, (list, tuple)) and len(row) >= 2:
                                rows.append([str(row[0]), str(row[1])])
                            elif isinstance(row, dict):
                                rows.append([
                                    str(row.get('label') or row.get('name') or ''),
                                    str(row.get('value', ''))])
                if headings or rows:
                    if not headings and rows:
                        headings = ['项目', '值']
                    raw_sname = item[1]
                    if isinstance(raw_sname, (list, tuple)):
                        raw_sname = item[4] or (raw_sname[0] if raw_sname else 'table')
                    overlays.append({
                        'kind': 'table',
                        'id': f'table:{len(overlays)}',
                        'name': str(item[4] or raw_sname or 'table'),
                        'pane': '',
                        'values': [],
                        'style': {
                            'header': str(ts.get('header') or ''),
                            'position': str(ts.get('position') or 'top-right'),
                            'headings': [str(x) for x in headings],
                            'rows': rows,
                            'width': ts.get('width', 0.24),
                            'height': ts.get('height', 0.24),
                        },
                    })
        watermark = plotinfo.get('watermark')
        if watermark:
            text = ''
            font_size = 44
            if isinstance(watermark, str):
                text = watermark
            else:
                text = str(getattr(watermark, 'text', '') or '')
                vars_ = getattr(watermark, 'vars', None)
                if isinstance(vars_, dict):
                    text = str(vars_.get('text') or vars_.get('content')
                               or text)
                    try:
                        font_size = int(vars_.get('font_size') or font_size)
                    except (TypeError, ValueError):
                        ...
                if not text and not isinstance(watermark, str):
                    text = str(watermark)
            if text.strip():
                overlays.append({
                    'kind': 'watermark',
                    'id': 'watermark',
                    'name': 'watermark',
                    'pane': 'main',
                    'values': [],
                    'style': {'text': text.strip(),
                              'font_size': font_size},
                })
    return overlays


def _account_overlays(strategy, stamps: list[int]) -> tuple[list[dict], list[dict]]:
    """权益 / 回撤曲线 → ChartModel overlay / pane（P1 验收补齐）✓"""
    try:
        raw = getattr(strategy, 'profits', None)
        if raw is None:
            raw = strategy._account.get_profits()
        equity = np.asarray(pd.Series(raw), dtype='float64').reshape(-1)
    except Exception:                                        # noqa: BLE001
        return [], []
    count = min(len(equity), len(stamps))
    if count <= 0:
        return [], []
    values = equity[:count]
    finite = np.where(np.isfinite(values), values, np.nan)
    peak = pd.Series(finite).cummax().to_numpy(dtype='float64')
    with np.errstate(divide='ignore', invalid='ignore'):
        drawdown = np.where((peak != 0) & np.isfinite(peak),
                            finite / peak - 1.0, np.nan)
    overlays = [
        {
            'kind': 'equity',
            'id': 'account:equity',
            'name': 'equity',
            'indicator': 'account',
            'overlap': False,
            'pane': 'sub:equity',
            'values': _line_values(finite, stamps[:count]),
            'style': {'line_color': '#2196f3', 'line_width': 2,
                      'unit': 'currency'},
        },
        {
            'kind': 'drawdown',
            'id': 'account:drawdown',
            'name': 'drawdown',
            'indicator': 'account',
            'overlap': False,
            'pane': 'sub:drawdown',
            'values': _line_values(drawdown, stamps[:count]),
            'style': {'line_color': '#ef5350', 'line_width': 1,
                      'unit': 'ratio'},
        },
    ]
    panes = [
        {'id': 'sub:equity', 'name': 'equity', 'overlap': False},
        {'id': 'sub:drawdown', 'name': 'drawdown', 'overlap': False},
    ]
    return overlays, panes


def _stop_overlays(strategy, stamps: list[int], kline=None) -> list[dict]:
    overlays: list[dict] = []
    dataset = getattr(strategy, '_btklinedataset', None) or {}
    items = [kline] if kline is not None else list(dataset.values())
    for kline in items:
        setting = getattr(kline, '_klinesetting', None)
        if setting is None or not getattr(setting, 'isstop', False):
            continue
        stop_lines = getattr(setting, 'stop_lines', None)
        if stop_lines is None:
            continue
        symbol = str(getattr(kline, 'symbol', '') or '')
        prepared = []
        raw_values = {}
        for field, color in (('stop_price', '#ef5350'),
                             ('target_price', '#26a69a')):
            try:
                source = getattr(stop_lines, field, None)
                if source is None and hasattr(stop_lines, 'pandas_object'):
                    source = stop_lines.pandas_object.get(field)
                if source is None:
                    continue
                values = getattr(source, 'values', source)
                points = _line_values(values, stamps)
                finite = [float(v) for _t, v in points if v is not None]
                if not finite:
                    continue
                raw_values[field] = np.asarray(values, dtype='float64').reshape(-1)
                prepared.append((field, color, points))
            except Exception:                                    # noqa: BLE001
                continue
        # 目标线与止损线完全相同（或全其实只剩止损）→ 不重复画目标线 ✓
        if 'stop_price' in raw_values and 'target_price' in raw_values:
            try:
                if np.allclose(raw_values['stop_price'],
                               raw_values['target_price'], equal_nan=True):
                    prepared = [item for item in prepared
                                if item[0] != 'target_price']
            except Exception:                                    # noqa: BLE001
                ...
        for field, color, points in prepared:
            overlays.append({
                'kind': 'stop',
                'id': f'{symbol}:{field}',
                'name': field,
                'pane': 'main',
                'values': points,
                'style': {'line_color': color, 'line_dash': 'dashed'},
            })
    return overlays


def _signal_markers(strategy, bars: list[dict],
                    contract_index: int = 0) -> list[dict]:
    """从策略信号线（名称含 signal）提取买卖信号 markers（含 signal_texts 文本）✓"""
    markers: list[dict] = []
    plot_datas = getattr(strategy, '_plot_datas', None)
    if not plot_datas or len(plot_datas) < 3 or not plot_datas[2]:
        return markers
    contract_lists = plot_datas[2]
    items0 = (contract_lists[contract_index]
              if 0 <= contract_index < len(contract_lists) else [])
    for item in (items0 or []):
        if not isinstance(item, (list, tuple)) or len(item) < 8:
            continue
        plotinfo = item[9] if len(item) > 9 and isinstance(item[9], dict) else {}
        line_names = list(
            plotinfo.get('lines')
            or (item[3] if len(item) > 3 else None)
            or item[2]
            or [item[1]])
        try:
            array = np.asarray(item[7], dtype='float64')
        except (TypeError, ValueError):
            continue
        if array.ndim == 1:
            array = array.reshape(-1, 1)
        base_name = str(item[1] or item[4] or '')
        if ('signal' in base_name.lower()
                and not any('signal' in str(x).lower() for x in line_names)):
            # 单独的信号指标（例如 self.long_signal = ma.cross_up(...),
            # 内层 wrapper 线名是 pta_cross_up）→ 用数据集 sname 当信号名 ✓
            line_names = [base_name]
        texts_map = plotinfo.get('signal_texts') or {}
        text_by_name = {}
        try:
            for key, value in texts_map.items():
                text_by_name[str(key)] = value
        except Exception:                                        # noqa: BLE001
            text_by_name = {}
        for col in range(min(array.shape[1], len(line_names) or 1)):
            name = (str(line_names[col]) if col < len(line_names)
                    else str(item[1] or 'signal'))
            lowered = name.lower().replace('_', '')
            if 'signal' not in lowered:
                continue
            if not _line_isplot(plotinfo, name, col):
                continue
            text_array = text_by_name.get(name)
            if text_array is None:
                for key, value in text_by_name.items():
                    if key.lower().replace('_', '') == lowered:
                        text_array = value
                        break
            if 'exitshort' in lowered:
                force_short = False
            elif 'exitlong' in lowered:
                force_short = True
            elif 'short' in lowered or 'sell' in lowered:
                force_short = True
            else:
                force_short = None
            for index, value in enumerate(array[:, col]):
                if index >= len(bars) or not math.isfinite(float(value)) or value == 0:
                    continue
                bar = bars[index]
                buy = (value > 0) if force_short is None else (not force_short)
                price = bar.get('low') if buy else bar.get('high')
                text = ''
                if text_array is not None:
                    try:
                        raw_text = text_array[index]
                        if raw_text is not None and not (isinstance(raw_text, float)
                                                         and math.isnan(raw_text)):
                            text = str(raw_text).strip()
                            if text.lower() == 'nan':
                                text = ''
                    except Exception:                            # noqa: BLE001
                        text = ''
                if not text and 'exit' not in lowered:
                    text = 'B' if buy else 'S'
                markers.append({
                    'kind': 'signal',
                    'time': int(bar['time']),
                    'index': int(index),
                    'symbol': str(bar.get('symbol', '')),
                    'action': 'signal',
                    'side': 'long' if buy else 'short',
                    'shape': 'arrowUp' if buy else 'arrowDown',
                    'position': 'belowBar' if buy else 'aboveBar',
                    'color': '#26a69a' if buy else '#ef5350',
                    'text': text,
                    'price': price,
                    'pnl': None,
                    'signal_name': name,
                })
    return markers


def _trade_markers(strategy, bars: list[dict], stamps: list[int],
                   symbol_filter: str = '') -> list[dict]:
    history_frames = _extract_history_frames(strategy)
    if symbol_filter and len(history_frames) > 1:
        matched = [(name, frame) for name, frame in history_frames
                   if str(name) == str(symbol_filter)]
        if matched:
            history_frames = matched
    equity = getattr(strategy, 'profits', None)
    index = equity.index if isinstance(equity, pd.Series) else None
    markers: list[dict] = []
    for symbol, frame in history_frames:
        if frame is None or not len(frame):
            continue
        positions = frame['positions'] if 'positions' in frame.columns else []
        cum = frame['cum_profits'] if 'cum_profits' in frame.columns else []
        sizes = frame['sizes'] if 'sizes' in frame.columns else []
        trades = _state_machine_trades(positions, cum, sizes,
                                       index=index, symbol=symbol)
        for trade in trades:
            open_idx = trade.get('open_index')
            close_idx = trade.get('close_index')
            side = trade.get('side')
            for idx, action in ((open_idx, 'open'), (close_idx, 'close')):
                if idx is None or idx < 0 or idx >= len(bars):
                    continue
                bar = bars[idx]
                timestamp = int(bar['time'])
                price = bar.get('close')
                if action == 'open':
                    shape = 'arrowUp' if side == 'long' else 'arrowDown'
                    position = 'belowBar' if side == 'long' else 'aboveBar'
                    color = '#26a69a' if side == 'long' else '#ef5350'
                    text = 'B' if side == 'long' else 'S'
                else:
                    shape = 'arrowDown' if side == 'long' else 'arrowUp'
                    position = 'aboveBar' if side == 'long' else 'belowBar'
                    color = '#ef5350' if side == 'long' else '#26a69a'
                    text = 'X'
                markers.append({
                    'time': timestamp,
                    'index': int(idx),
                    'symbol': symbol,
                    'action': action,
                    'side': side,
                    'shape': shape,
                    'position': position,
                    'color': color,
                    'text': text,
                    'price': price,
                    'pnl': trade.get('pnl') if action == 'close' else None,
                })
    markers.sort(key=lambda item: (item.get('time', 0), item.get('index', 0)))
    return markers


def extract_chart_model(strategy, *, version: str = '1',
                       contract_index: int = 0) -> ChartModel:
    """从已完成回测的策略实例提取 ``ChartModel`` ✓

    ``contract_index``：多合约策略按第 N 个 K 线/绘图分组提取。
    """
    klines = getattr(strategy, '_btklinedataset', None) or {}
    kline_items = list(klines.values())
    kline = None
    if 0 <= contract_index < len(kline_items):
        kline = kline_items[contract_index]
    if kline is None:
        kline = next(iter(kline_items), None)
    if kline is None:
        kline = getattr(strategy, 'kline', None)
    bars, stamps = (_bar_records_cached(kline)
                    if kline is not None else ([], []))
    symbol = str(getattr(kline, 'symbol', '') or '') if kline is not None else ''
    cycle = int(getattr(kline, 'cycle', 0) or 0) if kline is not None else 0
    overlays, panes = _indicator_overlays_from_plot_datas(
        strategy, stamps, contract_index)
    if not overlays:
        overlays, panes = _indicator_overlays_from_dataset(
            strategy, stamps, contract_index)
    overlays += _stop_overlays(strategy, stamps, kline=kline)
    outer_equity, outer_panes = _account_overlays(strategy, stamps)
    overlays += outer_equity
    for _pane in outer_panes:
        if not any(item.get('id') == _pane['id'] for item in panes):
            panes.append(_pane)
    overlays += _misc_overlays(strategy, contract_index)
    markers = _trade_markers(strategy, bars, stamps,
                             symbol_filter=symbol)
    markers += _signal_markers(strategy, bars, contract_index)
    meta = {
        'strategy': strategy.__class__.__name__,
        'symbol': symbol,
        'cycle': cycle,
        'bars': len(bars),
        'timeframe': '1s',
        'source': 'minibt.viz.extract',
    }
    model = ChartModel(version=str(version), symbol=symbol, bars=bars,
                       panes=panes, overlays=overlays, markers=markers,
                       meta=meta)
    model.validate(check_json=False)
    return model
