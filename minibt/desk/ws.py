"""P0-2：桌面壳的本地 WebSocket 通道（替代每 tick 的 QWebChannel 脚本调用）。

为什么：QtWebEngine 下每个补丁都要 ``runJavaScript``（走 Qt 主线程），
多图 + 实时行情时每 tick 几十个小包会把主线程打满。这里在 Qt 壳启动时起
一个只监听 ``127.0.0.1`` 的 WebSocket 服务（带随机 token）：

* 页面通过 ``WebSocketTransport`` 直连（``ws://127.0.0.1:<port>/ws?token=...``）；
* 后端补丁按 **50 ms** 合帧下发；连续 K 线增量 / 指标 ``mode='last'`` 合并；
* K 线 / 指标序列 / 回放帧等大数组走 **二进制帧**（:mod:`minibt.desk.binary`）；
* 命令由 WS 线程收到后交给 ``desk.submit_command``（切回 Qt 主线程执行）；
* 连接失败 / 关闭时前端 ``WebSocketTransport`` 自动回退 ``QtTransport`` ✓。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import queue
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

from . import binary as _binary
from . import protocol as _protocol

#: WebSocket 握手 GUID（RFC 6455）
WS_GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'

#: 补丁合帧周期（秒）—— 和报告 P0-1/P0-2 的 50 ms 对齐 ✓
BATCH_INTERVAL = 0.05

#: 高频图表补丁：按客户端上报的订阅 scope 路由（旧客户端未上报时不过滤）
SCOPED_PATCH_TYPES = frozenset({
    'kline', 'indicator', 'book', 'position', 'orders', 'cycle',
})

#: 全量首屏/切换大补丁阈值：达到即立刻 flush，不等 50ms 合帧窗口 ✓
_URGENT_ROWS = 64

#: 客户端能力：kline 补丁支持 `cells=[...]` 一格补丁多格落位 ✓
CLIENT_CAP_KLINE_CELLS = 'kline.cells'


class _QuietHTTPServer(ThreadingHTTPServer):
    """关页面 / 刷新时静音连接级异常（WinError 10053 等）✓"""

    daemon_threads = True
    QUIET = (ConnectionAbortedError, ConnectionResetError, BrokenPipeError,
             ConnectionError, TimeoutError, OSError)

    def handle_error(self, request, client_address) -> None:
        import sys as _sys
        error = _sys.exc_info()[1]
        if isinstance(error, self.QUIET):
            return
        super().handle_error(request, client_address)


def patch_should_flush_now(patch: Any) -> bool:
    """首屏 / 布局切换的全量大补丁 → 立即下发（不延迟 50ms 窗口）✓

    稳态小增量（kline replace=False / indicator mode='last'）仍走 50ms 合帧
    以合并高频补丁；首屏全量 K 线 / 全量指标是用户等待的关键路径，不能
    白白多等一个合帧窗口。
    """
    if not isinstance(patch, dict):
        return False
    kind = str(patch.get('type') or '')
    if kind == 'kline':
        bars = patch.get('bars')
        return bool(patch.get('replace')) and isinstance(bars, list) \
            and len(bars) >= _URGENT_ROWS
    if kind == 'local_kline':
        # 本地 K 线补丁始终是整份快照（没有 replace 标志）→ 同样立刻下发 ✓
        bars = patch.get('bars')
        return isinstance(bars, list) and len(bars) >= _URGENT_ROWS
    if kind == 'layout':
        return True
    if kind == 'log':
        # 运行日志频率低且小：不等 50ms 窗口，避免布局/加载日志排到下一批
        # 与首屏渲染叠在一起（client-perf transport 更稳）✓
        return True
    if kind in ('indicator', 'local_indicator'):
        if str(patch.get('mode') or '') == 'last':
            return False
        items = patch.get('items')
        if isinstance(items, list):
            for item in items:
                if not isinstance(item, dict):
                    continue
                data = item.get('data')
                if isinstance(data, list) and len(data) >= _URGENT_ROWS:
                    return True
        return False
    return False


def _scope_active_symbol(scope: Optional[dict]) -> tuple:
    """提取 scope 的 (激活页 id, 激活图表合约)；缺 symbol 时从 chart: 页 id 推导"""
    active_page = str(scope.get('page') or '')
    active_symbol = str(scope.get('symbol') or '')
    if not active_symbol and active_page.startswith('chart:'):
        active_symbol = active_page[len('chart:'):].split('~', 1)[0]
    return active_page, active_symbol


def patch_allowed_for_scope(patch: Any, scope: Optional[dict]) -> bool:
    """按客户端订阅 scope 过滤补丁（只过滤图表高频补丁，其它/全局补丁一律下发）"""
    if scope is None or not isinstance(patch, dict):
        return True
    kind = str(patch.get('type') or '')
    if kind not in SCOPED_PATCH_TYPES:
        return True
    active_page, active_symbol = _scope_active_symbol(scope)
    page = str(patch.get('page') or '')
    symbol = str(patch.get('symbol') or '')
    if page:
        if page == active_page:
            return True
        # 同合约重复页激活时（chart:X~2），后端规范页补丁仍带 chart:X
        if active_symbol and page == f'chart:{active_symbol}':
            return True
        return False
    if symbol:
        if not active_symbol:
            return False
        return symbol == active_symbol
    return True


def ws_accept(key: str) -> str:
    digest = hashlib.sha1((str(key or '') + WS_GUID).encode('utf-8')).digest()
    return base64.b64encode(digest).decode('ascii')


# ==========================================================================
# 合帧 / 增量合并（纯函数，测试可直接断言 ✓）
# ==========================================================================
def _row_time(row):
    if isinstance(row, dict):
        return row.get('time')
    if isinstance(row, (list, tuple)) and len(row) >= 2:
        return row[0]
    return None


def _merge_rows(base, delta):
    """按时间列把增量行合并进已有序列（覆盖同时间 / 末尾追加）✓

    同时支持 K 线 dict 行（{time, open, ...}）、指标 [time, value]
    对、以及 markers / shapeRows 的 dict 行。
    """
    rows = list(base or [])
    for row in delta or []:
        stamp = _row_time(row)
        if stamp is None:
            continue
        if rows and _row_time(rows[-1]) == stamp:
            rows[-1] = dict(row) if isinstance(row, dict) else list(row)
        elif not rows or (_row_time(rows[-1]) is not None
                          and stamp > _row_time(rows[-1])):
            rows.append(dict(row) if isinstance(row, dict) else list(row))
        else:
            replaced = False
            for index in range(len(rows) - 1, -1, -1):
                previous = _row_time(rows[index])
                if previous == stamp:
                    rows[index] = (dict(row) if isinstance(row, dict)
                                   else list(row))
                    replaced = True
                    break
                if previous is not None and previous < stamp:
                    rows.insert(index + 1,
                                dict(row) if isinstance(row, dict)
                                else list(row))
                    replaced = True
                    break
            if not replaced:
                rows.insert(0, dict(row) if isinstance(row, dict)
                            else list(row))
    return rows


def _merge_indicator(prev: dict, new: dict) -> Optional[dict]:
    """把同一序列的 indicator ``mode='last'`` 增量合并到前一包里 ✓"""
    prev_items = prev.get('items')
    new_items = new.get('items')
    if not isinstance(prev_items, list) or not isinstance(new_items, list):
        return None
    merged = dict(prev)
    items = [dict(item) if isinstance(item, dict) else item
             for item in prev_items]
    by_key = {str(item.get('key') or ''): index
              for index, item in enumerate(items)
              if isinstance(item, dict)}
    for update in new_items:
        if not isinstance(update, dict):
            return None
        key = str(update.get('key') or '')
        index = by_key.get(key)
        if index is None:
            # 新出现的序列（比如新增了指标）→ 追加
            by_key[key] = len(items)
            items.append(dict(update))
            continue
        old = items[index]
        if not isinstance(old, dict):
            return None
        patch = {name: value for name, value in update.items()
                 if name not in ('data', 'markers', 'shapeRows')}
        old.update(patch)
        for field in ('data', 'markers', 'shapeRows'):
            if field in update:
                old[field] = _merge_rows(old.get(field), update.get(field))
    merged['items'] = items
    for key, value in new.items():
        if key not in ('items', 'mode'):
            merged[key] = value
    if new.get('mode'):
        merged['mode'] = new.get('mode')
    return merged


#: 同一目标只保留**最新快照**的补丁类型 → 50ms 窗口内后写覆盖前写 ✓
#: （K 线 / 指标增量走下面专门的合并逻辑，不在此表）
_SNAPSHOT_FIELDS = {
    'book': ('symbol', 'page', 'cell'),
    'orders': ('symbol', 'cell', 'cell_symbol', 'local', 'page'),
    'position': ('symbol', 'cell', 'cell_symbol', 'local', 'page'),
    'account': ('symbol', 'page', 'cell', 'key'),
    'local_account': ('symbol', 'page', 'cell', 'key', 'local'),
    'trading': ('symbol', 'page', 'cell', 'key', 'local'),
    'account_kind': ('page', 'cell', 'local'),
    'alerts': ('symbol', 'page', 'cell', 'local'),
    'risk': (),
}


def _snapshot_key(kind: str, patch: dict) -> tuple:
    fields = _SNAPSHOT_FIELDS[kind]
    return (kind,) + tuple(
        '' if patch.get(name) is None else str(patch.get(name))
        for name in fields)


def _client_supports(client: Any, capability: str) -> bool:
    """客户端是否上报了某个能力（scope.caps；旧客户端无 scope → False）✓"""
    scope = getattr(client, 'scope', None)
    if not isinstance(scope, dict):
        return False
    caps = scope.get('caps')
    if isinstance(caps, (list, tuple, set)):
        return capability in {str(item) for item in caps}
    return False


def _merge_kline_cell_patch(prev: Any, patch: Any) -> Optional[dict]:
    """同页 / 同合约 / 同 bars / 同选项的相邻 kline 补丁 → cells=[...] 合并 ✓"""
    if not isinstance(prev, dict) or not isinstance(patch, dict):
        return None
    if str(prev.get('type') or '') != 'kline' \
            or str(patch.get('type') or '') != 'kline':
        return None
    for name in ('symbol', 'page'):
        if str(prev.get(name) or '') != str(patch.get(name) or ''):
            return None
    if bool(prev.get('replace')) != bool(patch.get('replace')):
        return None
    try:
        if int(prev.get('cycle') or 0) != int(patch.get('cycle') or 0):
            return None
    except (TypeError, ValueError):
        return None
    # 共享同一个 bars 引用才合并（避免误合内容不同但恰好相等的列表）
    if prev.get('bars') is not patch.get('bars'):
        return None
    cell = prev.get('cell')
    next_cell = patch.get('cell')
    if cell is None or next_cell is None:
        return None
    prev_keys = set(prev) - {'cell', 'cells', '_seq'}
    next_keys = set(patch) - {'cell', 'cells', '_seq'}
    if prev_keys != next_keys:
        return None
    def _same_value(a, b, key=''):
        # data_quality 里 `checked_at` / `age_seconds` 是每次读取的时点，
        # 同数据集多格共享 bars 时不能因为这些时点字段不同而失去合并机会 ✓
        if key in ('checked_at', 'age_seconds'):
            return True
        if isinstance(a, dict) and isinstance(b, dict):
            if set(a) != set(b):
                return False
            return all(_same_value(a[k], b[k], k) for k in a)
        if isinstance(a, list) and isinstance(b, list):
            return len(a) == len(b) and all(
                _same_value(x, y, key) for x, y in zip(a, b))
        return a == b

    for name in prev_keys:
        if name == 'bars':
            continue
        if not _same_value(prev.get(name), patch.get(name), name):
            return None
    cells = list(prev.get('cells') or [cell])
    if next_cell in cells:
        return None
    merged = dict(prev)
    merged['cells'] = cells + [next_cell]
    merged['cell'] = cells[0]
    if '_seq' in prev or '_seq' in patch:
        try:
            merged['_seq'] = max(int(prev.get('_seq') or 0),
                                 int(patch.get('_seq') or 0))
        except (TypeError, ValueError):
            merged['_seq'] = patch.get('_seq', prev.get('_seq'))
    return merged


def _merge_local_kline_cell_patch(prev: Any, patch: Any) -> Optional[dict]:
    """同页 / 同 CSV / **同一 bars 引用**的相邻 local_kline → cells 合并 ✓

    `_on_local_layout` 对同数据集多格只读取 / 转换一次 bars，共享引用时
    编码层可以把 9 格合成 1 个补丁（bars 只写一次，前端按 cells 分格渲染）✓
    """
    if not isinstance(prev, dict) or not isinstance(patch, dict):
        return None
    if str(prev.get('type') or '') != 'local_kline' \
            or str(patch.get('type') or '') != 'local_kline':
        return None
    for name in ('name', 'page'):
        if str(prev.get(name) or '') != str(patch.get(name) or ''):
            return None
    if prev.get('bars') is not patch.get('bars'):
        return None
    cell = prev.get('cell')
    next_cell = patch.get('cell')
    if cell is None or next_cell is None:
        return None
    prev_keys = set(prev) - {'cell', 'cells', '_seq'}
    next_keys = set(patch) - {'cell', 'cells', '_seq'}
    if prev_keys != next_keys:
        return None
    def _same_local_value(a, b, key=''):
        if key in ('checked_at', 'age_seconds'):
            return True
        if isinstance(a, dict) and isinstance(b, dict):
            if set(a) != set(b):
                return False
            return all(_same_local_value(a[k], b[k], k) for k in a)
        if isinstance(a, list) and isinstance(b, list):
            return len(a) == len(b) and all(
                _same_local_value(x, y, key) for x, y in zip(a, b))
        return a == b

    for name in prev_keys:
        if name == 'bars':
            continue
        if not _same_local_value(prev.get(name), patch.get(name), name):
            return None
    cells = list(prev.get('cells') or [cell])
    if next_cell in cells:
        return None
    merged = dict(prev)
    merged['cells'] = cells + [next_cell]
    merged['cell'] = cells[0]
    if '_seq' in prev or '_seq' in patch:
        try:
            merged['_seq'] = max(int(prev.get('_seq') or 0),
                                 int(patch.get('_seq') or 0))
        except (TypeError, ValueError):
            merged['_seq'] = patch.get('_seq', prev.get('_seq'))
    return merged


def coalesce_patches(patches: list) -> list:
    """50 ms 窗口内的补丁合并（K 线增量 / 指标 last 增量 / 快照后写覆盖）✓"""
    out: list = []
    index: dict[tuple, int] = {}
    for patch in patches or []:
        if not isinstance(patch, dict):
            out.append(patch)
            continue
        kind = str(patch.get('type') or '')
        if kind in _SNAPSHOT_FIELDS:
            key = _snapshot_key(kind, patch)
            at = index.get(key)
            if at is not None:
                out[at] = None            # 后写覆盖：旧快照作废（保持新快照顺序）✓
            index[key] = len(out)
            out.append(patch)
            continue
        if kind in ('kline', 'local_kline', 'compare_kline'):
            key = (kind, str(patch.get('symbol') or patch.get('name') or ''),
                   str(patch.get('page') or ''),
                   patch.get('cell') if patch.get('cell') is not None else '')
            at = index.get(key)
            if at is not None and isinstance(out[at], dict):
                prev = out[at]
                prev_bars = prev.get('bars') or []
                new_bars = patch.get('bars') or []
                if not isinstance(prev_bars, list):
                    prev_bars = []
                if not isinstance(new_bars, list):
                    new_bars = []
                if patch.get('replace') is False:
                    if prev.get('replace') is False:
                        merged = dict(prev)
                        merged['bars'] = list(prev_bars) + list(new_bars)
                        for name, value in patch.items():
                            if name != 'bars':
                                merged[name] = value
                        out[at] = merged
                    else:
                        merged = dict(prev)
                        merged['bars'] = _merge_rows(prev_bars, new_bars)
                        for name, value in patch.items():
                            if name not in ('bars', 'replace'):
                                merged[name] = value
                        out[at] = merged
                    continue
                # replace=True → 用新全量替换旧的
                out[at] = patch
                continue
            index[key] = len(out)
            out.append(patch)
            continue
        if kind in ('indicator', 'local_indicator'):
            key = (kind, str(patch.get('symbol') or ''),
                   str(patch.get('page') or ''),
                   patch.get('cell') if patch.get('cell') is not None else '',
                   str(patch.get('strategy') or ''))
            at = index.get(key)
            if at is not None and isinstance(out[at], dict):
                prev = out[at]
                if str(patch.get('mode') or '') != 'last':
                    # 全量快照：直接覆盖之前的同目标补丁
                    out[at] = patch
                    continue
                merged = _merge_indicator(prev, patch)
                if merged is not None:
                    out[at] = merged
                    continue
            index[key] = len(out)
            out.append(patch)
            continue
        out.append(patch)
    return [item for item in out if item is not None]


# ==========================================================================
# 单连接 + 服务端
# ==========================================================================
def _frame(opcode: int, payload: bytes = b'') -> bytes:
    header = bytearray([0x80 | int(opcode)])
    size = len(payload)
    if size < 126:
        header.append(size)
    elif size < 65536:
        header.append(126)
        header.extend(size.to_bytes(2, 'big'))
    else:
        header.append(127)
        header.extend(size.to_bytes(8, 'big'))
    return bytes(header) + payload


class _Client:
    """一条 WS 连接：独立发送线程 + 队列（慢客户端不拖住其它页面 ✓）"""

    def __init__(self, hub, conn_id: int, rfile, wfile):
        self.hub = hub
        self.id = conn_id
        self.rfile = rfile
        self.wfile = wfile
        self.alive = True
        #: 客户端上报的订阅 scope（None = 旧客户端未上报 → 不过滤）
        self.scope: Optional[dict] = None
        self._queue: 'queue.Queue' = queue.Queue(maxsize=2000)
        #: Phase C：慢客户端丢帧统计（只丢可重算的 forming 增量，不丢全量/命令）
        self.dropped = 0
        self._dropped_by_kind: dict[str, int] = {}
        self._writer = threading.Thread(
            target=self._write_loop, name=f'desk-ws-w-{conn_id}', daemon=True)
        self._writer.start()

    def enqueue(self, opcode: int, payload: bytes = b'',
                *, droppable: bool = False, label: str = '') -> None:
        if not self.alive:
            return
        item = (int(opcode), bytes(payload), bool(droppable), str(label or ''))
        try:
            self._queue.put_nowait(item)
        except queue.Full:
            # 客户端太慢（Phase C 有界 outbox）：**优先丢可重算的 forming
            # 增量**（同 bar 原位覆盖的 kline delta / indicator last），找不到
            # 才丢最旧帧；全量切换 / 订单 / 告警等关键补丁不会被先丢 ✓
            dropped = None
            try:
                with self._queue.mutex:
                    q = self._queue.queue
                    index = next(
                        (i for i, entry in enumerate(q)
                         if isinstance(entry, tuple)
                         and len(entry) >= 3 and entry[2]), None)
                    if index is None:
                        index = 0 if q else None
                    if index is not None:
                        dropped = q[index]
                        del q[index]
                    q.append(item)
                    self._queue.unfinished_tasks += 1
                    self._queue.not_empty.notify()
            except Exception:                                    # noqa: BLE001
                return
            self.dropped += 1
            kind = str(dropped[3] if isinstance(dropped, tuple)
                       and len(dropped) > 3 else '') or 'unknown'
            self._dropped_by_kind[kind] = int(
                self._dropped_by_kind.get(kind, 0)) + 1
            try:
                stats = self.hub._stats
                stats['client_dropped'] = int(
                    stats.get('client_dropped', 0)) + 1
                by_kind = stats.setdefault('client_dropped_by_kind', {})
                by_kind[kind] = int(by_kind.get(kind, 0)) + 1
            except Exception:                                    # noqa: BLE001
                ...

    def send_text(self, text: str, *, droppable: bool = False,
                  label: str = '') -> None:
        self.enqueue(0x1, str(text).encode('utf-8'),
                     droppable=droppable, label=label)

    def send_binary(self, data: bytes, *, droppable: bool = False,
                    label: str = '') -> None:
        self.enqueue(0x2, data, droppable=droppable, label=label)

    def close(self, code: int = 1000) -> None:
        if not self.alive:
            return
        try:
            self._queue.put_nowait((0x8, int(code).to_bytes(2, 'big'),
                                    False, 'close'))
        except Exception:                                        # noqa: BLE001
            ...
        self.alive = False
        try:
            self._queue.put_nowait(None)
        except Exception:                                        # noqa: BLE001
            ...

    def _write_loop(self) -> None:
        while True:
            try:
                item = self._queue.get(timeout=15.0)
            except queue.Empty:
                # 心跳 ping（保活 + 触发死连接断开）
                try:
                    self.wfile.write(_frame(0x9, b'keep'))
                    self.wfile.flush()
                except Exception:                                # noqa: BLE001
                    break
                continue
            if item is None:
                break
            opcode, payload = (item[0], item[1]) if isinstance(item, tuple) else item
            try:
                self.wfile.write(_frame(opcode, payload))
                self.wfile.flush()
            except Exception:                                    # noqa: BLE001
                break
            if opcode == 0x8:
                break
        self.alive = False
        try:
            self.wfile.close()
        except Exception:                                        # noqa: BLE001
            ...
        self.hub.remove(self)


class DeskSocketHub:
    """本地 WS 服务：命令上行 + 50ms 合帧补丁下行（二进制大数组）✓"""

    def __init__(self, desk, *, batch_interval: float = BATCH_INTERVAL,
                 token: Optional[str] = None):  # noqa: UP045
        self.desk = desk
        self.batch_interval = max(0.005, float(batch_interval or 0.05))
        self.token = str(token or secrets.token_urlsafe(24))
        self.port = 0
        self.url = ''
        self._server: Optional[ThreadingHTTPServer] = None  # noqa: UP045
        self._thread: Optional[threading.Thread] = None  # noqa: UP045
        self._flusher: Optional[threading.Thread] = None  # noqa: UP045
        self._lock = threading.RLock()
        self._clients: dict[int, _Client] = {}
        self._seq = 0
        #: (source_ms, patch)：source_ms 用于 source-to-screen 延迟指标 ✓
        self._incoming: list[tuple[float, dict]] = []
        self._first_at = 0.0
        self._flush_now = False
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._closed = False
        self._deduper = _protocol.PatchDeduper()
        #: 下行帧 / 字节 / 合帧统计（诊断 perf_report()['ws'] ✓）
        self._stats: dict[str, Any] = {
            'flushes': 0,
            'incoming': 0,
            'merged': 0,
            'coalesced': 0,
            'deduped': 0,
            'text_patches': 0,
            'text_frames': 0,
            'text_bytes': 0,
            'binary_patches': 0,
            'binary_frames': 0,
            'binary_bytes': 0,
            'binary_batched_frames': 0,
            'client_dropped': 0,
            'client_dropped_by_kind': {},
            'by_type': {},
        }
        #: 下行补丁全局序号（前端按 `_seq` 丢弃重连/迟到旧包 ✓）
        self._out_seq = 0

    # ------------------------------------------------------------ 生命周期
    def start(self, host: str = '127.0.0.1', port: int = 0) -> 'DeskSocketHub':
        hub = self
        expected_token = self.token

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *_args) -> None:
                pass                                          # 静音

            def _supplied_token(self) -> str:
                query = parse_qs(urlparse(self.path).query)
                return str((query.get('token') or [''])[0]
                           or self.headers.get('X-Desk-Token') or '')

            def _send_json(self, code: int, payload: dict) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
                self.send_response(code)
                self.send_header('Content-Type',
                                 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except Exception:                            # noqa: BLE001
                    ...

            def do_GET(self) -> None:                        # noqa: N802
                path = self.path.split('?', 1)[0]
                if path == '/health':
                    self._send_json(200, {'ok': True, 'clients': hub.count()})
                    return
                if path != '/ws':
                    self._send_json(404, {'ok': False, 'error': 'not found'})
                    return
                key = str(self.headers.get('Sec-WebSocket-Key') or '')
                if not key:
                    self._send_json(400, {'ok': False,
                                          'error': 'not a websocket'})
                    return
                supplied = self._supplied_token()
                if not hmac.compare_digest(str(supplied), str(expected_token)):
                    self._send_json(403, {'ok': False,
                                          'error': 'invalid token'})
                    return
                self.send_response(101, 'Switching Protocols')
                self.send_header('Upgrade', 'websocket')
                self.send_header('Connection', 'Upgrade')
                self.send_header('Sec-WebSocket-Accept', ws_accept(key))
                self.end_headers()
                self._serve_client()

            def _read_frame(self):
                head = self.rfile.read(2)
                if not head or len(head) < 2:
                    return None
                first, second = head[0], head[1]
                opcode = first & 0x0F
                masked = bool(second & 0x80)
                length = second & 0x7F
                if length == 126:
                    raw = self.rfile.read(2)
                    if not raw:
                        return None
                    length = int.from_bytes(raw, 'big')
                elif length == 127:
                    raw = self.rfile.read(8)
                    if not raw:
                        return None
                    length = int.from_bytes(raw, 'big')
                mask = self.rfile.read(4) if masked else b''
                payload = self.rfile.read(length) if length else b''
                if len(payload) < length:
                    return None
                if masked and mask:
                    payload = bytes(byte ^ mask[index % 4]
                                    for index, byte in enumerate(payload))
                return opcode, payload

            def _serve_client(self) -> None:
                client = hub.add(self.rfile, self.wfile)
                try:
                    while hub._closed is False and client.alive:
                        frame_data = self._read_frame()
                        if frame_data is None:
                            break
                        opcode, payload = frame_data
                        if opcode == 0x8:                     # close
                            client.close(1000)
                            break
                        if opcode == 0x9:                     # ping
                            client.enqueue(0xA, payload)
                            continue
                        if opcode == 0xA:                     # pong
                            continue
                        if opcode != 0x1:                     # 只收文本命令
                            continue
                        try:
                            message = json.loads(
                                payload.decode('utf-8') or '{}')
                        except Exception:                    # noqa: BLE001
                            continue
                        if isinstance(message, dict):
                            hub._dispatch_command(message, client=client)
                except (BrokenPipeError, ConnectionResetError,
                        ConnectionAbortedError, OSError):
                    ...
                finally:
                    client.close()
                    hub.remove(client)

        server = _QuietHTTPServer((str(host or '127.0.0.1'),
                                   int(port or 0)), Handler)
        server.daemon_threads = True
        server.request_queue_size = 64
        self._server = server
        self.port = int(server.server_address[1])
        self.url = f'ws://127.0.0.1:{self.port}/ws'
        self._thread = threading.Thread(
            target=server.serve_forever, kwargs={'poll_interval': 0.2},
            name='desk-ws-server', daemon=True)
        self._thread.start()
        self._flusher = threading.Thread(
            target=self._flush_loop, name='desk-ws-batch', daemon=True)
        self._flusher.start()
        return self

    def stop(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._stop.set()
        self._wake.set()
        try:
            self.flush()
        except Exception:                                        # noqa: BLE001
            ...
        with self._lock:
            clients = list(self._clients.values())
            self._clients.clear()
        for client in clients:
            try:
                client.close(1001)
            except Exception:                                    # noqa: BLE001
                ...
        server = self._server
        if server is not None:
            try:
                server.shutdown()
            except Exception:                                    # noqa: BLE001
                ...
            try:
                server.server_close()
            except Exception:                                    # noqa: BLE001
                ...

    # ------------------------------------------------------------ 连接管理
    def add(self, rfile, wfile) -> _Client:
        with self._lock:
            self._seq += 1
            client = _Client(self, self._seq, rfile, wfile)
            self._clients[client.id] = client
            return client

    def remove(self, client) -> None:
        with self._lock:
            self._clients.pop(getattr(client, 'id', -1), None)

    def count(self) -> int:
        with self._lock:
            return len(self._clients)

    def stats(self) -> dict:
        """下行帧 / 字节 / 合帧统计快照（浅拷贝 ✓）"""
        return dict(self._stats, by_type=dict(self._stats.get('by_type') or {}))

    def _mirror_stats(self) -> None:
        try:
            setattr(self.desk, '_ws_stats', self.stats())
        except Exception:                                        # noqa: BLE001
            ...

    # ------------------------------------------------------------ 上行命令
    def _update_client_scope(self, client: _Client, payload: dict) -> None:
        """前端 activate() 上报的「当前可见页 / 合约 / 可见行情 keys」→ scope ✓"""
        if not isinstance(payload, dict):
            return
        page = str(payload.get('page') or '')
        symbol = str(payload.get('symbol') or '')
        if not symbol and page.startswith('chart:'):
            symbol = page[len('chart:'):].split('~', 1)[0]

        def _str_set(value) -> set:
            if isinstance(value, (list, tuple, set)):
                return {str(item) for item in value if item is not None}
            return set()

        pages = _str_set(payload.get('pages'))
        if not pages and page:
            pages = {page}
        scope = {
            'page': page,
            'symbol': symbol,
            'pages': pages,
            'keys': _str_set(payload.get('keys')),
            'symbols': _str_set(payload.get('symbols')),
            'caps': _str_set(payload.get('caps')),
        }
        with self._lock:
            client.scope = scope

    def _update_client_visible(self, client: _Client, payload: dict) -> None:
        """报价页 `visible` 命令：同步可见行情 keys 到客户端 scope ✓"""
        if not isinstance(payload, dict):
            return
        if 'keys' in payload:
            keys = payload.get('keys') or []
            if not isinstance(keys, (list, tuple, set)):
                keys = []
            key_set = {str(item) for item in keys if item is not None}
        elif payload.get('hidden'):
            key_set = set()
        else:
            return
        with self._lock:
            scope = client.scope
            if isinstance(scope, dict):
                updated = dict(scope)
                updated['keys'] = key_set
                client.scope = updated

    def _dispatch_command(self, message: dict, client: Optional[_Client] = None) -> None:
        cmd = str(message.get('cmd') or message.get('type') or '')
        if client is not None:
            if cmd == 'ui_state':
                self._update_client_scope(client, message.get('payload') or {})
            elif cmd == 'visible':
                self._update_client_visible(client, message.get('payload') or {})
        if not cmd or cmd == 'ping':
            return
        payload = message.get('payload')
        if payload is None:
            payload = {}
        command = {'cmd': cmd, 'payload': payload}
        submit = getattr(self.desk, 'submit_command', None)
        try:
            if callable(submit):
                submit(command)
            else:
                handler = getattr(self.desk, 'handle_payload', None)
                if callable(handler):
                    handler(command)
                else:
                    self.desk.handle(_protocol.encode_command(command))
        except Exception as error:                               # noqa: BLE001
            print(f'[desk] WS 命令失败 {cmd}: {error!r}', flush=True)

    # ------------------------------------------------------------ 下行补丁
    def publish(self, patch: Any) -> None:
        """收一个补丁进 50ms 合帧队列（线程安全 ✓；按客户端 scope 过滤）"""
        if self._closed or not isinstance(patch, dict):
            return
        with self._lock:
            clients = [item for item in self._clients.values() if item.alive]
            if not clients:
                return                # 没连接（Qt 回退路径由 DeskWindow 另发）
            if not any(patch_allowed_for_scope(patch, item.scope)
                       for item in clients):
                return                # 当前所有客户端都不订阅这个补丁 → 不占队列
            self._incoming.append((time.time() * 1000.0, patch))
            if len(self._incoming) > 1000:
                # 极端堆积（前端卡死）→ 丢最旧的（保留 boot/settings 等近包）
                del self._incoming[:len(self._incoming) - 1000]
            if not self._first_at:
                self._first_at = time.monotonic()
            if patch_should_flush_now(patch):
                # ★ 首屏全量不等 50ms 窗口：立刻唤醒 flusher ✓
                self._flush_now = True
            self._wake.set()

    def _flush_loop(self) -> None:
        while not self._stop.is_set():
            with self._lock:
                has_data = bool(self._incoming)
                immediate = bool(self._flush_now)
                if immediate:
                    self._flush_now = False
                due = 0.0 if immediate else (
                    (self._first_at + self.batch_interval
                     - time.monotonic()) if has_data else 0.0)
            if not has_data:
                self._wake.wait(0.2)
                self._wake.clear()
                continue
            if due > 0:
                # ★ 等待窗口时可被新补丁唤醒（首屏全量 urgent 需要立即 flush）✓
                self._wake.wait(min(due, 0.05))
                self._wake.clear()
                continue
            try:
                self.flush()
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] WS flush 失败: {error!r}', flush=True)

    def _clients_for_patch(self, patch: dict) -> list:
        with self._lock:
            clients = [item for item in self._clients.values() if item.alive]
        return [item for item in clients
                if patch_allowed_for_scope(patch, item.scope)]

    def _broadcast(self, opcode: int, data: bytes) -> None:
        with self._lock:
            clients = list(self._clients.values())
        for client in clients:
            if opcode == 0x1:
                client.send_text(data.decode('utf-8'))
            else:
                client.send_binary(data)

    def _send_text_batch(self, patches: list,
                         source_ms: Optional[float] = None) -> None:
        if not patches:
            return
        if len(patches) == 1:
            payload = {'type': 'patch', 'patch': patches[0]}
        else:
            payload = {'type': 'patch_batch', 'patches': list(patches)}
        if source_ms is not None:
            payload['t'] = round(float(source_ms), 3)
        text = _protocol._dumps(payload)                          # noqa: SLF001
        data = text.encode('utf-8')
        self._stats['text_patches'] += len(patches)
        self._stats['text_frames'] += 1
        self._stats['text_bytes'] += len(data)
        self._broadcast(0x1, data)
        self._mirror_stats()

    @staticmethod
    def _patches_droppable(patches) -> tuple[bool, str]:
        """这组补丁是否只是可重算的 forming 增量（慢客户端可先丢）✓"""
        kinds = []
        ok = bool(patches)
        for patch in patches or []:
            if not isinstance(patch, dict):
                ok = False
                break
            kind = str(patch.get('type') or '')
            kinds.append(kind)
            if kind in ('kline', 'local_kline', 'compare_kline'):
                if bool(patch.get('replace')):
                    ok = False
                    break
            elif kind in ('indicator', 'local_indicator'):
                if str(patch.get('mode') or '') != 'last':
                    ok = False
                    break
            else:
                ok = False
                break
        label = ','.join(dict.fromkeys(kinds))
        return ok, label

    def flush(self) -> int:
        """立刻合并并**按客户端 scope 路由**发送当前队列里的补丁 ✓"""
        with self._lock:
            pending = self._incoming
            self._incoming = []
            self._first_at = 0.0
        if not pending:
            return 0
        # 本批补丁里最早的一个作为 source timestamp（保守取最老 ✓）
        source_ms = min(item[0] for item in pending)
        merged = coalesce_patches([item[1] for item in pending])
        self._stats['flushes'] += 1
        self._stats['incoming'] += len(pending)
        self._stats['merged'] += len(merged)
        self._stats['coalesced'] += len(pending) - len(merged)
        text_batches: dict[int, tuple] = {}
        # 同一客户端同一窗口内连续的多条二进制补丁 → 合并成一个 DSP2 帧
        binary_batches: dict[int, tuple] = {}
        # ★ 发送时才真正编码：多补丁合帧（DSP2）只需要 encode_binary_batch ✓
        #   （以前每条 patch 先 encode_binary_patch 一次，合帧时又重编码，
        #    9 格同款 K 线白编码 9 次 —— 这里按 patch / 批量缓存复用 ✓）
        single_frame_cache: dict[int, Any] = {}
        batch_frame_cache: dict[tuple, Any] = {}

        def flush_binary(client_id: int) -> None:
            entry = binary_batches.pop(client_id, None)
            if not entry:
                return
            client, patches = entry
            if len(patches) == 1:
                cache_key = id(patches[0])
                if cache_key not in single_frame_cache:
                    single_frame_cache[cache_key] = _binary.encode_binary_patch(
                        patches[0], source_ms=source_ms)
                frame = single_frame_cache[cache_key]
                if frame is None:
                    return
                drop_ok, drop_label = self._patches_droppable(patches)
                if isinstance(client, _Client):
                    client.send_binary(frame, droppable=drop_ok,
                                       label=drop_label)
                else:
                    client.send_binary(frame)
                self._stats['binary_patches'] += 1
                self._stats['binary_frames'] += 1
                self._stats['binary_bytes'] += len(frame)
                return
            batch_key = tuple(id(patch) for patch in patches)
            if batch_key not in batch_frame_cache:
                batch_frame_cache[batch_key] = _binary.encode_binary_batch(
                    patches, source_ms=source_ms)
            frame = batch_frame_cache[batch_key]
            if frame is not None:
                drop_ok, drop_label = self._patches_droppable(patches)
                if isinstance(client, _Client):
                    client.send_binary(frame, droppable=drop_ok,
                                       label=drop_label)
                else:
                    client.send_binary(frame)
                self._stats['binary_patches'] += len(patches)
                self._stats['binary_frames'] += 1
                self._stats['binary_bytes'] += len(frame)
                if len(patches) > 1:
                    self._stats['binary_batched_frames'] += 1

        def flush_batch(client_id: int) -> None:
            entry = text_batches.pop(client_id, None)
            if not entry:
                return
            client, batch = entry
            if not batch:
                return
            if len(batch) == 1:
                payload = {'type': 'patch', 'patch': batch[0]}
            else:
                payload = {'type': 'patch_batch', 'patches': list(batch)}
            payload['t'] = round(float(source_ms), 3)
            text = _protocol._dumps(payload)                      # noqa: SLF001
            drop_ok, drop_label = self._patches_droppable(batch)
            if isinstance(client, _Client):
                client.send_text(text, droppable=drop_ok,
                                 label=drop_label)
            else:
                client.send_text(text)
            self._stats['text_patches'] += len(batch)
            self._stats['text_frames'] += 1
            self._stats['text_bytes'] += len(text.encode('utf-8'))

        def queue_text(client, patch: dict) -> None:
            # 文本补丁前先把该客户端已攒的二进制合帧发掉（保持顺序 ✓）
            flush_binary(client.id)
            entry = text_batches.get(client.id)
            if entry is None:
                text_batches[client.id] = (client, [patch])
            elif _client_supports(client, CLIENT_CAP_KLINE_CELLS):
                merged_patch = (
                    _merge_kline_cell_patch(entry[1][-1], patch)
                    or _merge_local_kline_cell_patch(entry[1][-1], patch)
                )
                if merged_patch is not None:
                    entry[1][-1] = merged_patch
                else:
                    entry[1].append(patch)
            else:
                entry[1].append(patch)

        for patch in merged:
            if not isinstance(patch, dict):
                continue
            if self._deduper.unchanged(patch):
                self._stats['deduped'] += 1
                continue
            clients = self._clients_for_patch(patch)
            if not clients:
                continue
            # ★ Phase C：补丁序号（前端 `transport.ts` 丢弃 <= lastSeq 的迟到
            #   包）；拷贝后再加 `_seq`，不改调用方原补丁 / 不影响 dedupe ✓
            self._out_seq += 1
            patch = dict(patch)
            patch['_seq'] = self._out_seq
            kind = str(patch.get('type') or 'unknown')
            by_type = self._stats['by_type']
            by_type[kind] = int(by_type.get(kind, 0)) + 1
            if _binary.can_encode_binary_patch(patch):
                for client in clients:
                    flush_batch(client.id)
                    entry = binary_batches.get(client.id)
                    if entry is None:
                        binary_batches[client.id] = (client, [patch])
                    elif _client_supports(client, CLIENT_CAP_KLINE_CELLS):
                        merged_patch = (
                            _merge_kline_cell_patch(entry[1][-1], patch)
                            or _merge_local_kline_cell_patch(
                                entry[1][-1], patch)
                        )
                        if merged_patch is not None:
                            entry[1][-1] = merged_patch
                        else:
                            entry[1].append(patch)
                    else:
                        entry[1].append(patch)
                continue
            for client in clients:
                queue_text(client, patch)
        for client_id in list(binary_batches):
            flush_binary(client_id)
        for client_id in list(text_batches):
            flush_batch(client_id)
        self._mirror_stats()
        return len(pending)


def start_desktop_socket(desk, *, host: str = '127.0.0.1',
                         port: int = 0) -> DeskSocketHub:
    """Qt 桌面壳用：起一个本地 WS hub（页面走 WebSocketTransport ✓）"""
    return DeskSocketHub(desk).start(host=host, port=port)
