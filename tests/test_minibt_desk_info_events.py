"""B4 事件来源扩展：公告 / 财报 / 公司行动、正文缓存、3-gram 去重 ✓"""
from __future__ import annotations

import datetime as _dt
import threading
import time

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
    providers._SEC_CIK_CACHE.clear()
    yield
    sources._HEALTH.clear()
    providers._SEC_CIK_CACHE.clear()


class FakeDesk(InfoCommands):
    def __init__(self):
        self.pushed = []
        self.logs = []

    def push(self, patch):
        self.pushed.append(patch)

    def push_log(self, text, level='info'):
        self.logs.append((level, text))


# ------------------------------------------------------------ 事件模型 / 去重
def test_3gram_flash_dedupe_and_announcement_days():
    first = sources.make_news_event(
        title='美联储宣布加息25个基点', summary='A',
        source='新浪', source_id='sina', published='2026-12-21 09:30')
    second = sources.make_news_event(
        title='美联储宣布加息25基点', summary='B',
        source='财联社', source_id='cls', published='2026-12-21 09:31')
    other = sources.make_news_event(
        title='沪指翻红', source='新浪', source_id='sina',
        published='2026-12-21 09:00')
    assert sources.news_similarity(first['title'], second['title']) >= 0.55
    # 短标题不参与 3-gram 相似合并（避免「降准 / 降息」误合并）✓
    short1 = sources.make_news_event(
        title='央行宣布降准', source='新浪', source_id='sina',
        published='2026-12-21 09:00')
    short2 = sources.make_news_event(
        title='央行宣布降息', source='财联社', source_id='cls',
        published='2026-12-21 09:01')
    assert len(sources.dedupe_events([short1, short2])) == 2
    merged = sources.dedupe_events([first, second, other])
    assert len(merged) == 2
    hit = next(row for row in merged if '美联储' in row['title'])
    assert set(hit['source_ids']) == {'sina', 'cls'}
    assert set(hit['sources']) == {'新浪', '财联社'}

    # 公告按 day 去重：不同日期不合并 ✓
    day1 = sources.make_event(
        kind='announcement', symbol='SSE.600519', title='三季报',
        source='东财', source_id='eastmoney_notice',
        published='2026-12-20 09:00')
    day2 = sources.make_event(
        kind='announcement', symbol='SSE.600519', title='三季报',
        source='巨潮', source_id='cninfo',
        published='2026-12-21 09:00')
    assert len(sources.dedupe_events([day1, day2])) == 2


# ------------------------------------------------------------ Providers
def test_providers_corporate_actions_and_earnings(monkeypatch):
    def fake_call(name, *args, **kwargs):
        if name == 'stock_fhps_detail_em':
            return FakeFrame([
                {'报告期': '2026-09-30', '现金分红-现金分红比例': '10派5元',
                 '除权除息日': '2026-11-20', '公告日期': '2026-11-10'},
                {'报告期': '2026-06-30', '送转股份-送转总比例': '10转5',
                 '除权除息日': '2026-09-20'},
            ])
        if name == 'news_report_time_baidu':
            return FakeFrame([
                {'股票代码': '600519', '股票简称': '贵州茅台',
                 '财报类型': '三季报', '预约披露时间': '2026-10-25',
                 '实际披露时间': '2026-10-24'},
                {'股票代码': '000001', '股票简称': '平安银行',
                 '财报类型': '三季报', '预约披露时间': '2026-10-25'},
            ])
        raise providers.ProviderError(f'{name} down')

    monkeypatch.setattr(providers, '_call', fake_call)
    actions = providers.fetch_corporate_actions('SSE.600519')
    assert len(actions['items']) == 2
    titles = [row['title'] for row in actions['items']]
    assert any('现金分红' in title for title in titles)
    assert any('送转' in title for title in titles)
    assert all(row['source'] for row in actions['items'])

    earnings = providers.fetch_earnings('SSE.600519')
    assert len(earnings['items']) == 1
    item = earnings['items'][0]
    assert item['date'] == '2026-10-24'
    assert item['status'] == 'actual'
    assert item['period'] == '三季报'
    assert '三季报' in item['title']
    assert '百度' in item['source']


def test_providers_cn_announcements_merge(monkeypatch):
    monkeypatch.setattr(
        providers, 'fetch_notices',
        lambda symbol, limit=40: {'items': [{
            'date': '2026-11-09', 'title': '三季报', 'type': '定期报告'}]})

    def fake_call(name, *args, **kwargs):
        if name == 'stock_zh_a_disclosure_report_cninfo':
            return FakeFrame([{
                '证券代码': '600519', '公告标题': '关于分红',
                '公告日期': '2026-11-10', '公告类型': '分配方案',
                '公告链接': 'https://cninfo.example/x'}])
        raise providers.ProviderError(f'{name} down')

    monkeypatch.setattr(providers, '_call', fake_call)
    data = providers.fetch_announcements('SSE.600519')
    assert len(data['items']) == 2
    sources_set = {row['source'] for row in data['items']}
    assert '东方财富 · 公告' in sources_set
    assert '巨潮资讯' in sources_set
    cninfo = next(row for row in data['items']
                  if row['source'] == '巨潮资讯')
    assert cninfo['url'] == 'https://cninfo.example/x'


