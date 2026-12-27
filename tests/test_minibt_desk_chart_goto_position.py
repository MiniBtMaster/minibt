# coding: utf-8
"""底栏「前往数据位置」（日历图标 0%–90%）（用户 2026-12-25）

反馈：「底栏前往数据位置的按钮功能好像还没实现，点了没反应」
根因：`chart-page-shared.ts` 里 `new ChartBottomBar({...})` **没传
`onGotoPercent`** → 菜单点了只调用 `options.onGotoPercent?.()` = 空函数 ✗

口径：目标格 = `activeCell`（鼠标最后点的那格）；百分比按**已加载**根数
（本地图表 = `_cellAppliedCount`，预览模式下小于下载总量）✓
行为测试在 `jslib/test/chart-goto-position.test.ts`。
"""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
SHARED = (ROOT / 'jslib' / 'src' / 'desk' / 'chart-page-shared.ts').read_text(
    encoding='utf-8')
BAR = (ROOT / 'jslib' / 'src' / 'desk' / 'chart-bottom-bar.ts').read_text(
    encoding='utf-8')
SPEC = ROOT / 'jslib' / 'test' / 'chart-goto-position.test.ts'


def test_bottom_bar_is_wired_to_handler():
    """★ 底栏构造时必须传真回调（以前没传 → 点了没反应 ✗）"""
    assert 'onGotoPercent: (percent: number) =>' in SHARED
    assert 'this._applyGotoPercent(percent)' in SHARED
    assert 'gotoState: () => this._gotoState(),' in SHARED


def test_handler_uses_loaded_bars_of_active_cell():
    at = SHARED.index('_applyGotoPercent(this: any, raw: unknown')
    block = SHARED[at:at + 1800]
    assert 'this._navCell(cell)' in block            # 默认 = activeCell ✓
    assert 'this._navTotal(indexCell)' in block      # 已加载根数 ✓
    assert 'setVisibleLogicalRange({ from, to: from + width })' in block
    assert "this._navNotify('当前图表还没有 K 线数据')" in block


def test_nav_total_prefers_applied_count_on_local_pages():
    """「已加载」= `_cellAppliedCount`（不是下载总量）✓"""
    at = SHARED.index('_navTotal(this: any, cell: number): number {')
    block = SHARED[at:at + 600]
    assert 'this._cellAppliedCount(cell)' in block
    assert 'this.__localChartPage' in block


def test_goto_state_rounds_to_menu_step():
    at = SHARED.index('_gotoState(this: any, cell?: number)')
    block = SHARED[at:at + 900]
    assert 'getVisibleLogicalRange' in block
    assert 'Math.round(ratio / 10) * 10' in block


def test_menu_shows_current_position_and_empty_state():
    assert 'gotoState?: () => { total: number; percent: number };' in BAR
    assert "label: `${here ? '✓ ' : ''}${percent}%`" in BAR
    assert '当前图表还没有 K 线数据' in BAR
    assert '已加载 ${total} 根' in BAR


def test_vitest_spec_exists():
    assert SPEC.is_file()
    text = SPEC.read_text(encoding='utf-8')
    assert '只作用于鼠标最后点的那一格' in text
    assert '基数 = **已加载**根数' in text
