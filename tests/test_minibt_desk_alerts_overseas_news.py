# coding: utf-8
"""告警：关键词规则也扫**海外新闻**（`overseas` 口径，Yahoo Finance）✓

2026-12-26：
* `_watch_alerts()` 的关键词分支以前只看 `info.news('flash')` → 英文快讯
  （Fed / CPI / 降息这类关键词）永远不触发；
* 现在快讯 + 海外一起扫（同一套基线 / 去重 / 限流），海外缓存过期时顺手
  触发一次后台补抓（`OVERSEAS_NEWS_EVERY = 300s` 节流 ✓）。
"""
from __future__ import annotations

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
    rows: list[dict] = []

    def fake_send(title, text='', *, level='info'):
        rows.append({'title': title, 'text': text, 'level': level})
        return {'results': [{'channel': 'xtuis', 'ok': True}]}

    monkeypatch.setattr(desk.ops_view().notifier, 'send', fake_send)
    return rows


def _rule(desk, keywords):
    ops = desk.ops_view()
    ops.alert_rules.save([{'id': 'news_keyword', 'enabled': True}])
    ops.alert_rules.save_settings({'keywords': keywords})
    return ops


def test_keyword_scan_reads_overseas_feed(desk, sent, monkeypatch):
    _rule(desk, ['Fed'])
    from minibt.desk import info as info_mod
    seen_kinds: list[str] = []
    overseas: list[dict] = []

    def fake_news(kind='flash', *args, **kwargs):
        seen_kinds.append(kind)
        if kind == 'overseas':
            return {'items': list(overseas), 'stale': False}
        return {'items': [], 'stale': False}

    monkeypatch.setattr(info_mod, 'news', fake_news)
    monkeypatch.setattr(info_mod, 'refresh_news',
                        lambda *a, **k: None)      # 不该被调到（stale=False）
    desk._news_at = 0
    desk._watch_alerts()
    assert 'overseas' in seen_kinds              # ★ 海外口径被扫到了 ✓
    assert sent == []                            # 首扫 = 基线，不推 ✓

    overseas.append({'id': 'yh-1', 'source': 'Yahoo Finance · 美股大盘',
                     'title': 'Fed officials signal one more hike',
                     'published': '2026-12-26 08:00'})
    desk._news_at = 0
    desk._watch_alerts()
    hits = [row for row in sent if '关键词「Fed」' in row['title']]
    assert hits and 'Fed officials' in hits[0]['title']
    assert 'Yahoo Finance' in hits[0]['text']
    # 同一条不重复推 ✓
    before = len(sent)
    desk._news_at = 0
    desk._watch_alerts()
    assert len(sent) == before


def test_stale_overseas_cache_triggers_background_refresh(desk, monkeypatch):
    _rule(desk, ['Fed'])
    from minibt.desk import info as info_mod
    refreshed: list[str] = []

    def fake_news(kind='flash', *args, **kwargs):
        return {'items': [], 'stale': kind == 'overseas'}

    def fake_refresh(kind='flash', *args, **kwargs):
        refreshed.append(kind)
        return True

    monkeypatch.setattr(info_mod, 'news', fake_news)
    monkeypatch.setattr(info_mod, 'refresh_news', fake_refresh)
    desk._news_at = 0
    desk._watch_alerts()
    assert refreshed == ['overseas']             # 过期 → 顺手补抓 ✓
    # 节流：`OVERSEAS_NEWS_EVERY`（300s）内不再重复抓 ✓
    desk._news_at = 0
    desk._watch_alerts()
    assert refreshed == ['overseas']


def test_fresh_overseas_cache_does_not_refresh(desk, monkeypatch):
    _rule(desk, ['Fed'])
    from minibt.desk import info as info_mod
    refreshed: list[str] = []
    monkeypatch.setattr(info_mod, 'news',
                        lambda kind='flash', *a, **k: {'items': [],
                                                       'stale': False})
    monkeypatch.setattr(info_mod, 'refresh_news',
                        lambda *a, **k: refreshed.append(1))
    desk._news_at = 0
    desk._watch_alerts()
    assert refreshed == []


def test_overseas_rows_do_not_trigger_symbol_rule(desk, sent, monkeypatch):
    """海外新闻没有 symbol → 不该走「自选 / 持仓」那一条 ✓"""
    _rule(desk, [])
    desk._watch_symbols = lambda: ['SSE.600519']
    from minibt.desk import info as info_mod
    overseas = [{'id': 'yh-9', 'title': 'Some US stock news', 'symbol': ''}]

    def fake_news(kind='flash', *args, **kwargs):
        return {'items': list(overseas) if kind == 'overseas' else [],
                'stale': False}

    monkeypatch.setattr(info_mod, 'news', fake_news)
    monkeypatch.setattr(info_mod, 'refresh_news', lambda *a, **k: None)
    desk._news_at = 0
    desk._watch_alerts()
    desk._news_at = 0
    desk._watch_alerts()
    assert sent == []
