"""P1-4：LocalChartPage / EditorPanel 懒加载接线。"""
from __future__ import annotations

from pathlib import Path
from desk_source import legacy_app_source

ROOT = Path(__file__).resolve().parents[1]
DESK = ROOT / 'jslib' / 'src' / 'desk'


def _read(name: str) -> str:
    return (DESK / name).read_text(encoding='utf-8')


def test_local_chart_and_editor_panel_are_split_into_lazy_bundles():
    app = _read('app.ts')
    assert "from './local-chart-loader'" in app
    assert 'ensureLocalChartPage' in app
    assert "import { LocalChartPage } from './local-chart-page';" not in app
    assert "type LocalChartPage = LocalChartPageImpl;" in app
    assert '__localChartPage' in app
    assert '_whenLocalChartReady' in app

    local = _read('local-chart-page.ts')
    assert 'readonly __localChartPage = true;' in local
    assert 'createLazyEditorPanel(' in local
    # 旧测试 / 类型仍依赖 EditorPanel 名字（导入只用于类型，会被 TS 擦除）✓
    assert "import { EditorPanel } from './editor-panel';" in local

    chart = _read('chart-page.ts')
    assert 'createLazyEditorPanel(' in chart
    pi = _read('pi-page.ts')
    assert "import { EditorPanel } from './editor-panel-loader';" in pi

    assert (DESK / 'local-chart-bundle.ts').is_file()
    assert (DESK / 'editor-panel-bundle.ts').is_file()
    assert (DESK / 'chart-bundle.ts').is_file()
    assert (DESK / 'chart-common.ts').is_file()
    assert (DESK / 'chart-common-bundle.ts').is_file()
    assert (DESK / 'chart-widgets-api.ts').is_file()
    assert (DESK / 'chart-dock-bundle.ts').is_file()
    assert (DESK / 'chart-book-bundle.ts').is_file()
    assert (DESK / 'chart-compare-bundle.ts').is_file()
    assert (DESK / 'chart-extras.ts').is_file()
    assert (DESK / 'chart-extras-bundle.ts').is_file()
    assert (DESK / 'aux-pages-bundle.ts').is_file()
    assert (DESK / 'overlays-bundle.ts').is_file()
    assert (DESK / 'overlays-loader.ts').is_file()
    assert (DESK / 'editor-langs-bundle.ts').is_file()
    assert (DESK / 'editor-lsp-bundle.ts').is_file()
    assert (DESK / 'editor-merge-bundle.ts').is_file()
    assert (DESK / 'chart-loader.ts').is_file()
    assert 'desk-chart-core.js' in _read('chart-loader.ts')
    assert 'desk-chart-core.js' in _read('local-chart-loader.ts')
    assert 'ensureLightweightCharts' in _read('chart-loader.ts')
    assert 'ensureLightweightCharts' in _read('local-chart-loader.ts')
    html = _read('desk.html')
    assert './lightweight-charts.js' not in html
    assert "from './chart-loader'" in app
    assert 'ensureChartPage' in app
    assert "import { ChartPage } from './chart-page';" not in app
    assert 'type ChartPage = ChartPageImpl;' in app
    assert 'new ChartPage({' in app
    # 本地图表页直接从 layout-spec 引公共布局，不再拉 chart-page ✓
    assert "from './layout-spec';" in local
    assert "from './chart-page';" not in local
    rollup = (ROOT / 'jslib' / 'rollup.config.mjs').read_text(encoding='utf-8')
    assert 'desk-local-chart.js' in rollup and 'DeskLocalChartBundle' in rollup
    assert 'desk-editor-panel.js' in rollup
    assert 'DeskEditorPanelBundle' in rollup
    assert 'desk-chart.js' in rollup and 'DeskChartBundle' in rollup
    assert 'desk-chart-core.js' in rollup and 'DeskChartCommon' in rollup
    assert 'desk-chart-extras.js' in rollup and 'DeskChartExtras' in rollup
    assert 'desk-aux.js' in rollup and 'DeskAuxBundle' in rollup
    assert 'desk-overlays.js' in rollup and 'DeskOverlaysBundle' in rollup
    assert 'desk-editor-lsp.js' in rollup and 'DeskEditorLspBundle' in rollup
    assert 'desk-editor-merge.js' in rollup
    post = (ROOT / 'jslib' / 'scripts' / 'postbuild.mjs').read_text(
        encoding='utf-8')
    assert 'desk-local-chart.js' in post and 'desk-editor-panel.js' in post
    assert 'desk-chart.js' in post and 'desk-chart-core.js' in post
    assert 'desk-chart-extras.js' in post
    assert 'desk-chart-settings.js' in post
    assert 'desk-chart-layout.js' in post
    assert 'desk-chart-dock.js' in post
    assert 'desk-chart-book.js' in post and 'desk-chart-compare.js' in post
    assert 'desk-aux.js' in post and 'desk-overlays.js' in post
    assert 'desk-editor-lsp.js' in post and 'desk-editor-merge.js' in post
    export = legacy_app_source()
    assert "'desk-local-chart.js'" in export
    assert "'desk-editor-panel.js'" in export
    assert "'desk-chart.js'" in export
    assert "'desk-chart-core.js'" in export
    assert "'desk-chart-extras.js'" in export
    assert "'desk-chart-settings.js'" in export
    assert "'desk-chart-layout.js'" in export
    assert "'desk-chart-dock.js'" in export
    assert "'desk-chart-book.js'" in export
    assert "'desk-chart-compare.js'" in export
    assert "'desk-aux.js'" in export
    assert "'desk-overlays.js'" in export
    assert "'desk-editor-lsp.js'" in export
    assert "'desk-editor-merge.js'" in export


def test_built_lazy_chunks_exist_and_main_bundle_is_smaller():
    js = ROOT / 'pylightcharts' / 'js'
    main = js / 'desk.js'
    local = js / 'desk-local-chart.js'
    editor = js / 'desk-editor-panel.js'
    chart = js / 'desk-chart.js'
    core = js / 'desk-chart-core.js'
    extras = js / 'desk-chart-extras.js'
    aux = js / 'desk-aux.js'
    overlays = js / 'desk-overlays.js'
    assert main.is_file() and local.is_file() and editor.is_file()
    assert chart.is_file() and core.is_file() and extras.is_file()
    assert aux.is_file() and overlays.is_file()
    source = main.read_text(encoding='utf-8')
    assert 'class LocalChartPage' not in source
    assert 'class ChartPage' not in source
    assert 'desk-editor-style' not in source
    # 拆分后首屏不再带三张大页面（阈值按当前构建留余量）
    assert main.stat().st_size < 1000 * 1024
    assert local.stat().st_size > 200 * 1024
    assert editor.stat().st_size > 100 * 1024
    assert chart.stat().st_size > 200 * 1024
    assert core.stat().st_size > 200 * 1024
    for chunk in (chart, local):
        text = chunk.read_text(encoding='utf-8', errors='ignore')
        assert 'DeskChartCommon' in text
