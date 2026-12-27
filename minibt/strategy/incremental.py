# -*- coding: utf-8 -*-
"""实盘 / 回放指标增量更新原型（P1-3 起步）。

策略默认行为不变（``_execute_live_trading`` 仍走完整 ``_strategy_init()``）。
需要增量更新时可开启：

    self.incremental_indicators = True
    # 或环境变量 MINIBT_INCREMENTAL_LIVE=1

实现：复用 ``multi_period.recompute_indicator_last`` 的 ``_bt_recompute`` 元信息，
只在**尾部窗口**上重算最后一根指标值并写回现有指标序列；任何一项无法安全
增量（例如跨指标信号、算子、缺少元信息）就返回 ``False``，调用方自动回退
全量 ``_strategy_init()`` ✓

说明：窗口整体滑动 / 缩短不做增量，统一返回 ``False`` 回退全量；因为
RSI / Wilder 类指标是路径依赖的，丢弃首根后历史序列并非平移不变，
只搬移旧值会导致与全量重算存在微小偏差 ✓
"""
from __future__ import annotations

import os
from typing import Any

import numpy as np
import pandas as pd

__all__ = ['incremental_enabled', 'refresh_indicators_incremental']


def incremental_enabled(strategy) -> bool:
    if getattr(strategy, 'incremental_indicators', False):
        return True
    return str(os.environ.get('MINIBT_INCREMENTAL_LIVE', '')).strip().lower() in (
        '1', 'true', 'yes', 'on')


def _default_kline(strategy):
    klines = getattr(strategy, '_btklinedataset', None) or {}
    try:
        return next(iter(klines.values()), None)
    except Exception:                                            # noqa: BLE001
        return None


def _kline_for_dataset(strategy, dataset, default_kline):
    try:
        kline = getattr(dataset, 'kline', None)
        if kline is not None:
            klines = getattr(strategy, '_btklinedataset', None) or {}
            # 只接受当前数据集合里的 KLine（`dataset.kline` 在部分
            # runner / 回放场景可能指向旧副本 → 会拿到旧值 ✗）
            if any(kline is item for item in klines.values()):
                return kline
    except Exception:                                            # noqa: BLE001
        ...
    return default_kline


def _write_last_value(dataset, row) -> bool:
    """把最后一根增量值写回 dataset（不重建对象，用户属性保持同一引用）✓"""
    value = np.asarray(row, dtype=float).reshape(-1)
    try:
        shape = tuple(getattr(dataset, 'shape', ()) or ())
    except Exception:                                            # noqa: BLE001
        shape = ()
    try:
        last_label = dataset.index[-1]
        if len(shape) == 1:
            if value.size < 1:
                return False
            # 用 index 标签（最后一个 label）赋值：不会像 `dataset[-1]` 那样
            # 把 -1 当成新标签追加一行导致长度变化 ✗
            dataset.loc[last_label] = float(value[0])
            return len(dataset) == shape[0]
        if len(shape) == 2:
            columns = shape[1]
            if value.size < columns:
                # 多行输出可能返回 (rows, cols) 展平
                if len(value) % columns == 0 and len(value) // columns >= shape[0]:
                    value = value[-columns:]
                else:
                    return False
            dataset.loc[last_label, :] = value[:columns]
            return len(dataset) == shape[0]
    except Exception:                                            # noqa: BLE001
        return False
    return False


def _append_value(dataset, row) -> bool:
    """给 dataset 追加最后一根（长度 +1）并保持用户属性引用不变 ✓"""
    value = np.asarray(row, dtype=float).reshape(-1)
    try:
        shape = tuple(getattr(dataset, 'shape', ()) or ())
        old_len = len(dataset)
        last_label = dataset.index[-1]
        new_label = (last_label + 1 if isinstance(last_label, (int, np.integer))
                     else old_len)
        if len(shape) == 1:
            dataset.loc[new_label] = float(value[0])
            return len(dataset) == old_len + 1
        if len(shape) == 2:
            columns = shape[1]
            if value.size < columns:
                if len(value) % columns == 0 and len(value) // columns >= shape[0]:
                    value = value[-columns:]
                else:
                    return False
            dataset.loc[new_label, :] = value[:columns]
            return len(dataset) == old_len + 1
    except Exception:                                            # noqa: BLE001
        return False
    return False


