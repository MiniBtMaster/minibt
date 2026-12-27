"""9.5.1 特殊图表类型：Kagi / P&F / Line Break / Range 后端白名单 + 前端接线。"""
from __future__ import annotations

from pathlib import Path

from minibt.desk import user_prefs
from minibt.desk.app import Desk

ROOT = Path(__file__).resolve().parents[1]


def test_set_chart_type_accepts_special_kinds(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    monkeypatch.setattr(user_prefs, 'ALERTS_FILE', str(tmp_path / 'a.json'))
    desk = Desk(offline=True, browser=True)
    try:
        sent = []
        desk.push = sent.append  # type: ignore[method-assign]
        desk.tabs['SHFE.rb2610'] = {'cycle': 60}
        for kind in ('kagi', 'pnf', 'line-break', 'range'):
            sent.clear()
            desk.handle_payload({
                'cmd': 'set_chart_type',
                'payload': {'kind': kind, 'symbol': 'SHFE.rb2610'},
            })
            assert sent and sent[-1]['type'] == 'chart_type'
            assert sent[-1]['kind'] == kind
            assert desk.tabs['SHFE.rb2610']['chart_type'] == kind
    finally:
        desk.close()


def test_special_charts_frontend_wiring():
    types = (ROOT / 'jslib' / 'src' / 'desk' / 'chart-types.ts'
             ).read_text(encoding='utf-8')
    shared = (ROOT / 'jslib' / 'src' / 'desk' / 'chart-page-shared.ts'
              ).read_text(encoding='utf-8')
    for kind in ('kagi', 'pnf', 'line-break', 'range'):
        assert f"key: '{kind}'" in types
    for token in ('kagiLines', 'KagiSeriesView', 'pnfColumns', 'PnfSeriesView',
                  'lineBreakLines', 'LineBreakSeriesView', 'rangeBars',
                  'RangeSeriesView'):
        assert token in types, token
    assert "kind === 'kagi'" in shared
    assert "kind === 'pnf'" in shared
    assert "kind === 'line-break'" in shared
    assert "kind === 'range'" in shared


def test_workspace_restores_chart_type():
    app = (ROOT / 'jslib' / 'src' / 'desk' / 'app.ts').read_text(
        encoding='utf-8')
    chart = (ROOT / 'jslib' / 'src' / 'desk' / 'chart-page.ts').read_text(
        encoding='utf-8')
    local = (ROOT / 'jslib' / 'src' / 'desk' / 'local-chart-page.ts'
             ).read_text(encoding='utf-8')
    for source in (chart, local):
        start = source.index('workspaceSnapshot()')
        body = source[start:start + 2500]
        assert "chartType: String(this.chartType || 'candle')" in body
    assert "const chartType = String(item.chartType || '');" in app
    assert app.count('setChartType?.(chartType)') >= 2
