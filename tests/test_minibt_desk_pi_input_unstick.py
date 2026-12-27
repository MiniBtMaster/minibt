"""PI 输入框卡在「交互中」修复：发件箱线程安全 + start 顺序 + final usage 兜底。"""
import os
import pathlib
import sys
import threading
import time
from desk_source import legacy_app_source

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _load(name):
    return (ROOT / name).read_text(encoding='utf-8')


def test_outbox_lock_keeps_all_background_pushes(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_PREFS', str(tmp_path / 'prefs.json'))
    monkeypatch.setenv('MINIBT_DESK_WORKSPACE', str(tmp_path / 'ws.json'))
    monkeypatch.setenv('MINIBT_AI_DIR', str(tmp_path / 'ai'))
    monkeypatch.setenv('MINIBT_DESK_CHECKPOINTS', str(tmp_path / 'cp'))
    monkeypatch.setenv('MINIBT_DESK_NO_BRIDGE', '1')
    monkeypatch.setenv('MINIBT_NO_GUI', '1')
    from minibt.desk.app import Desk
    desk = Desk(offline=True, log_to_stdout=False)
    received = []
    desk._push_now = lambda patch: received.append(patch)
    total = 800
    errors = []

    def producer():
        try:
            for index in range(total):
                desk.push({'type': 'outbox_test', 'n': index})
        except Exception as error:                           # noqa: BLE001
            errors.append(error)

    thread = threading.Thread(target=producer, daemon=True)
    thread.start()
    deadline = time.time() + 8
    while thread.is_alive() or desk._outbox:
        desk.flush_outbox()
        if time.time() > deadline:
            break
    thread.join(timeout=3)
    desk.flush_outbox()
    assert not errors
    got = sorted(int(p.get('n')) for p in received
                 if p.get('type') == 'outbox_test')
    assert got == list(range(total))


def test_start_event_pushed_before_worker_and_registered_before_thread():
    app = legacy_app_source()
    block = app.split('def _on_pi_send(', 1)[1].split('def _on_pi_probe_window', 1)[0]
    start_at = block.rfind("self.push({'type': 'pi_event', 'id': session_id, 'event': 'start'")
    run_at = block.rfind('_agent.start_run(self, session, config, text')
    assert start_at >= 0 and run_at >= 0 and start_at < run_at
    agent = _load('minibt/desk/agent.py')
    fn = agent.split('def start_run(', 1)[1].split('def truncate_for_regenerate', 1)[0]
    assert fn.index('register(run)') < fn.index('threading.Thread(')


def test_final_usage_marked_and_frontend_unsticks_input():
    agent = _load('minibt/desk/agent.py')
    assert 'self.publish_context(None, final=True)' in agent
    assert "**({'final': True} if final else {})" in agent
    chat = _load('jslib/src/desk/pi-chat.ts')
    assert 'patch.final === true && this.streaming' in chat
    assert 'try { this._attachFileSummary(files); } catch' in chat
    assert '} finally {' in chat
    app = legacy_app_source()
    assert 'self._outbox_lock = threading.RLock()' in app
    assert 'with lock:' in app
    chat2 = _load('jslib/src/desk/pi-chat.ts')
    assert "this.options.onCommand('pi_history'" not in chat2
    agent2 = _load('minibt/desk/agent.py')
    fin = agent2.split('def run(self) -> None:', 1)[1].split('def _inject_tool_image', 1)[0]
    assert fin.index('unregister(self.session_id)') < fin.index('_publish_final_context()')