def test_providers_sec_filings(monkeypatch):
    def fake_http(url, params=None, headers=None, timeout=10.0):
        if 'company_tickers.json' in url:
            return {'0': {'ticker': 'AAPL', 'cik_str': 320193}}
        if 'data.sec.gov/submissions/CIK0000320193.json' in url:
            return {'filings': {'recent': {
                'form': ['10-K', '8-K'],
                'filingDate': ['2026-11-01', '2026-11-05'],
                'accessionNumber': ['0000320193-26-000001',
                                    '0000320193-26-000002'],
                'primaryDocument': ['aapl-2026.htm', 'doc8k.htm'],
                'primaryDocDescription': ['Annual report',
                                          'Current report'],
            }}}
        raise AssertionError(url)

    monkeypatch.setattr(providers, '_http_json', fake_http)
    data = providers.fetch_sec_filings('US.AAPL', limit=5)
    assert len(data['items']) == 2
    first = data['items'][0]
    assert first['source'] == 'SEC EDGAR'
    assert first['date'].startswith('2026-11-01')
    assert first['url'].startswith(
        'https://www.sec.gov/Archives/edgar/data/320193/')
    assert '10-K' in first['title']


def test_providers_article_extract_and_source_registry(monkeypatch):
    monkeypatch.setattr(
        providers, '_http_text',
        lambda url, **kwargs: (
            '<html><head><title>文章标题</title><style>x{}</style>'
            '</head><body><script>bad()</script>'
            '<p>第一段正文</p><p>第二段正文</p></body></html>'))
    article = providers.fetch_article('https://example.com/a', limit=200)
    assert article['title'] == '文章标题'
    assert '第一段正文' in article['content']
    assert '第二段正文' in article['content']
    assert 'bad()' not in article['content']
    clipped = providers.extract_article_text('abcdef' * 100, limit=50)
    assert clipped['truncated'] is True
    assert len(clipped['content']) == 50

    monkeypatch.setattr(
        providers, 'fetch_announcements',
        lambda symbol, limit=40: {'items': [{
            'date': '2026-11-09', 'title': '三季报',
            'type': '定期报告', 'source': '东财'}]})
    monkeypatch.setattr(
        providers, 'fetch_earnings',
        lambda symbol, limit=20: {'items': [{
            'date': '2026-10-24', 'title': '三季报披露',
            'period': '三季报', 'status': 'actual', 'source': '百度'}]})
    monkeypatch.setattr(
        providers, 'fetch_corporate_actions',
        lambda symbol, limit=20: {'items': [{
            'date': '2026-11-20', 'title': '现金分红 10派5元',
            'type': '分红', 'source': '东财'}]})
    items, errors, active = sources.fetch_symbol_events(
        'SSE.600519', limit=10)
    assert errors == []
    assert set(item['kind'] for item in items) == {
        'announcement', 'earnings', 'corporate_action'}
    assert all(item['symbol'] == 'SSE.600519' for item in items)
    assert {'announcements', 'earnings',
            'corporate_actions'} <= set(active)


# ------------------------------------------------------------ 事件流 / 正文缓存
def test_symbol_event_stream_and_symbol_events(monkeypatch):
    monkeypatch.setattr(
        providers, 'fetch_announcements',
        lambda symbol, limit=40: {'items': [{
            'date': '2026-11-09', 'title': '三季报',
            'type': '定期报告', 'source': '东财',
            'url': 'https://eastmoney/x'}]})
    monkeypatch.setattr(
        providers, 'fetch_earnings',
        lambda symbol, limit=20: {'items': [{
            'date': '2026-10-24', 'title': '三季报披露',
            'period': '三季报', 'status': 'actual', 'source': '百度'}]})
    monkeypatch.setattr(
        providers, 'fetch_corporate_actions',
        lambda symbol, limit=20: {'items': [{
            'date': '2026-11-20', 'title': '现金分红 10派5元',
            'type': '分红', 'source': '东财'}]})
    done_payload = {}
    event = threading.Event()

    def on_done(payload):
        done_payload.update(payload)
        event.set()

    assert service.refresh_symbol_event_stream(
        'SSE.600519', limit=10, on_done=on_done) is True
    assert event.wait(5.0) is True
    assert done_payload['ok'] is True
    assert len(done_payload['items']) == 3

    data = service.symbol_event_stream('SSE.600519', limit=10)
    assert data['ok'] is True
    assert data['count'] == 3
    assert data['stale'] is False
    assert set(item['kind'] for item in data['items']) == {
        'announcement', 'earnings', 'corporate_action'}
    assert all(item['source'] for item in data['items'])

    monkeypatch.setattr(
        service, 'symbol_info',
        lambda symbol, desk=None: {'notices': {'items': []}})
    events = service.symbol_events('SSE.600519')
    assert events['ok'] is True
    assert events['count'] >= 3
    assert {'announcement', 'earnings', 'corporate_action'} <= {
        row['kind'] for row in events['items']}


