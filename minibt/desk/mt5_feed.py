# -*- coding: utf-8 -*-
"""MT5（MetaTrader 5）行情源：**券商给什么就能看什么** ✓

覆盖：FX / 贵金属 / 指数 / 商品 / 股票 CFD（取决于你的券商与账号）。
和 `FxFeed`（Swissquote 公开 BBO）的区别：

| | `FxFeed`（Swissquote） | `Mt5Feed`（本机 MT5） |
|---|---|---|
| 需要什么 | 什么都不用 | **本机装 MT5 终端 + 登录账号**（模拟盘即可） |
| 品种 | 固定 19 个 | 券商目录（几百~几千，含指数/商品/股票 CFD） |
| 历史 | 无（委托 Yahoo） | **有**（`copy_rates_range`，深度看券商 `maxbars`） |
| 时间 | UTC 直接给 | **券商服务器时间**（常见 UTC+2/+3，夏令时会变） |

实现要点（照 Talyx 的做法）：

* `MetaTrader5` 是**阻塞的 C 扩展** → 所有 IPC 走独立子进程
  （`minibt/desk/mt5_worker.py`，行分隔 JSON），desk 主线程只读缓存 ✓
* 品种名各家不同（`EURUSD` / `EURUSDm` / `EURUSD.`）→ 代码就用**券商原名**：
  `MT5.<券商符号>`，例如 `MT5.EURUSD`、`MT5.XAUUSD`、`MT5.US500` ✓
* 服务器时区：worker 用 `symbol_info_tick().time - now(UTC)` 推一个偏移回来，
  K 线时间按它平移（`time_shift_hours` 由实例动态决定）✓

⚠ **本机没有 MT5 终端 → `available()` 为 False**，`--check` / 首页都不会去连它；
装上终端 + 账号后 `initialize()` 成功就自动可用 ✓
"""
from __future__ import annotations

import argparse as _argparse
import glob as _glob
import json
import os
import re as _re
import queue
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
from typing import Any

from . import symbols as _symbols
from .feeds import BaseFeed, desk_print

#: desk 代码前缀（`MT5.<券商符号>` ✓）
MT5_PREFIX = 'MT5'

#: 报价轮询间隔（秒）—— MT5 的 `symbol_info_tick` 是本机 IPC，很快 ✓
POLL_TTL = 1.0
#: 单次 RPC 超时（秒）
RPC_TIMEOUT = 20.0
#: K 线缓存多久刷新（秒）
KLINE_TTL = 5.0


def is_mt5(symbol: str) -> bool:
    """是不是 MT5 代码（`MT5.*` ✓）"""
    return str(symbol or '').strip().upper().startswith(MT5_PREFIX + '.')


def bare_symbol(symbol: str) -> str:
    """`MT5.EURUSD` → `EURUSD`（券商原名）✓"""
    head, _, tail = str(symbol or '').strip().partition('.')
    return tail if head.upper() == MT5_PREFIX else str(symbol or '')


