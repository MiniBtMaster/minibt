"""P0-2：桌面本地 WebSocket 通道（合帧 / 二进制 / 回退）。"""
from __future__ import annotations

import base64
import json
import os
import socket
import threading
import time

from minibt.desk.binary import (decode_binary_patch,
                                encode_binary_patch)
from minibt.desk.ws import DeskSocketHub, coalesce_patches, patch_allowed_for_scope, patch_should_flush_now


class _Reader:
    def __init__(self, sock, initial: bytes = b''):
        self.sock = sock
        self.buf = bytearray(initial)

    def read_exact(self, size: int) -> bytes:
        while len(self.buf) < size:
            chunk = self.sock.recv(max(1024, size - len(self.buf)))
            if not chunk:
                raise EOFError('socket closed')
            self.buf.extend(chunk)
        out = bytes(self.buf[:size])
        del self.buf[:size]
        return out

    def read_frame(self):
        first, second = self.read_exact(2)
        opcode = first & 0x0F
        masked = bool(second & 0x80)
        length = second & 0x7F
        if length == 126:
            length = int.from_bytes(self.read_exact(2), 'big')
        elif length == 127:
            length = int.from_bytes(self.read_exact(8), 'big')
        mask = self.read_exact(4) if masked else b''
        payload = self.read_exact(length) if length else b''
        if masked and mask:
            payload = bytes(byte ^ mask[index % 4]
                            for index, byte in enumerate(payload))
        return opcode, payload


def _connect_ws(port: int, token: str):
    sock = socket.create_connection(('127.0.0.1', int(port)), timeout=5.0)
    key = base64.b64encode(os.urandom(16)).decode('ascii')
    request = (
        f'GET /ws?token={token} HTTP/1.1\r\n'
        f'Host: 127.0.0.1:{port}\r\n'
        'Upgrade: websocket\r\n'
        'Connection: Upgrade\r\n'
        f'Sec-WebSocket-Key: {key}\r\n'
        'Sec-WebSocket-Version: 13\r\n\r\n'
    ).encode('ascii')
    sock.sendall(request)
    buf = b''
    while b'\r\n\r\n' not in buf:
        part = sock.recv(4096)
        if not part:
            raise EOFError('handshake closed')
        buf += part
    head, rest = buf.split(b'\r\n\r\n', 1)
    assert b'101' in head, head
    return sock, _Reader(sock, rest)


def _send_text(sock, text: str) -> None:
    payload = text.encode('utf-8')
    mask = os.urandom(4)
    header = bytearray([0x81])
    size = len(payload)
    if size < 126:
        header.append(0x80 | size)
    elif size < 65536:
        header.append(0x80 | 126)
        header.extend(size.to_bytes(2, 'big'))
    else:
        header.append(0x80 | 127)
        header.extend(size.to_bytes(8, 'big'))
    header.extend(mask)
    masked = bytes(byte ^ mask[index % 4]
                   for index, byte in enumerate(payload))
    sock.sendall(bytes(header) + masked)


def _bars(count: int):
    return [{'time': 1_700_000_000 + index * 60, 'open': 100.0 + index,
             'high': 101.0 + index, 'low': 99.0 + index,
             'close': 100.5 + index, 'volume': 10.0}
            for index in range(count)]


class _FakeDesk:
    def __init__(self):
        self.commands = []
        self._lock = threading.Lock()
        self.event = threading.Event()

    def submit_command(self, message):
        with self._lock:
            self.commands.append(dict(message))
        self.event.set()


