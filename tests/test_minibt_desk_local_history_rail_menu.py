"""本地图表拖左补全历史 K 线 + 右侧栏「画线工具…」下拉保持展开 ✓

用户 2026-12-22 反馈：
1. 本地图表指标显示完整历史，但 K 线只显示最近预览段；鼠标向右拖动（看更早
   历史）时不再补全历史 K 线 —— 因为 K 线预览只剩尾部 400 根，而指标按全量
   绘制，把时间轴撑到更早；原触发只看 `range.from <= 0.5`，且补全后按逻辑索引
   平移视窗会被指标全量数据带偏。
2. 右侧栏「画线工具…」下拉菜单打开后几秒内消失 —— 右侧栏每 4 秒（以及数据 /
   十字线刷新）整块重建 `panelBody`，把正在展开的原生 `<select>` 销毁。

修复：
- `_applyCellBars` 有指标时不再只渲染预览尾段；
- `_bindFullHistoryLoader` 用可见时间范围与首根已应用 K 线比较（不再只靠逻辑 0）；
- `_loadFullHistory` 优先按可见时间范围保留视窗；
- `setCellIndicators` 指标到达后立即补全该格 K 线；
- 右侧栏 `refreshObjectsIfOpen` / `refreshDataIfOpen` 在面板内 select / input
  聚焦（下拉菜单展开 / 输入中）时跳过整块重建。
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding='utf-8')


def test_local_chart_full_history_load_logic():
    page = _read('jslib/src/desk/local-chart-page.ts')
    # 有指标 → 不再只渲染预览尾段 ✓
    assert 'if (limit > 0 && (this.cellItems[index] || []).length) limit = 0;' \
        in page
    # 指标到达 → K 线立即补全 ✓
    assert 'const totalBars = (this.cellBars[cell] || []).length;' in page
    assert 'if (items.length && totalBars > this._cellAppliedCount(cell)) {' \
        in page
    assert 'this._loadFullHistory(cell);' in page
    # 拖左触发用时间比较，不只看逻辑 0 ✓
    loader = page.split('private _bindFullHistoryLoader(', 1)[1]
    loader = loader.split('private _applyCellBars(', 1)[0]
    assert 'getVisibleRange' in loader
    assert 'firstTime' in loader
    assert 'visibleFrom <= firstTime + step * 2' in loader
    assert 'Number(range.from) <= 1' in loader
    # 补全历史优先按时间保留视窗（指标全量时逻辑索引会偏）✓
    load = page.split('private _loadFullHistory(', 1)[1]
    load = load.split('/** 每格订阅可视范围', 1)[0]
    assert 'getVisibleRange' in load
    assert 'setVisibleRange' in load
    assert 'beforeTime' in load


def test_right_rail_keeps_open_select_and_inputs():
    rail = _read('jslib/src/desk/chart-side-rail.ts')
    assert 'private _panelControlBusy(): boolean' in rail
    assert "const tag = String(active.tagName || '').toLowerCase();" in rail
    assert "return tag === 'select' || tag === 'input' || tag === 'textarea';" \
        in rail
    refresh_objects = rail.split('refreshObjectsIfOpen(): void {', 1)[1]
    refresh_objects = refresh_objects.split('refreshDataIfOpen', 1)[0]
    assert 'if (this._panelControlBusy()) return;' in refresh_objects
    assert 'this._renderPanel();' in refresh_objects
    refresh_data = rail.split('refreshDataIfOpen(): void {', 1)[1]
    refresh_data = refresh_data.split('private _refresh', 1)[0]
    assert 'if (this._panelControlBusy()) return;' in refresh_data
    assert 'this._renderPanel();' in refresh_data
