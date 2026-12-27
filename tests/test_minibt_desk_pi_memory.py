"""PI 内存泄漏修复：长任务 / 多会话时事件缓冲与 UI DOM 不再无限增长 ✓"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


class _Recorder:
    _record_pi_event = None
    _clear_pi_events = None
    PI_EVENT_KEEP = 5
    PI_EVENT_MAX_SESSIONS = 3
    PI_EVENT_TEXT_LIMIT = 100


def _recorder():
    from minibt.desk.app import Desk
    desk = _Recorder()
    desk._record_pi_event = Desk._record_pi_event.__get__(desk, _Recorder)
    desk._clear_pi_events = Desk._clear_pi_events.__get__(desk, _Recorder)
    return desk


def test_pi_event_buffer_truncates_large_text():
    desk = _recorder()
    desk._record_pi_event({
        'type': 'pi_event', 'id': 's1', 'event': 'tool_result',
        'text': 'x' * 10000, 'error': 'e' * 10000,
    })
    row = desk._pi_events['s1'][-1]
    assert len(row['text']) == 101
    assert row['text'].endswith('…')
    assert len(row['error']) == 101


def test_pi_event_buffer_caps_per_session_and_session_count():
    desk = _recorder()
    for index in range(20):
        desk._record_pi_event({
            'type': 'pi_event', 'id': 's1', 'event': 'delta',
            'text': str(index),
        })
    assert len(desk._pi_events['s1']) == 5
    assert [row['text'] for row in desk._pi_events['s1']] == [
        '15', '16', '17', '18', '19']

    for session in ('s2', 's3', 's4', 's5'):
        desk._record_pi_event({
            'type': 'pi_event', 'id': session, 'event': 'delta',
            'text': session,
        })
    # 最多保留 3 个会话缓冲，旧会话被淘汰
    assert len(desk._pi_events) == 3
    assert 's1' not in desk._pi_events
    assert set(desk._pi_events) == {'s3', 's4', 's5'}


def test_clear_pi_events_removes_bucket_and_queue():
    desk = _recorder()
    desk._pi_events = {'s1': [1], 's2': [2]}
    desk._pi_queue = {'s1': [{'text': 'x'}]}
    desk._clear_pi_events('s1')
    assert set(desk._pi_events) == {'s2'}
    assert 's1' not in desk._pi_queue
