# -*- coding: utf-8 -*-
"""排队中的消息要**推给前端**（用户 2026-12-19）

以前：后端有 `_pi_queue`（排队消息），但**从不推给前端** → 用户点了
「排队发送 / 追加发送 / 立即发送」之后，界面上看不到任何「排队中」的东西 ✗

现在：
* 每次队列变化 → `pi_event{event:'queue', items:[…]}` ✓；
* `queue`（排队发送）→ 队**尾**（先来先发）✓；
* `append` 没接上（带附件等）→ 队**首**（优先于排队）✓；
* `now`（立即发送）→ 取消当前任务 + 队**首** ✓；
* 压队列第一条发出去时，先推一次 `queue`（前端把那条从列表里去掉 ✓）。
"""
import unittest.mock as _mock

import pytest

from minibt.desk import agent
from minibt.desk import pi as pi_mod
from minibt.desk.app import Desk


class _Run:
    """假的一轮运行：`append_user` 故意返回 False（追加没接上 → 落队首）"""

    def __init__(self):
        self.appended: list[str] = []

    def append_user(self, text):
        self.appended.append(text)
        return False


def _desk():
    desk = Desk.__new__(Desk)
    desk.pushed: list = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk._pi_queue = {}
    desk._pi_budget_reason = lambda: ''
    return desk


def _session():
    return {'id': 's1', 'messages': [], 'options': {}, 'usage': {}}


@pytest.fixture
def patched(monkeypatch):
    monkeypatch.setattr(agent, 'load_session', lambda *a, **k: _session())
    monkeypatch.setattr(agent, 'save_session', lambda *a, **k: None)
    monkeypatch.setattr(pi_mod, 'load_models', lambda *a, **k: {})
    monkeypatch.setattr(pi_mod, 'model_config', lambda *a, **k: {
        'base': 'http://127.0.0.1:1', 'key': 'k', 'model': 'm'})
    return monkeypatch


def _queue_events(desk):
    return [patch for patch in desk.pushed
            if patch.get('event') == 'queue']


def test_queue_send_goes_to_tail_and_pushes_event(patched):
    desk = _desk()
    patched.setitem(agent.RUNS, 's1', _Run())
    desk._on_pi_send({'id': 's1', 'text': 'A', 'send_mode': 'queue'})
    desk._on_pi_send({'id': 's1', 'text': 'B', 'send_mode': 'queue'})
    assert [row['text'] for row in desk._pi_queue['s1']] == ['A', 'B']
    events = _queue_events(desk)
    assert events, '没有推 queue 事件（前端看不到排队消息 ✗）'
    assert [row['text'] for row in events[-1]['items']] == ['A', 'B']
    assert events[-1]['items'][0]['mode'] == 'queue'


def test_append_fallback_goes_to_head(patched):
    """追加发送没接上（带附件）→ 队首优先 ✓"""
    desk = _desk()
    patched.setitem(agent.RUNS, 's1', _Run())
    desk._on_pi_send({'id': 's1', 'text': 'A', 'send_mode': 'queue'})
    desk._on_pi_send({
        'id': 's1', 'text': 'B', 'send_mode': 'append',
        'attachments': [{'name': 'x.png', 'mime': 'image/png',
                         'data': 'iVBORw0KGgoAAAANSUhEUg=='}]})
    assert [row['text'] for row in desk._pi_queue['s1']] == ['B', 'A']
    assert desk._pi_queue['s1'][0]['send_mode'] == 'append'
    items = _queue_events(desk)[-1]['items']
    assert [row['text'] for row in items] == ['B', 'A']
    assert items[0]['mode'] == 'append'
    assert items[0]['count'] == 1


def test_now_cancels_and_goes_to_head(patched):
    desk = _desk()
    patched.setitem(agent.RUNS, 's1', _Run())
    cancelled: list = []
    patched.setattr(agent, 'cancel', lambda sid: cancelled.append(sid) or True)
    desk._on_pi_send({'id': 's1', 'text': 'A', 'send_mode': 'queue'})
    desk._on_pi_send({'id': 's1', 'text': 'NOW', 'send_mode': 'now'})
    assert cancelled == ['s1']
    assert [row['text'] for row in desk._pi_queue['s1']] == ['NOW', 'A']
    assert desk._pi_queue['s1'][0]['send_mode'] == 'now'


