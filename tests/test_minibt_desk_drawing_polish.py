# coding: utf-8
"""画线打磨：默认样式设置持久化、保存广播跨页同步、外部文件刷新 ✓"""
from __future__ import annotations

import json
import os

from minibt.desk import drawings
from minibt.desk import user_prefs
from minibt.desk.app import Desk


def _line(name: str = 'TrendLine'):
    return {
        'type': name,
        'points': [{'time': 1, 'logical': 0, 'price': 10}],
        'options': {'lineColor': '#2962FF'},
    }


def test_drawing_defaults_setting_persisted_and_reset(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    value = {'lineColor': '#abcdef', 'lineStyle': 2, 'width': 6}
    values = user_prefs.set_setting('drawing_defaults', value)
    assert values['drawing_defaults'] == value
    assert user_prefs.settings()['drawing_defaults'] == value
    # chart_reset 也恢复画线默认样式 ✓
    user_prefs.reset_chart_settings()
    assert 'drawing_defaults' not in user_prefs.settings()


def test_save_drawings_broadcasts_to_all_pages(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    monkeypatch.setattr(drawings, 'drawings_file',
                        lambda: str(tmp_path / 'drawings.json'))
    monkeypatch.setattr(drawings, '_CACHE', {})
    monkeypatch.setattr(drawings, '_LOADED', False)
    monkeypatch.setattr(drawings, '_STAMP', None)
    desk = Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk._on_save_drawings({
        'key': 'SHFE.ag2612|60', 'items': [_line()],
    })
    pushed = [row for row in desk.sent
              if isinstance(row, str) and '"type":"drawings"' in row]
    assert pushed, desk.sent
    payload = json.loads(pushed[-1][
        pushed[-1].index('(') + 1:pushed[-1].rindex(')')])
    assert payload['key'] == 'SHFE.ag2612|60'
    assert payload['items'][0]['type'] == 'TrendLine'
    # 清空同样广播空列表（其它窗口 / 页面一起清）✓
    desk._on_save_drawings({'key': 'SHFE.ag2612|60', 'items': []})
    pushed = [row for row in desk.sent
              if isinstance(row, str) and '"type":"drawings"' in row]
    payload = json.loads(pushed[-1][
        pushed[-1].index('(') + 1:pushed[-1].rindex(')')])
    assert payload['items'] == []


def test_drawings_file_external_change_reloaded(tmp_path, monkeypatch):
    target = tmp_path / 'drawings.json'
    monkeypatch.setattr(drawings, 'drawings_file', lambda: str(target))
    monkeypatch.setattr(drawings, '_CACHE', {})
    monkeypatch.setattr(drawings, '_LOADED', False)
    monkeypatch.setattr(drawings, '_STAMP', None)
    drawings.save('A|60', [_line('TrendLine')])
    assert drawings.get('A|60')[0]['type'] == 'TrendLine'
    # 模拟另一个窗口 / 进程写盘
    target.write_text(json.dumps({
        'A|60': [_line('Box')],
    }, ensure_ascii=False), encoding='utf-8')
    info = os.stat(target)
    os.utime(target, ns=(info.st_atime_ns, info.st_mtime_ns + 1_000_000))
    assert drawings.get('A|60')[0]['type'] == 'Box'


def test_drawing_id_and_layout_sync_fields_persist(tmp_path, monkeypatch):
    target = tmp_path / 'drawings.json'
    monkeypatch.setattr(drawings, 'drawings_file', lambda: str(target))
    monkeypatch.setattr(drawings, '_CACHE', {})
    monkeypatch.setattr(drawings, '_LOADED', False)
    monkeypatch.setattr(drawings, '_STAMP', None)
    item = {**_line(), 'id': 'dw-abc', 'sync': 'layout',
            'options': {'lineColor': '#fff',
                        'visibility': {'minutes': {'enabled': True,
                                                    'from': 5, 'to': 30}}}}
    drawings.save('A|60', [item])
    stored = drawings.get('A|60')[0]
    assert stored['id'] == 'dw-abc'
    assert stored['sync'] == 'layout'
    assert stored['options']['visibility']['minutes']['from'] == 5

def test_book_payload_exposes_contract_metadata(tmp_path, monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    desk = Desk(offline=True)
    desk.log_to_stdout = False
    desk.log_to_ui = False
    quote = SimpleNamespace(
        price_tick=0.5, volume_multiple=10.0, margin_rate=0.12,
        ask_price1=101.0, ask_volume1=2, bid_price1=100.0, bid_volume1=3,
        last_price=100.5, pre_settlement=100.0,
    )
    feed = SimpleNamespace(spec=lambda symbol: quote, api=None)
    payload = desk.book_payload('SHFE.ag2612', feed, ticks=False, levels=1)
    assert payload['price_tick'] == 0.5
    assert payload['volume_multiple'] == 10.0
    assert payload['margin_rate'] == 0.12

def test_drawing_tool_defaults_setting_persisted_and_reset(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    value = {'TrendLine': {'lineColor': '#ff0000', 'width': 7}}
    values = user_prefs.set_setting('drawing_tool_defaults', value)
    assert values['drawing_tool_defaults'] == value
    assert user_prefs.settings()['drawing_tool_defaults'] == value
    user_prefs.reset_chart_settings()
    assert 'drawing_tool_defaults' not in user_prefs.settings()
