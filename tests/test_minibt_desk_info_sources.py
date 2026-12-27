"""资讯 DataSource 注册表 N1：多源合并 / 去重 / 启停 / 健康度 / 命令。"""
from __future__ import annotations

import json

import pytest

from minibt.desk import tools, user_prefs
from minibt.desk.commands_info import InfoCommands
from minibt.desk.info import cache, providers, service, sources


class FakeFrame:
    def __init__(self, rows):
        self.rows = list(rows)

    def __len__(self):
        return len(self.rows)

    def to_dict(self, orient='records'):
        assert orient == 'records'
        return [dict(row) for row in self.rows]


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, 'DB_FILE', str(tmp_path / 'info.db'))
    monkeypatch.setattr(tools, 'AUDIT_FILE', str(tmp_path / 'audit.jsonl'))
    monkeypatch.setattr(user_prefs, 'PREFS_FILE',
                        str(tmp_path / 'prefs.json'))
    monkeypatch.setattr(providers, '_throttle', lambda: None)
    user_prefs.set_setting(tools.SETTING_ALLOW, True)
    sources._HEALTH.clear()
    yield
    sources._HEALTH.clear()


class FakeDesk(InfoCommands):
    def __init__(self):
        self.pushed = []
        self.logs = []

    def push(self, patch):
        self.pushed.append(patch)

    def push_log(self, text, level='info'):
        self.logs.append((level, text))


def test_registry_has_independent_sources_and_event_fields():
    names = {source.name for source in sources.all_sources()}
    assert {'sina', 'cls', 'ws', 'baidu'} <= names
    news_kinds = [source for source in sources.all_sources()
                  if 'news' in source.kinds]
    cal_kinds = [source for source in sources.all_sources()
                 if 'calendar' in source.kinds]
    assert len(news_kinds) >= 2
    assert len(cal_kinds) >= 2

    calendar_event = sources.make_calendar_event(
        day='2026-12-21', time_text='20:30', region='美国',
        title='初请失业金', actual='22', forecast='21', previous='20',
        importance='high', source='华尔街见闻', source_id='ws')
    for key in ('id', 'kind', 'title', 'time', 'region', 'country',
                'importance', 'importance_level', 'actual', 'forecast',
                'previous', 'source', 'source_id', 'sources', 'source_ids',
                'url', 'symbols', 'related', 'received_at', 'payload'):
        assert key in calendar_event, key
    assert calendar_event['importance'] == 3
    assert calendar_event['importance_level'] == 'high'

    news_event = sources.make_news_event(
        title='央行降准', summary='降准 0.5 个百分点', source='新浪财经',
        source_id='sina', published='2026-12-21 09:30')
    for key in ('id', 'kind', 'title', 'summary', 'time', 'published',
                'source', 'source_id', 'sources', 'source_ids', 'url',
                'importance', 'importance_level', 'symbols', 'related',
                'received_at', 'payload'):
        assert key in news_event, key


def test_fetch_news_merges_and_dedupes_two_sources(monkeypatch):
    def fake_call(name, *args, **kwargs):
        if name == 'stock_info_global_sina':
            return FakeFrame([
                {'标题': '【重磅】央行降准', '内容': '央行宣布降准0.5个百分点',
                 '时间': '2026-12-21 09:30', '链接': 'https://a'},
                {'标题': '沪指翻红', '内容': 'A股拉升',
                 '时间': '2026-12-21 09:00', '链接': 'https://b'},
            ])
        if name == 'stock_info_global_cls':
            return FakeFrame([
                {'标题': '央行降准', '内容': '降准落地',
                 '发布时间': '2026-12-21 09:31', '链接': 'https://c'},
                {'标题': '财联社独家快讯', '内容': '独立内容',
                 '发布时间': '2026-12-21 09:10', '链接': 'https://d'},
            ])
        raise providers.ProviderError(f'{name} down')

    monkeypatch.setattr(providers, '_call', fake_call)
    items = providers.fetch_news('flash', limit=20)
    titles = [item['title'] for item in items]
    assert len(items) == 3
    assert any('央行降准' in title for title in titles)
    assert '沪指翻红' in titles
    assert '财联社独家快讯' in titles
    merged = next(item for item in items if '央行降准' in item['title'])
    assert set(merged['source_ids']) == {'sina', 'cls'}
    assert set(merged['sources']) == {'新浪财经', '财联社'}
    assert merged['importance_level'] in ('low', 'medium', 'high')

    status = {item['name']: item for item in sources.status_items()}
    assert status['sina']['last_ok'] > 0
    assert status['cls']['last_ok'] > 0
    assert status['ths']['last_error']
    assert status['ths']['healthy'] is False