class Mt5Client:
    """与 `mt5_worker` 子进程的行分隔 JSON RPC（**非阻塞**：后台读线程 + 队列）✓"""

    def __init__(self, timeout: float = RPC_TIMEOUT,
                 python: str = '') -> None:
        self.timeout = float(timeout)
        self.python = python or sys.executable
        self._proc: subprocess.Popen | None = None
        self._replies: 'queue.Queue[dict]' = queue.Queue()
        self._lock = threading.RLock()
        self._seq = 0
        self.last_error = ''
        self._reader: threading.Thread | None = None

    # ---------------------------------------------------------- 生命周期
    def start(self) -> bool:
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                return True
            env = dict(os.environ)
            env.setdefault('PYTHONIOENCODING', 'utf-8')
            try:
                self._proc = subprocess.Popen(
                    [self.python, '-u', '-m', 'minibt.desk.mt5_worker'],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, text=True, encoding='utf-8',
                    errors='ignore', bufsize=1, env=env)
            except Exception as error:                           # noqa: BLE001
                self.last_error = repr(error)
                self._proc = None
                return False
            self._reader = threading.Thread(
                target=self._read_loop, args=(self._proc,),
                name='desk-mt5-reader', daemon=True)
            self._reader.start()
            return True

    def _read_loop(self, proc) -> None:
        try:
            for line in proc.stdout:                             # type: ignore
                line = (line or '').strip()
                if not line:
                    continue
                try:
                    self._replies.put(json.loads(line))
                except ValueError:
                    continue
        except Exception:                                        # noqa: BLE001
            ...
        finally:
            self._replies.put({'id': None, 'ok': False,
                               'error': 'mt5 worker 已退出'})

    def stop(self) -> None:
        with self._lock:
            proc = self._proc
            self._proc = None
        if proc is None:
            return
        try:
            proc.stdin.write(json.dumps({'id': 0, 'action': 'shutdown'}) + '\n')
            proc.stdin.flush()
        except Exception:                                        # noqa: BLE001
            ...
        try:
            proc.wait(timeout=2.0)
        except Exception:                                        # noqa: BLE001
            try:
                proc.kill()
            except Exception:                                    # noqa: BLE001
                ...

    @property
    def running(self) -> bool:
        return bool(self._proc is not None and self._proc.poll() is None)

    # ---------------------------------------------------------- RPC
    def call(self, action: str, timeout: float | None = None,
             **params: Any) -> dict[str, Any]:
        """发一条请求并等回包（**同步**；调用方应在后台线程里用 ✓）"""
        with self._lock:
            if not self.running and not self.start():
                return {'ok': False, 'error': f'worker 起不来：{self.last_error}'}
            self._seq += 1
            ident = self._seq
            payload = dict(params)
            payload['id'] = ident
            payload['action'] = action
            try:
                self._proc.stdin.write(json.dumps(payload) + '\n')  # type: ignore
                self._proc.stdin.flush()                            # type: ignore
            except Exception as error:                           # noqa: BLE001
                self.last_error = repr(error)
                return {'ok': False, 'error': repr(error)}
        deadline = time.monotonic() + float(timeout or self.timeout)
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                return {'ok': False, 'error': 'mt5 worker 超时'}
            try:
                reply = self._replies.get(timeout=min(left, 0.5))
            except queue.Empty:
                continue
            if reply.get('id') not in (ident, None):
                # 别的请求的回包（乱序）→ 放回去继续等
                self._replies.put(reply)
                continue
            return reply


