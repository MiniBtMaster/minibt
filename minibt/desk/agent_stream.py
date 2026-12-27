# -*- coding: utf-8 -*-
"""PI 的 HTTPS 流式请求 **子进程**（用户 2026-12-26）✓

为什么单独跑子进程
------------------
`~/.minibt/crash/fatal.log` 里 **3 次** `Windows fatal exception: access violation`
全都落在 PI 发 `/chat/completions` 的 `ssl.send`（native OpenSSL）→ Python 层
抓不到、desk 整个进程直接消失（用户：「突然无提醒的闪退」✗）。
把这段 HTTP 挪进子进程后：**崩也只崩子进程**，父进程还能收到「子进程异常退出」
并照常提示 / 重试 ✓

协议（父进程 `agent._post_stream()` 调用）
------------------------------------------
* **stdin**  ← 一行 JSON：`{"url","headers","body","timeout"}`
* **stdout** → 行分隔 JSON（NDJSON），逐条 flush：

  | 行 | 含义 |
  | --- | --- |
  | `{"t":"c","v":"…"}` | 正文增量（`on_delta`） |
  | `{"t":"k","v":"…"}` | 思考增量（`on_thinking`） |
  | `{"t":"f","v":"stop"}` | finish_reason |
  | `{"t":"u","v":{…}}` | usage |
  | `{"t":"d","r":{…}}` | **最终结果**（和原来 `_post_stream` 返回的 dict 同形） |
  | `{"t":"e","error":"…"}` | 失败（错误文案与父进程以前生成的**完全一致**） |

⚠ 只 import **标准库**（不 import `minibt` 包）→ 启动只要 ~0.2s ✓
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request


def _emit(payload: dict) -> None:
    line = json.dumps(payload, ensure_ascii=False) + '\n'
    stream = getattr(sys.stdout, 'buffer', None)
    if stream is not None:
        stream.write(line.encode('utf-8'))
        stream.flush()
        return
    sys.stdout.write(line)
    sys.stdout.flush()


def _read_config_line() -> str:
    """从 stdin **按字节读 UTF-8**（Windows 默认 GBK 会把中文参数破坏 ✗）

    父进程 `_post_stream()` 用 UTF-8 字节写入一行 JSON；子进程若用文本模式
    `sys.stdin.readline()`，在中文 Windows 上会按 GBK 解码 → 引号/逗号被吃
    掉 → `json.loads` 报 `Extra data` / `Expecting ',' delimiter`（用户
    2026-12-26 实测：新建会话 / 压缩都失败 ✗）。统一走二进制再明确解码。
    """
    stream = getattr(sys.stdin, 'buffer', None)
    if stream is not None:
        raw = stream.readline()
        return raw.decode('utf-8-sig', errors='replace')
    return str(sys.stdin.readline())


def _request(url: str, headers: dict, body: str, timeout: float):
    data = str(body or '').encode('utf-8')
    request = urllib.request.Request(url, data=data, method='POST',
                                     headers=dict(headers or {}))
    return urllib.request.urlopen(request, timeout=float(timeout or 180.0))


def run() -> int:
    raw = _read_config_line()
    if not raw.strip():
        _emit({'t': 'e', 'error': '请求失败：子进程没收到参数'})
        return 2
    try:
        config = json.loads(raw)
    except ValueError as error:
        _emit({'t': 'e', 'error': f'请求失败：参数不是 JSON（{error!r}）'})
        return 2
    url = str(config.get('url') or '')
    headers = config.get('headers') or {}
    body = str(config.get('body') or '')
    try:
        timeout = float(config.get('timeout') or 180.0)
    except (TypeError, ValueError):
        timeout = 180.0

    content: list[str] = []
    thinking: list[str] = []
    tool_calls: dict[int, dict] = {}
    finish = ''
    usage: dict = {}
    try:
        with _request(url, headers, body, timeout) as response:
            for raw_line in response:
                line = raw_line.decode('utf-8', 'replace').strip()
                if not line.startswith('data:'):
                    continue
                chunk = line[5:].strip()
                if chunk == '[DONE]':
                    break
                try:
                    data = json.loads(chunk)
                except ValueError:
                    continue
                # ★ usage 可能单独一条（`include_usage` 时 choices 为空）✓
                if isinstance(data.get('usage'), dict):
                    usage = data['usage']
                    _emit({'t': 'u', 'v': usage})
                choices = data.get('choices') or []
                if not choices:
                    continue
                choice = choices[0] or {}
                delta = choice.get('delta') or {}
                piece = delta.get('content') or ''
                if piece:
                    content.append(piece)
                    _emit({'t': 'c', 'v': piece})
                # ★ 思考：DeepSeek `reasoning_content` / OpenRouter `reasoning`
                #   / 其它 `thinking`（也可能是 `{content}` 形状）✓
                thought = (delta.get('reasoning_content')
                           or delta.get('reasoning') or delta.get('thinking')
                           or '')
                if isinstance(thought, dict):
                    thought = (thought.get('content') or thought.get('text')
                               or '')
                if thought:
                    thinking.append(str(thought))
                    _emit({'t': 'k', 'v': str(thought)})
                for call in delta.get('tool_calls') or []:
                    index = int(call.get('index') or 0)
                    slot = tool_calls.setdefault(index, {
                        'id': '', 'name': '', 'arguments': ''})
                    if call.get('id'):
                        slot['id'] = str(call['id'])
                    function = call.get('function') or {}
                    if function.get('name'):
                        slot['name'] = str(function['name'])
                    if function.get('arguments'):
                        slot['arguments'] += str(function['arguments'])
                if choice.get('finish_reason'):
                    finish = str(choice['finish_reason'])
                    _emit({'t': 'f', 'v': finish})
    except urllib.error.HTTPError as error:
        detail = ''
        try:
            detail = error.read().decode('utf-8', 'replace')[:300]
        except Exception:                                          # noqa: BLE001
            detail = ''
        _emit({'t': 'e',
               'error': f'HTTP {error.code}：{detail or error.reason}'})
        return 0
    except urllib.error.URLError as error:
        _emit({'t': 'e', 'error': f'连接失败：{error.reason}'})
        return 0
    except Exception as error:                                     # noqa: BLE001
        _emit({'t': 'e', 'error': f'请求失败：{error!r}'})
        return 0

    _emit({'t': 'd', 'r': {
        'ok': True, 'content': ''.join(content), 'finish': finish,
        'thinking': ''.join(thinking), 'usage': usage,
        'tool_calls': [tool_calls[key] for key in sorted(tool_calls)],
    }})
    return 0


if __name__ == '__main__':
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:                                          # noqa: BLE001
            ...
    try:
        sys.exit(run())
    except KeyboardInterrupt:
        sys.exit(130)
