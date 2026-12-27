# coding: utf-8
"""在线静态取数：天勤「占位表」不能当成 K 线推给图表（用户 2026-12-26）

现象：本地图表点自选里的在线合约 → **一根 K 线 + 一根成交量，时间轴 1970**。
复现（REPL）：::

    frame = DataFrame(datetime=0, open/high/low/close=0.0)
    shift_timezone(frame, 8)['datetime'] → 28800000000000   # 0 + 8h
    bars_from_frame(...) → N 根 time=28800（1970-01-01 08:00）

`shift_timezone` 把占位行的 `datetime = 0` 统一 +8h → 28800，
`seconds > 0` 拦不住 → 占位表被当成 10000 根真实 K 线推给图表；
LWC 看它们时间全一样 → 只剩一根 K 线 / 一根成交量 / 时间轴 1970 ✗
"""
from __future__ import annotations

import json
import time

import pandas as pd
import pytest


def _placeholder_frame(rows: int = 5) -> pd.DataFrame:
    """天勤 get_kline_serial 刚建好时的定长占位表（datetime=0、OHLC=0）"""
    return pd.DataFrame({
        'datetime': [0] * rows,
        'open': [0.0] * rows, 'high': [0.0] * rows,
        'low': [0.0] * rows, 'close': [0.0] * rows,
        'volume': [0.0] * rows,
    })


def _real_frame(rows: int = 5) -> pd.DataFrame:
    times = pd.date_range('2026-12-25 22:50', periods=rows, freq='min')
    return pd.DataFrame({
        'datetime': times,
        'open': [5056.0 + i for i in range(rows)],
        'high': [5057.0 + i for i in range(rows)],
        'low': [5055.0 + i for i in range(rows)],
        'close': [5057.0 + i for i in range(rows)],
        'volume': [100.0] * rows,
    })


# ------------------------------------------------------------------ protocol
def test_placeholder_rows_are_dropped_after_timezone_shift():
    """★ 占位行（datetime=0 → +8h → 28800）必须被当成无效 ✓"""
    from minibt.desk import protocol
    from minibt.desk.feeds import shift_timezone

    shifted = shift_timezone(_placeholder_frame(), offset_hours=8)
    assert int(shifted['datetime'].iloc[0]) == 28800 * 10 ** 9
    assert protocol.bars_from_frame(shifted) == []
    # 逐行兜底同款
    assert protocol._bars_from_frame_rows(shifted) == []
    assert protocol.to_seconds(28800) == 0


def test_real_bars_still_convert():
    from minibt.desk import protocol
    from minibt.desk.feeds import shift_timezone

    bars = protocol.bars_from_frame(shift_timezone(_real_frame(), 8))
    assert len(bars) == 5
    assert bars[0]['time'] > protocol.MIN_VALID_SECONDS
    assert 2026 == time.gmtime(bars[0]['time']).tm_year


# ------------------------------------------------------------------ 命令层
class _Feed:
    kind = 'futures'
    channel = 'futures'

    def __init__(self, frames):
        self.frames = list(frames)
        self.calls = []

    def available(self):
        return True

    def klines(self, symbol, cycle, length=500):
        self.calls.append((symbol, cycle, length))
        if len(self.frames) > 1:
            return self.frames.pop(0).copy()
        return self.frames[0].copy()


def _desk(tmp_path, monkeypatch):
    from minibt.desk.app import Desk
    monkeypatch.setenv('MINIBT_DESK_DATAS', str(tmp_path))
    monkeypatch.setenv('MINIBT_DESK_GOVERNANCE', str(tmp_path / '.gov.json'))
    desk = Desk(offline=True, log_to_stdout=False)
    desk.log_to_ui = True
    desk._booted = True
    desk._sent = []
    desk.sender = desk._sent.append
    return desk


def _patches(desk):
    out = []
    for script in getattr(desk, '_sent', []):
        try:
            out.append(json.loads(script[script.index('(') + 1:
                                        script.rindex(')')]))
        except Exception:                                    # noqa: BLE001 S112
            continue
    return out


def test_local_load_symbol_waits_until_series_is_filled(tmp_path,
                                                         monkeypatch):
    """★ 前两次还是占位表 → 等它填好再取（不能把 1970 推给图表）✓"""
    from minibt.desk import commands_local

    monkeypatch.setattr(commands_local, 'ONLINE_READY_SECONDS', 2.0)
    feed = _Feed([_placeholder_frame(), _placeholder_frame(), _real_frame()])
    desk = _desk(tmp_path, monkeypatch)
    desk.feeds = [feed]
    try:
        desk._on_local_load_symbol({
            'symbol': 'DCE.v2701', 'page': 'local:1', 'cell': 0,
            'cycle': 60, 'length': 10000})
        kline = [item for item in _patches(desk)
                 if item.get('type') == 'local_kline']
        assert kline, '没有推 local_kline'
        bars = kline[-1]['bars']
        assert len(bars) == 5
        # ★ 时间戳是 2026 年，不是 1970 ✓
        assert all(bar['time'] > 1_000_000_000 for bar in bars)
        assert len(feed.calls) >= 3            # 重试过 ✓
    finally:
        desk.close()


def test_local_load_symbol_reports_failure_when_only_placeholders(
        tmp_path, monkeypatch):
    """一直只有占位表 → 明确报错，**不推空 K 线、不弹「已加载」** ✓"""
    from minibt.desk import commands_local

    monkeypatch.setattr(commands_local, 'ONLINE_READY_SECONDS', 0.3)
    feed = _Feed([_placeholder_frame()])
    desk = _desk(tmp_path, monkeypatch)
    desk.feeds = [feed]
    try:
        desk._on_local_load_symbol({
            'symbol': 'DCE.pp2701', 'page': 'local:1', 'cell': 0,
            'cycle': 60, 'length': 10000})
        patches = _patches(desk)
        assert not [item for item in patches
                    if item.get('type') == 'local_kline']
        status = [item for item in patches
                  if item.get('type') == 'market_status']
        assert status and status[-1]['status'] == 'failed'
        assert '预热' in status[-1]['reason']
    finally:
        desk.close()


def test_frontend_ignores_1970_stamped_bars():
    """前端兜底：时间戳是 1970 → 整份丢掉 + 提示（绝不再画成一根 K 线）✓"""
    from pathlib import Path

    page = Path('jslib/src/desk/local-chart-page.ts').read_text(
        encoding='utf-8')
    at = page.index('const bars = payload.bars || [];')
    block = page[at:at + 700]
    assert 'const lastStamp = Number(bars[bars.length - 1]?.time) || 0;' \
        in block
    assert 'if (lastStamp > 0 && lastStamp < 315532800)' in block
    assert '1970 年 · 占位数据' in block
