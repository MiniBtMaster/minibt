"""实时图表多单元格布局 VP（Volume Profile）回归。

用户实测（Binance 左右布局）：
1. 格 2 通过编辑器「加到图表」添加 `style_zoo_vp.py`，却加到格 1；
2. VP 画在格 1，但鼠标在格 2 移动才更新（覆盖层绑定了当前激活格的 chart 和页面 host）；
3. 格 1 出现 VP 后程序不稳定（旧覆盖层 / 隐藏序列未随布局重建销毁）。

修复要求：
- 编辑器「加到图表」按当前激活格 `cell` 传给后端；
- VP / Heatmap 覆盖层绑定各自格子的 chart + 容器；
- 十字线只更新本格 VP；
- 格子重建 / 销毁时清理覆盖层；
- 本格 K 线更新时同步 VP bars。
"""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESK = ROOT / 'jslib' / 'src' / 'desk'


def _read(name: str) -> str:
    return (DESK / name).read_text(encoding='utf-8')


def test_realtime_vp_overlay_binds_its_own_cell_chart_and_host():
    page = _read('chart-page.ts')
    vp = page.split('private _ensureVpOverlay', 1)[1][:1200]
    assert 'this.cells[cell]' in vp
    assert 'this.cellElements[cell] || this.host' in vp
    assert 'const chart = (this.handler as unknown as' not in vp
    assert 'cell === 0 ? this.host : this.subHost' not in vp
    heat = page.split('private _ensureHeatOverlay', 1)[1][:900]
    assert 'this.cells[cell]' in heat
    assert 'this.cellElements[cell] || this.host' in heat


def test_realtime_crosshair_only_updates_current_cell_vp():
    page = _read('chart-page.ts')
    body = page.split('private _ensureCrosshair', 1)[1]
    body = body.split('private _syncTableMouse', 1)[0]
    assert 'for (const overlay of this.vpOverlays)' not in body
    assert 'overlay.onCrosshair(null);' in body
    assert 'this.vpOverlays[cell]?.onCrosshair(stamp);' in body


def test_realtime_vp_overlays_cleaned_and_follow_cell_bars():
    page = _read('chart-page.ts')
    build = page.split('private _beginCellsBuild', 1)
    if len(build) == 1:
        build = page.split('private _buildCells', 1)
    body = build[1][:2200]
    assert 'this.vpOverlays' in body and 'destroy()' in body
    assert 'this.heatOverlays' in body
    apply = page.split('private _applyCellBars', 1)[1][:900]
    assert 'this.vpOverlays[index]?.setBars(data as never)' in apply


def test_editor_add_to_chart_uses_active_layout_cell():
    page = _read('chart-page.ts')
    editor = page.split('private _ensureEditor', 1)[1][:1600]
    assert 'cell: () => this.activeCell' in editor
    backend = (ROOT / 'minibt' / 'desk' / 'commands_editor.py').read_text(
        encoding='utf-8')
    fn = backend.split('def _on_editor_add_indicator', 1)[1]
    assert "target_cell = max(0, int((payload or {}).get('cell') or 0))" in fn
    # 普通指标 + 导入指标两条分支都把格号传给 add_indicator ✓
    assert fn.count("'cell': target_cell") >= 2


def test_editor_add_indicator_forwards_current_cell(tmp_path, monkeypatch):
    """编辑器「加到图表」必须把当前格号传给 add_indicator（不能落回格 1）✓"""
    from minibt.desk import personal as pi
    from minibt.desk.app import Desk

    monkeypatch.setattr(pi, 'PERSONAL_ROOT', str(tmp_path / 'personal'))
    monkeypatch.setattr(pi, 'CONFIG_FILE', str(tmp_path / 'cfg.json'))
    made = pi.create_file('indicator', 'demo_cell_vp')
    desk = Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk._strategy_sync = True
    desk.tabs['BINANCE.BTCUSDT'] = {
        'feed': None, 'cycle': 60, 'indicators': [],
        'layout': {'symbols': ['BINANCE.BTCUSDT', 'BINANCE.ETHUSDT'],
                   'cells': [{'symbol': 'BINANCE.BTCUSDT', 'indicators': []},
                             {'symbol': 'BINANCE.ETHUSDT', 'indicators': []}]},
    }
    captured = []
    monkeypatch.setattr(
        desk, '_on_add_indicator',
        lambda payload: captured.append(dict(payload)) or True)
    desk._on_editor_add_indicator({
        'path': made['path'], 'symbol': 'BINANCE.BTCUSDT', 'cell': 1,
    })
    assert captured, '编辑器加指标没有调用 add_indicator'
    assert all(int(item.get('cell') or 0) == 1 for item in captured)

