# -*- coding: utf-8 -*-
"""压缩失败要说得出**真因** + 自动再试一次（用户 2026-12-25）

现场：上下文 58%（611k/1.0M）、1900+ 条消息，点「立即压缩」只回一句
「没有可压缩的更早对话（消息太少或摘要失败）」——真因被 `return ''` 吞了。
"""
import pytest

from minibt.desk import agent


def _run_with(monkeypatch, replies):
    """把 `chat_once` 换成一串预设回复，返回 (结果, 调用次数)"""
    calls = []

    def fake(config, messages, *args, **kwargs):
        calls.append(kwargs.get('max_tokens'))
        return replies[min(len(calls) - 1, len(replies) - 1)]

    monkeypatch.setattr(agent, 'chat_once', fake)
    return calls


def test_summary_error_is_reported(monkeypatch):
    _run_with(monkeypatch, [{'ok': False, 'error': 'HTTP 400: bad request'}])
    text, error = agent.summarize_messages_ex(
        {'model': 'm'}, [{'role': 'user', 'content': 'hi'}])
    assert text == ''
    assert 'HTTP 400' in error
    assert agent.LAST_SUMMARY_ERROR == error


def test_summary_exception_is_reported(monkeypatch):
    def boom(*args, **kwargs):
        raise TimeoutError('read timeout')

    monkeypatch.setattr(agent, 'chat_once', boom)
    text, error = agent.summarize_messages_ex(
        {'model': 'm'}, [{'role': 'user', 'content': 'hi'}])
    assert text == ''
    assert 'TimeoutError' in error


def test_summary_retries_with_bigger_budget(monkeypatch):
    """第一次「ok 但没内容」（思考模式把 max_tokens 用光）→ 换大 max_tokens 再试 ✓"""
    calls = _run_with(monkeypatch, [
        {'ok': True, 'content': ''},
        {'ok': True, 'content': '摘要：做完了 X'},
    ])
    text, error = agent.summarize_messages_ex(
        {'model': 'm'}, [{'role': 'user', 'content': 'hi'}])
    assert text.startswith('摘要')
    assert error == ''
    assert calls == [800, 2000]
    assert agent.LAST_SUMMARY_ERROR == ''


def test_summary_no_content_reason(monkeypatch):
    _run_with(monkeypatch, [{'ok': True, 'content': ''}])
    text, error = agent.summarize_messages_ex(
        {'model': 'm'}, [{'role': 'user', 'content': 'hi'}])
    assert text == ''
    assert '没有返回摘要' in error


def test_too_few_messages_detail(monkeypatch):
    """消息太少 → 说法里写清「只保留最近 N 条」✓"""
    _run_with(monkeypatch, [{'ok': True, 'content': 'x'}])
    messages = [{'role': 'user', 'content': 'a'}] * 5
    assert agent.compress_messages({'model': 'm'}, messages) is None
    assert '太少' in agent.LAST_SUMMARY_ERROR


def test_compress_session_error_carries_detail(monkeypatch):
    _run_with(monkeypatch, [{'ok': False, 'error': 'HTTP 500 oops'}])
    messages = [{'role': 'user', 'content': f'消息 {index}'}
                for index in range(20)]
    session = {'id': 's1', 'messages': messages, 'options': {}}
    result = agent.compress_session(session, {'model': 'm'})
    assert result['ok'] is False
    assert 'HTTP 500' in str(result['error'])
    assert result['retry'] is True


def test_compress_session_ok_path(monkeypatch):
    _run_with(monkeypatch, [{'ok': True, 'content': '== 摘要 =='}])
    messages = [{'role': 'user', 'content': f'消息 {index}'}
                for index in range(20)]
    session = {'id': 's1', 'messages': messages, 'options': {}}
    monkeypatch.setattr(agent, 'save_session', lambda s: None)
    result = agent.compress_session(session, {'model': 'm'})
    assert result['ok'] is True
    assert len(session['messages']) < len(messages)
    assert '摘要' in str(session['messages'][0].get('content'))
