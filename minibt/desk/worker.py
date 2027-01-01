"""``desk`` 子进程 worker：**把重计算搬出 GUI 进程**（P0-1）。

为什么不是线程：PyQt / QtWebEngine 的事件循环和 Python 计算在同一个进程里，
纯 Python / pandas / Optuna 的重活即使放在 ``threading.Thread`` 也会一直抢
GIL，实测主线程 3 秒计算 → 单帧卡 2999.9ms（见
``minibt_desk_vs_TalyxTerminal_分析报告.md``）。

这里提供一个**不依赖 Qt / 不依赖 GUI 状态**的通用 worker：

* 父进程：:class:`WorkerClient` —— ``subprocess.Popen`` + JSON 行协议；
* 子进程：``python -u -m minibt.desk.worker --serve``；
* 请求：``{"id": "...", "op": "...", "args": {...}}``；
* 响应：``{"id": "...", "type": "result" | "error" | "event", ...}``
  （``event`` 用于策略回测在跑的过程中持续回传日志 / 进度 / 补丁）。

约定：子进程的 **stdout 只走协议**；用户脚本里的 ``print`` 全部改到 stderr，
避免一行日志把 JSON 流冲坏。
"""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import time
import traceback
import uuid
from collections import OrderedDict
from typing import Any, Optional

from . import protocol as _protocol

#: 子进程环境变量：worker 内部据此避免递归再起 worker
ENV_WORKER = 'MINIBT_DESK_WORKER'

#: worker 协议版本（父 / 子不一致时便于排查）
PROTOCOL_VERSION = 1

#: 后台补丁合帧周期（秒）—— 报告 P0-1 的「50ms 合一次包」✓
BATCH_INTERVAL = 0.05

#: 第 8 项：纯只读、可安全重放的 worker op（策略类有会话副作用，绝不重试）
READONLY_OPS = frozenset({
    'ping', 'indicator_compute', 'indicator_compute_batch',
    'indicator_custom', 'catalog_compute',
    'personal_compute', 'replay_batch', 'indicator_preflight',
})


def _dumps(payload: Any) -> str:
    """紧凑 JSON（NaN / inf 自动转 null，见 :mod:`minibt.desk.protocol`）✓"""
    return _protocol._dumps(payload)  # noqa: SLF001


#: 默认 `prewarm` 模块（compute worker 首帧指标需要 pandas + 轻量内置指标；
#: ★ 加上 scipy.linalg / numba / pandas_ta：Windows 下在 worker 线程池里首次
#:   import scipy.linalg 会卡死 20s+（numba 加载 BLAS 触发），必须在主线程预导入 ✓）
DEFAULT_PREWARM_MODULES = (
    'pandas', 'scipy.linalg', 'numba', 'pandas_ta',
    'minibt.desk.indicators',
)

#: 策略 worker 需要的重依赖（必须由主线程预导入，见 serve 注释）
STRATEGY_PREWARM_MODULES = ('quantstats', 'scipy.stats', 'scipy.linalg')


def prewarm_modules(names) -> list[str]:
    """显式预热重依赖（在 worker 主线程执行，避免 Windows 子线程导入卡死）✓"""
    loaded: list[str] = []
    for name in names or []:
        text = str(name or '').strip()
        if not text or text in loaded:
            continue
        try:
            __import__(text)
            loaded.append(text)
        except Exception:                                        # noqa: BLE001
            ...
    return loaded


def _plain_scalar(value: Any) -> Any:
    """numpy / pandas 标量 → 严格 JSON 值 ✓"""
    if value is None or isinstance(value, (str, bool, int)):
        return value
    try:
        if hasattr(value, 'item') and not isinstance(value, (bytes, bytearray)):
            value = value.item()
    except Exception:                                            # noqa: BLE001
        pass
    if isinstance(value, float):
        return value if value == value and value not in (
            float('inf'), float('-inf')) else None
    # pd.Timestamp / datetime64 → 纳秒 int（protocol.to_seconds 认）
    stamp = getattr(value, 'value', None)
    if isinstance(stamp, int):
        return int(stamp)
    try:
        import pandas as _pd
        if isinstance(value, _pd.Timestamp):
            return int(value.value)
    except Exception:                                            # noqa: BLE001
        pass
    try:
        import numpy as _np
        if isinstance(value, _np.generic):
            return _plain_scalar(value.item())
    except Exception:                                            # noqa: BLE001
        pass
    return str(value)


def encode_frame(frame: Any) -> Any:
    """DataFrame → JSON 安全的列式 dict（不传 index，体积小一半）✓"""
    if frame is None:
        return None
    try:
        import pandas as _pd
    except Exception:                                            # noqa: BLE001
        return None
    if not isinstance(frame, _pd.DataFrame):
        return None
    columns = [str(col) for col in frame.columns]
    data: dict[str, list] = {}
    for col in frame.columns:
        series = frame[col]
        values = None
        try:
            if str(series.dtype).startswith('datetime64'):
                raw = series.to_numpy(dtype='datetime64[ns]').astype(
                    'int64').tolist()
                data[str(col)] = raw
                continue
            values = series.to_numpy(copy=False)
        except Exception:                                        # noqa: BLE001
            values = None
        if values is not None:
            kind = values.dtype.kind
            if kind in 'iub':
                data[str(col)] = values.tolist()
                continue
            if kind == 'f':
                try:
                    import numpy as _np
                    if bool(_np.isfinite(values).all()):
                        data[str(col)] = values.tolist()
                        continue
                except Exception:                            # noqa: BLE001
                    pass
        data[str(col)] = [_plain_scalar(item) for item in series.tolist()]
    return {'columns': columns, 'data': data, 'rows': int(len(frame))}


def decode_frame(payload: Any) -> Any:
    """:func:`encode_frame` 的逆过程（子进程里还原 DataFrame）✓"""
    if not isinstance(payload, dict) or 'columns' not in payload:
        return None
    try:
        import pandas as _pd
    except Exception:                                            # noqa: BLE001
        return None
    data = payload.get('data') or {}
    columns = list(payload.get('columns') or [])
    return _pd.DataFrame({col: list(data.get(col) or [])
                          for col in columns}, columns=columns)


# ==========================================================================
# 第 8 / P0 项：worker 端 frame 缓存 + 尾部增量
# ==========================================================================
_FRAME_CACHE_LOCK = threading.Lock()
_FRAME_CACHE: 'OrderedDict[str, tuple[str, Any]]' = OrderedDict()
_FRAME_CACHE_MAX = max(2, int(os.environ.get('MINIBT_DESK_FRAME_CACHE') or 24))
_FRAME_CACHE_MISS = object()


