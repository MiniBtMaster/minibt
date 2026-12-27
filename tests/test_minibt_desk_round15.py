"""第 15 轮：挂单缓存 / 分笔指纹 / WS 二进制合帧 / CSS 拆页 / VP 按需拆包。"""
from __future__ import annotations

import pathlib

from desk_source import legacy_app_source

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESK = ROOT / 'jslib' / 'src' / 'desk'
JS = ROOT / 'pylightcharts' / 'js'


def _bars(count: int, base: float = 100.0):
    return [{'time': 1_700_000_000 + index * 60,
             'open': base + index, 'high': base + 1 + index,
             'low': base - 1 + index, 'close': base + 0.5 + index,
             'volume': 10.0}
            for index in range(count)]


class _View:
    def __init__(self):
        self.calls = 0

    def pending_orders(self, symbol: str, key: str = ''):
        self.calls += 1
        return [{'symbol': symbol, 'price': 100.0, 'volume': 1,
                 'key': key}]


def test_pending_orders_short_cache_and_invalidation(monkeypatch):
    from minibt.desk.app import Desk

    desk = Desk(offline=True, log_to_stdout=False)
    try:
        desk.feeds = [object()]          # 走真实账户视图（非本地模拟）
        view = _View()
        monkeypatch.setattr(desk, 'account_view', lambda: view)
        first = desk.pending_orders('SHFE.rb2610')
        second = desk.pending_orders('SHFE.rb2610')
        assert first and second == first and second is not first
        assert view.calls == 1
        desk.invalidate_orders_cache('SHFE.rb2610')
        desk.pending_orders('SHFE.rb2610')
        assert view.calls == 2
        desk.invalidate_orders_cache()
        desk.pending_orders('SHFE.rb2610')
        assert view.calls == 3
        # 契约：按页 / 格的账户 key 取挂单（旧断言）
        source = (ROOT / 'minibt' / 'desk' / 'commands_trade.py').read_text(
            encoding='utf-8')
        body = source.split('def pending_orders(', 1)[1].split(
            'def sim_position(', 1)[0]
        assert 'view.pending_orders(symbol, key)' in body
    finally:
        desk.close()


class _TickTail:
    def __init__(self, frame):
        self.frame = frame

    def to_dict(self, orient='records'):
        self.frame.builds += 1
        return [dict(row) for row in self.frame.rows]


class _TickFrame:
    def __init__(self, rows):
        self.rows = rows
        self.iloc = [rows[-1]]
        self.builds = 0

    def __len__(self):
        return len(self.rows)

    def tail(self, _count):
        return _TickTail(self)

    def to_dict(self, orient='records'):
        return {'rows': self.rows}


class _TickApi:
    def __init__(self):
        rows = [
            {'datetime': (1_700_000_000 + i * 3) * 10 ** 9,
             'last_price': 10.0 + i * 0.1,
             'volume': value,
             'bid_price1': 9.9, 'ask_price1': 10.3}
            for i, value in enumerate([100, 105, 105, 112, 112, 120])
        ]
        self.frame = _TickFrame(rows)

    def get_tick_serial(self, symbol):
        return self.frame


class _TickFeed:
    kind = 'futures'

    def __init__(self):
        self.api = _TickApi()

    def available(self):
        return True


def test_book_ticks_fingerprint_reuses_unchanged_rows():
    from minibt.desk.app import Desk

    desk = Desk(offline=True, log_to_stdout=False)
    try:
        feed = _TickFeed()
        first = desk._book_ticks(feed, 'SHFE.demo01')
        assert [row['volume'] for row in first] == [8.0, 7.0, 5.0]
        assert feed.api.frame.builds == 1
        second = desk._book_ticks(feed, 'SHFE.demo01')
        assert second == first and second is not first
        assert feed.api.frame.builds == 1       # 指纹未变 → 不重建 ✓
        # 复制出来的行不会污染缓存
        second[0]['volume'] = 999
        assert desk._book_ticks(feed, 'SHFE.demo01')[0]['volume'] == 8.0
        # 新分笔（累计量变了）→ 重新构建 ✓
        frame = feed.api.frame
        frame.rows.append({
            'datetime': (1_700_000_000 + 6 * 3) * 10 ** 9,
            'last_price': 10.6, 'volume': 125,
            'bid_price1': 9.9, 'ask_price1': 10.3,
        })
        frame.iloc = [frame.rows[-1]]
        third = desk._book_ticks(feed, 'SHFE.demo01')
        assert feed.api.frame.builds >= 2
        assert third[0]['volume'] == 5.0
    finally:
        desk.close()


