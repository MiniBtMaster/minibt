# coding: utf-8
"""PI 会话：网络抖动（DNS / 断连 / 超时 / 5xx）→ **自动重试**，不打断整轮 ✓

用户 2026-12-26：会话中途弹
`连不上接口：[Errno 11001] getaddrinfo failed`（DNS 抖了一下）→ 上下文没满却
整轮断掉 ✗ → 现在退避重试（默认 3 次）。
⚠ 只有「这一趟还没吐出任何内容」才重试（已流式输出过再重试会把文字推两遍 ✗）。
"""
from __future__ import annotations

import pytest

from minibt.desk import agent


def test_transient_error_detection():
    # ★ 用户截图那条 ✓
    assert agent.is_transient_net_error(
        '连不上接口：[Errno 11001] getaddrinfo failed')
    for text in (
        '连不上接口：[Errno -2] Name or service not known',
        '连不上接口：[Errno 11001] getaddrinfo failed',
        '请求失败：ConnectionResetError(10054, ...)',
        '请求失败：RemoteDisconnected("Remote end closed")',
        '连不上接口：timed out',
        'HTTP 502：Bad Gateway',
        'HTTP 503：Service Unavailable',
        'HTTP 429：rate limited',
        '请求失败：TimeoutError()',
    ):
        assert agent.is_transient_net_error(text), text
    # 不是抖动（不该重试）✓
    for text in (
        'HTTP 400：{"error": "reasoning_content must be passed back"}',
        'HTTP 401：{"error": "invalid api key"}',
        '还没配置 API Key：设置 → AI 助手 → API Key',
        '预算已超限，已拦截本次模型请求',
        '',
        None,
    ):
        assert not agent.is_transient_net_error(text), text


def test_short_net_error_strips_prefix():
    assert agent.short_net_error(
        '连不上接口：[Errno 11001] getaddrinfo failed'
    ) == '[Errno 11001] getaddrinfo failed'
    assert agent.short_net_error('请求失败：boom') == 'boom'
    long_text = '请求失败：' + 'x' * 200
    assert len(agent.short_net_error(long_text)) <= 60


class _Run:
    """只带 `_retry_transient_net` 需要的几个属性 ✓"""

    def __init__(self, replies):
        self.replies = list(replies)
        self.pushed = []
        self.cancelled = False
        self._ask_streamed = False
        self.calls = 0

    def push(self, payload):
        self.pushed.append(payload)

    def _ask_model(self, messages, tools, effort, reasoning):
        self.calls += 1
        return dict(self.replies.pop(0))


def test_retry_then_success(monkeypatch):
    monkeypatch.setattr(agent, 'NET_RETRY_DELAYS', (0, 0))
    # 第一次重试还是抖（fail），第二次重试通了 ✓
    run = _Run([
        {'ok': False, 'error': '连不上接口：[Errno 11001] getaddrinfo failed'},
        {'ok': True, 'content': '你好'},
    ])
    reply = agent.AgentRun._retry_transient_net(
        run, [], None, {}, 'off', '连不上接口：[Errno 11001] getaddrinfo failed')
    assert reply['ok'] is True
    assert run.calls == 2                       # 重试了 2 次就通了 ✓
    notes = [item['text'] for item in run.pushed
             if item.get('event') == 'appended']
    assert any('自动重试 1/' in text for text in notes)
    assert any('已重新连上' in text for text in notes)


def test_retry_exhausted_reports_friendly_error(monkeypatch):
    monkeypatch.setattr(agent, 'NET_RETRY_DELAYS', (0, 0, 0))
    error = '连不上接口：[Errno 11001] getaddrinfo failed'
    run = _Run([{'ok': False, 'error': error}] * 4)
    reply = agent.AgentRun._retry_transient_net(
        run, [], None, {}, 'off', error)
    assert reply['ok'] is False
    assert '已自动重试 3 次' in reply['error']
    assert 'getaddrinfo failed' in reply['error']
    assert run.calls == 3                       # 3 次重试全用完 ✓


def test_non_transient_error_not_retried(monkeypatch):
    monkeypatch.setattr(agent, 'NET_RETRY_DELAYS', (0, 0))
    run = _Run([{'ok': True, 'content': 'x'}])
    reply = agent.AgentRun._retry_transient_net(
        run, [], None, {}, 'off', 'HTTP 401：invalid api key')
    assert reply['ok'] is False
    assert run.calls == 0                       # 一次都不重试 ✓
    assert not run.pushed


def test_streamed_attempt_is_not_retried(monkeypatch):
    """已经流过内容 → 绝不重试（否则界面上同一段文字会翻倍 ✗）"""
    monkeypatch.setattr(agent, 'NET_RETRY_DELAYS', (0, 0))
    run = _Run([{'ok': True, 'content': 'x'}])
    run._ask_streamed = True

    def boom(*_args, **_kwargs):
        raise AssertionError('不该重试')

    run._ask_model = boom
    reply = agent.AgentRun._retry_transient_net(
        run, [], None, {}, 'off', '连不上接口：[Errno 11001] getaddrinfo failed')
    assert reply['ok'] is False


def test_cancelled_during_retry_stops_immediately(monkeypatch):
    monkeypatch.setattr(agent, 'NET_RETRY_DELAYS', (0, 0))
    run = _Run([{'ok': True, 'content': 'x'}])
    run.cancelled = True
    reply = agent.AgentRun._retry_transient_net(
        run, [], None, {}, 'off', '连不上接口：timed out')
    assert reply['ok'] is False
    assert run.calls == 0


def test_run_loop_wires_retry_and_guards_streamed():
    from pathlib import Path

    src = Path(agent.__file__).read_text(encoding='utf-8')
    assert 'def is_transient_net_error(' in src
    assert 'def _retry_transient_net(' in src
    at = src.index('if not reply.get(\'ok\') and not self._ask_streamed:')
    block = src[at:at + 500]
    assert 'self._retry_transient_net(' in block
    # 只要吐过一个 delta 就标记（不许重试）
    assert 'self._ask_streamed = True' in src
