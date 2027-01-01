# coding: utf-8
"""第 66 轮回归：
第 2 页 cell0 的页级收盘标记 / 当前 bar 时间只读本页 `_PageInfo`，
不串规范页；告警门控按本页 page/cell 生成独立 bar_key 并去重。
"""
from __future__ import annotations

import pytest


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = appmod.Desk(offline=True)
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def test_page2_alert_gate_uses_page_closed_bar_and_key(tmp_path, monkeypatch):
    from minibt.desk import alert_liveness as liveness

    desk = _desk(tmp_path, monkeypatch)
    tab = 'DCE.l2701'
    page = f'chart:{tab}~2'
    info = desk.tabs[tab] = {
        'cycle': 60,
        '_kline_time': 1_700_003_600,
        '_last_closed_time': 1_700_003_000,
    }
    page_info = desk._page_info(page, tab)
    page_info['cycle'] = 300
    page_info['_kline_time'] = 1_700_017_400
    page_info['_last_closed_time'] = 1_700_017_100
    page_info['_last_bar_change_from'] = 1_700_017_100
    page_info['_last_closed_at'] = 1.0

    # 页级 `_PageInfo` 只读本页本地键，不落到规范页父字典
    assert liveness.info_bar_time(page_info) == 1_700_017_400
    assert liveness.closed_bar_time(page_info) == 1_700_017_100
    assert liveness.closed_bar_time(info) == 1_700_003_000
    assert page_info.get('_last_closed_at') == 1.0
    assert info.get('_last_closed_at') is None

    alert = {
        'symbol': tab, 'page': page, 'cell': 0, 'cycle': 300,
        'repeat': False,
    }
    gate = liveness.alert_live_gate(
        alert, page_info, now=1_700_020_000)
    assert gate['allow'] is True
    assert gate['bar_key'] == f'{tab}|{page}|0|1700017100|300'

    alert['triggered_bar'] = gate['bar_key']
    again = liveness.alert_live_gate(
        alert, page_info, now=1_700_020_000)
    assert again['allow'] is False
    assert again['reason'] == 'duplicate_bar'

    # 下一根闭合后放行新 key
    page_info['_last_closed_time'] = 1_700_017_400
    page_info['_kline_time'] = 1_700_017_700
    nxt = liveness.alert_live_gate(
        alert, page_info, now=1_700_020_000)
    assert nxt['allow'] is True
    assert nxt['bar_key'] != gate['bar_key']