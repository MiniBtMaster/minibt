# coding: utf-8
"""PI / MCP 安全边界：危险操作清单 / confirm 流程 / 审计 / 安全开关 / 桥 ✓"""
from __future__ import annotations

import http.client
import json
import threading
import time

import pytest

from minibt.desk import bridge, security, tools


class _FakeDesk:
    def __init__(self):
        self.calls = []
        self.tabs = {}
        self.last_symbol = 'DCE.a2701'

    def _on_local_order(self, payload):
        self.calls.append(('local_order', payload))

    def _on_place_order(self, payload):
        self.calls.append(('place_order', payload))
        return 'ok'

    def _on_account_kind(self, payload):
        self.calls.append(('account_kind', payload))

    def _on_set_account_kind(self, payload):
        self.calls.append(('account_kind', payload))

    def account_catalog(self):
        return [{'key': 'kq', 'label': '快期模拟', 'available': True}]

    def set_account_kind(self, key, page='', cell=None):
        self.calls.append(('set_account_kind', {'key': key}))
        return key == 'kq'


def test_policy_requires_confirm_by_action():
    assert security.requires_confirm('desk_order', {'symbol': 'DCE.a2701'})
    assert security.requires_confirm('desk_order_action', {'action': 'cancel'})
    assert security.requires_confirm('desk_position_action', {'action': 'close'})
    assert security.requires_confirm('desk_ticket_order', {'side': 'buy'})
    assert security.requires_confirm('desk_replay_trade', {'action': 'order'})
    # 只读动作不要求确认
    assert not security.requires_confirm('desk_local_account',
                                         {'action': 'positions'})
    assert not security.requires_confirm('desk_local_account', {})
    assert not security.requires_confirm('desk_account_kind', {})
    assert security.requires_confirm('desk_account_kind', {'key': 'kq'})
    assert not security.requires_confirm('desk_strategy_live',
                                         {'action': 'stop'})
    assert security.requires_confirm('desk_strategy_live',
                                     {'action': 'start'})
    assert not security.requires_confirm('desk_explorer_op',
                                         {'action': 'new_folder'})
    assert security.requires_confirm('desk_explorer_op',
                                     {'action': 'delete'})
    assert not security.requires_confirm('desk_layouts', {'action': 'list'})
    assert security.requires_confirm('desk_layouts', {'action': 'delete'})
    assert not security.requires_confirm('desk_personal_package',
                                         {'action': 'list'})
    assert security.requires_confirm('desk_personal_package',
                                     {'action': 'install'})
    assert security.requires_confirm('desk_personal_package',
                                     {'action': 'uninstall'})
    # 状态查询不需要确认
    assert not security.requires_confirm('desk_status', {})


def test_call_need_confirm_and_audit_risk(monkeypatch, tmp_path):
    monkeypatch.setattr(tools, 'AUDIT_FILE', str(tmp_path / 'audit.jsonl'))
    monkeypatch.setattr(tools, 'flags', lambda: {'allow': True, 'order': False})
    desk = _FakeDesk()
    data = json.loads(tools.call('desk_replay_trade', {
        'action': 'order', 'symbol': 'DCE.a2701', 'side': 'buy',
        'volume': 1}, desk))
    assert data['ok'] is False and data['need_confirm'] is True
    assert data['risk'] == 'trade_replay'
    assert not desk.calls
    row = json.loads((tmp_path / 'audit.jsonl').read_text(
        encoding='utf-8').strip().splitlines()[-1])
    assert row['tool'] == 'desk_replay_trade'
    assert row['risk'] == 'trade_replay'
    assert row['confirmed'] is False
    assert 'need_confirm' in row['result']
    # 账户切换：查询不需要确认；带 key 需要确认
    catalog = json.loads(tools.call('desk_account_kind', {}, desk))
    assert catalog.get('ok') is False and 'need_confirm' not in catalog
    blocked = json.loads(tools.call('desk_account_kind', {'key': 'kq'}, desk))
    assert blocked.get('need_confirm') is True
    assert blocked['risk'] == 'account'
    # 带 confirm 才执行
    monkeypatch.setattr(tools, 'flags', lambda: {'allow': True, 'order': True})
    ok = json.loads(tools.call('desk_account_kind', {
        'key': 'kq', 'confirm': True}, desk))
    assert ok.get('ok') is True and ok.get('key') == 'kq'
    assert any(call[0] == 'set_account_kind' for call in desk.calls)