class Mt5Feed(BaseFeed):
    """MT5 行情源（只读；本机 MT5 终端在跑才可用 ✓）"""

    kind = 'mt5'
    channel = 'mt5'
    label = 'MT5（MetaTrader 5）'
    source_id = 'mt5'
    live = 'realtime'
    publish_delay = ''
    has_book = False
    supports_trade = False
    read_only_reason = 'MT5 目前只接行情（只读）；下单请用天勤 / 富途 / CTP'
    time_shift_hours = 0
    quote_shift_hours = 0
    #: ★ 支持的周期（MT5 只有这几档；别的周期 worker 会报错 → 现在**声明出来**
    #:   让界面 / MCP 提前知道 ✓）
    cycles = (60, 300, 900, 1800, 3600, 14400, 86400, 604800, 2592000)

    def __init__(self, *, offline: bool | None = None, client=None,
                 ttl: float = 0.0) -> None:
        super().__init__(None, 'mt5')
        env_offline = str(os.environ.get('MINIBT_DESK_MT5_OFFLINE')
                          or '').strip().lower() in ('1', 'true', 'yes', 'on')
        self._offline = bool(offline) if offline is not None else env_offline
        try:
            self.poll_ttl = max(0.3, float(
                ttl or os.environ.get('MINIBT_DESK_MT5_TTL') or POLL_TTL))
        except (TypeError, ValueError):
            self.poll_ttl = POLL_TTL
        #: RPC 客户端（测试可注入假对象：只要有 `.call(action, **kw)` ✓）
        self.client = client
        self._lock = threading.RLock()
        self._rows: dict[str, dict] = {}
        self._frames: dict[tuple[str, int], dict[str, Any]] = {}
        self._wanted: dict[tuple[str, int], int] = {}
        self._wanted_at: dict[tuple[str, int], float] = {}
        self._visible: set[str] = set()
        self._charts: set[str] = set()
        self._extra_at: dict[str, float] = {}
        self._catalog: dict[str, dict] = {}
        self._catalog_at = 0.0
        self._tz_offset: float | None = None
        self._quote_at = 0.0
        self._closed = False
        self._warned: set[str] = set()
        self._status: dict[str, Any] = {'ok': False, 'error': '',
                                        'updated': 0.0, 'rounds': 0,
                                        'connected': False}
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        if not self._offline:
            if self.client is None:
                self.client = Mt5Client()
            self._thread = threading.Thread(
                target=self._loop, name='desk-mt5', daemon=True)
            self._thread.start()

    # ------------------------------------------------------------ 能力
    def available(self) -> bool:
        if self._offline or self._closed or self.client is None:
            return False
        return bool(self._status.get('connected'))

    def status(self) -> dict[str, Any]:
        with self._lock:
            state = dict(self._status)
            state['catalog'] = len(self._catalog)
            state['tz_offset'] = self._tz_offset
        state['offline'] = bool(self._offline)
        return state

    def exchanges(self, ins_class: str) -> list:
        if str(ins_class or '').upper() == 'MT5_CFD':
            return [('MT5', 'MetaTrader 5')]
        return []

    def set_visible(self, symbols: list[str]) -> None:
        with self._lock:
            self._visible = {s for s in (symbols or []) if is_mt5(s)}
        self._wake.set()

    def set_charts(self, symbols: list[str]) -> None:
        with self._lock:
            self._charts = {s for s in (symbols or []) if is_mt5(s)}
        self._wake.set()

    def warm(self) -> None:
        self._wake.set()

    # ------------------------------------------------------------ 目录 / 名称
    def name_of(self, symbol: str) -> str:
        item = self._catalog.get(bare_symbol(symbol))
        if item:
            return str(item.get('name') or '')
        return super().name_of(symbol)

    def valid_symbol(self, symbol: str) -> bool:
        return is_mt5(symbol)

    def contracts(self, ins_class: str, exchange: str = '') -> list[str]:
        if str(ins_class or '').upper() not in ('', 'MT5_CFD'):
            return []
        with self._lock:
            names = sorted(self._catalog)
        return [f'{MT5_PREFIX}.{name}' for name in names]

    def contracts_local(self, ins_class: str, exchange: str = '') -> list[str]:
        return self.contracts(ins_class, exchange)

    # ------------------------------------------------------------ 报价
    def _touch(self, symbols) -> None:
        now = time.monotonic()
        with self._lock:
            for symbol in symbols or []:
                if is_mt5(symbol):
                    self._extra_at[str(symbol)] = now

    def quotes(self, symbols: list[str]) -> list[dict]:
        out: list[dict] = []
        missing: list[str] = []
        with self._lock:
            for symbol in symbols or []:
                item = self._rows.get(str(symbol or ''))
                if item is not None:
                    out.append(dict(item))
                elif is_mt5(symbol):
                    missing.append(str(symbol))
        if missing:
            self._touch(missing)
            self._wake.set()
        return out

    def spec(self, symbol: str):
        symbol = str(symbol or '')
        with self._lock:
            item = self._rows.get(symbol)
        if item is None:
            if is_mt5(symbol):
                self._touch([symbol])
                self._wake.set()
            return None
        return SimpleNamespace(
            symbol=symbol,
            instrument_name=str(item.get('name') or self.name_of(symbol)),
            last_price=item.get('last'),
            bid_price1=item.get('bid_price1'),
            ask_price1=item.get('ask_price1'),
            bid_volume1=None, ask_volume1=None,
            volume=None, open=None, highest=None, lowest=None,
            pre_close=item.get('pre_close'),
            pre_settlement=item.get('pre_close'),
            upper_limit=None, lower_limit=None,
            price_tick=item.get('price_tick'),
            datetime=str(item.get('quote_time') or ''),
        )

    # ------------------------------------------------------------ K 线
    def klines(self, symbol: str, cycle: int, length: int = 500):
        """只读缓存（未命中 → None，后台去拉 ✓）"""
        symbol = str(symbol or '')
        try:
            cycle = int(cycle or 60)
            length = max(1, int(length or 500))
        except (TypeError, ValueError):
            cycle, length = 60, 500
        if not is_mt5(symbol):
            return None
        key = (symbol, cycle)
        now = time.monotonic()
        with self._lock:
            if not self._offline:
                self._wanted[key] = length
                self._wanted_at[key] = now
            entry = self._frames.get(key)
        if entry is None:
            self._wake.set()
            return None
        frame = entry.get('frame')
        try:
            if frame is not None and length < len(frame):
                frame = frame.tail(length)
        except Exception:                                        # noqa: BLE001
            ...
        return frame

    def ensure_klines(self, symbol: str, cycle: int, length: int = 500,
                      timeout: float = 8.0):
        """同步取 K 线（当前线程直接 RPC；工具 / 回测用）✓"""
        frame = self.klines(symbol, cycle, length)
        if frame is not None and len(frame):
            return frame
        if self._offline or self._closed or self.client is None:
            return frame
        deadline = time.monotonic() + max(0.0, float(timeout))
        while time.monotonic() < deadline and not self._closed:
            try:
                self._refresh_frame(symbol, int(cycle), int(length))
            except Exception:                                    # noqa: BLE001
                ...
            frame = self.klines(symbol, cycle, length)
            if frame is not None and len(frame):
                return frame
            time.sleep(0.1)
        return frame

    # ------------------------------------------------------------ 后台线程
    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._step()
            except Exception as error:                           # noqa: BLE001
                with self._lock:
                    self._status.update({'ok': False, 'error': repr(error)})
                desk_print(f'[desk] MT5 行情后台异常：{error!r}')
            self._wake.wait(0.5)
            self._wake.clear()

    def _step(self) -> None:
        if self._closed or self._offline or self.client is None:
            return
        now = time.monotonic()
        with self._lock:
            self._status['rounds'] = int(self._status.get('rounds') or 0) + 1
            connected = bool(self._status.get('connected'))
            self._extra_at = {k: v for k, v in self._extra_at.items()
                              if now - v < 60.0}
            targets = sorted(set(self._visible) | set(self._charts)
                             | set(self._extra_at))
        if not connected:
            self._probe_connection()          # 探活（刚连上这一拍接着干别的 ✓）
            connected = bool(self._status.get('connected'))
            if not connected:
                return
        if not self._catalog or now - self._catalog_at > 600.0:
            self._refresh_catalog()
        if targets and now - self._quote_at >= self.poll_ttl:
            self._quote_at = now
            for symbol in targets[:40]:
                self._refresh_tick(symbol)
        with self._lock:
            wanted = dict(self._wanted)
        for (symbol, cycle), length in list(wanted.items())[:8]:
            try:
                self._refresh_frame(symbol, cycle, length)
            except Exception:                                    # noqa: BLE001
                ...

    def _probe_connection(self) -> None:
        reply = self.client.call('info', timeout=5.0)
        result = reply.get('result') or {}
        connected = bool(result.get('connected'))
        with self._lock:
            self._status.update({'connected': connected,
                                 'ok': connected,
                                 'error': '' if connected else str(
                                     reply.get('error') or 'MT5 未连接'),
                                 'terminal': result.get('terminal') or {},
                                 'account': result.get('account') or {}})
        if not connected:
            self._warn('connect', _connect_message(str(reply.get('error')
                                                       or '')))

    def _refresh_catalog(self) -> None:
        reply = self.client.call('symbols', timeout=15.0)
        rows = ((reply.get('result') or {}).get('rows') or [])
        if not reply.get('ok') or not rows:
            return
        with self._lock:
            self._catalog = {str(item.get('symbol')): item for item in rows
                             if item.get('symbol')}
            self._catalog_at = time.monotonic()

    def _refresh_tick(self, symbol: str) -> None:
        reply = self.client.call('tick', symbol=bare_symbol(symbol),
                                 timeout=5.0)
        result = reply.get('result') or {}
        bid = result.get('bid')
        ask = result.get('ask')
        last = result.get('last')
        if not reply.get('ok') or (not bid and not ask and not last):
            return
        mid = ((float(bid) + float(ask)) / 2.0) if (bid and ask) else (
            float(last or bid or ask))
        meta = self._catalog.get(bare_symbol(symbol)) or {}
        digits = int(meta.get('digits') or 0)
        point = float(meta.get('point') or 0.0) or (
            10 ** -digits if digits else 0.0001)
        row = _symbols.row(
            symbol=symbol,
            name=str(meta.get('name') or self.name_of(symbol) or symbol),
            last=mid,
            bid_price1=float(bid) if bid else None,
            bid_volume1=None,
            ask_price1=float(ask) if ask else None,
            ask_volume1=None,
            upper_limit=None, lower_limit=None,
            chg=None, chg_pct=None,
            volume=None, open=None, high=None, low=None,
            pre_close=None, pre_settlement=None,
            quote_time=_clock(result.get('time')),
            price_tick=point,
            decimals=digits or _symbols.decimals_from_tick(point),
            spark=None,
            source='mt5',
            delay='',
        )
        with self._lock:
            self._rows[symbol] = row
            self._status.update({'ok': True, 'error': '',
                                 'updated': time.time()})

    def _refresh_frame(self, symbol: str, cycle: int, length: int) -> None:
        key = (symbol, cycle)
        now = time.monotonic()
        with self._lock:
            entry = self._frames.get(key)
        if entry is not None and now - float(entry.get('at') or 0) < KLINE_TTL:
            return
        reply = self.client.call('rates', symbol=bare_symbol(symbol),
                                 cycle=int(cycle), timeout=20.0)
        result = reply.get('result') or {}
        rows = result.get('rows') or []
        if not reply.get('ok') or not rows:
            return
        offset = result.get('tz_offset')
        if offset is not None:
            self._tz_offset = float(offset)
        frame = _frame_of(rows, symbol, int(cycle),
                          float(self._tz_offset or 0.0))
        if frame is None or not len(frame):
            return
        with self._lock:
            self._frames[key] = {'frame': frame, 'bars': int(len(frame)),
                                 'at': now}
            self._status.update({'ok': True, 'error': '',
                                 'updated': time.time()})

    # ------------------------------------------------------------ 其它
    def drop_symbol(self, symbol: str) -> None:
        symbol = str(symbol or '')
        with self._lock:
            self._rows.pop(symbol, None)
            for key in [k for k in self._frames if k[0] == symbol]:
                self._frames.pop(key, None)

    def _warn(self, key: str, text: str) -> None:
        if key in self._warned:
            return
        self._warned.add(key)
        if self._closed:
            return
        desk_print(f'[desk] {text}')

    def close(self) -> None:
        self._closed = True
        self._stop.set()
        self._wake.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.0)
        self._thread = None
        client = self.client
        closer = getattr(client, 'stop', None)
        if callable(closer):
            try:
                closer()
            except Exception:                                    # noqa: BLE001
                ...


