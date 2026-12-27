# coding: utf-8
"""交易时段识别 + 收盘只提示一次（国内精确 / 国外时区 / 未知保守）✓"""
from __future__ import annotations

import datetime as dt
import time

from minibt.desk import market_sessions as ms


def _ts(y, m, d, hh, mm):
    return time.mktime((y, m, d, hh, mm, 0, 0, 0, -1))


def test_domestic_futures_day_lunch_night_sessions():
    # 2026-12-23 周三
    assert ms.session_state('DCE.v2701', _ts(2026, 12, 23, 10, 0))['open'] is True
    lunch = ms.session_state('DCE.v2701', _ts(2026, 12, 23, 12, 0))
    assert lunch['open'] is False and lunch['phase'] == 'lunch'
    assert ms.session_state('DCE.v2701', _ts(2026, 12, 23, 13, 15))['open'] is False
    assert ms.session_state('DCE.v2701', _ts(2026, 12, 23, 13, 30))['open'] is True
    # 夜盘：au 到 02:30，rb 到 23:00
    assert ms.session_state('SHFE.au', _ts(2026, 12, 23, 2, 0))['open'] is True
    assert ms.session_state('SHFE.rb', _ts(2026, 12, 23, 22, 0))['open'] is True
    assert ms.session_state('SHFE.rb', _ts(2026, 12, 23, 23, 30))['open'] is False
    # 周五夜盘延续到周六凌晨 ✓
    assert ms.session_state('SHFE.au', _ts(2026, 12, 26, 1, 0))['open'] is True
    weekend = ms.session_state('SHFE.au', _ts(2026, 12, 26, 3, 0))
    assert weekend['open'] is False and weekend['phase'] == 'weekend'


def test_cffex_stock_hk_crypto_and_unknown_markets():
    # 中金所股指 13:15 开市；国债到 15:15
    assert ms.session_state('CFFEX.IF', _ts(2026, 12, 23, 13, 15))['open'] is True
    assert ms.session_state('CFFEX.T', _ts(2026, 12, 23, 15, 10))['open'] is True
    assert ms.session_state('SSE.600000', _ts(2026, 12, 23, 13, 15))['open'] is True
    assert ms.session_state('HK.00700', _ts(2026, 12, 23, 12, 30))['open'] is False
    assert ms.session_state('HK.00700', _ts(2026, 12, 23, 15, 0))['open'] is True
    assert ms.session_state('BINANCE.BTCUSDT', _ts(2026, 12, 23, 3, 0))['open'] is True
    # 外盘期货 / 无法识别的市场：不硬猜（open=None）→ 前端用保守提示 ✓
    comex = ms.session_state('COMEX.GC', _ts(2026, 12, 23, 10, 0))
    assert comex['known'] is False and comex['open'] is None
    assert ms.market_of('COMEX.GC') == 'global_futures'


def test_us_stock_session_respects_new_york_time_and_dst():
    # 2026-12-21 周一（EST = UTC-5）：10:00 NY = 15:00 UTC
    winter_open = dt.datetime(2026, 12, 21, 15, 0,
                              tzinfo=dt.timezone.utc).timestamp()
    winter_closed = dt.datetime(2026, 12, 21, 22, 0,
                                tzinfo=dt.timezone.utc).timestamp()
    assert ms.session_state('US.AAPL', winter_open)['open'] is True
    assert ms.session_state('US.AAPL', winter_closed)['open'] is False
    # 2026-07-20 周一（EDT = UTC-4）：10:00 NY = 14:00 UTC
    summer_open = dt.datetime(2026, 7, 20, 14, 0,
                              tzinfo=dt.timezone.utc).timestamp()
    assert ms.session_state('US.AAPL', summer_open)['open'] is True


def test_notice_key_stable_within_close_and_changes_next_session():
    a = ms.session_state('DCE.v2701', _ts(2026, 12, 23, 12, 0))
    b = ms.session_state('DCE.v2701', _ts(2026, 12, 23, 13, 20))
    assert a['notice_key'] and a['notice_key'] == b['notice_key']
    assert '午间休市' in ms.closed_reason(a)
    assert '13:30' in ms.closed_reason(a)
    # 下午收盘（15:30）与次日是不同的 key ✓
    afternoon = ms.session_state('DCE.v2701', _ts(2026, 12, 23, 15, 30))
    nextday = ms.session_state('DCE.v2701', _ts(2026, 12, 24, 15, 30))
    assert afternoon['notice_key'] != a['notice_key']
    assert afternoon['notice_key'] != nextday['notice_key']
    assert '已收盘' in ms.closed_reason(afternoon)


def test_market_status_payload_carries_notice_key_and_unknown_is_delayed(
        monkeypatch):
    from minibt.desk import commands_chart
    from minibt.desk.app import Desk

    class _Feed:
        kind = 'futures'
        api = object()

        def available(self):
            return True

    desk = Desk.__new__(Desk)
    desk.feeds = [_Feed()]
    desk.pushed = []
    desk.push = lambda patch: desk.pushed.append(patch)
    state = {
        'known': True, 'open': False, 'market': 'cn_futures',
        'notice_key': 'cn_futures|DCE.v2701|2026-12-23|100',
        'session_end': 100.0, 'next_open': 200.0, 'phase': 'closed',
    }
    monkeypatch.setattr(commands_chart._market_sessions, 'session_state',
                        lambda *a, **k: dict(state))
    monkeypatch.setattr(commands_chart._market_sessions, 'closed_reason',
                        lambda *a, **k: '已收盘（15:00），下一交易时段 21:00 开盘，暂无新行情')
    desk._looks_like_session = lambda *a, **k: False
    info = {'cycle': 60, '_market_stale': True,
            '_market_stale_idle': 120.0, '_kline_at': time.monotonic()}
    payload = desk.market_status_for('DCE.v2701', info)
    assert payload['status'] == 'closed' and payload['retry'] is False
    assert payload['notice_key'] == state['notice_key']
    assert payload['market'] == 'cn_futures'
    assert payload['next_open'] == 200.0 and payload['session_end'] == 100.0
    assert '下一交易时段' in payload['reason']
    # 同一收盘时段重复推 → 只 push 一次；新收盘 key → 再推一次 ✓
    desk._maybe_push_market_status('DCE.v2701', info)
    desk._maybe_push_market_status('DCE.v2701', info)
    assert len(desk.pushed) == 1
    state['notice_key'] = 'cn_futures|DCE.v2701|2026-12-23|300'
    desk._maybe_push_market_status('DCE.v2701', info)
    assert len(desk.pushed) == 2

    # 未知市场：即使停更也只按「延迟 / 未识别时段」提示，不报休市 ✓
    monkeypatch.setattr(commands_chart._market_sessions, 'session_state',
                        lambda *a, **k: {
                            'known': False, 'open': None,
                            'market': 'global_futures', 'notice_key': ''})
    desk._looks_like_session = lambda *a, **k: True
    unknown = desk.market_status_for('COMEX.GC', info)
    assert unknown['status'] == 'delayed'
    assert unknown['session_unknown'] is True
    assert '未识别交易时段' in unknown['reason']
    assert 'notice_key' not in unknown