def test_binary_batch_roundtrip_and_ws_single_frame():
    from minibt.desk.binary import (
        BINARY_BATCH_MAGIC, decode_binary_batch, decode_binary_patch,
        encode_binary_batch, encode_binary_patch)
    from minibt.desk.ws import DeskSocketHub

    patch_a = {'type': 'kline', 'symbol': 'A', 'replace': True,
               'bars': _bars(200, 100.0)}
    patch_b = {'type': 'replay', 'symbol': 'B', 'cycles': [60],
               'bars': _bars(180, 200.0)}
    assert encode_binary_patch(patch_a).startswith(b'DSP1')
    frame = encode_binary_batch([patch_a, patch_b], source_ms=1234.5)
    assert frame is not None and frame.startswith(BINARY_BATCH_MAGIC)
    items = decode_binary_batch(frame)
    assert len(items) == 2
    assert items[0]['symbol'] == 'A' and len(items[0]['bars']) == 200
    assert items[1]['symbol'] == 'B' and len(items[1]['bars']) == 180
    assert items[1]['bars'][-1]['close'] == 200.5 + 179
    # 旧 decode_binary_patch 对合帧仍返回第一项（诊断兼容 ✓）
    assert decode_binary_patch(frame)['symbol'] == 'A'

    class _Client:
        id = 1
        alive = True
        scope = None

        def __init__(self):
            self.texts = []
            self.binaries = []

        def send_text(self, text):
            self.texts.append(text)

        def send_binary(self, data):
            self.binaries.append(data)

    hub = DeskSocketHub(object(), batch_interval=0.01)
    client = _Client()
    hub._clients[1] = client                              # noqa: SLF001
    hub.publish({'type': 'kline', 'symbol': 'A', 'cell': 0,
                 'replace': True, 'bars': _bars(200)})
    hub.publish({'type': 'replay', 'symbol': 'B', 'cycles': [60],
                 'bars': _bars(180, 200.0)})
    assert hub.flush() == 2
    assert not client.texts
    assert len(client.binaries) == 1
    assert client.binaries[0].startswith(binary_batch_magic := BINARY_BATCH_MAGIC)
    assert len(decode_binary_batch(client.binaries[0])) == 2
    assert binary_batch_magic == b'DSP2'


def test_chart_extras_split_into_settings_layout_and_extras():
    api = (DESK / 'chart-extras-api.ts').read_text(encoding='utf-8')
    assert 'ensureChartSettings' in api
    assert 'ensureChartLayout' in api
    assert 'ensureChartExtras' in api
    assert 'desk-chart-settings.js' in api
    assert 'desk-chart-layout.js' in api
    assert 'desk-chart-extras.js' in api
    extras = (DESK / 'chart-extras.ts').read_text(encoding='utf-8')
    assert 'chart-settings-dialog' not in extras
    assert 'layout-dialogs' not in extras
    assert 'openIndicatorSettings' in extras
    rollup = (ROOT / 'jslib' / 'rollup.config.mjs').read_text(encoding='utf-8')
    for name in ('chart-settings-bundle.ts', 'chart-layout-bundle.ts'):
        assert name in rollup, name
    for name in ('desk-chart-settings.js', 'desk-chart-layout.js',
                 'desk-chart-extras.js'):
        chunk = (JS / name).read_text(encoding='utf-8')
        assert len(chunk) > 1000, name
    assert 'DeskChartSettings' in (JS / 'desk-chart-settings.js').read_text(
        encoding='utf-8')
    assert 'DeskChartLayout' in (JS / 'desk-chart-layout.js').read_text(
        encoding='utf-8')
    assert 'DeskChartExtras' in (JS / 'desk-chart-extras.js').read_text(
        encoding='utf-8')
    backend = legacy_app_source()
    for name in ('desk-chart-settings.js', 'desk-chart-layout.js',
                 'desk-chart-extras.js'):
        assert name in backend, name


