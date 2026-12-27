"""9.7 N3：本机历史保留 / 回看，个股事件按 symbol 过滤与统一字段。"""
from __future__ import annotations

import datetime as _dt
import os

import pytest

from minibt.desk import tools, user_prefs
from minibt.desk.info import cache, providers, service, sources


def _today() -> _dt.date:
    return _dt.date.today()  # noqa: DTZ011


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, 'DB_FILE', str(tmp_path / 'info.db'))
    monkeypatch.setattr(tools, 'AUDIT_FILE', str(tmp_path / 'audit.jsonl'))
    monkeypatch.setattr(user_prefs, 'PREFS_FILE',
                        str(tmp_path / 'prefs.json'))
    monkeypatch.setattr(providers, 'akshare_info',
                        lambda: {'installed': True, 'version': 'test'})
    cache._PRUNE_AT.clear()
    yield
    cache._PRUNE_AT.clear()


def test_history_persists_and_prune_retention():
    today = _today()
    recent_day = (today - _dt.timedelta(days=10)).isoformat()
    old_day = (today - _dt.timedelta(days=100)).isoformat()
    recent = sources.make_news_event(
        title='近期快讯', summary='保留', source='新浪财经',
        source_id='sina', published=f'{recent_day} 09:00')
    old = sources.make_news_event(
        title='很久以前的快讯', summary='裁剪', source='新浪财经',
        source_id='sina', published=f'{old_day} 09:00')
    cache.save_news([recent, old])
    cache.save_calendar([
        sources.make_calendar_event(
            day=recent_day, time_text='20:30', region='美国',
            title='近期数据', importance=2, source='华尔街见闻',
            source_id='ws'),
        sources.make_calendar_event(
            day=old_day, time_text='20:30', region='美国',
            title='过期数据', importance=2, source='华尔街见闻',
            source_id='ws'),
    ])
    assert os.path.isfile(cache.DB_FILE)
    assert cache.load_news(limit=10)  # 重新连接后仍可读（重启回看 ✓）
    assert len(cache.load_news(limit=10)) == 2

    assert cache.retention_days(10) == 30
    assert cache.retention_days(120) == 90
    assert cache.retention_days(45) == 45
    user_prefs.set_setting('info_history_days', 30)
    assert cache.retention_days() == 30
    user_prefs.set_setting('info_history_days', 90)
    assert cache.retention_days() == 90
    user_prefs.set_setting('info_history_days', 60)
    assert cache.retention_days() == 60

    result = cache.prune(days=60)
    assert result['ok'] is True
    assert result['days'] == 60
    assert result['news'] == 1
    assert result['calendar'] == 1

    rows = cache.load_news(limit=10)
    assert [row['title'] for row in rows] == ['近期快讯']
    assert cache.search_news('近期')[0]['title'] == '近期快讯'
    cal = cache.load_calendar([recent_day, old_day])
    assert [row['event'] for row in cal] == ['近期数据']
    stats = cache.stats()
    assert stats['news'] == 1
    assert stats['calendar'] == 1
    assert stats['retention_days'] == 60
    assert stats['oldest_news'] == recent_day
    assert stats['oldest_calendar'] == recent_day

    # 历史可通过 service 回看 ✓
    data = service.news('flash', limit=10)
    assert data['items'][0]['title'] == '近期快讯'
    cal_data = service.calendar(day=recent_day)
    assert cal_data['items'][0]['event'] == '近期数据'
    assert service.prune_history(days=30)['ok'] is True


def test_symbol_events_filters_by_symbol_and_has_unified_fields(monkeypatch):
    monkeypatch.setattr(providers, 'is_stock', lambda s: True)
    monkeypatch.setattr(service, 'symbol_info', lambda *a, **k: {
        'notices': {'items': [
            {'date': '2026-12-21', 'title': '本公司公告',
             'symbol': 'SH.600519'},
            {'date': '2026-12-20', 'title': '别的公司公告',
             'symbol': 'SZ.000001'},
            {'date': '2026-12-19', 'title': '没有 symbol 的公告'},
        ]},
    })
    data = service.symbol_events('SH.600519')
    assert data['ok'] is True
    titles = [item['title'] for item in data['items']]
    assert '本公司公告' in titles
    assert '没有 symbol 的公告' in titles
    assert '别的公司公告' not in titles
    item = next(row for row in data['items']
                if row['title'] == '本公司公告')
    assert item['kind'] == 'notice'
    assert item['symbol'] == 'SH.600519'
    assert item['symbols'] == ['SH.600519']
    assert item['source_id'] == 'eastmoney_notice'
    assert item['sources'] == ['东方财富 · 公告']
    assert item['importance_level'] in ('low', 'medium', 'high')
    assert item['category'] == 'notice'
    assert item['published'] == '2026-12-21'
    assert item['url'].endswith('/notices/stock/600519.html')


def test_futures_symbol_events_match_variety_and_contract(monkeypatch):
    monkeypatch.setattr(providers, 'is_stock', lambda s: False)
    monkeypatch.setattr(providers, 'variety_of', lambda s: 'ag')
    monkeypatch.setattr(service, 'symbol_info', lambda *a, **k: {
        'contract': {'items': [{'variety': '白银'}]},
    })
    monkeypatch.setattr(service.cache, 'load_calendar',
                        lambda days, limit=400: [
        {'day': '2026-12-21', 'time': '09:00', 'event': '白银库存数据',
         'importance': 2, 'source': '华尔街见闻', 'source_id': 'ws',
         'category': 'macro', 'url': 'https://example.com/ag',
         'region': 'US', 'forecast': '3.7%', 'previous': '3.8%',
         'actual': ''},
        {'day': '2026-12-21', 'time': '10:00', 'event': 'AG2612 交割提示',
         'importance': 1, 'source': '百度股市通', 'source_id': 'baidu'},
        {'day': '2026-12-21', 'time': '11:00', 'event': '黄金库存数据',
         'importance': 2, 'source': '华尔街见闻', 'source_id': 'ws'},
    ])
    data = service.symbol_events('SHFE.ag2612')
    assert data['ok'] is True
    titles = [item['title'] for item in data['items']]
    assert '白银库存数据' in titles
    assert 'AG2612 交割提示' in titles
    assert '黄金库存数据' not in titles
    first = data['items'][0]
    assert first['kind'] == 'variety'
    assert first['symbol'] == 'SHFE.ag2612'
    assert first['symbols'] == ['SHFE.ag2612']
    assert first['source_id'] == 'ws'
    assert first['sources'] == ['华尔街见闻']
    assert first['importance'] == 2
    assert first['importance_level'] == 'medium'
    assert first['region'] == 'US'
    assert first['forecast'] == '3.7%'
    assert first['previous'] == '3.8%'
    assert first['actual'] == ''
    assert first['url'] == 'https://example.com/ag'
