# coding: utf-8
"""第 77 轮：图表铃铛弹窗按活动格绑定 page/cell/cycle 后端链路回归 ✓"""
from __future__ import annotations

from types import SimpleNamespace

import pytest


class _SeriesQuoteFeed:
    kind = 'futures'
    channel = 'futures'
    api = None

    def __init__(self, frame):
        self.frame = frame
        self.kline_calls = []

    def available(self):
        return True

    def quotes(self, keys):
        return []

    def spec(self, symbol):
        # 实时报价故意与已闭合 close 不同，证明带 cycle 的告警用已闭合 bar。
        return SimpleNamespace(last_price=99.0)

    def klines(self, symbol, cycle, length=500):
        self.kline_calls.append((symbol, cycle, length))
        return self.frame


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, notify, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(user_prefs, 'ALERTS_FILE',
                        str(tmp_path / 'alerts.json'))
    monkeypatch.setattr(notify, 'notify_price_alert', lambda *a, **k: None)
    desk = appmod.Desk(offline=True)
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    desk.alerts = []
    desk.alert_log = []
    desk._alert_seq = 0
    desk._alert_warmup = False
    desk.pushes = []
    desk.push = desk.pushes.append
    desk.push_log = lambda *args, **kwargs: None
    desk.ops_view = lambda: None
    desk._alert_pref_bool = lambda *args, **kwargs: False
    desk._alert_account_label = lambda symbol, account: ''
    desk._record_alert_event = lambda *args, **kwargs: {}
    return desk


def test_bell_payload_page_cell_cycle_uses_closed_series_bar_and_page_key(
        tmp_path, monkeypatch):
    pd = pytest.importorskip('pandas')
    import time as _time

    now = 1_700_017_320.0
    monkeypatch.setattr(_time, 'time', lambda: now)
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab = 'DCE.l2701'
        page = f'chart:{tab}~2'
        desk.tabs[tab] = {
            'symbol': tab, 'cycle': 60,
            '_kline_time': 1_700_003_600,
            '_last_closed_time': 1_700_003_000,
        }
        page_info = desk._page_info(page, tab)
        page_info['cycle'] = 300
        page_info['layout'] = {
            'cols': 2, 'rows': 1,
            'symbols': [tab, 'DCE.l2702'],
            'cells': [{'symbol': tab, 'cycle': 300},
                      {'symbol': 'DCE.l2702', 'cycle': 60}],
        }
        page_info['_last_closed_time'] = 1_700_017_100
        page_info['_kline_time'] = 1_700_017_400

        # cell1 的 60 周期行情：最后一根 17:30 尚未闭合；17:24 bar 已闭合 close=101
        stamps = [1_700_017_000, 1_700_017_060, 1_700_017_120,
                  1_700_017_180, 1_700_017_240, 1_700_017_300]
        closes = [98.0, 99.0, 100.0, 100.5, 101.0, 99.0]
        frame = pd.DataFrame({
            'datetime': [stamp * 10 ** 9 for stamp in stamps],
            'open': closes, 'high': closes, 'low': closes,
            'close': closes, 'duration': [60] * len(stamps),
        })
        feed = _SeriesQuoteFeed(frame)
        desk.feeds = [feed]

        # 与第 77 轮 chart-page.ts 铃铛弹窗回调一致的载荷。
        desk._on_add_alert({
            'symbol': 'DCE.l2702', 'page': page, 'cell': 1, 'cycle': 60,
            'kind': 'price', 'price': 101.0, 'cross': '上穿',
            'action': 'none', 'qty': 1, 'line': True, 'repeat': False,
            'message': '',
        })
        alert = desk.alerts[-1]
        assert alert['page'] == page
        assert alert['cell'] == 1
        assert alert['cycle'] == 60
        alert['prev'] = 99.0
        desk.pushes.clear()
        desk.check_alerts()

        assert alert['fired'] is True
        assert alert['triggered_bar'] == (
            f'DCE.l2702|{page}|1|1700017240|60')
        fired = [p for p in desk.pushes
                 if isinstance(p, dict) and p.get('type') == 'alert_fired']
        assert len(fired) == 1
        assert fired[0]['page'] == page and fired[0]['cell'] == 1
        # 告警价格用已闭合 close=101，而不是未闭合 bar 的 live close=99。
        assert fired[0]['last'] == pytest.approx(101.0)
        assert feed.kline_calls
        assert all(call[0] == 'DCE.l2702' and call[1] == 60
                   for call in feed.kline_calls)
    finally:
        desk.close()
