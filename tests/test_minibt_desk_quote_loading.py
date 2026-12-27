"""报价页加载状态（修「永远显示 正在加载合约…」）+ 分类加载。

* `flush()` 只推界面骨架（boot/types/exchanges/rows_loading），**不阻塞**取数
* 真正的取数在 `tick()` 里做；失败 / 空数据都有明确状态
* 类型/交易所永远是具体的（FUT + 第一个交易所）
* `reload_contracts` 绕过缓存
"""
import json

import pytest

from minibt.desk import protocol


class _Feed:
    kind = 'futures'

    def __init__(self, rows=None, boom=False):
        self.rows = ['SHFE.rb2610'] if rows is None else list(rows)
        self.boom = boom
        self.calls = 0

    def available(self):
        return True

    def contracts(self, ins_class, exchange):
        self.calls += 1
        if self.boom:
            raise RuntimeError('网络炸了')
        return list(self.rows)

    def fill_names(self, symbols):
        return None

    def name_of(self, symbol):
        return '螺纹'

    def quotes(self, keys):
        return []

    def spec(self, symbol):
        return None

    def klines(self, *args, **kwargs):
        return None


class _Cache:
    """可控缓存：默认永远未命中 ✓"""

    def __init__(self, hit=None):
        self.hit = hit
        self.gets = 0
        self.puts = 0

    def get(self, key):
        self.gets += 1
        return self.hit

    def put(self, key, rows):
        self.puts += 1


def _desk(feed=None, cache=None):
    from minibt.desk.app import Desk

    desk = Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk.futures = feed or _Feed()
    desk.feeds = [desk.futures]
    desk.offline = False
    desk._cache = cache or _Cache()
    desk._cache_ready = True
    return desk


def _wait_rows(desk, timeout: float = 5.0) -> None:
    """P83：合约清单在后台线程拉 → 等它回来并在主线程应用一次 ✓"""
    import time

    deadline = time.time() + timeout
    while time.time() < deadline:
        desk._drain_rows_result()
        if not desk._rows_loading and desk._rows_result is None:
            if any('"type":"rows"' in script for script in desk.sent):
                return
        time.sleep(0.02)


def _patches(sent):
    return [json.loads(script[len('window.__desk.applyPatch('):-2])
            for script in sent]


def test_flush_does_not_block_on_network():
    desk = _desk()
    desk.handle(protocol.encode_command({'cmd': 'ready'}))
    # ★ 启动时会先推一行「版本指纹」log（build fingerprint ✓）
    kinds = [patch['type'] for patch in _patches(desk.sent)
             if patch['type'] != 'log']
    assert kinds[0] == 'boot'                      # boot 后可能有 settings ✓
    for name in ('types', 'exchanges'):
        assert kinds.index(name) < kinds.index('rows_loading')
    assert 'rows_loading' in kinds
    assert desk.futures.calls == 0                 # 没在回调里取数 ✓
    assert desk._reload_pending is True
    status = [patch for patch in _patches(desk.sent)
              if patch['type'] == 'status'][-1]
    assert '加载中' in status['text']


def test_filter_is_concrete_futures_exchange():
    desk = _desk()
    desk.handle(protocol.encode_command({'cmd': 'ready'}))
    assert desk.filter['type'] == 'FUT'
    assert desk.filter['exchange'] == 'CFFEX'      # 具体交易所，不是空 ✓


def test_tick_loads_rows_with_loading_then_status():
    desk = _desk()
    desk.handle(protocol.encode_command({'cmd': 'ready'}))
    desk.sent.clear()
    desk._tick_at = 0.0
    desk.tick()
    _wait_rows(desk)
    kinds = [patch['type'] for patch in _patches(desk.sent)]
    assert kinds[0] == 'rows_loading'              # 先「加载中」
    assert 'rows' in kinds and 'ticker' in kinds
    assert desk.futures.calls == 1
    status = [patch for patch in _patches(desk.sent)
              if patch['type'] == 'status'][-1]
    assert '1 行' in status['text'] and 'FUT' in status['text']


def test_empty_result_reports_zero_rows_not_loading():
    desk = _desk(_Feed(rows=[]))
    desk.handle(protocol.encode_command({'cmd': 'ready'}))
    desk._tick_at = 0.0
    desk.tick()
    _wait_rows(desk)
    status = [patch for patch in _patches(desk.sent)
              if patch['type'] == 'status'][-1]
    assert '0 行' in status['text']
    assert '加载中' not in status['text']
    rows = [patch for patch in _patches(desk.sent)
            if patch['type'] == 'rows'][-1]
    assert rows['rows'] == []


def test_failure_reports_error_and_empty_rows():
    desk = _desk(_Feed(boom=True))
    desk.handle(protocol.encode_command({'cmd': 'ready'}))
    desk._tick_at = 0.0
    desk.tick()
    _wait_rows(desk)
    patches = _patches(desk.sent)
    kinds = [patch['type'] for patch in patches]
    assert 'toast' in kinds                      # 明确报错 ✓
    status = [patch for patch in patches if patch['type'] == 'status'][-1]
    assert '加载失败' in status['text']
    rows = [patch for patch in patches if patch['type'] == 'rows'][-1]
    assert rows['rows'] == []