def _frame_cache_put(key: str, sig: str, frame: Any) -> None:
    if not key or frame is None:
        return
    with _FRAME_CACHE_LOCK:
        _FRAME_CACHE[key] = (str(sig or ''), frame)
        _FRAME_CACHE.move_to_end(key)
        while len(_FRAME_CACHE) > _FRAME_CACHE_MAX:
            _FRAME_CACHE.popitem(last=False)


def resolve_frame(args: dict) -> Any:
    """请求里的 frame → DataFrame（支持完整帧 / `frame_tail` 增量）✓

    * 完整帧：`args['frame']` + `frame_key` + `frame_sig`；
    * 增量：`frame_key` + `frame_base` + `frame_base_rows` + `frame_tail`；
      缓存缺失 / base 不匹配 → 返回 `_FRAME_CACHE_MISS`，父进程重发整帧。
    """
    args = args if isinstance(args, dict) else {}
    key = str(args.get('frame_key') or '')
    sig = str(args.get('frame_sig') or '')
    if args.get('frame') is not None:
        # 同一 frame_key + frame_sig 已在 worker 缓存 → 不再重复解码整帧 ✓
        if key and sig:
            with _FRAME_CACHE_LOCK:
                entry = _FRAME_CACHE.get(key)
                if entry is not None and entry[0] == sig:
                    frame = entry[1]
                else:
                    frame = None
            if frame is not None:
                _frame_cache_put(key, sig, frame)
                return frame
        frame = decode_frame(args.get('frame'))
        _frame_cache_put(key, sig, frame)
        return frame
    if args.get('frame_unchanged') and key:
        with _FRAME_CACHE_LOCK:
            entry = _FRAME_CACHE.get(key)
            if entry is None or entry[0] != str(args.get('frame_base') or ''):
                return _FRAME_CACHE_MISS
            frame = entry[1]
        _frame_cache_put(key, sig, frame)
        return frame
    tail_payload = args.get('frame_tail')
    if tail_payload is not None and key:
        with _FRAME_CACHE_LOCK:
            entry = _FRAME_CACHE.get(key)
            if entry is None or entry[0] != str(args.get('frame_base') or ''):
                return _FRAME_CACHE_MISS
            base = entry[1]
        try:
            import pandas as _pd
            tail = decode_frame(tail_payload)
            if tail is None or list(tail.columns) != list(base.columns):
                return _FRAME_CACHE_MISS
            base_rows = max(0, int(args.get('frame_base_rows') or 0))
            if base_rows > len(base):
                return _FRAME_CACHE_MISS
            head = base.iloc[:base_rows] if base_rows else base.iloc[:0]
            frame = _pd.concat([head, tail], ignore_index=True)
        except Exception:                                        # noqa: BLE001
            return _FRAME_CACHE_MISS
        _frame_cache_put(key, sig, frame)
        return frame
    return decode_frame(args.get('frame'))


# ==========================================================================
# 父进程侧
# ==========================================================================
class WorkerError(RuntimeError):
    """worker 返回的 ``type=error``（或子进程异常退出）"""


class _Pending:
    def __init__(self, req_id: str, op: str, on_event=None, on_done=None):
        self.id = req_id
        self.op = op
        self.on_event = on_event
        self.on_done = on_done
        self.result: Any = None
        self.error: Optional[BaseException] = None
        self.done = threading.Event()