def test_disable_source_leaves_only_other(monkeypatch):
    calls = []

    def fake_call(name, *args, **kwargs):
        calls.append(name)
        if name == 'stock_info_global_sina':
            return FakeFrame([{'标题': '新浪快讯', '内容': 'sina',
                               '时间': '2026-12-21 09:00'}])
        if name == 'stock_info_global_cls':
            return FakeFrame([{'标题': '财联社快讯', '内容': 'cls',
                               '发布时间': '2026-12-21 09:01'}])
        raise providers.ProviderError(f'{name} down')

    monkeypatch.setattr(providers, '_call', fake_call)
    for name in ('cls', 'ths', 'futu'):
        sources.set_source_config(name, enabled=False)
    assert sources.source_status('cls')['enabled'] is False
    items = providers.fetch_news('flash', limit=10)
    assert [item['title'] for item in items] == ['新浪快讯']
    assert calls == ['stock_info_global_sina']

    # 日历：关掉 ws 只剩 baidu ✓
    calendar_calls = []

    def fake_calendar(name, *args, **kwargs):
        calendar_calls.append(name)
        if name == 'macro_calendar_ws':
            return FakeFrame([{'时间': '20:30', '地区': '美国',
                               '事件': 'ws 事件', '重要性': 2}])
        if name == 'news_economic_baidu':
            return FakeFrame([{'时间': '21:00', '地区': '欧元区',
                               '事件': 'baidu 事件', '重要性': 1}])
        raise providers.ProviderError(f'{name} down')

    monkeypatch.setattr(providers, '_call', fake_calendar)
    sources.set_source_config('ws', enabled=False)
    events = providers.fetch_calendar(days=1)
    assert [event['event'] for event in events] == ['baidu 事件']
    assert calendar_calls == ['news_economic_baidu']
    assert events[0]['source_id'] == 'baidu'
    assert events[0]['sources'] == ['百度股市通']


def test_calendar_merges_duplicate_and_keeps_fields(monkeypatch):
    def fake_call(name, *args, **kwargs):
        if name == 'macro_calendar_ws':
            return FakeFrame([
                {'时间': '20:30', '地区': '美国', '事件': '美国初请失业金',
                 '今值': '22', '预期': '21', '前值': '20', '重要性': 2},
            ])
        if name == 'news_economic_baidu':
            return FakeFrame([
                {'时间': '20:30', '地区': '美国', '事件': '美国初请失业金',
                 '今值': '22', '预期': '21', '前值': '20', '重要性': 3},
                {'时间': '21:00', '地区': '日本', '事件': '日本CPI',
                 '今值': '', '预期': '2.1', '前值': '2.0', '重要性': 1},
            ])
        raise providers.ProviderError(f'{name} down')

    monkeypatch.setattr(providers, '_call', fake_call)
    events = providers.fetch_calendar(days=1)
    assert len(events) == 2
    first = events[0]
    assert first['event'] == '美国初请失业金'
    assert set(first['source_ids']) == {'ws', 'baidu'}
    assert first['importance'] == 3          # 合并时取更高重要度 ✓
    assert first['importance_level'] == 'high'
    assert first['actual'] == '22'
    assert first['forecast'] == '21'
    assert first['previous'] == '20'
    second = events[1]
    assert second['event'] == '日本CPI'
    assert second['forecast'] == '2.1'
    assert second['previous'] == '2.0'


def test_one_source_failure_degrades_but_returns_items(monkeypatch):
    def fake_call(name, *args, **kwargs):
        if name == 'stock_info_global_sina':
            return FakeFrame([{'标题': '新浪可用', '内容': 'ok',
                               '时间': '2026-12-21 09:00'}])
        raise providers.ProviderError(f'{name} down')

    monkeypatch.setattr(providers, '_call', fake_call)
    items = providers.fetch_news('flash', limit=10)
    assert items and items[0]['title'] == '新浪可用'
    status = {item['name']: item for item in sources.status_items()}
    cls = status['cls']
    assert cls['healthy'] is False
    assert 'down' in cls['last_error']
    assert cls['last_error_at'] >= cls['last_ok']

    cache.save_news(items)
    data = service.news('flash', limit=10)
    assert data['items'][0]['title'] == '新浪可用'
    assert isinstance(data['sources'], list)
    assert service.sources_status()['ok'] is True
    assert service.status()['sources']


