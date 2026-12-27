# -*- coding: utf-8 -*-
"""压缩完成要有提醒（用户 2026-12-19）

以前：「压缩 → 立即压缩」后端先推 `appended`「正在压缩更早的对话…」，
压完推 `compressed`，但前端 `event()` 里 `compressed` 直接 return ✗
→ 对话里永远挂着那条占位行，看不出压完没有、也没有任何「完成」提示。

现在：
* `_pi_compress_run(..., manual=True)` 的 `compressed` 事件带 `note`
  （「压缩完成：12 条消息 → 1 条（合并 11 条成摘要 · 640 字） ·
   上下文 6,800 tokens · 3.4%」）和 `manual` ✓；
* 手动压缩（`_on_pi_compress` / 本轮里排队的补压）→ desk 不在前台时
  还弹**桌面提醒** ✓；自动压缩（到 60% 自己压）→ 不弹（本轮 done 已提醒过 ✓）。
"""
import threading
import time
import unittest.mock as _mock

from minibt.desk import agent, notify
from minibt.desk.app import Desk


def _desk():
    desk = Desk.__new__(Desk)
    desk.pushed = []
    desk.push = lambda patch: desk.pushed.append(patch)
    return desk


def _wait(desk, kind, timeout=4.0):
    """等后台线程把某类 `pi_event` 推出来 ✓"""
    end = time.time() + timeout
    while time.time() < end:
        rows = [patch for patch in desk.pushed
                if patch.get('type') == 'pi_event'
                and patch.get('event') == kind]
        if rows:
            return rows[-1]
        time.sleep(0.02)
    return None


def _fake_session():
    return {'id': 's1', 'options': {}, 'usage': {},
            'messages': [{'role': 'user', 'content': 'summary'}]}


def _fake_result():
    return {'ok': True, 'session': _fake_session(), 'dropped': 11,
            'before': 12, 'after': 1, 'compression_id': 'c1',
            'checkpoint': {}}


def _bare(desk):
    desk._pi_session_payload = lambda session: {
        'id': 's1', 'context': 6800, 'window': 200000,
        'percent': 3.4, 'contextSource': 'usage', 'usage': {}}
    desk._push_pi_sessions = lambda: None
    return desk


def test_manual_compress_event_carries_note():
    """手动压缩 → compressed 事件带「压缩完成：…」+ manual=True ✓"""
    desk = _bare(_desk())
    with _mock.patch.object(agent, 'compress_session',
                            lambda *a, **k: _fake_result()), \
         _mock.patch.object(agent, 'load_session',
                            lambda *a, **k: _fake_session()):
        desk._pi_compress_run('s1', _fake_session(), {'model': 'm'},
                              manual=True)
        compressed = _wait(desk, 'compressed')
    assert compressed is not None
    assert compressed['manual'] is True
    assert compressed['note'].startswith('压缩完成：')
    assert '12 条消息 → 1 条' in compressed['note']
    assert '合并 11 条成摘要' in compressed['note']
    assert '3.4%' in compressed['note']
    assert compressed['before'] == 12 and compressed['after'] == 1


def test_auto_compress_event_is_not_manual():
    """自动压缩（默认 manual=False）→ 不弹桌面提醒（本轮 done 已经提醒过 ✓）"""
    desk = _bare(_desk())
    with _mock.patch.object(agent, 'compress_session',
                            lambda *a, **k: _fake_result()), \
         _mock.patch.object(agent, 'load_session',
                            lambda *a, **k: _fake_session()):
        desk._pi_compress_run('s1', _fake_session(), {'model': 'm'})
        compressed = _wait(desk, 'compressed')
    assert compressed is not None
    assert compressed['manual'] is False
    assert compressed['note'].startswith('压缩完成：')


def test_on_pi_compress_marks_manual():
    """「立即压缩」按钮 / `/compress` → manual=True ✓"""
    desk = _desk()
    calls = []
    desk._pi_compress_run = lambda *a, **k: calls.append((a, k))
    desk._pi_budget_reason = lambda: ''
    with _mock.patch.object(agent, 'load_session',
                            lambda *a, **k: _fake_session()):
        desk._on_pi_compress({'id': 's1'})
    assert calls, '没有开压缩'
    assert calls[0][1].get('manual') is True


def test_queued_compress_flush_marks_manual():
    """本轮跑完补压（点「立即压缩」时还在跑）→ 也算手动 → 压完要提醒 ✓"""
    desk = _desk()
    calls = []
    desk._pi_compress_run = lambda *a, **k: calls.append((a, k))
    desk._pi_compress_state()['s1'] = 'queued'
    with _mock.patch.object(agent, 'load_session',
                            lambda *a, **k: _fake_session()):
        desk.flush_pi_queue('s1')
    assert calls, '没有补压'
    assert calls[0][1].get('manual') is True


def test_notify_payload_for_manual_compress():
    """手动压缩完成 → 桌面提醒内容「压缩完成」✓"""
    payload = notify.task_notice_payload({
        'type': 'pi_event', 'id': 's1', 'event': 'compressed',
        'manual': True, 'note': '压缩完成：12 条消息 → 1 条 · 3.4%'})
    assert payload is not None
    assert payload['status'] == '压缩完成'
    assert payload['level'] == 'done'
    assert payload['detail'].startswith('压缩完成')
    assert payload['title'] == 'PI 助手'
    assert payload['id'] == 's1'


def test_notify_payload_skips_auto_compress():
    """自动压缩不弹提醒（不然一轮回答会提醒两次 ✗）"""
    assert notify.task_notice_payload({
        'type': 'pi_event', 'id': 's1', 'event': 'compressed',
        'auto': True, 'percent': 2.0}) is None
    assert notify.task_notice_payload({
        'type': 'pi_event', 'id': 's1', 'event': 'compressed',
        'percent': 2.0}) is None


def test_compress_thread_clears_state_after_manual():
    """压完（含失败）要把 running 状态清掉，不能卡在「压缩中」✓"""
    desk = _bare(_desk())
    desk._pi_compress_state()['s1'] = 'running'
    with _mock.patch.object(agent, 'compress_session',
                            lambda *a, **k: _fake_result()), \
         _mock.patch.object(agent, 'load_session',
                            lambda *a, **k: _fake_session()):
        desk._pi_compress_run('s1', _fake_session(), {'model': 'm'},
                              manual=True)
        assert _wait(desk, 'compressed') is not None
    end = time.time() + 3.0
    while time.time() < end and desk._pi_compress_state().get('s1'):
        time.sleep(0.02)
    assert desk._pi_compress_state().get('s1') is None
    assert threading.active_count() >= 1