def test_switch_type_rebuilds_exchanges_and_loads():
    desk = _desk()
    desk.handle(protocol.encode_command({'cmd': 'ready'}))
    desk.sent.clear()
    desk.handle(protocol.encode_command(
        {'cmd': 'filter', 'payload': {'type': 'STOCK'}}))
    patches = _patches(desk.sent)
    exchanges = [patch for patch in patches if patch['type'] == 'exchanges'][0]
    labels = [item['label'] for item in exchanges['items']]
    assert '港股' in labels and '美股' in labels
    assert desk.filter['exchange'] == 'SSE'      # 股票第一个交易所 ✓


def test_reload_contracts_bypasses_cache():
    cache = _Cache(hit=[{'symbol': 'CACHED.1', 'name': '缓存'}])
    desk = _desk(cache=cache)
    desk.filter = {'type': 'FUT', 'exchange': 'SHFE', 'text': ''}
    desk._booted = True
    desk.reload_rows()                           # 命中缓存 ✓
    _wait_rows(desk)
    assert 'CACHED.1' in desk._last_rows
    assert cache.gets == 1

    desk.sent.clear()
    desk.handle(protocol.encode_command({'cmd': 'reload_contracts'}))
    _wait_rows(desk)
    assert 'SHFE.rb2610' in desk._last_rows      # 绕过缓存，拿到真实数据 ✓
    # 刷新时不会再拿缓存**内容**（`_fetch_rows` 里判空看一次，不算命中 ✓）
    assert cache.puts >= 1


def test_loading_patch_helper():
    assert protocol.patch_rows_loading('正在加载 X…')['type'] == 'rows_loading'


def test_stock_disconnected_uses_local_cache_before_demo_rows():
    """没连富途时：股票页先显示 `stock:SSE` 缓存，而不是 SHFE.demoXX ✓

    用户 2026-11-25：股票未连接时，点「刷新」出现演示数据；但本地其实
    有 `stock:SSE` 合约缓存。根因是 `_rows_for_filter()` 在 feed 不可用时
    直接 `offline_rows(60)`，没有先读缓存；`_cache_key()` 还会因
    `self.stocks is None` 误退成 `FUT:SSE`。
    """
    from minibt.desk.app import Desk

    desk = Desk(offline=True)
    desk.offline = False
    desk.stocks = None
    desk.filter = {'type': 'STOCK', 'exchange': 'SSE'}

    cached = [{'symbol': 'SSE.600000', 'name': '浦发银行'}]

    class Cache:
        def get(self, key):
            return None

        def get_any(self, key):
            assert key == 'stock:SSE'
            return cached

    desk._cache = Cache()
    desk._cache_ready = True
    assert desk._cache_key() == 'stock:SSE'
    rows = desk._rows_for_filter()
    assert [item['symbol'] for item in rows] == ['SSE.600000']


def test_stock_disconnected_without_cache_falls_back_to_demo_rows():
    from minibt.desk.app import Desk

    desk = Desk(offline=True)
    desk.offline = False
    desk.stocks = None
    desk.filter = {'type': 'STOCK', 'exchange': 'SSE'}

    class Cache:
        def get(self, key):
            return None

        def get_any(self, key):
            return None

    desk._cache = Cache()
    desk._cache_ready = True
    rows = desk._rows_for_filter()
    assert rows and str(rows[0]['symbol']).startswith('SHFE.demo')


def test_futures_disconnected_uses_local_cache_before_demo_rows():
    """期货未连接：也先显示 `FUT:SHFE` 缓存，缓存没有才 demo ✓"""
    from minibt.desk.app import Desk

    desk = Desk(offline=True)
    desk.offline = False
    desk.futures = None
    desk.filter = {'type': 'FUT', 'exchange': 'SHFE'}

    cached = [{'symbol': 'SHFE.rb2610', 'name': '螺纹钢2610'}]

    class Cache:
        def get(self, key):
            return None

        def get_any(self, key):
            assert key == 'FUT:SHFE'
            return cached

    desk._cache = Cache()
    desk._cache_ready = True
    assert desk._cache_key() == 'FUT:SHFE'
    rows = desk._rows_for_filter()
    assert [item['symbol'] for item in rows] == ['SHFE.rb2610']


def test_futures_disconnected_without_cache_falls_back_to_demo_rows():
    from minibt.desk.app import Desk

    desk = Desk(offline=True)
    desk.offline = False
    desk.futures = None
    desk.filter = {'type': 'FUT', 'exchange': 'SHFE'}

    class Cache:
        def get(self, key):
            return None

        def get_any(self, key):
            return None

    desk._cache = Cache()
    desk._cache_ready = True
    rows = desk._rows_for_filter()
    assert rows and str(rows[0]['symbol']).startswith('SHFE.demo')


