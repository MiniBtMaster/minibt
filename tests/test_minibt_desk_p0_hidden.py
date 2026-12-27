"""P1-5：窗口隐藏 / 最小化时降频，恢复可见后强制全量重推。"""
from __future__ import annotations

import numpy as np
import pandas as pd

from minibt.desk.app import Desk


class _Feed:
    kind = 'futures'
    channel = 'futures'
    api = None

    def __init__(self, rows: int = 60):
        self.calls: list[str] = []
        close = 3600 + np.arange(rows, dtype=float)
        self.frame = pd.DataFrame({
            'datetime': [(1_700_000_000 + i * 60) * 10 ** 9
                         for i in range(rows)],
            'open': close - 1, 'high': close + 2, 'low': close - 2,
            'close': close, 'volume': np.ones(rows),
            'symbol': 'SHFE.demo', 'duration': 60,
            'price_tick': 1.0, 'volume_multiple': 10.0,
        })

    def available(self):
        return True

    def contracts(self, ins_class, exchange):
        return []

    def contracts_local(self, ins_class, exchange):
        return []

    def fill_names(self, symbols):
        return None

    def name_of(self, symbol):
        return symbol

    def quotes(self, keys):
        return []

    def spec(self, symbol):
        return None

    def valid_symbol(self, symbol):
        return True

    def set_visible(self, symbols):
        return None

    def set_charts(self, symbols):
        return None

    def warm(self):
        return None

    def klines(self, symbol, cycle, length=500):
        self.calls.append(symbol)
        return self.frame


def _desk(tabs: int = 2):
    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    desk.sent = []
    desk.sender = desk.sent.append
    feed = _Feed()
    desk.futures = feed
    desk.feeds = [feed]
    desk.offline = False
    desk.no_service = False
    desk._booted = True
    symbols = []
    for index in range(tabs):
        symbol = f'SHFE.rb{2610 + index:04d}'
        symbols.append(symbol)
        desk.tabs[symbol] = {'feed': feed, 'cycle': 60, 'indicators': []}
    return desk, feed, symbols


def test_hidden_window_skips_high_frequency_refresh(monkeypatch):
    desk, feed, symbols = _desk(tabs=2)
    try:
        calls = {'tabs': 0}
        original = desk._refresh_tabs

        def counting():
            calls['tabs'] += 1
            return original()

        monkeypatch.setattr(desk, '_refresh_tabs', counting)
        desk.ui_state = {
            'home': False, 'quote': False, 'chart': True,
            'page': f'chart:{symbols[0]}', 'symbol': symbols[0],
            'hidden': True,
        }
        for _ in range(3):
            desk._tick_at = 0.0
            desk.tick()
        assert calls['tabs'] == 0
        assert feed.calls == []

        # 旧客户端没有 hidden 字段 → 按可见处理，正常刷新
        desk._on_ui_state({
            'home': False, 'quote': False, 'chart': True,
            'page': f'chart:{symbols[0]}', 'symbol': symbols[0],
        })
        assert desk.ui_state.get('hidden') is False
        assert desk._tick_at == 0.0
        desk._tick_at = 0.0
        desk.tick()
        assert calls['tabs'] == 1
        assert feed.calls
    finally:
        desk.close()


def test_visible_again_clears_feed_version_and_cell_cache():
    """WS 隐藏过滤后切回：行情版本未变也要清掉版本 / 尾部指纹 → 下一拍全量重推 ✓"""
    desk, _feed, symbols = _desk(tabs=1)
    try:
        symbol = symbols[0]
        info = desk.tabs[symbol]
        info['layout'] = {
            'cols': 3, 'rows': 3, 'symbols': [symbol] * 9,
            'cells': [{'symbol': symbol, 'indicators': []}
                      for _ in range(9)],
            'cycles': [60] * 9,
        }
        info.update({
            '_kline_bars_len': 60, '_kline_feed_ver': 3,
            '_kline_cheap_state': (60, 1, 2, 3),
            '_cell_state': {1: (60, 1, 2)},
            '_cell_feed_ver': {1: (symbol, 60, 3)},
            '_cell_cheap_state': {1: (60, 1, 2)},
        })
        payload = {
            'home': False, 'quote': False, 'chart': True,
            'page': f'chart:{symbol}', 'symbol': symbol,
            'hidden': True,
        }
        desk._on_ui_state(payload)
        desk._on_ui_state({**payload, 'hidden': False})
        for key in ('_kline_feed_ver', '_kline_cheap_state',
                    '_cell_state', '_cell_feed_ver', '_cell_cheap_state'):
            assert key not in info, key
        assert desk._tick_at == 0.0
    finally:
        desk.close()


def test_visible_again_resyncs_active_tab(monkeypatch):
    desk, _feed, symbols = _desk(tabs=1)
    try:
        payload = {
            'home': False, 'quote': False, 'chart': True,
            'page': f'chart:{symbols[0]}', 'symbol': symbols[0],
        }
        desk._on_ui_state({**payload, 'hidden': True})
        assert desk._ui_hidden() is True
        info = desk.tabs[symbols[0]]
        info.update({
            '_kline_bars_len': 60, '_ind_bar': (1, 1.0),
            '_ind_cache': {'sig': 'MA'}, '_cell_state': {0: (1, 2, 3)},
        })
        desk._on_ui_state({**payload, 'hidden': False})
        assert desk._ui_hidden() is False
        for key in ('_ind_bar', '_ind_cache', '_cell_state'):
            assert key not in info, key
        assert desk._tick_at == 0.0

        # 隐藏 / 可见来回切换但页面没变，也不应误清指纹
        info['_ind_cache'] = {'sig': 'MA'}
        desk._on_ui_state({**payload, 'hidden': False})
        assert info.get('_ind_cache') == {'sig': 'MA'}
    finally:
        desk.close()