def test_pages_css_and_vp_bundle_are_split():
    lazy = (DESK / 'lazy-page.ts').read_text(encoding='utf-8')
    assert 'desk-pages.css' in lazy
    assert 'PAGE_CSS_BUNDLES' in lazy
    post = (ROOT / 'jslib' / 'scripts' / 'postbuild.mjs').read_text(
        encoding='utf-8')
    assert 'desk-pages.css' in post
    src_core = (DESK / 'desk.css').read_text(encoding='utf-8')
    src_pages = (DESK / 'desk-pages.css').read_text(encoding='utf-8')
    assert '.desk-chart-main' in src_core
    assert '.desk-pi-image-viewer' not in src_core
    assert '.desk-pi-image-viewer' in src_pages
    core = (JS / 'desk.css').read_text(encoding='utf-8')
    pages = (JS / 'desk-pages.css').read_text(encoding='utf-8')
    assert '.desk-chart-main' in core
    assert '.desk-pi-image-viewer' not in core
    assert '.desk-pi-image-viewer' in pages
    assert '.desk-strategy-head' in pages
    assert len(core) < 320_000 and len(pages) < 120_000
    assert 'desk-pages.css' in legacy_app_source()
    # VP 自绘层按需拆包
    common = (DESK / 'chart-common.ts').read_text(encoding='utf-8')
    assert "from './chart-vp-api'" in common
    assert 'chart-vp-bundle.ts' in (
        ROOT / 'jslib' / 'rollup.config.mjs').read_text(encoding='utf-8')
    vp = (JS / 'desk-chart-vp.js').read_text(encoding='utf-8')
    assert 'desk-vp-overlay' in vp
    assert 'DeskChartVp' in vp
    core_js = (JS / 'desk-chart-core.js').read_text(encoding='utf-8')
    assert 'DeskChartVp' in core_js
    assert 'desk-vp-overlay' not in core_js
    assert 'desk-chart-vp.js' in legacy_app_source()


def test_chart_widgets_split_and_buffered_lazy_proxies():
    api = (DESK / 'chart-widgets-api.ts').read_text(encoding='utf-8')
    for name in ('ensureChartDock', 'ensureChartBook', 'ensureChartCompare'):
        assert name in api
    assert 'desk-chart-dock.js' in api
    assert 'desk-chart-book.js' in api
    assert 'desk-chart-compare.js' in api
    assert 'lazyClass' in api or 'loadPageBundle' in api
    assert 'class AccountDock' not in api
    page = (DESK / 'chart-page.ts').read_text(encoding='utf-8')
    assert 'ensureLoaded?.();' in page
    assert 'this.dock = new AccountDock(' in page
    local = (DESK / 'local-chart-page.ts').read_text(encoding='utf-8')
    assert 'ensureLoaded?.();' in local
    rollup = (ROOT / 'jslib' / 'rollup.config.mjs').read_text(encoding='utf-8')
    for name in ('chart-dock-bundle.ts', 'chart-book-bundle.ts',
                 'chart-compare-bundle.ts'):
        assert name in rollup, name
    dock = (JS / 'desk-chart-dock.js').read_text(encoding='utf-8')
    book = (JS / 'desk-chart-book.js').read_text(encoding='utf-8')
    compare = (JS / 'desk-chart-compare.js').read_text(encoding='utf-8')
    assert 'DeskChartDock' in dock and 'desk-dock-cards' in dock
    assert 'DeskChartBook' in book and 'desk-book-levels' in book
    assert 'DeskChartCompare' in compare
    core = (JS / 'desk-chart-core.js').read_text(encoding='utf-8')
    for name in ('DeskChartDock', 'DeskChartBook', 'DeskChartCompare'):
        assert name in core, name
    assert 'desk-dock-cards' not in core
    assert 'desk-book-levels' not in core
    backend = legacy_app_source()
    for name in ('desk-chart-dock.js', 'desk-chart-book.js',
                 'desk-chart-compare.js'):
        assert name in backend, name
