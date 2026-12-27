"""布局页面命名 + 关闭时覆盖原布局（本地 / 实时）✓"""
from __future__ import annotations

import os

os.environ.setdefault('MINIBT_DESK_NO_INDEX', '1')


def _desk(tmp_path, monkeypatch):
    from minibt.desk import local_data, user_prefs
    from minibt.desk.app import Desk

    monkeypatch.setattr(user_prefs, 'PREFS_FILE',
                        str(tmp_path / 'prefs.json'))
    monkeypatch.setattr(local_data, 'STATE_FILE',
                        str(tmp_path / 'state.json'))
    monkeypatch.setenv('MINIBT_DESK_SIM_DB', str(tmp_path / 'sim.sqlite3'))
    desk = Desk(offline=True)
    desk.sent = []
    desk.push = desk.sent.append
    desk.push_log = lambda *a, **k: None
    desk._booted = True
    desk._active_local_page = 'local:1'
    return desk, user_prefs


def _named(desk):
    return [p for p in desk.sent
            if isinstance(p, dict) and p.get('type') == 'layout_named']


def test_local_layout_save_pushes_layout_named(tmp_path, monkeypatch):
    desk, up = _desk(tmp_path, monkeypatch)
    desk._on_layout_save({
        'local': True, 'name': '九宫格布局', 'cols': 1, 'rows': 1,
        'cycle': 60, 'page': 'local:1', 'symbol': 'l2609_60',
        'cells': [{'symbol': 'l2609_60', 'indicators': []}],
    })
    record = up.layouts()[0]
    named = _named(desk)
    assert named and named[-1]['local'] is True
    assert named[-1]['page'] == 'local:1'
    assert named[-1]['name'] == '九宫格布局'
    assert named[-1]['key'] == record['key']


def test_local_layout_apply_pushes_layout_named(tmp_path, monkeypatch):
    desk, up = _desk(tmp_path, monkeypatch)
    desk._on_local_load({'name': 'l2609_60', 'cell': 0})
    record = up.save_layout('本地布局X', 1, 1, 60, [
        {'symbol': 'l2609_60', 'indicators': []}], scope='local')
    desk.sent.clear()
    desk._on_layout_apply({'local': True, 'key': record['key'],
                           'page': 'local:1'})
    named = _named(desk)
    assert named and named[-1]['name'] == '本地布局X'
    assert named[-1]['page'] == 'local:1'


def test_realtime_layout_save_pushes_layout_named_and_silent_overwrites(
        tmp_path, monkeypatch):
    desk, up = _desk(tmp_path, monkeypatch)
    desk.tabs['SHFE.rb2610'] = {'cycle': 60, 'layout': {
        'cols': 2, 'rows': 1,
        'symbols': ['SHFE.rb2610', 'DCE.pp2701'],
        'cells': [{'symbol': 'SHFE.rb2610', 'indicators': []},
                  {'symbol': 'DCE.pp2701', 'indicators': []}],
    }}
    original = up.save_layout('我的布局', 2, 1, 60, [
        {'symbol': 'SHFE.rb2610', 'indicators': []},
        {'symbol': 'DCE.pp2701', 'indicators': []}],
        key='custom-key', scope='realtime')
    desk._on_layout_save({
        'symbol': 'SHFE.rb2610', 'page': 'other-page',
        'name': '我的布局', 'cols': 2, 'rows': 1, 'cycle': 60,
        'cells': [{'symbol': 'SHFE.rb2610', 'indicators': []},
                  {'symbol': 'LIVE.new', 'indicators': []}],
    })
    named = _named(desk)
    assert named and named[-1]['page'] == 'other-page'
    assert named[-1]['name'] == '我的布局'

    # 关闭时静默覆盖：按 key 更新原布局、不推送 UI 补丁 ✓
    desk.sent.clear()
    desk._on_layout_save({
        'symbol': 'SHFE.rb2610', 'page': 'other-page',
        'name': '我的布局', 'key': original['key'],
        'cols': 2, 'rows': 1, 'cycle': 60, '_silent': True,
        'cells': [{'symbol': 'SHFE.rb2610', 'indicators': []},
                  {'symbol': 'CLOSED.contract', 'indicators': []}],
    })
    assert desk.sent == []
    found = up.find_layout(original['key'], scope='realtime')
    assert found is not None
    assert found['cells'][1]['symbol'] == 'CLOSED.contract'
