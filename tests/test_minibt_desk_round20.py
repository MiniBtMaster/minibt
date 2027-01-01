"""P0（续 20）：WS 帧/字节统计 / 扩展 chunk 共享去重 / 悬停预取 / 补丁类型计时。"""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESK = ROOT / 'jslib' / 'src' / 'desk'
JS = ROOT / 'pylightcharts' / 'js'


def _bars(count: int, base: float = 100.0):
    return [{'time': 1_700_000_000 + index * 60,
             'open': base + index, 'high': base + 1 + index,
             'low': base - 1 + index, 'close': base + 0.5 + index,
             'volume': 10.0}
            for index in range(count)]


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


class _StubDesk:
    pass


def test_ws_flush_tracks_frames_bytes_and_patch_types():
    from minibt.desk.ws import DeskSocketHub

    desk = _StubDesk()
    hub = DeskSocketHub(desk, batch_interval=0.01)
    client = _Client()
    hub._clients[1] = client                              # noqa: SLF001
    hub.publish({'type': 'kline', 'symbol': 'A', 'cell': 0,
                 'replace': True, 'bars': _bars(200)})
    hub.publish({'type': 'toast', 'text': 'hello'})
    assert hub.flush() == 2
    stats = hub.stats()
    assert stats['flushes'] == 1
    assert stats['incoming'] == 2 and stats['merged'] == 2
    assert stats['coalesced'] == 0
    assert stats['binary_frames'] == 1 and stats['binary_bytes'] > 0
    assert stats['binary_patches'] == 1
    assert stats['text_frames'] == 1 and stats['text_bytes'] > 0
    assert stats['by_type'] == {'kline': 1, 'toast': 1}
    assert desk._ws_stats['binary_frames'] == 1          # noqa: SLF001
    assert client.binaries and client.texts

    # 相同快照补丁重复下发 → deduper 跳过，不再多发一帧
    before_text = stats['text_frames']
    hub.publish({'type': 'book', 'symbol': 'A', 'bids': [1]})
    assert hub.flush() == 1
    hub.publish({'type': 'book', 'symbol': 'A', 'bids': [1]})
    assert hub.flush() == 1
    stats = hub.stats()
    assert stats['deduped'] >= 1
    assert stats['text_frames'] == before_text + 1


def test_ws_binary_batch_stats_count_dsp2_merge():
    from minibt.desk.ws import DeskSocketHub

    hub = DeskSocketHub(_StubDesk(), batch_interval=0.01)
    client = _Client()
    hub._clients[1] = client                              # noqa: SLF001
    hub.publish({'type': 'kline', 'symbol': 'A', 'cell': 0,
                 'replace': True, 'bars': _bars(200)})
    hub.publish({'type': 'replay', 'symbol': 'B', 'cycles': [60],
                 'bars': _bars(180, 200.0)})
    assert hub.flush() == 2
    stats = hub.stats()
    assert stats['binary_frames'] == 1
    assert stats['binary_batched_frames'] == 1
    assert stats['binary_patches'] == 2
    assert len(client.binaries) == 1


def test_desk_perf_report_includes_ws_stats():
    from minibt.desk.app import Desk

    desk = Desk(offline=True, log_to_stdout=False)
    try:
        desk._ws_stats = {                             # noqa: SLF001
            'flushes': 3, 'text_frames': 1, 'binary_frames': 2,
        }
        report = desk.perf_report()
        assert report['ws']['flushes'] == 3
        assert report['ws']['binary_frames'] == 2
    finally:
        desk.close()


def test_diagnostics_summary_includes_ws_and_patch_types():
    from minibt.desk import diagnostics

    summary = diagnostics.summarize_perf({
        'ws': {
            'flushes': 2, 'text_frames': 4, 'text_bytes': 120,
            'binary_frames': 1, 'binary_bytes': 2048,
            'binary_batched_frames': 1,
        },
        'client': {
            'patch': {
                'by_type': [{
                    'type': 'kline', 'count': 3, 'avg_ms': 2.5,
                    'max_ms': 4.0, 'total_ms': 7.5,
                }],
            },
        },
    })
    assert summary['ws']['binary_batched_frames'] == 1
    text = diagnostics.format_perf_summary(summary)
    assert 'WS：' in text and 'kline' in text