class WorkerClient:
    """一个常驻 worker 子进程（JSON 行协议）✓

    线程安全：多个线程可以同时 ``call`` / ``call_async``；所有写 stdin 都加锁，
    所有读 stdout 都在同一个 reader 线程里分发。
    """

    def __init__(self, name: str = 'worker', *, env: Optional[dict] = None,  # noqa: UP045
                 cwd: Optional[str] = None, python: Optional[str] = None,  # noqa: UP045
                 startup_timeout: float = 60.0):
        self.name = str(name or 'worker')
        self._env_extra = dict(env or {})
        self._cwd = cwd
        self._python = python or sys.executable
        self.startup_timeout = float(startup_timeout)
        self.proc: Optional[subprocess.Popen] = None  # noqa: UP045
        self._lock = threading.RLock()
        self._write_lock = threading.Lock()
        self._pending: dict[str, _Pending] = {}
        self._counter = 0
        self._closed = False
        self._reader: Optional[threading.Thread] = None  # noqa: UP045
        self._err_reader: Optional[threading.Thread] = None  # noqa: UP045
        self._stderr_lines: list[str] = []
        self._started_once = False
        self._restarts = 0
        self._starting = False
        self._last_error = ''

    # ------------------------------------------------------------ 生命周期
    def _worker_env(self) -> dict:
        env = dict(os.environ)
        env.update(self._env_extra)
        env[ENV_WORKER] = '1'
        env['PYTHONIOENCODING'] = 'utf-8'
        env['PYTHONUNBUFFERED'] = '1'
        # 仓库里的 minibt 优先（避免 worker 跑到 site-packages 的旧副本）
        root = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))))
        old = str(env.get('PYTHONPATH') or '')
        parts = [part for part in old.split(os.pathsep) if part]
        if root not in parts:
            parts.insert(0, root)
        env['PYTHONPATH'] = os.pathsep.join(parts)
        return env

    def start(self) -> 'WorkerClient':
        with self._lock:
            if self.proc is not None and self.proc.poll() is None:
                return self
            if self._closed:
                raise WorkerError('worker 已关闭')
            cmd = [self._python, '-u', '-m', 'minibt.desk.worker', '--serve']
            creationflags = 0
            if os.name == 'nt':
                creationflags = int(getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                # P1：后台 worker 降到 Below Normal，别和 GUI / 行情线程抢 CPU
                normal = str(os.environ.get(
                    'MINIBT_DESK_WORKER_NORMAL_PRIORITY') or '').lower()
                if normal not in ('1', 'true', 'yes', 'on'):
                    creationflags |= int(getattr(
                        subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0))
            if self._started_once:
                self._restarts += 1
            self._started_once = True
            self._starting = True
            self._last_error = ''
            self.proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding='utf-8',
                errors='replace',
                bufsize=1,
                cwd=self._cwd,
                env=self._worker_env(),
                creationflags=creationflags,
            )
            self._reader = threading.Thread(
                target=self._read_stdout, name=f'{self.name}-stdout',
                daemon=True)
            self._reader.start()
            self._err_reader = threading.Thread(
                target=self._read_stderr, name=f'{self.name}-stderr',
                daemon=True)
            self._err_reader.start()
        # 启动握手：确认 worker 真的可用（不是 import 失败 / 缺依赖）
        try:
            result = self.call('ping', {}, timeout=self.startup_timeout)
        except Exception as error:
            self._last_error = str(error)[:300]
            self._starting = False
            self.close()
            raise
        self._starting = False
        self.pid = int((result or {}).get('pid') or
                       (self.proc.pid if self.proc else 0))
        return self

    def ensure(self) -> 'WorkerClient':
        if self.proc is None or self.proc.poll() is not None:
            if self._closed:
                raise WorkerError('worker 已关闭')
            self.start()
        return self

    def close(self, kill: bool = True) -> None:
        with self._lock:
            if self._closed and (self.proc is None
                                 or self.proc.poll() is not None):
                return
            self._closed = True
            proc = self.proc
        if proc is not None and proc.poll() is None:
            try:
                if not kill:
                    self._write({'id': 'shutdown', 'op': 'shutdown',
                                 'args': {}})
            except Exception:                                    # noqa: BLE001
                ...
            if kill:
                try:
                    proc.terminate()
                except Exception:                                # noqa: BLE001
                    ...
            try:
                proc.wait(timeout=2.0)
            except Exception:                                    # noqa: BLE001
                try:
                    proc.kill()
                except Exception:                                # noqa: BLE001
                    ...
        self._fail_pending(WorkerError('worker 已关闭'))
        for stream in (getattr(proc, 'stdin', None),
                       getattr(proc, 'stdout', None),
                       getattr(proc, 'stderr', None)):
            try:
                if stream is not None:
                    stream.close()
            except Exception:                                    # noqa: BLE001
                ...

    def alive(self) -> bool:
        return bool(self.proc is not None and self.proc.poll() is None
                    and not self._closed)

    def pending_count(self) -> int:
        with self._lock:
            return len(self._pending)

    def status(self) -> tuple[str, str]:
        """``(ok/starting/down, reason)`` ✓"""
        if self.alive():
            return 'ok', ''
        if self._starting:
            return 'starting', 'worker 正在启动 / 握手'
        if self._closed:
            return 'down', self._last_error or 'worker 已关闭'
        return 'down', self._last_error or 'worker 未运行（可能已退出）'

    def health(self) -> dict:
        state, reason = self.status()
        return {
            'name': self.name,
            'pid': self.pid,
            'alive': self.alive(),
            'pending': self.pending_count(),
            'closed': self._closed,
            'restarts': self._restarts,
            'status': state,
            'reason': reason,
            'stderrTail': self.stderr_tail(8) if state != 'ok' else '',
        }

    @property
    def pid(self) -> int:
        return int(getattr(self, '_pid', 0) or 0)

    @pid.setter
    def pid(self, value: int) -> None:
        self._pid = int(value or 0)

    def stderr_tail(self, limit: int = 20) -> str:
        return '\n'.join(self._stderr_lines[-int(limit or 20):])

    # ------------------------------------------------------------ 读写协议
    def _write(self, message: dict) -> None:
        proc = self.proc
        if proc is None or proc.stdin is None:
            raise WorkerError('worker 未启动')
        text = _dumps(message) + '\n'
        with self._write_lock:
            try:
                proc.stdin.write(text)
                proc.stdin.flush()
            except Exception as error:                           # noqa: BLE001
                raise WorkerError(f'写入 worker 失败：{error!r}') from error

    def _new_id(self) -> str:
        with self._lock:
            self._counter += 1
            return f'{self.name}-{os.getpid()}-{self._counter}'

    def _send(self, op: str, args: dict, *, on_event=None, on_done=None,
              async_: bool = False):
        self.ensure()
        req = _Pending(self._new_id(), str(op), on_event=on_event,
                       on_done=on_done)
        with self._lock:
            self._pending[req.id] = req
        try:
            self._write({'id': req.id, 'op': str(op),
                         'args': dict(args or {})})
        except Exception:
            with self._lock:
                self._pending.pop(req.id, None)
            raise
        return req

    def call_async(self, op: str, args: Optional[dict] = None, *,  # noqa: UP045
                   on_event=None, on_done=None) -> _Pending:
        """异步发请求（立即返回；事件 / 完成在 reader 线程回调 ✓）"""
        return self._send(op, args or {}, on_event=on_event, on_done=on_done,
                          async_=True)

    def call(self, op: str, args: Optional[dict] = None, *,  # noqa: UP045
             timeout: float = 60.0, on_event=None) -> Any:
        """同步请求（等待 result / error）✓"""
        req = self._send(op, args or {}, on_event=on_event)
        if not req.done.wait(max(0.001, float(timeout))):
            with self._lock:
                self._pending.pop(req.id, None)
            raise TimeoutError(f'worker {self.name} 请求超时：{op}')
        if req.error is not None:
            raise req.error
        return req.result

    def call_readonly(self, op: str, args: Optional[dict] = None, *,  # noqa: UP045
                      timeout: float = 60.0, on_event=None) -> Any:
        """纯只读计算请求：失败（worker 崩溃 / 超时）拉起后重试一次 ✓

        策略类 op 有会话副作用，不在 ``READONLY_OPS`` 中 → 直接 ``call``，
        绝不自作主张重放。
        """
        if str(op or '') not in READONLY_OPS:
            return self.call(op, args, timeout=timeout, on_event=on_event)
        try:
            return self.call(op, args, timeout=timeout, on_event=on_event)
        except (WorkerError, TimeoutError):
            self.ensure()
            return self.call(op, args, timeout=timeout, on_event=on_event)

    def _read_stdout(self) -> None:
        stream = getattr(self.proc, 'stdout', None)
        if stream is None:
            return
        try:
            for line in stream:
                line = line.strip()
                if not line:
                    continue
                try:
                    message = _protocol._loads(line)  # noqa: SLF001
                except (TypeError, ValueError, UnicodeDecodeError):
                    # 不是协议（例如某个库直接写 fd 1）→ 当日志收起来，不崩
                    self._stderr_lines.append(line[:2000])
                    continue
                if isinstance(message, dict):
                    self._dispatch(message)
        except Exception as error:                               # noqa: BLE001
            if not self._closed:
                self._fail_pending(WorkerError(
                    f'worker stdout 读取失败：{error!r}'))
        finally:
            if not self._closed:
                code = None
                try:
                    code = self.proc.poll() if self.proc else None
                except Exception:                                # noqa: BLE001
                    ...
                tail = self.stderr_tail()
                message = f'worker {self.name} 已退出（exitcode={code}）'
                if tail:
                    message += '\n' + tail
                self._fail_pending(WorkerError(message))

    def _read_stderr(self) -> None:
        stream = getattr(self.proc, 'stderr', None)
        if stream is None:
            return
        try:
            for line in stream:
                if line:
                    self._stderr_lines.append(line.rstrip())
                    if len(self._stderr_lines) > 200:
                        del self._stderr_lines[:100]
        except Exception:                                        # noqa: BLE001
            ...

    def _dispatch(self, message: dict) -> None:
        req_id = str(message.get('id') or '')
        with self._lock:
            req = self._pending.get(req_id)
        if req is None:
            return
        kind = str(message.get('type') or '')
        if kind == 'event':
            callback = req.on_event
            if callback is not None:
                try:
                    callback(message.get('event'))
                except Exception:                                # noqa: BLE001
                    traceback.print_exc()
            return
        if kind == 'result':
            req.result = message.get('result')
        elif kind == 'error':
            req.error = WorkerError(str(message.get('error') or 'worker 失败'))
        else:
            req.error = WorkerError(f'未知 worker 消息：{kind!r}')
        with self._lock:
            self._pending.pop(req_id, None)
        req.done.set()
        if req.on_done is not None:
            try:
                req.on_done(req.result, req.error)
            except Exception:                                    # noqa: BLE001
                traceback.print_exc()

    def _fail_pending(self, error: BaseException) -> None:
        if error is not None:
            self._last_error = str(error)[:300]
        with self._lock:
            pending = list(self._pending.values())
            self._pending.clear()
        for req in pending:
            req.error = error
            req.done.set()
            if req.on_done is not None:
                try:
                    req.on_done(None, error)
                except Exception:                                # noqa: BLE001
                    traceback.print_exc()


