"""`CtpFeed`：国内期货柜台行情（CTP，**只读行情**）。

和天勤的关系（用户要求）：

* **行情优先级默认天勤** —— 两个源都在时，`Desk.feeds` 里天勤在前，
  `pick_feed()` 会先返回天勤；CTP 只作为第二路（备用 / 没有天勤账号时）✓
* 代码空间完全相同（`SHFE.rb2610`），所以 CTP 用 `channel='futures'` ✓

能力与限制：

* ✅ 合约清单（`ReqQryInstrument`，落盘缓存 12 小时）
* ✅ 实时报价（`OnRtnDepthMarketData` 回调 → 内存缓存，主线程只读）
* ✅ 1 分钟 K 线（**从 tick 本地聚合**；CTP 没有历史行情，所以只能从连接后开始画）
* ❌ 下单 / 持仓：需要真实柜台联调，本版 `supports_trade = False`（会明确提示）✓
"""
from __future__ import annotations

import json
import math
import os
import threading
import time
from collections import deque
from types import SimpleNamespace
from typing import Any

import pandas as pd

from .. import symbols as _symbols
from ..feeds import BaseFeed
from .client import CtpError, CtpMdClient

#: 合约清单缓存（CTP 查一次要 3~15 秒 → 落盘 ✓）
INSTRUMENT_TTL = 12 * 3600

#: 每个合约保留多少根 1 分钟 bar（3000 ≈ 一周多的日盘+夜盘 ✓）
MAX_BARS = 3000

#: 一次订阅多少个（CTP 单次上限 2000；留余量 ✓）
SUBSCRIBE_CHUNK = 300


def _cache_file() -> str:
    return os.path.join(os.path.expanduser('~'), '.minibt',
                        'desk_ctp_instruments.json')


def _float(value, default=None):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(number):
        return default
    return number


def _stamp_of(data: dict) -> pd.Timestamp | None:
    """CTP ``ActionDay`` + ``UpdateTime`` → 本地时间戳（CTP 给的就是本地时间 ✓）"""
    day = str(data.get('ActionDay') or data.get('TradingDay') or '')
    clock = str(data.get('UpdateTime') or '')
    if len(day) != 8 or len(clock) < 8:
        return None
    text = f'{day[:4]}-{day[4:6]}-{day[6:]} {clock[:8]}'
    try:
        return pd.Timestamp(text)
    except (TypeError, ValueError):
        return None


