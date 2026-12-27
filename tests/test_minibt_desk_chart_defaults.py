"""图表设置三层模型：全局默认 chart_defaults + 旧键兼容 + 布局按格保存 ✓"""
from __future__ import annotations

import json
import os

os.environ.setdefault('MINIBT_DESK_NO_INDEX', '1')


def _patches(desk):
    return [item for item in desk.sent if isinstance(item, dict)]


def test_chart_defaults_syncs_legacy_keys(tmp_path, monkeypatch):
    from minibt.desk import user_prefs as up
    from minibt.desk.app import Desk

    monkeypatch.setattr(up, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    desk = Desk(offline=True)
    desk.sent = []
    desk.push = desk.sent.append
    desk.push_log = lambda *a, **k: None
    desk._booted = True
    desk._reload_klines = lambda: None

    snapshot = {
        'extra': {'axes': {'mode': 'percent'}},
        'bodyUp': '#ff1122',
        'bodyDown': '#22ff11',
        'tickets': False,
        'positionLine': False,
        'orderLine': False,
        'alertLines': False,
        'events': False,
        'taBadge': True,
        'watermark': False,
        'background': {'mode': 'gradient', 'color1': '#111111',
                       'color2': '#222222', 'opacity': 0.4},
        'crosshair': 'magnet',
        'tooltip': True,
        'snapIndicator': True,
        'compareCandle': {'useDefault': False, 'opacity': 0.5},
        'paneRatio': 5,
    }
    desk._on_set_setting({'key': 'chart_defaults', 'value': snapshot})
    values = up.settings()
    assert values['chart_defaults']['bodyUp'] == '#ff1122'
    # 旧的分散键同步，设置页 / 旧脚本仍能读到一致值 ✓
    assert values['chart_color_up'] == '#ff1122'
    assert values['chart_color_down'] == '#22ff11'
    assert values['position_line'] is False
    assert values['order_line'] is False
    assert values['chart_alert_lines'] is False
    assert values['chart_events_visible'] is False
    assert values['ta_badge'] is True
    assert values['watermark'] is False
    assert values['chart_pane_ratio'] == 5
    assert values['chart_extra_realtime']['axes']['mode'] == 'percent'
    assert values['chart_extra_local']['axes']['mode'] == 'percent'
    assert values['chart_view_realtime']['background']['mode'] == 'gradient'
    assert values['chart_view_local']['crosshair'] == 'magnet'
    pushed = [p for p in _patches(desk) if p.get('type') == 'settings']
    assert pushed and pushed[-1]['settings']['chart_defaults']['paneRatio'] == 5


def test_legacy_setting_updates_chart_defaults(tmp_path, monkeypatch):
    from minibt.desk import user_prefs as up
    from minibt.desk.app import Desk

    monkeypatch.setattr(up, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    desk = Desk(offline=True)
    desk.sent = []
    desk.push = desk.sent.append
    desk.push_log = lambda *a, **k: None
    desk._reload_klines = lambda: None
    desk._on_set_setting({
        'key': 'chart_defaults',
        'value': {'bodyUp': '#111111', 'positionLine': True},
    })
    desk._on_set_setting({'key': 'chart_color_up', 'value': '#abcdef'})
    values = up.settings()
    assert values['chart_defaults']['bodyUp'] == '#abcdef'
    assert values['chart_color_up'] == '#abcdef'
    desk._on_set_setting({'key': 'position_line', 'value': False})
    values = up.settings()
    assert values['chart_defaults']['positionLine'] is False
    assert values['position_line'] is False


def test_chart_reset_clears_global_defaults_and_default_colors(
        tmp_path, monkeypatch):
    from minibt.desk import user_prefs as up

    monkeypatch.setattr(up, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    up.set_setting('chart_defaults', {'bodyUp': '#123456'})
    up.set_setting('chart_color_up', '#123456')
    up.set_setting('sim_initial_cash', 123456)
    values = up.reset_chart_settings()
    assert 'chart_defaults' not in values
    assert 'chart_color_up' not in values
    assert values['sim_initial_cash'] == 123456


def test_layout_save_preserves_cell_settings(tmp_path, monkeypatch):
    from minibt.desk import user_prefs as up

    monkeypatch.setattr(up, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    settings_one = {
        'bodyUp': '#aa0000',
        'extra': {'axes': {'mode': 'normal'}},
        'background': {'mode': 'none'},
        'paneRatio': 5,
    }
    record = up.save_layout('L1', 2, 1, 60, [
        {'symbol': 'DCE.pp2701', 'indicators': [], 'settings': settings_one},
        {'symbol': 'DCE.l2701', 'indicators': [], 'settings': {
            'bodyUp': '#00aa00'}},
    ])
    found = up.find_layout(record['key'], scope='realtime')
    assert found['cells'][0]['settings']['bodyUp'] == '#aa0000'
    assert found['cells'][0]['settings']['paneRatio'] == 5
    assert found['cells'][1]['settings']['bodyUp'] == '#00aa00'


def test_layout_apply_pushes_cell_settings(monkeypatch):
    from minibt.desk.app import Desk

    class _Feed:
        kind = 'futures'
        api = None

        def available(self):
            return True

        def klines(self, symbol, cycle, length):
            return None

    settings_one = {'bodyUp': '#aa0000', 'paneRatio': 4}
    desk = Desk.__new__(Desk)
    desk.feeds = [_Feed()]
    desk.tabs = {'DCE.pp2701': {'cycle': 60, 'feed': desk.feeds[0]}}
    desk.pushed = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda *a, **k: None
    desk.data_length = lambda: 500
    desk._ensure_realtime_contracts = lambda symbols: []
    desk._push_cell_bars = lambda symbol, info: None
    desk._push_cell_indicators = lambda symbol, info: None
    desk._push_cell0_bars = lambda symbol, info: True
    desk.indicator_payload = lambda symbol: {'type': 'indicator'}
    monkeypatch.setattr('minibt.desk.user_prefs.find_layout',
                        lambda key, scope='realtime': {
                            'key': 'k1', 'name': '布局1', 'cols': 2,
                            'rows': 1, 'cycle': 60,
                            'cells': [
                                {'symbol': 'DCE.l2701', 'indicators': [],
                                 'settings': settings_one},
                                {'symbol': 'DCE.pp2701', 'indicators': [],
                                 'settings': {'bodyUp': '#00aa00'}},
                            ]})
    desk._on_layout_apply({'key': 'k1', 'symbol': 'DCE.pp2701'})
    layouts = [p for p in desk.pushed if p.get('type') == 'layout']
    assert layouts
    assert layouts[-1]['cellSettings'][0] == settings_one
    assert layouts[-1]['cellSettings'][1] == {'bodyUp': '#00aa00'}
