# coding: utf-8
"""thinking 模式（DeepSeek v3.2 thinking 等）要把 reasoning_content 回传 ✓

用户 2026-12-19 实测断开：

    ⚠ HTTP 400：{"error":{"message":"The reasoning_content in the thinking
      mode must be passed back to the API.","type":"invalid_request_error"}}

原因：`api_messages()` 把给界面看的 `thinking` 字段整个剥掉了 → 本轮
「带 tool_calls 的 assistant」没有 `reasoning_content` 回传 → API 直接 400。

修法：
  1) `api_messages(messages, reasoning=True)` → 只给**最后一条 user 之后**的
     assistant 补 `reasoning_content`（R1 / deepseek-reasoner 传回去反而 400 ✓）；
  2) `AgentRun` 第一次撞到这个 400 → 自动打开 `send_reasoning` 再试一次，
     并把开关写进 `session.options['send_reasoning']`（下次直接带上 ✓）。
"""
from __future__ import annotations

from minibt.desk import agent


def _messages():
    return [
        {'role': 'user', 'content': '第一轮问题'},
        {'role': 'assistant', 'content': '第一轮回答', 'thinking': '第一轮思考'},
        {'role': 'user', 'content': '第二轮问题'},
        {'role': 'assistant', 'content': '', 'thinking': '本轮思考',
         'tool_calls': [{'id': 'c1', 'type': 'function',
                         'function': {'name': 'read_file',
                                      'arguments': '{}'}}]},
        {'role': 'tool', 'tool_call_id': 'c1', 'content': '结果'},
    ]


def test_reasoning_false_strips_thinking():
    rows = agent.api_messages(_messages())
    for row in rows:
        assert 'thinking' not in row
        assert 'reasoning_content' not in row


def test_reasoning_true_only_replays_current_turn():
    rows = agent.api_messages(_messages(), reasoning=True)
    # 最后一条 user 之后的 assistant（带 tool_calls）→ 回传思考 ✓
    assert rows[3]['reasoning_content'] == '本轮思考'
    # 更早那轮不回传（R1 / deepseek-reasoner 传回去会 400 ✓）
    assert 'reasoning_content' not in rows[1]
    # 给界面看的 thinking 字段照样不给 API
    for row in rows:
        assert 'thinking' not in row


def test_reasoning_true_without_thinking_is_noop():
    rows = agent.api_messages([
        {'role': 'user', 'content': 'q'},
        {'role': 'assistant', 'content': 'a'},
    ], reasoning=True)
    assert 'reasoning_content' not in rows[1]


def test_needs_reasoning_passback():
    real = ('HTTP 400：{"error":{"message":"The reasoning_content in the '
            'thinking mode must be passed back to the API.","type":'
            '"invalid_request_error"}}')
    assert agent.needs_reasoning_passback(real) is True
    # 其它 400 不能误判（比如不认 stream_options 的那种）✓
    assert agent.needs_reasoning_passback(
        'HTTP 400：{"error":{"message":"unknown field stream_options"}}') is False
    assert agent.needs_reasoning_passback('') is False
    assert agent.needs_reasoning_passback(None) is False


def test_agent_run_retries_once_with_reasoning(tmp_path, monkeypatch):
    """第一次 400 → 自动带上 reasoning_content 重试，并且记住开关 ✓"""
    monkeypatch.setattr(agent, 'SESSIONS_DIR', str(tmp_path / 'sessions'))
    session = agent.create_session(cwd=str(tmp_path), title='q')
    session['options'] = {}
    agent.save_session(session)

    calls = []

    def fake_chat(config, messages, **kwargs):
        calls.append(messages)
        if len(calls) == 1:
            return {'ok': False,
                    'error': 'HTTP 400：{"error":{"message":"The reasoning_'
                             'content in the thinking mode must be passed '
                             'back to the API."}}'}
        return {'ok': True, 'content': '好了', 'thinking': '',
                'tool_calls': [], 'usage': {}}

    monkeypatch.setattr(agent, 'chat_once', fake_chat)

    run = agent.AgentRun(_FakeDesk(), session, {'model': 'm'}, '你好')
    run.run()

    assert len(calls) == 2
    # 第二次请求带上了 reasoning_content（第一轮没传 ✓）
    assert all('reasoning_content' not in row for row in calls[0])
    # 开关记住 → 存进 session.options（下次不再浪费一次 400）
    saved = agent.load_session(session['id'])
    assert (saved.get('options') or {}).get('send_reasoning') is True


class _FakeDesk:
    """只记 push 的事件（够 AgentRun 用 ✓）"""

    def __init__(self):
        self.events = []

    def push(self, patch):
        self.events.append(patch)

    def push_log(self, *args, **kwargs):
        ...

    def flush_pi_queue(self, *args, **kwargs):
        ...


# ================================================================ 第二轮修
# 用户 2026-12-19 反馈：**上下文没满也会**出现同一个 400 →
# 说明漏的不是「本轮思考丢了」，而是「上一轮的工具链没回传」/「开了也不重试」✓


