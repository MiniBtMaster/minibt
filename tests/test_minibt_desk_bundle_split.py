# coding: utf-8
"""图表核心包体拆分：低频对话框 chunk 产物 / 导出 / 预算 ✓"""
from __future__ import annotations

from pathlib import Path
from desk_source import legacy_app_source

ROOT = Path(__file__).resolve().parents[1]
JS = ROOT / 'pylightcharts' / 'js'


def test_dialog_chunk_built_and_core_no_longer_carries_dialog_styles():
    core = JS / 'desk-chart-core.js'
    dialogs = JS / 'desk-chart-dialogs.js'
    assert core.is_file() and dialogs.is_file()
    core_text = core.read_text(encoding='utf-8', errors='ignore')
    dialog_text = dialogs.read_text(encoding='utf-8', errors='ignore')
    # 预警 / 选择器 / 搜索样式不再进 core；只在按需 chunk
    for marker in ('pylc-al-mask',):
        assert marker not in core_text
        assert marker in dialog_text
    assert 'DeskChartDialogs' in dialog_text
    assert 'desk-chart-dialogs.js' in core_text
    # core 降到 650KB 以下（预留 ~20KB 余量）
    assert core.stat().st_size < 650 * 1024
    assert dialogs.stat().st_size < 160 * 1024


def test_build_and_static_export_include_dialogs_chunk():
    rollup = (ROOT / 'jslib' / 'rollup.config.mjs').read_text(encoding='utf-8')
    post = (ROOT / 'jslib' / 'scripts' / 'postbuild.mjs').read_text(
        encoding='utf-8')
    app = legacy_app_source()
    assert 'chart-dialogs-bundle.ts' in rollup
    assert 'desk-chart-dialogs.js' in rollup
    assert "'desk-chart-dialogs.js'" in post
    assert "'desk-chart-dialogs.js'" in app
