"""XTP / CTP 交易网关（独立子进程，原型）。

一个 desk 主进程只能加载一套 CTP 动态库；为了**一个窗口同时连
SimNow（标准 CTP 行情）+ XTP（股票交易）**，把 XTP 交易客户端放进
子进程：

* 主进程（标准 CTP）→ `CtpMdClient` / `CtpFeed` 正常连 SimNow
* 子进程（XTP 运行库）→ `CtpTraderClient` 连 XTP
* 两者通过 stdin/stdout 的 JSON 行通信，主进程 UI 不需要卸载任何 DLL

这是**原型**：覆盖登录 / 查询 / 下单 / 撤单 / 回报；断线重连等由子进程
自己的客户端负责。以后可把 CTP 行情也搬进网关，实现完全动态切换。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

#: 仓库根目录（``minibt/desk/ctp/gateway.py`` → parents[3]）
ROOT = Path(__file__).resolve().parents[3]


def _jsonable(value):
    if isinstance(value, SimpleNamespace):
        return {key: _jsonable(item) for key, item in vars(value).items()
                if not key.startswith('_')}
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _namespace(value):
    if isinstance(value, list):
        return [_namespace(item) for item in value]
    if isinstance(value, dict):
        return SimpleNamespace(**{key: _namespace(item)
                                  for key, item in value.items()})
    return value


class GatewayTrader:
    """主进程里的 XTP 交易代理（接口和 `CtpTraderClient` 对齐）✓"""

    #: 让 `Trading` / 账户面板认出来
    label = 'XTP 账户（gateway）'
    simulated = True

    def __init__(self, *, runtime: str = 'xtp', **kwargs) -> None:
        self.runtime = str(runtime or 'xtp')
        self.kwargs = dict(kwargs)
        for key in ('front', 'broker_id', 'user_id', 'exchange_map'):
            setattr(self, key, kwargs.get(key, ''))
        if kwargs.get('label'):
            self.label = str(kwargs['label'])
        if 'simulated' in kwargs:
            self.simulated = bool(kwargs['simulated'])
        self.error = ''
        self._proc: subprocess.Popen | None = None
        self._reader: threading.Thread | None = None
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._seq = 0
        self._waiting: dict[int, dict[str, Any]] = {}
        self._connected = False
        self._closed = False
        #: 和 CtpTraderClient 同名回调
        self.on_order: Callable | None = kwargs.get('on_order')
        self.on_trade: Callable | None = kwargs.get('on_trade')
        self.on_log: Callable | None = kwargs.get('on_log')

    # ------------------------------------------------------------ 进程
    @property
    def connected(self) -> bool:
        return bool(self._connected and not self._closed)

    @property
    def reconnects(self) -> int:
        return 0

    def _spawn(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            return
        cmd = [sys.executable, '-m', 'minibt.desk.ctp.gateway',
               '--runtime', self.runtime]
        env = os.environ.copy()
        env['PYTHONUNBUFFERED'] = '1'
        env['MINIBT_DESK_CTP_RUNTIME'] = self.runtime
        self._proc = subprocess.Popen(
            cmd, cwd=str(ROOT), env=env, text=True, bufsize=1,
            encoding='utf-8', errors='replace',
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL)
        self._reader = threading.Thread(
            target=self._read_loop, name='desk-ctp-gateway', daemon=True)
        self._reader.start()

    def _send(self, payload: dict) -> None:
        proc = self._proc
        if proc is None or proc.stdin is None:
            raise RuntimeError('CTP 网关未启动')
        with self._write_lock:
            proc.stdin.write(json.dumps(payload, ensure_ascii=False) + '\n')
            proc.stdin.flush()

    def _read_loop(self) -> None:
        proc = self._proc
        if proc is None or proc.stdout is None:
            return
        for raw in proc.stdout:
            try:
                message = json.loads(raw)
            except Exception:                        # noqa: BLE001,S112
                continue
            if 'event' in message:
                self._event(message)
                continue
            ident = message.get('id')
            wait = self._waiting.get(int(ident or 0))
            if wait is not None:
                wait['message'] = message
                wait['event'].set()

    def _event(self, message: dict) -> None:
        event = str(message.get('event') or '')
        data = message.get('data')
        if event == 'log':
            self._call(self.on_log, str(data or ''))
        elif event == 'order':
            self._call(self.on_order, data or {})
        elif event == 'trade':
            self._call(self.on_trade, data or {})
        elif event == 'state':
            self._connected = bool((data or {}).get('connected'))
            if (data or {}).get('error'):
                self.error = str(data['error'])

    @staticmethod
    def _call(callback, *args) -> None:
        if not callable(callback):
            return
        try:
            callback(*args)
        except Exception:                                    # noqa: BLE001
            ...

    def request(self, op: str, *, timeout: float = 10.0,
                **payload) -> Any:
        if self._closed:
            raise RuntimeError('CTP 网关已关闭')
        self._spawn()
        with self._lock:
            self._seq += 1
            ident = self._seq
            wait = {'event': threading.Event(), 'message': None}
            self._waiting[ident] = wait
        self._send({'id': ident, 'op': op, **payload})
        if not wait['event'].wait(max(1.0, float(timeout))):
            self._waiting.pop(ident, None)
            raise RuntimeError(f'CTP 网关超时：{op}')
        self._waiting.pop(ident, None)
        message = wait['message'] or {}
        if not message.get('ok'):
            error = str(message.get('error') or '网关调用失败')
            self.error = error
            raise RuntimeError(error)
        return _namespace(message.get('result'))

    # ------------------------------------------------------------ 生命周期
    def start(self, timeout: float = 15.0) -> bool:
        kwargs = {key: value for key, value in self.kwargs.items()
                  if key not in ('on_order', 'on_trade', 'on_log')}
        result = self.request('start', timeout=timeout + 5.0, kwargs=kwargs)
        self._connected = bool(result)
        return bool(result)

    def close(self) -> None:
        self._closed = True
        self._connected = False
        proc = self._proc
        if proc is None:
            return
        try:
            self._send({'op': 'close'})
        except Exception:                                    # noqa: BLE001
            ...
        try:
            proc.wait(timeout=3)
        except Exception:                                    # noqa: BLE001
            try:
                proc.kill()
            except Exception:                                # noqa: BLE001
                ...

    # ------------------------------------------------------------ 查询
    def query_account(self, timeout: float = 8.0) -> dict:
        return self.request('query_account', timeout=timeout) or {}

    def query_positions(self, timeout: float = 8.0) -> list[dict]:
        return list(self.request('query_positions', timeout=timeout) or [])

    def query_orders(self, timeout: float = 8.0) -> list[dict]:
        return list(self.request('query_orders', timeout=timeout) or [])

    def query_instruments(self, timeout: float = 20.0) -> list[dict]:
        return list(self.request('query_instruments', timeout=timeout) or [])

    def get_account(self, **kwargs):
        del kwargs
        return self.request('get_account', timeout=8.0) or SimpleNamespace()

    def get_position_list(self, **kwargs):
        del kwargs
        return list(self.request('get_position_list', timeout=8.0) or [])

    def get_order(self, order_id: str = '', **kwargs):
        del kwargs
        return self.request('get_order', timeout=8.0, order_id=order_id)

    def get_order_list(self, **kwargs):
        del kwargs
        return list(self.request('get_order_list', timeout=8.0) or [])

    def get_trade(self, trade_id: str = '', **kwargs):
        del kwargs
        return self.request('get_trade', timeout=8.0, trade_id=trade_id)

    def get_trade_list(self, **kwargs):
        del kwargs
        return list(self.request('get_trade_list', timeout=8.0) or [])

    def refresh(self, *_args, **_kwargs) -> None:
        return

    # ------------------------------------------------------------ 交易
    def insert_order(self, symbol: str, direction: str, offset: str,
                     volume: int, limit_price=None, **kwargs):
        result = self.request(
            'insert_order', timeout=12.0, symbol=symbol,
            direction=direction, offset=offset, volume=volume,
            limit_price=limit_price, order_kwargs=kwargs)
        if result is None:
            raise RuntimeError('网关未返回委托')
        return result

    def cancel_order(self, order_id: str, **kwargs) -> str:
        return str(self.request('cancel_order', timeout=10.0,
                                order_id=order_id, kwargs=kwargs) or '')


# ---------------------------------------------------------------- 子进程
class _Child:
    def __init__(self) -> None:
        self.client: Any = None
        self._lock = threading.Lock()

    def send(self, message: dict) -> None:
        with self._lock:
            sys.stdout.write(json.dumps(message, ensure_ascii=False) + '\n')
            sys.stdout.flush()

    def event(self, name: str, data: Any) -> None:
        self.send({'event': name, 'data': _jsonable(data)})

    def make(self, kwargs: dict) -> Any:
        from .trader import CtpTraderClient
        client = CtpTraderClient(
            on_order=lambda data: self.event('order', data),
            on_trade=lambda data: self.event('trade', data),
            on_log=lambda text: self.event('log', text),
            **kwargs)
        return client

    def dispatch(self, message: dict) -> Any:
        op = str(message.get('op') or '')
        if op == 'start':
            self.client = self.make(dict(message.get('kwargs') or {}))
            try:
                ok = self.client.start(timeout=15.0)
                self.event('state', {'connected': bool(ok)})
                return bool(ok)
            except Exception as error:
                self.event('state', {'connected': False,
                                     'error': repr(error)})
                raise
        if op == 'close':
            if self.client is not None:
                try:
                    self.client.close()
                except Exception:                            # noqa: BLE001
                    ...
            return True
        if self.client is None:
            raise RuntimeError('CTP 网关尚未 start')
        if op == 'get_order':
            return self.client.get_order(str(message.get('order_id') or ''))
        if op == 'get_trade':
            return self.client.get_trade(str(message.get('trade_id') or ''))
        if op == 'insert_order':
            kwargs = dict(message.get('order_kwargs') or {})
            return self.client.insert_order(
                str(message.get('symbol') or ''),
                str(message.get('direction') or ''),
                str(message.get('offset') or ''),
                int(message.get('volume') or 1),
                message.get('limit_price'), **kwargs)
        if op == 'cancel_order':
            return self.client.cancel_order(
                str(message.get('order_id') or ''),
                **dict(message.get('kwargs') or {}))
        method = getattr(self.client, op, None)
        if not callable(method):
            raise TypeError(f'网关不支持：{op}')
        return method()


def _run_child(runtime: str) -> int:
    try:
        sys.stdin.reconfigure(encoding='utf-8')
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:                                        # noqa: BLE001
        ...
    if runtime == 'xtp':
        runtime_dir = os.environ.get('MINIBT_DESK_XTP_RUNTIME_DIR') or str(
            ROOT / '.xtp_runtime')
        if os.path.isdir(os.path.join(runtime_dir, 'openctp_ctp')):
            sys.path.insert(0, runtime_dir)
        os.environ['MINIBT_DESK_CTP_RUNTIME'] = 'xtp'
    child = _Child()
    for raw in sys.stdin:
        try:
            message = json.loads(raw)
        except Exception:                        # noqa: BLE001,S112
            continue
        ident = message.get('id')
        if ident is None:                    # close without id
            try:
                child.dispatch(message)
            except Exception:                            # noqa: BLE001
                ...
            continue
        try:
            result = child.dispatch(message)
            child.send({'id': ident, 'ok': True,
                        'result': _jsonable(result)})
        except Exception as error:                           # noqa: BLE001
            child.send({'id': ident, 'ok': False,
                        'error': str(error) or error.__class__.__name__})
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='minibt CTP/XTP 交易网关')
    parser.add_argument('--runtime', default='xtp', choices=('xtp', 'ctp'))
    args = parser.parse_args(argv)
    return _run_child(args.runtime)


if __name__ == '__main__':
    raise SystemExit(main())