def _cross_turn():
    """第 1 轮：user → assistant(tool_calls) → tool → assistant(答案)；
    第 2 轮：user（新一轮）—— 那条 assistant(tool_calls) 在 last_user 之前 ✓"""
    return [
        {'role': 'user', 'content': '第一轮'},
        {'role': 'assistant', 'content': '', 'thinking': '第一轮思考',
         'tool_calls': [{'id': 'c1', 'type': 'function',
                         'function': {'name': 'read_file',
                                      'arguments': '{}'}}]},
        {'role': 'tool', 'tool_call_id': 'c1', 'content': '文件内容'},
        {'role': 'assistant', 'content': '第一轮答案', 'thinking': '第一轮总结'},
        {'role': 'user', 'content': '第二轮'},
    ]


def test_tools_mode_covers_cross_turn_tool_chain():
    """★ 跨轮的工具链也要回传（上一版只补 last_user 之后 → 第 2 轮 400 ✓）"""
    rows = agent.api_messages(_cross_turn(), reasoning='tools')
    assert rows[1]['reasoning_content'] == '第一轮思考'
    # 不带 tool_calls 的普通 assistant 不用回传 ✓
    assert 'reasoning_content' not in rows[3]


def test_current_mode_keeps_old_behaviour():
    """`current` 档 = 上一版行为（只回传本轮）→ 退档时不会更糟 ✓"""
    rows = agent.api_messages(_cross_turn(), reasoning='current')
    assert 'reasoning_content' not in rows[1]


def test_all_mode_covers_every_assistant():
    rows = agent.api_messages(_cross_turn(), reasoning='all')
    assert rows[1]['reasoning_content'] == '第一轮思考'
    assert rows[3]['reasoning_content'] == '第一轮总结'


def test_tools_mode_passes_empty_string_when_no_thinking():
    """thinking 丢了（模型这轮没给思考）→ 至少把字段补成空串 ✓"""
    rows = agent.api_messages([
        {'role': 'user', 'content': 'q'},
        {'role': 'assistant', 'content': '', 'thinking': '',
         'tool_calls': [{'id': 'c1', 'type': 'function',
                         'function': {'name': 'x', 'arguments': '{}'}}]},
        {'role': 'tool', 'tool_call_id': 'c1', 'content': 'r'},
    ], reasoning='tools')
    assert rows[1]['reasoning_content'] == ''


def test_reasoning_mode_of_normalizes():
    assert agent.reasoning_mode_of(True) == 'tools'
    assert agent.reasoning_mode_of(False) == 'off'
    assert agent.reasoning_mode_of('tools') == 'tools'
    assert agent.reasoning_mode_of('current') == 'current'
    assert agent.reasoning_mode_of('all') == 'all'
    assert agent.reasoning_mode_of('') == 'off'
    assert agent.reasoning_mode_of(None) == 'off'


def test_default_reasoning_mode_auto_picks_tools():
    """有「带 tool_calls 且有 thinking」的 assistant → 直接 tools（省一次 400 ✓）"""
    assert agent.default_reasoning_mode(_cross_turn()) == 'tools'
    assert agent.default_reasoning_mode([
        {'role': 'user', 'content': 'q'},
        {'role': 'assistant', 'content': 'a', 'thinking': '想'},
    ]) == 'off'


def test_needs_reasoning_drop():
    """R1 / deepseek-reasoner 这类「不许回传」的 400 要能认出来 ✓"""
    assert agent.needs_reasoning_drop(
        'HTTP 400：{"error":{"message":"reasoning_content is not allowed"}}'
    ) is True
    # 同一个 400 不能被当成两种错 ✓
    real = ('HTTP 400：{"error":{"message":"The reasoning_content in the '
            'thinking mode must be passed back to the API.","type":'
            '"invalid_request_error"}}')
    assert agent.needs_reasoning_drop(real) is False
    assert agent.needs_reasoning_passback(real) is True
    assert agent.needs_reasoning_drop('HTTP 400：unknown field stream_options'
                                      ) is False


def test_next_reasoning_mode_ladder():
    passback = ('HTTP 400：{"error":{"message":"The reasoning_content in the '
                'thinking mode must be passed back to the API."}}')
    drop = ('HTTP 400：{"error":{"message":"reasoning_content is not allowed"}}')
    # 缺字段 / 不够 → 往上加 ✓
    assert agent.next_reasoning_mode('off', passback) == 'tools'
    assert agent.next_reasoning_mode('current', passback) == 'tools'
    assert agent.next_reasoning_mode('tools', passback) == 'all'
    # 'all' 已经最激进 → 不再重试（返回原值 ✓）
    assert agent.next_reasoning_mode('all', passback) == 'all'
    # 多传了 → 往回退 ✓
    assert agent.next_reasoning_mode('tools', drop) == 'current'
    assert agent.next_reasoning_mode('all', drop) == 'current'
    assert agent.next_reasoning_mode('current', drop) == 'off'
    # 无关的错 → 原地不动 ✓
    assert agent.next_reasoning_mode('tools', 'HTTP 500 服务炸了') == 'tools'