def _clock(value, offset_hours: float = 0.0) -> str:
    """服务器时间戳（秒）→ `HH:MM:SS`（按服务器时区偏移平移 ✓）"""
    try:
        stamp = int(value or 0)
    except (TypeError, ValueError):
        return ''
    if stamp <= 0:
        return ''
    import datetime as _dt

    moment = _dt.datetime.fromtimestamp(stamp, _dt.timezone.utc) \
        + _dt.timedelta(hours=float(offset_hours or 0.0))
    return moment.strftime('%H:%M:%S')


def _frame_of(rows: list, symbol: str, cycle: int, tz_offset: float = 0.0):
    """worker 的 `[[ts, o, h, l, c, vol], …]` → K 线 frame（ns int64）✓"""
    try:
        import pandas as pd
    except ImportError:                                          # pragma: no cover
        return None
    shift = float(tz_offset or 0.0) * 3600.0
    data = []
    for item in rows or []:
        try:
            stamp = int(item[0])
            o, h, l, c = (float(item[1]), float(item[2]),
                          float(item[3]), float(item[4]))
            volume = float(item[5]) if len(item) > 5 else 0.0
        except (IndexError, TypeError, ValueError):
            continue
        data.append((int((stamp + shift) * 10 ** 9), o, h, l, c, volume))
    if not data:
        return None
    frame = pd.DataFrame(data, columns=['datetime', 'open', 'high', 'low',
                                        'close', 'volume'])
    frame = frame.drop_duplicates(subset=['datetime'], keep='last')
    frame = frame.sort_values('datetime').reset_index(drop=True)
    frame['symbol'] = str(symbol)
    frame['duration'] = int(cycle)
    return frame