def _recompute_last_with_replacements(strategy, dataset, kline, frame, tail):
    """信号类指标（cross_up / cross_down 等）用尾部替换重算最后一根 ✓

    ``multi_period.recompute_indicator_last`` 对跨指标信号（source 是另一个
    指标而不是 KLine 列名）会返回 None；这里按对象身份把依赖的指标数据集和
    K 线列替换成等长尾部 Series，再调用同一个 ``_bt_recompute.wrapper``。
    """
    meta = getattr(dataset, '_bt_recompute', None)
    if not isinstance(meta, dict):
        return None
    wrapper = meta.get('wrapper')
    call = meta.get('call')
    if wrapper is None or not call:
        return None
    try:
        args, kwargs = call
        args = tuple(args or ())
        kwargs = dict(kwargs or {})
    except Exception:                                        # noqa: BLE001
        return None
    if not args:
        return None
    tail_len = len(tail)
    replacements = {}
    try:
        for name, other in (getattr(strategy, '_btindicatordataset', None) or {}).items():
            values = np.asarray(getattr(other, 'values', other), dtype='float64')
            if values.ndim == 2:
                if values.shape[1] == 1:
                    values = values[:, 0]
                else:
                    values = values[:, -1]
            if len(values) >= tail_len:
                replacements[id(other)] = pd.Series(
                    values[-tail_len:]).reset_index(drop=True)
    except Exception:                                        # noqa: BLE001
        ...
    try:
        for col in ('datetime', 'open', 'high', 'low', 'close', 'volume'):
            if col not in tail.columns:
                continue
            line_obj = getattr(kline, col, None)
            if line_obj is not None:
                replacements[id(line_obj)] = pd.Series(
                    tail[col].to_numpy()).reset_index(drop=True)
    except Exception:                                        # noqa: BLE001
        ...
    new_args = []
    for arg in args:
        replacement = replacements.get(id(arg))
        if replacement is not None:
            new_args.append(replacement)
        else:
            new_args.append(arg)
    params = dict(kwargs)
    try:
        params.update(dict(getattr(dataset, 'params', None) or {}))
    except Exception:                                        # noqa: BLE001
        ...
    params.pop('id', None)
    try:
        new = wrapper(new_args[0], *new_args[1:], **params)
    except Exception:                                        # noqa: BLE001
        return None
    try:
        values = np.asarray(getattr(new, 'values', new), dtype='float64')
    except (TypeError, ValueError):
        return None
    if values.ndim == 0:
        return values.reshape(1)
    if not len(values):
        return None
    row = values[-1]
    if np.ndim(row) == 0:
        return np.asarray([float(row)])
    return np.asarray(row, dtype='float64').reshape(-1)


def refresh_indicators_incremental(strategy, *, window: int = 600) -> bool:
    """增量刷新策略指标最后一根（有限记忆严格一致，其它自动回退）✓

    Returns:
        True: 所有指标都已安全增量更新；
        False: 存在无法安全增量的指标 / 没有指标 → 调用方应回退全量重算。
    """
    datasets = getattr(strategy, '_btindicatordataset', None) or {}
    if not datasets:
        return False
    try:
        from . import multi_period as _mp
    except Exception:                                            # noqa: BLE001
        return False
    try:
        window = int(window or 0)
    except (TypeError, ValueError):
        window = 600
    default_kline = _default_kline(strategy)
    if default_kline is None:
        return False
    updated = 0
    pending_stamps = {}
    temp_cache: dict[int, Any] = {}
    for name, dataset in list(datasets.items()):
        if name in ('stop_price', 'target_price'):
            continue
        meta = getattr(dataset, '_bt_recompute', None)
        if not isinstance(meta, dict):
            return False
        kline = _kline_for_dataset(strategy, dataset, default_kline)
        if kline is None:
            return False
        frame = getattr(kline, 'pandas_object', None)
        if frame is None or len(frame) == 0:
            return False
        try:
            ds_len = len(dataset)
            frame_len = len(frame)
        except Exception:                                        # noqa: BLE001
            return False
        try:
            stamp_key = (str(frame['datetime'].iloc[0]),
                         str(frame['datetime'].iloc[-1]))
        except Exception:                                        # noqa: BLE001
            return False
        cached_stamp = getattr(kline, '_incremental_stamp', None)
        append_mode = False
        if ds_len == frame_len:
            # 等长：只允许同一批时间戳下更新最后一根（同根 tick / 形成中 bar）
            if cached_stamp is not None and cached_stamp != stamp_key:
                return False
        elif ds_len + 1 == frame_len:
            # 追加一根：首根时间必须保持不变，且之前记录过基线
            if cached_stamp is None or cached_stamp[0] != stamp_key[0]:
                return False
            append_mode = True
        else:
            # 缩短 / 窗口整体滑动 → 需要搬移历史，回退全量
            return False
        sliced = frame.iloc[-window:].reset_index(drop=True) if (
            window > 0 and len(frame) > window) else frame.reset_index(drop=True)
        meta0 = getattr(dataset, '_bt_recompute', None)
        source_is_dataset = False
        try:
            _call_args = meta0['call'][0]
            if not isinstance(_call_args, (tuple, list)):
                _call_args = (_call_args,)
            dataset_objs = list(datasets.values())
            source_is_dataset = any(
                any(arg is other for arg in _call_args)
                for other in dataset_objs)
        except Exception:                                        # noqa: BLE001
            source_is_dataset = False
        if source_is_dataset:
            last = _recompute_last_with_replacements(
                strategy, dataset, kline, frame, sliced)
        else:
            temp = temp_cache.get(id(kline))
            if temp is None:
                temp = _mp.make_recompute_kline(kline, sliced)
                temp_cache[id(kline)] = temp
            last = _mp.recompute_indicator_last(
                dataset, kline, sliced, temp_kline=temp)
            if last is None:
                last = _recompute_last_with_replacements(
                    strategy, dataset, kline, frame, sliced)
        if last is None or not np.all(np.isfinite(last) | np.isnan(last)):
            return False
        if append_mode:
            if not _append_value(dataset, last):
                return False
        elif not _write_last_value(dataset, last):
            return False
        pending_stamps[kline] = stamp_key
        updated += 1
    if updated <= 0:
        return False
    for kline, stamp_key in pending_stamps.items():
        try:
            kline._incremental_stamp = stamp_key
        except Exception:                                        # noqa: BLE001
            ...
    return True
