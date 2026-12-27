"""D3：大工具输出落盘 / 压缩检查点 / 引用可打开 ✓"""
from __future__ import annotations

import json

from minibt.desk import agent, pi_context, user_prefs


def _isolate(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_PI_OUTPUTS', str(tmp_path / 'outputs'))
    monkeypatch.setenv('MINIBT_DESK_PI_COMPRESSIONS',
                       str(tmp_path / 'compressions'))
    monkeypatch.setenv('MINIBT_AI_DIR', str(tmp_path / 'ai'))
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    user_prefs._SETTINGS_CACHE['sig'] = None
    user_prefs._SETTINGS_CACHE['values'] = None
    return tmp_path


def test_spill_output_roundtrip_and_read(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    big = 'A' * 5000
    info = pi_context.spill_tool_output('s1', 'grep', big, threshold=1000)
    assert info and info['chars'] == 5000
    assert info['path'].endswith('.txt')
    placeholder = pi_context.format_spill_placeholder(info)
    assert '【工具输出已保存到文件】' in placeholder
    assert info['path'] in placeholder
    assert '预览' in placeholder
    # 可按路径读回
    loaded = pi_context.read_output(info['path'])
    assert loaded['ok'] and loaded['text'] == big
    # 不在输出目录内拒绝
    outside = tmp_path / 'outside.txt'
    outside.write_text('secret', encoding='utf-8')
    assert not pi_context.read_output(str(outside))['ok']
    assert not pi_context.read_output(str(tmp_path / 'missing.txt'))['ok']
    # 未超过阈值 / 关闭落盘
    assert pi_context.spill_tool_output('s1', 'x', 'small',
                                        threshold=1000) is None
    assert pi_context.spill_tool_output('s1', 'x', big, threshold=0) is None
    listed = pi_context.list_outputs('s1')
    assert listed and listed[0]['path'] == info['path']


def test_agent_tool_output_spills_to_file(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    monkeypatch.setattr(agent, 'SESSIONS_DIR', str(tmp_path / 'sessions'))
    monkeypatch.setattr(pi_context, 'spill_threshold', lambda: 1000)
    pushes = []
    desk = type('Desk', (), {})()
    desk.push = lambda payload=None: pushes.append(payload)
    session = agent.create_session(str(tmp_path), title='spill')
    session['messages'] = [{'role': 'user', 'content': 'search'}]
    run = agent.AgentRun(desk, session, {'model': 'test'}, 'search',
                         event_type='pi_event')
    replies = iter([
        {'ok': True, 'content': '', 'tool_calls': [
            {'id': '1', 'name': 'grep', 'arguments': '{"query": "x"}'}]},
        {'ok': True, 'content': 'done', 'tool_calls': []},
    ])
    monkeypatch.setattr(agent, 'chat_once', lambda *a, **k: next(replies))
    monkeypatch.setattr(agent, 'run_tool',
                        lambda *a, **k: 'Z' * 8000)
    run.run()
    tool_messages = [m for m in session.get('messages') or []
                     if m.get('role') == 'tool']
    assert tool_messages
    content = str(tool_messages[0].get('content') or '')
    assert '【工具输出已保存到文件】' in content
    assert tool_messages[0].get('spilled')
    spilled_path = str(tool_messages[0]['spilled'])
    assert pi_context.read_output(spilled_path)['text'] == 'Z' * 8000
    events = [p for p in pushes if p.get('event') == 'tool_result']
    assert events and events[0].get('spilled')


def test_compress_session_checkpoint_and_restore(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    monkeypatch.setattr(agent, 'SESSIONS_DIR', str(tmp_path / 'sessions'))
    session = agent.create_session(str(tmp_path), title='compress')
    session['messages'] = [
        {'role': 'user', 'content': f'user {index}'}
        if index % 2 == 0 else {'role': 'assistant', 'content': f'answer {index}'}
        for index in range(12)
    ]
    agent.save_session(session)
    original = list(session['messages'])
    monkeypatch.setattr(agent, 'chat_once', lambda *a, **k: {
        'ok': True, 'content': '这是压缩后的摘要', 'tool_calls': []})
    result = agent.compress_session(session, {'model': 'test'})
    assert result['ok'] and result['compression_id'].startswith('cmp_')
    assert len(result['session']['messages']) < len(original)
    items = pi_context.list_compressions(session['id'])
    assert items and items[0]['id'] == result['compression_id']
    record = pi_context.get_compression(result['compression_id'])
    assert record and record['summary'] == '这是压缩后的摘要'
    assert record['before'] == original
    assert pi_context.compress_summary(result['session']['messages']) == (
        '这是压缩后的摘要')
    # 失败时标记可重试
    failed = agent.compress_session(
        session, {'model': 'test'}) if len(session['messages']) < 3 else None
    if failed is not None:
        assert failed['retry'] is True


def test_desk_pi_context_handler(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    monkeypatch.setattr(agent, 'SESSIONS_DIR', str(tmp_path / 'sessions'))
    monkeypatch.setenv('MINIBT_DESK_PREFS', str(tmp_path / 'prefs.json'))
    monkeypatch.setenv('MINIBT_DESK_WORKSPACE', str(tmp_path / 'ws.json'))
    monkeypatch.setenv('MINIBT_NO_GUI', '1')
    from minibt.desk.app import Desk
    session = agent.create_session(str(tmp_path), title='ctx')
    session['messages'] = [
        {'role': 'user', 'content': 'one'},
        {'role': 'assistant', 'content': 'two'},
        {'role': 'user', 'content': 'three'},
        {'role': 'assistant', 'content': 'four'},
    ]
    agent.save_session(session)
    saved = pi_context.save_compression(
        session['id'], summary='summary', before=list(session['messages']),
        after=session['messages'][-2:], before_messages=4,
        after_messages=2, dropped=2)
    info = pi_context.spill_tool_output(session['id'], 'tool', 'X' * 3000,
                                        threshold=100)
    desk = Desk(offline=True)
    pushes = []
    desk.push = lambda payload=None: pushes.append(payload)
    desk._push_pi_sessions = lambda directory='': None
    desk._on_pi_context({'action': 'output_list', 'id': session['id']})
    listed = [p for p in pushes if p.get('type') == 'pi_context'
              and p.get('action') == 'output_list'][-1]
    assert listed['items'] and listed['items'][0]['path'] == info['path']
    pushes.clear()
    desk._on_pi_context({'action': 'output_get', 'path': info['path']})
    got = [p for p in pushes if p.get('type') == 'pi_context'
           and p.get('action') == 'output_get'][-1]
    assert got['ok'] and got['text'] == 'X' * 3000
    pushes.clear()
    desk._on_pi_context({'action': 'compression_list', 'id': session['id']})
    cl = [p for p in pushes if p.get('type') == 'pi_context'
          and p.get('action') == 'compression_list'][-1]
    assert cl['items'] and cl['items'][0]['id'] == saved['id']
    pushes.clear()
    desk._on_pi_context({'action': 'compression_get', 'id': saved['id']})
    cg = [p for p in pushes if p.get('type') == 'pi_context'
          and p.get('action') == 'compression_get'][-1]
    assert cg['ok'] and cg['item']['summary'] == 'summary'
    # 恢复到压缩前快照
    session['messages'] = session['messages'][-2:]
    agent.save_session(session)
    pushes.clear()
    desk._on_pi_context({'action': 'compression_restore', 'id': saved['id']})
    restored = [p for p in pushes if p.get('type') == 'pi_context'
                and p.get('action') == 'compression_restore'][-1]
    assert restored['ok'] and restored['session_id'] == session['id']
    fresh = agent.load_session(session['id'])
    assert len(fresh['messages']) == 4
    assert any(p.get('type') == 'pi_history' for p in pushes)


def test_frontend_context_wiring():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1]
    chat = (root / 'jslib/src/desk/pi-chat.ts').read_text(encoding='utf-8')
    app = (root / 'jslib/src/desk/app.ts').read_text(encoding='utf-8')
    commands = (root / 'minibt/desk/command_table.py').read_text(
        encoding='utf-8')
    assert '【工具输出已保存到文件】' in chat
    assert '打开输出' in chat and '打开文件' in chat
    assert '压缩失败，可重试' in chat
    assert "case 'pi_context':" in app
    from minibt.desk.command_table import SPECS
    assert SPECS.get('pi_context') == '_on_pi_context'
    prefs = (root / 'minibt/desk/user_prefs.py').read_text(encoding='utf-8')
    assert 'pi_tool_spill_chars' in prefs
    assert 'def spill_tool_output(' in (
        root / 'minibt/desk/pi_context.py').read_text(encoding='utf-8')
