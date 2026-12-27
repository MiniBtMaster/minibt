# -*- coding: utf-8 -*-
"""PI **默认会话**（用户 2026-12-24）

需求：
* 资源管理器（PI 会话列表）右键 → 「设置为默认会话 / 取消默认会话」；
* 这个会话作为 **AI 悬浮窗** 打开时的默认会话；
* **有且只有唯一一个**：设了 B → 再看 A 的右键菜单应显示「设置为默认会话」；
* 初始没设过 → **第一个创建**的会话就是默认；全删光之后 → 剩下的最早那个；
* 之后的默认设置交给用户自己（存 `pi_default_session`，空 = 走兜底）。
"""
from types import SimpleNamespace

import pytest

from minibt.desk import agent
from minibt.desk import user_prefs
from minibt.desk.app import Desk

SESSIONS = [
    # 故意打乱顺序：`updated` 最新的是 s3（列表第一个），但**最早创建**是 s1 ✓
    {'id': 's3', 'title': '第三个', 'created': 300.0, 'updated': 900.0},
    {'id': 's1', 'title': '第一个', 'created': 100.0, 'updated': 150.0},
    {'id': 's2', 'title': '第二个', 'created': 200.0, 'updated': 500.0},
]


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """内存里的一份设置（别碰用户真实 prefs）✓"""
    store = {'values': {}}
    monkeypatch.setattr(user_prefs, 'settings',
                        lambda: dict(store['values']))

    def set_setting(key, value):
        if key in user_prefs.SETTING_KEYS:
            store['values'][key] = value
        return dict(store['values'])

    monkeypatch.setattr(user_prefs, 'set_setting', set_setting)
    store['set_setting'] = set_setting
    yield store
    return


def _desk(rows=None, store=None):
    desk = Desk.__new__(Desk)
    desk.pushed = []
    desk.logs = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda text, level='info': desk.logs.append(
        (level, str(text)))
    desk._pi_pins = lambda: []
    desk._recent_dirs = lambda: []
    duty = rows if rows is not None else [dict(row) for row in SESSIONS]
    return desk, duty


def _patch(monkeypatch, rows):
    monkeypatch.setattr(agent, 'list_sessions',
                        lambda *a, **k: [dict(row) for row in rows])


def test_default_is_earliest_created_when_unset(monkeypatch):
    """没设过 → **最早创建**的会话（不是“最近更新”的那个）✓"""
    desk, rows = _desk()
    _patch(monkeypatch, rows)
    assert desk._pi_default_session(rows) == 's1'


def test_payload_marks_default(monkeypatch):
    desk, rows = _desk()
    _patch(monkeypatch, rows)
    payload = desk._pi_sessions_payload()
    assert payload['type'] == 'pi_sessions'
    assert payload['defaultSession'] == 's1'
    flags = {row['id']: row['default'] for row in payload['items']}
    assert flags == {'s1': True, 's2': False, 's3': False}


def test_set_default_then_unique(monkeypatch, isolated):
    desk, rows = _desk()
    _patch(monkeypatch, rows)
    desk._on_pi_default_session({'id': 's2', 'on': True})
    assert isolated['values']['pi_default_session'] == 's2'
    payload = desk._pi_sessions_payload()
    assert payload['defaultSession'] == 's2'
    assert [row['id'] for row in payload['items'] if row['default']] == ['s2']

    # 再设 s3 → 旧的 s2 自动不再是默认（**唯一** ✓）
    desk._on_pi_default_session({'id': 's3', 'on': True})
    payload = desk._pi_sessions_payload()
    assert payload['defaultSession'] == 's3'
    assert [row['id'] for row in payload['items'] if row['default']] == ['s3']
    assert isolated['values']['pi_default_session'] == 's3'


def test_cancel_default_falls_back_to_earliest(monkeypatch, isolated):
    desk, rows = _desk()
    _patch(monkeypatch, rows)
    desk._on_pi_default_session({'id': 's2', 'on': True})
    desk._on_pi_default_session({'id': 's2', 'on': False})
    assert isolated['values']['pi_default_session'] == ''
    assert desk._pi_sessions_payload()['defaultSession'] == 's1'


def test_default_deleted_falls_back(monkeypatch, isolated):
    """设的默认会话被删了 → 回落到最早创建的 ✓"""
    desk, rows = _desk()
    _patch(monkeypatch, rows)
    desk._on_pi_default_session({'id': 's3', 'on': True})
    # s3 被删
    _patch(monkeypatch, [row for row in rows if row['id'] != 's3'])
    assert desk._pi_default_session() == 's1'


def test_unknown_session_rejected(monkeypatch, isolated):
    desk, rows = _desk()
    _patch(monkeypatch, rows)
    desk._on_pi_default_session({'id': 'nope', 'on': True})
    assert 'pi_default_session' not in isolated['values']
    assert any('会话不存在' in text for _level, text in desk.logs)


def test_empty_sessions_returns_blank(monkeypatch, isolated):
    desk, _rows = _desk()
    _patch(monkeypatch, [])
    assert desk._pi_default_session() == ''


def test_command_registered():
    from minibt.desk import command_table

    assert (command_table.SPECS.get('pi_default_session')
            == '_on_pi_default_session')
    assert 'pi_default_session' in user_prefs.SETTING_KEYS
