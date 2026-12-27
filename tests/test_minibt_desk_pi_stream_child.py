# coding: utf-8
"""PI 的 HTTP 流式请求改走**子进程**（用户 2026-12-26）✓

背景：`~/.minibt/crash/fatal.log` 里 3 次 `Windows fatal exception: access
violation` 全落在 PI 发请求的 `ssl.send`（native OpenSSL）→ Python 抓不到，
desk 直接消失（「突然无提醒的闪退」✗）。现在 `_post_stream()` 起
`agent_stream.py` 子进程发请求、父进程读 NDJSON 流：

* 正常流式（正文 / 思考 / tool_calls / usage / finish）行为与以前一致 ✓
* HTTP 出错 → `ok: False` + 与以前相同的错误文案 ✓
* **子进程崩了（非 0 退出）→ 父进程活着**，返回 `ok: False` + 明确原因 ✓
* 用户点停止（`should_stop`）→ 保留已收到的部分内容 ✓
"""
from __future__ import annotations

import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from minibt.desk import agent


class _StreamFake(BaseHTTPRequestHandler):
    mode = 'ok'
    calls: list = []

    def log_message(self, *args):                                 # noqa: D102
        pass

    def do_POST(self):                                            # noqa: N802
        size = int(self.headers.get('Content-Length') or 0)
        self.rfile.read(size)
        type(self).calls.append(self.path)
        if type(self).mode == 'http500':
            self.send_response(500)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(b'{"error":"boom"}')
            return
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.end_headers()
        chunks = [
            {'choices': [{'delta': {'reasoning_content': '想一想'}}]},
            {'choices': [{'delta': {'content': '好的'}}]},
            {'choices': [{'delta': {'content': '，收到'}}]},
            {'choices': [{'delta': {'tool_calls': [{
                'index': 0, 'id': 'call_1',
                'function': {'name': 'list_dir', 'arguments': '{"path":'}}]}}]},
            {'choices': [{'delta': {'tool_calls': [{
                'index': 0, 'function': {'arguments': '"."}'}}]}}]},
            {'choices': [{'delta': {}, 'finish_reason': 'tool_calls'}]},
            {'choices': [], 'usage': {'prompt_tokens': 11, 'completion_tokens': 5,
                                      'total_tokens': 16}},
        ]
        for chunk in chunks:
            self.wfile.write(('data: ' + json.dumps(chunk) + '\n\n').encode())
            self.wfile.flush()
        self.wfile.write(b'data: [DONE]\n\n')
        self.wfile.flush()


@pytest.fixture()
def server():
    _StreamFake.mode = 'ok'
    _StreamFake.calls = []
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), _StreamFake)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{httpd.server_address[1]}/v1', _StreamFake
    httpd.shutdown()


def test_stream_via_child_process(server):
    base, fake = server
    deltas: list[str] = []
    thoughts: list[str] = []
    reply = agent._post_stream(
        base + '/chat/completions', {'model': 'x', 'stream': True}, 'k',
        deltas.append, timeout=20.0, on_thinking=thoughts.append)
    assert reply['ok'] is True, reply
    assert reply['content'] == '好的，收到'
    assert deltas == ['好的', '，收到']
    assert reply['thinking'] == '想一想' and thoughts == ['想一想']
    assert reply['finish'] == 'tool_calls'
    assert reply['usage']['total_tokens'] == 16
    assert reply['tool_calls'] == [{'id': 'call_1', 'name': 'list_dir',
                                   'arguments': '{"path":"."}'}]
    assert fake.calls                       # 请求真的发出去了 ✓


def test_stream_handles_chinese_payload(server):
    """中文 Windows：stdin 按 UTF-8 字节读取 → 不会再报「参数不是 JSON」✓

    用户 2026-12-26：新建会话 / 压缩都失败
    （Extra data / Expecting ',' delimiter）——子进程文本模式按 GBK 解 UTF-8。
    """
    base, fake = server
    reply = agent._post_stream(
        base + '/chat/completions',
        {'model': 'x', 'stream': True,
         'messages': [{'role': 'user',
                       'content': '你好，测试中文参数' * 100}]},
        'k', lambda _p: None, timeout=20.0)
    assert reply['ok'] is True, reply
    assert fake.calls