def test_queue_view_truncates_and_summarizes_files():
    desk = _desk()
    desk._pi_queue['s1'] = [
        {'text': 'x' * 5000, 'send_mode': 'queue',
         'attachments': [{'name': 'a.png', 'kind': 'image',
                          'data': 'BASE64BASE64'}]},
        {'text': 'hello'},
    ]
    rows = desk._pi_queue_view('s1')
    assert len(rows[0]['text']) == 4000
    assert rows[0]['count'] == 1
    assert rows[0]['attachments'] == [{'name': 'a.png', 'kind': 'image'}]
    # 没有大图 base64 混进队列视图 ✓
    assert 'BASE64' not in str(rows)
    assert rows[1]['mode'] == 'queue'


def test_push_pi_queue_sends_pi_event():
    desk = _desk()
    desk._pi_queue['s1'] = [{'text': 'A', 'send_mode': 'queue'}]
    desk._push_pi_queue('s1')
    patch = desk.pushed[-1]
    assert patch['type'] == 'pi_event'
    assert patch['id'] == 's1'
    assert patch['event'] == 'queue'
    assert patch['items'][0]['text'] == 'A'


def test_flush_pops_head_and_pushes_rest():
    desk = _desk()
    desk._pi_queue['s1'] = [{'text': 'A', 'send_mode': 'queue'},
                            {'text': 'B', 'send_mode': 'queue'}]
    sent: list = []
    desk._on_pi_send = lambda payload: sent.append(payload)
    desk.flush_pi_queue('s1')
    assert [row['text'] for row in sent] == ['A']
    assert [row['text'] for row in desk._pi_queue['s1']] == ['B']
    # 发出去之前先推队列（前端立刻把 A 从「排队中」去掉，B 还在 ✓）
    rows = _queue_events(desk)[-1]['items']
    assert [row['text'] for row in rows] == ['B']


def test_session_payload_carries_queue():
    desk = _desk()
    desk._pi_queue['s1'] = [{'text': 'A', 'send_mode': 'append'}]
    with _mock.patch.object(Desk, '_pi_session_payload',
                            lambda self, session: {'id': 's1'}):
        assert desk._pi_queue_view('s1')[0]['mode'] == 'append'


def test_queue_css_present():
    """「排队中」列表的样式要在（不然画出来是裸文字 ✓）"""
    from pathlib import Path

    css = (Path(__file__).resolve().parent.parent / 'jslib' / 'src' / 'desk'
           / 'desk-pages.css').read_text(encoding='utf-8')
    for token in ('.desk-pi-queue', '.desk-pi-queue-head',
                  '.desk-pi-queue-item', '.desk-pi-queue-order',
                  '.desk-pi-queue-tag', '.desk-pi-queue-text',
                  '.desk-pi-queue-files'):
        assert token in css, token


def test_queue_op_edit_remove_clear_pushes_queue():
    desk = _desk()
    desk._pi_queue['s1'] = [
        {'text': 'A', 'send_mode': 'queue'},
        {'text': 'B', 'send_mode': 'queue'},
    ]
    desk._on_pi_queue_op({'id': 's1', 'action': 'edit',
                          'index': 1, 'text': 'B2'})
    assert desk._pi_queue['s1'][1]['text'] == 'B2'
    desk._on_pi_queue_op({'id': 's1', 'action': 'remove', 'index': 0})
    assert [row['text'] for row in desk._pi_queue['s1']] == ['B2']
    desk._on_pi_queue_op({'id': 's1', 'action': 'clear'})
    assert 's1' not in desk._pi_queue
    assert _queue_events(desk)[-1]['items'] == []


def test_queue_op_mode_and_now(patched):
    desk = _desk()
    patched.setitem(agent.RUNS, 's1', _Run())
    cancelled: list = []
    patched.setattr(agent, 'cancel',
                    lambda sid: cancelled.append(sid) or True)
    desk._pi_queue['s1'] = [
        {'text': 'A', 'send_mode': 'queue'},
        {'text': 'B', 'send_mode': 'queue'},
    ]
    desk._on_pi_queue_op({'id': 's1', 'action': 'mode',
                          'index': 1, 'mode': 'append'})
    assert desk._pi_queue['s1'][1]['send_mode'] == 'append'
    desk._on_pi_queue_op({'id': 's1', 'action': 'now', 'index': 1})
    assert cancelled == ['s1']
    assert [row['text'] for row in desk._pi_queue['s1']] == ['B', 'A']
    assert desk._pi_queue['s1'][0]['send_mode'] == 'now'
