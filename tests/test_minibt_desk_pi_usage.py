"""D2：PI 用量 / 月度预算统计 ✓"""
from __future__ import annotations

import json

from minibt.desk import agent, pi_usage, user_prefs


def _isolate(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_PI_USAGE', str(tmp_path / 'usage.json'))
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    user_prefs._SETTINGS_CACHE['sig'] = None
    user_prefs._SETTINGS_CACHE['values'] = None
    return tmp_path


def test_usage_summary_grouping_and_filters(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    assert pi_usage.summary(period='all')['totals']['calls'] == 0
    pi_usage.record_usage(
        session_id='s1', run_id='r1', turn=0, model='model-a',
        provider='openai', usage={'prompt': 100, 'completion': 20,
                                  'cached': 10, 'total': 120, 'cost': 0.1})
    pi_usage.record_usage(
        session_id='s1', run_id='r1', turn=1, model='model-b',
        provider='openai', usage={'prompt': 50, 'completion': 5,
                                  'total': 55, 'cost': 0.2})
    pi_usage.record_usage(
        session_id='s2', run_id='r2', turn=0, model='model-a',
        provider='deepseek', usage={'prompt': 30, 'completion': 3,
                                    'total': 33, 'cost': 0.3})
    data = pi_usage.summary(period='all')
    totals = data['totals']
    assert totals['calls'] == 3
    assert totals['prompt'] == 180 and totals['completion'] == 28
    assert totals['total'] == 208
    assert abs(totals['cost'] - 0.6) < 1e-8
    assert abs(data['by_model']['model-a']['cost'] - 0.4) < 1e-8
    assert abs(data['by_session']['s1']['cost'] - 0.3) < 1e-8
    assert abs(data['by_run']['r1']['cost'] - 0.3) < 1e-8
    assert sum(item['calls'] for item in data['by_day'].values()) == 3
    # 过滤：今日包含全部；会话 / run 过滤
    assert pi_usage.summary(period='today')['totals']['calls'] == 3
    assert pi_usage.summary(period='all', session_id='s1')['totals']['calls'] == 2
    assert pi_usage.summary(period='all', run_id='r2')['totals']['calls'] == 1
    # 存储文件可读，含 3 条记录
    saved = json.loads((tmp_path / 'usage.json').read_text(encoding='utf-8'))
    assert len(saved['records']) == 3


def test_budget_limits_and_persistence(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    pi_usage.record_usage(session_id='s', run_id='r', model='m',
                          usage={'prompt': 1000, 'completion': 100,
                                 'total': 1100, 'cost': 0.6})
    state = pi_usage.check_budget()
    assert state['blocked'] is False and state['cost_limit'] == 0
    result = pi_usage.set_budget(cost=0.5, tokens=0)
    assert result['ok'] and result['budget']['blocked'] is True
    assert '费用' in result['budget']['reason']
    assert pi_usage.check_budget()['blocked'] is True
    result = pi_usage.set_budget(cost=10, tokens=500)
    assert result['ok'] and result['budget']['blocked'] is True
    assert 'token' in result['budget']['reason']
    result = pi_usage.set_budget(cost=10, tokens=0)
    assert result['ok'] and result['budget']['blocked'] is False
    values = user_prefs.settings()
    assert values['pi_budget_monthly_cost'] == 10
    assert values['pi_budget_monthly_tokens'] == 0
    # 清空统计
    assert pi_usage.clear_usage()['cleared'] is True
    assert pi_usage.summary(period='all')['totals']['calls'] == 0


def test_agent_run_track_usage_and_budget_block(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    monkeypatch.setattr(agent, 'SESSIONS_DIR', str(tmp_path / 'sessions'))
    pushes = []
    desk = type('Desk', (), {})()
    desk.push = lambda payload=None: pushes.append(payload)
    session = agent.create_session(str(tmp_path), title='usage')
    session['messages'] = [{'role': 'user', 'content': 'hi'}]
    run = agent.AgentRun(
        desk, session,
        {'model': 'model-x', 'price_in': 1.0, 'price_out': 2.0},
        'hi', event_type='pi_event')
    run.save = lambda messages: None
    round_usage = run.track_usage(
        {'prompt_tokens': 1000, 'completion_tokens': 500,
         'total_tokens': 1500}, session['messages'])
    assert round_usage['prompt'] == 1000
    assert round_usage['cost'] > 0
    data = pi_usage.summary(period='all')
    assert data['totals']['calls'] == 1
    assert data['totals']['prompt'] == 1000
    assert data['by_run'].get(run.run_id)
    # 预算设为 0.0001 → 下一次 AgentRun 在调模型前被拦截
    pi_usage.set_budget(cost=0.0001, tokens=0)
    called = []

    def fail_chat(*args, **kwargs):
        called.append(True)
        return {'ok': True, 'content': 'should not run', 'tool_calls': []}

    monkeypatch.setattr(agent, 'chat_once', fail_chat)
    pushes.clear()
    run2 = agent.AgentRun(
        desk, session, {'model': 'model-x'}, 'hi', event_type='pi_event')
    run2.save = lambda messages: None
    run2.run()
    assert not called
    assert any(p.get('event') == 'error'
               and '预算' in str(p.get('error') or '') for p in pushes)
    assert any(p.get('event') == 'done' and p.get('budget_blocked')
               for p in pushes)


def test_desk_pi_usage_handler(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    monkeypatch.setenv('MINIBT_DESK_WORKSPACE', str(tmp_path / 'ws.json'))
    monkeypatch.setenv('MINIBT_NO_GUI', '1')
    from minibt.desk.app import Desk
    pi_usage.record_usage(session_id='s', run_id='r', model='m',
                          usage={'prompt': 10, 'completion': 2,
                                 'total': 12, 'cost': 0.01})
    desk = Desk(offline=True)
    pushes = []
    desk.push = lambda payload=None: pushes.append(payload)
    desk._on_pi_usage({'action': 'summary', 'period': 'all'})
    summary = [p for p in pushes if p.get('type') == 'pi_usage'][-1]
    assert summary['action'] == 'summary'
    assert summary['totals']['calls'] == 1
    assert 'recent' in summary and summary['recent']
    desk._on_pi_usage({'action': 'set_budget', 'cost': 0.5, 'tokens': 100})
    saved = [p for p in pushes if p.get('type') == 'pi_usage'][-1]
    assert saved['action'] == 'set_budget' and saved['ok']
    assert saved['budget']['cost_limit'] == 0.5
    assert 'summary' in saved
    desk._on_pi_usage({'action': 'clear'})
    cleared = [p for p in pushes if p.get('type') == 'pi_usage'][-1]
    assert cleared['action'] == 'clear' and cleared['cleared'] is True


def test_frontend_pi_usage_wiring():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1]
    chat = (root / 'jslib/src/desk/pi-chat.ts').read_text(encoding='utf-8')
    panel = (root / 'jslib/src/desk/editor-panel.ts').read_text(
        encoding='utf-8')
    app = (root / 'jslib/src/desk/app.ts').read_text(encoding='utf-8')
    css = (root / 'jslib/src/desk/desk.css').read_text(encoding='utf-8')
    commands = (root / 'minibt/desk/command_table.py').read_text(
        encoding='utf-8')
    for token in ("chip(p8T('用量')", 'applyUsageSummary', 'desk-pi-usage-panel',
                  '保存预算', '清空统计'):
        assert token in chat, token
    assert "kind === 'pi_usage'" in panel
    assert 'applyUsageSummary' in panel
    assert "case 'pi_usage':" in app
    assert '.desk-pi-usage-panel' in css
    from minibt.desk.command_table import SPECS
    assert SPECS.get('pi_usage') == '_on_pi_usage'
    prefs = (root / 'minibt/desk/user_prefs.py').read_text(encoding='utf-8')
    assert 'pi_budget_monthly_cost' in prefs
    assert 'pi_budget_monthly_tokens' in prefs
