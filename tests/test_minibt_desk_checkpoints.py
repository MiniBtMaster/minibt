"""编辑器文件检查点：保存 / 列表 / 差异 / 回退 ✓"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _setup(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_CHECKPOINTS', str(tmp_path / 'cp'))
    from minibt.desk import checkpoints
    return checkpoints


def test_record_list_diff_and_restore(tmp_path, monkeypatch):
    cp = _setup(tmp_path, monkeypatch)
    target = tmp_path / 'a.py'
    target.write_text('one\ntwo\n', encoding='utf-8')
    meta = cp.record_change(
        target, 'one\ntwo\n', 'one\nTWO\nthree\n', source='pi',
        tool='write_file', session_id='s1', root=str(tmp_path))
    assert meta and meta['action'] == 'edit'
    assert meta['added'] >= 2 and meta['removed'] >= 1
    target.write_text('one\nTWO\nthree\n', encoding='utf-8')
    items = cp.list_checkpoints(path=str(target))
    assert len(items) == 1 and items[0]['id'] == meta['id']
    assert 'before' not in items[0]
    diff = cp.diff_payload(meta['id'])
    assert diff['before'] == 'one\ntwo\n'
    assert diff['after'] == 'one\nTWO\nthree\n'
    restored = cp.restore_checkpoint(meta['id'])
    assert restored and restored['ok'] and restored['deleted'] is False
    assert target.read_text(encoding='utf-8') == 'one\ntwo\n'
    # 回退本身也生成一条新检查点
    after = cp.list_checkpoints(path=str(target))
    assert len(after) == 2
    assert any(item['source'] == 'restore' for item in after)


def test_restore_created_file_and_skip_same(tmp_path, monkeypatch):
    cp = _setup(tmp_path, monkeypatch)
    created = tmp_path / 'new.py'
    assert cp.record_change(created, 'x', 'x', source='editor') is None
    meta = cp.record_change(created, None, 'hello\n', source='pi',
                            tool='write_file')
    assert meta and meta['action'] == 'create'
    created.write_text('hello\n', encoding='utf-8')
    restored = cp.restore_checkpoint(meta['id'])
    assert restored and restored['deleted'] is True
    assert not created.exists()
    assert cp.diff_payload('not-an-id') is None
    assert cp.get_checkpoint('../../etc/passwd') is None


def test_editor_save_and_agent_write_emit_checkpoints(tmp_path, monkeypatch):
    import json
    cp = _setup(tmp_path, monkeypatch)
    from minibt.desk import agent
    target = tmp_path / 'follow.py'
    target.write_text('one\ntwo\n', encoding='utf-8')
    desk = type('Desk', (), {})()
    pushes = []
    desk.push = lambda payload=None: pushes.append(payload)
    run = agent.AgentRun(
        desk, {'id': 's-follow', 'cwd': str(tmp_path), 'messages': []},
        {'model': 'test'}, 'hi', event_type='pi_event')
    run.save = lambda messages: None
    replies = iter([
        {'ok': True, 'content': '', 'tool_calls': [
            {'id': '1', 'name': 'write_file',
             'arguments': json.dumps({'path': 'follow.py',
                                      'content': 'one\nTWO\n'})}]},
        {'ok': True, 'content': 'done', 'tool_calls': []},
    ])
    monkeypatch.setattr(agent, 'chat_once', lambda *a, **k: next(replies))
    run.run()
    follows = [p for p in pushes if p.get('event') == 'follow']
    assert follows and follows[0].get('checkpoint')
    items = cp.list_checkpoints(path=str(target))
    assert items and items[0]['source'] == 'pi'
    assert items[0]['tool'] == 'write_file'
    diff = cp.diff_payload(follows[0]['checkpoint'])
    assert diff and diff['before'].splitlines() == ['one', 'two']
    assert diff['after'].splitlines() == ['one', 'TWO']


def test_frontend_diff_and_checkpoint_wiring():
    panel = (ROOT / 'jslib/src/desk/editor-panel.ts').read_text(
        encoding='utf-8')
    bundle = (ROOT / 'jslib/src/desk/editor-bundle.ts').read_text(
        encoding='utf-8')
    merge_bundle = (ROOT / 'jslib/src/desk' /
                    'editor-merge-bundle.ts').read_text(encoding='utf-8')
    app = (ROOT / 'jslib/src/desk/app.ts').read_text(encoding='utf-8')
    css = ((ROOT / 'jslib/src/desk/desk.css').read_text(encoding='utf-8') + (ROOT / 'jslib/src/desk/desk-pages.css').read_text(encoding='utf-8'))
    assert 'unifiedMergeView' in merge_bundle
    assert 'desk-editor-merge.js' in bundle
    assert 'showDiff(original: string, interactive?: boolean)' in bundle
    assert 'clearDiff: () =>' in bundle
    assert 'checkpoint_list' in panel and 'checkpoint_restore' in panel
    assert 'setCheckpoints(' in panel
    assert 'applyCheckpointDiff(' in panel
    assert 'applyCheckpointRestored(' in panel
    assert 'desk-diff-banner' in panel and '.desk-diff-banner' in css
    assert 'cm-changedLine' in css
    assert "case 'checkpoints':" in app
    assert "case 'checkpoint_diff':" in app
    assert "case 'checkpoint_restored':" in app
    built = (ROOT / 'pylightcharts/js/desk.js').read_text(encoding='utf-8')
    assert 'checkpoint_restore' in built

def test_editor_save_hook_records_checkpoint(tmp_path, monkeypatch):
    import importlib
    monkeypatch.setenv('MINIBT_DESK_PREFS', str(tmp_path / 'prefs.json'))
    monkeypatch.setenv('MINIBT_DESK_WORKSPACE', str(tmp_path / 'ws.json'))
    monkeypatch.setenv('MINIBT_DESK_CHECKPOINTS', str(tmp_path / 'cp'))
    monkeypatch.setenv('MINIBT_NO_GUI', '1')
    from minibt.desk import user_prefs
    importlib.reload(user_prefs)
    from minibt.desk import personal
    from minibt.desk import checkpoints
    from minibt.desk.app import Desk
    target = tmp_path / 'note.txt'
    target.write_text('old\n', encoding='utf-8')
    personal.remember_opened(str(target))
    desk = Desk(offline=True)
    pushes = []
    desk.push = lambda payload=None: pushes.append(payload)
    desk.push_log = lambda *a, **k: None
    desk._on_editor_save({'path': str(target), 'text': 'new\n'})
    assert target.read_text(encoding='utf-8') == 'new\n'
    items = checkpoints.list_checkpoints(path=str(target))
    assert items and items[0]['source'] == 'editor'
    assert items[0]['tool'] == 'editor_save'
    assert any(p.get('type') == 'editor_saved' for p in pushes)