_SHARED_LOCK = threading.Lock()
_SHARED_WORKERS: dict[str, WorkerClient] = {}
_SHARED_RESTARTS: dict[str, int] = {}
_SHARED_KWARGS: dict[str, dict] = {}

#: 后台健康巡检统计（`perf_report()['worker_patrol']` 可看 ✓）
_PATROL_LOCK = threading.Lock()
_PATROL_STATS: dict[str, Any] = {
    'checks': 0, 'dead': 0, 'restarted': 0, 'errors': 0,
    'last_check_at': 0.0, 'last_restart_at': 0.0, 'last_error': '',
}
_PATROL_THREAD: Optional[threading.Thread] = None  # noqa: UP045
_PATROL_STOP = threading.Event()


def existing_shared_worker(name: str = 'compute') -> Optional[WorkerClient]:
    """取已经启动且存活的共享 worker；**不会**新起子进程 ✓

    ⚠ 用非阻塞拿锁：`shared_worker()` 会在 `_SHARED_LOCK` 内启动子进程并
    ping（~0.8s）；预热线程正在进行时这里必须立即返回 None，否则首拍仍会
    被阻塞等锁（实测 832ms ✗）。"""
    key = str(name or 'compute')
    if not _SHARED_LOCK.acquire(blocking=False):
        return None
    try:
        client = _SHARED_WORKERS.get(key)
    finally:
        _SHARED_LOCK.release()
    if client is not None and client.alive():
        return client
    return None


def shared_worker(name: str = 'compute', **kwargs) -> WorkerClient:
    """进程级共享 worker（同一模块不重复起多个重型解释器 ✓）

    第 8 项：worker 挂了（崩溃 / 超时被杀）→ 下一次调用自动重启并计数；
    运行中的请求会收到 `WorkerError`（不自动重试有副作用的策略回测）。
    """
    key = str(name or 'compute')
    with _SHARED_LOCK:
        client = _SHARED_WORKERS.get(key)
        if client is not None and client.alive():
            return client
        if client is not None:
            _SHARED_RESTARTS[key] = int(_SHARED_RESTARTS.get(key, 0)) + 1
            try:
                client.close()
            except Exception:                                    # noqa: BLE001
                ...
        _SHARED_KWARGS[key] = dict(kwargs)
        client = WorkerClient(key, **kwargs).start()
        _SHARED_WORKERS[key] = client
        return client


def worker_health() -> dict:
    """所有共享 worker 的健康状态（`Desk.perf_report` / 诊断用 ✓）"""
    with _SHARED_LOCK:
        clients = dict(_SHARED_WORKERS)
        restarts = dict(_SHARED_RESTARTS)
    out = {}
    for key, client in clients.items():
        row = client.health()
        row['restarts'] = (int(restarts.get(key, 0) or 0)
                           + int(row.get('restarts', 0) or 0))
        row.setdefault('status', 'ok' if row.get('alive') else 'down')
        row.setdefault('reason', '' if row.get('alive')
                       else 'worker 未运行')
        out[key] = row
    for key, count in restarts.items():
        if key not in out:
            out[key] = {'name': key, 'pid': 0, 'alive': False,
                        'pending': 0, 'closed': True, 'restarts': count,
                        'status': 'down', 'reason': 'worker 进程不存在'}
    return out


def classify_worker_status(row: dict[str, Any] | None,
                           *, warm_started: bool = False) -> dict[str, Any]:
    """把 worker_health 的原始行整理成界面可用的 ``status / reason`` ✓"""
    if not row:
        return {
            'name': 'compute', 'status': 'starting' if warm_started
            else 'starting',
            'reason': '后台预热中' if warm_started
            else '尚未启动（首次计算时自动拉起）',
            'alive': False, 'restarts': 0, 'pending': 0,
        }
    alive = bool(row.get('alive'))
    state = str(row.get('status') or ('ok' if alive else 'down'))
    reason = str(row.get('reason') or '')
    if not alive and state == 'ok':
        state = 'down'
    if not alive and not reason:
        restarts = int(row.get('restarts') or 0)
        reason = (f'worker 已重启 {restarts} 次后仍不可用' if restarts
                  else 'worker 未运行')
    return {**row, 'status': state, 'reason': reason}


def worker_pool_status(*, warm_started: bool = False) -> dict[str, Any]:
    """指标进程池整体状态：``{overall, workers, patrol}`` ✓"""
    health = worker_health()
    rows = {}
    if 'compute' not in health:
        rows['compute'] = classify_worker_status(None,
                                                warm_started=warm_started)
    for key in sorted(health):
        rows[key] = classify_worker_status(health[key],
                                           warm_started=warm_started)
    states = [str(row.get('status') or '') for row in rows.values()]
    if any(state == 'down' for state in states):
        overall = 'down'
    elif any(state in ('starting', 'restarting') for state in states):
        overall = 'starting'
    else:
        overall = 'ok'
    return {'overall': overall, 'workers': rows,
            'patrol': worker_patrol_state()}


