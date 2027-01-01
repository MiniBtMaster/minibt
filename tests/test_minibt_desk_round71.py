# coding: utf-8
"""第 71 轮回归：同合约多页回放按「当前页布局 / cell0 实际合约 / 本页策略」切片 ✓

1. `chart:X~2` 左右布局回放：`cells` 必须有两格（DCE.pp2701 + DCE.pp2702），
   cell0 带本页策略线（不带规范页策略线），cell1 带自己的 MACD。
2. `chart:X~3` 单格（cell0 = DCE.pp2702，周期 300）回放：回放帧 / 内置指标
   必须用 cell0 实际合约与 300 周期，不能用页签主合约 DCE.pp2701 / 60。
3. `_replay_indicator_items()` 传入页级 info / page / cycle 时按该页策略线
   和周期计算，不串规范页策略。
"""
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

    def __init__(self):
        self.calls: list[tuple[str, int, int]] = []

    def available(self):
        return True

    def klines(self, symbol, cycle, length):
        pd = pytest.importorskip('pandas')
        import numpy as np
        self.calls.append((str(symbol), int(cycle), int(length)))
        base = 7001.0 if str(symbol).endswith('2701') else 7002.0
        rows = 30
        values = np.arange(rows, dtype=float) + base
        return pd.DataFrame({
            'datetime': [(1_700_000_000 + i * int(cycle)) * 1_000_000_000
                         for i in range(rows)],
            'open': values, 'high': values + 1, 'low': values - 1,
            'close': values, 'volume': np.ones(rows),
            'symbol': str(symbol), 'duration': int(cycle),
            'price_tick': 1.0, 'volume_multiple': 5,
        })


class _Sim:
    initial_cash = 1_000_000.0

    def __init__(self):
        self.contracts: dict[str, float] = {}

    def set_contract(self, symbol, multiple):
        self.contracts[str(symbol)] = float(multiple)

    def book(self, symbol=''):
        return {'long': 0.0, 'short': 0.0}


def _wire_replay(desk, monkeypatch, feed):
    sim = _Sim()
    monkeypatch.setattr(desk, 'feeds', [feed])
    monkeypatch.setattr(desk, 'futures', feed)
    monkeypatch.setattr(desk, 'local_sim', lambda: sim)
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
    desk.push = desk.sent.append
    desk.sent.clear()
    return sim


def _two_cell_page(desk, symbol='DCE.pp2701', other='DCE.pp2702'):
    feed = _Feed()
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
    page = f'chart:{symbol}~2'
    info = desk._page_info(page, symbol)
    info['strategy_items'] = [{'key': 'editor:p2_fast:line:0',
                               'data': [[1, 2]]}]
    info['layout'] = {
        'cols': 2, 'rows': 1, 'symbols': [symbol, other],
        'cycles': [60, 60],
        'cells': [
            {'symbol': symbol, 'indicators': [{'key': 'MACD'}]},
            {'symbol': other, 'indicators': [{'key': 'MACD'}]},
        ],
    }
    return feed, info, page


