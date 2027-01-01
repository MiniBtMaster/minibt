# -*- coding: utf-8 -*-
"""IB（Interactive Brokers）行情源：**本机 IB Gateway / TWS 给什么就能看什么** ✓

照 `Mt5Feed` 的「**可注入客户端**」写法：

* `IbFeed` 只认一个客户端对象（`call(action, **params) -> dict`）；
  真实客户端 `IbClient` 走 `ib_insync`（可选依赖）→ 没装 / Gateway 没开
  时 `available()` 为 False（**绝不假装有数据** ✓）；
* 后台线程 `desk-ib` 轮询，主线程只读缓存（desk 的网络铁律 ✓）；
* 代码形态：`IB.AAPL`（美股）/ `IB.EUR.USD`（外汇）；
  期货 / 期权合约解析（`reqContractDetails` + 主力月）本轮不做 →
  `IB.ES` 这类 `valid_symbol()` 直接 False（不猜合约 ✗）。
"""
from __future__ import annotations

import os
import re
import threading
import time
from types import SimpleNamespace
from typing import Any

from . import symbols as _symbols
from .feeds import BaseFeed, desk_print

IB_PREFIX = 'IB'
POLL_TTL = 1.5
KLINE_TTL = 10.0
RPC_TIMEOUT = 15.0
DEFAULT_PORTS = (7497, 7496, 4002, 4001)      # 模拟 / 实盘
_CCY_RE = re.compile(r'^[A-Z]{3}$')

#: desk 周期（秒）→ IB `barSizeSetting` + 取多长历史 ✓
BAR_SIZES: dict[int, tuple[str, str]] = {
    60: ('1 min', '2 D'), 300: ('5 mins', '5 D'), 900: ('15 mins', '10 D'),
    1800: ('30 mins', '20 D'), 3600: ('1 hour', '1 M'),
    86400: ('1 day', '1 Y'), 604800: ('1 week', '5 Y'),
    2592000: ('1 month', '10 Y'),
}
#: 其它周期 → 先取更细的可用周期，再由 `_resample()` 合成 ✓
#:   ★ 以前这里是 `'1 min' if cycle<=60 ... else '1 day'` → 请求 15 分钟会拿到
#:     **日线**却按 15 分钟画（静默降级 ✗）→ 现在只有这张表说了算 ✓
RESAMPLE_FROM: dict[int, int] = {
    1: 60, 5: 60, 15: 60, 30: 60, 180: 300, 2700: 3600, 7200: 3600,
    14400: 3600, 172800: 86400, 259200: 86400,
}


def base_cycle(cycle: int) -> int:
    """请求周期 → **真正去 IB 取**的那个周期（0 = 这个源不支持 ✓）"""
    try:
        value = int(cycle)
    except (TypeError, ValueError):
        return 0
    if value in BAR_SIZES:
        return value
    return int(RESAMPLE_FROM.get(value, 0) or 0)


def supported_cycles() -> list[int]:
    return sorted(set(BAR_SIZES) | set(RESAMPLE_FROM))


from . import ib_contracts as _ib_contracts                     # noqa: E402


def is_ib(symbol: str) -> bool:
    return str(symbol or '').strip().upper().startswith(IB_PREFIX + '.')


def bare_symbol(symbol: str) -> str:
    head, _, tail = str(symbol or '').strip().partition('.')
    return tail if head.upper() == IB_PREFIX else str(symbol or '')


def contract_kind(symbol: str) -> str:
    """`IB.AAPL` → `stock`；`IB.EUR.USD` → `cash`；
    `IB.ESZ2026` / `IB.ES` → `future`；其它 → `''` ✓

    ★ 2026-12-26：期货（`ESZ2026` = 月份码 + 年；`ES` = 连续合约）以前一律
      不支持 → 现在走 :mod:`ib_contracts` 解析 ✓
    """
    code = bare_symbol(symbol).strip().upper()
    if not code:
        return ''
    if '.' in code:
        left, _, right = code.partition('.')
        return 'cash' if (_CCY_RE.match(left) and _CCY_RE.match(right)) else ''
    if _ib_contracts.is_future(code):
        return 'future'
    return 'stock' if re.match(r'^[A-Z0-9]{1,12}$', code) else ''


