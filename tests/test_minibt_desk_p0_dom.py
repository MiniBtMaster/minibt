"""第 6 项：前端剩余高频 DOM + 共享 resize 调度（源码断言）。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESK = ROOT / 'jslib' / 'src' / 'desk'


def _read(name: str) -> str:
    return (DESK / name).read_text(encoding='utf-8')


def test_shared_resize_observer_and_two_pass_resize():
    scheduler = _read('resize-scheduler.ts')
    assert 'new ResizeObserver' in scheduler
    assert 'scheduleFrame(' in scheduler
    assert 'export function observeResize' in scheduler
    assert 'export function scheduleResize' in scheduler
    assert 'export function scheduleResizeWithRetry' in scheduler

    for name in ('chart-page.ts', 'local-chart-page.ts'):
        page = _read(name)
        assert 'observeResize(this.host' in page
        assert 'new ResizeObserver' not in page
        assert 'scheduleResizeWithRetry(() => this.resize())' in page
        assert 'scheduleResize(() => this.resize())' in page
        # 两段式：先一次读取所有格子尺寸，再统一写 chart / wrapper ✓
        start = page.index('resize(): void {')
        block = page[start:start + 4200]
        assert block.index('const sizes = this.cells.map') < block.index(
            'chart.resize(width, height);')
        assert 'setStyle(wrapper, \'width\'' in block
        assert 'setStyle(wrapper, \'height\'' in block


def test_tracking_tooltip_uses_frame_coalescing_and_html_cache():
    for name in ('chart-page.ts', 'local-chart-page.ts'):
        page = _read(name)
        start = page.index('private _updateTrackingTooltip(')
        block = page[start:start + 3600]
        assert 'scheduleFrame(key' in block
        assert 'setHtmlIfChanged(el,' in block
        assert 'el.innerHTML =' not in block
        assert "setStyle(el, 'left'" in block
        assert "setStyle(el, 'display'" in block


def test_indicator_legend_avoids_redundant_dom_writes():
    layer = _read('indicator-label.ts')
    assert 'setHtmlIfChanged(eye' in layer
    assert 'setText(value, indicatorLineValue(line))' in layer