def test_replay_two_cell_page_builds_both_cells_with_page_strategy(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        symbol, other, page = 'DCE.pp2701', 'DCE.pp2702', 'chart:DCE.pp2701~2'
        feed, page_info, page = _two_cell_page(desk, symbol, other)
        _wire_replay(desk, monkeypatch, feed)
        calls = []

        def fake_replay_items(sym, frame, info=None, page='', cycle=None):
            calls.append((str(sym), info, page, cycle))
            items = list((info or {}).get('strategy_items') or [])
            items.append({'key': 'MACD_DIF', 'data': [[1, float(frame['close'].iloc[-1])]]})
            return items

        cell_calls = []

        def fake_cell_payload(sym, selected, frame=None, errors=None,
                              page='', **kwargs):
            cell_calls.append((str(sym), 1, str(sym),
                               [item['key'] for item in selected], page))
            return {'items': [{'key': f'MACD_{sym}',
                               'data': [[1, 1.0]]}]}

        monkeypatch.setattr(desk, '_replay_indicator_items', fake_replay_items)
        monkeypatch.setattr(desk, '_indicator_payload_for',
                            fake_cell_payload)
        desk._on_replay({'symbol': symbol, 'page': page, 'cycle': 60,
                         'count': 30, 'seek': 0.1})
        replays = [p for p in desk.sent
                   if isinstance(p, dict) and p.get('type') == 'replay']
        assert len(replays) == 1
        patch = replays[0]
        cells = patch.get('cells') or []
        assert len(cells) == 2
        assert [c['symbol'] for c in cells] == [symbol, other]
        assert len(cells[0]['bars']) == 30
        assert len(cells[1]['bars']) == 30
        assert cells[0]['bars'][-1]['close'] == 7030.0
        assert cells[1]['bars'][-1]['close'] == 7031.0
        keys0 = [item['key'] for item in cells[0]['indicators']]
        keys1 = [item['key'] for item in cells[1]['indicators']]
        assert 'editor:p2_fast:line:0' in keys0
        assert 'editor:c_fast:line:0' not in keys0
        assert 'MACD_DIF' in keys0
        assert 'MACD_DCE.pp2702' in keys1
        assert calls and calls[0][0] == symbol and calls[0][1] is page_info
        assert calls[0][2] == page and calls[0][3] == 60
        assert cell_calls and cell_calls[0][1:4] == (
            1, other, ['MACD'])
    finally:
        desk.replay_symbols.clear()
        desk.close()


def test_replay_third_page_single_cell_uses_cell0_symbol_and_cycle(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        symbol, other = 'DCE.pp2701', 'DCE.pp2702'
        third = f'chart:{symbol}~3'
        feed = _Feed()
        desk.tabs[symbol] = {
            'cycle': 60, 'feed': feed,
            'indicators': [{'key': 'MACD', 'params': {}}],
            'layout': {'cols': 1, 'rows': 1, 'symbols': [symbol],
                       'cycles': [60],
                       'cells': [{'symbol': symbol,
                                  'indicators': [{'key': 'MACD'}]}]},
        }
        info = desk._page_info(third, symbol)
        info['layout'] = {
            'cols': 1, 'rows': 1, 'symbols': [other], 'cycles': [300],
            'cells': [{'symbol': other,
                       'indicators': [{'key': 'MACD'}]}],
        }
        _wire_replay(desk, monkeypatch, feed)
        calls = []

        def fake_replay_items(sym, frame, info=None, page='', cycle=None):
            calls.append((str(sym), info, page, cycle,
                          float(frame['close'].iloc[-1])))
            return [{'key': f'MACD_DIF_{sym}', 'data': [[1, 1.0]]}]

        monkeypatch.setattr(desk, '_replay_indicator_items', fake_replay_items)
        # 不传 cycle：应回退到该页 layout.cycles[0] = 300（不是规范页 60）
        desk._on_replay({'symbol': symbol, 'page': third, 'count': 30,
                         'seek': 0.1})
        replays = [p for p in desk.sent
                   if isinstance(p, dict) and p.get('type') == 'replay']
        assert len(replays) == 1
        patch = replays[0]
        assert patch['cycle'] == 300
        cells = patch.get('cells') or []
        assert len(cells) == 1
        assert cells[0]['symbol'] == other
        assert cells[0]['bars'][-1]['close'] == 7031.0
        assert cells[0]['indicators'][0]['key'] == f'MACD_DIF_{other}'
        assert calls and calls[0][0] == other and calls[0][1] is info
        assert calls[0][2] == third and calls[0][3] == 300
        assert calls[0][4] == 7031.0
        assert all(c[0] == other and c[1] == 300 for c in feed.calls)
    finally:
        desk.replay_symbols.clear()
        desk.close()


def test_replay_indicator_items_uses_page_info_and_cycle(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        pd = pytest.importorskip('pandas')
        import numpy as np
        symbol = 'DCE.pp2701'
        page = f'chart:{symbol}~2'
        desk.tabs[symbol] = {
            'cycle': 60,
            'indicators': [{'key': 'MACD', 'params': {}}],
            'strategy_items': [{'key': 'editor:c_fast:line:0',
                                'data': [[1, 1]]}],
        }
        info = desk._page_info(page, symbol)
        info['strategy_items'] = [{'key': 'editor:p2_fast:line:0',
                                   'data': [[1, 2]]}]
        seen = []

        def fake_builtin(sym, frame, builtin, **kwargs):
            seen.append((str(sym), int(kwargs.get('cycle') or 0),
                         str(kwargs.get('owner') or '')))
            return {'items': [{'key': 'MACD_DIF', 'data': [[1, 1.5]]}]}

        monkeypatch.setattr(desk, '_compute_builtin', fake_builtin)
        monkeypatch.setattr(desk, '_compute_personal',
                            lambda *args, **kwargs: [])
        values = np.arange(10, dtype=float) + 7000.0
        frame = pd.DataFrame({
            'datetime': [(1_700_000_000 + i * 60) * 1_000_000_000
                         for i in range(10)],
            'open': values, 'high': values, 'low': values, 'close': values,
            'volume': np.ones(10),
        })
        items = desk._replay_indicator_items(
            symbol, frame, info=info, page=page, cycle=60)
        keys = [item['key'] for item in items]
        assert 'editor:p2_fast:line:0' in keys
        assert 'editor:c_fast:line:0' not in keys
        assert 'MACD_DIF' in keys
        assert seen == [(symbol, 60, page)]
    finally:
        desk.close()