class CtpFeed(BaseFeed):
    """一路 CTP 行情源（一个实例 = 一个行情账户 ✓）"""

    kind = 'ctp'
    channel = 'futures'
    label = '期货（CTP）'
    source_id = 'ctp'
    #: CTP 的行情时间本来就是**北京时间** → K 线不平移 ✓
    time_shift_hours = 0

    def __init__(self, client: CtpMdClient | None = None,
                 name: str = 'ctp', *,
                 trader=None, trade_enabled: bool = False,
                 broker_id: str = '', user_id: str = '',
                 front: str = '') -> None:
        super().__init__(client, name)
        self.client = client
        #: 交易通道（`CtpTraderClient`；**骨架 / 未联调**，默认不挂 ✓）
        self.trader = trader
        self.trade_enabled = bool(trade_enabled and trader is not None)
        # ★ `Trading` 走 `feed.api`；启用交易时把它指向 trader（tqsdk 形状的
        #   `get_position` / `insert_order` / `get_order` / `cancel_order` ✓）
        if self.trade_enabled:
            self.api = trader
        self.broker_id = str(broker_id or '')
        self.user_id = str(user_id or '')
        self.front = str(front or '')
        self._lock = threading.RLock()
        #: symbol → 报价行（`ROW_FIELDS`）
        self._rows: dict[str, dict] = {}
        #: symbol → 原始 tick（`spec()` 用 ✓）
        self._ticks: dict[str, dict] = {}
        #: symbol → 1 分钟 bar（deque，元素是 dict ✓）
        self._bars: dict[str, deque] = {}
        #: symbol → 上一笔**累计成交量**（bar 的量取差值 ✓）
        self._cum: dict[str, float] = {}
        #: (symbol, cycle) → (frame, at)
        self._frames: dict[tuple[str, int], tuple[Any, float]] = {}
        #: 原生代码 → 合约信息
        self._by_native: dict[str, dict] = {}
        #: desk 代码 → 原生代码（交易所 + 合约）
        self._native_of: dict[str, str] = {}
        self._instruments: list[dict] = []
        self._loaded_at = 0.0
        self._query_thread: threading.Thread | None = None
        self._closed = False
        self._warned: set[str] = set()
        self._subscribed: set[str] = set()
        self._status = {'ok': False, 'error': '', 'updated': 0.0,
                        'instruments': 0, 'mode': 'ctp'}
        #: 上次让 trader 后台查持仓 / 资金的时间（3 秒节流 ✓）
        self._trade_refresh_at = 0.0

    # ------------------------------------------------------------ 能力
    @property
    def supports_trade(self) -> bool:
        """只有「勾了启用交易 + trader 真连上」才算能下单 ✓

        没联调过的骨架默认 False → `Trading.read_only_reason()` 会给出明确
        文案，而不是把没验证过的报单发到柜台 ✗
        """
        if not self.trade_enabled or self.trader is None or self._closed:
            return False
        return bool(getattr(self.trader, 'connected', False))

    @property
    def read_only_reason(self) -> str:
        if self.supports_trade:
            return ''
        return 'CTP 当前只接行情（下单 / 持仓待实盘联调）'

    def available(self) -> bool:
        if self._closed or self.client is None:
            return False
        connected = getattr(self.client, 'connected', None)
        return bool(connected) if connected is not None else True

    def status(self) -> dict[str, Any]:
        data = dict(self._status)
        data['instruments'] = len(self._instruments)
        data['error'] = str(getattr(self.client, 'error', '') or '')
        data['reconnects'] = int(
            getattr(self.client, 'reconnects', 0) or 0)
        if self.trader is not None:
            data['trade_reconnects'] = int(
                getattr(self.trader, 'reconnects', 0) or 0)
        return data

    def exchanges(self, ins_class: str) -> list:
        return _symbols.exchanges_for('futures', ins_class) or list(
            _symbols.DEFAULT_EXCHANGES.get(ins_class) or [])

    # ------------------------------------------------------------ 合约
    def warm(self) -> None:
        """预热：先读磁盘缓存；没有 / 过期 → 起后台线程查一次 ✓"""
        items = self.load_instruments()
        if items and not self.stale():
            return
        thread = self._query_thread
        if thread is not None and thread.is_alive():
            return
        self._query_thread = threading.Thread(
            target=self._query_step, name='desk-ctp-instruments',
            daemon=True)
        self._query_thread.start()

    def _query_step(self) -> None:
        try:
            # ★ md 接口没有 ReqQryInstrument（openctp 6.7.2 已移除）；
            #   启用交易时优先用交易接口查，md 只做兜底 ✓
            trader = self.trader
            if (trader is not None
                    and getattr(trader, 'connected', False)
                    and hasattr(trader, 'query_instruments')):
                items = trader.query_instruments()
            else:
                items = self.get_client().query_instruments()
        except Exception as error:                           # noqa: BLE001
            self._status['error'] = repr(error)
            self._warn('instruments', f'CTP 查合约失败：{error!r}')
            return
        if items:
            self.save_instruments(items)

    def get_client(self) -> CtpMdClient:
        if self.client is None:
            raise CtpError('CTP 未连接')
        return self.client

    def load_instruments(self, *, force: bool = False) -> list[dict]:
        """内存 → 磁盘（**不联网** ✓）"""
        now = time.time()
        if self._instruments and not force:
            return list(self._instruments)
        path = _cache_file()
        if not force:
            try:
                if now - os.stat(path).st_mtime < INSTRUMENT_TTL:
                    with open(path, encoding='utf-8') as handle:
                        payload = json.load(handle)
                    items = payload.get('items') if isinstance(
                        payload, dict) else payload
                    if isinstance(items, list) and items:
                        self._apply_instruments(items)
                        self._loaded_at = now
                        return list(self._instruments)
            except (OSError, ValueError):
                ...
        return list(self._instruments)

    def save_instruments(self, items: list[dict]) -> None:
        self._apply_instruments(items)
        self._loaded_at = time.time()
        path = _cache_file()
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as handle:
                json.dump({'at': int(time.time()),
                           'items': self._instruments}, handle,
                          ensure_ascii=False)
            os.replace(tmp, path)
        except OSError as error:
            self._warn('cache', f'CTP 合约缓存写入失败：{error!r}')

    def stale(self) -> bool:
        if not self._instruments:
            return True
        return time.time() - self._loaded_at > INSTRUMENT_TTL

    def _apply_instruments(self, items: list[dict]) -> None:
        with self._lock:
            self._instruments = list(items or [])
            self._by_native = {}
            self._native_of = {}
            for item in self._instruments:
                # ★ 原生代码**保留大小写**：上期所/大商所是小写 `rb2610`，
                #   郑商所是大写 `MA601` —— 统一大写会查不到行情 ✗
                native = str(item.get('InstrumentID') or '').strip()
                if not native:
                    continue
                self._by_native[native.upper()] = item
                exchange = str(item.get('ExchangeID') or '').strip().upper()
                if exchange:
                    self._native_of[f'{exchange}.{native}'.upper()] = native
                    name = str(item.get('InstrumentName') or '').strip()
                    if name:
                        self.remember({f'{exchange}.{native}': name})
            self._status['ok'] = bool(self._instruments)
            self._status['updated'] = time.time()
            self._status['error'] = ''

    def contracts(self, ins_class: str, exchange: str) -> list[str]:
        kind = str(ins_class or '').upper()
        if kind not in ('FUT', 'OPTION'):
            return []                       # 主连 / 指数 / 主力：CTP 没有 ✓
        items = self.load_instruments()
        if not items:
            self.warm()
            return []
        want_exchange = str(exchange or '').upper()
        out = []
        for item in items:
            ex = str(item.get('ExchangeID') or '').upper()
            if want_exchange and ex != want_exchange:
                continue
            if kind == 'FUT':
                if int(_float(item.get('ProductClass'), 1) or 1) != 1:
                    continue
            elif int(_float(item.get('ProductClass'), 2) or 2) != 2:
                continue
            if 'IsTrading' in item and not item.get('IsTrading'):
                continue
            native = str(item.get('InstrumentID') or '').strip()
            if not native:
                continue
            out.append(f'{ex}.{native}')
        out.sort()
        return out

    def contracts_local(self, ins_class: str, exchange: str) -> list[str]:
        return self.contracts(ins_class, exchange)

    # ------------------------------------------------------------ 行情
    def set_visible(self, symbols: list[str]) -> None:
        """报价页可见 → 订阅（CTP 订阅是幂等的，重复调用没关系 ✓）"""
        natives = []
        for symbol in symbols or []:
            native = self._native_of.get(str(symbol).upper(), '')
            if not native:
                _exchange, _, tail = str(symbol).partition('.')
                native = tail
            if native:
                natives.append(native)
        pending = [item for item in natives if item not in self._subscribed]
        if not pending:
            return
        try:
            client = self.get_client()
        except CtpError:
            return
        for start in range(0, len(pending), SUBSCRIBE_CHUNK):
            chunk = pending[start:start + SUBSCRIBE_CHUNK]
            try:
                client.subscribe(chunk)
            except Exception as error:                       # noqa: BLE001
                self._warn('subscribe', f'CTP 订阅失败：{error!r}')
                return
            self._subscribed.update(chunk)

    def set_charts(self, symbols: list[str]) -> None:
        self.set_visible(symbols)

    def quotes(self, symbols: list[str]) -> list[dict]:
        out = []
        with self._lock:
            for symbol in symbols or []:
                item = self._rows.get(str(symbol))
                if item is not None:
                    out.append(dict(item))
        return out

    def spec(self, symbol: str) -> SimpleNamespace | None:
        symbol = str(symbol or '')
        with self._lock:
            row = self._rows.get(symbol)
        if row is None:
            return None
        return SimpleNamespace(
            symbol=symbol,
            instrument_name=row.get('name') or '',
            last_price=row.get('last'),
            bid_price1=row.get('bid_price1'),
            ask_price1=row.get('ask_price1'),
            bid_volume1=row.get('bid_volume1'),
            ask_volume1=row.get('ask_volume1'),
            volume=row.get('volume'),
            open=row.get('open'),
            highest=row.get('high'),
            lowest=row.get('low'),
            pre_close=row.get('pre_close'),
            pre_settlement=row.get('pre_settlement'),
            upper_limit=row.get('upper_limit'),
            lower_limit=row.get('lower_limit'),
            price_tick=row.get('price_tick'),
            datetime=str(row.get('quote_time') or ''),
        )

    # ------------------------------------------------------------ K 线
    def klines(self, symbol: str, cycle: int, length: int = 500):
        symbol = str(symbol or '')
        try:
            cycle = int(cycle or 60)
            length = max(1, int(length or 500))
        except (TypeError, ValueError):
            cycle, length = 60, 500
        key = (symbol, cycle)
        now = time.monotonic()
        with self._lock:
            cached = self._frames.get(key)
            bars = list(self._bars.get(symbol) or ())
        if cached is not None and now - cached[1] < 0.5:
            frame = cached[0]
            if frame is None:
                return None
            from ..feeds import transform_ohlc_frame
            return transform_ohlc_frame(
                frame.tail(length) if length < len(frame) else frame)
        if not bars:
            return None
        frame = self._frame_of(bars, cycle)
        with self._lock:
            self._frames[key] = (frame, now)
        from ..feeds import transform_ohlc_frame
        return transform_ohlc_frame(
            frame.tail(length) if length < len(frame) else frame)

    def _frame_of(self, bars: list[dict], cycle: int):
        try:
            frame = pd.DataFrame(bars)
        except (ValueError, TypeError):
            return None
        if frame.empty:
            return None
        frame['datetime'] = pd.to_datetime(frame['datetime'])
        frame = frame.set_index('datetime')
        rule = f'{max(30, int(cycle))}s'
        if int(cycle) <= 60:
            # 1 分钟 bar（30 秒没有逐笔细分 → 用 1 分钟 ✓）
            out = frame.reset_index()
        else:
            grouped = frame.resample(rule).agg({
                'open': 'first', 'high': 'max', 'low': 'min',
                'close': 'last', 'volume': 'sum'})
            out = grouped.dropna(subset=['close']).reset_index()
        out['datetime'] = out['datetime'].astype('int64')
        cols = ['datetime', 'open', 'high', 'low', 'close', 'volume']
        return out[cols + [col for col in out.columns if col not in cols]]

    # ------------------------------------------------------------ 回调
    def on_tick(self, data: dict) -> None:
        """CTP 行情回调（在 CTP 的 C++ 线程里）→ 只更新内存 ✓"""
        try:
            self._apply_tick(data or {})
        except Exception as error:                           # noqa: BLE001
            self._status['error'] = repr(error)

    def _apply_tick(self, data: dict) -> None:
        if not data:
            return
        native = str(data.get('InstrumentID') or '').strip()
        if not native:
            return
        with self._lock:
            item = self._by_native.get(native.upper()) or {}
        exchange = str(data.get('ExchangeID') or
                       item.get('ExchangeID') or '').strip().upper()
        if not exchange:
            return
        symbol = f'{exchange}.{native}'
        tick_size = _float(item.get('PriceTick'))
        name = str(item.get('InstrumentName') or self.name_of(symbol) or '')
        if name and not self.name_of(symbol):
            self.remember({symbol: name})
        last = _float(data.get('LastPrice'))
        if last is None or last <= 0:
            return                       # 集合竞价 / 无成交 → 不更新 ✓
        pre_settle = _float(data.get('PreSettlementPrice'))
        pre_close = _float(data.get('PreClosePrice'))
        base = pre_settle if pre_settle else pre_close
        chg = (last - base) if base else None
        chg_pct = (chg / base * 100.0) if (chg is not None and base) else None
        row = _symbols.row(
            symbol=symbol, name=name,
            last=last,
            bid_price1=_float(data.get('BidPrice1')),
            bid_volume1=_float(data.get('BidVolume1')),
            ask_price1=_float(data.get('AskPrice1')),
            ask_volume1=_float(data.get('AskVolume1')),
            upper_limit=_float(data.get('UpperLimitPrice')),
            lower_limit=_float(data.get('LowerLimitPrice')),
            chg=chg, chg_pct=chg_pct,
            volume=_float(data.get('Volume')),
            open=_float(data.get('OpenPrice')),
            high=_float(data.get('HighestPrice')),
            low=_float(data.get('LowestPrice')),
            pre_close=pre_close, pre_settlement=pre_settle,
            quote_time=str(data.get('UpdateTime') or '')[:8],
            price_tick=tick_size,
            decimals=_symbols.decimals_from_tick(tick_size),
        )
        stamp = _stamp_of(data)
        if self.supports_trade and time.monotonic() - self._trade_refresh_at > 3.0:
            self._trade_refresh_at = time.monotonic()
            try:
                self.trader.refresh('positions')
                self.trader.refresh('account')
            except Exception:                                # noqa: BLE001
                ...
        with self._lock:
            self._rows[symbol] = row
            self._ticks[symbol] = dict(data)
            if stamp is not None:
                self._append_bar(symbol, row, stamp)
            self._status.update({'ok': True, 'updated': time.time(),
                                 'error': ''})

    def _append_bar(self, symbol: str, row: dict, stamp: pd.Timestamp) -> None:
        """把 tick 聚合成 1 分钟 bar（按累计成交量求差 ✓）"""
        minute = stamp.floor('1min')
        bars = self._bars.get(symbol)
        if bars is None:
            bars = self._bars[symbol] = deque(maxlen=MAX_BARS)
        price = float(row.get('last') or 0.0)
        total = float(row.get('volume') or 0.0)
        previous = self._cum.get(symbol)
        self._cum[symbol] = total
        delta = max(0.0, total - previous) if previous is not None else 0.0
        if bars and bars[-1]['datetime'] == minute:
            bar = bars[-1]
            bar['high'] = max(bar['high'], price)
            bar['low'] = min(bar['low'], price)
            bar['close'] = price
            bar['volume'] += delta
            return
        bars.append({'datetime': minute, 'open': price, 'high': price,
                     'low': price, 'close': price, 'volume': delta})

    # ------------------------------------------------------------ 其它
    def _warn(self, key: str, text: str) -> None:
        if key in self._warned:
            return
        self._warned.add(key)
        print(f'[desk] {text}', flush=True)

    def close(self) -> None:
        self._closed = True
        self._rows.clear()
        client = self.client
        trader = self.trader
        self.client = None
        self.trader = None
        self.api = None
        if trader is not None:
            try:
                trader.close()
            except Exception as error:                       # noqa: BLE001
                print(f'[desk] 关闭 CTP 交易失败：{error!r}', flush=True)
        if client is None:
            return
        try:
            client.close()
        except Exception as error:                           # noqa: BLE001
            print(f'[desk] 关闭 CTP 行情失败：{error!r}', flush=True)
