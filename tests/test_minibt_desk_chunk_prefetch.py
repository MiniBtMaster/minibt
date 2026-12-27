"""9.5.2 图表 chunk 预取 / 比较商品纯逻辑拆分护栏 ✓"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESK = ROOT / 'jslib' / 'src' / 'desk'


def test_widget_and_vp_chunks_have_prefetch_api():
    widgets = (DESK / 'chart-widgets-api.ts').read_text(encoding='utf-8')
    for name in ('prefetchChartDock', 'prefetchChartBook',
                 'prefetchChartCompare'):
        assert f'export function {name}' in widgets, name
    lazy = (DESK / 'lazy-page.ts').read_text(encoding='utf-8')
    assert "link.rel = 'prefetch'" in lazy
    assert 'prefetchPageBundle' in lazy

    vp = (DESK / 'chart-vp-api.ts').read_text(encoding='utf-8')
    assert 'export function prefetchChartVp' in vp
    assert 'prefetchPageBundle' in vp
    assert 'desk-chart-vp.js' in vp

    common = (DESK / 'chart-common.ts').read_text(encoding='utf-8')
    for name in ('prefetchChartDock', 'prefetchChartBook',
                 'prefetchChartCompare', 'prefetchChartVp'):
        assert name in common, name


def test_chart_pages_wire_hover_and_idle_prefetch():
    for name in ('chart-page.ts', 'local-chart-page.ts'):
        page = (DESK / name).read_text(encoding='utf-8')
        assert 'prefetchChartCompare()' in page, name
        assert 'prefetchChartVp()' in page, name
        assert '.desk-tv-compare-more' in page, name
        assert "compareButton.addEventListener('pointerenter'" in page, name
        assert 'tradeButton.addEventListener' not in page, name
        assert page.count('prefetchChartVp();') >= 2, name

    shared = (DESK / 'chart-page-shared.ts').read_text(encoding='utf-8')
    assert 'prefetchChartBook' in shared
    assert 'prefetchChartDock()' in shared
    assert 'onPrefetchBook' in shared
    assert 'requestIdleCallback' in shared
    bar = (DESK / 'chart-bottom-bar.ts').read_text(encoding='utf-8')
    assert 'onDockHover' in bar
    assert "dockButton.addEventListener('pointerenter'" in bar
    rail = (DESK / 'chart-side-rail.ts').read_text(encoding='utf-8')
    assert 'onPrefetchBook' in rail
    assert "this.bookButton.addEventListener('pointerenter'" in rail


def test_compare_series_split_from_shared_helpers():
    core = (DESK / 'compare-core.ts').read_text(encoding='utf-8')
    assert "from 'lightweight-charts'" not in core
    assert 'export class CompareSeries' not in core
    compare = (DESK / 'compare.ts').read_text(encoding='utf-8')
    assert "from './compare-core'" in compare
    assert "export * from './compare-core';" in compare
    assert 'export class CompareSeries' in compare

    common = (DESK / 'chart-common.ts').read_text(encoding='utf-8')
    assert "from './compare-core'" in common
    assert "from './compare';" not in common
    shared = (DESK / 'chart-page-shared.ts').read_text(encoding='utf-8')
    assert "from './compare-core'" in shared
    rollup = (ROOT / 'jslib' / 'rollup.config.mjs').read_text(encoding='utf-8')
    assert "'./compare-core'" in rollup