def test_binary_patch_roundtrip_for_kline_and_replay_cells():
    bars = _bars(200)
    patch = {
        'type': 'replay', 'symbol': 'SHFE.rb2610', 'cycles': [60],
        'bars': bars,
        'indicators': [{'key': 'MA20', 'kind': 'line',
                        'data': [[1_700_000_000 + i * 60, 100.0 + i]
                                 for i in range(150)]}],
        'cells': [{'cell': 0, 'symbol': 'SHFE.rb2610', 'bars': bars[:130],
                   'indicators': []}],
    }
    frame = encode_binary_patch(patch)
    assert frame is not None and frame.startswith(b'DSP1')
    decoded = decode_binary_patch(frame)
    assert decoded is not None
    assert decoded['type'] == 'replay'
    assert len(decoded['bars']) == 200
    assert decoded['bars'][-1]['close'] == 100.5 + 199
    assert len(decoded['indicators'][0]['data']) == 150
    assert decoded['indicators'][0]['data'][-1][1] == 100.0 + 149
    assert len(decoded['cells'][0]['bars']) == 130
    # 小数组继续走 JSON（不编码）
    tiny = {'type': 'kline', 'symbol': 'X', 'bars': _bars(10),
            'replace': True}
    assert encode_binary_patch(tiny) is None


def test_binary_patch_roundtrip_for_vp_matrix_and_series():
    import numpy as np
    matrix = np.arange(60 * 140, dtype=float).reshape(60, 140)
    lo = [100.0 + i for i in range(140)]
    hi = [200.0 + i for i in range(140)]
    times = [1_700_000_000 + i * 60 for i in range(140)]
    patch = {
        'type': 'indicator', 'symbol': 'X',
        'items': [{'key': 'vp:vp', 'kind': 'vp',
                   'vpMatrix': matrix.tolist(),
                   'vpLo': lo, 'vpHi': hi, 'vpTimes': times}],
    }
    frame = encode_binary_patch(patch)
    assert frame is not None and frame.startswith(b'DSP1')
    decoded = decode_binary_patch(frame)
    assert decoded is not None
    item = decoded['items'][0]
    assert len(item['vpMatrix']) == 60
    assert len(item['vpMatrix'][0]) == 140
    assert item['vpMatrix'][7][13] == float(matrix[7, 13])
    assert item['vpLo'][-1] == lo[-1]
    assert item['vpHi'][-1] == hi[-1]
    assert item['vpTimes'][-1] == times[-1]


def test_binary_patch_roundtrip_for_candle_indicator_data():
    """蜡烛型指标的 `[time, [o,h,l,c]]` 不能按普通 pairs 压成 `[time, null]` ✓"""
    data = [[1_700_000_000 + index * 60,
             [100.0 + index, 102.0 + index, 99.0 + index, 101.0 + index]]
            for index in range(150)]
    patch = {
        'type': 'local_indicator', 'symbol': 'test', 'cell': 0,
        'page': 'local:2',
        'items': [
            {'key': 'pi:cat/StyleZoo_Candle:candles', 'kind': 'candles',
             'data': data},
            {'key': 'pta_cci:cci', 'kind': 'line',
             'data': [[1_700_000_000 + index * 60, -50.0 + index]
                      for index in range(150)]},
        ],
    }
    frame = encode_binary_patch(patch)
    assert frame is not None and frame.startswith(b'DSP1')
    decoded = decode_binary_patch(frame)
    assert decoded is not None
    candle = decoded['items'][0]
    assert candle['kind'] == 'candles'
    assert len(candle['data']) == 150
    assert candle['data'][0][1] == [100.0, 102.0, 99.0, 101.0]
    assert candle['data'][-1][1] == [249.0, 251.0, 248.0, 250.0]
    line = decoded['items'][1]
    assert line['data'][-1] == [1_700_000_000 + 149 * 60, 99.0]


def test_binary_batch_roundtrip_preserves_candles():
    from minibt.desk.binary import decode_binary_batch, encode_binary_batch

    data = [[1_700_000_000 + index * 60,
             [10.0 + index, 12.0 + index, 9.0 + index, 11.0 + index]]
            for index in range(130)]
    patch = {'type': 'indicator', 'symbol': 'X',
             'items': [{'key': 'ST:candles', 'kind': 'candles',
                        'data': data}]}
    frame = encode_binary_batch([patch])
    assert frame is not None and frame.startswith(b'DSP2')
    decoded = decode_binary_batch(frame)
    assert len(decoded) == 1
    rows = decoded[0]['items'][0]['data']
    assert rows[-1] == [1_700_000_000 + 129 * 60,
                        [139.0, 141.0, 138.0, 140.0]]


