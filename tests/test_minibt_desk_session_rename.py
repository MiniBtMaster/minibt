# -*- coding: utf-8 -*-
"""会话重命名不许被「内存快照」盖回去 ✓

用户 2026-12-19：在 PI 会话列表里改了一个会话的名字，下次打开 desk
又变回改名前的标题（磁盘上连 `name` 都没有）。
根因：改名时正有一个 `AgentRun`（或一次压缩）握着同一份会话的内存快照，
它下一轮 `save_session()` 把**旧标题**整份写回磁盘 ✗

这里锁住三件事：
1. `rename_session()` 落盘 title + name，并同步正在跑的 run 那份快照；
2. `keep_disk_title()` 让「旧快照」写盘前向磁盘对齐标题；
3. 自动起标题那条路（空 / 「新会话」）不受影响 ✓
"""
from __future__ import annotations

import json
import os

import pytest

from minibt.desk import agent
from minibt.desk.app import Desk


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, 'SESSIONS_DIR', str(tmp_path / 'sessions'))
    return tmp_path / 'sessions'


def _disk(session_id: str) -> dict:
    path = os.path.join(str(agent.SESSIONS_DIR), f'{session_id}.json')
    return json.load(open(path, encoding='utf-8'))


def test_rename_writes_title_and_name(store):
    session = agent.create_session(str(store), title='旧标题')
    agent.rename_session(session['id'], '新标题')

    disk = _disk(session['id'])
    assert disk['title'] == '新标题'
    assert disk['name'] == '新标题'
    assert agent.list_sessions()[0]['title'] == '新标题'


def test_rename_syncs_running_snapshot(store):
    """正在跑的 run 手里那份快照也要改掉（否则它下一轮 save 又写回旧标题）"""
    session = agent.create_session(str(store), title='旧标题')

    class FakeRun:
        def __init__(self, snapshot):
            self.session = snapshot
            self.session_id = snapshot['id']

    snapshot = agent.load_session(session['id'])
    run = FakeRun(snapshot)
    agent.register(run)
    try:
        agent.rename_session(session['id'], '新标题')
        assert snapshot['title'] == '新标题'
    finally:
        agent.unregister(session['id'])


def test_stale_snapshot_cannot_overwrite_title(store):
    """旧快照直接写盘：标题必须跟着磁盘走 ✓"""
    session = agent.create_session(str(store), title='旧标题')
    snapshot = agent.load_session(session['id'])      # 改名前拿到的快照

    agent.rename_session(session['id'], '新标题')

    snapshot['messages'] = [{'role': 'user', 'content': 'hi'}]
    snapshot['title'] = '旧标题'                       # 快照里还是旧标题
    agent.keep_disk_title(snapshot)
    agent.save_session(snapshot)

    disk = _disk(session['id'])
    assert disk['title'] == '新标题'
    assert disk['name'] == '新标题'
    assert disk['messages'][-1]['content'] == 'hi'    # 消息照常写进去 ✓


def test_auto_title_still_works(store):
    """占位标题（空 / 「新会话」）时自动起标题不被挡住 ✓"""
    session = agent.create_session(str(store), title='')
    assert _disk(session['id'])['title'] == '新会话'

    snapshot = agent.load_session(session['id'])
    agent.rename_session(session['id'], '新会话')      # 还是占位

    snapshot['title'] = '第一句话自动起的标题'
    agent.keep_disk_title(snapshot)
    assert snapshot['title'] == '第一句话自动起的标题'


def test_rename_missing_session_returns_none_and_toasts(store):
    """会话不存在 → 不静默（界面以前什么都不发生 ✗）"""
    assert agent.rename_session('nosuchid', '随便') is None

    events: list[dict] = []

    class FakeDesk:
        def push(self, patch):
            events.append(patch)

        _push_pi_sessions = Desk._push_pi_sessions
        _pi_sessions_payload = Desk._pi_sessions_payload
        _pi_default_session = Desk._pi_default_session
        _pi_pins = Desk._pi_pins
        _recent_dirs = Desk._recent_dirs
        explorer_root = lambda self: str(store)          # noqa: E731

    Desk._on_pi_rename(FakeDesk(), {'id': 'nosuchid', 'title': '随便'})
    kinds = [str(item.get('type') or '') for item in events]
    assert any(kind in ('toast', 'patch') for kind in kinds) or \
        any('toast' in json.dumps(item, ensure_ascii=False) for item in events)