class IbClient:
    """真实客户端（`ib_insync`，可选依赖）；只暴露 `call(action, **params)` ✓"""

    def __init__(self, host: str | None = None, port: int | None = None,
                 client_id: int = 7, timeout: float = RPC_TIMEOUT) -> None:
        self.host = str(host or os.environ.get('MINIBT_DESK_IB_HOST')
                        or '127.0.0.1')
        try:
            self.port = int(port or os.environ.get('MINIBT_DESK_IB_PORT')
                            or DEFAULT_PORTS[0])
        except (TypeError, ValueError):
            self.port = DEFAULT_PORTS[0]
        self.client_id = int(client_id)
        self.timeout = float(timeout)
        self._ib = None
        #: 期货 qualify 过的合约（symbol → 合约）✓
        self._qualified: dict[str, Any] = {}
        self._lock = threading.RLock()

    def call(self, action: str, **params: Any) -> dict[str, Any]:
        action = str(action or '')
        if action == 'connect':
            return self._connect()
        if action == 'quotes':
            return self._quotes([str(item) for item in
                                 (params.get('symbols') or [])])
        if action == 'klines':
            return self._klines(str(params.get('symbol') or ''),
                                int(params.get('cycle') or 60),
                                int(params.get('length') or 200))
        return {'ok': False, 'error': f'未知 action：{action}'}

    def _connect(self) -> dict[str, Any]:
        try:
            from ib_insync import IB                                # noqa: PLC0415
        except Exception as error:                                  # noqa: BLE001
            return {'ok': False, 'error':
                    f'没装 ib_insync（pip install ib_insync）：{error!r}'}
        with self._lock:
            if self._ib is not None:
                return {'ok': True, 'connected': True, 'host': self.host,
                        'port': self.port, 'accounts': []}
            ib = IB()
            try:
                ib.connect(self.host, self.port, clientId=self.client_id,
                           timeout=self.timeout, readonly=True)
            except Exception as error:                              # noqa: BLE001
                return {'ok': False,
                        'error': (f'连不上 IB Gateway（{self.host}:{self.port}）'
                                  f'：{error!r} → 先开 Gateway / TWS 并登录')}
            self._ib = ib
            try:
                accounts = list(ib.managedAccounts() or [])
            except Exception:                                       # noqa: BLE001
                accounts = []
        return {'ok': True, 'connected': True, 'host': self.host,
                'port': self.port, 'accounts': accounts}

    def _contract(self, symbol: str):
        from ib_insync import Cash, Stock                           # noqa: PLC0415
        code = bare_symbol(symbol).strip().upper()
        kind = contract_kind(symbol)
        if kind == 'cash':
            left, _, right = code.partition('.')
            return Cash(left, right, 'IDEALPRO')
        if kind == 'future':
            # ★ 期货：`IB.ESZ2026` → Future(ES, 202612, CME, USD, 50)；
            #   `IB.ES`（没写月份）= 连续合约 → ContFuture ✓
            info = _ib_contracts.parse(code)
            if not info.get('ok'):
                raise ValueError(info.get('error') or f'{symbol} 解析失败')
            return self._future_contract(info)
        if kind == 'stock':
            return Stock(code, 'SMART', 'USD')
        raise ValueError(f'{symbol} 不是 IB 支持的代码形态')

    def _future_contract(self, info: dict):
        """一份解析好的期货规格 → ib_insync 的 `Future` / `ContFuture` ✓"""
        from ib_insync import ContFuture, Future                       # noqa: PLC0415
        if info.get('continuous'):
            return ContFuture(symbol=info['root'],
                              exchange=info['exchange'],
                              currency=info['currency'])
        return Future(symbol=info['root'],
                      lastTradeDateOrContractMonth=info['last_trade'],
                      exchange=info['exchange'],
                      currency=info['currency'],
                      multiplier=str(info['multiplier']))

    def _resolve(self, symbol: str):
        """取合约；**期货**先 `qualifyContracts`，失败就按交易所别名重试 ✓

        IB 各产品的 exchange 字段并不统一（`GLOBEX`≈`CME`、`ECBOT`≈`CBOT`、
        软商品老代码 `NYBOT`）→ 只认规格表那一个名字的话，某些品种 qualify
        会返回空 → 这里按 `ib_contracts.candidates()` 依次换 ✓
        """
        contract = self._contract(symbol)
        if contract_kind(symbol) != 'future':
            return contract
        touched = self._ib
        qualify = getattr(touched, 'qualifyContracts', None)
        if not callable(qualify):
            return contract                      # 老 ib_insync / 假对象 → 原样
        cache = getattr(self, '_qualified', None)
        if isinstance(cache, dict) and symbol in cache:
            return cache[symbol]
        for variant in _ib_contracts.candidates(symbol):
            candidate = self._future_contract(variant)
            try:
                found = qualify(candidate)
            except Exception:                                       # noqa: BLE001
                continue
            picked = found[0] if isinstance(found, (list, tuple)) and                 found else (found or None)
            if picked is not None:
                if isinstance(cache, dict):
                    cache[symbol] = picked
                return picked
        return contract                          # 全试完都不行 → 原样交回去

    def _require(self):
        if self._ib is None:
            raise RuntimeError('IB 未连接')
        return self._ib

    def _quotes(self, symbols: list[str]) -> dict[str, Any]:
        try:
            ib = self._require()
            contracts = {item: self._resolve(item) for item in symbols}
            tickers = ib.reqTickers(*contracts.values())
        except Exception as error:                                  # noqa: BLE001
            return {'ok': False, 'error': f'{error!r}'}
        out: dict[str, Any] = {}
        for symbol, ticker in zip(contracts.keys(), tickers):
            out[symbol] = {
                'last': getattr(ticker, 'last', None),
                'pre_close': getattr(ticker, 'close', None),
                'bid': getattr(getattr(ticker, 'bid', None), 'real', None),
                'ask': getattr(getattr(ticker, 'ask', None), 'real', None),
                'at': time.time(),
            }
        return {'ok': True, 'quotes': out}

    def _klines(self, symbol: str, cycle: int, length: int) -> dict[str, Any]:
        try:
            ib = self._require()
            contract = self._resolve(symbol)
        except Exception as error:                                  # noqa: BLE001
            return {'ok': False, 'error': f'{error!r}'}
        base = base_cycle(cycle)
        if not base:
            return {'ok': False,
                    'error': f'IB 不支持 {cycle} 秒周期（可用的：'
                             f'{supported_cycles()}）'}
        bar, span = BAR_SIZES[base]
        try:
            rows = ib.reqHistoricalData(
                contract, endDateTime='', durationStr=span,
                barSizeSetting=bar, whatToShow='TRADES', useRTH=0,
                formatDate=1, keepUpToDate=False, timeout=self.timeout)
        except Exception as error:                                  # noqa: BLE001
            return {'ok': False, 'error': f'取历史失败：{error!r}'}
        bars: list[dict[str, Any]] = []
        for row in rows or []:
            stamp = getattr(row, 'date', None)
            try:
                ts = (int(stamp.timestamp()) if hasattr(stamp, 'timestamp')
                      else int(stamp))
            except Exception:                                       # noqa: BLE001
                continue
            bars.append({'datetime': ts, 'open': float(row.open),
                         'high': float(row.high), 'low': float(row.low),
                         'close': float(row.close),
                         'volume': float(getattr(row, 'volume', 0) or 0)})
        return {'ok': True, 'bars': bars[-max(1, int(length)):]}

    def stop(self) -> None:
        with self._lock:
            ib, self._ib = self._ib, None
        try:
            if ib is not None:
                ib.disconnect()
        except Exception:                                           # noqa: BLE001
            ...


