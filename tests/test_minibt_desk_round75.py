# coding: utf-8
"""第 75 轮回归：第 2 页 cell0 独立周期预警线实盘触发与 triggered_bar 落库 ✓"""
from __future__ import annotations

from types import SimpleNamespace

import pytest


class _AlertQuoteFeed:
    kind = 'futures'
    channel = 'futures'
    api = None

    def __init__(self, price=101.0):
        self.price = price
        self.spec_calls = []

    def available(self):
        return True

    def spec(self, symbol):
        self.spec_calls.append(symbol)
        return SimpleNamespace(last_price=self.price)


def _desk(tmp_path, monkeypatch, reset_alerts=True):
    from minibt.desk import app as appmod, notify, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(user_prefs, 'ALERTS_FILE',
                        str(tmp_path / 'alerts.json'))
    monkeypatch.setattr(notify, 'notify_price_alert', lambda *a, **k: None)
    desk = appmod.Desk(offline=True)
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    if reset_alerts:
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


def _setup_page2(desk, tab='DCE.l2701'):
    """规范页 60 周期 + 第 2 页左右布局 cell0 独立 300 周期。"""
    info = desk.tabs[tab] = {
        'symbol': tab,
        'cycle': 60,
        '_kline_time': 1_700_003_600,
        '_last_closed_time': 1_700_003_000,
    }
    page = f'chart:{tab}~2'
    page_info = desk._page_info(page, tab)
    page_info['cycle'] = 300
    page_info['layout'] = {
        'cols': 2, 'rows': 1,
        'cells': [
            {'symbol': tab, 'cycle': 300},
            {'symbol': 'DCE.l2702', 'cycle': 60},
        ],
    }
    page_info['_kline_time'] = 1_700_017_400
    page_info['_last_closed_time'] = 1_700_017_100
    page_info['_last_bar_change_from'] = 1_700_017_100
    return info, page, page_info


def test_page2_cell0_price_line_alert_fires_on_page_closed_bar_and_persists(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        info, page, page_info = _setup_page2(desk)
        feed = _AlertQuoteFeed(101.0)
        desk.feeds = [feed]

        # 与图表价格线菜单「预警」一致的载荷：只带 page/cell，不带 cycle。
        desk._on_add_alert({
            'symbol': 'DCE.l2701', 'price': 101.0, 'cross': '上穿',
            'action': 'none', 'qty': 1, 'line': True,
            'page': page, 'cell': 0, 'repeat': False, '_silent': True,
        })
        alert = desk.alerts[-1]
        assert alert['page'] == page
        assert alert['cell'] == 0
        assert alert['cycle'] == 0
        alert['prev'] = 99.0
        desk.pushes.clear()
        desk.check_alerts()

        expected_key = f'DCE.l2701|{page}|0|1700017100|300'
        assert alert['fired'] is True
        assert alert['triggered_bar'] == expected_key
        fired = [p for p in desk.pushes
                 if isinstance(p, dict) and p.get('type') == 'alert_fired']
        assert len(fired) == 1
        assert fired[0]['page'] == page
        assert fired[0]['cell'] == 0
        # 只调用本页 cell0 品种行情，不串规范页的 60 周期闭合时间。
        assert feed.spec_calls and set(feed.spec_calls) == {'DCE.l2701'}
        assert '1700003000' not in expected_key

        saved = tmp_path / 'alerts.json'
        assert saved.exists()
        text = saved.read_text(encoding='utf-8')
        assert expected_key in text

        # 模拟重启：同一根闭合 bar 再次评估 → duplicate_bar，不重复通知。
        alert['fired'] = False
        desk._save_alerts()
        again = _desk(tmp_path, monkeypatch, reset_alerts=False)
        try:
            again.feeds = [feed]
            _setup_page2(again)
            loaded = again.alerts[-1]
            assert loaded['triggered_bar'] == expected_key
            again.pushes.clear()
            again.check_alerts()
            assert not [p for p in again.pushes
                        if isinstance(p, dict)
                        and p.get('type') == 'alert_fired']
            assert loaded['fired'] is not True
        finally:
            again.close()
    finally:
        desk.close()


def test_page2_cell0_alert_uses_new_page_bar_after_rollover(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        info, page, page_info = _setup_page2(desk)
        feed = _AlertQuoteFeed(101.0)
        desk.feeds = [feed]
        desk._on_add_alert({
            'symbol': 'DCE.l2701', 'price': 101.0, 'cross': '上穿',
            'action': 'none', 'qty': 1, 'line': True,
            'page': page, 'cell': 0, 'repeat': False, '_silent': True,
        })
        alert = desk.alerts[-1]
        alert['prev'] = 99.0
        desk.check_alerts()
        first_key = alert['triggered_bar']
        assert first_key.endswith('|1700017100|300')

        # 本页新的闭合 bar（+300s）且价格继续上穿 → 放行新 key。
        page_info['_last_closed_time'] = 1_700_017_400
        page_info['_last_bar_change_from'] = 1_700_017_400
        page_info['_kline_time'] = 1_700_017_700
        feed.price = 103.0
        alert['fired'] = False
        alert['prev'] = 100.0
        desk.pushes.clear()
        desk.check_alerts()
        assert alert['fired'] is True
        assert alert['triggered_bar'] == f'DCE.l2701|{page}|0|1700017400|300'
        assert alert['triggered_bar'] != first_key
        fired = [p for p in desk.pushes
                 if isinstance(p, dict) and p.get('type') == 'alert_fired']
        assert len(fired) == 1 and fired[0]['last'] == 103.0
        # 规范页仍是旧闭合时间，证明没有串到规范页。
        assert info['_last_closed_time'] == 1_700_003_000
    finally:
        desk.close()


def test_page2_cell1_alert_does_not_rebind_page_info_parent(
        tmp_path, monkeypatch):
    """cell1 合约与页签主合约不同时，告警检查不得把本页 `_PageInfo` 重绑到 cell1。"""
    desk = _desk(tmp_path, monkeypatch)
    try:
        info, page, page_info = _setup_page2(desk)
        assert page_info.parent is info
        feed = _AlertQuoteFeed(101.0)
        desk.feeds = [feed]
        desk._on_add_alert({
            'symbol': 'DCE.l2702', 'price': 101.0, 'cross': '上穿',
            'action': 'none', 'qty': 1, 'line': True,
            'page': page, 'cell': 1, 'repeat': False, '_silent': True,
        })
        alert = desk.alerts[-1]
        alert['prev'] = 99.0
        desk.pushes.clear()
        desk.check_alerts()

        assert alert['fired'] is True
        assert alert['triggered_bar'] == (
            f'DCE.l2702|{page}|1|1700017100|300')
        # 本页父字典 / 主合约保持原样，且没有凭空多出 cell1 的 tab ✓
        assert page_info.parent is info
        assert page_info.get('symbol') == 'DCE.l2701'
        assert 'DCE.l2702' not in desk.tabs
        assert set(feed.spec_calls) == {'DCE.l2702'}
    finally:
        desk.close()

