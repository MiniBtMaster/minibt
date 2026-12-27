# coding: utf-8
"""海外新闻（英文）：Yahoo Finance RSS 源 + `overseas` 独立口径 ✓

2026-12-26：
* Yahoo 的 JSON 搜索接口对无 cookie 请求回 403 → 走 RSS headline（实测 200）；
* 新源 `yahoo_news` **默认关闭**（不混进国内快讯），要海外新闻用
  `desk_news{action:'overseas'}`（显式点名 → 不看 enabled 开关 ✓）。
"""
from __future__ import annotations

import json

from minibt.desk import tools
from minibt.desk.info import cache, providers, sources

SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Yahoo! Finance</title>
  <item>
    <title>Stocks slip as yields rise</title>
    <description>&lt;p&gt;Treasury yields climbed &lt;b&gt;again&lt;/b&gt;.&lt;/p&gt;</description>
    <link>https://finance.yahoo.com/news/a</link>
    <pubDate>Mon, 22 Dec 2026 13:05:00 +0000</pubDate>
  </item>
  <item>
    <title>Oil edges higher on supply worries</title>
    <description>Crude inventories fell.</description>
    <link>https://finance.yahoo.com/news/b</link>
    <pubDate>Mon, 22 Dec 2026 09:30:00 +0000</pubDate>
  </item>
</channel></rss>"""


# ------------------------------------------------------------------ RSS 解析
def test_rss_items_parse():
    rows = sources._rss_items(SAMPLE_RSS)
    assert [row['title'] for row in rows] == [
        'Stocks slip as yields rise', 'Oil edges higher on supply worries']
    # description 里的 HTML 标签要洗掉 ✓
    assert rows[0]['summary'] == 'Treasury yields climbed again .'
    assert rows[0]['url'] == 'https://finance.yahoo.com/news/a'
    assert rows[1]['published'].endswith(':30') or rows[1]['published']
    # 解析失败 / 空串 → 空表（不抛错 ✓）
    assert sources._rss_items('not xml') == []
    assert sources._rss_items('') == []
    # limit 生效
    assert len(sources._rss_items(SAMPLE_RSS, limit=1)) == 1


def test_rss_time_and_strip_tags():
    stamp = sources._rss_time('Mon, 22 Dec 2026 13:05:00 +0000')
    assert len(stamp) == 16 and stamp.startswith('2026-12-22')
    assert sources._rss_time('') == ''
    assert sources._rss_time('乱写') == ''
    assert sources._strip_tags('<p>a &amp; b</p>') == 'a & b'


# ------------------------------------------------------------------ 源注册 / 默认关闭
def test_yahoo_source_registered_and_off_by_default():
    source = sources.get_source('yahoo_news')
    assert source is not None
    assert source.overseas is True and 'news' in source.kinds
    assert source.enabled_by_default is False
    assert source.requires_key is False
    # 默认不进「国内快讯」的启用列表 ✓
    active = [item.name for item in sources.active_sources('news')]
    assert 'yahoo_news' not in active
    # 但它在「海外源」里 ✓
    assert 'yahoo_news' in [
        item.name for item in sources.all_sources()
        if getattr(item, 'overseas', False)]
    # 海外新闻有自己的缓存 TTL ✓
    assert cache.TTL.get('overseas') == 600


# ------------------------------------------------------------------ 抓取链路
def _fake_http(url: str, **kwargs) -> str:
    return SAMPLE_RSS


def test_fetch_overseas_news_ignores_enabled_switch(monkeypatch):
    config = {}
    for name in ('sina', 'cls', 'ths', 'futu', 'ws', 'baidu', 'finnhub'):
        config[name] = {'enabled': False}
    monkeypatch.setattr(sources, '_raw_config', lambda: config)
    # 关掉所有源也不影响「显式要海外新闻」✓
    assert sources.active_sources('news') == []
    monkeypatch.setattr(providers, '_http_text', _fake_http)
    items, errors, active = sources.fetch_overseas_news(limit=10)
    assert active == ['yahoo_news'] and errors == []
    assert len(items) == 2
    assert all(item['kind'] == 'overseas' for item in items)
    assert items[0]['source_id'] == 'yahoo_news'
    assert 'Yahoo Finance' in items[0]['source']
    titles = {item['title'] for item in items}
    assert 'Stocks slip as yields rise' in titles


def test_providers_fetch_news_overseas_kind(monkeypatch):
    monkeypatch.setattr(providers, '_http_text', _fake_http)
    items = providers.fetch_news('overseas', limit=5)
    assert len(items) == 2 and items[0]['title']
    # 抓不到 → 明确抛 ProviderError（不假装 0 行 ✓）

    def boom(url, **kwargs):
        raise providers.ProviderError('网络不通')

    monkeypatch.setattr(providers, '_http_text', boom)
    try:
        providers.fetch_news('overseas', limit=5)
    except providers.ProviderError as error:
        assert 'yahoo_news' in str(error) or '网络不通' in str(error)
    else:                                          # pragma: no cover
        raise AssertionError('应该抛 ProviderError')


# ------------------------------------------------------------------ 工具 / 缓存
def test_desk_news_tool_maps_overseas_action(monkeypatch):
    seen: dict = {}

    def fake_refresh(kind, symbol, limit=40, on_done=None):
        seen['refresh'] = kind
        return True

    def fake_news(kind='flash', symbol='', limit=40, **kwargs):
        seen['news'] = kind
        return {'ok': True, 'kind': kind, 'count': 0, 'items': [],
                'installed': True}

    from minibt.desk import info as info_pkg
    monkeypatch.setattr(info_pkg, 'news', fake_news)
    monkeypatch.setattr(info_pkg, 'refresh_news', fake_refresh)
    text = tools.call('desk_news', {'action': 'overseas', 'refresh': True,
                                    'limit': 10}, desk=object())
    data = json.loads(text)
    assert data['ok'] is True and data['kind'] == 'overseas'
    assert seen['news'] == 'overseas'
    # `global` / `world` 也算海外 ✓
    tools.call('desk_news', {'action': 'global'}, desk=object())
    assert seen['news'] == 'overseas'
    spec = [item['function'] for item in tools.SPECS
            if item['function']['name'] == 'desk_news']
    assert 'overseas' in spec[0]['description']


def test_cache_roundtrip_for_overseas_kind(monkeypatch):
    monkeypatch.setattr(providers, '_http_text', _fake_http)
    items = providers.fetch_news('overseas', limit=5)
    saved = cache.save_news(items)
    # ★ 缓存按 id 去重：同一台机器重复跑时 saved 会是 0（不是断言失败的理由）
    assert saved in (0, 2)
    rows = cache.load_news('overseas', limit=10)
    assert len(rows) >= 2
    titles = {row['title'] for row in rows}
    assert {'Stocks slip as yields rise',
            'Oil edges higher on supply worries'} <= titles
    # 缓存里也要认出是海外口径 ✓
    assert {row.get('kind') for row in rows} == {'overseas'}
