"""M6：外部信号通道（token / HMAC / 限流 / 去重 / 90 天历史）✓"""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from minibt.desk import external_signals as sig
from minibt.desk import tools as desk_tools
from minibt.desk import web as desk_web
from minibt.desk.ops import OpsService


class DeskStub:
    def __init__(self):
        self.pushed = []
        self.logs = []
        self.tabs = {}

    def push(self, patch):
        self.pushed.append(patch)

    def push_log(self, text, level='info'):
        self.logs.append((level, text))


def test_store_add_dedup_and_retention(tmp_path):
    store = sig.ExternalSignalStore(str(tmp_path / 'signals.jsonl'))
    now = time.time()
    first = store.add({'symbol': 'SHFE.rb2610', 'side': 'buy',
                       'price': 3500, 'volume': 2, 'id': 'a1'}, now=now)
    assert first['ok'] is True and first['duplicate'] is False
    assert first['item']['side'] == 'buy'
    # 同 id → 去重
    again = store.add({'symbol': 'SHFE.rb2610', 'side': 'buy',
                       'price': 3500, 'volume': 2, 'id': 'a1'}, now=now + 1)
    assert again['duplicate'] is True
    # 无 id、同内容短窗口 → 去重
    same = store.add({'symbol': 'SHFE.rb2610', 'side': '卖',
                      'price': 3501, 'volume': 3, 'time': int(now)},
                     now=now)
    same2 = store.add({'symbol': 'SHFE.rb2610', 'side': 'sell',
                       'price': 3501, 'volume': 3, 'time': int(now)},
                      now=now + 1)
    assert same['duplicate'] is False and same2['duplicate'] is True
    assert same['item']['side'] == 'sell'
    # 缺 symbol → 400
    bad = store.add({'side': 'buy'}, now=now)
    assert bad['ok'] is False and bad['status'] == 400
    # 90 天清理
    old = store.add({'symbol': 'OLD', 'side': 'buy', 'price': 1,
                     'time': int(now - 91 * 86400), 'id': 'old'},
                    now=now + 2)
    assert old['ok'] is True
    listed = store.list(limit=100)
    assert all(item['symbol'] != 'OLD' for item in listed['items'])
    assert store.stats()['total'] == 2
    # 落盘后重新加载还在
    reloaded = sig.ExternalSignalStore(str(tmp_path / 'signals.jsonl'))
    assert reloaded.list(limit=100)['total'] == 2


def test_service_auth_rate_limit_and_config(tmp_path):
    service = sig.SignalService(
        str(tmp_path / 'signals.jsonl'),
        config_path=str(tmp_path / 'signals_config.json'))
    assert service.verify() is False
    service.configure({'token': 'tok-1', 'secret': 's3cret',
                       'rate_limit': 2, 'rate_window': 60})
    assert service.snapshot()['has_token'] is True
    assert service.snapshot()['has_secret'] is True
    assert 'tok-1' not in json.dumps(service.snapshot())
    assert service.verify(token='tok-1') is True
    assert service.verify(token='wrong') is False
    body = b'{"symbol":"X","side":"buy","price":10}'
    signature = sig.sign('s3cret', body)
    assert service.verify(signature=signature, raw_body=body) is True
    assert service.verify(signature='sha256=' + signature,
                          raw_body=body) is True
    assert service.verify(signature='bad', raw_body=body) is False
    assert service.verify(extra_ok=True) is True

    now = time.time()
    assert service.ingest(
        {'symbol': 'X', 'side': 'buy', 'price': 10, 'id': '1'},
        source='src', now=now)['ok'] is True
    assert service.ingest(
        {'symbol': 'X', 'side': 'sell', 'price': 11, 'id': '2'},
        source='src', now=now)['ok'] is True
    limited = service.ingest(
        {'symbol': 'X', 'side': 'buy', 'price': 12, 'id': '3'},
        source='src', now=now)
    assert limited['ok'] is False and limited['status'] == 429
    # 另一个来源不受影响
    assert service.ingest(
        {'symbol': 'Y', 'side': 'buy', 'price': 20, 'id': '4'},
        source='other', now=now)['ok'] is True

    service.configure({'enabled': False})
    off = service.ingest({'symbol': 'Z', 'side': 'buy'}, now=now)
    assert off['ok'] is False and off['status'] == 503
    # 配置落盘后重新加载
    again = sig.SignalService(
        str(tmp_path / 'signals.jsonl'),
        config_path=str(tmp_path / 'signals_config.json'))
    assert again.snapshot()['enabled'] is False
    assert again.snapshot()['rate_limit'] == 2
    assert again.verify(token='tok-1') is True