def restart_shared_worker(name: str = 'compute', **kwargs) -> WorkerClient:
    """显式重启一个共享 worker（用户点「重启进程池」/ 诊断用 ✓）"""
    key = str(name or 'compute')
    with _SHARED_LOCK:
        client = _SHARED_WORKERS.pop(key, None)
        stored = dict(_SHARED_KWARGS.get(key) or {})
        if client is not None:
            _SHARED_RESTARTS[key] = int(_SHARED_RESTARTS.get(key, 0)) + 1
    if client is not None:
        try:
            client.close()
        except Exception:                                    # noqa: BLE001
            ...
    stored.update(kwargs or {})
    _SHARED_KWARGS[key] = dict(stored)
    return shared_worker(key, **stored)


def patrol_shared_workers(*, restart: bool = True) -> dict:
    """巡检共享 worker：发现已死进程就地重启并计数（后台线程调用 ✓）

    只处理「已经创建过」的共享 worker，不会凭空提前拉起重型子进程；
    ``shared_worker()`` 会看到这个死 client 并递增 ``_SHARED_RESTARTS``（不重复计数）。
    """
    now = time.time()
    with _SHARED_LOCK:
        keys = list(_SHARED_WORKERS.keys())
    dead: list[str] = []
    for key in keys:
        with _SHARED_LOCK:
            client = _SHARED_WORKERS.get(key)
        if client is None or getattr(client, '_closed', False):
            continue
        if not client.alive():
            dead.append(key)
    restarted = 0
    errors = 0
    last_error = ''
    if restart:
        for key in dead:
            try:
                with _SHARED_LOCK:
                    kwargs = dict(_SHARED_KWARGS.get(key) or {})
                shared_worker(key, **kwargs)
                restarted += 1
            except Exception as error:                           # noqa: BLE001
                errors += 1
                last_error = repr(error)
    with _PATROL_LOCK:
        _PATROL_STATS['checks'] = int(_PATROL_STATS.get('checks', 0)) + 1
        _PATROL_STATS['dead'] = int(_PATROL_STATS.get('dead', 0)) + len(dead)
        _PATROL_STATS['restarted'] = (int(_PATROL_STATS.get('restarted', 0))
                                      + restarted)
        _PATROL_STATS['errors'] = int(_PATROL_STATS.get('errors', 0)) + errors
        _PATROL_STATS['last_check_at'] = now
        if restarted:
            _PATROL_STATS['last_restart_at'] = now
        if last_error:
            _PATROL_STATS['last_error'] = last_error[:300]
        return dict(_PATROL_STATS)


def worker_patrol_state() -> dict:
    with _PATROL_LOCK:
        row = dict(_PATROL_STATS)
    thread = _PATROL_THREAD
    row['running'] = bool(thread is not None and thread.is_alive())
    return row


def start_worker_patrol(interval: float = 15.0) -> Optional[threading.Thread]:  # noqa: UP045
    """启动后台巡检线程（守护线程，不影响主线程 tick ✓）"""
    global _PATROL_THREAD  # noqa: PLW0603
    wait = max(1.0, float(interval or 15.0))
    with _PATROL_LOCK:
        thread = _PATROL_THREAD
        if thread is not None and thread.is_alive():
            return thread
        _PATROL_STOP.clear()

        def loop() -> None:
            while not _PATROL_STOP.wait(wait):
                try:
                    patrol_shared_workers(restart=True)
                except Exception:                                # noqa: BLE001
                    ...

        thread = threading.Thread(target=loop, name='desk-worker-patrol',
                                  daemon=True)
        _PATROL_THREAD = thread
        thread.start()
        return thread


def stop_worker_patrol(timeout: float = 1.0) -> None:
    global _PATROL_THREAD  # noqa: PLW0603
    _PATROL_STOP.set()
    thread = _PATROL_THREAD
    if (thread is not None and thread.is_alive()
            and thread is not threading.current_thread()):
        try:
            thread.join(timeout=float(timeout or 1.0))
        except Exception:                                        # noqa: BLE001
            ...
    _PATROL_THREAD = None


def close_shared_workers() -> None:
    with _SHARED_LOCK:
        items = list(_SHARED_WORKERS.values())
        _SHARED_WORKERS.clear()
        _SHARED_RESTARTS.clear()
        _SHARED_KWARGS.clear()
    for client in items:
        try:
            client.close()
        except Exception:                                        # noqa: BLE001
            ...


import atexit as _atexit  # noqa: E402

_atexit.register(close_shared_workers)


# ==========================================================================
# 补丁批量队列（50ms 合一次包）
# ==========================================================================
class PatchBatcher:
    """把后台补丁按 ``interval`` 合帧后再交给 ``emit`` ✓

    典型用法：worker 每秒可能推几十条进度 / 指标结果；单条直接过
    ``runJavaScript`` 会把主线程打满。这里：

    * 里程碑类型（``strategy_result`` / ``strategy_state`` / ``replay`` /
      ``strategy_error`` / ``toast``）**立即发**，保证响应不迟滞；
    * 高频同类型（``strategy_progress`` / ``strategy_log`` / ``indicator``）
      在 ``interval`` 窗口内合并成一批，一次 emit ✓
    """

    IMMEDIATE = {
        'strategy_result', 'strategy_chart', 'strategy_trades',
        'strategy_state', 'strategy_error', 'strategy_reload', 'replay',
        'toast',
    }

    def __init__(self, emit, interval: float = BATCH_INTERVAL):
        self.emit = emit
        self.interval = max(0.001, float(interval or BATCH_INTERVAL))
        self._lock = threading.Lock()
        self._pending: list[dict] = []
        self._timer: Optional[threading.Timer] = None  # noqa: UP045
        self._closed = False

    def push(self, patch: Any) -> None:
        if not isinstance(patch, dict):
            self.emit(patch)
            return
        kind = str(patch.get('type') or '')
        if kind in self.IMMEDIATE:
            self.flush()
            self.emit(patch)
            return
        with self._lock:
            if self._closed:
                return
            # 只保留最新的进度条（旧进度没有意义）
            if kind == 'strategy_progress':
                self._pending = [item for item in self._pending
                                 if not (isinstance(item, dict)
                                         and item.get('type') == kind
                                         and item.get('id') == patch.get('id'))]
            self._pending.append(patch)
            if self._timer is None:
                self._timer = threading.Timer(self.interval, self.flush)
                self._timer.daemon = True
                self._timer.start()

    def flush(self) -> None:
        with self._lock:
            timer, self._timer = self._timer, None
            if timer is not None:
                try:
                    timer.cancel()
                except Exception:                                # noqa: BLE001
                    ...
            pending, self._pending = self._pending, []
        for patch in pending:
            try:
                self.emit(patch)
            except Exception:                                    # noqa: BLE001
                traceback.print_exc()

    def close(self) -> None:
        with self._lock:
            self._closed = True
        self.flush()


_PERSONAL_LOCK = None


