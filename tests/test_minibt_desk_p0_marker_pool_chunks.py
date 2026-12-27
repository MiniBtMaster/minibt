"""第 6/7 项：标注节点池 + VP/Compare 重绘 memo + 前端路由 chunk。"""
from __future__ import annotations

import pathlib
from desk_source import legacy_app_source

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESK = ROOT / 'jslib' / 'src' / 'desk'
JS = ROOT / 'pylightcharts' / 'js'


def test_marker_layers_use_keyed_node_pool():
    helper = (DESK / 'marker-layer.ts').read_text(encoding='utf-8')
    assert 'markerNodeSignature' in helper
    for name in ('chart-page.ts', 'local-chart-page.ts'):
        source = (DESK / name).read_text(encoding='utf-8')
        assert 'markerNodeSignature' in source, name
        assert '_markerNodeStates' in source, name
        assert 'markerNodeMaps' in source, name
        block = source[source.index('private _renderMarkerTexts('):]
        block = block[:block.index('private _annotationResizeBox(')]
        assert 'states.get(nodeKey)' in block
        assert 'states.set(nodeKey' in block
        assert 'seen.add(nodeKey)' in block
        # 复用节点时只更新几何位置（不再每拍 textContent = '' 全量重建）
        assert 'setStyle(el, \'left\'' in block
        assert "entry.el.remove()" in block


def test_vp_overlay_and_compare_have_redraw_memo():
    vp = (DESK / 'vp-overlay.ts').read_text(encoding='utf-8')
    assert 'barsSignature' in vp and 'vpDataSignature' in vp
    assert 'lastPaintKey' in vp and 'paintKey === this.lastPaintKey' in vp
    compare = (DESK / 'compare.ts').read_text(encoding='utf-8')
    assert 'compareBarsSignature' in compare
    assert 'barsSig !== this.barsSig' in compare
    assert 'candleSig' in compare and 'borderSig' in compare


def test_route_chunks_are_wired_and_built():
    app = (DESK / 'app.ts').read_text(encoding='utf-8')
    assert "from './lazy-page'" in app
    assert 'cachedPageBundle' in app and 'loadPageBundle' in app
    for kind in ('desk-suite.js', 'desk-info.js', 'desk-strategy.js',
                 'desk-settings.js', 'desk-tv.js', 'desk-pi.js'):
        assert kind in app or kind in (
            DESK / 'pi-chat-loader.ts').read_text(encoding='utf-8'), kind
    # 大页面不再静态打进首屏 desk.js（改 type-only import + 懒加载包）
    assert "StrategyLabPage, StrategyLabOptions" in app
    assert 'AlertLogPage' in app and 'DataPage' in app and 'OpsPage' in app
    assert "import type { InfoPage" in app
    assert "import type { TvPage" in app
    assert "import type {\n    SettingsPage" in app
    assert "import { StrategyLabPage" not in app
    assert "import { InfoPage" not in app
    assert "import { TvPage" not in app
    assert "import { SettingsPage" not in app
    assert "import { PiChat" not in (
        DESK / 'editor-panel.ts').read_text(encoding='utf-8')
    assert 'createLazyPiChat' in (
        DESK / 'editor-panel.ts').read_text(encoding='utf-8')
    assert 'DeskStrategyBundle' in app and 'DeskSuiteBundle' in app
    assert 'DeskInfoBundle' in app and 'DeskSettingsBundle' in app
    assert 'DeskTvBundle' in app
    for file, global_name in (
        ('lazy-page.ts', 'loadPageBundle'),
        ('strategy-bundle.ts', 'DeskStrategyBundle'),
        ('suite-bundle.ts', 'DeskSuiteBundle'),
        ('info-bundle.ts', 'DeskInfoBundle'),
        ('settings-bundle.ts', 'DeskSettingsBundle'),
        ('tv-bundle.ts', 'DeskTvBundle'),
        ('pi-chat-bundle.ts', 'DeskPiBundle'),
    ):
        source = (DESK / file).read_text(encoding='utf-8')
        assert global_name in source, file
    rollup = (ROOT / 'jslib' / 'rollup.config.mjs').read_text(encoding='utf-8')
    for entry in ('strategy-bundle.ts', 'suite-bundle.ts', 'info-bundle.ts',
                  'settings-bundle.ts', 'tv-bundle.ts', 'pi-chat-bundle.ts'):
        assert entry in rollup, entry
    postbuild = (ROOT / 'jslib' / 'scripts' / 'postbuild.mjs').read_text(
        encoding='utf-8')
    for name in ('desk-suite.js', 'desk-info.js', 'desk-strategy.js',
                 'desk-settings.js', 'desk-tv.js', 'desk-pi.js'):
        assert name in postbuild, name
        assert (JS / name).is_file(), f'缺少构建产物 {name}'
    # 静态导出也要带上懒加载 chunk（否则导出目录点开扩展页会 404）
    backend = legacy_app_source()
    for name in ('desk-suite.js', 'desk-info.js', 'desk-strategy.js',
                 'desk-settings.js', 'desk-tv.js', 'desk-pi.js'):
        assert f"'{name}'" in backend, name
    for name, class_marker in (
        ('desk-suite.js', 'desk-suite-page'),
        ('desk-strategy.js', 'desk-strategy-iframe'),
        ('desk-settings.js', 'desk-settings'),
        ('desk-tv.js', 'desk-tv'),
        ('desk-pi.js', 'desk-pi-chat'),
    ):
        chunk = (JS / name).read_text(encoding='utf-8', errors='ignore')
        assert len(chunk) > 1000, name
    built = (JS / 'desk.js').read_text(encoding='utf-8', errors='ignore')
    # 大页面样式类不再出现在首屏 desk.js
    assert 'desk-suite-page' not in built
    assert 'desk-strategy-iframe' not in built