def test_ops_ingest_signal_auth_push_and_alert_log(tmp_path, monkeypatch):
    desk = DeskStub()
    ops = OpsService(desk, root=str(tmp_path))
    monkeypatch.setattr(ops.notifier, 'send', lambda *a, **k: {'results': []})
    ops.signals.configure({'token': 'tok', 'rate_limit': 50})

    # 鉴权失败 → 401
    denied = ops.ingest_signal({'symbol': 'SHFE.rb2610', 'side': 'buy'},
                               token='bad', extra_token_ok=False)
    assert denied['ok'] is False and denied['status'] == 401
    assert not desk.pushed

    result = ops.ingest_signal(
        {'symbol': 'SHFE.rb2610', 'side': 'buy', 'price': 3500,
         'volume': 2, 'label': '突破', 'id': 'sig-1'},
        token='tok')
    assert result['ok'] is True
    item = result['item']
    assert item['symbol'] == 'SHFE.rb2610'
    assert item['side'] == 'buy'
    patch = [row for row in desk.pushed
             if row.get('type') == 'external_signal'][-1]
    assert patch['item']['id'] == 'sig-1'
    assert ops.alert_log.stats()['total'] == 1
    # 重复 id 不再推补丁 / 告警
    again = ops.ingest_signal(
        {'symbol': 'SHFE.rb2610', 'side': 'buy', 'price': 3500,
         'volume': 2, 'id': 'sig-1'}, token='tok')
    assert again['ok'] is True and again['duplicate'] is True
    assert len([row for row in desk.pushed
                if row.get('type') == 'external_signal']) == 1

    # HMAC 签名（不需要 token）
    raw = json.dumps({'symbol': 'DCE.pp2609', 'side': 'sell',
                      'price': 5000, 'id': 'sig-2'}).encode('utf-8')
    ops.signals.configure({'token': '', 'secret': 'abc'})
    signed = ops.ingest_signal(
        json.loads(raw.decode('utf-8')),
        signature=sig.sign('abc', raw), raw_body=raw)
    assert signed['ok'] is True
    assert ops.signals.store.stats()['total'] == 2

    # 命令入口：config / list / test / clear
    desk.handle = None
    ops.signals.configure({'secret': ''})
    desk.ops_view = lambda: ops  # type: ignore[attr-defined]
    # 直接调用命令处理器（Desk 混入方法）时依赖 ops_view
    from minibt.desk.commands_ops import OpsCommands

    class CmdDesk(DeskStub, OpsCommands):
        def ops_view(self):
            return ops

    cmd = CmdDesk()
    CmdDesk._on_external_signal(cmd, {'action': 'config', 'enabled': True,
                                      'rate_limit': 10})
    assert any(row.get('type') == 'external_signal_config'
               for row in cmd.pushed)
    CmdDesk._on_external_signal(cmd, {'action': 'list'})
    assert any(row.get('type') == 'external_signal'
               and row.get('total') == 2 for row in cmd.pushed)
    CmdDesk._on_external_signal(cmd, {'action': 'test',
                                      'symbol': 'SHFE.rb2610',
                                      'side': 'buy', 'price': 3501,
                                      'id': 'sig-3'})
    assert ops.signals.store.stats()['total'] == 3
    CmdDesk._on_external_signal(cmd, {'action': 'clear'})
    assert ops.signals.store.stats()['total'] == 0