def test_vp_bins_are_capped_at_500():
    import numpy as np
    from minibt.desk import indicator_catalog as cat

    assert cat.MAX_VP_BINS == 500
    matrix = np.tile(np.arange(1, 801, dtype=float), (3, 1))
    capped, cols = cat._cap_vp_matrix(matrix, cat.MAX_VP_BINS)
    assert cols == 500 and capped.shape == (3, 500)
    # 合并档位后总成交量守恒
    assert abs(capped.sum() - matrix.sum()) < 1e-6
    # 高价档（列号大）合并后的量大于低价档
    assert capped[0, -1] > capped[0, 0]


def test_coalesce_kline_delta_and_indicator_last():
    base = {'type': 'kline', 'symbol': 'X', 'replace': True,
            'bars': _bars(3)}
    delta1 = {'type': 'kline', 'symbol': 'X', 'replace': False,
              'bars': [{'time': 1_700_000_000 + 2 * 60, 'open': 1.0,
                        'high': 2.0, 'low': 0.5, 'close': 1.5,
                        'volume': 3.0}]}
    delta2 = {'type': 'kline', 'symbol': 'X', 'replace': False,
              'bars': [{'time': 1_700_000_000 + 3 * 60, 'open': 1.0,
                        'high': 2.0, 'low': 0.5, 'close': 1.8,
                        'volume': 4.0}]}
    merged = coalesce_patches([base, delta1, delta2])
    assert len(merged) == 1
    assert merged[0]['replace'] is True
    assert len(merged[0]['bars']) == 4
    assert merged[0]['bars'][-2]['close'] == 1.5
    assert merged[0]['bars'][-1]['time'] == 1_700_000_000 + 3 * 60

    ind1 = {'type': 'indicator', 'symbol': 'X', 'mode': 'last',
            'items': [{'key': 'MA5', 'kind': 'line',
                       'data': [[100, 1.0]]}]}
    ind2 = {'type': 'indicator', 'symbol': 'X', 'mode': 'last',
            'items': [{'key': 'MA5', 'kind': 'line',
                       'data': [[100, 1.1], [160, 1.2]]}]}
    merged_ind = coalesce_patches([ind1, ind2])
    assert len(merged_ind) == 1
    data = merged_ind[0]['items'][0]['data']
    assert len(data) == 2 and data[0] == [100, 1.1]


def test_patch_should_flush_now_flags_full_payloads():
    bars = [{'time': i, 'open': 1, 'high': 2, 'low': 0.5, 'close': 1.5,
             'volume': 1} for i in range(100)]
    items = [{'key': 'MA20', 'kind': 'line',
              'data': [[i, 1.0] for i in range(100)]}]
    assert patch_should_flush_now({
        'type': 'kline', 'replace': True, 'bars': bars}) is True
    assert patch_should_flush_now({
        'type': 'kline', 'replace': False, 'bars': bars}) is False
    assert patch_should_flush_now({
        'type': 'kline', 'replace': True, 'bars': bars[:2]}) is False
    assert patch_should_flush_now({
        'type': 'indicator', 'items': items}) is True
    assert patch_should_flush_now({
        'type': 'indicator', 'mode': 'last', 'items': items}) is False
    assert patch_should_flush_now({
        'type': 'indicator', 'mode': 'last',
        'items': [{'key': 'MA20', 'data': [[1, 1.0]]}]}) is False
    assert patch_should_flush_now({
        'type': 'local_kline', 'bars': bars}) is True
    assert patch_should_flush_now({
        'type': 'local_kline', 'bars': bars[:2]}) is False
    assert patch_should_flush_now({
        'type': 'local_indicator', 'items': items}) is True
    assert patch_should_flush_now({
        'type': 'local_indicator', 'mode': 'last',
        'items': items}) is False
    assert patch_should_flush_now({
        'type': 'local_indicator',
        'items': [{'key': 'MA20', 'data': [[1, 1.0]]}]}) is False
    assert patch_should_flush_now({
        'type': 'layout', 'symbol': 'X', 'count': 9}) is True
    assert patch_should_flush_now({'type': 'log', 'text': 'hi'}) is True