def test_cache_persists_unified_event_fields():
    news = sources.make_news_event(
        title='央行降准', summary='降准', source='新浪财经',
        source_id='sina', published='2026-12-21 09:30',
        importance=2, category='policy')
    news['source_ids'] = ['sina', 'cls']
    news['sources'] = ['新浪财经', '财联社']
    cache.save_news([news])
    row = cache.load_news('flash', limit=5)[0]
    assert row['source_id'] == 'sina'
    assert row['source_ids'] == ['sina', 'cls']
    assert row['sources'] == ['新浪财经', '财联社']
    assert row['importance_level'] == 'medium'
    assert row['category'] == 'policy'

    event = sources.make_calendar_event(
        day='2026-12-21', time_text='20:30', region='美国',
        title='初请失业金', actual='22', forecast='21', previous='20',
        importance=2, source='华尔街见闻', source_id='ws',
        url='https://rili.jin10.com/')
    cache.save_calendar([event])
    saved = cache.load_calendar(['2026-12-21'])[0]
    assert saved['event'] == '初请失业金'
    assert saved['actual'] == '22'
    assert saved['forecast'] == '21'
    assert saved['previous'] == '20'
    assert saved['importance'] == 2
    assert saved['importance_level'] == 'medium'
    assert saved['source_id'] == 'ws'
    assert saved['sources'] == ['华尔街见闻']
    assert saved['url'] == 'https://rili.jin10.com/'
    enriched = service.calendar(day='2026-12-21')['items'][0]
    assert enriched['title'] == '初请失业金'
    assert enriched['importance_level'] == 'medium'


def test_info_sources_and_source_config_commands():
    desk = FakeDesk()
    desk._on_info_sources()
    patch = desk.pushed[-1]
    assert patch['type'] == 'info_sources'
    assert patch['ok'] is True
    assert {item['name'] for item in patch['items']} >= {
        'sina', 'cls', 'ws', 'baidu'}

    secret = 'sk-secret-123456'
    desk._on_source_config({
        'action': 'set', 'name': 'cls', 'enabled': False,
        'api_key': secret,
    })
    patch = desk.pushed[-1]
    assert patch['type'] == 'info_sources'
    item = next(row for row in patch['items'] if row['name'] == 'cls')
    assert item['enabled'] is False
    assert item['api_key_set'] is True
    assert item['api_key_hint'] == '••••3456'
    dumped = json.dumps(desk.pushed, ensure_ascii=False)
    assert secret not in dumped
    assert secret not in json.dumps(desk.logs, ensure_ascii=False)

    desk._on_source_config({'action': 'list'})
    assert desk.pushed[-1]['type'] == 'info_sources'
    assert desk.pushed[-1]['items']

    desk._on_source_config({'action': 'clear_key', 'name': 'cls'})
    item = next(row for row in desk.pushed[-1]['items']
                if row['name'] == 'cls')
    assert item['api_key_set'] is False

    desk._on_source_config({'action': 'disable', 'name': 'nope'})
    assert desk.pushed[-1]['ok'] is False
    assert '未知资讯数据源' in desk.pushed[-1]['error']

    desk._on_info_status()
    status_patch = desk.pushed[-1]
    assert status_patch['type'] == 'info_status'
    assert isinstance(status_patch['sources'], list)


def test_optional_finnhub_provider_default_off_and_requires_key():
    source = sources.get_source('finnhub')
    assert source is not None
    assert source.requires_key is True
    assert source.enabled_by_default is False
    status = {item['name']: item for item in sources.status_items()}
    finnhub = status['finnhub']
    assert finnhub['requires_key'] is True
    assert finnhub['enabled'] is False
    assert finnhub['api_key_set'] is False
    # 默认关闭：不会被现有快讯拉取选中 ✓
    active = [item.name for item in sources.active_sources('news')]
    assert 'finnhub' not in active


def _only_finnhub_enabled():
    for name in ('sina', 'cls', 'ths', 'futu'):
        sources.set_source_config(name, enabled=False)
    for name in ('ws', 'baidu'):
        sources.set_source_config(name, enabled=False)
    sources.set_source_config(
        'finnhub', enabled=True, api_key='fh-secret-123456')


