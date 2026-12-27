"""加密行情 WebSocket：币安 / OKX / Bybit（合并流 + 订阅 diff + 重连）。

统一事件契约（各所适配器负责**归一化**，`CryptoFeed` 不认交易所字段名）：

* ``on_event('ticker', 'BTCUSDT', {...})``：`lastPrice` / `priceChange` /
  `priceChangePercent` / `openPrice` / `highPrice` / `lowPrice` /
  `volume` / `closeTime` / `bidPrice` …
* ``on_event('book', 'BTCUSDT', {...})``：`bidPrice` / `bidQty` /
  `askPrice` / `askQty`

设计：

* 一个「所 × 市场」一条连接，订阅集合变了**不重连**（增量 subscribe /
  unsubscribe）；
* 断线指数退避（1 → 30 秒），主/备域名轮换；
* REST 仍是基线：WS 挂了只是"慢一点"，不会没数据 ✓
"""
from __future__ import annotations

import json
import threading
import time
import urllib.parse
from typing import Any, Callable

try:                                     # 可选依赖：没装就退回纯 REST ✓
    import websocket  # type: ignore
except Exception:                        # noqa: BLE001  # pragma: no cover
    websocket = None  # type: ignore


def available() -> bool:
    return websocket is not None


def parse_proxy(proxy: str) -> dict[str, Any]:
    """``http://127.0.0.1:7890`` → websocket-client 的代理参数 ✓"""
    text = str(proxy or '').strip()
    if not text:
        return {}
    if '://' not in text:
        text = 'http://' + text
    try:
        parsed = urllib.parse.urlparse(text)
    except ValueError:
        return {}
    host = parsed.hostname or ''
    port = parsed.port or (443 if parsed.scheme == 'https' else 80)
    if not host:
        return {}
    return {'http_proxy_host': host, 'http_proxy_port': int(port)}


def _open_socket(url: str, proxy: str):
    if websocket is None:                                # pragma: no cover
        raise RuntimeError('未安装 websocket-client')
    ws = websocket.create_connection(
        url, timeout=8.0, enable_multithread=True,
        **parse_proxy(proxy))
    ws.settimeout(0.5)
    return ws