def test_global_market_has_no_exchange_chips(monkeypatch):
    """全球市场只分类型、不分交易所 → 交易所 chips 永远为空，行被隐藏 ✓"""
    desk = _desk()
    desk.handle(protocol.encode_command({'cmd': 'ready'}))
    monkeypatch.setattr(desk, 'reload_rows', lambda: None)
    monkeypatch.setattr(desk, 'current_feed', lambda: desk.globals)
    kind = desk.filter.get('type')
    if kind in ('FUT', 'CONT', 'INDEX', 'OPTION', 'CONT_MAIN', 'STOCK'):
        desk.filter['exchange'] = 'CFFEX'
    desk.sent.clear()
    desk.handle(protocol.encode_command({
        'cmd': 'filter',
        'payload': {'market': 'global', 'type': kind or 'FUT',
                    'exchange': 'CFFEX', 'text': ''},
    }))
    patches = _patches(desk.sent)
    types = [item for item in patches if item['type'] == 'types'][-1]
    assert [item['key'] for item in types['items']][:2] == [
        'GLOBAL_INDEX', 'GLOBAL_FX']
    exchanges = [item for item in patches if item['type'] == 'exchanges'][-1]
    assert exchanges['items'] == []
    assert exchanges['current'] == ''
    assert desk.filter['market'] == 'global'
    assert desk.filter['type'] == 'GLOBAL_INDEX'
    assert desk.filter['exchange'] == ''

    # 切到全球下任意类型（含实时外汇 / MT5 / IB）都不发交易所 ✓
    for next_type in ('GLOBAL_FX', 'GLOBAL_FUT', 'GLOBAL_RATE',
                      'GLOBAL_CRYPTO', 'FX_SPOT', 'MT5_CFD', 'IB_MKT'):
        desk.sent.clear()
        desk.handle(protocol.encode_command({
            'cmd': 'filter',
            'payload': {'market': 'global', 'type': next_type,
                        'exchange': '', 'text': ''},
        }))
        exchanges = [
            item for item in _patches(desk.sent)
            if item['type'] == 'exchanges'][-1]
        assert exchanges['items'] == [], next_type
        assert desk.filter['exchange'] == '', next_type

    # 切回期货 → 交易所清单恢复（含用户列出的 INE / GFEX）✓
    desk.sent.clear()
    desk.handle(protocol.encode_command({
        'cmd': 'filter',
        'payload': {'market': 'futures', 'type': 'GLOBAL_FX',
                    'exchange': '', 'text': ''},
    }))
    exchanges = [
        item for item in _patches(desk.sent)
        if item['type'] == 'exchanges'][-1]
    keys = [item['key'] for item in exchanges['items']]
    labels = [item['label'] for item in exchanges['items']]
    assert 'CFFEX' in keys and 'INE' in keys and 'GFEX' in keys
    assert '能源交易所(原油)' in labels and '广州期货交易所' in labels
    assert desk.filter['type'] == 'FUT'
    assert desk.filter['exchange'] == 'CFFEX'


def test_global_chips_reply_and_label_sets():
    desk = _desk()
    for kind in ('GLOBAL_INDEX', 'GLOBAL_FX', 'GLOBAL_FUT', 'GLOBAL_RATE',
                 'GLOBAL_CRYPTO', 'FX_SPOT', 'MT5_CFD', 'IB_MKT'):
        assert desk._exchanges_for(kind) == [], kind

    # 用户列出的 All-* / Futures-* 交易所标签（未翻译前中文源）✓
    from minibt.desk import symbols as sym
    expect = {
        'FUT': {'能源交易所(原油)', '广州期货交易所'},
        'CONT': {'能源交易所(原油)', '广州期货交易所'},
        'INDEX': {'能源交易所(原油)'},
        'OPTION': {'能源交易所(原油)', '广州期货交易所',
                   '港股期权', '美股期权'},
        'CONT_MAIN': {'能源交易所(原油)', '广州期货交易所'},
    }
    for kind, wanted in expect.items():
        labels = {label for _key, label in sym.DEFAULT_EXCHANGES[kind]}
        assert wanted <= labels, (kind, labels)
    # 期货类别（Futures-*）用同一套表 ✓
    for kind in expect:
        assert set(label for _key, label in sym.exchanges_for('futures', kind)) \
            == set(label for _key, label in sym.DEFAULT_EXCHANGES[kind])

    # quote_chips 重发时不会把旧交易所带给全球市场 ✓
    desk._booted = True
    desk.filter.update({'market': 'global', 'type': 'GLOBAL_INDEX',
                        'exchange': 'CFFEX'})
    desk.sent.clear()
    desk._on_quote_chips({})
    exchanges = [
        item for item in _patches(desk.sent)
        if item['type'] == 'exchanges'][-1]
    assert exchanges['items'] == []
    assert exchanges['current'] == ''
    assert desk.filter['exchange'] == ''