# ------------------------------------------------------------ 自检
#: `last_error()` 错误码 → (人话, 怎么办)
#: （-10003 / -6 是实测；其余来自官方文档的常见解释，未知码返回 ('', '') ✓）
ERROR_HINTS: dict[int, tuple[str, str]] = {
    -10003: ('找不到 MT5 终端（x64）—— 终端没装，或装了没打开',
             '装一个 MT5 终端并打开、登录一个模拟账号；'
             '装在非默认目录时设 MINIBT_DESK_MT5_PATH=D:\\MT5\\terminal64.exe'),
    -10004: ('IPC 握手失败（终端刚启动 / 卡住 / 位数不对）',
             '等 10 秒重试；确认 64 位终端 + 64 位 Python；仍失败 → 重启终端'),
    -10002: ('IPC 超时（终端卡住 / 被杀软拦住）',
             '看终端本身能不能刷新报价；把 terminal64.exe 加杀软白名单'),
    -6: ('终端授权失败（账号 / 密码不对，或终端还没登录）',
         '在终端里重新登录（模拟账号就行）'),
    -8: ('终端没允许算法交易', '终端：工具 → 选项 → EA交易 → 勾「允许算法交易」'),
    -4: ('找不到对象（品种名不对）',
         '有些券商符号带后缀：EURUSDm / EURUSD. / EURUSDpro → 用券商原名'),
    -3: ('没有连接（终端离线）', '看终端右下角有没有连上券商'),
    -2: ('参数无效', '一般是品种名 / 路径写错'),
    -1: ('未知内部错误', '重启终端后再试'),
}


