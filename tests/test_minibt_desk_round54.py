"""第 54 轮：多页多格状态隔离 + 多页真实策略 runner 逐拍集成回归 ✓"""
from __future__ import annotations

import time

import pandas as pd


def _frame(rows=120, last_close=100.0, symbol='SHFE.ag2612'):
    close = [100.0 + index * 0.05 for index in range(rows)]
    close[-1] = float(last_close)
    now_ns = int(time.time() * 1_000_000_000)
    start_ns = now_ns - rows * 60 * 1_000_000_000
    return pd.DataFrame({
        'datetime': [start_ns + index * 60 * 1_000_000_000
                     for index in range(rows)],
        'open': close, 'high': [value + 0.5 for value in close],
        'low': [value - 0.5 for value in close], 'close': close,
        'volume': [10.0] * rows, 'symbol': [symbol] * rows,
        'duration': [60] * rows, 'price_tick': [0.1] * rows,
        'volume_multiple': [15.0] * rows,
    })


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, local_data, user_prefs

    monkeypatch.setenv('MINIBT_DESK_INPROCESS', '1')
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(local_data, 'STATE_FILE', str(tmp_path / 'state.json'))
    monkeypatch.setattr(local_data, 'FOLDERS_FILE',
                        str(tmp_path / 'folders.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk.patch_sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def test_page_info_isolates_cell_caches_and_live_generation(
        tmp_path, monkeypatch):
    """同一合约第 2 页不能与规范页共享格级缓存 / 脏标记 / 策略代次 ✓"""
    desk = _desk(tmp_path, monkeypatch)
    try:
        from minibt.desk.commands_account import AccountCommands
        symbol = 'SHFE.ag2612'
        parent = desk.tabs.setdefault(symbol, {})
        parent.update({
            'cycle': 60,
            'indicators': [{'key': 'MA', 'params': {'length': 5}}],
            '_cell_state': {0: 'canonical'},
            '_cell_frames': {0: 'canonical-frame'},
            '_cell_ind_at': {0: 1.0},
            '_cell_ind_dirty': {0: True},
            '_cell_feed_ver': {0: 7},
            '_cell_cheap_state': {0: 'canonical-cheap'},
            '_cell_checked_at': {0: 1.0},
            '_cell_full_items': {0: ['canonical-cell']},
            '_cell_ind_key': {0: 'canonical-key'},
            '_ind_full_items': [{'key': 'MA', 'kind': 'line',
                                 'data': [[1, 9.0]]}],
            '_ind_add_busy': {1: 'MACD'},
            '_strat_live_gen': 5,
            '_strat_live_seq': 9,
        })
        page2 = desk._page_info(f'chart:{symbol}~2', symbol)

        # 行情 / 指标列表仍来自合约级（两页看同一个合约 ✓）
        assert page2.get('cycle') == 60
        assert page2.get('indicators') == parent['indicators']
        # 格级缓存 / 脏标记 / 策略代次不能回退到父级 ✓
        for key in (
                '_cell_state', '_cell_frames', '_cell_ind_at',
                '_cell_ind_dirty', '_cell_feed_ver', '_cell_cheap_state',
                '_cell_checked_at', '_cell_full_items', '_cell_ind_key',
                '_cell_items', '_cell_pending', '_cell_strategy',
                '_ind_full_items', '_ind_add_busy',
                '_strat_live_gen', '_strat_live_seq'):
            assert page2.get(key) is None, key
            assert key not in page2, key

        # setdefault 必须写本页，绝不能把父级的 dict 借出来原地改 ✓
        page2.setdefault('_cell_ind_dirty', {})[1] = True
        page2.setdefault('_cell_state', {})[1] = 'page2'
        page2.setdefault('_cell_full_items', {})[1] = ['page2-cell']
        page2.setdefault('_ind_add_busy', {})[1] = 'MA'
        assert parent['_cell_ind_dirty'] == {0: True}
        assert parent['_cell_state'] == {0: 'canonical'}
        assert parent['_cell_full_items'] == {0: ['canonical-cell']}
        assert parent['_ind_add_busy'] == {1: 'MACD'}
        assert page2['_cell_ind_dirty'] == {1: True}
        assert page2['_cell_state'] == {1: 'page2'}
        page2['_strat_live_gen'] = 6
        assert parent['_strat_live_gen'] == 5
        assert AccountCommands._PAGE_KEYS == AccountCommands._PageInfo.PAGE_KEYS
    finally:
        desk.close()


def test_update_strategy_pages_real_runners_advance_each_page(
        tmp_path, monkeypatch):
    """真实 StrategyRunner：同合约双页各自逐拍 advance，策略值更新且不串页 ✓"""
    from minibt import Config, Strategy
    from minibt.desk.strategy_runner import StrategyRunner

    monkeypatch.setenv('MINIBT_DESK_STRATEGY_ASYNC', '0')
    desk = _desk(tmp_path, monkeypatch)
    runners = []
    try:
        symbol = 'SHFE.ag2612'
        frame1 = _frame(120, last_close=100.0)

        class PageOne(Strategy):
            params = {}
            config = Config(on_close=True)

            def __init__(self):
                self.fast = self.kline.close.rolling(4).mean(
                    lines=['p1_fast'])

            def next(self):
                pass

        class PageTwo(Strategy):
            params = {}
            config = Config(on_close=True)

            def __init__(self):
                self.fast = self.kline.close.rolling(5).mean(
                    lines=['p2_fast'])

            def next(self):
                pass

        runner1 = StrategyRunner(PageOne, symbol=symbol, cycle=60)
        runner2 = StrategyRunner(PageTwo, symbol=symbol, cycle=60)
        runners = [runner1, runner2]
        runner1.prepare([frame1], seed_kline=True)
        runner2.prepare([frame1], seed_kline=True)

        page_key = f'chart:{symbol}~2'
        canonical = desk.tabs.setdefault(symbol, {})
        canonical.update({
            'cycle': 60,
            'layout': {'cells': [{'symbol': symbol}]},
            'strategy': {'name': 'PageOne', 'path': '/tmp/p1.py'},
            'strategy_contracts': [symbol],
            'strategy_runner': runner1,
            '_ind_full_items': [{'key': 'MA', 'kind': 'line',
                                 'data': [[1, 1.0]]}],
        })
        page2 = desk._page_info(page_key, symbol)
        page2['layout'] = {'cells': [{'symbol': symbol}, {'symbol': symbol}]}
        page2['strategy'] = {'name': 'PageTwo', 'path': '/tmp/p2.py'}
        page2['strategy_contracts'] = [symbol]
        page2['strategy_runner'] = runner2
        page2['_ind_full_items'] = [{'key': 'MA', 'kind': 'line',
                                     'data': [[1, 1.0]]}]

        def _tick(frame):
            canonical['_strat_at'] = 0.0
            page2['_strat_at'] = 0.0
            desk._update_strategy_pages(
                symbol, canonical, frame, {}, main_symbol=symbol,
                defer_push=True)
            return (canonical.pop('_pending_strategy_payload', None),
                    page2.pop('_pending_strategy_payload', None))

        p1_payload, p2_payload = _tick(frame1)
        assert p1_payload['page'] == f'chart:{symbol}'
        assert p2_payload['page'] == page_key
        p1_keys = [item['key'] for item in p1_payload['items']]
        p2_keys = [item['key'] for item in p2_payload['items']]
        assert any('p1_fast' in key for key in p1_keys), p1_keys
        assert any('p2_fast' in key for key in p2_keys), p2_keys
        assert not any('p2_fast' in key for key in p1_keys), p1_keys
        assert not any('p1_fast' in key for key in p2_keys), p2_keys
        p2_item = next(item for item in p2_payload['items']
                       if 'p2_fast' in item['key'])
        first_value = p2_item['data'][-1][1]

        frame2 = _frame(121, last_close=130.0)
        p1_payload, p2_payload = _tick(frame2)
        assert p2_payload and p2_payload['page'] == page_key
        p2_item = next(item for item in p2_payload['items']
                       if 'p2_fast' in item['key'])
        assert p2_item['data'][-1][1] != first_value
        assert len(p2_item['data']) == 121
        # 规范页也推进了，且仍是自己的 p1 线 ✓
        p1_keys = [item['key'] for item in p1_payload['items']]
        assert any('p1_fast' in key for key in p1_keys), p1_keys
        assert not any('p2_fast' in key for key in p1_keys), p1_keys
    finally:
        for runner in runners:
            try:
                runner.dispose()
            except Exception:                                  # noqa: BLE001
                ...
        desk.close()