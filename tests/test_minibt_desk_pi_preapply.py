"""Cline 式修改前预览（pi_preapply_diff，默认关闭）✓"""
import importlib
import json
import sys
import threading
import time
from pathlib import Path

from desk_source import legacy_settings_source

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _env(tmp_path, monkeypatch, enabled=True):
    monkeypatch.setenv('MINIBT_DESK_PREFS', str(tmp_path / 'prefs.json'))
    monkeypatch.setenv('MINIBT_DESK_WORKSPACE', str(tmp_path / 'ws.json'))
    monkeypatch.setenv('MINIBT_DESK_CHECKPOINTS', str(tmp_path / 'cp'))
    monkeypatch.setenv('MINIBT_NO_GUI', '1')
    from minibt.desk import user_prefs
    importlib.reload(user_prefs)
    user_prefs.set_setting('pi_preapply_diff', enabled)
    from minibt.desk import checkpoints
    from minibt.desk import pi_proposal
    from minibt.desk import agent
    return user_prefs, checkpoints, pi_proposal, agent


def _start_write(agent, tmp_path, monkeypatch, target, new_text):
    desk = type('Desk', (), {})()
    pushes = []
    desk.push = lambda payload=None: pushes.append(payload)
    session = {'id': 's-pre', 'cwd': str(tmp_path), 'messages': []}
    run = agent.AgentRun(desk, session, {'model': 'test'}, 'hi',
                         event_type='pi_event')
    run.save = lambda messages: None
    replies = iter([
        {'ok': True, 'content': '', 'tool_calls': [
            {'id': '1', 'name': 'write_file',
             'arguments': json.dumps({'path': 'target.txt',
                                      'content': new_text})}]},
        {'ok': True, 'content': 'done', 'tool_calls': []},
    ])
    monkeypatch.setattr(agent, 'chat_once', lambda *a, **k: next(replies))
    thread = threading.Thread(target=run.run, daemon=True)
    thread.start()
    proposal = None
    for _ in range(80):
        proposal = next((p for p in pushes
                         if p.get('type') == 'pi_proposal'), None)
        if proposal:
            break
        time.sleep(0.05)
    assert proposal, 'proposal not emitted'
    return run, thread, pushes, proposal


def test_preapply_setting_default_off_and_persists(tmp_path, monkeypatch):
    prefs, _cp, _pp, _agent = _env(tmp_path, monkeypatch, enabled=False)
    assert 'pi_preapply_diff' in prefs.SETTING_KEYS
    assert prefs.settings().get('pi_preapply_diff') is False
    values = prefs.set_setting('pi_preapply_diff', True)
    assert values.get('pi_preapply_diff') is True


def test_proposal_accept_writes_final_text_and_checkpoint(tmp_path, monkeypatch):
    _prefs, cp, pp, agent = _env(tmp_path, monkeypatch, enabled=True)
    target = tmp_path / 'target.txt'
    target.write_text('one\ntwo\n', encoding='utf-8')
    run, thread, pushes, proposal = _start_write(
        agent, tmp_path, monkeypatch, target, 'one\nTWO\nthree\n')
    assert target.read_text(encoding='utf-8') == 'one\ntwo\n'  # 尚未写盘
    assert proposal['exists'] is True
    assert proposal['path'] == str(target)
    assert pp.resolve(proposal['proposal_id'], True,
                      'one\nEDITED\nthree\n') is True
    thread.join(timeout=5)
    assert not thread.is_alive()
    assert target.read_text(encoding='utf-8') == 'one\nEDITED\nthree\n'
    closed = [p for p in pushes if p.get('type') == 'pi_proposal_closed']
    assert closed and closed[-1]['accept'] is True and closed[-1]['ok'] is True
    assert closed[-1].get('checkpoint', {}).get('id')
    items = cp.list_checkpoints(path=str(target))
    assert items and items[0]['source'] == 'pi'
    assert any(p.get('event') == 'tool_result'
               and '按用户确认应用' in str(p.get('text') or '')
               for p in pushes)


def test_proposal_reject_and_cancel_leave_file_unchanged(tmp_path, monkeypatch):
    _prefs, cp, pp, agent = _env(tmp_path, monkeypatch, enabled=True)
    target = tmp_path / 'target.txt'
    target.write_text('old\n', encoding='utf-8')
    run, thread, pushes, proposal = _start_write(
        agent, tmp_path, monkeypatch, target, 'new\n')
    assert pp.resolve(proposal['proposal_id'], False) is True
    thread.join(timeout=5)
    assert target.read_text(encoding='utf-8') == 'old\n'
    closed = [p for p in pushes if p.get('type') == 'pi_proposal_closed']
    assert closed and closed[-1]['accept'] is False
    assert not cp.list_checkpoints(path=str(target))
    assert any('拒绝' in str(p.get('text') or '')
               for p in pushes if p.get('event') == 'tool_result')
    # 等待中被停止 → 取消写盘
    run2, thread2, pushes2, proposal2 = _start_write(
        agent, tmp_path, monkeypatch, target, 'new2\n')
    run2.cancelled = True
    thread2.join(timeout=5)
    assert target.read_text(encoding='utf-8') == 'old\n'
    closed2 = [p for p in pushes2 if p.get('type') == 'pi_proposal_closed']
    assert closed2 and closed2[-1]['reason'] == 'cancelled'


def test_preapply_default_off_writes_directly(tmp_path, monkeypatch):
    _prefs, cp, _pp, agent = _env(tmp_path, monkeypatch, enabled=False)
    target = tmp_path / 'target.txt'
    target.write_text('old\n', encoding='utf-8')
    desk = type('Desk', (), {})()
    pushes = []
    desk.push = lambda payload=None: pushes.append(payload)
    run = agent.AgentRun(
        desk, {'id': 's-direct', 'cwd': str(tmp_path), 'messages': []},
        {'model': 'test'}, 'hi', event_type='pi_event')
    run.save = lambda messages: None
    replies = iter([
        {'ok': True, 'content': '', 'tool_calls': [
            {'id': '1', 'name': 'write_file',
             'arguments': json.dumps({'path': 'target.txt',
                                      'content': 'new\n'})}]},
        {'ok': True, 'content': 'done', 'tool_calls': []},
    ])
    monkeypatch.setattr(agent, 'chat_once', lambda *a, **k: next(replies))
    run.run()
    assert target.read_text(encoding='utf-8') == 'new\n'
    assert not any(p.get('type') == 'pi_proposal' for p in pushes)
    assert cp.list_checkpoints(path=str(target))


def test_frontend_proposal_wiring():
    panel = (ROOT / 'jslib/src/desk/editor-panel.ts').read_text(
        encoding='utf-8')
    bundle = (ROOT / 'jslib/src/desk/editor-bundle.ts').read_text(
        encoding='utf-8')
    settings = legacy_settings_source()
    app = (ROOT / 'jslib/src/desk/app.ts').read_text(encoding='utf-8')
    assert 'showDiff(original: string, interactive?: boolean)' in bundle
    assert "? t('editor.diff.accept') : t('editor.diff.reject');" in bundle
    assert 'pi_proposal_resolve' in panel
    assert "className = 'desk-diff-banner proposal'" in panel
    assert '应用修改' in panel and '拒绝' in panel
    assert "this._row('pi_preapply_diff', '修改前先预览（Cline 式）'" in settings
    assert "case 'pi_proposal':" in app
    assert "case 'pi_proposal_closed':" in app
    built = (ROOT / 'pylightcharts/js/desk.js').read_text(encoding='utf-8')
    assert 'pi_proposal_resolve' in built