def _connect_message(detail: str) -> str:
    """worker 的报错 → 一句人话（带错误码 + 怎么办）✓

    例：``initialize 失败：(-10003, 'IPC initialize failed, …')``
    → ``MT5 未连接：找不到 MT5 终端（x64）… → 装一个 MT5 终端并打开…``
    """
    detail = str(detail or '').strip()
    code = None
    found = _re.search(r'\(\s*(-?\d+)', detail)
    if found:
        try:
            code = int(found.group(1))
        except (TypeError, ValueError):
            code = None
    hint, todo = error_hint(code) if code is not None else ('', '')
    if hint:
        return f'MT5 未连接：{hint} → {todo}'
    if detail:
        return f'MT5 未连接：{detail}'
    return 'MT5 未连接（终端没开 / 没登录？）'


def error_hint(code) -> tuple[str, str]:
    """错误码 → (人话, 怎么办)；未知码 → ('', '') ✓"""
    try:
        number = int(code)
    except (TypeError, ValueError):
        return ('', '')
    return ERROR_HINTS.get(number, ('', ''))


def _glob_files(patterns) -> list[str]:
    out: list[str] = []
    for pattern in patterns:
        try:
            out.extend(_glob.glob(pattern))
        except OSError:
            continue
    return out


def locate_terminals() -> list[str]:
    """扫常见位置找 MT5 终端 exe（**先看 MINIBT_DESK_MT5_PATH**）✓"""
    out: list[str] = []
    env = str(os.environ.get('MINIBT_DESK_MT5_PATH') or '').strip()
    if env and os.path.isfile(env):
        out.append(os.path.abspath(env))
    roots = [r for r in (os.environ.get('PROGRAMFILES'),
                         os.environ.get('PROGRAMFILES(X86)'),
                         os.environ.get('LOCALAPPDATA'),
                         os.environ.get('APPDATA')) if r]
    patterns: list[str] = []
    for root in roots:
        patterns.append(os.path.join(root, 'MetaTrader 5', 'terminal64.exe'))
        patterns.append(os.path.join(root, '*MetaTrader*', 'terminal64.exe'))
        patterns.append(os.path.join(root, '*MT5*', 'terminal64.exe'))
        patterns.append(os.path.join(root, '*MetaTrader*', '*.exe'))
        patterns.append(os.path.join(root, 'Programs', '*MT5*', 'terminal64.exe'))
        patterns.append(os.path.join(root, 'MetaQuotes', 'Terminal',
                                     '*', 'terminal64.exe'))
    for item in _glob_files(patterns):
        base = os.path.basename(item).lower()
        if base not in ('terminal64.exe',):
            continue
        path = os.path.abspath(item)
        if path not in out:
            out.append(path)
    return out


