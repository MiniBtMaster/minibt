"""PI 回答完成后的 Trae 风格「N 个文件已更改」卡片 ✓"""
import importlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def test_agent_done_emits_and_persists_file_changes(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_PREFS', str(tmp_path / 'prefs.json'))
    monkeypatch.setenv('MINIBT_DESK_WORKSPACE', str(tmp_path / 'ws.json'))
    monkeypatch.setenv('MINIBT_DESK_CHECKPOINTS', str(tmp_path / 'cp'))
    monkeypatch.setenv('MINIBT_NO_GUI', '1')
    from minibt.desk import user_prefs
    importlib.reload(user_prefs)
    from minibt.desk import agent
    target = tmp_path / 'note.txt'
    target.write_text('one\ntwo\n', encoding='utf-8')
    desk = type('Desk', (), {})()
    pushes = []
    desk.push = lambda payload=None: pushes.append(payload)
    saved = []
    run = agent.AgentRun(
        desk, {'id': 's-card', 'cwd': str(tmp_path), 'messages': []},
        {'model': 'test'}, 'hi', event_type='pi_event')
    run.save = lambda messages: saved.append(json.loads(json.dumps(messages)))
    replies = iter([
        {'ok': True, 'content': '', 'tool_calls': [
            {'id': '1', 'name': 'write_file',
             'arguments': json.dumps({'path': 'note.txt',
                                      'content': 'one\nTWO\nthree\n'})}]},
        {'ok': True, 'content': '改好了', 'tool_calls': []},
    ])
    monkeypatch.setattr(agent, 'chat_once', lambda *a, **k: next(replies))
    run.run()
    done = next(p for p in pushes if p.get('event') == 'done')
    assert done.get('files') and len(done['files']) == 1
    item = done['files'][0]
    assert item['path'] == str(target)
    assert item['name'] == 'note.txt'
    assert item['relative'].endswith('note.txt')
    assert item['added'] >= 2 and item['removed'] >= 1
    assert item['line'] == 1
    assert item['checkpoint']
    # 会话落盘：最终 assistant 消息带 file_changes（重开会话仍显示卡片）✓
    final_messages = saved[-1]
    assistant = [m for m in final_messages if m.get('role') == 'assistant'][-1]
    assert assistant.get('file_changes') == done['files']


def test_session_payload_carries_files(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_PREFS', str(tmp_path / 'prefs.json'))
    monkeypatch.setenv('MINIBT_DESK_WORKSPACE', str(tmp_path / 'ws.json'))
    monkeypatch.setenv('MINIBT_NO_GUI', '1')
    from minibt.desk.app import Desk
    desk = Desk(offline=True)
    desk.push = lambda payload=None: None
    desk.push_log = lambda *a, **k: None
    session = {
        'id': 's-card', 'title': 't', 'cwd': str(tmp_path),
        'messages': [{
            'role': 'assistant', 'content': 'done',
            'file_changes': [{
                'path': str(tmp_path / 'a.py'), 'name': 'a.py',
                'relative': '.\a.py', 'added': 4, 'removed': 2,
                'line': 1, 'checkpoint': 'cp_x',
            }],
        }],
    }
    payload = desk._pi_session_payload(session)
    row = payload['messages'][0]
    assert row['files'][0]['name'] == 'a.py'
    assert row['files'][0]['added'] == 4
    assert row['files'][0]['removed'] == 2


def test_frontend_file_card_wiring():
    chat = (ROOT / 'jslib/src/desk/pi-chat.ts').read_text(encoding='utf-8')
    panel = (ROOT / 'jslib/src/desk/editor-panel.ts').read_text(
        encoding='utf-8')
    css = ((ROOT / 'jslib/src/desk/desk.css').read_text(encoding='utf-8') + (ROOT / 'jslib/src/desk/desk-pages.css').read_text(encoding='utf-8'))
    assert 'fileChangesCard(' in chat
    assert 'desk-pi-files-changed' in chat
    assert 'desk-pi-file-row' in chat
    # ★ 要求 5：点「文件已更改」→ 分屏并在另一个 pane 打开 ✓
    flat = ' '.join(panel.split())
    assert ('onOpenFile: (path, line) => '
            'this._openAt(path, line || 0, true),') in flat
    assert 'normalizeFileChanges(patch.files)' in chat
    assert '.desk-pi-files-changed {' in css
    assert '.desk-pi-files-changed.open .desk-pi-files-body' in css
    built = (ROOT / 'pylightcharts/js/desk-pi.js').read_text(encoding='utf-8')
    assert 'desk-pi-files-changed' in built
    assert '个文件已更改' in built