def test_agent_run_retries_even_when_already_enabled(tmp_path, monkeypatch):
    """★ 用户实测的坑：`send_reasoning` 早就 True 了，再撞 400 却**不重试** ✗
    → 现在按阶梯换档（tools → all）继续试 ✓"""
    monkeypatch.setattr(agent, 'SESSIONS_DIR', str(tmp_path / 'sessions'))
    session = agent.create_session(cwd=str(tmp_path), title='q')
    session['options'] = {'reasoning_mode': 'tools', 'send_reasoning': True}
    agent.save_session(session)

    calls = []
    passback = ('HTTP 400：{"error":{"message":"The reasoning_content in the '
                'thinking mode must be passed back to the API."}}')

    def fake_chat(config, messages, **kwargs):
        calls.append(messages)
        if len(calls) < 2:
            return {'ok': False, 'error': passback}
        return {'ok': True, 'content': '好了', 'thinking': '',
                'tool_calls': [], 'usage': {}}

    monkeypatch.setattr(agent, 'chat_once', fake_chat)

    run = agent.AgentRun(_FakeDesk(), session, {'model': 'm'}, '你好')
    run.run()

    # 第 1 次 tools → 撞 400 → 第 2 次升到 all 就成功（**不再因为"已开启"直接放弃** ✓）
    assert len(calls) == 2
    assert any('已把思考回传扩到全部 assistant' in str(ev.get('text') or '')
               for ev in run.desk.events)
    saved = agent.load_session(session['id'])
    assert (saved.get('options') or {}).get('reasoning_mode') == 'all'


def test_agent_run_gives_up_after_all_mode(tmp_path, monkeypatch):
    """`all` 已经最激进还报同样的 400 → 别再死循环（如实报错 ✓）"""
    monkeypatch.setattr(agent, 'SESSIONS_DIR', str(tmp_path / 'sessions'))
    session = agent.create_session(cwd=str(tmp_path), title='q')
    session['options'] = {'reasoning_mode': 'all'}
    agent.save_session(session)

    calls = []
    passback = ('HTTP 400：{"error":{"message":"The reasoning_content in the '
                'thinking mode must be passed back to the API."}}')

    def fake_chat(config, messages, **kwargs):
        calls.append(messages)
        return {'ok': False, 'error': passback}

    monkeypatch.setattr(agent, 'chat_once', fake_chat)

    run = agent.AgentRun(_FakeDesk(), session, {'model': 'm'}, '你好')
    run.run()

    assert len(calls) == 1
    assert any(ev.get('event') == 'error' for ev in run.desk.events)


def test_agent_run_steps_back_when_reasoning_not_allowed(tmp_path, monkeypatch):
    """服务说「不许回传 reasoning_content」（R1 / deepseek-reasoner）→ 往回退 ✓"""
    monkeypatch.setattr(agent, 'SESSIONS_DIR', str(tmp_path / 'sessions'))
    session = agent.create_session(cwd=str(tmp_path), title='q')
    session['options'] = {'reasoning_mode': 'tools'}
    session['messages'] = _cross_turn()[:-1]
    agent.save_session(session)

    calls = []
    drop = ('HTTP 400：{"error":{"message":"reasoning_content is not allowed'
            ' in this model"}}')

    def fake_chat(config, messages, **kwargs):
        calls.append(messages)
        if any('reasoning_content' in row for row in messages):
            return {'ok': False, 'error': drop}
        return {'ok': True, 'content': 'ok', 'thinking': '',
                'tool_calls': [], 'usage': {}}

    monkeypatch.setattr(agent, 'chat_once', fake_chat)

    run = agent.AgentRun(_FakeDesk(), session, {'model': 'deepseek-reasoner'},
                         '第二轮')
    run.run()

    assert len(calls) == 2
    assert all('reasoning_content' not in row for row in calls[-1])
    saved = agent.load_session(session['id'])
    assert (saved.get('options') or {}).get('reasoning_mode') == 'current'


def test_agent_run_auto_tools_without_wasting_a_400(tmp_path, monkeypatch):
    """会话里已有「带 tool_calls + thinking」的 assistant → 第一次请求就带上 ✓"""
    monkeypatch.setattr(agent, 'SESSIONS_DIR', str(tmp_path / 'sessions'))
    session = agent.create_session(cwd=str(tmp_path), title='q')
    session['options'] = {}
    session['messages'] = _cross_turn()[:-1]
    agent.save_session(session)

    calls = []

    def fake_chat(config, messages, **kwargs):
        calls.append(messages)
        return {'ok': True, 'content': 'ok', 'thinking': '',
                'tool_calls': [], 'usage': {}}

    monkeypatch.setattr(agent, 'chat_once', fake_chat)

    run = agent.AgentRun(_FakeDesk(), session, {'model': 'm'}, '第二轮')
    run.run()

    assert len(calls) == 1
    chain = [row for row in calls[0]
             if row.get('role') == 'assistant' and row.get('tool_calls')]
    assert chain and chain[0].get('reasoning_content') == '第一轮思考'
