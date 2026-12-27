"""D1：Agent 对话改写 + 按轮撤销 / 重做工具副作用 ✓"""
from __future__ import annotations

import os

from minibt.desk import agent, checkpoints


def _setup(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, 'SESSIONS_DIR', str(tmp_path / 'sessions'))
    monkeypatch.setenv('MINIBT_DESK_CHECKPOINTS', str(tmp_path / 'cp'))
    return tmp_path


def test_rewrite_session_truncates_and_replaces(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    session = agent.create_session(str(tmp_path), title='改写测试')
    session['messages'] = [
        {'role': 'user', 'content': 'first'},
        {'role': 'assistant', 'content': 'answer1'},
        {'role': 'user', 'content': 'second'},
        {'role': 'assistant', 'content': 'answer2'},
    ]
    agent.save_session(session)
    sid = session['id']
    rewritten = agent.rewrite_session(sid, 2, 'second-rewritten')
    assert rewritten is not None
    messages = rewritten['messages']
    assert [m['role'] for m in messages] == ['user', 'assistant', 'user']
    assert messages[0]['content'] == 'first'
    assert messages[-1]['content'] == 'second-rewritten'
    # 传 assistant 下标会向前找到最近的 user
    agent.save_session(rewritten)
    rewritten = agent.rewrite_session(sid, 3, 'again')
    assert [m['role'] for m in rewritten['messages']] == ['user', 'assistant', 'user']
    assert rewritten['messages'][-1]['content'] == 'again'
    assert agent.rewrite_session(sid, 0, '   ') is None
    assert agent.rewrite_session('missing', 0, 'x') is None


def test_undo_turn_restores_checkpoint_and_redo(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    target = tmp_path / 'a.py'
    target.write_text('before\n', encoding='utf-8')
    cp = checkpoints.record_change(
        target, 'before\n', 'after\n', source='pi', tool='write_file',
        session_id='s-undo')
    assert cp
    target.write_text('after\n', encoding='utf-8')
    session = agent.create_session(str(tmp_path), title='撤销测试')
    session['messages'] = [
        {'role': 'user', 'content': 'edit'},
        {'role': 'assistant', 'content': '', 'tool_calls': []},
        {'role': 'tool', 'name': 'write_file', 'content': 'ok',
         'checkpoint': cp['id']},
        {'role': 'assistant', 'content': 'done',
         'file_changes': [{'path': str(target), 'checkpoint': cp['id']}]},
    ]
    agent.save_session(session)
    sid = session['id']
    # 撤销包含 assistant 下标 1 的那一轮（user → 下一个 user 之间）
    result = agent.undo_turn(sid, index=2)
    assert result and result['undone'] == 1
    assert target.read_text(encoding='utf-8') == 'before\n'
    assert result['redo']
    # 重做 → 回到 after
    redone = agent.redo_turn(sid, result['redo'])
    assert redone['ok'] and redone['undone'] == 1
    assert target.read_text(encoding='utf-8') == 'after\n'
    # since_index：撤销该消息之后的检查点
    target.write_text('after\n', encoding='utf-8')
    result2 = agent.undo_turn(sid, since_index=0)
    assert result2 and result2['undone'] == 1
    assert target.read_text(encoding='utf-8') == 'before\n'
    # 没有检查点的会话
    empty = agent.create_session(str(tmp_path), title='空')
    agent.save_session(empty)
    none = agent.undo_turn(empty['id'], since_index=0)
    assert none and none['undone'] == 0 and none['redo'] == []
    assert agent.undo_turn('missing') is None


def test_desk_pi_undo_handler(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    monkeypatch.setenv('MINIBT_DESK_PREFS', str(tmp_path / 'prefs.json'))
    monkeypatch.setenv('MINIBT_DESK_WORKSPACE', str(tmp_path / 'ws.json'))
    monkeypatch.setenv('MINIBT_NO_GUI', '1')
    from minibt.desk.app import Desk

    desk = Desk(offline=True)
    pushes = []
    desk.push = lambda payload=None: pushes.append(payload)
    desk.push_log = lambda *a, **k: None
    desk._refresh_personal = lambda: None

    target = tmp_path / 'b.py'
    target.write_text('one\n', encoding='utf-8')
    cp = checkpoints.record_change(
        target, 'one\n', 'two\n', source='pi', tool='write_file',
        session_id='s-desk')
    target.write_text('two\n', encoding='utf-8')
    session = agent.create_session(str(tmp_path), title='Desk撤销')
    session['messages'] = [
        {'role': 'user', 'content': 'go'},
        {'role': 'assistant', 'content': 'done',
         'file_changes': [{'path': str(target), 'checkpoint': cp['id']}]},
    ]
    agent.save_session(session)
    pushes.clear()
    desk._on_pi_undo({'id': session['id'], 'action': 'undo', 'index': 1})
    assert target.read_text(encoding='utf-8') == 'one\n'
    undo_patch = [p for p in pushes if p.get('type') == 'pi_undo'][-1]
    assert undo_patch['undone'] == 1 and undo_patch['redo']
    # checkpoint_restored 也会推给编辑器
    assert any(p.get('type') == 'checkpoint_restored' for p in pushes)
    pushes.clear()
    desk._on_pi_undo({'id': session['id'], 'action': 'redo',
                      'checkpoints': undo_patch['redo']})
    assert target.read_text(encoding='utf-8') == 'two\n'
    redo_patch = [p for p in pushes if p.get('type') == 'pi_undo'][-1]
    assert redo_patch['action'] == 'redo' and redo_patch['undone'] == 1


def test_frontend_rewrite_undo_wiring():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1]
    chat = (root / 'jslib/src/desk/pi-chat.ts').read_text(encoding='utf-8')
    panel = (root / 'jslib/src/desk/editor-panel.ts').read_text(
        encoding='utf-8')
    app = (root / 'jslib/src/desk/app.ts').read_text(encoding='utf-8')
    assert 'pi_rewrite' in chat and "add('改写'" in chat
    assert "add('撤销本轮'" in chat and "add('重做撤销'" in chat
    assert 'applyUndo(' in chat
    assert "kind === 'pi_undo'" in panel
    assert "case 'pi_undo':" in app
    commands = (root / 'minibt/desk/command_table.py').read_text(
        encoding='utf-8')
    from minibt.desk.command_table import SPECS
    assert SPECS.get('pi_rewrite') == '_on_pi_rewrite'
    from minibt.desk.command_table import SPECS
    assert SPECS.get('pi_undo') == '_on_pi_undo'
