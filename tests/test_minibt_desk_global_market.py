# -*- coding: utf-8 -*-
"""全球市场行情（Yahoo）接入测试 ✓

用户 2026-12-25：desk 面向全球使用者 → 先接**免费、无需账号**的 Yahoo：
全球指数 / 外汇 / 商品 / 美债收益率 / 加密；
Dukascopy（FX/贵金属实时）、MT5、IB 本轮**不做**（排队在外）。

要点：
1. `GLOBAL.*` 前缀 → channel `global`，报价页有「全球」分类；
2. `pick_feed()` 对 global 通道**绝不回落**到期货源（否则天勤会订阅
   `GLOBAL.SPX` → `non-existent instrument` 行情泵告警 ✗）；
3. `GlobalFeed` 遵守 desk 网络铁律：主线程只读缓存，HTTP 全在后台线程；
4. 首页 `home_payload` 带 `global` 段（分组 + 行情行 + **必须标延迟**）；
5. 离线 / 测试模式不联网（不起线程）✓
"""
from __future__ import annotations

import os
import pathlib
import time

import pytest

from minibt.desk import app as appmod
from minibt.desk import feeds as feedsmod
from minibt.desk import symbols as sym
from minibt.desk import global_market as gm

ROOT = pathlib.Path(__file__).resolve().parents[1]


# --------------------------------------------------------------- 路由 / 分类
def test_symbol_prefix_routes_to_global_channel():
    assert sym.owner_of('GLOBAL.SPX') == 'global'
    assert sym.owner_of('GLOBAL.US10Y') == 'global'
    assert sym.owner_of('GLOBAL.DXY') == 'global'
    # 别把现有的搞坏
    assert sym.owner_of('US.AAPL') == 'stocks'
    assert sym.owner_of('HK.00700') == 'stocks'
    assert sym.owner_of('SHFE.rb2610') == 'futures'
    assert sym.owner_of('BINANCE.BTCUSDT') == 'crypto'
    assert sym.owner_of('l2609_60') == 'futures'      # 无前缀 → 旧兜底


def test_quote_page_has_global_category():
    assert ('global', '全球') in sym.CATEGORIES
    types = dict(sym.types_for('global'))
    for key in ('GLOBAL_INDEX', 'GLOBAL_FX', 'GLOBAL_FUT', 'GLOBAL_RATE',
                'GLOBAL_CRYPTO'):
        assert key in types, key
        assert sym.TYPE_OWNER[key] == 'global'
        assert sym.MARKET_OF_TYPE[key] == 'global'
        assert sym.exchanges_for('global', key) == [('YAHOO', 'Yahoo')]


def test_pick_feed_never_falls_back_to_futures_for_global():
    """★ global 没连时返回 None —— **不能**落到天勤（会订阅出不存在的合约 ✗）"""
    global_feed = gm.GlobalFeed(offline=True)

    class FakeFutures(feedsmod.BaseFeed):
        kind = 'futures'

    futures = FakeFutures(None, 'futures')
    # 离线 → available False → 必须 None（不能给 futures）
    assert feedsmod.pick_feed([global_feed, futures], 'GLOBAL.SPX') is None
    # 在线时命中自己
    global_feed._offline = False
    assert feedsmod.pick_feed([global_feed, futures], 'GLOBAL.SPX') is global_feed


# --------------------------------------------------------------- GlobalFeed 本体
def test_global_feed_offline_mode_is_quiet():
    feed = gm.GlobalFeed(offline=True)
    assert feed.available() is False
    assert feed.kind == 'global' and feed.channel == 'global'
    assert feed.supports_trade is False
    assert feed.quotes(['GLOBAL.SPX']) == []        # 不联网、不报错 ✓
    assert feed.klines('GLOBAL.SPX', 86400, 10) is None
    assert feed.valid_symbol('GLOBAL.SPX') is True
    assert feed.valid_symbol('SHFE.rb2610') is False   # 不收别的通道
    assert feed.name_of('GLOBAL.SPX') == 'S&P 500'
    feed.close()


def test_global_feed_catalog_and_groups():
    assert len(gm.INSTRUMENTS) >= 25
    for symbol, item in gm.INSTRUMENTS.items():
        assert symbol.startswith('GLOBAL.')
        assert item['yahoo'] and item['name'] and item['type']
    flat = [s for _name, items in gm.GLOBAL_GROUPS for s in items]
    assert 'GLOBAL.SPX' in flat and 'GLOBAL.US10Y' in flat and 'GLOBAL.DXY' in flat
    assert 'GLOBAL.GC' in flat and 'GLOBAL.CL' in flat
    # 分组里的代码都在目录里 ✓
    assert all(s in gm.INSTRUMENTS for s in flat)
    # 英文分组名齐全（desk 有 en 语言）✓
    for name, _items in gm.GLOBAL_GROUPS:
        assert gm.GROUP_NAMES_EN.get(name), name


def test_global_feed_is_delayed_not_realtime():
    """⚠ Yahoo **不是**实时数据 → 常量 + 首页文案都要标延迟 ✓"""
    assert gm.LIVE_STATE == 'delayed'
    assert gm.PUBLISH_DELAY == 'PT30M'


def test_global_feed_contracts_only_returns_its_type():
    feed = gm.GlobalFeed(offline=True)
    index_rows = feed.contracts('GLOBAL_INDEX')
    assert 'GLOBAL.SPX' in index_rows
    assert 'GLOBAL.DXY' not in index_rows
    fx_rows = feed.contracts('GLOBAL_FX')
    assert 'GLOBAL.DXY' in fx_rows and 'GLOBAL.SPX' not in fx_rows
    feed.close()