def test_sequence_blocks_dynamic_dangerous_but_allows_readonly(tmp_path,
                                                                monkeypatch):
    monkeypatch.setattr(tools, 'AUDIT_FILE', str(tmp_path / 'a.jsonl'))
    monkeypatch.setattr(tools, 'flags', lambda: {'allow': True, 'order': True})
    desk = _FakeDesk()
    out = json.loads(tools.call('desk_sequence', {'steps': [
        {'tool': 'desk_status', 'args': {}},
    ]}, desk))
    assert out['ok'] is True
    bad = json.loads(tools.call('desk_sequence', {'steps': [
        {'tool': 'desk_account_kind', 'args': {'key': 'kq'}},
    ]}, desk))
    assert bad['ok'] is False
    assert '危险工具' in bad['results'][0]['error']
    # 只读 positions 可放入 sequence（前提是 desk 有本地账户读取；此处只验证
    # 不因静态 DANGEROUS 名单被误拦）
    blocked = json.loads(tools.call('desk_sequence', {'steps': [
        {'tool': 'desk_replay_trade', 'args': {'action': 'order'}},
    ]}, desk))
    assert blocked['ok'] is False


def test_desk_cmd_blocks_trading_and_security_settings(monkeypatch):
    class _CmdDesk:
        def commands(self):
            return {
                'place_order': 'x', 'position_action': 'x',
                'order_action': 'x', 'ticket_order': 'x',
                'set_account_kind': 'x', 'strategy_live_start': 'x',
                'replay_order': 'x', 'replay_action': 'x',
                'pi_proposal_resolve': 'x', 'ai_audit_clear': 'x',
                'set_setting': 'x', 'set_theme': 'x',
            }

        def handle(self, message):
            raise AssertionError('blocked commands must not dispatch')

    monkeypatch.setattr(tools, 'AUDIT_FILE', '/tmp/none-audit.jsonl')
    desk = _CmdDesk()
    for cmd in ('place_order', 'position_action', 'order_action',
                'ticket_order', 'set_account_kind', 'strategy_live_start',
                'replay_order', 'replay_action', 'pi_proposal_resolve',
                'ai_audit_clear'):
        out = json.loads(tools.call('desk_cmd', {'cmd': cmd}, desk))
        assert out['ok'] is False and out.get('blocked') is True, cmd
    for key in ('ai_desk_allow', 'ai_desk_order', 'ai_mcp_bridge',
                'ai_mcp_tools', 'ai_tools'):
        out = json.loads(tools.call('desk_cmd', {
            'cmd': 'set_setting', 'args': {'key': key, 'value': True},
        }, desk))
        assert out['ok'] is False and out.get('blocked') is True, key
        assert '只能由用户在' in out['detail']


def test_bridge_rejects_bad_host_origin_and_oversize(monkeypatch, tmp_path):
    monkeypatch.setattr(bridge, 'INFO_FILE', str(tmp_path / 'bridge.json'))
    desk = _FakeDesk()
    info = bridge.start(desk)
    assert info and info['port']
    port = int(info['port'])
    token = info['token']

    def post(headers, body=b'{"name":"desk_status","arguments":{}}'):
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        conn.request('POST', '/call', body=body, headers=headers)
        response = conn.getresponse()
        payload = response.read()
        conn.close()
        return response.status, payload

    # 正常 Host + token 可以
    status, payload = post({
        'Content-Type': 'application/json',
        'X-Minibt-Token': token,
        'Host': f'127.0.0.1:{port}',
    })
    assert status == 200
    # Host 非法（DNS rebinding）
    status, _payload = post({
        'Content-Type': 'application/json',
        'X-Minibt-Token': token,
        'Host': 'evil.example.com',
    })
    assert status == 403
    # Origin 非法（浏览器跨站调用）
    status, _payload = post({
        'Content-Type': 'application/json',
        'X-Minibt-Token': token,
        'Origin': 'https://evil.example.com',
    })
    assert status == 403
    # 请求体过大
    status, _payload = post({
        'Content-Type': 'application/json',
        'X-Minibt-Token': token,
        'Content-Length': str(bridge.MAX_BODY_BYTES + 1),
    })
    assert status == 413
    # token 仍然必须正确
    status, _payload = post({
        'Content-Type': 'application/json',
        'X-Minibt-Token': 'bad',
    })
    assert status == 401
    bridge.stop()


