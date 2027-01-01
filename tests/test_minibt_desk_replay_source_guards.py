"""回放指标 / 工具条的源码闸门（v1.3.9-20）。

前端这两处无法在 pytest 里跑起来（ChartPage 依赖 lightweight-charts），
所以用源码断言盯住关键实现 ✓
"""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESK = ROOT / 'jslib' / 'src' / 'desk'


def test_set_indicators_routes_by_cell_while_replaying():
    page = (DESK / 'chart-page.ts').read_text(encoding='utf-8')
    body = page.split('setIndicators(payload: IndicatorPayload)', 1)[1]
    body = body.split('setCellIndicators(0, payload);', 1)[0]
    # 回放分支必须按 cell 找目标，不能一律写第 1 格 ✓
    assert 'const cell = Math.max(0, Number(payload.cell ?? 0) || 0);' in body
    assert 'const target = cell === 0 ? null : this.replayCells[cell];' in body
    assert 'target.indicators = payload.items || [];' in body


def test_set_cell_indicators_dedupes_items():
    page = (DESK / 'chart-page.ts').read_text(encoding='utf-8')
    common = (DESK / 'chart-common.ts').read_text(encoding='utf-8')
    assert "from './indicator-key'" in common
    body = page.split('setCellIndicators(index: number', 1)[1]
    body = body.split('this.cellItems[cell] = items;', 1)[0]
    assert 'items = dedupeIndicatorItems(items);' in body
    # 回放每拍也先去重再铺 ✓
    replay = page.split('private _applyReplayIndicators(', 1)[1]
    replay = replay.split('this.setCellIndicators(index,', 1)[0]
    assert 'dedupeIndicatorItems(' in replay


def test_replay_bar_only_has_time_range():
    for name in ('chart-page.ts', 'local-chart-page.ts'):
        page = (DESK / name).read_text(encoding='utf-8')
        body = page.split('private _ensureReplayBar(', 1)[1]
        body = body.split('// ② ', 1)[0]
        assert "selectLabel.textContent = '选择K线时段';" in body
        assert "label: '选择时间段'" in body
        # 「选择合约」只剩注释里的历史说明，不能出现在菜单里 ✓
        assert "label: '选择合约'" not in body
        assert 'const contracts = ' not in body   # 选合约那段代码已删 ✓


def test_indicator_key_module_exists():
    module = (DESK / 'indicator-key.ts').read_text(encoding='utf-8')
    assert 'export function normalizeIndicatorKey(' in module
    assert 'export function dedupeIndicatorItems<' in module


def test_set_cell_bars_ignores_live_patches_while_replaying():
    """回放中格 2..N 的实时 K 线补丁必须和格 1 一样被忽略 ✓

    以前 `setBars` 有 replaying 闸门，但 `setCellBars`（格 2..N）没有 →
    后端实时推送会往格 2 的回放历史里塞最新 2 根 K 线，下一拍被回放覆盖，
    表现为“回放隔一段时间冒出两根孤立 K 线 / 只剩指标没有 K 线”。
    """
    page = (DESK / 'chart-page.ts').read_text(encoding='utf-8')
    body = page.split('setCellBars(index: number', 1)[1]
    body = body.split('const cell = Math.max', 1)[0]
    assert 'if (this.replaying) return;' in body
    # 格 1 的 setBars 也保留同样闸门 ✓
    bars_body = page.split('setBars(bars: ChartBar[]', 1)[1]
    bars_body = bars_body.split('if (bars && bars.length)', 1)[0]
    assert 'if (this.replaying) return;' in bars_body
