# coding: utf-8
"""画线联动预警：几何计算 + 后端正向/反向穿越 + 删除暂停 + 移动跟随 ✓"""
from __future__ import annotations

import pytest

from minibt.desk import drawing_alerts, drawings, user_prefs
from minibt.desk.app import Desk


def test_drawing_alert_geometry_and_dynamic_cross():
    horizontal = {
        'type': 'HorizontalLine',
        'points': [{'time': None, 'logical': 0, 'price': 100}],
    }
    assert drawing_alerts.drawing_line_price(horizontal, 120, 2) == 100
    trend = {
        'type': 'TrendLine',
        'points': [
            {'time': 60, 'logical': 0, 'price': 100},
            {'time': 120, 'logical': 2, 'price': 120},
        ],
    }
    assert drawing_alerts.drawing_line_price(trend, 120, 2) == pytest.approx(120)
    assert drawing_alerts.drawing_line_price(trend, 90, 1) == pytest.approx(110)
    # TrendLine 只在两点间有效；ExtendedLine 无限延伸；
    assert drawing_alerts.drawing_line_price(trend, 180, 4) is None
    extended = {**trend, 'type': 'ExtendedLine'}
    assert drawing_alerts.drawing_line_price(extended, 180, 4) == pytest.approx(140)
    # TrendRay 只向 p1→p2 方向延伸
    ray = {**trend, 'type': 'TrendRay'}
    assert drawing_alerts.drawing_line_price(ray, 180, 4) == pytest.approx(140)
    assert drawing_alerts.drawing_line_price(ray, 30, -1) is None
    # logical fallback（无 time 时）
    logical_only = {
        'type': 'TrendLine',
        'points': [
            {'time': None, 'logical': 0, 'price': 10},
            {'time': None, 'logical': 4, 'price': 20},
        ],
    }
    assert drawing_alerts.drawing_line_price(logical_only, None, 2) == pytest.approx(15)

    # 动态穿越：画线本身移动时用相对位置判断 ✓
    assert drawing_alerts.dynamic_crossed('上穿', 119, 120, 121, 120)
    assert not drawing_alerts.dynamic_crossed('上穿', 119, 120, 119.5, 120)
    assert drawing_alerts.dynamic_crossed('下穿', 121, 120, 119, 120)
    assert drawing_alerts.dynamic_crossed('穿过', 121, 120, 119, 120)
    # 目标上移：昨收 119 在 120 下方，今收 118 在 121 下方 → 不穿越 ✓
    assert not drawing_alerts.dynamic_crossed('穿过', 119, 120, 118, 121)
    assert drawing_alerts.dynamic_crossed('上穿', None, None, 120.01, 120)