class IbFeed(BaseFeed):
    """IB 行情源（只读；本机 Gateway 在跑才可用 ✓）"""

    kind = 'ib'
    channel = 'ib'
    label = 'IB（Interactive Brokers）'
    source_id = 'ib'
    live = 'realtime'
    publish_delay = ''
    has_book = False
    price_basis = 'raw'
    supports_trade = False
    read_only_reason = 'IB 目前只接行情（只读）；下单请用天勤 / 富途 / CTP / XTP'
    time_shift_hours = 0
    quote_shift_hours = 0
    cycles = tuple(supported_cycles())

    def __init__(self, *, offline: bool | None = None, client=None,
                 ttl: float = 0.0) -> None:
        super().__init__(None, 'ib')
        env_offline = str(os.environ.get('MINIBT_DESK_IB_OFFLINE')
                          or '').strip().lower() in ('1', 'true', 'yes', 'on')
        self._offline = bool(offline) if offline is not None else env_offline
        try:
            self.poll_ttl = max(0.5, float(
                ttl or os.environ.get('MINIBT_DESK_IB_TTL') or POLL_TTL))
        except (TypeError, ValueError):
            self.poll_ttl = POLL_TTL
        #: 注入点：测试给假对象（只要有 `.call(action, **kw)` ✓）
        self.client = client
        self._lock = threading.RLock()
        self._rows: dict[str, dict] = {}
        self._frames: dict[tuple[str, int], dict[str, Any]] = {}
        self._wanted: dict[tuple[str, int], int] = {}
        self._visible: set[str] = set()
        self._charts: set[str] = set()
        self._extra_at: dict[str, float] = {}
        self._last_poll = 0.0
        self._closed = False
        self._warned: set[str] = set()
        self._status: dict[str, Any] = {'ok': False, 'error': '',
                                        'updated': 0.0, 'rounds': 0,
                                        'connected': False}
        self._wake = threading.Event()
        self._stop_evt = threading.Event()
        self._thread: threading.Thread | None = None
        if not self._offline:
            if self.client is None:
                self.client = IbClient()
            self._thread = threading.Thread(
                target=self._loop, name='desk-ib', daemon=True)
            self._thread.start()

    # ------------------------------------------------------------ 能力
    def available(self) -> bool:
        if self._offline or self._closed or self.client is None:
            return False
        return bool(self._status.get('connected'))

    def status(self) -> dict[str, Any]:
        with self._lock:
            state = dict(self._status)
        state['offline'] = bool(self._offline)
        return state

    def valid_symbol(self, symbol: str) -> bool:
        """认 `IB.<股票>` / `IB.<货币>.<货币>` / `IB.<期货>`（期权不做 ✓）"""
        return bool(is_ib(symbol) and contract_kind(symbol))

    def exchanges(self, ins_class: str) -> list:
        upper = str(ins_class or '').upper()
        if upper == 'IB_MKT':
            return [('IB', 'Interactive Brokers')]
        if upper == 'IB_FUT':
            # ★ 期货交易所（按规格表里出现过的，稳定顺序 ✓）
            seen: list[tuple[str, str]] = []
            for spec in _ib_contracts.FUTURES_SPECS.values():
                code = str(spec.get('exchange') or '')
                if code and code not in [item[0] for item in seen]:
                    seen.append((code, code))
            return seen
        return []

    def name_of(self, symbol: str) -> str:
        if contract_kind(symbol) == 'future':
            return _ib_contracts.describe(symbol) or bare_symbol(symbol)
        return bare_symbol(symbol) or super().name_of(symbol)

    def contracts(self, ins_class: str, exchange: str = '') -> list[str]:
        """IB 期货清单 = 规格表里的常用合约（当月/最近到期）；
        股票 / 外汇目录来自券商账号 → 不编静态假清单 ✓"""
        if str(ins_class or '').upper() == 'IB_FUT':
            wanted = str(exchange or '').upper()
            return [row['symbol'] for row in _ib_contracts.list_symbols()
                    if not wanted or row['exchange'].upper() == wanted]
        return []

    def contracts_local(self, ins_class: str, exchange: str = '') -> list[str]:
        """本地即可给（不走网络）：期货清单同上 ✓"""
        return self.contracts(ins_class, exchange)

    # ------------------------------------------------------------ 订阅集合
    def set_visible(self, symbols: list[str]) -> None:
        with self._lock:
            self._visible = {str(item) for item in (symbols or [])
                             if is_ib(item)}
        self._wake.set()

    def set_charts(self, symbols: list[str]) -> None:
        with self._lock:
            self._charts = {str(item) for item in (symbols or [])
                            if is_ib(item)}
        self._wake.set()

    def warm(self) -> None:
        self._wake.set()

    def _touch(self, symbols) -> None:
        now = time.monotonic()
        with self._lock:
            for symbol in symbols or []:
                text = str(symbol or '')
                if text and is_ib(text):
                    self._extra_at[text] = now

    # ------------------------------------------------------------ 报价（只读缓存）
    def quotes(self, symbols: list[str]) -> list[dict]:
        out: list[dict] = []
        missing: list[str] = []
        with self._lock:
            for symbol in symbols or []:
                text = str(symbol or '')
                item = self._rows.get(text)
                if item is not None:
                    out.append(dict(item))
                elif is_ib(text):
                    missing.append(text)
        if missing:
            self._touch(missing)
            self._wake.set()
        return out

    def spec(self, symbol: str):
        symbol = str(symbol or '')
        with self._lock:
            item = self._rows.get(symbol)
        if item is None:
            return None
        return SimpleNamespace(**{
            'symbol': symbol, 'last_price': item.get('last'),
            'pre_close': item.get('pre_close'), 'bid_price1': item.get('bid'),
            'ask_price1': item.get('ask'), 'price_tick': 0.01,
            'upper_limit': float('nan'), 'lower_limit': float('nan'),
        })

    # ------------------------------------------------------------ K 线（只读缓存）
    def klines(self, symbol: str, cycle: int, length: int = 500):
        key = (str(symbol or ''), int(cycle))
        now = time.monotonic()
        with self._lock:
            entry = self._frames.get(key)
        if entry is None or now - float(entry.get('at') or 0.0) >= KLINE_TTL:
            with self._lock:
                self._wanted[key] = int(length or 500)
            self._wake.set()
        if entry is None:
            return None
        frame = entry.get('frame')
        try:
            return frame.tail(int(length)) if frame is not None else None
        except Exception:                                           # noqa: BLE001
            return frame

    def ensure_klines(self, symbol: str, cycle: int, length: int = 500,
                      timeout: float = 8.0):
        """等后台把这几根拉回来（MCP 工具 / 回测用）✓"""
        deadline = time.monotonic() + max(0.2, float(timeout))
        self._wanted[(str(symbol or ''), int(cycle))] = int(length or 500)
        self._wake.set()
        while time.monotonic() < deadline:
            frame = self.klines(symbol, cycle, length)
            if frame is not None and len(frame):
                return frame
            if not self.available():
                return None
            time.sleep(0.05)
        return self.klines(symbol, cycle, length)

    def drop_symbol(self, symbol: str) -> None:
        symbol = str(symbol or '')
        if not symbol:
            return
        with self._lock:
            self._rows.pop(symbol, None)
            for bucket in (self._frames, self._wanted):
                for key in [item for item in bucket if item[0] == symbol]:
                    bucket.pop(key, None)

    # ------------------------------------------------------------ 后台线程
    def _loop(self) -> None:
        while not self._stop_evt.is_set() and not self._closed:
            try:
                self._step()
            except Exception as error:                              # noqa: BLE001
                self._warn('step', f'IB 轮询异常：{error!r}')
            self._wake.wait(timeout=self.poll_ttl)
            self._wake.clear()

    def _step(self) -> None:
        if self._closed or self._offline or self.client is None:
            return
        with self._lock:
            self._status['rounds'] = int(self._status.get('rounds') or 0) + 1
        if not self._status.get('connected'):
            result = self.client.call('connect')
            ok = bool(result.get('ok'))
            with self._lock:
                self._status.update({'connected': ok,
                                     'error': '' if ok else str(
                                         result.get('error') or '')})
            if not ok:
                return
            self._status['ok'] = True
        self._refresh_frames()
        self._refresh_quotes()

    def _refresh_frames(self) -> None:
        with self._lock:
            wanted = list(self._wanted.items())
        for (symbol, cycle), length in wanted[:8]:
            base = base_cycle(cycle)
            if not base:
                self._warn(f'cycle:{cycle}',
                           f'IB 不支持 {cycle} 秒周期 → 已跳过')
                continue
            result = self.client.call('klines', symbol=symbol, cycle=base,
                                      length=length)
            if not result.get('ok'):
                self._warn('kline:' + symbol, f"IB 取 {symbol} 失败："
                                              f"{result.get('error')}")
                continue
            frame = _frame_of(result.get('bars') or [], symbol, base)
            if base != int(cycle):
                frame = _resample(frame, int(cycle), base)
            with self._lock:
                self._frames[(symbol, int(cycle))] = {
                    'frame': frame, 'bars': int(len(frame)),
                    'at': time.monotonic()}

    def _refresh_quotes(self) -> None:
        now = time.monotonic()
        if now - self._last_poll < self.poll_ttl:
            return
        self._last_poll = now
        with self._lock:
            symbols = set(self._visible) | set(self._charts)
            symbols |= {key[0] for key in self._frames}
            live = [item for item, at in self._extra_at.items()
                    if now - at < 60.0]
            symbols |= set(live)
        if not symbols:
            return
        result = self.client.call('quotes', symbols=sorted(symbols))
        if not result.get('ok'):
            self._warn('quotes', f"IB 取报价失败：{result.get('error')}")
            return
        for symbol, value in (result.get('quotes') or {}).items():
            row = _row_of(str(symbol), value or {})
            if row is None:
                continue
            with self._lock:
                self._rows[str(symbol)] = row
                self._status.update({'ok': True, 'error': '',
                                     'updated': time.time()})

    def _warn(self, key: str, text: str) -> None:
        if key in self._warned:
            return
        self._warned.add(key)
        if self._closed:
            return
        desk_print(f'[desk] {text}')

    def close(self) -> None:
        self._closed = True
        self._stop_evt.set()
        self._wake.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.0)
        self._thread = None
        stop = getattr(self.client, 'stop', None)
        if callable(stop):
            try:
                stop()
            except Exception:                                       # noqa: BLE001
                ...