def running_terminals() -> list[str]:
    """看 `terminal64.exe` 有没有在跑（非 Windows / 失败 → []）✓"""
    if os.name != 'nt':
        return []
    try:
        proc = subprocess.run(                                # noqa: S603
            ['tasklist', '/FI', 'IMAGENAME eq terminal64.exe', '/NH'],
            capture_output=True, text=True, timeout=8,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        text = str(proc.stdout or '')
    except Exception:                                        # noqa: BLE001
        return []
    return [line.strip() for line in text.splitlines()
            if 'terminal64.exe' in line.lower()]


def doctor(*, api=None, emit=None, locate=None, procs=None,
           path: str = '', check_rates: bool = True) -> dict[str, Any]:
    """MT5 连接体检（**只读**，不写盘、不改配置）→ dict 报告 ✓"""
    say = emit or (lambda line: print(line, flush=True))
    advice: list[str] = []
    report: dict[str, Any] = {'ok': False, 'stage': '', 'advice': advice}

    import_error = ''
    if api is None:
        try:
            import MetaTrader5 as api  # type: ignore[no-redef]
        except Exception as error:                             # noqa: BLE001
            import_error = repr(error)

    say('==== MT5 自检 ====')
    say(f'Python   : {sys.executable}')

    if api is None:
        say(f'[1/4] MetaTrader5 包 : ✗ 未装（{import_error}）')
        say('      → python -m pip install MetaTrader5   （只有 Windows 有）')
        advice.append('pip install MetaTrader5')
        report['stage'] = 'package'
        return report
    version = str(getattr(api, '__version__', '') or '')
    say(f'[1/4] MetaTrader5 包 : ✓ 已装{" " + version if version else ""}'
        f'（{os.path.dirname(getattr(api, "__file__", "") or "")}）')

    found = list((locate or locate_terminals)() or [])
    running = list((procs or running_terminals)() or [])
    env_path = str(os.environ.get('MINIBT_DESK_MT5_PATH') or '').strip()

    if found:
        say(f'[2/4] 终端文件      : ✓ 找到 {len(found)} 个')
        for item in found[:6]:
            say(f'        · {item}')
    else:
        say('[2/4] 终端文件      : ✗ 常见位置里没有 terminal64.exe')
        say('        （装在别处 → set MINIBT_DESK_MT5_PATH=D:\\MT5\\'
            'terminal64.exe 再重跑本命令）')
        advice.append('安装 MT5 终端（券商版或 MetaQuotes 官方版）')
    if running:
        say(f'[3/4] 终端进程      : ✓ 在跑（{len(running)} 个）')
    else:
        say('[3/4] 终端进程      : ✗ terminal64.exe 没在跑')
        advice.append('把 MT5 终端打开并登录（最小化可以，别关）')

    target = str(path or '').strip() or (found[0] if found else '')
    if target:
        say(f'        用这个 exe   : {target}')
    try:
        ok = bool(api.initialize(target) if target else api.initialize())
        error = None if ok else api.last_error()
    except Exception as failure:                               # noqa: BLE001
        ok, error = False, repr(failure)

    report['initialize'] = {'ok': ok, 'error': str(error or '')}
    report['terminals'] = found
    report['running'] = running
    if not ok:
        say(f'[4/4] initialize()  : ✗ {error}')
        code = error[0] if isinstance(error, (tuple, list)) and error else error
        report['code'] = code
        hint, todo = error_hint(code)
        if hint:
            say(f'        意思         : {hint}')
            say(f'        怎么办       : {todo}')
            advice.append(todo)
        else:
            say('        （错误码没收录 → 把上面整行贴给我）')
        report['stage'] = 'initialize'
        return report

    say('[4/4] initialize()  : ✓ 连上了')
    terminal, account = {}, {}
    try:
        info = api.terminal_info()
        terminal = {'company': str(getattr(info, 'company', '') or ''),
                    'name': str(getattr(info, 'name', '') or ''),
                    'path': str(getattr(info, 'path', '') or ''),
                    'build': int(getattr(info, 'build', 0) or 0),
                    'connected': bool(getattr(info, 'connected', False))}
        say(f'        终端         : {terminal["company"]} · {terminal["name"]}'
            f'（build {terminal["build"]}，connected='
            f'{terminal["connected"]}）')
    except Exception as failure:                               # noqa: BLE001
        say(f'        终端         : 读不到（{failure!r}）')
    try:
        acc = api.account_info()
        account = {'login': int(getattr(acc, 'login', 0) or 0),
                   'server': str(getattr(acc, 'server', '') or ''),
                   'currency': str(getattr(acc, 'currency', '') or ''),
                   'leverage': int(getattr(acc, 'leverage', 0) or 0)}
        say(f'        账号         : {account["login"]} · {account["server"]}'
            f' · {account["currency"]} · 杠杆 1:{account["leverage"]}')
    except Exception as failure:                               # noqa: BLE001
        say(f'        账号         : 读不到（{failure!r}）')
    total = 0
    try:
        total = int(api.symbols_total() or 0)
        say(f'        品种数       : {total}')
    except Exception:                                          # noqa: BLE001
        ...
    if check_rates and total:
        try:
            sample = api.symbols_get('*EURUSD*') or []
            name = str(getattr(sample[0], 'name', '') or '') if list(sample) \
                else ''
            if name:
                import datetime as _dt
                now = _dt.datetime.now(_dt.timezone.utc).replace(tzinfo=None)
                rates = api.copy_rates_range(
                    name, 1440, now - _dt.timedelta(days=30), now)
                rows = list(rates) if rates is not None else []
                say(f'        试抓日线     : {name} → {len(rows)} 根'
                    + (f'，最后一根 close={float(rows[-1]["close"]):.5f}'
                       if rows else ''))
        except Exception as failure:                           # noqa: BLE001
            say(f'        试抓日线     : 失败（{failure!r}）')
    report.update({'ok': True, 'stage': 'ok', 'terminal': terminal,
                   'account': account, 'symbols': total})
    say('结论 : ✓ 通了 → 重启 desk，然后在搜索框输入 MT5.EURUSD / MT5.XAUUSD 开图')
    return report


def main(argv: list[str] | None = None) -> int:
    """`python -m minibt.desk.mt5_feed` —— MT5 连接自检 ✓"""
    parser = _argparse.ArgumentParser(
        prog='python -m minibt.desk.mt5_feed',
        description='MT5 连接自检（只读，不写盘）')
    parser.add_argument('--path', default='',
                        help='terminal64.exe 路径（多终端 / 便携版）')
    parser.add_argument('--json', action='store_true', help='输出 JSON')
    parser.add_argument('--no-rates', action='store_true', help='跳过试抓 K 线')
    args = parser.parse_args(argv)
    lines: list[str] = []
    report = doctor(emit=(lines.append if args.json else None),
                    path=args.path, check_rates=not args.no_rates)
    if args.json:
        report['lines'] = lines
        print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return 0 if report.get('ok') else 1


if __name__ == '__main__':                                       # pragma: no cover
    raise SystemExit(main())


__all__ = ['Mt5Feed', 'Mt5Client', 'is_mt5', 'bare_symbol',
           'MT5_PREFIX', 'POLL_TTL', 'doctor', 'main',
           'error_hint', 'ERROR_HINTS', '_connect_message', 'locate_terminals',
           'running_terminals']
