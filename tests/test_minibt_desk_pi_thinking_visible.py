# coding: utf-8
"""PI 助手必须把模型思考过程（reasoning_content）呈现出来 ✓

回归：请求不能再带 `thinking: {type:'disabled'}`，且 `_post_stream` 必须
收集 `reasoning_content`、触发 `on_thinking`，最终保存到会话消息里。
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from minibt.desk import agent


class _ThinkFake(BaseHTTPRequestHandler):
    calls: list = []

    def log_message(self, *args):                                 # noqa: D102
        pass

    def do_POST(self):                                            # noqa: N802
        size = int(self.headers.get('Content-Length') or 0)
        body = json.loads(self.rfile.read(size) or b'{}')
        type(self).calls.append(body)
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.end_headers()

        def send(chunk):
            self.wfile.write(('data: ' + json.dumps(chunk)
                             + chr(10) + chr(10)).encode())
            self.wfile.flush()

        send({'choices': [{'delta': {'reasoning_content': '先分析一下'}}]})
        send({'choices': [{'delta': {'reasoning_content': '再给结论'}}]})
        send({'choices': [{'delta': {'content': '最终'}}]})
        send({'choices': [{'delta': {'content': '结果'}}]})
        send({'choices': [{'delta': {}, 'finish_reason': 'stop'}]})
        send({'usage': {'prompt_tokens': 10, 'completion_tokens': 20,
                        'total_tokens': 30}})
        self.wfile.write(b'data: [DONE]' + chr(10).encode() * 2)
        self.wfile.flush()


def _serve():
    _ThinkFake.calls = []
    server = ThreadingHTTPServer(('127.0.0.1', 0), _ThinkFake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{server.server_address[1]}/v1'
    return server, base


def test_chat_once_keeps_thinking_process_enabled():
    server, base = _serve()
    try:
        pieces: list[str] = []
        thoughts: list[str] = []
        reply = agent.chat_once(
            {'base': base, 'key': 'k', 'model': 'deepseek-flash'},
            [{'role': 'user', 'content': '你好'}],
            on_delta=pieces.append, on_thinking=thoughts.append, timeout=5)
        payload = _ThinkFake.calls[0]
        # 不能再发送关闭思考的字段（否则模型不会返回 reasoning_content）✓
        assert 'thinking' not in payload
        assert reply['ok'] is True
        assert reply['thinking'] == '先分析一下再给结论'
        assert ''.join(thoughts) == '先分析一下再给结论'
        assert reply['content'] == '最终结果'
        assert ''.join(pieces) == '最终结果'
    finally:
        server.shutdown()