def test_chart_toolbar_hover_prefetch_wiring():
    api = (DESK / 'chart-extras-api.ts').read_text(encoding='utf-8')
    for name in ('prefetchChartExtras', 'prefetchChartSettings',
                 'prefetchChartLayout'):
        assert f'export function {name}' in api, name
    lazy = (DESK / 'lazy-page.ts').read_text(encoding='utf-8')
    assert 'data-desk-prefetch' in lazy
    for chunk in ('desk-chart-extras.js', 'desk-chart-settings.js',
                  'desk-chart-layout.js'):
        assert chunk in api, chunk
    common = (DESK / 'chart-common.ts').read_text(encoding='utf-8')
    for name in ('prefetchChartExtras', 'prefetchChartLayout',
                 'prefetchChartSettings'):
        assert name in common, name
    for page in ('chart-page.ts', 'local-chart-page.ts'):
        src = (DESK / page).read_text(encoding='utf-8')
        assert "addEventListener('pointerenter'" in src, page
        assert 'prefetchChartExtras()' in src, page
        assert 'prefetchChartLayout()' in src, page
        assert 'prefetchChartSettings()' in src, page
        assert "closest('.desk-kline-more')" in src, page


def test_palette_hover_prefetch_wiring():
    palette = (DESK / 'command-palette.ts').read_text(encoding='utf-8')
    assert 'prefetch?: () => void;' in palette
    assert "addEventListener('mouseover'" in palette
    assert 'item.prefetch()' in palette
    app = (DESK / 'app.ts').read_text(encoding='utf-8')
    for chunk in ('desk-tv.js', 'desk-info.js', 'desk-lab.js',
                  'desk-settings.js', 'desk-suite.js', 'desk-aux.js',
                  'desk-overlays.js'):
        assert f"prefetchPageAssets('{chunk}')" in app, chunk


def test_extras_chunks_share_common_and_strategy_manager_is_lazy():
    rollup = (ROOT / 'jslib' / 'rollup.config.mjs').read_text(
        encoding='utf-8')
    assert 'externalChartShared' in rollup
    assert rollup.count('externalChartShared()') >= 3
    for entry in ('chart-settings-bundle.ts', 'chart-layout-bundle.ts',
                  'chart-extras-bundle.ts'):
        assert entry in rollup, entry
    api = (DESK / 'chart-extras-api.ts').read_text(encoding='utf-8')
    assert "lazyClass<typeof Layout.StrategyManager>('StrategyManager')" in api
    layout = (DESK / 'chart-layout-bundle.ts').read_text(encoding='utf-8')
    assert 'StrategyManager' in layout
    app = (DESK / 'app.ts').read_text(encoding='utf-8')
    assert 'type StrategyManagerInstance = import(' in app
    # ★ 2026-12-28：策略管理必须先 await 真实布局包（懒代理的 .element
    #   在加载完成前是排队函数，appendChild 会抛 TypeError → 加载失败）✓
    assert 'bundle.loadStrategyManager' in app
    layout_imports = [line for line in app.splitlines()
                      if 'layout-dialogs' in line]
    assert layout_imports
    assert all('import type' in line for line in layout_imports)
    for name in ('desk-chart-settings.js', 'desk-chart-layout.js',
                 'desk-chart-extras.js'):
        chunk = (JS / name).read_text(encoding='utf-8')
        assert 'DeskChartCommon' in chunk, name


def test_client_patch_timing_wiring():
    perf = (DESK / 'client-perf.ts').read_text(encoding='utf-8')
    assert 'export function notePatchApply' in perf
    assert 'patchByType' in perf
    assert 'by_type: patchTypeStats()' in perf
    transport = (DESK / 'transport.ts').read_text(encoding='utf-8')
    assert 'notePatchApply' in transport
    assert 'performance.now() - started' in transport


def test_chart_page_and_local_share_common_methods():
    shared = (DESK / 'chart-page-shared.ts').read_text(encoding='utf-8')
    assert 'export interface ChartSharedMethods' in shared
    assert 'export function installChartPageSharedMethods' in shared
    for name in ('_history', '_ensureMarkerClick', '_applyPaneTheme',
                 '_syncPaneMarkerPlugins', '_applyPaneRatioCell',
                 '_bindPaneDrawingResolver', '_hideUnusedLeftAxis'):
        assert f'    {name}(this: any' in shared, name
    for page, cls in (('chart-page.ts', 'ChartPage'),
                      ('local-chart-page.ts', 'LocalChartPage')):
        src = (DESK / page).read_text(encoding='utf-8')
        assert f'installChartPageSharedMethods({cls}.prototype);' in src
        assert f'export interface {cls} extends ChartSharedMethods {{}}' in src
        assert 'private _ensureMarkerClick(' not in src
        assert 'private _applyPaneTheme(' not in src
    common = (DESK / 'chart-common.ts').read_text(encoding='utf-8')
    assert "from './chart-page-shared'" in common
    for name in ('desk-chart-core.js', 'desk-chart.js',
                 'desk-local-chart.js'):
        chunk = (JS / name).read_text(encoding='utf-8')
        assert 'installChartPageSharedMethods' in chunk, name