def test_ws_hub_flushes_full_patch_immediately():
    class _Client:
        id = 1
        alive = True
        scope = None

        def __init__(self):
            self.times = []
            self.frames = []

        def send_text(self, text):
            self.times.append(time.perf_counter())
            self.frames.append(('text', text))

        def send_binary(self, data):
            self.times.append(time.perf_counter())
            self.frames.append(('binary', data))

    hub = DeskSocketHub(object(), batch_interval=0.5, token='tok-urgent')
    client = _Client()
    hub._clients[1] = client
    flusher = threading.Thread(target=hub._flush_loop, daemon=True)
    flusher.start()
    try:
        time.sleep(0.03)
        started = time.perf_counter()
        hub.publish({'type': 'kline', 'symbol': 'X', 'replace': True,
                     'bars': _bars(200)})
        deadline = time.monotonic() + 1.0
        while time.monotonic() < deadline and not client.times:
            time.sleep(0.005)
        assert client.times, '全量 K 线应立即 flush，不能等 0.5s 窗口'
        assert client.times[-1] - started < 0.2
        # 稳态小增量仍按 batch_interval 合帧
        client.times.clear()
        hub.publish({'type': 'kline', 'symbol': 'X', 'replace': False,
                     'bars': _bars(2)})
        time.sleep(0.08)
        assert not client.times
    finally:
        hub._stop.set()
        hub._wake.set()
        flusher.join(1.0)


def test_ws_hub_auth_command_and_binary_push():
    desk = _FakeDesk()
    hub = DeskSocketHub(desk, batch_interval=0.05, token='tok-p02')
    hub.start()
    sock = None
    try:
        # 错误 token → 403
        bad = socket.create_connection(('127.0.0.1', hub.port), timeout=3.0)
        bad.sendall((
            'GET /ws?token=bad HTTP/1.1\r\n'
            f'Host: 127.0.0.1:{hub.port}\r\n'
            'Upgrade: websocket\r\nConnection: Upgrade\r\n'
            'Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n'
            'Sec-WebSocket-Version: 13\r\n\r\n').encode('ascii'))
        reply = bad.recv(1024)
        bad.close()
        assert b'403' in reply

        sock, reader = _connect_ws(hub.port, 'tok-p02')
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and hub.count() < 1:
            time.sleep(0.01)
        assert hub.count() == 1
        _send_text(sock, json.dumps({'cmd': 'replay',
                                     'payload': {'symbol': 'X'}}))
        assert desk.event.wait(3.0)
        assert desk.commands[-1]['cmd'] == 'replay'

        # 大 K 线补丁 → 50ms 后作为二进制帧下发
        patch = {'type': 'kline', 'symbol': 'SHFE.rb2610', 'cell': 0,
                 'replace': True, 'bars': _bars(200)}
        hub.publish(patch)
        sock.settimeout(3.0)
        opcode, payload = reader.read_frame()
        assert opcode == 0x2
        decoded = decode_binary_patch(payload)
        assert decoded and decoded['type'] == 'kline'
        assert len(decoded['bars']) == 200

        # 两个小增量包在 50ms 窗口内合并成一个补丁
        hub.publish({'type': 'kline', 'symbol': 'X', 'replace': True,
                     'bars': _bars(2)})
        hub.publish({'type': 'kline', 'symbol': 'X', 'replace': False,
                     'bars': [{'time': 1_700_000_000 + 2 * 60, 'open': 1,
                               'high': 2, 'low': 0.5, 'close': 1.5,
                               'volume': 3}]})
        opcode, payload = reader.read_frame()
        assert opcode == 0x1
        message = json.loads(payload.decode('utf-8'))
        assert message['type'] == 'patch'
        assert len(message['patch']['bars']) == 3
    finally:
        if sock is not None:
            sock.close()
        hub.stop()