def test_event_detail_content_cache_bounded(monkeypatch):
    calls = []

    def fake_fetch(url, *, limit=4000):
        calls.append((url, limit))
        return {'url': url, 'title': '文章标题',
                'content': '正文' * 5000, 'truncated': True,
                'length': 10000}

    monkeypatch.setattr(providers, 'fetch_article', fake_fetch)
    first = service.event_detail(
        'evt-1', 'https://example.com/a', title='标题', source='测试')
    assert first['ok'] is True
    assert first['cached'] is False
    assert len(first['content']) == cache.CONTENT_MAX_CHARS
    assert first['truncated'] is True
    assert calls == [('https://example.com/a', cache.CONTENT_MAX_CHARS)]

    second = service.event_detail('evt-1', 'https://example.com/a')
    assert second['ok'] is True
    assert second['cached'] is True
    assert len(calls) == 1

    third = service.event_detail('evt-1', 'https://example.com/a',
                                 refresh=True)
    assert third['cached'] is False
    assert len(calls) == 2

    for index in range(5):
        cache.save_content(f'k{index}', url=f'https://e/{index}',
                           content='x' * 10, max_rows=3)
    rows = [cache.load_content(f'k{index}') for index in range(5)]
    assert sum(1 for row in rows if row) == 3
    assert cache.load_content('k0') == {}
    assert cache.load_content('k4')
    assert cache.stats()['contents'] == 3

    missing = service.event_detail('missing-event')
    assert missing['ok'] is False


def test_prune_keeps_important_and_earnings_longer():
    old = (_dt.date.today() - _dt.timedelta(days=120)).isoformat()
    older = (_dt.date.today() - _dt.timedelta(days=400)).isoformat()
    cache.save_news([
        sources.make_news_event(
            title='普通旧快讯', kind='flash', published=old + ' 09:00'),
        sources.make_event(
            kind='earnings', symbol='SSE.600519', title='旧财报',
            published=old + ' 10:00'),
        sources.make_news_event(
            title='重要旧事件', kind='flash', importance=3,
            published=old + ' 11:00'),
        sources.make_event(
            kind='announcement', symbol='SSE.600519', title='更旧公告',
            published=older + ' 12:00'),
    ])
    result = cache.prune(days=90)
    titles = {row['title'] for row in cache.load_news(limit=20)}
    assert '普通旧快讯' not in titles
    assert '旧财报' in titles
    assert '重要旧事件' in titles
    assert '更旧公告' not in titles
    assert result['long_days'] == 365


# ------------------------------------------------------------ Desk 命令
def test_info_events_and_detail_commands(monkeypatch):
    from minibt.desk import info as info_mod

    monkeypatch.setattr(
        info_mod, 'symbol_event_stream',
        lambda symbol, limit=60: {
            'ok': True, 'symbol': symbol, 'count': 1,
            'items': [{'id': 'e1', 'title': '三季报', 'kind': 'announcement',
                       'source': '东财'}],
            'stale': False,
        })
    monkeypatch.setattr(
        info_mod, 'event_detail',
        lambda **kwargs: {
            'ok': True, 'id': kwargs.get('event_id'), 'url': kwargs.get('url'),
            'title': '三季报', 'content': '正文内容', 'cached': False,
        })
    desk = FakeDesk()
    desk._on_info_events({
        'symbol': 'SSE.600519', 'page': 'symbol-info:app'})
    patch = desk.pushed[-1]
    assert patch['type'] == 'info_events'
    assert patch['ok'] is True
    assert patch['symbol'] == 'SSE.600519'
    assert patch['items'][0]['id'] == 'e1'

    desk._on_info_event_detail({
        'id': 'e1', 'url': 'https://example.com/a', 'title': '三季报',
        'source': '东财', 'page': 'symbol-info:app'})
    deadline = time.monotonic() + 3.0
    detail = {}
    while time.monotonic() < deadline:
        hits = [item for item in desk.pushed
                if item.get('type') == 'info_event_detail']
        if hits:
            detail = hits[-1]
            break
        time.sleep(0.02)
    assert detail.get('type') == 'info_event_detail'
    assert detail.get('ok') is True
    assert detail.get('content') == '正文内容'
    assert detail.get('page') == 'symbol-info:app'


def test_frontend_event_stream_and_detail_card():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1]
    desk = root / 'jslib' / 'src' / 'desk'
    page = (desk / 'symbol-info.ts').read_text(encoding='utf-8')
    for token in (
            "'公告 / 财报 / 公司行动'", 'info_events', 'info_event_detail',
            '_renderEventStream', 'desk-event-stream', 'desk-event-row',
            'desk-event-detail', 'event-detail-body',
            '公告 / 财报 / 公司行动加载中'):
        assert token in page, token
    app = (desk / 'app.ts').read_text(encoding='utf-8')
    assert "case 'info_events':" in app
    assert "case 'info_event_detail':" in app
    css = (desk / 'desk.css').read_text(encoding='utf-8')
    assert '.desk-event-detail' in css
    assert '.desk-event-row' in css
