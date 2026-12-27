# coding: utf-8
"""本地图表：同一格**换数据集**要按「新数据」重摆视口 + 重算价格轴 ✓

用户 2026-12-25：本地图表里点自选其它分组的在线合约（`local_load_symbol`，
60s × 10000 根）→ 图里只有一根被压扁的 K 线、右边一大片空白。

我核过数据与设置都对（feed 60s 正常；`localFav = {cycle: 60, length: 10000}`；
CSV/帧里的 datetime 都是纳秒、10000 根单调递增）→ 问题在**视口**：
`setLocalBars` 只有 `cycle_changed` 才「整表 + 重摆视口 + 重算价格轴」，
换数据集（name 变了）时 `cellFitted[cell]` 还是 true → 沿用上一份数据的
可视范围（逻辑索引）✗

行为测试：`jslib/test/local-switch-refit.test.ts`
"""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
LOCAL = (ROOT / 'jslib' / 'src' / 'desk' / 'local-chart-page.ts').read_text(
    encoding='utf-8')
SHARED = (ROOT / 'jslib' / 'src' / 'desk' / 'chart-page-shared.ts').read_text(
    encoding='utf-8')
SPEC = ROOT / 'jslib' / 'test' / 'local-switch-refit.test.ts'


def _around(text: str, needle: str, size: int) -> str:
    at = text.index(needle)
    return text[at:at + size]


def test_switch_dataset_counts_as_fresh_data():
    assert 'const refit = cycleChanged || nameChanged;' in LOCAL
    assert 'const nameChanged = !!previousName && !!name' in LOCAL


def test_switch_dataset_resets_viewport_and_price_scale():
    block = _around(LOCAL, 'if (refit) {\n                    // ★ 换数据集', 800)
    assert 'if (nameChanged) this.cellVisibleBars[cell] = 0;' in block
    assert 'this.cellFitted[cell] = false;' in block
    assert 'this._fitLocalRange(cell);' in block
    assert 'this._refreshCellPriceScaleAfterCycle(cell);' in block


def test_switch_dataset_applies_all_bars_synchronously():
    block = _around(LOCAL, 'const renderCell = (): void => {', 500)
    assert 'if (refit) {' in block
    assert 'this._applyCellBars(cell, 0);' in block
    assert 'if (!refit && ((this.cells.length > 1 && bars.length > 1500)' in LOCAL


def test_out_of_range_visible_span_self_heals():
    """整表换数据后可视范围落在新数据外面 → 自己摆回最新 ✓"""
    block = _around(LOCAL, 'private _applyCellBars(', 6000)
    assert 'getVisibleLogicalRange' in block
    assert '(to < 0 || from > count - 1)' in block
    assert 'this._fitLocalRange(index);' in block


def test_raw_main_series_respects_preview_window():
    """`_restoreRawMainSeries` 不能一把梭全量（根数要和 `_cellAppliedCount` 对上）"""
    block = _around(SHARED, '_restoreRawMainSeries(this: any', 1200)
    assert 'this.cellSeriesStart?.[cell]' in block
    assert 'all.slice(offset)' in block


def test_vitest_spec_exists():
    assert SPEC.is_file()
    text = SPEC.read_text(encoding='utf-8')
    assert 'refit = cycleChanged || nameChanged' in text
    assert 'cellSeriesStart' in text
