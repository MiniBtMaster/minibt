"""PI 页面跟随内置 PI 助手读取/编辑文件位置（默认关闭）✓"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def test_extract_follow_read_write_grep(tmp_path):
    from minibt.desk import agent_follow
    root = str(tmp_path)
    target = tmp_path / 'demo.py'
    target.write_text('a\nb\n', encoding='utf-8')
    read = agent_follow.extract_follow(
        'read_file', {'path': 'demo.py', 'offset': 2}, root, phase='before')
    assert read and read['file'] == str(target) and read['line'] == 1
    assert read['action'] == 'read' and read['event'] == 'follow'
    edit = agent_follow.extract_follow(
        'write_file', {'path': 'demo.py', 'content': 'a\nb\nc\n'}, root,
        phase='result', before_text='a\nb\n')
    assert edit and edit['action'] == 'edit' and edit['line'] == 2
    grep = agent_follow.extract_follow(
        'grep', {'pattern': 'b'}, root, phase='result',
        result='demo.py:2:b\nother.py:9:x')
    assert grep and grep['file'] == str(target) and grep['line'] == 1
    assert grep['action'] == 'grep'
    assert agent_follow.extract_follow(
        'read_file', {'path': '../escape.py'}, root, phase='before') is None
    assert agent_follow.extract_follow(
        'write_file', {'path': 'x.py', 'content': 'x'}, root,
        phase='before') is None


def test_agent_run_emits_follow_events_for_pi(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_CHECKPOINTS', str(tmp_path / 'cp'))
    from minibt.desk import agent
    target = tmp_path / 'follow.py'
    target.write_text('one\ntwo\n', encoding='utf-8')
    desk = type('Desk', (), {})()
    pushes = []
    desk.push = lambda payload=None: pushes.append(payload)
    session = {'id': 's-follow', 'cwd': str(tmp_path), 'messages': []}
    run = agent.AgentRun(desk, session, {'model': 'test'}, 'hi',
                         event_type='pi_event')
    run.save = lambda messages: None
    replies = iter([
        {'ok': True, 'content': '', 'tool_calls': [
            {'id': '1', 'name': 'read_file',
             'arguments': json.dumps({'path': 'follow.py'})},
            {'id': '2', 'name': 'write_file',
             'arguments': json.dumps({'path': 'follow.py',
                                      'content': 'one\nTWO\n'})},
        ]},
        {'ok': True, 'content': 'done', 'tool_calls': []},
    ])
    monkeypatch.setattr(agent, 'chat_once',
                        lambda *a, **k: next(replies))
    run.run()
    follows = [p for p in pushes if p.get('event') == 'follow']
    assert len(follows) == 2
    assert follows[0]['file'] == str(target) and follows[0]['action'] == 'read'
    assert follows[0]['line'] == 0
    assert follows[1]['file'] == str(target) and follows[1]['action'] == 'edit'
    assert follows[1]['line'] == 1
    assert follows[1].get('checkpoint')


def test_follow_setting_default_off_and_persists(tmp_path, monkeypatch):
    import importlib
    prefs_file = tmp_path / 'prefs.json'
    monkeypatch.setenv('MINIBT_DESK_PREFS', str(prefs_file))
    from minibt.desk import user_prefs
    importlib.reload(user_prefs)
    assert 'pi_follow_sessions' in user_prefs.SETTING_KEYS
    assert 'pi_follow_agent' not in user_prefs.SETTING_KEYS
    assert user_prefs.settings().get('pi_follow_sessions') in (None, {})
    values = user_prefs.set_setting(
        'pi_follow_sessions', {'session-a': True})
    assert values.get('pi_follow_sessions') == {'session-a': True}
    assert user_prefs.settings().get('pi_follow_sessions') == {
        'session-a': True}


def test_frontend_follow_is_pi_page_only_and_default_off():
    editor = (ROOT / 'jslib/src/desk/editor-panel.ts').read_text(
        encoding='utf-8')
    chat = (ROOT / 'jslib/src/desk/pi-chat.ts').read_text(encoding='utf-8')
    settings = (ROOT / 'jslib/src/desk/settings-page.ts').read_text(
        encoding='utf-8')
    assert 'private piFollowSessions: Record<string, boolean> = {};' in editor
    assert 'this._setSessionFollow(key, !!enabled)' in editor
    assert "key: 'pi_follow_sessions'" in editor
    assert 'if (!sid || !this.piTabs.has(sid)) return;' in editor
    assert 'if (this.piFollowSessions[sid] !== true) return;' in editor
    assert 'followAvailable: this.piOnly,' in editor
    assert 'followEnabled: this.piFollowSessions[key] === true,' in editor
    assert 'setFollowAgent(enabled: boolean): void' in chat
    assert '在智能体读取和编辑文件时跟踪其位置。' in chat
    # 按钮在输入框下方、附件按钮左边；设置页不再放全局开关
    assert 'this.followBtn ? [this.followBtn] : []' in chat
    assert 'attachButton, this.chips, sendButton' in chat
    assert "this._row('pi_follow_agent'" not in settings
    code_editor = (ROOT / 'jslib/src/desk/code-editor.ts').read_text(
        encoding='utf-8')
    bundle = (ROOT / 'jslib/src/desk/editor-bundle.ts').read_text(
        encoding='utf-8')
    assert 'revealLocation(opts:' in code_editor
    assert 'revealLocation: (opts) => {' in bundle
    assert 'cm-pi-follow-line' in bundle
    built = (ROOT / 'pylightcharts/js/desk-editor-panel.js').read_text(
        encoding='utf-8')
    assert 'pi_follow_sessions' in built
    assert '跟随 PI 助手' in built
