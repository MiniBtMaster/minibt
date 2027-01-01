# coding: utf-8
"""第 73 轮回归：回放补丁按 page 定页 + 大回放异步 worker 合并本页只读叠加 ✓"""
from __future__ import annotations

import pytest


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    desk.push_log = lambda *args, **kwargs: None
    return desk


class _Feed:
    kind = 'futures'
    channel = 'futures'

    def __init__(self, rows=30):
        self.rows = rows
        self.calls: list[tuple[str, int, int]] = []

    def available(self):
        return True

    def klines(self, symbol, cycle, length):
        pd = pytest.importorskip('pandas')
        import numpy as np
        self.calls.append((str(symbol), int(cycle), int(length)))
        base = 7001.0 if str(symbol).endswith('2701') else 7002.0
        values = np.arange(self.rows, dtype=float) + base
        return pd.DataFrame({
            'datetime': [(1_700_000_000 + i * int(cycle)) * 1_000_000_000
                         for i in range(self.rows)],
            'open': values, 'high': values + 1, 'low': values - 1,
            'close': values, 'volume': np.ones(self.rows),
            'symbol': str(symbol), 'duration': int(cycle),
            'price_tick': 1.0, 'volume_multiple': 5,
        })


class _Sim:
    initial_cash = 1_000_000.0

    def set_contract(self, symbol, multiple):
        pass

    def book(self, symbol=''):
        return {'long': 0.0, 'short': 0.0}


def _wire(desk, monkeypatch, feed):
    monkeypatch.setattr(desk, 'feeds', [feed])
    monkeypatch.setattr(desk, 'futures', feed)
    monkeypatch.setattr(desk, 'local_sim', lambda: _Sim())
    monkeypatch.setattr(desk, '_push_sim_position', lambda symbol='': None)
    monkeypatch.setattr(desk, 'trading_state',
                        lambda symbol='', **kwargs: {'type': 'trading_state'})
    monkeypatch.setattr(desk, 'replay_account_payload',
                        lambda symbol='': {'type': 'account',
                                           'kind': 'replay',
                                           'symbol': str(symbol)})
    monkeypatch.setattr(desk, 'replay_account_kind_payload',
                        lambda symbol='', page='': {
                            'type': 'account_kind', 'active': 'local',
                            'page': page or f'chart:{symbol}',
                            'replay': True, 'locked': True})
    monkeypatch.setattr(desk, '_offload_disabled', lambda: True)
    desk.push = desk.sent.append
    desk.sent.clear()


def _page3(desk, feed, with_overlay=True):
    symbol, other = 'DCE.pp2701', 'DCE.pp2702'
    third = f'chart:{symbol}~3'
    desk.tabs[symbol] = {
        'cycle': 60, 'feed': feed,
        'indicators': [{'key': 'MACD', 'params': {}}],
        'strategy_items': [{'key': 'editor:c_fast:line:0',
                            'data': [[1, 1]]}],
        'layout': {'cols': 1, 'rows': 1, 'symbols': [symbol],
                   'cycles': [60],
                   'cells': [{'symbol': symbol,
                              'indicators': [{'key': 'MACD'}]}]},
    }
    info = desk._page_info(third, symbol)
    info['strategy_items'] = [{'key': 'editor:p3_fast:line:0',
                               'data': [[1, 2]]}]
    info['layout'] = {
        'cols': 1, 'rows': 1, 'symbols': [other], 'cycles': [300],
        'cells': [{'symbol': other,
                   'indicators': [{'key': 'MACD'}]}],
    }
    if with_overlay:
        desk._realtime_overlays = {
            third: [{
                'name': 'ProbeOverlay', 'key': 'probe_ov|ProbeOverlay',
                'symbol': other, 'page_symbol': symbol, 'page': third,
                'cycle': 300, 'items': [],
                'groups': {other: [
                    {'key': 'editor:ov_fast:line:0', 'data': [[1, 3.0]]},
                    {'key': 'editor:ov_slow:line:1', 'data': [[1, 4.0]]},
                ]},
                'params': {}, 'paramMeta': {}, 'path': '/tmp/ov.py',
                'runner': object(),
            }],
        }
    return symbol, other, third, info


def _mock_builtin(desk, monkeypatch):
    monkeypatch.setattr(
        desk, '_compute_builtin',
        lambda sym, frame, builtin, **kwargs: {
            'items': [{'key': 'MACD_DIF', 'data': [[1, 1.0]]}]})
    monkeypatch.setattr(desk, '_compute_personal', lambda *args, **kwargs: [])


def test_replay_sync_patch_has_page_and_page_overlays(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        feed = _Feed(rows=30)
        symbol, other, third, info = _page3(desk, feed)
        _wire(desk, monkeypatch, feed)
        _mock_builtin(desk, monkeypatch)
        desk._on_replay({'symbol': symbol, 'page': third, 'cycle': 300,
                         'count': 30, 'seek': 0.1})
        replays = [p for p in desk.sent
                   if isinstance(p, dict) and p.get('type') == 'replay']
        assert len(replays) == 1
        patch = replays[0]
        assert patch.get('page') == third
        cells = patch.get('cells') or []
        assert len(cells) == 1 and cells[0]['symbol'] == other
        keys = [item['key'] for item in cells[0]['indicators']]
        assert 'editor:p3_fast:line:0' in keys
        assert 'editor:c_fast:line:0' not in keys
        assert 'editor:ov_fast:line:0' in keys
        assert 'editor:ov_slow:line:1' in keys
        assert 'MACD_DIF' in keys
        assert all(item.get('strategyOverlay') is True
                   for item in cells[0]['indicators']
                   if str(item.get('key') or '').startswith('editor:ov_'))
    finally:
        desk.replay_symbols.clear()
        desk.close()


def test_replay_worker_payload_has_page_and_merges_page_overlays(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        feed = _Feed(rows=1600)
        symbol, other, third, info = _page3(desk, feed)
        _wire(desk, monkeypatch, feed)
        monkeypatch.setattr(desk, '_offload_disabled', lambda: False)
        monkeypatch.setattr(desk, '_compute_worker_client', lambda: object())
        captured = {}

        def fake_async(worker, cmd, frame, payload, frame_key='', on_done=None):
            captured.update({'cmd': cmd, 'payload': payload,
                             'frame_key': frame_key})
            on_done({'items': [{'key': 'MACD_DIF', 'data': [[1, 1.0]]}]},
                    None)

        monkeypatch.setattr(desk, '_worker_frame_call_async', fake_async)
        desk._on_replay({'symbol': symbol, 'page': third, 'cycle': 300,
                         'count': 1600, 'seek': 0.1})
        assert captured.get('cmd') == 'replay_batch'
        assert captured['payload'].get('symbol') == other
        assert captured.get('frame_key') == f'replay-batch:{third}:{other}'
        replays = [p for p in desk.sent
                   if isinstance(p, dict) and p.get('type') == 'replay']
        assert len(replays) == 1
        patch = replays[0]
        assert patch.get('page') == third
        cells = patch.get('cells') or []
        assert len(cells) == 1 and cells[0]['symbol'] == other
        keys = [item['key'] for item in cells[0]['indicators']]
        assert 'editor:p3_fast:line:0' in keys
        assert 'editor:ov_fast:line:0' in keys
        assert 'editor:ov_slow:line:1' in keys
        assert 'editor:c_fast:line:0' not in keys
        assert 'MACD_DIF' in keys
    finally:
        desk.replay_symbols.clear()
        desk.close()