# ==========================================================================
# 子进程侧（python -u -m minibt.desk.worker --serve）
# ==========================================================================
#: 计算请求优先级（数字越小越先执行；交互计算优先于批量 / 策略）
OP_PRIORITY = {
    'indicator_compute': 1, 'indicator_compute_batch': 1,
    'indicator_custom': 1,
    'personal_compute': 1,
    'strategy_select': 1, 'strategy_indicator_params': 1,
    'strategy_chart_html': 1,
    'catalog_compute': 2, 'replay_batch': 2, 'strategy_run': 2,
}


class _Server:
    def __init__(self, out_stream):
        self.out = out_stream
        self._lock = threading.Lock()
        self._sessions: dict[str, Any] = {}
        self._run_lock = threading.Lock()
        self._jobs: 'queue.PriorityQueue[tuple[int, int, str, str, dict]]' = \
            queue.PriorityQueue()
        self._job_seq = 0
        self._job_lock = threading.Lock()
        self._pool: list[threading.Thread] = []
        self._start_pool()

    def _start_pool(self) -> None:
        """固定线程池：避免每个请求都新起线程 + GIL 争抢失控 ✓"""
        try:
            count = max(1, min(4, int(
                os.environ.get('MINIBT_DESK_WORKER_THREADS') or 2)))
        except (TypeError, ValueError):
            count = 2
        for index in range(count):
            thread = threading.Thread(
                target=self._pool_loop, name=f'desk-worker-pool-{index}',
                daemon=True)
            thread.start()
            self._pool.append(thread)

    def _pool_loop(self) -> None:
        while True:
            _prio, _seq, req_id, op, args = self._jobs.get()
            try:
                self._run_request(req_id, op, args)
            except SystemExit:
                return
            except Exception:                                    # noqa: BLE001
                ...
            finally:
                self._jobs.task_done()

    def emit(self, message: dict) -> None:
        text = _dumps(message) + '\n'
        with self._lock:
            try:
                self.out.write(text)
                self.out.flush()
            except Exception:                                    # noqa: BLE001
                ...

    def event(self, req_id: str, event: Any) -> None:
        self.emit({'id': str(req_id), 'type': 'event', 'event': event})

    def result(self, req_id: str, result: Any) -> None:
        self.emit({'id': str(req_id), 'type': 'result',
                   'result': result if result is not None else {}})

    def error(self, req_id: str, error: BaseException) -> None:
        self.emit({'id': str(req_id), 'type': 'error',
                   'error': f'{type(error).__name__}: {error}',
                   'traceback': traceback.format_exc()})

    # ------------------------------------------------------------ 分发
    def handle_line(self, line: str) -> None:
        line = str(line or '').strip()
        if not line:
            return
        try:
            request = _protocol._loads(line)  # noqa: SLF001
        except (TypeError, ValueError, UnicodeDecodeError):
            return
        if not isinstance(request, dict):
            return
        req_id = str(request.get('id') or '')
        op = str(request.get('op') or '')
        args = request.get('args')
        args = args if isinstance(args, dict) else {}
        # 取消 / 关闭 / ping 直接在主线程处理：即使 run 线程正忙也能响应 ✓
        if op == 'shutdown':
            self.result(req_id, {'ok': True})
            raise SystemExit(0)
        if op == 'strategy_cancel':
            self._cancel(args)
            self.result(req_id, {'ok': True})
            return
        if op == 'ping':
            self.result(req_id, {'ok': True, 'pid': os.getpid(),
                                 'protocol': PROTOCOL_VERSION,
                                 'python': sys.version.split()[0],
                                 'in_worker': True})
            return
        if op == 'prewarm':
            # ★ 主线程同步 import：scipy.linalg / quantstats 在 Windows
            #   子线程首次导入可能卡死（见 serve 注释）✓
            names = args.get('modules')
            if not isinstance(names, (list, tuple)):
                names = list(DEFAULT_PREWARM_MODULES)
            loaded = prewarm_modules(names)
            self.result(req_id, {'ok': True, 'loaded': loaded})
            return
        priority = int(OP_PRIORITY.get(op, 2))
        with self._job_lock:
            self._job_seq += 1
            seq = self._job_seq
        self._jobs.put((priority, seq, req_id, op, args))

    def _run_request(self, req_id: str, op: str, args: dict) -> None:
        try:
            if op == 'strategy_run':
                result = self._op_strategy_run(req_id, args)
            elif op == 'strategy_select':
                result = self._op_strategy_select(req_id, args)
            elif op == 'strategy_indicator_params':
                result = self._op_strategy_indicator_params(req_id, args)
            elif op == 'strategy_chart_html':
                result = self._op_strategy_chart_html(args)
            elif op == 'strategy_drop':
                self._sessions.pop(str(args.get('session_id') or ''), None)
                result = {'ok': True}
            elif op in ('indicator_compute', 'indicator_custom'):
                result = self._op_indicator_compute(args)
            elif op == 'indicator_compute_batch':
                result = self._op_indicator_compute_batch(args)
            elif op == 'catalog_compute':
                result = self._op_catalog_compute(args)
            elif op == 'personal_compute':
                result = self._op_personal_compute(args)
            elif op == 'indicator_preflight':
                result = self._op_indicator_preflight(args)
            elif op == 'replay_batch':
                result = self._op_replay_batch(args)
            else:
                raise ValueError(f'未知 worker 操作：{op}')
            self.result(req_id, result)
        except SystemExit:
            raise
        except BaseException as error:                           # noqa: BLE001
            self.error(req_id, error)

    def _cancel(self, args: dict) -> None:
        sid = str(args.get('session_id') or '')
        targets = [self._sessions.get(sid)] if sid else list(
            self._sessions.values())
        for lab in targets:
            if lab is None:
                continue
            try:
                lab._stop = True                              # noqa: SLF001
            except Exception:                                    # noqa: BLE001
                ...
            try:
                lab._cancel_slow_hint()                       # noqa: SLF001
            except Exception:                                    # noqa: BLE001
                ...

    # ------------------------------------------------------------ 策略
    def _op_strategy_run(self, req_id: str, args: dict) -> dict:
        from .strategy_lab import StrategyLab

        session_id = str(args.get('session_id') or args.get('id') or '')
        payload = dict(args.get('payload') or {})
        if not session_id:
            session_id = f'worker_{uuid.uuid4().hex[:8]}'
        server = self

        class _ProxyDesk:
            def push(self, patch):
                server.event(req_id, patch)

            def push_log(self, text, level='info'):
                server.event(req_id, {'type': 'log', 'text': str(text),
                                      'level': str(level)})

            def queue_ui(self, *args, **kwargs):
                return self

            def notify_lab_done(self, lab):
                # 完成提醒由父进程在主线程统一弹（Qt 只能在主线程）
                ...

        lab = StrategyLab(_ProxyDesk(), session_id)
        # 只保留最近 8 个会话：避免长跑测试 / 多标签页把旧回测实例全留着
        while len(self._sessions) >= 8 and session_id not in self._sessions:
            self._sessions.pop(next(iter(self._sessions)), None)
        self._sessions[session_id] = lab
        try:
            with self._run_lock:
                prepared = lab._prepare_start(payload)        # noqa: SLF001
                if prepared:
                    lab._run()                                 # noqa: SLF001
        except Exception as error:                               # noqa: BLE001
            try:
                lab._error(f'{type(error).__name__}: {error}')  # noqa: SLF001
            except Exception:                                    # noqa: BLE001
                ...
        return self._strategy_state(lab)

    @staticmethod
    def _strategy_state(lab) -> dict:
        return {
            'ok': str(getattr(lab, 'status', '')) not in ('error',),
            'status': str(getattr(lab, 'status', '') or ''),
            'error': str(getattr(lab, 'error', '') or ''),
            'strategies': list(getattr(lab, 'strategies', []) or []),
            'optimization_rows': list(
                getattr(lab, 'optimization_rows', []) or []),
            'targets': list(getattr(lab, 'targets', []) or []),
            'weights': list(getattr(lab, 'weights', []) or []),
            'opt_options': dict(getattr(lab, 'opt_options', {}) or {}),
            'selected_strategy': str(
                getattr(lab, 'selected_strategy', '') or ''),
            'selected_contract': str(
                getattr(lab, 'selected_contract', '') or ''),
            '_opt_key': str(getattr(lab, '_opt_key', '') or ''),
            'file': str(getattr(lab, 'file', '') or ''),
            'mode': str(getattr(lab, 'mode', '') or ''),
            'progress_current': int(
                getattr(lab, 'progress_current', 0) or 0),
            'progress_total': int(getattr(lab, 'progress_total', 0) or 0),
        }

    def _lab(self, args: dict):
        sid = str(args.get('session_id') or args.get('id') or '')
        lab = self._sessions.get(sid)
        if lab is None:
            raise ValueError(f'策略会话不存在：{sid}')
        return lab

    def _op_strategy_select(self, req_id: str, args: dict) -> dict:
        lab = self._lab(args)
        lab.select(dict(args.get('payload') or {}))
        return {'ok': True}

    def _op_strategy_indicator_params(self, req_id: str, args: dict) -> dict:
        lab = self._lab(args)
        lab.indicator_params(dict(args.get('payload') or {}))
        return {'ok': True}

    def _op_strategy_chart_html(self, args: dict) -> dict:
        lab = self._lab(args)
        html = lab.chart_html(str(args.get('key') or ''),
                              str(args.get('theme') or 'dark'))
        return {'ok': True, 'html': html}

    # ------------------------------------------------------------ 指标
    @staticmethod
    def _op_indicator_compute(args: dict) -> dict:
        """内置常用指标（app.indicators.compute）✓"""
        from . import indicators as _ind

        frame = resolve_frame(args)
        if frame is _FRAME_CACHE_MISS:
            return {'ok': False, 'cache_miss': True}
        symbol = str(args.get('symbol') or '')
        selected = list(args.get('selected') or [])
        limit = int(args.get('limit') or 600)
        tail_rows = int(args.get('tail_rows') or 0)
        failed: dict[str, str] = {}
        if tail_rows > 0:
            payload = _ind.compute(symbol, frame, selected, limit=limit,
                                   errors=failed, tail_rows=tail_rows)
        else:
            payload = _ind.compute(symbol, frame, selected, limit=limit,
                                   errors=failed)
        return {'ok': True, 'payload': payload, 'errors': failed}

    @staticmethod
    def _op_indicator_compute_batch(args: dict) -> dict:
        """多合约/多格内置指标一次批量算完（减少 IPC/线程往返 ✓）"""
        from . import indicators as _ind

        tasks = args.get('tasks')
        results: list[dict] = []
        for task in tasks or []:
            if not isinstance(task, dict):
                results.append({'ok': False, 'error': 'bad task'})
                continue
            frame = resolve_frame(task)
            if frame is _FRAME_CACHE_MISS:
                results.append({'ok': False, 'cache_miss': True})
                continue
            symbol = str(task.get('symbol') or '')
            selected = list(task.get('selected') or [])
            limit = int(task.get('limit') or 600)
            tail_rows = int(task.get('tail_rows') or 0)
            failed: dict[str, str] = {}
            try:
                if tail_rows > 0:
                    payload = _ind.compute(
                        symbol, frame, selected, limit=limit,
                        errors=failed, tail_rows=tail_rows)
                else:
                    payload = _ind.compute(
                        symbol, frame, selected, limit=limit,
                        errors=failed)
                results.append({'ok': True, 'payload': payload,
                                'errors': failed})
            except Exception as error:                           # noqa: BLE001
                results.append({
                    'ok': False,
                    'error': f'{type(error).__name__}: {error}',
                })
        return {'ok': True, 'results': results}

    @staticmethod
    def _op_catalog_compute(args: dict) -> dict:
        """完整指标库（indicator_catalog.compute）批量计算 ✓"""
        from . import indicator_catalog as _cat

        cache_file = str(args.get('cache_file') or '').strip()
        if cache_file:
            _cat.CACHE_FILE = cache_file
        frame = resolve_frame(args)
        if frame is _FRAME_CACHE_MISS:
            return {'ok': False, 'cache_miss': True}
        limit = int(args.get('limit') or 600)
        failed: dict[str, str] = {}
        entries = args.get('entries')
        if entries is not None:
            items: list = []
            for entry in entries or []:
                if not isinstance(entry, dict):
                    continue
                base = str(entry.get('key') or '')
                uid = str(entry.get('uid') or '')
                params = dict(entry.get('params') or {})
                if not base:
                    continue
                part = _cat.compute(frame, [base], {base: params},
                                    limit=limit, errors=failed)
                for item in part or []:
                    if uid:
                        item = dict(item)
                        item['key'] = f"{item.get('key')}#{uid}"
                        item['uid'] = uid
                    items.append(item)
            return {'ok': True, 'items': items, 'errors': failed}
        keys = [str(key) for key in (args.get('keys') or [])]
        params_map = dict(args.get('params') or {})
        items = _cat.compute(frame, keys, params_map, limit=limit,
                             errors=failed)
        return {'ok': True, 'items': list(items or []), 'errors': failed}

    @staticmethod
    def _op_personal_compute(args: dict) -> dict:
        """个人指标（用户脚本）在 worker 里算 ✓

        父进程把 PERSONAL_ROOT / CONFIG_FILE 一起传过来（测试 / 多目录也能
        定位到用户脚本）；同一个 worker 里 module cache 常驻，重复 tick 不再
        exec 用户脚本 ✓。
        """
        global _PERSONAL_LOCK
        if _PERSONAL_LOCK is None:
            _PERSONAL_LOCK = threading.Lock()
        from . import personal as _pi

        root = str(args.get('personal_root') or '').strip()
        config = str(args.get('config_file') or '').strip()
        frame = resolve_frame(args)
        if frame is _FRAME_CACHE_MISS:
            return {'ok': False, 'cache_miss': True, 'items': [], 'errors': {}}
        limit = int(args.get('limit') or 600)
        entries = list(args.get('entries') or [])
        failed: dict[str, str] = {}
        items: list = []
        with _PERSONAL_LOCK:
            old_root = getattr(_pi, 'PERSONAL_ROOT', '')
            old_config = getattr(_pi, 'CONFIG_FILE', '')
            try:
                if root:
                    _pi.PERSONAL_ROOT = root
                if config:
                    _pi.CONFIG_FILE = config
                symbol_arg = str(args.get('symbol') or '')
                cycle_arg = int(args.get('cycle') or 0)
                for entry in entries:
                    if not isinstance(entry, dict):
                        continue
                    base = str(entry.get('key') or '')
                    uid = str(entry.get('uid') or '')
                    params = dict(entry.get('params') or {})
                    if not base:
                        continue
                    part = _pi.compute(
                        frame, base, params, limit=limit, errors=failed,
                        symbol=symbol_arg, cycle=cycle_arg)
                    for item in part or []:
                        if uid:
                            item = dict(item)
                            item['key'] = f"{item.get('key')}#{uid}"
                            item['uid'] = uid
                        items.append(item)
            finally:
                if root:
                    _pi.PERSONAL_ROOT = old_root
                if config:
                    _pi.CONFIG_FILE = old_config
        return {'ok': True, 'items': items, 'errors': failed}

    @staticmethod
    def _op_indicator_preflight(args: dict) -> dict:
        """A5：指标 / 策略脚本 AST 预检 + 合成数据冒烟（超时由父进程杀 worker）"""
        from . import indicator_preflight as _pf
        return _pf.preflight_source(
            str(args.get('source') or ''),
            str(args.get('filename') or '<editor>'),
            str(args.get('kind') or 'auto'),
            smoke=bool(args.get('smoke', True)),
            require_entry=bool(args.get('require_entry', True)),
            timeout=0.0,
            run_in_thread=False,
        )

    @staticmethod
    def _op_replay_batch(args: dict) -> dict:
        """回放指标批量：内置 + 完整库（个人指标仍在父进程按需算）✓"""
        from . import indicator_catalog as _cat
        from . import indicators as _ind

        cache_file = str(args.get('cache_file') or '').strip()
        if cache_file:
            _cat.CACHE_FILE = cache_file
        frame = resolve_frame(args)
        if frame is _FRAME_CACHE_MISS:
            return {'ok': False, 'cache_miss': True, 'items': [], 'errors': {}}
        symbol = str(args.get('symbol') or '')
        limit = int(args.get('limit') or 600)
        failed: dict[str, str] = {}
        builtin = list(args.get('builtin') or [])
        custom = list(args.get('custom') or [])
        items: list = []
        if builtin:
            payload = _ind.compute(symbol, frame, builtin, limit=limit,
                                   errors=failed)
            items.extend(payload.get('items') or [])
        if custom:
            keys = [str(item.get('key') or '') for item in custom]
            params = {str(item.get('key') or ''):
                      (item.get('params') or {}) for item in custom}
            items.extend(_cat.compute(frame, keys, params, limit=limit,
                                      errors=failed) or [])
        return {'ok': True, 'items': items, 'errors': failed}


