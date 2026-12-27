# coding: utf-8
"""图表右侧二期 / 复权链路后端行为测试 ✓"""
from __future__ import annotations

import pytest

from minibt.desk import user_prefs
from minibt.desk.app import Desk


@pytest.fixture()
def desk(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    monkeypatch.setattr(user_prefs, 'ALERTS_FILE', str(tmp_path / 'a.json'))
    instance = Desk(offline=True)
    instance.sent = []
    instance.push = instance.sent.append
    return instance


def test_alert_pause_resume_delete_and_trigger_log(desk):
    desk._on_add_alert({'symbol': 'SHFE.rb2610', 'price': 100,
                        'cross': '上穿', 'action': 'buy', 'qty': 1})
    alert = desk.alerts[-1]
    assert alert.get('paused') is False
    assert alert.get('created_at')
    view = desk._alert_view(alert)
    assert view['paused'] is False and 'triggered_at' in view

    aid = alert['id']
    desk._on_alert_state({'id': aid, 'action': 'pause'})
    assert desk.alerts[0]['paused'] is True
    desk.alerts[0]['prev'] = 99
    desk._alert_last_price = lambda _symbol, _alert: 101
    desk.check_alerts()
    assert desk.alerts[0]['fired'] is not True
    # 暂停期间不会出现在 alerts 补丁里的触发记录
    assert not [row for row in desk.alert_log if row.get('id') == aid]

    desk._on_alert_state({'id': aid, 'action': 'resume'})
    assert desk.alerts[0]['paused'] is False
    desk.alerts[0]['prev'] = 99
    desk.check_alerts()
    assert desk.alerts[0]['fired'] is True
    assert desk.alerts[0].get('triggered_at')
    assert desk.alert_log and desk.alert_log[-1]['kind'] == 'fired'
    assert desk.alert_log[-1]['symbol'] == 'SHFE.rb2610'

    # 持久化：重新加载仍拿到暂停状态 / 触发记录
    desk.alerts[0]['paused'] = True
    desk._save_alerts()
    again = Desk(offline=True)
    assert again.alert_log and again.alert_log[-1]['kind'] == 'fired'
    assert again.alerts[0].get('paused') is True

    desk._on_alert_state({'id': aid, 'action': 'delete'})
    assert desk.alerts == []
    alerts_patch = next(item for item in reversed(desk.sent)
                        if item.get('type') == 'alerts')
    assert alerts_patch['log']


def test_set_adjust_updates_stock_feed_and_setting(desk):
    class FakeFeed:
        def __init__(self):
            self.mode = 'none'

        def set_adjust_type(self, mode):
            self.mode = mode
            return mode

    feed = FakeFeed()
    desk.stocks = feed
    calls = []
    desk._reload_klines = lambda: calls.append('reload')
    desk._on_set_adjust({'mode': 'qfq', 'symbol': 'SSE.600000'})
    assert feed.mode == 'qfq'
    assert desk._chart_adjust == 'qfq'
    assert user_prefs.settings()['chart_adjust'] == 'qfq'
    assert calls == ['reload']
    patch = next(item for item in reversed(desk.sent)
                 if item.get('type') == 'chart_adjust')
    assert patch['mode'] == 'qfq' and patch['ok'] is True

    desk._on_set_adjust({'mode': 'hfq'})
    assert feed.mode == 'hfq'
    assert user_prefs.settings()['chart_adjust'] == 'hfq'
    desk._on_set_adjust({'mode': 'bad'})
    assert feed.mode == 'hfq' and desk._chart_adjust == 'hfq'


def test_stock_api_set_adjust_type_clears_frame_cache():
    from minibt.stock_api import StockApi

    class Au:
        NONE = 0
        QFQ = 1
        HFQ = 2

    api = object.__new__(StockApi)
    api._AuType = Au
    api._adjust = Au.NONE
    api._frames = {('SH.600000', 60): object()}
    api._changed = {('SH.600000', 60)}
    assert api.set_adjust_type('qfq') == 'qfq'
    assert api._adjust == Au.QFQ
    assert api._frames == {} and api._changed == set()
    assert api.set_adjust_type('hfq') == 'hfq'
    assert api._adjust == Au.HFQ
    assert api.set_adjust_type('invalid') == 'none'
    assert api._adjust == Au.NONE