def test_finnhub_key_save_auto_enables_and_legacy_prefs():
    # 仅保存 key 不传 enabled → 外部来源自动启用（修复保存 key 后仍灰色）
    sources.set_source_config('finnhub', api_key='sk-test-123456')
    status = sources.source_status('finnhub')
    assert status['enabled'] is True
    assert status['api_key_set'] is True
    # 显式关闭优先，保存 key 不会强行改回
    sources.set_source_config('finnhub', enabled=False)
    assert sources.source_status('finnhub')['enabled'] is False
    # 旧配置：已存 key 但没有 enabled 字段 → 视为启用（迁移）
    user_prefs.set_setting(sources.SETTING_KEY, {
        'finnhub': {'api_key': 'sk-legacy-1234'},
    })
    assert sources.source_status('finnhub')['enabled'] is True


def test_finnhub_news_and_calendar_with_saved_key(monkeypatch):
    _only_finnhub_enabled()
    calls = []

    def fake_http(url, params=None, headers=None, timeout=10.0):
        calls.append((url, dict(params or {})))
        if url.endswith('/news'):
            return [{
                'headline': 'Fed holds rates steady',
                'summary': 'Policy unchanged',
                'source': 'Reuters',
                'url': 'https://example.test/news/1',
                'datetime': 1766400000,
            }]
        if url.endswith('/calendar/economic'):
            return {'economicCalendar': [{
                'event': 'US CPI YoY',
                'country': 'US',
                'time': 1766403600,
                'impact': 'high',
                'actual': '2.5',
                'estimate': '2.4',
                'prev': '2.3',
                'unit': '%',
            }]}
        raise AssertionError(url)

    monkeypatch.setattr(providers, '_http_json', fake_http)

    items = providers.fetch_news('flash', limit=10)
    assert len(items) == 1
    news = items[0]
    assert news['title'] == 'Fed holds rates steady'
    assert news['source'] == 'Finnhub'
    assert news['source_id'] == 'finnhub'
    assert news['sources'] == ['Finnhub']
    assert news['source_ids'] == ['finnhub']
    assert 'Reuters' in news['summary']
    assert news['url'] == 'https://example.test/news/1'
    news_call = [entry for entry in calls
                 if entry[0].endswith('/news')][0]
    assert news_call[1]['token'] == 'fh-secret-123456'
    assert news_call[1]['category'] == 'general'

    events = providers.fetch_calendar(days=1)
    assert len(events) == 1
    event = events[0]
    assert event['event'] == 'US CPI YoY'
    assert event['region'] == '美国'
    assert event['importance'] == 3
    assert event['importance_level'] == 'high'
    assert event['actual'] == '2.5%'
    assert event['forecast'] == '2.4%'
    assert event['previous'] == '2.3%'
    assert event['source_id'] == 'finnhub'

    status = {item['name']: item for item in sources.status_items()}
    assert status['finnhub']['healthy'] is True
    assert status['finnhub']['api_key_set'] is True
    assert status['finnhub']['api_key_hint'] == '••••3456'
    assert status['finnhub']['successes'] >= 2


def test_finnhub_missing_key_degrades_with_clear_error(monkeypatch):
    _only_finnhub_enabled()
    sources.set_source_config('finnhub', clear_key=True)
    called = []

    def fake_http(*args, **kwargs):
        called.append((args, kwargs))
        return []

    monkeypatch.setattr(providers, '_http_json', fake_http)
    with pytest.raises(providers.ProviderError, match='API key'):
        providers.fetch_news('flash', limit=10)
    assert called == []
    status = {item['name']: item for item in sources.status_items()}
    finnhub = status['finnhub']
    assert finnhub['api_key_set'] is False
    assert finnhub['healthy'] is False
    assert 'API key' in finnhub['last_error']


def test_finnhub_merges_with_akshare_source(monkeypatch):
    for name in ('ths', 'futu'):
        sources.set_source_config(name, enabled=False)
    sources.set_source_config('finnhub', enabled=True, api_key='fh-secret')

    def fake_call(name, *args, **kwargs):
        if name == 'stock_info_global_sina':
            return FakeFrame([{
                '标题': '央行降准', '内容': '降准落地',
                '时间': '2026-12-21 09:30',
            }])
        raise providers.ProviderError(f'{name} down')

    def fake_http(url, params=None, headers=None, timeout=10.0):
        assert url.endswith('/news')
        return [{
            'headline': '【重磅】央行降准',
            'summary': '央行宣布降准',
            'source': 'Reuters',
            'datetime': 1766400000,
        }]

    monkeypatch.setattr(providers, '_call', fake_call)
    monkeypatch.setattr(providers, '_http_json', fake_http)
    items = providers.fetch_news('flash', limit=10)
    merged = next(item for item in items if '央行降准' in item['title'])
    assert set(merged['source_ids']) == {'sina', 'finnhub'}
    assert set(merged['sources']) == {'新浪财经', 'Finnhub'}