def test_desk_submit_command_from_worker_thread_is_queued():
    from minibt.desk.app import Desk

    desk = Desk(offline=True, log_to_stdout=False)
    handled = []
    desk.handle = lambda message: handled.append(message)  # noqa: SLF001
    thread = threading.Thread(
        target=lambda: desk.submit_command(
            {'cmd': 'toast_local', 'payload': {'text': 'x'}}))
    thread.start()
    thread.join(3.0)
    assert not handled
    assert len(desk._incoming_commands) == 1      # noqa: SLF001
    desk._drain_commands()                        # noqa: SLF001
    assert len(handled) == 1
    assert desk._incoming_commands == []          # noqa: SLF001

def test_real_desk_ready_over_ws_receives_boot_patch():
    from minibt.desk.app import Desk

    desk = Desk(offline=True, log_to_stdout=False)
    desk._booted = False
    hub = DeskSocketHub(desk, batch_interval=0.02, token='tok-real')
    desk.patch_sender = hub.publish
    hub.start()
    sock = None
    try:
        sock, reader = _connect_ws(hub.port, 'tok-real')
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and hub.count() < 1:
            time.sleep(0.01)
        _send_text(sock, json.dumps({'cmd': 'ready', 'payload': {}}))
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and not desk._incoming_commands:
            time.sleep(0.01)
        assert desk._incoming_commands
        desk._drain_commands()
        desk.flush_outbox()
        sock.settimeout(3.0)
        seen_types = []
        found = False
        end = time.monotonic() + 3.0
        while time.monotonic() < end and not found:
            opcode, payload = reader.read_frame()
            if opcode == 0x2:
                patch = decode_binary_patch(payload)
                if isinstance(patch, dict):
                    seen_types.append(str(patch.get('type') or ''))
                    found = patch.get('type') == 'boot'
                continue
            if opcode != 0x1:
                continue
            message = json.loads(payload.decode('utf-8'))
            items = ([message.get('patch')] if message.get('type') == 'patch'
                     else message.get('patches') or [])
            for patch in items:
                if isinstance(patch, dict):
                    seen_types.append(str(patch.get('type') or ''))
                    if patch.get('type') == 'boot':
                        found = True
        assert found, seen_types[:20]
    finally:
        desk.patch_sender = None
        if sock is not None:
            sock.close()
        hub.stop()
        desk.close()


def test_desk_window_injects_ws_transport_and_patch_sender(monkeypatch):
    import pylightcharts.widgets as widgets
    from minibt.desk.app import Desk
    from minibt.desk.app_window import DeskWindow

    class _FakeWeb:
        def __init__(self):
            self.loaded = []
            self.loadFinished = type('Sig', (), {'connect': staticmethod(
                lambda *_a, **_kw: None)})()

        def load(self, url):
            self.loaded.append(url)

    class _StubPanel:
        def __init__(self, widget=None):
            self.webview = _FakeWeb()
            self.win = type('W', (), {
                'handlers': {},
                'run_script': lambda *_a, **_kw: None,
            })()

    monkeypatch.setattr(widgets, 'QtPanel', _StubPanel)
    desk = Desk(offline=True, log_to_stdout=False)
    window = DeskWindow(desk)
    try:
        config = window._transport_config
        assert config['transport'] == 'ws'
        assert str(config['wsUrl']).startswith('ws://127.0.0.1:')
        assert config['token']
        assert callable(desk.patch_sender)
        assert window._ws_hub is not None
        assert window._ws_hub.port > 0
    finally:
        if window._ws_hub is not None:
            window._ws_hub.stop()
            window._ws_hub = None
        desk.patch_sender = None
        desk.close()


def _recv_patches(sock, reader, wait: float = 0.5):
    """读一段时间内到达的所有补丁（文本 / 二进制帧解包）"""
    import select
    patches = []
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        ready, _w, _x = select.select([sock], [], [], 0.05)
        if not ready:
            continue
        opcode, payload = reader.read_frame()
        if opcode == 0x9 or opcode == 0xA:
            continue
        if opcode == 0x8:
            break
        if opcode == 0x2:
            patch = decode_binary_patch(payload)
            if isinstance(patch, dict):
                patches.append(patch)
            continue
        if opcode != 0x1:
            continue
        message = json.loads(payload.decode('utf-8'))
        items = ([message.get('patch')] if message.get('type') == 'patch'
                 else message.get('patches') or [])
        for patch in items:
            if isinstance(patch, dict):
                patches.append(patch)
    return patches


