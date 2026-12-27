"""A8 前半：行情状态 / 失败原因 / 重试按钮（后端状态机 + 推送）。"""
from __future__ import annotations

import time


class _Feed:
    kind = 'futures'
    api = object()

    def available(self) -> bool:
        return True


def _desk():
    from minibt.desk.app import Desk

    desk = Desk.__new__(Desk)
    desk.feeds = []
    desk.pushed = []
    desk.push = lambda patch: desk.pushed.append(patch)
    return desk


def test_market_status_no_feed_is_failed_with_remedy():
    desk = _desk()
    payload = desk.market_status_for('SHFE.demo', {'cycle': 60})
    assert payload['type'] == 'market_status'
    assert payload['status'] == 'failed'
    assert '未连接行情源' in payload['reason']
    assert payload['remedy']
    assert payload['retry'] is True
    assert payload['local'] is False


def test_market_status_live_delayed_closed_connecting():
    desk = _desk()
    desk.feeds = [_Feed()]
    live = desk.market_status_for('SHFE.demo', {'cycle': 60})
    assert live['status'] == 'live'
    assert live['reason'] == ''

    desk._looks_like_session = lambda *a, **k: True      # noqa: SLF001
    now = time.monotonic()
    info = {
        'cycle': 60, '_market_stale': True,
        '_market_stale_idle': 120.0, '_kline_at': now,
    }
    delayed = desk.market_status_for('SHFE.demo', info)
    assert delayed['status'] == 'delayed'
    assert '120' in delayed['reason']
    assert delayed['retry'] is True

    desk._looks_like_session = lambda *a, **k: False     # noqa: SLF001
    closed = desk.market_status_for('SHFE.demo', info)
    assert closed['status'] == 'closed'
    assert closed['retry'] is False

    info2 = {'cycle': 60, '_cycle_wait': {'cycle': 300}}
    connecting = desk.market_status_for('SHFE.demo', info2)
    assert connecting['status'] == 'connecting'
    assert '切换周期' in connecting['reason']


def test_looks_like_session_excludes_commodity_lunch_break():
    from minibt.desk.app import Desk

    lunch = time.mktime((2026, 12, 23, 13, 15, 0, 0, 0, -1))
    assert Desk._looks_like_session(lunch) is False
    assert Desk._looks_like_session(lunch, 'DCE.v2701') is False
    assert Desk._looks_like_session(lunch, 'SSE.600000') is True
    reopen = time.mktime((2026, 12, 23, 13, 30, 0, 0, 0, -1))
    assert Desk._looks_like_session(reopen, 'DCE.v2701') is True


def test_refresh_home_runs_on_chart_page_for_right_watchlist():
    desk = _desk()
    calls: list = []
    desk.home_payload = lambda **kw: (calls.append(kw) or {
        'watchlist': [], 'rows': []})
    desk._home_active = False
    desk.ui_state = {'home': False, 'quote': False, 'chart': True,
                     'page': 'chart:SHFE.demo', 'symbol': 'SHFE.demo'}
    desk._home_at = 0.0
    desk._refresh_home()
    assert calls, '看盘页也要刷新右侧自选 / 迷你走势 ✓'
    calls.clear()
    desk._home_at = 0.0
    desk.ui_state = {'home': False, 'quote': False, 'chart': False,
                     'page': 'local:1', 'symbol': ''}
    desk._refresh_home()
    assert not calls


def test_maybe_push_market_status_only_on_change():
    desk = _desk()
    info = {'cycle': 60}
    desk._maybe_push_market_status('SHFE.demo', info)        # noqa: SLF001
    desk._maybe_push_market_status('SHFE.demo', info)        # noqa: SLF001
    assert len(desk.pushed) == 1
    assert desk.pushed[0]['status'] == 'failed'

    desk.feeds = [_Feed()]
    desk._maybe_push_market_status('SHFE.demo', info)        # noqa: SLF001
    assert len(desk.pushed) == 2
    assert desk.pushed[-1]['status'] == 'live'
