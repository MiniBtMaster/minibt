"""资讯中心 N2 筛选：日历地区 / 重要度 / 分类 / 日期，快讯来源 / 时间 / 标的 / 自选。"""
from __future__ import annotations

import datetime as _dt

import pytest

from minibt.desk import tools, user_prefs
from minibt.desk.commands_info import InfoCommands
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
    yield


def _calendar_rows():
    today = _today().isoformat()
    tomorrow = (_today() + _dt.timedelta(days=1)).isoformat()
    return [
        sources.make_calendar_event(
            day=today, time_text='20:30', region='美国',
            title='美国初请失业金', actual='22', forecast='21',
            previous='20', importance=3, source='华尔街见闻',
            source_id='ws', category='macro'),
        sources.make_calendar_event(
            day=today, time_text='09:30', region='中国',
            title='中国CPI', actual='0.5', forecast='0.4',
            previous='0.3', importance=2, source='百度股市通',
            source_id='baidu', category='data'),
        sources.make_calendar_event(
            day=tomorrow, time_text='21:00', region='日本',
            title='日本央行讲话', importance=1, source='华尔街见闻',
            source_id='ws', category='event'),
    ]


def test_calendar_filters_region_importance_category_and_range():
    rows = _calendar_rows()
    cache.save_calendar(rows)
    today = _today().isoformat()
    tomorrow = (_today() + _dt.timedelta(days=1)).isoformat()

    data = service.calendar(days=2)
    assert data['count'] == 3

    us = service.calendar(days=2, regions=['us'])
    assert [row['event'] for row in us['items']] == ['美国初请失业金']
    cn = service.calendar(days=2, regions=['cn'])
    assert [row['event'] for row in cn['items']] == ['中国CPI']

    high = service.calendar(days=2, importance=['high'])
    assert [row['event'] for row in high['items']] == ['美国初请失业金']
    medium = service.calendar(days=2, importance=['medium'])
    assert [row['event'] for row in medium['items']] == ['中国CPI']
    low = service.calendar(days=2, importance=['low'])
    assert [row['event'] for row in low['items']] == ['日本央行讲话']

    macro = service.calendar(days=2, categories=['macro'])
    assert [row['event'] for row in macro['items']] == ['美国初请失业金']
    data_only = service.calendar(days=2, categories=['数据'])
    assert [row['event'] for row in data_only['items']] == ['中国CPI']

    baidu = service.calendar(days=2, sources=['baidu'])
    assert [row['event'] for row in baidu['items']] == ['中国CPI']

    combined = service.calendar(days=2, regions=['us', 'jp'],
                                importance=['high'], categories=['macro'],
                                sources=['ws'])
    assert [row['event'] for row in combined['items']] == ['美国初请失业金']

    ranged = service.calendar(start=today, end=tomorrow)
    assert ranged['count'] == 3
    only_tomorrow = service.calendar(start=tomorrow, end=tomorrow)
    assert [row['event'] for row in only_tomorrow['items']] == [
        '日本央行讲话']


def test_news_filters_sources_since_and_symbols():
    today = _today().isoformat()
    yesterday = (_today() - _dt.timedelta(days=1)).isoformat()
    news = [
        sources.make_news_event(
            title='浦发银行快讯', summary='银行', source='新浪财经',
            source_id='sina', published=f'{today} 09:00',
            importance=2),
        sources.make_news_event(
            title='旧闻', summary='旧', source='财联社',
            source_id='cls', published=f'{yesterday} 09:00'),
        sources.make_news_event(
            title='BTC 波动', summary='加密', source='财联社',
            source_id='cls', published=f'{today} 08:00'),
    ]
    news[0]['symbol'] = 'SSE.600000'
    news[0]['symbols'] = ['SSE.600000']
    cache.save_news(news)

    all_rows = service.news('flash', limit=10)
    assert all_rows['count'] == 3

    sina = service.news('flash', limit=10, sources=['sina'])
    assert [row['title'] for row in sina['items']] == ['浦发银行快讯']

    since = service.news('flash', limit=10, since=f'{today} 00:00')
    assert {row['title'] for row in since['items']} == {
        '浦发银行快讯', 'BTC 波动'}

    by_symbol = service.news('flash', limit=10, symbols=['SSE.600000'])
    assert [row['title'] for row in by_symbol['items']] == ['浦发银行快讯']

    combined = service.news(
        'flash', limit=10, sources=['cls'], since=f'{today} 00:00',
        symbols=['SSE.600000'])
    assert combined['items'] == []


class FakeDesk(InfoCommands):
    def __init__(self):
        self.pushed = []
        self.logs = []
        self.watchlist = ['SSE.600000']

    def push(self, patch):
        self.pushed.append(patch)

    def push_log(self, text, level='info'):
        self.logs.append((level, text))

    def _annotate_news_symbols(self, items):
        return items

    def _related_context(self):
        return ['SSE.600000'], ['浦发银行']


def test_commands_forward_filters_and_only_watchlist(monkeypatch):
    from minibt.desk import info as info_pkg
    monkeypatch.setattr(info_pkg, 'refresh_calendar',
                        lambda *args, **kwargs: False)
    monkeypatch.setattr(info_pkg, 'refresh_news',
                        lambda *args, **kwargs: False)

    today = _today().isoformat()
    cache.save_calendar(_calendar_rows())
    cache.meta_set(f'calendar:{today}', '3')
    desk = FakeDesk()
    desk._on_info_calendar({
        'day': today, 'regions': ['us'], 'importance': ['high'],
        'categories': ['macro'], 'sources': ['ws'],
    })
    patch = desk.pushed[-1]
    assert patch['type'] == 'info_calendar'
    assert [row['event'] for row in patch['items']] == ['美国初请失业金']

    cache.save_news([
        sources.make_news_event(
            title='市场快讯', summary='银行', source='新浪财经',
            source_id='sina', published=f'{today} 09:00'),
        sources.make_news_event(
            title='无关资讯', summary='其它', source='新浪财经',
            source_id='sina', published=f'{today} 08:00'),
    ])
    cache.meta_set('flash', '2')
    desk._on_info_news({
        'kind': 'flash', 'sources': ['sina'], 'limit': 10,
        'only_watchlist': True, 'since': f'{today} 00:00',
    })
    patch = desk.pushed[-1]
    assert patch['type'] == 'info_news'
    assert patch['items'] == []          # 没有 symbol 且标题里的名称需命中
    # 带 symbol 的条目能通过自选过滤
    cache.save_news([{
        **sources.make_news_event(
            title='无关标题', summary='其它', source='新浪财经',
            source_id='sina', published=f'{today} 09:00'),
        'symbol': 'SSE.600000',
    }])
    desk._on_info_news({
        'kind': 'flash', 'sources': ['sina'], 'limit': 10,
        'only_watchlist': True,
    })
    patch = desk.pushed[-1]
    assert [item['title'] for item in patch['items']] == ['无关标题']
