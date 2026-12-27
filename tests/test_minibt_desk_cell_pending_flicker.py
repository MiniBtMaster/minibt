"""多布局格 2..N：完整库指标后台计算期间不能推 pending 缺项快照（否则副图闪烁）✓

用户 2026-12-16 实测：左右布局格 2 PP2701 + MACD（目录指标）副图反复消失出现。
根因：格 2..N 的节拍器把 `pending=True`（只含内置线、缺后台计算的 MACD）
快照也推给前端；前端 pending_keys 为空 → 删掉旧线 / 副图；后台线程算完推
完整补丁又加回来 → 每拍反复闪。
"""
from __future__ import annotations

import os

import pandas as pd

os.environ.setdefault('MINIBT_DESK_NO_INDEX', '1')


def _frame(rows: int = 80) -> pd.DataFrame:
    times = pd.date_range('2026-12-16 09:00', periods=rows, freq='min',
                          tz='UTC')
    close = [100.0 + i * 0.1 for i in range(rows)]
    return pd.DataFrame({
        'datetime': times,
        'open': close, 'high': [v + 1 for v in close],
        'low': [v - 1 for v in close], 'close': close,
        'volume': [10.0] * rows,
        'volume_multiple': [10.0] * rows,
        'symbol': ['SHFE.pp2701'] * rows,
        'duration': [60] * rows,
    })


class _Feed:
    kind = 'futures'
    api = None

    def available(self):
        return True

    def klines(self, symbol, cycle, length):
        return _frame()

    def spec(self, symbol):
        return None


def _desk(monkeypatch):
    from minibt.desk.app import Desk

    desk = Desk.__new__(Desk)
    desk.feeds = [_Feed()]
    desk.tabs = {}
    desk.patched = []
    desk.push = lambda patch: desk.patched.append(patch)
    desk.push_log = lambda *a, **k: None
    desk.data_length = lambda: 500
    desk.tab_length = lambda info=None: 500
    desk._cell_trade_at = 1e18
    desk._chart_update_interval_ms = lambda: 1000
    desk._with_saved_params = lambda items: items
    desk._apply_indicator_styles = lambda payload, items: None
    desk._apply_overlay_override = lambda payload, items: None
    spawned: list[dict] = []
    monkeypatch.setattr(
        desk, '_spawn_cell_custom',
        lambda tab, sym, cell, frame, custom, payload, limit=600, errors=None,
               **kwargs:
            spawned.append({'cell': cell, 'custom': list(custom),
                            'payload': dict(payload)}))
    desk._spawned = spawned
    symbol = 'SHFE.rb2610'
    info = {
        'cycle': 60, 'feed': desk.feeds[0],
        '_cell_state': {}, '_cell_ind_at': {},
        'layout': {
            'cols': 2, 'rows': 1,
            'symbols': [symbol, 'SHFE.pp2701'],
            'cycles': [60, 60],
            'cells': [
                {'symbol': symbol, 'indicators': []},
                {'symbol': 'SHFE.pp2701',
                 'indicators': [{'key': 'pta_macd', 'params': {}}]},
            ],
        },
    }
    desk.tabs[symbol] = info
    return desk, info, symbol


def test_cell_bars_does_not_push_pending_indicator_snapshot(monkeypatch):
    desk, info, symbol = _desk(monkeypatch)
    desk._push_cell_bars(symbol, info)

    # 后台线程确实被启动（计算 MACD），但 pending 缺项快照没有推给前端
    assert desk._spawned and desk._spawned[-1]['cell'] == 1
    spawned_payload = desk._spawned[-1]['payload']
    assert spawned_payload.get('pending') is True
    assert spawned_payload.get('pending_keys') == ['pta_macd']
    indicator_patches = [p for p in desk.patched
                         if p.get('type') == 'indicator']
    assert not [p for p in indicator_patches if p.get('pending')]
    # K 线补丁照常推（格 2）
    assert any(p.get('type') == 'kline' and p.get('cell') == 1
               for p in desk.patched)