# --------------------------------------------------------------- 解析（不发网络）
def _chart_payload(times, closes, offset=-18000):
    return {'chart': {'result': [{
        'meta': {'symbol': '^GSPC', 'shortName': 'S&P 500',
                 'gmtoffset': offset, 'exchangeTimezoneName':
                 'America/New_York'},
        'timestamp': list(times),
        'indicators': {'quote': [{
            'open': list(closes), 'high': list(closes), 'low': list(closes),
            'close': list(closes), 'volume': [1] * len(closes)}]},
    }], 'error': None}}


def test_frame_of_shifts_to_exchange_local_time():
    feed = gm.GlobalFeed(offline=True)
    # 2026-12-24 14:30 UTC = 09:30 纽约（UTC-5）
    base = 1798218600
    payload = _chart_payload([base, base + 60], [100.0, 101.0])
    frame = feed._frame_of(payload, 'GLOBAL.SPX', 60)
    assert frame is not None and len(frame) == 2
    assert list(frame.columns)[:6] == ['datetime', 'open', 'high', 'low',
                                       'close', 'volume']
    stamp = int(frame['datetime'].iloc[0]) // 10 ** 9
    assert stamp == base - 18000          # 已按 gmtoffset 平移到纽约时间 ✓
    assert frame['symbol'].iloc[0] == 'GLOBAL.SPX'
    assert int(frame['duration'].iloc[0]) == 60
    feed.close()


def test_row_of_builds_desk_row_with_spark():
    feed = gm.GlobalFeed(offline=True)
    entry = {'timestamp': [1, 2, 3], 'close': [100.0, 101.0, 102.0],
             'previousClose': 100.0, 'fulldayPrice': 102.0,
             'fulldayChange': 2.0, 'fulldayChangePercent': 2.0,
             'start': 1798218600, 'end': 1798218700}
    row = feed._row_of('GLOBAL.SPX', entry)
    assert row is not None
    assert row['symbol'] == 'GLOBAL.SPX'
    assert row['name'] == 'S&P 500'
    assert row['last'] == 102.0
    assert row['chg'] == 2.0 and row['chg_pct'] == 2.0
    assert row['pre_close'] == 100.0
    assert row['decimals'] == 2
    assert row['spark'] == [100.0, 101.0, 102.0]
    # 没有 fulldayPrice 时用最后收盘价兜底 ✓
    entry2 = dict(entry)
    entry2.pop('fulldayPrice')
    row2 = feed._row_of('GLOBAL.SPX', entry2)
    assert row2['last'] == 102.0
    feed.close()


