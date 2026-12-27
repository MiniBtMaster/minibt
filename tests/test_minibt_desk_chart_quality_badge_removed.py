"""图表左下角「数据：…」信息条已删除（用户 2026-12-24）✓

图 1：图表（本地图表 / 实时图表）左下角的「数据：实时行情 · 缺口 174 · 3000 根」
图 2：图表右侧栏自选页最底部的「数据质量：实时行情 / 天勤（期货）· 3000 根 · …」
两组信息重复 → 删掉图表里的那条，只保留右侧栏自选页底部那份。
"""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(*parts: str) -> str:
    return ROOT.joinpath(*parts).read_text(encoding='utf-8')


def test_chart_quality_badge_code_removed():
    quality = _read('jslib', 'src', 'desk', 'chart-data-quality.ts')
    # 左下角徽标的渲染函数 / 文案（`数据：${…}`）都没了 ✓
    assert 'updateChartDataQualityBadge' not in quality
    assert 'chartDataQualityText' not in quality
    assert 'desk-chart-data-quality' not in quality
    assert '数据：${' not in quality
    # 公共出口也不再导出 ✓
    common = _read('jslib', 'src', 'desk', 'chart-common.ts')
    assert 'updateChartDataQualityBadge' not in common
    assert 'chartDataQualityText' not in common
    assert 'dataQualityDetail' in common


def test_chart_pages_only_clean_stale_badge_keep_side_rail_card():
    shared = _read('jslib', 'src', 'desk', 'chart-page-shared.ts')
    # 共享方法仍在（本地图表 / 实时图表共用）→ 只清理旧节点，不再渲染 ✓
    assert '_refreshDataQualityBadges(this: any): void' in shared
    at = shared.index('_refreshDataQualityBadges(this: any): void')
    block = shared[at:at + 800]
    assert "querySelectorAll('.desk-chart-data-quality')" in block
    assert 'updateChartDataQualityBadge' not in block
    assert 'appendChild' not in block
    # 右侧栏自选页底部的数据质量卡保留 ✓
    rail = _read('jslib', 'src', 'desk', 'chart-side-rail.ts')
    assert 'desk-side-info-quality' in rail
    assert "ctf('数据质量：{v1}'" in rail
    # 样式：图表徽标规则已删，侧栏卡样式保留 ✓
    css = _read('jslib', 'src', 'desk', 'desk.css')
    assert '.desk-chart-data-quality' not in css
    assert '.desk-side-info-quality {' in css
    assert '.desk-side-info-quality.kind-realtime' in css