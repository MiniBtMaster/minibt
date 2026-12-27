"""9.3：外部信号出站订阅（SSE / WS）—— 主动连外部信号源 ✓

设计取舍：
* 默认关闭，只有用户配置 URL 并显式启动才发起连接；
* 优先支持 SSE（标准库 urllib 流式读取，无额外依赖）；WS 模式需要
  `websocket-client`，没装时明确报错提示改用 SSE；
* 断线指数退避重连（复用 RequestGate 思路，但不阻塞 UI）；
* 收到的消息统一交给 `OpsService.ingest_signal(..., extra_token_ok=True)`
  走限流 / 去重 / 90 天历史 / 告警规则 / 图表 marker；
* 限制单条消息大小与每秒消息数，状态写入 ops snapshot。
"""
from __future__ import annotations

import json
import threading
import time
import urllib.request
from typing import Any, Callable

MAX_MESSAGE_BYTES = 64 * 1024
MAX_MESSAGES_PER_SECOND = 50
DEFAULT_TIMEOUT = 10.0


def _now() -> float:
    return time.time()


class SignalSubscriber:
    """外部信号订阅器（SSE / WS）✓"""

    FIELDS = ('enabled', 'url', 'mode', 'token', 'headers',
              'reconnect_min', 'reconnect_max', 'timeout', 'source')

    def __init__(self, service: Any = None,
                 on_signal: Callable[[dict[str, Any], str, bytes], dict]
                 | None = None, *, config_path: str = ''):
        self.service = service
        self.on_signal = on_signal
        self.config_path = str(config_path or '')
        self.config: dict[str, Any] = {
            'enabled': False,
            'url': '',
            'mode': 'sse',
            'token': '',
            'headers': {},
            'reconnect_min': 1.0,
            'reconnect_max': 30.0,
            'timeout': DEFAULT_TIMEOUT,
            'source': 'subscription',
        }
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._response: Any = None
        self._running = False
        self._connected = False
        self._reconnects = 0
        self._messages = 0
        self._duplicates = 0
        self._errors = 0
        self._last_error = ''
        self._last_message_at = 0.0
        self._started_at = 0.0
        self._hits: list[float] = []
        self._load_config()

    # ------------------------------------------------------------ 配置
    def _load_config(self) -> None:
        if not self.config_path:
            return
        try:
            import os
            if not os.path.isfile(self.config_path):
                return
            with open(self.config_path, encoding='utf-8') as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            with self._lock:
                for key in self.FIELDS:
                    if key in data:
                        self.config[key] = data[key]

    def _save_config(self) -> None:
        if not self.config_path:
            return
        try:
            import os
            os.makedirs(os.path.dirname(self.config_path) or '.',
                        exist_ok=True)
            with open(self.config_path, 'w', encoding='utf-8') as handle:
                json.dump(self.config, handle, ensure_ascii=False, indent=2)
        except OSError:
            ...

    @staticmethod
    def _clean_headers(value: Any) -> dict[str, str]:
        if not isinstance(value, dict):
            return {}
        out: dict[str, str] = {}
        for key, item in list(value.items())[:20]:
            name = str(key or '').strip()
            if not name:
                continue
            out[name[:80]] = str(item or '')[:500]
        return out

    def configure(self, values: dict[str, Any] | None = None
                  ) -> dict[str, Any]:
        data = values or {}
        with self._lock:
            if 'enabled' in data:
                self.config['enabled'] = bool(data['enabled'])
            if 'url' in data:
                url = str(data['url'] or '').strip()
                if url and not url.lower().startswith(
                        ('http://', 'https://', 'ws://', 'wss://')):
                    raise ValueError('URL 必须以 http:// / https:// / ws:// / wss:// 开头')
                self.config['url'] = url[:1000]
            if 'mode' in data:
                mode = str(data['mode'] or 'sse').strip().lower()
                if mode not in ('sse', 'ws', 'auto'):
                    raise ValueError('mode 只能是 sse / ws / auto')
                self.config['mode'] = mode
            if 'token' in data:
                self.config['token'] = str(data['token'] or '').strip()[:500]
            if 'headers' in data:
                self.config['headers'] = self._clean_headers(data['headers'])
            if 'source' in data:
                self.config['source'] = str(
                    data['source'] or 'subscription').strip()[:80]
            for key in ('reconnect_min', 'reconnect_max', 'timeout'):
                if key in data:
                    try:
                        value = float(data[key])
                    except (TypeError, ValueError):
                        continue
                    floor = 0.1 if key != 'timeout' else 1.0
                    self.config[key] = max(floor, min(300.0, value))
            if (self.config.get('reconnect_max') or 0) < (
                    self.config.get('reconnect_min') or 0):
                self.config['reconnect_max'] = self.config['reconnect_min']
            self._save_config()
            running = self._running
        if running:
            self.stop()
        return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            cfg = dict(self.config)
            headers = dict(cfg.get('headers') or {})
        return {
            'enabled': bool(cfg.get('enabled')),
            'url': str(cfg.get('url') or ''),
            'mode': str(cfg.get('mode') or 'sse'),
            'source': str(cfg.get('source') or 'subscription'),
            'has_token': bool(cfg.get('token')),
            'headers': headers,
            'reconnect_min': float(cfg.get('reconnect_min') or 1.0),
            'reconnect_max': float(cfg.get('reconnect_max') or 30.0),
            'timeout': float(cfg.get('timeout') or DEFAULT_TIMEOUT),
            'running': bool(self._running),
            'connected': bool(self._connected),
            'reconnects': int(self._reconnects),
            'messages': int(self._messages),
            'duplicates': int(self._duplicates),
            'errors': int(self._errors),
            'last_error': str(self._last_error or ''),
            'last_message_at': float(self._last_message_at or 0.0),
            'started_at': float(self._started_at or 0.0),
        }

    # ------------------------------------------------------------ 生命周期
    def start(self) -> dict[str, Any]:
        with self._lock:
            if self._running:
                return self.snapshot()
            url = str(self.config.get('url') or '').strip()
            if not url:
                return self.snapshot()
            self._stop.clear()
            self._running = True
            self._started_at = _now()
            self._reconnects = 0
            self._last_error = ''
            self._thread = threading.Thread(
                target=self._run_loop, name='desk-signal-subscriber',
                daemon=True)
            self._thread.start()
        return self.snapshot()

    def stop(self) -> dict[str, Any]:
        with self._lock:
            self._stop.set()
            self._running = False
            response = self._response
            self._response = None
            self._connected = False
            thread = self._thread
            self._thread = None
        if response is not None:
            try:
                response.close()
            except Exception:                                    # noqa: BLE001
                ...
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.5)
        return self.snapshot()

    # ------------------------------------------------------------ 连接
    def _request_headers(self) -> dict[str, str]:
        with self._lock:
            headers = dict(self.config.get('headers') or {})
            token = str(self.config.get('token') or '')
            mode = str(self.config.get('mode') or 'sse')
        if mode == 'auto':
            mode = 'sse'
        if token and not any(key.lower() == 'authorization'
                             for key in headers):
            headers['Authorization'] = f'Bearer {token}'
        if token and not any(key.lower() == 'x-desk-token'
                             for key in headers):
            headers['X-Desk-Token'] = token
        if mode == 'sse':
            headers.setdefault('Accept', 'text/event-stream')
            headers.setdefault('Cache-Control', 'no-cache')
        return headers

    def _run_loop(self) -> None:
        base = float(self.config.get('reconnect_min') or 1.0)
        cap = float(self.config.get('reconnect_max') or 30.0)
        while not self._stop.is_set():
            try:
                with self._lock:
                    mode = str(self.config.get('mode') or 'sse').lower()
                    url = str(self.config.get('url') or '')
                    timeout = float(self.config.get('timeout')
                                    or DEFAULT_TIMEOUT)
                headers = self._request_headers()
                self._set_connected(True)
                if mode == 'ws' or url.lower().startswith(('ws://', 'wss://')):
                    self._consume_ws(url, headers, timeout)
                else:
                    self._consume_sse(url, headers, timeout)
                if self._stop.is_set():
                    break
                self._set_connected(False)
                self._note_error('连接已结束，准备重连')
            except Exception as error:                           # noqa: BLE001
                self._set_connected(False)
                self._note_error(f'{type(error).__name__}: {error}')
            with self._lock:
                self._reconnects += 1
                self._connected = False
            if self._stop.is_set():
                break
            delay = min(cap, base * (2 ** max(0, min(6,
                                                    self._reconnects - 1))))
            self._stop.wait(delay)
        with self._lock:
            self._running = False
            self._connected = False

    def _set_connected(self, value: bool) -> None:
        with self._lock:
            self._connected = bool(value)

    def _note_error(self, text: str) -> None:
        with self._lock:
            self._last_error = str(text or '')[:300]
            self._errors += 1

    def _allow_message(self) -> bool:
        now = _now()
        with self._lock:
            horizon = now - 1.0
            self._hits = [item for item in self._hits if item > horizon]
            if len(self._hits) >= MAX_MESSAGES_PER_SECOND:
                self._last_error = '消息频率超过上限，已丢弃'
                return False
            self._hits.append(now)
            return True

    def _dispatch(self, text: str,
                  content_type: str = 'application/json') -> None:
        del content_type
        raw = text.encode('utf-8', 'replace')
        if len(raw) > MAX_MESSAGE_BYTES:
            self._note_error('单条消息超过 64KB，已丢弃')
            return
        if not self._allow_message():
            return
        try:
            data = json.loads(text)
        except ValueError as error:
            self._note_error(f'消息不是 JSON：{error}')
            return
        if isinstance(data, dict):
            if isinstance(data.get('signal'), dict):
                data = data['signal']
            elif 'symbol' not in data and isinstance(data.get('data'), dict) \
                    and 'symbol' in data['data']:
                data = data['data']
        if not isinstance(data, dict):
            self._note_error('消息必须是 JSON 对象')
            return
        with self._lock:
            self._last_message_at = _now()
            self._messages += 1
            source = str(self.config.get('source') or 'subscription')
        if not callable(self.on_signal):
            return
        try:
            result = self.on_signal(data, source, raw) or {}
        except Exception as error:                               # noqa: BLE001
            self._note_error(f'处理消息失败：{error}')
            return
        with self._lock:
            if result.get('duplicate'):
                self._duplicates += 1
            if result.get('ok') is False:
                self._last_error = str(result.get('error') or '')[:300]
                self._errors += 1

    def _consume_sse(self, url: str, headers: dict[str, str],
                     timeout: float) -> None:
        request = urllib.request.Request(url, headers=headers, method='GET')
        response = urllib.request.urlopen(request, timeout=timeout)
        with self._lock:
            self._response = response
        try:
            pending: list[str] = []
            while not self._stop.is_set():
                raw_line = response.readline()
                if not raw_line:
                    break
                line = raw_line.decode('utf-8', 'replace').rstrip('\r\n')
                if not line:
                    if pending:
                        self._dispatch('\n'.join(pending))
                        pending = []
                    continue
                if line.startswith(':'):
                    continue
                if line.startswith('data:'):
                    pending.append(line[5:].lstrip())
                    # 单行 JSON 也立即派发，兼容不带空行的服务端
                    compact = '\n'.join(pending).strip()
                    if compact.startswith('{') and compact.endswith('}'):
                        try:
                            json.loads(compact)
                        except ValueError:
                            continue
                        self._dispatch(compact)
                        pending = []
                    continue
                stripped = line.strip()
                if stripped.startswith('{') and stripped.endswith('}'):
                    self._dispatch(stripped)
            if pending and not self._stop.is_set():
                self._dispatch('\n'.join(pending))
        finally:
            with self._lock:
                if self._response is response:
                    self._response = None
            try:
                response.close()
            except Exception:                                    # noqa: BLE001
                ...

    def _consume_ws(self, url: str, headers: dict[str, str],
                    timeout: float) -> None:
        try:
            import websocket                                       # noqa: PLC0415
        except ImportError as error:
            raise RuntimeError(
                'WS 订阅需要 websocket-client（未安装，请改用 SSE 或安装后重试）'
            ) from error
        header_lines = [f'{key}: {value}' for key, value in headers.items()]
        conn = websocket.create_connection(url, timeout=timeout,
                                           header=header_lines)
        with self._lock:
            self._response = conn
        try:
            while not self._stop.is_set():
                raw = conn.recv()
                if raw is None or raw == '':
                    break
                if isinstance(raw, bytes):
                    raw = raw.decode('utf-8', 'replace')
                text = str(raw).strip()
                if text:
                    self._dispatch(text)
        finally:
            with self._lock:
                if self._response is conn:
                    self._response = None
            try:
                conn.close()
            except Exception:                                    # noqa: BLE001
                ...