def test_push_cell_indicators_does_not_push_pending_snapshot(monkeypatch):
    desk, info, symbol = _desk(monkeypatch)
    desk._push_cell_indicators(symbol, info)
    assert desk._spawned
    assert not [p for p in desk.patched
                if p.get('type') == 'indicator' and p.get('pending')]


def test_frontend_pending_matching_uses_source_family():
    """前端保留 pending 旧线时要匹配目录 key / source / family（不是裸 key）✓"""
    from pathlib import Path

    page = Path('jslib/src/desk/chart-page.ts').read_text(encoding='utf-8')
    block = page.split('if (payload.pending) {', 1)[1][:1400]
    assert 'pending_keys' in page
    assert 'pendingSet.has(source.toUpperCase())' in block
    assert 'pendingSet.has(family.toUpperCase())' in block
    assert "const family = (source || key).split(':')[0];" in block


def test_cell_indicator_uses_own_cell_cycle_frame(monkeypatch):
    """格 4 是 2 分钟 → 加/改指标必须按该格 2 分钟 K 线算，不能用 1 分钟 ✗"""
    from minibt.desk.app import Desk
    from minibt.desk import protocol as proto

    class _Feed:
        kind = 'futures'
        api = None

        def __init__(self):
            self.calls = []

        def available(self):
            return True

        def klines(self, symbol, cycle, length=500):
            self.calls.append((symbol, int(cycle), int(length)))
            rows = 40
            start = 1_700_000_000
            return pd.DataFrame({
                'datetime': pd.to_datetime(
                    [start + i * int(cycle) for i in range(rows)], unit='s'),
                'open': [100.0] * rows, 'high': [101.0] * rows,
                'low': [99.0] * rows, 'close': [100.5] * rows,
                'volume': [10.0] * rows, 'volume_multiple': [5.0] * rows,
            })

        def spec(self, symbol):
            return None

    feed = _Feed()
    desk = Desk.__new__(Desk)
    desk.feeds = [feed]
    desk.tabs = {'SHFE.rb2610': {}}
    desk.push = lambda patch: None
    desk.push_log = lambda *a, **k: None
    desk.tab_length = lambda info=None: 500
    symbol = 'SHFE.rb2610'
    info = {
        'cycle': 60,
        'feed': feed,
        'layout': {
            'cols': 3, 'rows': 3,
            'symbols': ['SHFE.rb2610', 'DCE.pp2701', 'DCE.l2701',
                        'SHFE.i2701', 'DCE.v2701', 'DCE.v2701',
                        'DCE.pp2701', 'SHFE.ag2701', 'DCE.pp2701'],
            'cycles': [60, 60, 60, 60, 120, 60, 60, 60, 60],
            'cells': [],
        },
    }
    desk.tabs[symbol] = info
    captured = {}

    def fake_payload(sym, indicators, *, errors=None, frame=None, thrift=False,
                     defer_custom=False, tab_symbol='', cell=0):
        captured['symbol'] = sym
        captured['cell'] = cell
        captured['frame_cycle'] = int(
            (frame['datetime'].iloc[1] - frame['datetime'].iloc[0])
            .total_seconds())
        return {'type': 'indicator', 'items': []}

    monkeypatch.setattr(desk, '_indicator_payload_for', fake_payload)
    payload = desk._cell_indicator_payload(
        symbol, info, 4, 'SHFE.i2701', [{'key': 'MACD'}])
    # 用的是格 4 自己的合约 I2701 + 格 4 的周期 120（不是 tab 的 60）
    assert feed.calls[0][:2] == ('SHFE.i2701', 120)
    assert captured['symbol'] == 'SHFE.i2701'
    assert captured['cell'] == 4
    assert captured['frame_cycle'] == 120
    assert payload['symbol'] == symbol
    assert payload['cell'] == 4