def _row_of(symbol: str, value: dict) -> dict | None:
    """IB 报价 → desk 报价行（`ROW_FIELDS`；**实时**，延迟留空 ✓）"""
    last = value.get('last')
    try:
        last = float(last) if last not in (None, '') else None
    except (TypeError, ValueError):
        last = None
    if last is None:
        return None
    pre_close = value.get('pre_close')
    try:
        pre_close = float(pre_close) if pre_close not in (None, '') else None
    except (TypeError, ValueError):
        pre_close = None
    chg = chg_pct = None
    if pre_close:
        chg = last - pre_close
        chg_pct = chg / pre_close * 100.0
    return _symbols.row(
        symbol=symbol, name=bare_symbol(symbol) or symbol, last=last,
        bid_price1=value.get('bid'), bid_volume1=None,
        ask_price1=value.get('ask'), ask_volume1=None,
        upper_limit=None, lower_limit=None,
        chg=chg, chg_pct=chg_pct, volume=None, open=None, high=None, low=None,
        pre_close=pre_close, pre_settlement=pre_close,
        quote_time=time.strftime('%H:%M:%S'),
        price_tick=0.01, decimals=2, spark=[],
        source='ib', delay='',
    )


def _resample(frame, cycle: int, base: int):
    """粗周期 → 目标周期（复用全球源那套 OHLC 聚合 ✓）"""
    if frame is None or cycle <= base:
        return frame
    try:
        from .global_market import _resample as _gm_resample
        return _gm_resample(frame, int(cycle), int(base))
    except Exception:                                           # noqa: BLE001
        return frame


def _frame_of(bars: list, symbol: str, cycle: int):
    """IB bars → desk DataFrame（`datetime` 用纳秒 int64，与本地图表一致 ✓）"""
    import pandas as pd

    columns = ['datetime', 'open', 'high', 'low', 'close', 'volume']
    rows = []
    for bar in bars or []:
        if not isinstance(bar, dict):
            continue
        try:
            rows.append([int(bar['datetime']), float(bar['open']),
                         float(bar['high']), float(bar['low']),
                         float(bar['close']), float(bar.get('volume') or 0)])
        except (KeyError, TypeError, ValueError):
            continue
    frame = pd.DataFrame(rows, columns=columns)
    if len(frame):
        frame['datetime'] = pd.to_numeric(frame['datetime'],
                                          errors='coerce').astype('int64') \
            * 10 ** 9
        frame['symbol'] = symbol
        frame['duration'] = int(cycle)
    return frame