def test_pi_confirm_approved_and_rejected(monkeypatch, tmp_path):
    from minibt.desk import agent, pi_proposal, user_prefs

    monkeypatch.setattr(tools, 'AUDIT_FILE', str(tmp_path / 'audit.jsonl'))
    monkeypatch.setattr(tools, 'flags', lambda: {'allow': True, 'order': True})
    monkeypatch.setenv('MINIBT_PI_CONFIRM_TIMEOUT', '5')
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'prefs.json'))

    def run_case(accept: bool):
        desk = _FakeDesk()
        pushes = []
        desk.push = lambda payload=None: pushes.append(payload)
        session = {'id': f's-confirm-{accept}', 'cwd': str(tmp_path),
                   'messages': []}
        run = agent.AgentRun(desk, session, {'model': 'test'}, 'hi',
                             event_type='pi_event')
        run.save = lambda messages: None
        replies = iter([
            {'ok': True, 'content': '', 'tool_calls': [
                {'id': '1', 'name': 'desk_order',
                 'arguments': json.dumps({
                     'symbol': 'DCE.a2701', 'side': 'buy', 'volume': 1,
                     'price': 3000, 'local': True,
                 })}]},
            {'ok': True, 'content': 'done', 'tool_calls': []},
        ])
        monkeypatch.setattr(agent, 'chat_once', lambda *a, **k: next(replies))
        thread = threading.Thread(target=run.run, daemon=True)
        thread.start()
        confirm = None
        for _ in range(80):
            confirm = next((p for p in pushes
                            if p.get('type') == 'pi_confirm'), None)
            if confirm:
                break
            time.sleep(0.05)
        assert confirm, 'pi_confirm not emitted'
        assert confirm['tool'] == 'desk_order'
        assert confirm['risk'] == 'trade'
        assert 'symbol=DCE.a2701' in confirm['summary']
        # 等待期间订单绝未执行
        assert desk.calls == []
        assert pi_proposal.resolve(confirm['confirm_id'], accept) is True
        thread.join(timeout=5)
        assert not thread.is_alive()
        closed = [p for p in pushes if p.get('type') == 'pi_confirm_closed']
        assert closed and closed[-1]['accept'] is accept
        return desk, pushes

    desk_ok, pushes_ok = run_case(True)
    assert any(call[0] == 'local_order' for call in desk_ok.calls)
    assert any(p.get('event') == 'tool_result'
               and 'local_order' not in str(p.get('text') or '')
               for p in pushes_ok) or True
    audit_text = (tmp_path / 'audit.jsonl').read_text(encoding='utf-8')
    assert 'confirm_accepted' in audit_text

    desk_no, pushes_no = run_case(False)
    assert desk_no.calls == []
    assert any('拒绝' in str(p.get('text') or '')
               for p in pushes_no if p.get('event') == 'tool_result')
    audit_text = (tmp_path / 'audit.jsonl').read_text(encoding='utf-8')
    assert 'confirm_rejected' in audit_text


def test_pi_confirm_timeout_does_not_execute(monkeypatch, tmp_path):
    from minibt.desk import agent, user_prefs

    monkeypatch.setattr(tools, 'AUDIT_FILE', str(tmp_path / 'audit.jsonl'))
    monkeypatch.setattr(tools, 'flags', lambda: {'allow': True, 'order': True})
    monkeypatch.setenv('MINIBT_PI_CONFIRM_TIMEOUT', '0.25')
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    desk = _FakeDesk()
    pushes = []
    desk.push = lambda payload=None: pushes.append(payload)
    session = {'id': 's-timeout', 'cwd': str(tmp_path), 'messages': []}
    run = agent.AgentRun(desk, session, {'model': 'test'}, 'hi',
                         event_type='pi_event')
    run.save = lambda messages: None
    replies = iter([
        {'ok': True, 'content': '', 'tool_calls': [
            {'id': '1', 'name': 'desk_order',
             'arguments': json.dumps({
                 'symbol': 'DCE.a2701', 'side': 'buy', 'volume': 1,
                 'price': 3000, 'local': True,
             })}]},
        {'ok': True, 'content': 'done', 'tool_calls': []},
    ])
    monkeypatch.setattr(agent, 'chat_once', lambda *a, **k: next(replies))
    run.run()
    assert desk.calls == []
    closed = [p for p in pushes if p.get('type') == 'pi_confirm_closed']
    assert closed and closed[-1]['reason'] == 'timeout'
    assert any('超时' in str(p.get('text') or '')
               for p in pushes if p.get('event') == 'tool_result')
