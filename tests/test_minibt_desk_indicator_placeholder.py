# -*- coding: utf-8 -*-
"""指标计算前会丢掉天勤**占位行** ✓

用户 2026-12-17：布局1 格 1 的 `kand.sma` 只剩标签、数值固定 `0.000`、图上没均线。

根因：天勤 `get_kline_serial` 返回**定长占位表**（datetime=0 / OHLC NaN）。
图表 `bars_from_frame()` 会丢掉占位行（蜡烛正常），但指标是拿原始表算的 →
指标尾部一堆 `[0, null]` 点 → LWC `setData` 时间不递增 → 线画不出来；
图例取最后一个点 = null → 前端 `Number(null)` = 0 → 一直 0.000。
"""
from __future__ import annotations

import pytest

from minibt.desk import indicator_catalog as cat
from minibt.desk.protocol import drop_placeholder_bars


def _placeholder_frame(real: int = 380, total: int = 500):
    pd = pytest.importorskip('pandas')
    np = pytest.importorskip('numpy')
    times = pd.date_range('2026-12-17 09:00', periods=total, freq='2min',
                          tz='UTC')
    close = [5080.0] * real + [np.nan] * (total - real)
    stamps = list(times[:real]) + [0] * (total - real)
    return pd.DataFrame({
        'datetime': stamps,
        'open': close, 'high': close, 'low': close, 'close': close,
        'volume': [100.0] * real + [np.nan] * (total - real),
    })


def test_drop_placeholder_bars():
    frame = _placeholder_frame()
    assert len(frame) == 500
    trimmed = drop_placeholder_bars(frame)
    assert len(trimmed) == 380              # 占位行全丢掉 ✓
    assert trimmed['close'].notna().all()


def test_drop_placeholder_bars_keeps_normal_frame():
    pd = pytest.importorskip('pandas')
    times = pd.date_range('2026-12-17 09:00', periods=30, freq='1min', tz='UTC')
    frame = pd.DataFrame({
        'datetime': list(times), 'open': [1.0] * 30, 'high': [2.0] * 30,
        'low': [0.5] * 30, 'close': [1.5] * 30, 'volume': [10.0] * 30,
    })
    assert len(drop_placeholder_bars(frame)) == 30     # 没占位行 → 原样 ✓


def test_kand_sma_has_no_null_tail():
    """`kand.sma` 在带占位行的 frame 上算 → 尾部不能再是 null ✓"""
    frame = _placeholder_frame()
    errors: dict = {}
    items = cat.compute(frame, ['kand_sma'], {'kand_sma': {'period': 20}},
                        limit=600, errors=errors)
    assert not errors
    assert len(items) == 1
    data = items[0]['data']
    assert len(data) == 380                 # 只留真实 K 线 ✓
    assert data[-1][1] is not None          # 最后一点有值（不再 null → 0.000）✓
    assert data[-1][1] == pytest.approx(5080.0)
    # 时间必须严格递增（LWC setData 的硬要求）✓
    stamps = [row[0] for row in data]
    assert stamps == sorted(stamps)
    assert len(set(stamps)) == len(stamps)
    assert stamps[0] > 0