def _desk(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    monkeypatch.setattr(user_prefs, 'ALERTS_FILE', str(tmp_path / 'a.json'))
    monkeypatch.setattr(drawings, 'drawings_file',
                        lambda: str(tmp_path / 'drawings.json'))
    monkeypatch.setattr(drawings, '_CACHE', {})
    monkeypatch.setattr(drawings, '_LOADED', False)
    monkeypatch.setattr(drawings, '_STAMP', None)
    monkeypatch.delenv('MINIBT_DESK_SIM_DB', raising=False)
    desk = Desk(offline=True)
    desk.sent = []
    desk.push = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def test_drawing_alert_follows_line_and_pauses_when_deleted(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    key = 'SHFE.ag2612|60'
    drawing = {
        'id': 'dw-1', 'type': 'TrendLine',
        'points': [
            {'time': 60, 'logical': 0, 'price': 100},
            {'time': 120, 'logical': 2, 'price': 120},
        ],
        'options': {},
    }
    desk._on_save_drawings({'key': key, 'items': [drawing]})
    desk._on_add_alert({
        'symbol': 'SHFE.ag2612', 'kind': 'drawing',
        'drawing_id': 'dw-1', 'drawing_key': key,
        'drawing_type': 'TrendLine', 'drawing_label': '趋势线',
        'cross': '穿过', 'action': 'none', 'qty': 1, 'line': False,
        'page': 'chart:SHFE.ag2612', 'cell': 0,
        'message': '画线预警：趋势线',
    })
    alert = desk.alerts[-1]
    assert alert['kind'] == 'drawing'
    assert alert['drawing_id'] == 'dw-1'
    view = desk._alert_view(alert)
    assert view['drawing_label'] == '趋势线'
    assert '画线 趋势线' in view['condition_summary']
    # 画线在 time=120 处价格 = 120；先 121（不触发），再 118（下穿 120 ✓）
    monkeypatch.setattr(desk, '_alert_drawing_now', lambda item: (120.0, 2))
    prices = [121.0, 118.0]
    monkeypatch.setattr(desk, '_alert_last_price',
                        lambda symbol, item: prices.pop(0) if prices else None)
    desk.check_alerts()
    assert alert['fired'] is False
    desk.sent.clear()
    desk.check_alerts()
    assert alert['fired'] is True
    fired = [patch for patch in desk.sent
             if isinstance(patch, dict)
             and patch.get('type') == 'alert_fired']
    assert fired, desk.sent
    assert fired[0]['drawing_id'] == 'dw-1'
    assert fired[0]['drawing_label'] == '趋势线'
    assert fired[0]['kind'] == 'drawing'
    assert fired[0]['price'] == pytest.approx(120.0)
    assert fired[0]['last'] == pytest.approx(118.0)
    assert alert['price'] == pytest.approx(120.0)
    # 移动画线后重置穿越基准；删除画线自动暂停 ✓
    moved = {**drawing, 'points': [
        {'time': 60, 'logical': 0, 'price': 130},
        {'time': 120, 'logical': 2, 'price': 150},
    ]}
    desk._on_save_drawings({'key': key, 'items': [moved]})
    assert alert['prev'] is None
    assert alert['_prev_target'] is None
    desk._on_save_drawings({'key': key, 'items': []})
    assert alert['paused'] is True
    assert alert['drawing_missing'] is True
    assert desk._alert_view(alert)['drawing_missing'] is True


def test_drawing_alert_resume_clears_prev_and_missing(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    desk._on_add_alert({
        'symbol': 'SHFE.ag2612', 'kind': 'drawing',
        'drawing_id': 'dw-1', 'drawing_key': 'SHFE.ag2612|60',
        'drawing_type': 'HorizontalLine', 'drawing_label': '水平线',
        'cross': '上穿', 'action': 'none', 'qty': 1, 'line': False,
    })
    alert = desk.alerts[-1]
    alert['drawing_missing'] = True
    alert['paused'] = True
    alert['prev'] = 100.0
    alert['_prev_target'] = 99.0
    desk._on_alert_state({'id': alert['id'], 'action': 'resume'})
    assert alert['paused'] is False
    assert alert['drawing_missing'] is False
    assert alert['prev'] is None
    assert alert['_prev_target'] is None
    # 编辑保留 drawing 字段（preserve_kind）
    desk._on_add_alert({
        'id': alert['id'], 'symbol': 'SHFE.ag2612',
        'preserve_kind': 'drawing', 'cross': '下穿',
        'action': 'none', 'qty': 2, 'message': '改一下',
        'line': False,
    })
    assert alert['kind'] == 'drawing'
    assert alert['drawing_id'] == 'dw-1'
    assert alert['cross'] == '下穿'
    assert alert['qty'] == 2

def test_volume_profile_alert_levels_and_alert_fields():
    bars = [
        {'time': 1, 'open': 10, 'high': 12, 'low': 8, 'close': 11,
         'volume': 100},
        {'time': 2, 'open': 11, 'high': 14, 'low': 10, 'close': 10,
         'volume': 200},
        {'time': 3, 'open': 9, 'high': 11, 'low': 7, 'close': 10,
         'volume': 50},
    ]
    drawing = {
        'type': 'VolumeProfile',
        'points': [
            {'time': 1, 'logical': 0, 'price': 10},
            {'time': 3, 'logical': 2, 'price': 11},
        ],
        'options': {'bins': 4, 'valueAreaPercent': 70},
    }
    poc = drawing_alerts.volume_profile_level(drawing, bars, 'poc')
    vah = drawing_alerts.volume_profile_level(drawing, bars, 'vah')
    val = drawing_alerts.volume_profile_level(drawing, bars, 'val')
    assert val <= poc <= vah
    assert vah > val
    assert drawing_alerts.volume_profile_level(
        {**drawing, 'type': 'TrendLine'}, bars, 'poc') is None


def test_drawing_alert_volume_profile_level_persisted(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    desk._on_add_alert({
        'symbol': 'SHFE.ag2612', 'kind': 'drawing',
        'drawing_id': 'vp-1', 'drawing_key': 'SHFE.ag2612|60',
        'drawing_type': 'VolumeProfile', 'drawing_label': '成交量分布',
        'drawing_level': 'vah', 'cross': '穿过', 'action': 'none',
        'qty': 1, 'line': False,
    })
    alert = desk.alerts[-1]
    assert alert['drawing_level'] == 'vah'
    view = desk._alert_view(alert)
    assert view['drawing_level'] == 'vah'
    assert '(VAH)' in view['condition_summary']
