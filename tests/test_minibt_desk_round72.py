# coding: utf-8
"""第 72 轮回归：大回放异步 worker 路径按当前页 / cell0 实际合约 / 周期计算 ✓"""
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


class _BigFeed:
    kind = 'futures'
    channel = 'futures'

    def __init__(self, rows=1600):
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


def _setup(desk, monkeypatch, feed):
    monkeypatch.setattr(desk, 'feeds', [feed])
    monkeypatch.setattr(desk, 'futures', feed)
    monkeypatch.setattr(desk, 'local_sim', lambda: _Sim())
    monkeypatch.setattr(desk, '_push_sim_position', lambda symbol='': None)
    monkeypatch.setattr(desk, 'trading_state',
                        lambda symbol='', **kwargs: {'type': 'trading_state'})
    monkeypatch.setattr(desk, 'replay_account_payload',
                        lambda symbol='': {'type': 'account',
                                           'kind': 'replay'})
    monkeypatch.setattr(desk, 'replay_account_kind_payload',
                        lambda symbol='', page='': {
                            'type': 'account_kind', 'active': 'local',
                            'page': page or f'chart:{symbol}',
                            'replay': True, 'locked': True})
    monkeypatch.setattr(desk, '_offload_disabled', lambda: False)
    monkeypatch.setattr(desk, '_can_offload', lambda name: True)
    desk.push = desk.sent.append
    desk.sent.clear()


def _third_page(desk):
    symbol, other, third = 'DCE.pp2701', 'DCE.pp2702', 'chart:DCE.pp2701~3'
    feed = _BigFeed(1600)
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
    return symbol, other, third, feed, info


def test_replay_worker_third_page_uses_cell0_symbol_cycle_and_page_strategy(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        symbol, other, third, feed, page_info = _third_page(desk)
        _setup(desk, monkeypatch, feed)
        monkeypatch.setattr(desk, '_compute_worker_client', lambda: object())
        captured = {}

        def fake_async(worker, cmd, frame, payload, frame_key='', on_done=None):
            captured.update({
                'cmd': cmd, 'rows': len(frame), 'payload': payload,
                'frame_key': frame_key, 'frame_close':
                    float(frame['close'].iloc[-1])})
            on_done({'items': [{'key': 'MACD_DIF', 'data': [[1, 1.0]]}]},
                    None)

        monkeypatch.setattr(desk, '_worker_frame_call_async', fake_async)
        desk._on_replay({'symbol': symbol, 'page': third, 'cycle': 300,
                         'count': 1600, 'seek': 0.1})
        assert captured['cmd'] == 'replay_batch'
        assert captured['rows'] == 1600
        assert captured['payload']['symbol'] == other
        assert captured['frame_close'] == 7002.0 + 1599
        assert captured['frame_key'] == f'replay-batch:{third}:{other}'
        replays = [p for p in desk.sent
                   if isinstance(p, dict) and p.get('type') == 'replay']
        assert len(replays) == 1
        patch = replays[0]
        assert patch['cycle'] == 300
        cells = patch.get('cells') or []
        assert len(cells) == 1
        assert cells[0]['symbol'] == other
        keys = [item['key'] for item in cells[0]['indicators']]
        assert 'editor:p3_fast:line:0' in keys
        assert 'editor:c_fast:line:0' not in keys
        assert 'MACD_DIF' in keys
        assert int(page_info.get('_replay_seq') or 0) == 1
        assert int(feed.calls[-1][1]) == 300
        assert all(call[0] == other for call in feed.calls)
    finally:
        desk.replay_symbols.clear()
        desk.close()


def test_replay_worker_failure_falls_back_to_page_aware_sync(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        symbol, other, third, feed, page_info = _third_page(desk)
        _setup(desk, monkeypatch, feed)
        monkeypatch.setattr(desk, '_compute_worker_client', lambda: object())

        def boom(*args, **kwargs):
            raise RuntimeError('worker down')

        monkeypatch.setattr(desk, '_worker_frame_call_async', boom)
        calls = []

        def fake_items(sym, frame, info=None, page='', cycle=None):
            calls.append((str(sym), info, page, cycle))
            items = list((info or {}).get('strategy_items') or [])
            items.append({'key': 'MACD_DIF', 'data': [[1, 2.0]]})
            return items

        monkeypatch.setattr(desk, '_replay_indicator_items', fake_items)
        desk._on_replay({'symbol': symbol, 'page': third, 'cycle': 300,
                         'count': 1600, 'seek': 0.1})
        replays = [p for p in desk.sent
                   if isinstance(p, dict) and p.get('type') == 'replay']
        assert len(replays) == 1
        cells = replays[0].get('cells') or []
        assert len(cells) == 1 and cells[0]['symbol'] == other
        keys = [item['key'] for item in cells[0]['indicators']]
        assert 'editor:p3_fast:line:0' in keys
        assert 'editor:c_fast:line:0' not in keys
        assert calls and calls[0][0] == other and calls[0][1] is page_info
        assert calls[0][2] == third and calls[0][3] == 300
    finally:
        desk.replay_symbols.clear()
        desk.close()