def test_http_api_signal_route(tmp_path, monkeypatch):
    desk = DeskStub()
    desk.port = 0
    desk.url = ''
    desk._web_token = 'web-token'
    ops = OpsService(desk, root=str(tmp_path / 'ops'))
    monkeypatch.setattr(ops.notifier, 'send', lambda *a, **k: {'results': []})
    ops.signals.configure({'token': 'sig-token', 'secret': 'hmac-secret',
                           'rate_limit': 50})
    desk.ops_view = lambda: ops  # type: ignore[attr-defined]

    hub = desk_web._Hub()
    handler = desk_web._make_handler(desk, hub)
    server = desk_web._Server(('127.0.0.1', 0), handler)
    server.daemon_threads = True
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f'http://127.0.0.1:{port}/api/signal'
    try:
        def post(body: bytes, headers: dict):
            request = urllib.request.Request(
                base, data=body, headers={'Content-Type': 'application/json',
                                          **headers})
            return urllib.request.urlopen(request, timeout=5)

        body = json.dumps({'symbol': 'SHFE.rb2610', 'side': 'buy',
                           'price': 3500, 'id': 'http-1'}).encode('utf-8')
        # 无鉴权 → 401
        try:
            post(body, {})
            raise AssertionError('expected 401')
        except urllib.error.HTTPError as error:
            assert error.code == 401
        # 独立信号 token → 200
        with post(body, {'X-Desk-Token': 'sig-token'}) as response:
            assert response.status == 200
            answer = json.loads(response.read().decode('utf-8'))
        assert answer['ok'] is True
        assert answer['item']['symbol'] == 'SHFE.rb2610'
        # HMAC 签名（不需要 token）→ 200，且同 id 去重
        ops.signals.configure({'token': ''})
        headers = {'X-Desk-Signature': 'sha256=' + sig.sign('hmac-secret', body)}
        with post(body, headers) as response:
            answer = json.loads(response.read().decode('utf-8'))
        assert answer['ok'] is True and answer['duplicate'] is True
        # web token → 200
        body2 = json.dumps({'symbol': 'DCE.pp2609', 'side': 'sell',
                            'price': 5000, 'id': 'http-2'}).encode('utf-8')
        with post(body2, {'X-Desk-Token': 'web-token'}) as response:
            answer = json.loads(response.read().decode('utf-8'))
        assert answer['ok'] is True
        assert ops.signals.store.stats()['total'] == 2
    finally:
        server.shutdown()
        server.server_close()


def test_external_signal_tool(tmp_path, monkeypatch):
    desk = DeskStub()
    ops = OpsService(desk, root=str(tmp_path / 'ops'))
    monkeypatch.setattr(ops.notifier, 'send', lambda *a, **k: {'results': []})
    monkeypatch.setattr(desk_tools, 'AUDIT_FILE', str(tmp_path / 'audit.jsonl'))
    desk.ops_view = lambda: ops  # type: ignore[attr-defined]
    assert 'desk_external_signal' in desk_tools.NAMES

    result = json.loads(desk_tools.call('desk_external_signal', {
        'action': 'test', 'symbol': 'SHFE.rb2610', 'side': 'buy',
        'price': 3500, 'id': 'tool-1'}, desk, 't1'))
    assert result['ok'] is True
    listed = json.loads(desk_tools.call('desk_external_signal', {
        'action': 'list', 'limit': 10}, desk, 't1'))
    assert listed['ok'] is True and listed['total'] == 1
    cfg = json.loads(desk_tools.call('desk_external_signal', {
        'action': 'config', 'rate_limit': 7, 'enabled': True},
        desk, 't1'))
    assert cfg['ok'] is True and cfg['config']['rate_limit'] == 7
    cleared = json.loads(desk_tools.call('desk_external_signal', {
        'action': 'clear'}, desk, 't1'))
    assert cleared['ok'] is True and cleared['cleared'] == 1