def test_http_error_returns_readable_error(server):
    base, fake = server
    fake.mode = 'http500'
    reply = agent._post_stream(base + '/chat/completions', {'stream': True},
                               'k', lambda _p: None, timeout=20.0)
    assert reply['ok'] is False
    assert 'HTTP 500' in str(reply.get('error'))


def test_child_crash_does_not_kill_parent(tmp_path, monkeypatch, server):
    """★ 子进程「崩」→ 父进程还活着，返回 ok: False + 原因（这就是治闪退的关键）✓"""
    base, _fake = server
    script = tmp_path / 'boom.py'
    script.write_text('import os\nos._exit(3)\n', encoding='utf-8')
    monkeypatch.setattr(agent, 'STREAM_SCRIPT', str(script))
    reply = agent._post_stream(base + '/chat/completions', {'stream': True},
                               'k', lambda _p: None, timeout=20.0)
    assert reply['ok'] is False
    error = str(reply.get('error'))
    assert '异常退出' in error and '3' in error
    assert 'fatal.log' in error


def test_should_stop_kills_child_and_keeps_partial(server):
    base, _fake = server
    seen: list[str] = []

    def stop_after_first(piece: str) -> None:
        seen.append(piece)

    reply = agent._post_stream(
        base + '/chat/completions', {'stream': True}, 'k', stop_after_first,
        timeout=20.0, should_stop=lambda: bool(seen))
    # 已经收到一点内容 → 当成功返回（内容保留）✓
    assert reply['ok'] is True
    assert reply['content'] == '好的'
    assert seen == ['好的']


def test_child_script_only_uses_stdlib():
    """子进程脚本只 import 标准库（启动快、不拉 minibt 一大坨）✓"""
    import io

    src = io.open(agent.STREAM_SCRIPT, encoding='utf-8').read()
    assert 'minibt' not in src.split('"""', 2)[2]      # 文档串之外不 import minibt
    assert 'import urllib.request' in src


def test_child_script_exists():
    assert os.path.isfile(agent.STREAM_SCRIPT)
    assert sys.executable


# ------------------------------------------------------------ 内存闸（2026-12-26）
def test_low_memory_blocks_request(monkeypatch, server):
    from minibt.desk import diagnostics

    base, fake = server
    monkeypatch.setattr(diagnostics, 'free_memory_mb', lambda: 200)
    monkeypatch.delenv('MINIBT_DESK_PI_MIN_FREE_MB', raising=False)
    reply = agent._post_stream(base + '/chat/completions', {'stream': True},
                               'k', lambda _p: None, timeout=20.0)
    assert reply['ok'] is False
    assert reply.get('low_memory') is True
    error = str(reply.get('error'))
    assert '\u53ef\u7528\u5185\u5b58' in error and '200 MB' in error
    assert fake.calls == []          # 根本没发请求 ✓


def test_low_memory_gate_can_be_disabled(monkeypatch, server):
    from minibt.desk import diagnostics

    base, fake = server
    monkeypatch.setattr(diagnostics, 'free_memory_mb', lambda: 200)
    monkeypatch.setenv('MINIBT_DESK_PI_MIN_FREE_MB', '0')
    reply = agent._post_stream(base + '/chat/completions', {'stream': True},
                               'k', lambda _p: None, timeout=20.0)
    assert reply['ok'] is True, reply
    assert fake.calls                      # 关掉闸 → 正常发出去 ✓


def test_enough_memory_runs_normally(monkeypatch, server):
    from minibt.desk import diagnostics

    base, fake = server
    monkeypatch.setattr(diagnostics, 'free_memory_mb', lambda: 8192)
    monkeypatch.delenv('MINIBT_DESK_PI_MIN_FREE_MB', raising=False)
    assert agent._min_free_memory_mb() == 800
    reply = agent._post_stream(base + '/chat/completions', {'stream': True},
                               'k', lambda _p: None, timeout=20.0)
    assert reply['ok'] is True and fake.calls
