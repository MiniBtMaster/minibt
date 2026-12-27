# coding: utf-8
"""O8 画线事件统计（触碰 / 距离 / 突破后涨跌幅）+ MCP desk_drawings stats ✓"""
from __future__ import annotations

import json

from minibt.desk import drawing_alerts as da
from minibt.desk import drawings, tools, user_prefs
from minibt.desk.app import Desk


def _bars():
    out = []
    closes = [99, 101, 102, 103, 104, 105, 106, 107]
    for i, close in enumerate(closes):
        out.append({
            'time': 60 * (i + 1), 'open': close - 1, 'close': close,
            'high': 101 if i == 0 else close + 0.5,
            'low': close - 2 if i == 0 else close - 1,
            'volume': 300 if i == 1 else 100,
        })
    return out


def test_event_stats_pure():
    drawing = {
        'type': 'HorizontalLine',
        'points': [{'time': None, 'logical': 0, 'price': 100}],
    }
    stats = da.event_stats(drawing, _bars())
    assert stats is not None
    assert stats['linePrice'] == 100
    assert stats['lastPrice'] == 107
    assert stats['distance'] == 7
    assert abs(stats['distancePct'] - 7.0) < 1e-6
    assert stats['touchCount'] >= 2
    assert stats['breakoutCount'] == 1
    assert stats['upBreakouts'] == 1 and stats['downBreakouts'] == 0
    assert stats['followThrough5'] is not None
    assert '触碰' in stats['summary'] and '突破' in stats['summary']
    # 趋势线插值 ✓
    trend = {
        'type': 'TrendLine',
        'points': [
            {'time': None, 'logical': 0, 'price': 100},
            {'time': None, 'logical': 2, 'price': 120},
        ],
    }
    st = da.event_stats(trend, _bars())
    assert st is not None
    assert abs(st['linePrice'] - (100 + 20 * 3.5)) < 1e-6
    assert da.event_stats(drawing, []) is None


def test_desk_drawings_stats_action(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    monkeypatch.setattr(drawings, 'drawings_file',
                        lambda: str(tmp_path / 'drawings.json'))
    monkeypatch.setattr(drawings, '_CACHE', {})
    monkeypatch.setattr(drawings, '_LOADED', False)
    monkeypatch.setattr(drawings, '_STAMP', None)
    desk = Desk(offline=True)
    desk.sent = []
    desk.push = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    key = 'SHFE.ag2612:60'
    monkeypatch.setattr(drawings, 'all_drawings', lambda: {
        key: [{
            'id': 'dw-stats', 'type': 'HorizontalLine',
            'points': [{'time': None, 'logical': 0, 'price': 100}],
            'options': {},
        }],
    })
    monkeypatch.setattr(desk, '_alert_drawing_bars', lambda alert: _bars())
    raw = tools.call('desk_drawings', {
        'action': 'stats', 'symbol': 'SHFE.ag2612',
    }, desk)
    import json
    data = json.loads(raw) if isinstance(raw, str) else raw
    assert data.get('ok') is True
    item = data['drawings'][key][0]
    assert item['stats']['touchCount'] >= 2
    assert item['stats']['breakoutCount'] == 1
    assert 'summary' in item['stats']
    # 普通 list 不带 stats ✓
    monkeypatch.setattr(tools, '_current_symbol', lambda desk: 'SHFE.ag2612')
    raw2 = tools.call('desk_drawings', {'action': 'list'}, desk)
    data2 = json.loads(raw2) if isinstance(raw2, str) else raw2
    assert 'stats' not in data2['drawings'][key][0]


def test_a5_drawing_touch_and_breakout_alert_conditions(tmp_path, monkeypatch):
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
    key = 'SHFE.ag2612|60'
    drawings.save(key, [{
        'id': 'dw-touch', 'type': 'HorizontalLine',
        'points': [{'time': None, 'logical': 0, 'price': 100}],
        'options': {},
    }])
    monkeypatch.setattr(desk, '_alert_drawing_bars', lambda alert: _bars())
    monkeypatch.setattr(desk, '_alert_last_price', lambda symbol, alert: 105.0)
    monkeypatch.setattr(desk, '_alert_drawing_now', lambda alert: (480, 7))
    monkeypatch.setattr(desk, '_alert_drawing_price',
                        lambda alert, now_time=None, now_logical=None: 100.0)
    alert = {'kind': 'drawing', 'symbol': 'SHFE.ag2612', 'drawing_key': key,
             'drawing_id': 'dw-touch', 'drawing_condition': 'touch',
             'touch_count': 1, 'cross': '穿过'}
    hit1, last = desk._alert_condition_hit(alert, alert)
    assert hit1 is True and last == 105.0
    # 同一批 K 线没有新增触碰 → 不重复命中 ✓
    hit2, _ = desk._alert_condition_hit(alert, alert)
    assert hit2 is False
    # 突破条件 ✓
    breakout = {'kind': 'drawing', 'symbol': 'SHFE.ag2612',
                'drawing_key': key, 'drawing_id': 'dw-touch',
                'drawing_condition': 'breakout', 'cross': '穿过'}
    hit3, _ = desk._alert_condition_hit(breakout, breakout)
    assert hit3 is True
    hit4, _ = desk._alert_condition_hit(breakout, breakout)
    assert hit4 is False
    assert '触碰 1 次' in desk._alert_condition_text(alert)
    assert '突破' in desk._alert_condition_text(breakout)


def test_item14_breakout_move_condition_and_template(tmp_path, monkeypatch):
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
    key = 'SHFE.ag2612|60'
    drawings.save(key, [{
        'id': 'dw-move', 'type': 'HorizontalLine',
        'points': [{'time': None, 'logical': 0, 'price': 100}],
        'options': {},
    }])
    monkeypatch.setattr(desk, '_alert_drawing_bars', lambda alert: _bars())
    monkeypatch.setattr(desk, '_alert_last_price', lambda symbol, alert: 105.0)
    monkeypatch.setattr(desk, '_alert_drawing_now', lambda alert: (480, 7))
    monkeypatch.setattr(desk, '_alert_drawing_price',
                        lambda alert, now_time=None, now_logical=None: 100.0)
    alert = {'kind': 'drawing', 'symbol': 'SHFE.ag2612',
             'drawing_key': key, 'drawing_id': 'dw-move',
             'drawing_condition': 'breakout_move',
             'breakout_horizon': 5, 'breakout_min_pct': 1,
             'cross': '穿过'}
    hit, last = desk._alert_condition_hit(alert, alert)
    assert hit is True and last == 105.0
    # 同一批数据不重复触发 ✓
    hit2, _ = desk._alert_condition_hit(alert, alert)
    assert hit2 is False
    text = desk._alert_condition_text(alert)
    assert '突破后 5 根' in text and '1%' in text
    # MCP desk_drawings stats 固定模板 ✓
    raw = tools.call('desk_drawings', {
        'action': 'stats', 'symbol': 'SHFE.ag2612',
    }, desk)
    data = json.loads(raw) if isinstance(raw, str) else raw
    assert data['ok'] is True
    assert '## 画线事件统计摘要' in data['template']
    assert '水平线' in data['template'] or 'HorizontalLine' in data['template']
