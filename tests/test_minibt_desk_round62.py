# coding: utf-8
"""第 62 轮回归：
1. 左右布局里左格（cell0）切到新合约后，指标必须按这一格的实际合约计算，
   不能继续用页签主合约（旧合约）算（用户截图：K 线 7893，指标 9158）。
2. 回放页的账户补丁必须按“正在回放的合约”取本地模拟账户，不能因为焦点格
   是布局里的另一个合约而取到快期模拟，导致两个账户来回闪。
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
    return desk


def _frame(close: float = 7893.0, rows: int = 30):
    pd = pytest.importorskip('pandas')
    import numpy as np
    values = np.full(rows, close, dtype=float)
    return pd.DataFrame({
        'datetime': [(1_700_000_000 + i * 60) * 1_000_000_000
                     for i in range(rows)],
        'open': values, 'high': values + 1, 'low': values - 1,
        'close': values, 'volume': np.ones(rows),
        'symbol': 'DCE.l2705', 'duration': 60,
        'price_tick': 1.0, 'volume_multiple': 5,
    })


class _Feed:
    def __init__(self):
        self.calls: list[str] = []

    def klines(self, symbol, cycle, length):
        self.calls.append(str(symbol))
        return _frame(7893.0 if str(symbol) == 'DCE.l2705' else 9158.0)


def test_indicator_payload_uses_cell0_symbol_not_tab_owner(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    from minibt.desk import indicators as _ind

    tab = 'DCE.l2701'          # 页签主合约（旧）
    cell0 = 'DCE.l2705'        # 左格实际切换后的合约
    cell1 = 'DCE.pp2705'
    feed = _Feed()
    info = {
        'cycle': 60,
        'feed': feed,
        'indicators': [{'key': 'MACD', 'params': {}}],
        'layout': {
            'cols': 2, 'rows': 1,
            'symbols': [cell0, cell1],
            'cells': [
                {'symbol': cell0, 'indicators': [{'key': 'MACD', 'params': {}}]},
                {'symbol': cell1},
            ],
        },
    }
    desk.tabs[tab] = info
    monkeypatch.setattr(_ind, 'known_keys', lambda: {'MACD'})
    seen: list[tuple[str, float]] = []

    def fake_builtin(symbol, frame, *args, **kwargs):
        seen.append((str(symbol), float(frame['close'].iloc[-1])))
        return {'type': 'indicator', 'symbol': symbol, 'items': []}

    monkeypatch.setattr(desk, '_compute_builtin', fake_builtin)
    payload = desk.indicator_payload(tab, page=f'chart:{tab}')
    assert payload['page'] == f'chart:{tab}'
    assert seen == [(cell0, 7893.0)]
    assert feed.calls == [cell0]


def test_replay_account_patch_ignores_other_focus_cell(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    page = 'chart:DCE.l2701'
    replay_symbol = 'DCE.l2701'
    other = 'DCE.pp2705'
    desk.tabs[replay_symbol] = {
        'cycle': 60,
        'layout': {
            'cols': 2, 'rows': 1,
            'symbols': [replay_symbol, other],
            'cells': [{'symbol': replay_symbol}, {'symbol': other}],
        },
    }
    desk._focus_symbols = {page: other}
    desk.replay_symbols.add(replay_symbol)
    monkeypatch.setattr(
        desk, 'replay_account_payload',
        lambda symbol='': {
            'type': 'account', 'kind': 'replay', 'symbol': str(symbol),
            'page': page, 'values': {'balance': 1000000.0},
        })
    seen: list[str] = []
    original = desk.account_payload

    def spy(*args, **kwargs):
        seen.append(str(kwargs.get('symbol') or (args[0] if args else '')))
        return original(*args, **kwargs)

    monkeypatch.setattr(desk, 'account_payload', spy)
    payload = desk._account_patch(replay_symbol, page)
    assert payload.get('kind') == 'replay'
    assert payload.get('page') == page
    assert seen == [replay_symbol]      # 不拿焦点格 pp2705 去取快期模拟 ✓


def test_bars_from_frame_dedupes_duplicate_timestamps():
    pd = pytest.importorskip('pandas')
    import numpy as np
    from minibt.desk import protocol

    stamps = [1_700_000_000, 1_700_000_060, 1_700_000_060, 1_700_000_120]
    close = np.array([10.0, 20.0, 21.0, 30.0])
    frame = pd.DataFrame({
        'datetime': [s * 1_000_000_000 for s in stamps],
        'open': close, 'high': close, 'low': close, 'close': close,
        'volume': np.ones(4),
    })
    bars = protocol.bars_from_frame(frame)
    assert [bar['time'] for bar in bars] == [
        1_700_000_000, 1_700_000_060, 1_700_000_120]
    assert bars[1]['close'] == 21.0      # 同时间保留最新一行 ✓