"""对象树 / 数据窗口上方画线工具按钮合并为分组下拉菜单 ✓"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_object_action_menu_keeps_all_actions():
    rail = (ROOT / 'jslib' / 'src' / 'desk' / 'chart-side-rail.ts'
            ).read_text(encoding='utf-8')
    assert "className = 'desk-object-action-select'" in rail
    assert "textContent = ct('画线工具…')" in rail
    assert "document.createElement('optgroup')" in rail
    assert "this.options.onObjectAction?.('drawing', action, {})" in rail
    assert 'actionSelect.value = \'\';' in rail
    for action in (
        'export_json', 'export_csv', 'import_json', 'import_csv',
        'export_bundle', 'import_bundle', 'export_png', 'export_svg',
        'history', 'snapshots', 'global_browser', 'style_presets',
        'auto_scan', 'replay_verify', 'snap_settings', 'trade_plan',
        'strategy_conditions', 'report_html', 'share_report',
        'image_calibrate',
        'inspector', 'drawing_sync', 'strategy_preview', 'benchmark',
    ):
        assert f"['{action}'," in rail, action
    assert 'desk-object-io-btn' not in rail


def test_object_action_menu_css_present():
    for relative in ('desk/desk.css', 'general/styles.css'):
        css = (ROOT / 'jslib' / 'src' / relative).read_text(
            encoding='utf-8')
        assert '.desk-object-action-select' in css
