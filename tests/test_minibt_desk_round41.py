"""第 41 轮：期货报价引用缓存 / 可见行差分推送 ✓"""
from __future__ import annotations

import json
from types import SimpleNamespace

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


def _patches(desk):
    out = []
    for script in desk.sent:
        text = str(script)
        if text.startswith('window.__desk.applyPatch('):
            out.append(json.loads(
                text[len('window.__desk.applyPatch('):-2]))
    return out


def test_quote_ref_cache_avoids_repeated_get_quote():
    from minibt.desk.feeds import FuturesFeed

    class Quote:
        last_price = 100.0
        pre_settlement = 99.0
        bid_price1 = 99.5
        bid_volume1 = 1
        ask_price1 = 100.5
        ask_volume1 = 1
        upper_limit = 110.0
        lower_limit = 90.0
        volume = 10
        open = 99.5
        highest = 101.0
        lowest = 99.0
        pre_close = 99.5
        datetime = '2026-10-26T10:00:00Z'
        price_tick = 1.0
        instrument_name = 'test'

    class Api:
        _data = {'symbols': {}}

        def __init__(self):
            self.calls = 0
            self.quote = SimpleNamespace(**Quote.__dict__)

        def get_quote(self, symbol):
            self.calls += 1
            return self.quote

    api = Api()
    feed = FuturesFeed(api, 'futures')
    first = feed.quotes(['SHFE.rb2601'])
    second = feed.quotes(['SHFE.rb2601'])
    assert api.calls == 1
    assert first[0]['last'] == second[0]['last'] == 100.0

    # 天勤 Quote 是就地更新对象：后续只读引用就能看到新价 ✓
    api.quote.last_price = 205.0
    third = feed.quotes(['SHFE.rb2601'])
    assert api.calls == 1
    assert third[0]['last'] == 205.0

    # 换 api（重连）→ 引用缓存失效，重新订阅 ✓
    api2 = Api()
    feed.api = api2
    fourth = feed.quotes(['SHFE.rb2601'])
    assert api2.calls == 1 and fourth[0]['last'] == 100.0


def test_refresh_visible_pushes_only_changed_rows(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    rows = {
        'SHFE.a': {'symbol': 'SHFE.a', 'name': 'A', 'last': 100.0,
                   'chg': 1.0, 'volume': 10.0},
        'SHFE.b': {'symbol': 'SHFE.b', 'name': 'B', 'last': 200.0,
                   'chg': 2.0, 'volume': 20.0},
    }

    class Feed:
        kind = 'futures'
        channel = 'futures'
        api = None

        def available(self):
            return True

        def quotes(self, keys):
            return [dict(rows[key]) for key in keys if key in rows]

    feed = Feed()
    desk.feeds = [feed]
    desk.futures = feed
    desk._last_rows = {
        key: {'symbol': key} for key in rows
    }
    desk.visible = list(rows)
    monkeypatch.setattr(desk, '_sync_chart_subscriptions', lambda: None)
    monkeypatch.setattr(desk, '_heatmap_on_quotes', lambda: None)

    desk._refresh_visible()
    first = [p for p in _patches(desk) if p.get('type') == 'rows_update']
    assert first and len(first[-1]['rows']) == 2

    desk.sent.clear()
    desk._refresh_visible()
    assert not [p for p in _patches(desk)
                if p.get('type') == 'rows_update']

    rows['SHFE.b'] = dict(rows['SHFE.b'], last=201.5)
    desk.sent.clear()
    desk._refresh_visible()
    changed = [p for p in _patches(desk) if p.get('type') == 'rows_update']
    assert changed
    assert [row['symbol'] for row in changed[-1]['rows']] == ['SHFE.b']
    assert desk._last_rows['SHFE.b']['last'] == 201.5
    desk.close()