def test_signal_subscriber_sse_ingest(tmp_path, monkeypatch):
    desk = DeskStub()
    ops = OpsService(desk, root=str(tmp_path / 'ops'))
    monkeypatch.setattr(ops.notifier, 'send', lambda *a, **k: {'results': []})
    payloads = [
        {'symbol': 'SHFE.rb2610', 'side': 'buy', 'price': 3500,
         'volume': 2, 'id': 'sub-1', 'label': '来自 SSE'},
    ]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.end_headers()
            for item in payloads:
                line = 'data: ' + json.dumps(item) + '\n\n'
                self.wfile.write(line.encode('utf-8'))
                self.wfile.flush()
            time.sleep(0.15)

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.daemon_threads = True
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        sub = ops.signal_subscriber
        try:
            sub.configure({'url': 'ftp://bad'})
            raise AssertionError('expected invalid url')
        except ValueError:
            pass
        snap = sub.configure({
            'url': f'http://127.0.0.1:{port}/signals', 'mode': 'sse',
            'source': 'ext-sse', 'headers': {'X-Test': '1'},
            'reconnect_min': 0.2, 'reconnect_max': 0.5,
        })
        assert snap['url'].endswith('/signals') and snap['mode'] == 'sse'
        assert snap['headers'] == {'X-Test': '1'}
        status = sub.start()
        assert status['running'] is True
        deadline = time.time() + 5
        while time.time() < deadline and not ops.signals.store.stats()['total']:
            time.sleep(0.05)
        assert ops.signals.store.stats()['total'] == 1
        listed = ops.signals.store.list(limit=10)['items'][0]
        assert listed['id'] == 'sub-1'
        assert listed['source'] == 'ext-sse'
        assert ops.alert_log.stats()['total'] == 1
        assert any(row.get('type') == 'external_signal'
                   for row in desk.pushed)
        after = sub.snapshot()
        assert after['messages'] >= 1
        assert after['connected'] in (True, False)
        stopped = sub.stop()
        assert stopped['running'] is False
        # 配置落盘后重新加载仍在
        from minibt.desk.signal_subscriber import SignalSubscriber
        again = SignalSubscriber(config_path=str(tmp_path / 'ops'
                                                  / 'signals_subscribe.json'))
        assert again.snapshot()['url'].endswith('/signals')
        assert again.snapshot()['source'] == 'ext-sse'
    finally:
        server.shutdown()
        server.server_close()


def test_subscription_commands(tmp_path, monkeypatch):
    desk = DeskStub()
    ops = OpsService(desk, root=str(tmp_path / 'ops'))
    monkeypatch.setattr(ops.notifier, 'send', lambda *a, **k: {'results': []})
    from minibt.desk.commands_ops import OpsCommands

    class CmdDesk(DeskStub, OpsCommands):
        def ops_view(self):
            return ops

    cmd = CmdDesk()
    CmdDesk._on_external_signal(cmd, {
        'action': 'subscribe_config', 'url': 'http://127.0.0.1:1/sse',
        'mode': 'sse', 'source': 'cmd-sub'})
    patch = [row for row in cmd.pushed
             if row.get('type') == 'external_signal_subscription'][-1]
    assert patch['url'].endswith('/sse') and patch['source'] == 'cmd-sub'
    CmdDesk._on_external_signal(cmd, {'action': 'subscribe_status'})
    patch = [row for row in cmd.pushed
             if row.get('type') == 'external_signal_subscription'][-1]
    assert patch['running'] is False
    CmdDesk._on_external_signal(cmd, {'action': 'subscribe_stop'})
    assert any(row.get('type') == 'external_signal_subscription'
               for row in cmd.pushed)