def serve() -> int:
    """worker 子进程入口（stdin/stdout JSON 行协议）✓"""
    # 排查卡死：MINIBT_DESK_WORKER_TRACE=5 → 每 5 秒把线程栈打到 stderr
    trace = str(os.environ.get('MINIBT_DESK_WORKER_TRACE') or '').strip()
    if trace:
        try:
            import faulthandler
            faulthandler.dump_traceback_later(max(0.5, float(trace)),
                                              repeat=True)
        except Exception:                                        # noqa: BLE001
            ...
    # ★ 预热重依赖：以前每次 worker 启动都在这里 import quantstats /
    #   scipy（实测 4s+），连 compute worker 也白等 → 启动/首帧很慢 ✗。
    #   现在 quantstats/scipy 改为父进程显式 `prewarm`（主线程执行，避开
    #   Windows 子线程导入 scipy.linalg 卡死的问题）；
    #   兼容旧行为可设 MINIBT_DESK_WORKER_PREIMPORT=1 ✓
    # ★ pandas/numpy 必须在主线程先导入：Windows 下在 worker 线程池里首次
    #   import pandas 会卡住（实测 20s+ 超时 ✗）；只预热轻量的 pandas，
    #   quantstats/scipy 仍由父进程按需 `prewarm` ✓
    # ★ scipy.linalg 必须在主线程先导入：numba 的 BLAS 加载在 worker 线程
    #   首次触发在 Windows 下会卡 20~60s（用户 2026-12-28 实测 pta_ha 很久不出图）
    prewarm_modules(('pandas', 'scipy.linalg'))
    if str(os.environ.get('MINIBT_DESK_WORKER_PREIMPORT') or '').lower() in (
            '1', 'true', 'yes', 'on'):
        prewarm_modules(STRATEGY_PREWARM_MODULES)
    # stdout 只留给协议；用户脚本 print 改去 stderr（父进程会收尾）
    proto_out = sys.stdout
    try:
        sys.stdout = sys.stderr
    except Exception:                                            # noqa: BLE001
        ...
    server = _Server(proto_out)
    try:
        while True:
            line = sys.stdin.readline()
            if not line:
                break
            try:
                server.handle_line(line)
            except SystemExit:
                break
            except Exception:                                    # noqa: BLE001
                ...
    except KeyboardInterrupt:                                    # pragma: no cover
        ...
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if '--serve' in argv or not argv:
        return serve()
    # 手动调试：python -m minibt.desk.worker --ping
    if '--ping' in argv:
        client = WorkerClient('manual').start()
        try:
            print(client.call('ping', {}))
        finally:
            client.close()
        return 0
    print('usage: python -m minibt.desk.worker --serve')
    return 0


if __name__ == '__main__':                                       # pragma: no cover
    raise SystemExit(main())