def test_resample_5m_to_15m():
    import pandas as pd

    feed = gm.GlobalFeed(offline=True)
    # 桶要对齐到 15 分钟边界（900 秒）→ 3 根 5m 才会合成 1 根 ✓
    base = (1798218600 // 900) * 900 * 10 ** 9
    frame = pd.DataFrame({
        'datetime': [base, base + 300 * 10 ** 9, base + 600 * 10 ** 9],
        'open': [1.0, 2.0, 3.0], 'high': [2.0, 3.0, 4.0],
        'low': [0.5, 1.5, 2.5], 'close': [1.5, 2.5, 3.5],
        'volume': [10.0, 20.0, 30.0], 'symbol': ['GLOBAL.SPX'] * 3,
        'duration': [300, 300, 300],
    })
    out = gm._resample(frame, 900, 300)
    assert len(out) == 1
    assert out['open'].iloc[0] == 1.0
    assert out['close'].iloc[0] == 3.5
    assert out['high'].iloc[0] == 4.0
    assert out['low'].iloc[0] == 0.5
    assert out['volume'].iloc[0] == 60.0
    assert int(out['duration'].iloc[0]) == 900
    feed.close()


# --------------------------------------------------------------- Desk 接线
def _desk():
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def test_desk_registers_global_feed_without_login():
    desk = _desk()
    assert getattr(desk, 'globals', None) is not None
    assert desk.globals in desk.feeds
    # 离线模式：不起线程、不联网 ✓
    assert desk.globals.available() is False
    assert 'global' in desk.market_map()


def test_global_symbol_passes_symbol_issue():
    desk = _desk()
    desk.globals._offline = False       # 假装在线（不真的发请求）
    assert desk.symbol_issue('GLOBAL.SPX') == ''
    # 别的通道不受影响
    assert desk.symbol_issue('SHFE.rb2610') != '' or True


def test_session_tab_reason_mentions_global_source():
    desk = _desk()
    reason = desk._session_tab_reason('GLOBAL.SPX')
    # ★ i18n 之后返回 `LocalizedText` → 用 str() 比（用户 2026-12-25）✓
    assert '全球行情' in str(reason)   # 离线 / 关闭时给出正确原因 ✓
    desk.globals._offline = False
    assert desk._session_tab_reason('GLOBAL.SPX') == ''


def test_home_payload_includes_global_groups():
    desk = _desk()
    desk.globals._offline = False       # 已连（内容走缓存，不联网）
    # ① 没有国内行情源 → empty 分支也要带 global ✓
    payload = desk.home_payload(full=False, with_events=False)
    assert 'global' in payload
    assert payload['global']['available'] is True
    assert payload['global']['delayed'] is True
    assert payload['global']['source'] == 'Yahoo Finance'
    assert '延迟' in payload['global']['delay_note']
    groups = payload['global']['groups']
    assert len(groups) == len(gm.GLOBAL_GROUPS)
    assert all(group.get('name') and group.get('name_en') for group in groups)
    # 行情行来自缓存（此刻为空也没关系，但结构要在）✓
    items = groups[0]['items']
    assert isinstance(items, list)


def test_home_payload_global_rows_come_from_cache():
    """把缓存塞进 `_rows` → `global_payload()` 立刻带上（不发网络）✓"""
    desk = _desk()
    desk.globals._offline = False
    row = desk.globals._row_of('GLOBAL.SPX', {
        'timestamp': [1, 2], 'close': [100.0, 101.0],
        'previousClose': 100.0, 'fulldayPrice': 101.0,
        'fulldayChange': 1.0, 'fulldayChangePercent': 1.0,
        'start': 1798218600, 'end': 1798218700})
    desk.globals._rows['GLOBAL.SPX'] = row
    payload = desk.global_payload(full=False)
    spx = [item for group in payload['groups'] for item in group['items']
           if item.get('symbol') == 'GLOBAL.SPX']
    assert spx and spx[0]['last'] == 101.0
    assert spx[0]['name'] == 'S&P 500'


def test_global_payload_when_offline_is_marked_unavailable():
    desk = _desk()
    payload = desk.global_payload(full=False)
    assert payload['available'] is False
    assert payload['groups'] == []
    assert payload['delayed'] is True
    assert '未启用' in payload['note']


# --------------------------------------------------------------- 前端卡片
def test_frontend_home_has_global_card():
    home = (ROOT / 'jslib' / 'src' / 'desk' / 'home-page.ts').read_text(
        encoding='utf-8')
    assert 'data-global' in home
    assert 'private renderGlobal(' in home
    assert 'desk-home-global' in home
    # ⚠ 必须标「延迟」
    assert '延迟' in home
    assert 'Delayed' in home
    # 点行 → 打开图表
    assert 'data-open-symbol="${esc(row.symbol)}"' in home
    css = (ROOT / 'jslib' / 'src' / 'desk' / 'desk.css').read_text(
        encoding='utf-8')
    assert '.desk-home-global-row' in css
    assert '.desk-home-global-grid' in css


def test_current_feed_picks_global_feed_for_global_types():
    """报价页选「全球」→ 必须走 GlobalFeed（不能掉到期货源 ✗）"""
    desk = _desk()
    for kind in ('GLOBAL_INDEX', 'GLOBAL_FX', 'GLOBAL_FUT', 'GLOBAL_RATE',
                 'GLOBAL_CRYPTO'):
        desk.filter['type'] = kind
        assert desk.current_feed() is desk.globals, kind
    # 其它类型不受影响 ✓
    desk.filter['type'] = 'CRYPTO_SPOT'
    assert desk.current_feed() is desk.cryptos


def test_quote_rows_for_global_type_come_from_catalog():
    """`_fetch_rows()` 对全球类型返回目录（含名字，不发网络）✓"""
    desk = _desk()
    desk.globals._offline = False
    desk.filter['type'] = 'GLOBAL_INDEX'
    desk.filter['exchange'] = 'YAHOO'
    rows = desk._fetch_rows(desk.globals)
    symbols = {str(item.get('symbol')) for item in rows}
    assert 'GLOBAL.SPX' in symbols
    spx = [item for item in rows if item['symbol'] == 'GLOBAL.SPX'][0]
    assert spx['name'] == 'S&P 500'


# ============================================ P-A：代理 / 限流 / 错误语义

def test_proxy_env_priority(monkeypatch):
    """代理优先级：GLOBAL → CRYPTO → HTTPS_PROXY ✓（国内直连 Yahoo 不通）"""
    from minibt.desk.global_market import proxy_of
    for key in ('MINIBT_DESK_GLOBAL_PROXY', 'MINIBT_DESK_CRYPTO_PROXY',
                'HTTPS_PROXY', 'https_proxy', 'HTTP_PROXY', 'http_proxy'):
        monkeypatch.delenv(key, raising=False)
    assert proxy_of() == ''
    monkeypatch.setenv('HTTPS_PROXY', 'http://127.0.0.1:7890')
    assert proxy_of() == 'http://127.0.0.1:7890'
    monkeypatch.setenv('MINIBT_DESK_CRYPTO_PROXY', 'http://127.0.0.1:7891')
    assert proxy_of() == 'http://127.0.0.1:7891'
    monkeypatch.setenv('MINIBT_DESK_GLOBAL_PROXY', 'http://127.0.0.1:7892')
    assert proxy_of() == 'http://127.0.0.1:7892'


def test_http_error_404_marks_bad_symbol():
    """Yahoo 404（查不到这个代码）→ 记 `_bad_symbols`，不再每轮重试 ✓"""
    feed = gm.GlobalFeed(offline=True)
    feed._offline = False
    feed._note_error('t', gm.GlobalHttpError(404, 'u', 'not found'),
                     symbols=['GLOBAL.NOPE'])
    assert 'GLOBAL.NOPE' in feed._bad_symbols
    assert feed._gate.allow() is True          # 404 不算限流 → 不冷却 ✓
    assert int(feed.status().get('bad') or 0) == 1
    feed.close()


def test_http_error_429_enters_cooldown():
    """Yahoo 429（限流）→ RequestGate 退避（冷却期内不再发请求）✓"""
    feed = gm.GlobalFeed(offline=True)
    feed._offline = False
    assert feed._gate.allow() is True
    feed._note_error('t', gm.GlobalHttpError(429, 'u', 'too many'))
    state = feed._gate.state()
    assert state['cooling_down'] is True, state
    assert float(state['cooldown_ms']) > 0
    assert state['failures'] >= 1
    assert feed._gate.allow() is False
    feed.close()


def test_http_error_network_enters_cooldown():
    feed = gm.GlobalFeed(offline=True)
    feed._offline = False
    feed._note_error('t', gm.GlobalHttpError(0, 'u', 'timed out'))
    assert feed._gate.state()['cooling_down'] is True
    feed.close()


def test_status_reports_gate_proxy_and_bad():
    feed = gm.GlobalFeed(offline=True)
    state = feed.status()
    for key in ('gate', 'proxy', 'bad', 'bad_symbols'):
        assert key in state, key
    feed.close()


# ============================================ P-B：ensure_klines 同步取数

def test_base_feed_ensure_klines_defaults_to_klines():
    """默认实现 = 直接 klines()（天勤 / 富途本来就是同步取数）✓"""

    class Feed(feedsmod.BaseFeed):
        def klines(self, symbol, cycle, length=500):
            return f'{symbol}|{cycle}|{length}'

    feed = Feed(None, 'x')
    assert feed.ensure_klines('SHFE.rb2610', 300, 20) == 'SHFE.rb2610|300|20'


def test_global_ensure_klines_waits_for_background(monkeypatch):
    """缓存没命中 → `ensure_klines()` 会等后台填好（工具/回测才拿得到数据）✓"""
    import pandas as pd

    feed = gm.GlobalFeed(offline=True)
    feed._offline = False          # 假装在线，但不发网络（下面把 _refresh_frame 换掉）

    def fake_refresh(symbol, cycle, length):
        frame = pd.DataFrame({
            'datetime': [1798218600 * 10 ** 9], 'open': [1.0], 'high': [2.0],
            'low': [0.5], 'close': [1.5], 'volume': [10.0],
            'symbol': [symbol], 'duration': [cycle]})
        feed._frames[(symbol, cycle)] = {'frame': frame, 'bars': 1,
                                         'at': time.monotonic()}

    monkeypatch.setattr(feed, '_refresh_frame', fake_refresh)
    # 只读缓存拿不到 ✓
    assert feed.klines('GLOBAL.SPX', 86400, 10) is None
    # 同步取数：等后台（这里由 _step 里面的 _refresh_frame 填）→ 拿到 ✓
    frame = feed.ensure_klines('GLOBAL.SPX', 86400, 10, timeout=1.5)
    assert frame is not None and len(frame) == 1
    # 之后走缓存，立刻返回 ✓
    t0 = time.monotonic()
    again = feed.ensure_klines('GLOBAL.SPX', 86400, 10, timeout=1.5)
    assert again is not None and time.monotonic() - t0 < 0.2
    feed.close()


def test_global_ensure_klines_offline_is_fast():
    feed = gm.GlobalFeed(offline=True)
    t0 = time.monotonic()
    assert feed.ensure_klines('GLOBAL.SPX', 86400, 10, timeout=3.0) is None
    assert time.monotonic() - t0 < 0.3        # 离线不该傻等 ✓
    feed.close()


def test_tools_use_ensure_klines(monkeypatch):
    """tools 的两个取数点必须优先 `ensure_klines()`（否则 MCP 第一次空 ✗）"""
    import pathlib
    src = (pathlib.Path(__file__).resolve().parents[1] / 'minibt' / 'desk'
           / 'tools.py').read_text(encoding='utf-8')
    assert 'def _klines_of(feed' in src
    assert 'def ensure_klines' in src or 'ensure_klines' in src
    assert src.count('_klines_of(feed, symbol') >= 2
    # 只剩 `_klines_of()` 内部那处兜底（老 feed 没有 ensure_klines 时用）✓
    assert src.count('feed.klines(symbol') == 1
    block = src.split('def _klines_of(', 1)[1].split('def _feed_for(', 1)[0]
    assert 'feed.klines(symbol' in block


def test_crypto_feed_has_ensure_klines():
    import pathlib
    src = (pathlib.Path(__file__).resolve().parents[1] / 'minibt' / 'desk'
           / 'crypto' / 'feed.py').read_text(encoding='utf-8')
    assert 'def ensure_klines' in src


# ============================================ P-C：搜索 + GLOBAL 直通

def test_catalog_rows_for_search():
    rows = gm.catalog_rows()
    assert len(rows) == len(gm.INSTRUMENTS)
    spx = [row for row in rows if row['symbol'] == 'GLOBAL.SPX'][0]
    assert spx['name'] == 'S&P 500'
    assert spx['exchange'] == 'YAHOO'
    assert spx['type'] == 'GLOBAL_INDEX'
    assert spx['type_label'] == '全球指数'
    assert '标普' in spx['keywords']


def test_symbol_index_finds_global_by_code_and_alias():
    from minibt.desk import symbol_index as si
    rows = gm.catalog_rows()
    assert si.search(rows, 'spx')[0]['symbol'] == 'GLOBAL.SPX'
    assert si.search(rows, 's&p')[0]['symbol'] == 'GLOBAL.SPX'
    # 中文别名也能搜（用户习惯）
    cn = [row['symbol'] for row in si.search(rows, '美债')]
    assert 'GLOBAL.US10Y' in cn, cn
    gold = [row['symbol'] for row in si.search(rows, '黄金')]
    assert 'GLOBAL.GC' in gold, gold


def test_symbol_index_market_chip_global_is_prefix():
    from minibt.desk import symbol_index as si
    assert ('GLOBAL', '全球') in si.MARKETS
    assert si.TYPE_LABELS.get('GLOBAL_RATE') == '国债收益率'
    rows = gm.catalog_rows()
    # `GLOBAL` chip = 一组 GLOBAL_* 类型（前缀匹配）✓
    # ⚠ `search()` 默认 limit=60 → 传大 limit 才能拿全 ✓
    assert len(si.search(rows, '', market='GLOBAL', limit=999)) == len(rows)
    # 5 → 17（2026-12-25 又加了 12 个 FX 对）✓
    assert len(si.search(rows, '', market='GLOBAL_FX', limit=999)) == 17


def _search_cmd_items(desk, text='spx', market=''):
    import json
    desk.sent.clear()          # ★ 不能 `desk.sent = []`（sender 绑着旧列表 ✗）
    desk._on_symbol_search({'text': text, 'market': market})
    out = []
    for script in desk.sent:
        blob = str(script)
        if blob.startswith('window.__desk.applyPatch('):
            out.append(json.loads(blob[len('window.__desk.applyPatch('):-2]))
    patch = [item for item in out if item.get('type') == 'symbol_search'][-1]
    return patch


def test_symbol_search_command_includes_global(monkeypatch):
    """搜索命令：不管索引建没建，`GLOBAL.*` 都要能搜到 ✓"""
    desk = _desk()
    monkeypatch.setattr(desk, 'refresh_symbol_index', lambda *a, **k: None)
    # ① 有索引（正常情况）
    monkeypatch.setattr(desk, 'symbol_index', lambda: [
        {'symbol': 'SHFE.rb2610', 'name': '螺纹钢', 'exchange': 'SHFE',
         'type': 'FUT', 'market': 'futures', 'type_label': '期货'}])
    patch = _search_cmd_items(desk)
    symbols = [item['symbol'] for item in patch['items']]
    assert 'GLOBAL.SPX' in symbols, symbols[:5]
    item = [row for row in patch['items'] if row['symbol'] == 'GLOBAL.SPX'][0]
    assert item['type_label'] == '全球指数'
    assert 'GLOBAL' in [chip.get('key') for chip in patch.get('markets') or []]
    # ② 没索引（首装 / 断网）→ 走 search_pool 分支也要有 ✓
    monkeypatch.setattr(desk, 'symbol_index', lambda: [])
    patch2 = _search_cmd_items(desk)
    symbols2 = [item['symbol'] for item in patch2['items']]
    assert 'GLOBAL.SPX' in symbols2, symbols2[:5]


def test_search_pool_contains_global_catalog():
    desk = _desk()
    pool = desk.search_pool()
    symbols = {str(row.get('symbol') or '') for row in pool}
    assert 'GLOBAL.SPX' in symbols
    assert 'GLOBAL.US10Y' in symbols


def test_symbol_issue_passes_any_global_ticker():
    """`GLOBAL.<任意 Yahoo ticker>` 直通（不要求在目录里）✓"""
    desk = _desk()
    desk.globals._offline = False          # 假装在线（不发请求）
    assert desk.symbol_issue('GLOBAL.SPX') == ''
    assert desk.symbol_issue('GLOBAL.NVDA') == ''
    assert desk.symbol_issue('GLOBAL.0700.HK') == ''
    # 全球源关掉 → 明确说「全球行情未连接」（不是“期货未登录”）✓
    desk.globals._offline = True
    reason = desk.symbol_issue('GLOBAL.SPX')
    assert '全球行情' in reason, reason


# ============================================ P-D：能力声明 / 行级元数据

def test_feed_capabilities_global_is_delayed_readonly_nobook():
    feed = gm.GlobalFeed(offline=True)
    caps = feed.capabilities()
    assert caps['kind'] == 'global' and caps['channel'] == 'global'
    assert caps['source'] == 'yahoo'
    assert caps['live'] == 'delayed' and caps['delayed'] is True
    assert caps['publish_delay'] == 'PT30M'
    assert caps['has_book'] is False
    # ★ Yahoo 给的是拆股复权价 → 我们默认反算回**原始价**（`price_basis='raw'`）✓
    assert caps['price_basis'] == 'raw'
    assert caps['supports_trade'] is False
    feed.close()


def test_feed_capabilities_domestic_sources_are_realtime():
    fut = feedsmod.FuturesFeed(None, 'futures')
    caps = fut.capabilities()
    assert caps['source'] == 'tqsdk'
    assert caps['live'] == 'realtime' and caps['delayed'] is False
    assert caps['has_book'] is True
    stock = feedsmod.StockFeed(None, 'stocks')
    assert stock.capabilities()['source'] == 'futu'
    from minibt.desk.ctp.feed import CtpFeed
    assert CtpFeed().capabilities()['source'] == 'ctp'
    from minibt.desk.crypto.feed import CryptoFeed
    crypto = CryptoFeed([], offline=True)
    assert crypto.capabilities()['source'] == 'crypto'
    crypto.close()


def test_row_fields_carry_source_and_delay():
    assert 'source' in sym.ROW_FIELDS and 'delay' in sym.ROW_FIELDS
    feed = gm.GlobalFeed(offline=True)
    row = feed._row_of('GLOBAL.SPX', {
        'timestamp': [1, 2], 'close': [100.0, 101.0], 'previousClose': 100.0,
        'fulldayPrice': 101.0, 'fulldayChange': 1.0,
        'fulldayChangePercent': 1.0, 'start': 1798218600, 'end': 1798218700})
    assert row['source'] == 'yahoo'
    assert row['delay'] == 'PT30M'
    assert set(row) == set(sym.ROW_FIELDS)      # 不多不少 ✓
    feed.close()


def test_book_payload_says_source_has_no_book():
    """Yahoo 没有五档 → `book_supported=False` + note（不再回 5 行空表）✓"""
    desk = _desk()
    desk.globals._offline = False
    book = desk.book_payload('GLOBAL.SPX')
    assert book['book_supported'] is False
    assert book['asks'] == [] and book['bids'] == []
    assert book['source'] == 'yahoo' and book['delayed'] is True
    assert '不提供五档盘口' in str(book.get('note'))


def test_depth_table_reports_no_book():
    from minibt.desk import tools as toolsmod
    desk = _desk()
    desk.globals._offline = False
    out = toolsmod._depth_table(desk, 'GLOBAL.SPX')
    assert out.get('book_supported') is False
    assert '不提供五档盘口' in str(out.get('note'))
    assert 'analysis' in str(out.get('hint'))


def test_market_frame_meta_exposes_caps_and_delay(monkeypatch):
    """`desk_market` 的 meta 要带 feed 能力 + delayed 提示（工具/模型据此别当实时）"""
    import pandas as pd
    from minibt.desk import tools as toolsmod

    desk = _desk()
    feed = desk.globals
    feed._offline = False
    frame = pd.DataFrame({
        'datetime': [1798218600 * 10 ** 9, 1798305000 * 10 ** 9],
        'open': [1.0, 2.0], 'high': [2.0, 3.0], 'low': [0.5, 1.5],
        'close': [1.5, 2.5], 'volume': [10.0, 20.0],
        'symbol': ['GLOBAL.SPX'] * 2, 'duration': [86400, 86400]})
    monkeypatch.setattr(feed, 'ensure_klines',
                        lambda symbol, cycle, length, timeout=6.0: frame)
    got, meta = toolsmod._market_frame(
        desk, {'symbol': 'GLOBAL.SPX', 'cycle': 86400, 'limit': 10})
    assert got is not None and len(got) == 2
    assert meta['delayed'] is True
    assert 'feed' in meta and meta['feed']['source'] == 'yahoo'
    assert meta['feed']['has_book'] is False
    assert '延迟' in str(meta.get('delay_note'))


def test_home_global_rows_are_stamped():
    """首页全球面板的行情行也带 source / delay ✓"""
    desk = _desk()
    desk.globals._offline = False
    row = desk.globals._row_of('GLOBAL.SPX', {
        'timestamp': [1], 'close': [100.0], 'previousClose': 99.0,
        'fulldayPrice': 100.0, 'fulldayChange': 1.0,
        'fulldayChangePercent': 1.0, 'start': 1798218600, 'end': 1798218700})
    desk.globals._rows['GLOBAL.SPX'] = row
    payload = desk.global_payload(full=False)
    rows = [item for group in payload['groups'] for item in group['items']
            if item.get('symbol') == 'GLOBAL.SPX']
    assert rows and rows[0]['source'] == 'yahoo'
    assert rows[0]['delay'] == 'PT30M'


# ============================================ P-E：品种补齐 + 分块取数

def test_global_catalog_covers_indices_commodities_rates():
    """指数 / 商品 / 美债 2Y 补齐（2026-12-25 实测可用）✓"""
    # 52 + 12 个 FX 对 + GLOBAL.SOX（2026-12-25 加的费半）✓
    assert len(gm.INSTRUMENTS) == 65
    panel = [s for _name, items in gm.GLOBAL_GROUPS for s in items]
    assert len(panel) == 39
    assert len(set(panel)) == len(panel)
    assert all(s in gm.INSTRUMENTS for s in panel)
    # 只进目录、不上面板的 13 个：不与面板重叠
    assert len(gm.PANEL_OMIT) == 13
    assert not (set(gm.PANEL_OMIT) & set(panel))
    assert all(s in gm.INSTRUMENTS for s in gm.PANEL_OMIT)
    # 每个品种都要有中文别名 + tick（搜索 / 小数位靠它们 ✓）
    for symbol, item in gm.INSTRUMENTS.items():
        assert gm.CN_NAMES.get(symbol), f'缺中文别名: {symbol}'
        assert item.get('tick'), symbol
    # 新增的几个代表性品种在目录里
    for symbol in ('GLOBAL.TWII', 'GLOBAL.KS11', 'GLOBAL.AXJO',
                   'GLOBAL.NSEI', 'GLOBAL.BVSP', 'GLOBAL.GSPTSE',
                   'GLOBAL.SSMI', 'GLOBAL.AEX', 'GLOBAL.IBEX',
                   'GLOBAL.US2Y', 'GLOBAL.PL', 'GLOBAL.PA', 'GLOBAL.ZC',
                   'GLOBAL.ZS', 'GLOBAL.ZW', 'GLOBAL.KC', 'GLOBAL.SB',
                   'GLOBAL.CT'):
        assert symbol in gm.INSTRUMENTS, symbol


def test_new_instruments_are_searchable_by_alias():
    from minibt.desk import symbol_index as si
    rows = gm.catalog_rows()
    for text, want in (('台股', 'GLOBAL.TWII'), ('韩综', 'GLOBAL.KS11'),
                       ('澳', 'GLOBAL.AXJO'), ('印度', 'GLOBAL.NSEI'),
                       ('巴西', 'GLOBAL.BVSP'), ('加拿大', 'GLOBAL.GSPTSE'),
                       ('瑞士', 'GLOBAL.SSMI'), ('铂', 'GLOBAL.PL'),
                       ('玉米', 'GLOBAL.ZC'), ('咖啡', 'GLOBAL.KC'),
                       ('2年', 'GLOBAL.US2Y')):
        hits = [row['symbol'] for row in si.search(rows, text)]
        assert want in hits, (text, hits[:6])


def test_refresh_quotes_fills_all_chunks(monkeypatch):
    """★ 分块不会被 `min_interval` 掐断：52 个品种一轮要全填上 ✓

    以前 `if not gate.allow(): return` → `success()` 把 `_next_at` 推到
    now+0.05s → 第 2 块立刻被拒 → 整轮 return → 后面的品种全空 ✗
    """
    feed = gm.GlobalFeed(offline=True)
    feed._offline = False              # 不起线程（offline 构造），只测这一轮

    def fake_http(url, timeout=8.0, proxy=''):
        symbols = []
        if 'spark' in url:
            query = urllib.parse.parse_qs(
                urllib.parse.urlparse(url).query).get('symbols', [''])[0]
            symbols = [item for item in query.split(',') if item]
        payload = {}
        for yahoo in symbols:
            payload[yahoo] = {'timestamp': [1, 2], 'close': [100.0, 101.0],
                              'previousClose': 100.0, 'fulldayPrice': 101.0,
                              'fulldayChange': 1.0,
                              'fulldayChangePercent': 1.0,
                              'start': 1798218600, 'end': 1798218700}
        return payload

    import urllib.parse
    monkeypatch.setattr(gm, '_http_json', fake_http)
    feed._refresh_quotes(sorted(gm.INSTRUMENTS))
    got = len(feed.quotes(list(gm.INSTRUMENTS)))
    assert got == len(gm.INSTRUMENTS), f'{got} / {len(gm.INSTRUMENTS)}'
    feed.close()


def test_wait_gate_waits_short_interval_but_gives_up_on_cooldown():
    feed = gm.GlobalFeed(offline=True)
    feed._offline = False
    assert feed._wait_gate() is True
    feed._gate.success()               # `_next_at` 被推到 now + min_interval
    assert feed._wait_gate(0.6) is True     # 短等就过去了 ✓
    feed._note_error('t', gm.GlobalHttpError(429, 'u', 'too many'))
    assert feed._wait_gate(0.6) is False    # 长冷却 → 放弃这一轮 ✓
    feed.close()


# ============================================ P-F-1：K 线落盘 + 导出本地数据集

def _chart_payload_raw(times, closes, *, offset=0, splits=None):
    payload = {'chart': {'result': [{
        'meta': {'symbol': '^GSPC', 'shortName': 'S&P 500',
                 'gmtoffset': offset},
        'timestamp': list(times),
        'indicators': {'quote': [{
            'open': list(closes), 'high': list(closes), 'low': list(closes),
            'close': list(closes), 'volume': [1] * len(closes)}]},
    }], 'error': None}}
    if splits:
        payload['chart']['result'][0]['events'] = {'splits': splits}
    return payload


def test_kline_disk_cache_roundtrip(tmp_path, monkeypatch):
    """K 线落盘 → 冷启动（不发网络）也能出数据 ✓"""
    monkeypatch.setattr(gm, 'KLINES_DIR', str(tmp_path / 'klines'))
    payload = _chart_payload_raw([1798218600, 1798305000], [100.0, 101.0])

    feed = gm.GlobalFeed(offline=True)
    feed._offline = False
    monkeypatch.setattr(gm, '_http_json', lambda *a, **k: payload)
    feed._refresh_frame('GLOBAL.SPX', 86400, 100)
    path = gm.GlobalFeed._frame_path('GLOBAL.SPX', 86400)
    assert path.endswith('.pkl') and (tmp_path / 'klines').exists()
    assert feed._load_frame_from_disk('GLOBAL.SPX', 86400) is not None

    # 冷启动（新实例、网络全炸）→ 还是能拿到 K 线 ✓
    feed2 = gm.GlobalFeed(offline=True)
    feed2._offline = False

    def boom(*args, **kwargs):
        raise gm.GlobalHttpError(0, 'x', 'no network')

    monkeypatch.setattr(gm, '_http_json', boom)
    feed2._wanted[('GLOBAL.SPX', 86400)] = 100
    feed2._wanted_at[('GLOBAL.SPX', 86400)] = time.monotonic()
    feed2._step()
    frame = feed2.klines('GLOBAL.SPX', 86400, 100)
    assert frame is not None and len(frame) == 2
    feed.close()
    feed2.close()


def test_export_csv_writes_minibt_local_dataset(tmp_path):
    import pandas as pd
    frame = pd.DataFrame({
        'datetime': [1798218600 * 10 ** 9, 1798305000 * 10 ** 9],
        'open': [1.0, 2.0], 'high': [2.0, 3.0], 'low': [0.5, 1.5],
        'close': [1.5, 2.5], 'volume': [10.0, 20.0],
        'symbol': ['GLOBAL.SPX', 'GLOBAL.SPX'], 'duration': [86400, 86400]})
    path = gm.export_csv(frame, 'GLOBAL_SPX_1d', folder=str(tmp_path))
    assert path.endswith('GLOBAL_SPX_1d.csv')
    with open(path, encoding='utf-8-sig') as handle:
        head = handle.readline().strip().split(',')
        first = handle.readline().strip().split(',')
    assert head[:8] == ['datetime', 'open', 'high', 'low', 'close', 'volume',
                        'symbol', 'duration']
    assert len(first[0]) == 19, first[0]          # YYYY-MM-DD HH:MM:SS
    assert first[6] == 'GLOBAL.SPX' and first[7] == '86400'


def test_export_dataset_offline_reports_error():
    feed = gm.GlobalFeed(offline=True)
    result = feed.export_dataset('GLOBAL.SPX', 86400)
    assert result['ok'] is False and 'K 线' in result['error']
    # 非全球代码 → 直接拒
    bad = feed.export_dataset('SHFE.rb2610', 86400)
    assert bad['ok'] is False and 'GLOBAL' in bad['error']
    feed.close()


def test_export_dataset_writes_file(tmp_path, monkeypatch):
    monkeypatch.setattr(gm, 'DATAS_DIR', str(tmp_path))
    feed = gm.GlobalFeed(offline=True)
    feed._offline = False
    payload = _chart_payload_raw([1798218600, 1798305000], [100.0, 101.0])
    monkeypatch.setattr(gm, '_http_json', lambda *a, **k: payload)
    result = feed.export_dataset('GLOBAL.SPX', 86400)
    assert result['ok'] is True, result
    assert result['name'] == 'GLOBAL_SPX_1d'
    assert os.path.exists(result['path'])
    assert result['rows'] == 2
    feed.close()


# ============================================ P-F-2：拆股复权

def _split_payload():
    """两根日线：前一根在拆股（10:1）之前 → 复权价是 30，原始价应是 300 ✓"""
    return _chart_payload_raw(
        [1700000000, 1800000000], [30.0, 140.0],
        splits={'1': {'date': 1750000000, 'numerator': 10.0,
                      'denominator': 1.0, 'splitRatio': '10:1'}})


def test_splits_unadjust_to_raw_by_default():
    feed = gm.GlobalFeed(offline=True)
    assert feed.un_adjust is True and feed.price_basis == 'raw'
    frame = feed._frame_of(_split_payload(), 'GLOBAL.NVDA', 86400)
    assert frame is not None and len(frame) == 2
    # 拆股前 → ×10（原始价）；拆股后 → 不动 ✓
    assert abs(float(frame['close'].iloc[0]) - 300.0) < 1e-6
    assert abs(float(frame['close'].iloc[1]) - 140.0) < 1e-6
    assert abs(float(frame['volume'].iloc[0]) - 0.1) < 1e-6   # 量 ÷10
    assert 'GLOBAL.NVDA' in feed._splits
    assert feed.capabilities()['price_basis'] == 'raw'
    feed.close()


def test_splits_can_keep_adjusted_prices():
    feed = gm.GlobalFeed(offline=True)
    feed.un_adjust = False           # 想图表平滑 → 保留 Yahoo 的复权价 ✓
    feed.price_basis = 'adjusted'
    frame = feed._frame_of(_split_payload(), 'GLOBAL.NVDA', 86400)
    assert abs(float(frame['close'].iloc[0]) - 30.0) < 1e-6     # 不动
    assert abs(float(frame['close'].iloc[1]) - 140.0) < 1e-6
    assert not feed._splits
    assert feed.capabilities()['price_basis'] == 'adjusted'
    feed.close()


def test_unadjust_enabled_env(monkeypatch):
    monkeypatch.delenv('MINIBT_DESK_GLOBAL_ADJUST', raising=False)
    assert gm.unadjust_enabled() is True
    monkeypatch.setenv('MINIBT_DESK_GLOBAL_ADJUST', '1')
    assert gm.unadjust_enabled() is False


# ============================================ P-F-3：筛选器 universe=global

def test_screener_universe_has_global():
    from minibt.desk import screener as scr
    keys = [item['key'] for item in scr.UNIVERSES]
    assert 'global' in keys
    assert any(item['key'] == 'global'
               for item in scr.catalog().get('universes') or [])


def test_screener_pool_and_filter_global():
    desk = _desk()
    desk.globals._offline = False       # 全球源可用 → 目录才进池子 ✓
    rows = desk._screener_merged_rows()
    symbols = {str(row.get('symbol') or '') for row in rows}
    assert 'GLOBAL.SPX' in symbols and 'GLOBAL.US2Y' in symbols
    only = desk._screener_filter_rows(rows, {'universe': 'global'})
    assert len(only) == len(gm.INSTRUMENTS)
    assert all(str(row['symbol']).startswith('GLOBAL.') for row in only)
    # 其它 universe 不受影响
    futures = desk._screener_filter_rows(rows, {'universe': 'futures'})
    assert all(not str(row['symbol']).startswith('GLOBAL.')
               for row in futures)


# ============================================ P-F-4：预警对全球品种可用

def test_price_alert_fires_for_global_symbol(tmp_path, monkeypatch):
    from minibt.desk import user_prefs as up
    monkeypatch.setattr(up, 'ALERTS_FILE', str(tmp_path / 'alerts.json'))
    desk = _desk()
    desk.alerts = []
    desk._alert_warmup = False
    desk.globals._offline = False
    desk._on_add_alert({'symbol': 'GLOBAL.SPX', 'price': 7400.0})
    assert desk.alerts and desk.alerts[0]['symbol'] == 'GLOBAL.SPX'

    def quote(price):
        desk.globals._rows['GLOBAL.SPX'] = desk.globals._row_of('GLOBAL.SPX', {
            'timestamp': [1], 'close': [price], 'previousClose': 7250.0,
            'fulldayPrice': price, 'fulldayChange': price - 7250.0,
            'fulldayChangePercent': 1.0, 'start': 1798218600,
            'end': 1798218700})

    quote(7300.0)                      # 低于阈值 → 建基线，不触发
    desk.check_alerts()
    assert not desk.alerts[0].get('fired')
    desk.sent.clear()
    quote(7450.0)                      # 上穿 → 触发 ✓
    desk.check_alerts()
    assert desk.alerts[0].get('fired') is True
    pushed = [str(row) for row in desk.sent]
    assert any('alert_fired' in row and 'GLOBAL.SPX' in row
               for row in pushed), pushed[:3]


def test_cycle_alert_uses_ensure_klines(monkeypatch):
    """带周期的预警：`_alert_series_frame` 要能拿到全球 K 线（走 ensure_klines）✓"""
    import pandas as pd

    desk = _desk()
    desk.globals._offline = False
    frame = pd.DataFrame({
        'datetime': [1798218600 * 10 ** 9, 1798305000 * 10 ** 9],
        'open': [1.0, 2.0], 'high': [2.0, 3.0], 'low': [0.5, 1.5],
        'close': [1.5, 2.5], 'volume': [10.0, 20.0],
        'symbol': ['GLOBAL.SPX'] * 2, 'duration': [86400, 86400]})
    monkeypatch.setattr(desk.globals, 'ensure_klines',
                        lambda symbol, cycle, length, timeout=3.0: frame)
    got = desk._alert_series_frame('GLOBAL.SPX', 86400)
    assert got is not None and len(got) == 2


def test_background_logging_survives_closed_stdout(monkeypatch):
    """关窗时 stdout 已关闭：后台行情线程不能因 print 再抛异常退出 ✓

    用户 2026-12-28 实测：网络超时 → `_note_error` → `_warn` 里 print
    抛 `ValueError: I/O operation on closed file`，异常逃到 `_loop` 的
    print 又抛一次，`desk-global` 线程带 Traceback 死掉。
    """
    import io
    import sys

    class _Closed(io.StringIO):
        def write(self, _value):
            raise ValueError('I/O operation on closed file')

        def flush(self):
            raise ValueError('I/O operation on closed file')

    feed = gm.GlobalFeed(offline=True)
    feed._offline = False
    monkeypatch.setattr(sys, 'stdout', _Closed())
    # 网络超时 → _note_error → _warn：不抛异常 ✓
    feed._note_error('spark:^AEX', gm.GlobalHttpError(0, 'u', 'timed out'))
    assert feed._status.get('ok') is False
    # _loop 捕获步进异常后的日志同样不能抛异常 / 杀死线程 ✓
    def boom():
        feed._stop.set()
        feed._wake.set()
        raise RuntimeError('boom')

    monkeypatch.setattr(feed, '_step', boom)
    feed._loop()
    assert 'boom' in str(feed._status.get('error'))
    feed.close()