class StreamBase(threading.Thread):
    """一条合并流连接（子类只实现 ``_open`` / ``_apply_diff`` / ``parse``）"""

    #: 心跳间隔（秒）——交易所要求 <30s ✓
    HEARTBEAT = 20.0

    def __init__(self, urls, *, on_event: Callable[[str, str, dict], None],
                 proxy: str = '', label: str = 'crypto') -> None:
        super().__init__(daemon=True, name=f'desk-crypto-ws-{label}')
        #: 主 / 备域名（失败 → 换下一个）✓
        self.urls = [str(urls)] if isinstance(urls, str) else [
            str(item) for item in (urls or []) if item]
        self._url_index = 0
        self.on_event = on_event
        self.proxy = str(proxy or '')
        self._want: set[str] = set()
        self._sent: set[str] = set()
        self._lock = threading.RLock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._ws = None
        self._alive = False
        self._status = 'idle'
        self._error = ''
        self._events = 0
        self._last_ping = 0.0

    # ------------------------------------------------------------ 状态
    @property
    def alive(self) -> bool:
        return self._alive

    @property
    def status(self) -> dict[str, Any]:
        return {'state': self._status, 'error': self._error,
                'streams': len(self._sent), 'events': self._events}

    # ------------------------------------------------------------ 订阅
    def set_streams(self, streams: set[str]) -> None:
        """设置要订阅的流（各所自己命名；有变化才唤醒线程 ✓）"""
        with self._lock:
            changed = set(streams) != self._want
            self._want = set(streams)
        if changed:
            self._wake.set()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        ws = self._ws
        if ws is not None:
            try:
                ws.close()
            except Exception:                            # noqa: BLE001
                ...

    # ------------------------------------------------------------ 线程
    def run(self) -> None:
        backoff = 1.0
        while not self._stop.is_set():
            failed = False
            try:
                self._connect_once()
            except Exception as error:                   # noqa: BLE001
                failed = True
                self._error = f'{type(error).__name__}: {error}'
                self._status = 'error'
                self._alive = False
            if self._stop.is_set():
                break
            if not failed:
                backoff = 1.0
                continue                     # 正常断开（无订阅）→ 立刻重来 ✓
            self._url_index += 1             # 失败 → 换备用域名
            self._stop.wait(backoff)
            backoff = min(30.0, backoff * 2.0)

    def _connect_once(self) -> None:
        with self._lock:
            wanted = set(self._want)
        if not wanted:
            self._status = 'idle'
            self._wake.wait(0.2)
            self._wake.clear()
            return
        base = self.urls[self._url_index % len(self.urls)] if self.urls else ''
        if not base:
            raise RuntimeError('没有 WebSocket 地址')
        self._status = 'connecting'
        ws = self._open(base, wanted)
        self._ws = ws
        self._alive = True
        self._status = 'connected'
        self._error = ''
        self._last_ping = 0.0
        with self._lock:
            self._sent = set(wanted)
        try:
            while not self._stop.is_set():
                if self._wake.is_set():
                    self._wake.clear()
                    self._apply_diff(ws)
                self._heartbeat(ws)
                try:
                    raw = ws.recv()
                except Exception as error:
                    name = type(error).__name__
                    if 'Timeout' in name or 'timeout' in str(error).lower():
                        continue
                    raise
                if not raw:
                    continue
                self._dispatch(raw)
        finally:
            self._alive = False
            self._ws = None
            with self._lock:
                self._sent = set()
            try:
                ws.close()
            except Exception:                            # noqa: BLE001
                ...

    # ------------------------------------------------------------ 子类
    def _open(self, base: str, wanted: set[str]):   # pragma: no cover
        """建连 + 首次订阅（返回已连上的 ws ✓）"""
        raise NotImplementedError

    def _apply_diff(self, ws) -> None:               # pragma: no cover
        """订阅集合变化 → 增量 subscribe / unsubscribe ✓"""
        raise NotImplementedError

    def parse(self, raw: str) -> list[tuple[str, str, dict]]:  # pragma: no cover
        """原始消息 → ``[(kind, native, 归一化 dict), …]``"""
        raise NotImplementedError

    def _heartbeat(self, ws) -> None:
        """心跳（默认不发；各所自己实现 ping ✓）"""
        return

    def _send_ping(self, ws, payload: str) -> None:
        now = time.monotonic()
        if now - self._last_ping < self.HEARTBEAT:
            return
        self._last_ping = now
        try:
            ws.send(payload)
        except Exception as error:                       # noqa: BLE001
            self._error = f'心跳失败：{error!r}'

    # ------------------------------------------------------------ 内部
    def _dispatch(self, raw: str) -> None:
        try:
            events = self.parse(raw)
        except (TypeError, ValueError):
            return
        for kind, native, payload in events or []:
            if not native or not payload:
                continue
            self._events += 1
            try:
                self.on_event(str(kind), str(native).upper(), dict(payload))
            except Exception as error:                   # noqa: BLE001
                self._error = f'回调异常：{error!r}'

    def _diff_sets(self) -> tuple[list[str], list[str]]:
        with self._lock:
            add = sorted(self._want - self._sent)
            drop = sorted(self._sent - self._want)
        return add, drop

    def _mark_sent(self) -> None:
        with self._lock:
            self._sent = set(self._want)


# --------------------------------------------------------------- 币安
def normalize_binance(kind: str, data: dict) -> dict:
    if kind == 'book':
        return {'bidPrice': data.get('b'), 'bidQty': data.get('B'),
                'askPrice': data.get('a'), 'askQty': data.get('A')}
    return {'lastPrice': data.get('c'), 'priceChange': data.get('p'),
            'priceChangePercent': data.get('P'),
            'openPrice': data.get('o'), 'highPrice': data.get('h'),
            'lowPrice': data.get('l'), 'volume': data.get('v'),
            'closeTime': data.get('E') or data.get('C'),
            'bidPrice': data.get('b'), 'bidQty': data.get('B'),
            'askPrice': data.get('a'), 'askQty': data.get('A')}


class BinanceStream(StreamBase):
    """币安合并流：``/stream?streams=btcusdt@ticker/...`` ✓"""

    def _open(self, base: str, wanted: set[str]):
        query = '/'.join(sorted(wanted))
        return _open_socket(f'{base}?streams={query}', self.proxy)

    def _apply_diff(self, ws) -> None:
        add, drop = self._diff_sets()
        if add:
            ws.send(json.dumps({'method': 'SUBSCRIBE', 'params': add,
                                'id': int(time.time() * 1000) % 100000}))
        if drop:
            ws.send(json.dumps({'method': 'UNSUBSCRIBE', 'params': drop,
                                'id': int(time.time() * 1000) % 100000 + 1}))
        self._mark_sent()

    def parse(self, raw: str) -> list[tuple[str, str, dict]]:
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            return []
        stream = str(payload.get('stream') or '')
        data = payload.get('data')
        if not stream or not isinstance(data, dict):
            return []
        native = str(data.get('s') or '').upper()
        if not native:
            return []
        kind = 'book' if stream.endswith('@bookTicker') else 'ticker'
        return [(kind, native, normalize_binance(kind, data))]
