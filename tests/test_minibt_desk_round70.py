# coding: utf-8
"""第 70 轮回归：同合约多页（左右布局）的账户 / 回放锁定 —— 按页布局算格索引 ✓

1. `_cell_index_of` / `_cell_symbol` 必须读当前页（`chart:X~2`）自己的布局，
   不能读规范页单格布局（否则 cell1 永远算成 cell0）。
2. 回放中焦点切到 cell1：`_push_cell_account` 的账户补丁与账户目录都必须
   锁定本地模拟（replay / local），不能回出快期模拟 kq。
3. 退出回放后焦点仍在 cell1：`_account_patch` 必须带 `cell=1`，前端多格
   路由才接受，账户卡才能从本地模拟恢复成快期模拟。
"""
from __future__ import annotations


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def _two_cell_page(desk):
    symbol = 'DCE.pp2701'
    other = 'DCE.pp2702'
    page = f'chart:{symbol}~2'
    desk.tabs[symbol] = {
        'cycle': 60,
        'layout': {'cols': 1, 'rows': 1, 'symbols': [symbol],
                   'cells': [{'symbol': symbol}]},
    }
    page_info = desk._page_info(page, symbol)
    page_info['layout'] = {
        'cols': 2, 'rows': 1, 'symbols': [symbol, other],
        'cells': [{'symbol': symbol}, {'symbol': other}],
    }
    return symbol, other, page


def test_cell_lookup_reads_page_layout_not_canonical(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        symbol, other, page = _two_cell_page(desk)
        assert desk._cell_index_of(page, symbol) == 0
        assert desk._cell_index_of(page, other) == 1
        assert desk._cell_symbol(page, 0) == symbol
        assert desk._cell_symbol(page, 1) == other
        # 规范页仍是单格布局，不受第 2 页布局污染 ✓
        assert desk._cell_index_of(f'chart:{symbol}', other) == 0
        assert desk._cell_symbol(f'chart:{symbol}', 1) == symbol
    finally:
        desk.close()


def test_push_cell_account_locks_replay_for_cell1(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        symbol, other, page = _two_cell_page(desk)
        desk.replay_symbols.add(symbol)
        desk._focus_symbols = {page: other}
        fast_calls: list[str] = []

        def fake_account_payload(symbol='', key='', **kwargs):
            fast_calls.append(str(symbol))
            return {'type': 'account', 'kind': 'fast', 'key': 'kq',
                    'label': '快期模拟',
                    'values': {'balance': 10195284.62}}

        monkeypatch.setattr(desk, 'account_payload', fake_account_payload)
        monkeypatch.setattr(
            desk, 'replay_account_payload',
            lambda symbol='': {
                'type': 'account', 'kind': 'replay', 'replay': True,
                'locked': True, 'values': {'balance': 1000000.0},
                'page': page, 'cell': 0})
        monkeypatch.setattr(
            desk, 'replay_account_kind_payload',
            lambda symbol='', page='': {
                'type': 'account_kind', 'page': page,
                'items': [{'key': 'local', 'label': '本地模拟',
                           'kind': 'local', 'available': True}],
                'active': 'local', 'local': True, 'replay': True,
                'locked': True})
        monkeypatch.setattr(desk, 'trading_state',
                            lambda symbol='', **kwargs: {'type': 'trading'})
        desk.sent.clear()
        desk.push = desk.sent.append
        desk._push_cell_account(page, other)
        acct = [p for p in desk.sent
                if isinstance(p, dict) and p.get('type') == 'account']
        kinds = [p for p in desk.sent
                 if isinstance(p, dict) and p.get('type') == 'account_kind']
        assert not fast_calls, '回放中不能调用快期模拟 account_payload'
        assert len(acct) == 1
        assert acct[0]['kind'] == 'replay'
        assert acct[0]['page'] == page and acct[0]['cell'] == 1
        assert acct[0]['values']['balance'] == 1000000.0
        assert len(kinds) == 1
        assert kinds[0]['active'] == 'local'
        assert kinds[0]['replay'] is True and kinds[0]['locked'] is True
        assert kinds[0]['page'] == page and kinds[0]['cell'] == 1
    finally:
        desk.close()


def test_account_patch_after_replay_exit_uses_active_cell1(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        symbol, other, page = _two_cell_page(desk)
        # 退出回放后焦点仍在 cell1（左右布局右格）
        desk.replay_symbols.clear()
        desk._focus_symbols = {page: other}
        monkeypatch.setattr(
            desk, 'account_payload',
            lambda symbol='', key='', **kwargs: {
                'type': 'account', 'kind': 'fast', 'key': 'kq',
                'label': '快期模拟',
                'values': {'balance': 10195284.62}})
        payload = desk._account_patch(symbol, page)
        assert payload['kind'] == 'fast'
        assert payload['page'] == page
        assert payload['cell'] == 1, '焦点在 cell1 时补丁必须带 cell=1'
        assert payload['symbol'] == other
    finally:
        desk.close()