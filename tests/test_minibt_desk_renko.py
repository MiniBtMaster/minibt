"""Renko 砖形图（9.5.1 特殊图表类型）：后端白名单 + 前端自定义系列护栏。"""
from __future__ import annotations

from pathlib import Path

from minibt.desk import user_prefs
from minibt.desk.app import Desk

ROOT = Path(__file__).resolve().parents[1]


def test_set_chart_type_accepts_renko(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    monkeypatch.setattr(user_prefs, 'ALERTS_FILE', str(tmp_path / 'a.json'))
    desk = Desk(offline=True, browser=True)
    try:
        sent = []
        desk.push = sent.append  # type: ignore[method-assign]
        desk.tabs['SHFE.rb2610'] = {'cycle': 60}
        desk.handle_payload({
            'cmd': 'set_chart_type',
            'payload': {'kind': 'renko', 'symbol': 'SHFE.rb2610'},
        })
        patch = sent[-1]
        assert patch['type'] == 'chart_type'
        assert patch['kind'] == 'renko'
        assert desk.tabs['SHFE.rb2610']['chart_type'] == 'renko'

        # 不支持的图型仍然忽略 ✓
        sent.clear()
        desk.handle_payload({
            'cmd': 'set_chart_type',
            'payload': {'kind': 'not-a-chart', 'symbol': 'SHFE.rb2610'},
        })
        assert sent == []
    finally:
        desk.close()


def test_renko_frontend_wiring():
    types = (ROOT / 'jslib' / 'src' / 'desk' / 'chart-types.ts'
             ).read_text(encoding='utf-8')
    shared = (ROOT / 'jslib' / 'src' / 'desk' / 'chart-page-shared.ts'
              ).read_text(encoding='utf-8')
    assert "key: 'renko'" in types
    assert 'RenkoSeriesView' in types
    assert 'renkoBricks' in types
    assert "kind === 'renko'" in shared