def _wait_scope(hub, predicate, timeout: float = 3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with hub._lock:                                      # noqa: SLF001
            scopes = [client.scope for client in hub._clients.values()]  # noqa: SLF001
        if any(predicate(scope) for scope in scopes):
            return True
        time.sleep(0.01)
    return False


def test_patch_allowed_for_scope_rules():
    scope_a = {'page': 'chart:SHFE.rb2610', 'symbol': 'SHFE.rb2610'}
    assert patch_allowed_for_scope(
        {'type': 'kline', 'symbol': 'SHFE.rb2610'}, scope_a)
    assert not patch_allowed_for_scope(
        {'type': 'kline', 'symbol': 'SHFE.ag2612'}, scope_a)
    assert patch_allowed_for_scope(
        {'type': 'indicator', 'symbol': 'SHFE.rb2610',
         'page': 'chart:SHFE.rb2610'}, scope_a)
    assert not patch_allowed_for_scope(
        {'type': 'indicator', 'symbol': 'SHFE.ag2612',
         'page': 'chart:SHFE.ag2612'}, scope_a)
    # 重复页激活时后端规范页补丁仍带 chart:SYMBOL
    scope_dup = {'page': 'chart:SHFE.rb2610~2', 'symbol': 'SHFE.rb2610'}
    assert patch_allowed_for_scope(
        {'type': 'book', 'symbol': 'SHFE.rb2610',
         'page': 'chart:SHFE.rb2610'}, scope_dup)
    # 非高频 / 全局补丁始终放行
    assert patch_allowed_for_scope({'type': 'toast', 'text': 'x'}, scope_a)
    assert patch_allowed_for_scope({'type': 'boot'}, scope_a)
    # 旧客户端没上报 scope → 不过滤
    assert patch_allowed_for_scope(
        {'type': 'kline', 'symbol': 'SHFE.ag2612'}, None)
    # 当前页不是图表（symbol 为空）→ 图表高频补丁不下发
    assert not patch_allowed_for_scope(
        {'type': 'kline', 'symbol': 'SHFE.ag2612'},
        {'page': 'home', 'symbol': ''})


def test_ws_scope_routes_only_active_chart_patches():
    desk = _FakeDesk()
    hub = DeskSocketHub(desk, batch_interval=0.02, token='tok-scope')
    hub.start()
    sock = None
    try:
        sock, reader = _connect_ws(hub.port, 'tok-scope')
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and hub.count() < 1:
            time.sleep(0.01)
        _send_text(sock, json.dumps({
            'cmd': 'ui_state',
            'payload': {
                'home': False, 'quote': False, 'chart': True,
                'page': 'chart:SHFE.rb2610', 'symbol': 'SHFE.rb2610',
                'pages': ['chart:SHFE.rb2610', 'chart:SHFE.ag2612'],
                'keys': [], 'symbols': ['SHFE.rb2610', 'SHFE.ag2612'],
            },
        }))
        assert _wait_scope(
            hub, lambda s: s and s.get('page') == 'chart:SHFE.rb2610')

        # 激活 A + 隐藏 B：只下发 A 的高频补丁，B 的被过滤
        hub.publish({'type': 'kline', 'symbol': 'SHFE.rb2610',
                     'replace': True, 'bars': _bars(2)})
        hub.publish({'type': 'kline', 'symbol': 'SHFE.ag2612',
                     'replace': True, 'bars': _bars(2)})
        hub.publish({'type': 'indicator', 'symbol': 'SHFE.ag2612',
                     'page': 'chart:SHFE.ag2612', 'mode': 'last',
                     'items': []})
        hub.publish({'type': 'book', 'symbol': 'SHFE.rb2610',
                     'page': 'chart:SHFE.rb2610'})
        hub.publish({'type': 'book', 'symbol': 'SHFE.ag2612',
                     'page': 'chart:SHFE.ag2612'})
        hub.publish({'type': 'toast', 'text': '全局提示'})
        patches = _recv_patches(sock, reader, 0.4)
        klines = [p for p in patches if p.get('type') == 'kline']
        books = [p for p in patches if p.get('type') == 'book']
        assert [p.get('symbol') for p in klines] == ['SHFE.rb2610']
        assert [p.get('symbol') for p in books] == ['SHFE.rb2610']
        assert not [p for p in patches
                    if p.get('symbol') == 'SHFE.ag2612']
        assert any(p.get('type') == 'toast' for p in patches)

        # visible 命令同步报价页可见行情 keys 到 scope
        _send_text(sock, json.dumps({
            'cmd': 'visible', 'payload': {'keys': ['US.AAPL', 'SSE.600000']},
        }))
        assert _wait_scope(
            hub, lambda s: s and s.get('keys') == {'US.AAPL', 'SSE.600000'})

        # 切到隐藏的 B：B 的补丁恢复下发，A 的被过滤
        _send_text(sock, json.dumps({
            'cmd': 'ui_state',
            'payload': {
                'home': False, 'quote': False, 'chart': True,
                'page': 'chart:SHFE.ag2612', 'symbol': 'SHFE.ag2612',
            },
        }))
        assert _wait_scope(
            hub, lambda s: s and s.get('page') == 'chart:SHFE.ag2612')
        hub.publish({'type': 'kline', 'symbol': 'SHFE.rb2610',
                     'replace': True, 'bars': _bars(2)})
        hub.publish({'type': 'kline', 'symbol': 'SHFE.ag2612',
                     'replace': True, 'bars': _bars(2)})
        patches = _recv_patches(sock, reader, 0.4)
        klines = [p for p in patches if p.get('type') == 'kline']
        assert [p.get('symbol') for p in klines] == ['SHFE.ag2612']
    finally:
        if sock is not None:
            sock.close()
        hub.stop()


def test_on_ui_state_resets_reactivated_tab_state():
    from minibt.desk.app import Desk

    desk = Desk(offline=True, log_to_stdout=False)
    try:
        info = desk.tabs.setdefault('SHFE.rb2610', {})
        info.update({
            '_kline_bars_len': 120,
            '_kline_first_time': 1_700_000_000,
            '_kline_time': 1_700_007_140,
            '_kline_at': 1.0,
            '_ind_bar': (1_700_007_140, 100.0),
            '_ind_at': 2.0,
            '_ind_cache': {'sig': 'MA'},
            '_strat_bar': (1_700_007_140, 100.0, 120),
            '_strat_at': 3.0,
            '_cell_state': {1: (120, 1, 2)},
            '_cell_ind_at': {1: 4.0},
            '_cell_ind_dirty': {1: True},
        })
        desk.ui_state = {'home': True, 'quote': False, 'chart': False,
                         'page': 'home', 'symbol': ''}
        desk._on_ui_state({
            'home': False, 'quote': False, 'chart': True,
            'page': 'chart:SHFE.rb2610', 'symbol': 'SHFE.rb2610',
        })
        assert desk.ui_state['page'] == 'chart:SHFE.rb2610'
        assert desk.ui_state['symbol'] == 'SHFE.rb2610'
        for key in ('_kline_bars_len', '_kline_first_time', '_kline_time',
                    '_ind_bar', '_ind_at', '_ind_cache', '_strat_bar',
                    '_strat_at', '_cell_state', '_cell_ind_at',
                    '_cell_ind_dirty'):
            assert key not in info, key

        # 同一页重复上报（没有切换）→ 不重复清状态
        info['_kline_bars_len'] = 120
        desk._on_ui_state({
            'home': False, 'quote': False, 'chart': True,
            'page': 'chart:SHFE.rb2610', 'symbol': 'SHFE.rb2610',
        })
        assert info.get('_kline_bars_len') == 120
    finally:
        desk.close()


def test_frontend_ui_state_reports_ws_scope_fields():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / 'jslib' / 'src' /
              'desk' / 'app.ts').read_text(encoding='utf-8')
    assert 'pages: [...this.tabs.keys()]' in source
    assert 'keys: id === QUOTE_TAB_ID ? [...this._visibleKeys] : []' in source
    assert 'symbols: this._openChartSymbols()' in source
    assert "this.send('ui_state'" in source
