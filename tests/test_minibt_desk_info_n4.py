"""9.7 N4：重要事件触发已有 news_macro 告警（统一 Event 字段兼容）。"""
from __future__ import annotations

import time as _time

import pytest

from minibt.desk import tools as desk_tools
from minibt.desk import user_prefs


@pytest.fixture()
def desk(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setenv('MINIBT_DESK_OPS_DIR', str(tmp_path / 'ops'))
    monkeypatch.setattr(desk_tools, 'AUDIT_FILE', str(tmp_path / 'a.jsonl'))
    user_prefs.set_setting('ai_desk_allow', True)
    from minibt.desk.app import Desk
    instance = Desk(offline=True)
    instance._booted = True
    instance.push = lambda patch: None
    return instance


@pytest.fixture()
def sent(desk, monkeypatch):
    rows = []

    def fake_send(title, text='', *, level='info'):
        rows.append({'title': title, 'text': text, 'level': level})
        return {'results': [{'channel': 'xtuis', 'ok': True}]}

    monkeypatch.setattr(desk.ops_view().notifier, 'send', fake_send)
    return rows


def test_macro_alert_uses_unified_event_fields(desk, sent, monkeypatch):
    ops = desk.ops_view()
    ops.alert_rules.save([{
        'id': 'news_macro', 'enabled': True, 'threshold': 60,
        'min_interval': 0,
    }])
    today = _time.strftime('%Y-%m-%d')
    soon = _time.strftime('%H:%M', _time.localtime(_time.time() + 600))
    rows = [
        {'id': 'e1', 'day': today, 'time': soon, 'region': '美国',
         'event': '初请失业金', 'title': '初请失业金', 'importance': 3,
         'importance_level': 'high', 'source': '华尔街见闻'},
        {'id': 'e2', 'day': today, 'time': soon, 'region': '日本',
         'title': '日本CPI', 'importance': 2,
         'importance_level': 'medium', 'source': '百度股市通'},
        {'id': 'e3', 'day': today, 'time': soon, 'region': '欧元区',
         'event': '低重要度事件', 'importance': 0,
         'importance_level': 'low'},
    ]
    from minibt.desk import info as info_mod
    monkeypatch.setattr(info_mod, 'calendar',
                        lambda **k: {'items': rows, 'stale': False})
    desk._news_at = 0
    desk._watch_alerts()
    titles = [row['title'] for row in sent]
    assert any('宏观临近：初请失业金' in title for title in titles)
    assert any('宏观临近：日本CPI' in title for title in titles)
    assert all('低重要度' not in title for title in titles)
    detail = next(row['text'] for row in sent
                  if '初请失业金' in row['title'])
    assert '华尔街见闻' in detail
    assert '还有' in detail


def test_macro_alert_still_skips_stale_cache(desk, sent, monkeypatch):
    ops = desk.ops_view()
    ops.alert_rules.save([{
        'id': 'news_macro', 'enabled': True, 'threshold': 60,
        'min_interval': 0,
    }])
    today = _time.strftime('%Y-%m-%d')
    soon = _time.strftime('%H:%M', _time.localtime(_time.time() + 600))
    from minibt.desk import info as info_mod
    monkeypatch.setattr(info_mod, 'calendar', lambda **k: {
        'stale': True,
        'items': [{'id': 'e1', 'day': today, 'time': soon,
                   'region': '美国', 'event': '初请失业金',
                   'importance': 3, 'importance_level': 'high'}],
    })
    desk._news_at = 0
    desk._watch_alerts()
    assert sent == []
