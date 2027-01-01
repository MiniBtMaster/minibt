"""`CryptoFeed`：加密行情源（`BaseFeed` 子类）。

设计要点（**和天勤 / 富途最大的不同**）：

* 币安只有 REST + WebSocket，没有「本地合约字典」可读 → **唯一一个后台
  daemon 线程**负责所有网络：合约清单、ticker、盘口、K 线；
* desk 主线程的 `quotes()` / `klines()` / `spec()` / `contracts()` **只读
  内存缓存并立即返回**（未命中 → `None` / `[]` + `wake()`），所以切筛选、
  打开图表都不会卡界面 ✓；
* 订阅跟随「报价页可见集合 + 正在画图的代码」（`set_visible` / charts），
  只拉这些的行情，绝不整市场轮询 ✗。
"""
from __future__ import annotations

import os
import threading
import time
from types import SimpleNamespace
from typing import Any

from .. import symbols as _symbols
from ..feeds import TZ_OFFSET_HOURS, BaseFeed, desk_print, shift_timezone
from . import ws as _ws
from .base import CryptoExchange
from .symbols import (
    MARKET_BY_TYPE,
    display_name,
    finite,
    make_symbol,
    sort_key,
    split_symbol,
)

#: 单次 K 线最多请求多少根（币安上限 1000；超过就分页 ✓）
MAX_KLINE = 5000

#: 盘口（买一/卖一）只为「图表 + 前 N 个可见」拉，省权重 ✓
BOOK_LIMIT = 40

#: K 线缓存多久刷新一次（秒）——图表 1 秒一跳，够用且不超预算 ✓
KLINE_TTL = 1.0


def _env_flag(name: str, default: str = '0') -> bool:
    return str(os.environ.get(name) or default).strip().lower() in (
        '1', 'true', 'yes', 'on')


class CryptoFeed(BaseFeed):
    """加密货币行情（币安现货 / U 本位 / 币本位；只读 ✓）"""

    kind = 'crypto'
    channel = 'crypto'
    label = '加密货币'
    source_id = 'crypto'
    supports_trade = False
    read_only_reason = '加密货币行情当前为只读（下单会在后续版本接入）'
    #: 币安时间戳是 UTC → 图表按**东八区**显示（和期货一致 ✓）
    time_shift_hours = TZ_OFFSET_HOURS

    def __init__(self, exchanges: list | None = None, *,
                 ttl: float = 0.0, offline: bool | None = None) -> None:
        self.exchanges_list: list[CryptoExchange] = [
            item for item in (exchanges or []) if item is not None]
        super().__init__(self.exchanges_list, 'crypto')
        try:
            self.ttl = float(ttl or os.environ.get('MINIBT_DESK_CRYPTO_TTL')
                             or 1.5)
        except (TypeError, ValueError):
            self.ttl = 1.5
        self.ttl = max(0.3, min(30.0, self.ttl))
        self._offline = (_env_flag('MINIBT_DESK_CRYPTO_OFFLINE')
                         if offline is None else bool(offline))
        self._lock = threading.RLock()
        #: symbol → 报价行（`ROW_FIELDS`）
        self._rows: dict[str, dict] = {}
        #: symbol → 原始 24h ticker / 盘口（`spec()` / 增量用 ✓）
        self._raw: dict[str, dict] = {}
        #: (symbol, cycle) → {'frame': DataFrame, 'bars': int, 'at': float}
        self._frames: dict[tuple[str, int], dict[str, Any]] = {}
        #: 图表真正在用的 (symbol, cycle) → 请求长度（`klines()` 里记 ✓）
        self._wanted: dict[tuple[str, int], int] = {}
        #: 最近一次请求时间（关掉的图表 3 分钟后不再刷新 ✓）
        self._wanted_at: dict[tuple[str, int], float] = {}
        self._visible: set[str] = set()
        self._charts: set[str] = set()
        #: 首页自选 / 预览气泡等**临时**要报价的代码 → 时间戳（30 秒后清 ✓）
        self._extra_at: dict[str, float] = {}
        #: 交易所前缀 → WebSocket 合并流（懒建；REST 仍是基线 ✓）
        self._streams: dict[str, Any] = {}
        self._ws_enabled = (not self._offline) and _ws.available() and (
            str(os.environ.get('MINIBT_DESK_CRYPTO_WS') or '1')
            .strip().lower() not in ('0', 'false', 'no', 'off'))
        self._ws_error = ''
        self._tick_at = 0.0
        self._book_at = 0.0
        self._closed = False
        self._warned: set[str] = set()
        self._status: dict[str, Any] = {'ok': False, 'mode': 'rest',
                                        'error': '', 'updated': 0.0}
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._inst_thread: threading.Thread | None = None
        if not self._offline and self.exchanges_list:
            self._thread = threading.Thread(
                target=self._loop, name='desk-crypto', daemon=True)
            self._thread.start()

    # ------------------------------------------------------------ 能力
    def available(self) -> bool:
        return bool(self.exchanges_list) and not self._closed

    def exchanges(self, ins_class: str) -> list:
        """该类型下**本进程真正启用**的交易所（登录框没开的就不显示 ✓）"""
        market = MARKET_BY_TYPE.get(str(ins_class or '').upper())
        out = []
        for exchange in self.exchanges_list:
            if market and exchange.market != market:
                continue
            out.append((exchange.prefix, exchange.label))
        return out

    def status(self) -> dict[str, Any]:
        data = dict(self._status)
        alive = [stream for stream in self._streams.values()
                 if getattr(stream, 'alive', False)]
        data['mode'] = 'ws' if alive else 'rest'
        data['streams'] = sum(len(getattr(stream, '_sent', ()) or ())
                              for stream in self._streams.values())
        data['ws_error'] = self._ws_error
        #: 已启用的交易所（首页数据源卡片显示「币安/欧易 · WS」✓）
        data['venues'] = sorted({f'{item.label}'
                                 for item in self.exchanges_list})
        return data

    # ------------------------------------------------------- 主线程入口
    def warm(self) -> None:
        self._wake.set()

    def set_visible(self, symbols: list[str]) -> None:
        codes = {str(item) for item in (symbols or [])
                 if split_symbol(str(item))[1]}
        with self._lock:
            changed = codes != self._visible
            self._visible = codes
        if changed:
            self._wake.set()

    def set_charts(self, symbols: list[str]) -> None:
        codes = {str(item) for item in (symbols or [])
                 if split_symbol(str(item))[1]}
        with self._lock:
            changed = codes != self._charts
            self._charts = codes
        if changed:
            self._wake.set()

    def contracts(self, ins_class: str, exchange: str) -> list[str]:
        """合约清单（**只读缓存**；没加载过就唤醒后台线程，下一拍再取 ✓）"""
        market = MARKET_BY_TYPE.get(str(ins_class or '').upper())
        prefix = str(exchange or '').upper()
        out: list[str] = []
        for item in self.exchanges_list:
            if market and item.market != market:
                continue
            if prefix and item.prefix != prefix:
                continue
            items = item.load_instruments()
            if not items and item.stale():
                self._wake.set()
                continue
            for inst in items:
                symbol = str(inst.get('symbol') or '')
                if not symbol:
                    continue
                out.append(symbol)
                self.remember({symbol: str(inst.get('name') or '')})
        out.sort(key=sort_key)
        return out

    def contracts_local(self, ins_class: str, exchange: str) -> list[str]:
        return self.contracts(ins_class, exchange)

    def top_symbols(self, count: int = 4,
                    ins_class: str = 'CRYPTO_SPOT',
                    exchange: str = '') -> list[tuple[str, str]]:
        """首页「市场全景」：主流币前 N（**USDT 对优先** ✓）

        合约清单按「主流币 → 代码长度」排序，但同一币会有 `BTC/USDC`、
        `BTC/FDUSD`、`ETH/BTC` 等变体 → 首页只留 USDT 计价，看着才像行情 ✓
        """
        count = max(1, int(count))
        rows = self.contracts(ins_class, exchange)   # 不传 exchange → 所有已启用所 ✓
        usdt = [item for item in rows if split_symbol(item)[1].endswith('USDT')]
        picked = (usdt or rows)[:count]
        return [(symbol, self.name_of(symbol)) for symbol in picked]

    def quotes(self, symbols: list[str]) -> list[dict]:
        """批量报价（只读缓存 ✓）"""
        out = []
        with self._lock:
            for symbol in symbols or []:
                item = self._rows.get(str(symbol))
                if item is not None:
                    out.append(dict(item))
                elif split_symbol(str(symbol))[1]:
                    self._extra_at[str(symbol)] = time.monotonic()
                    self._wake.set()
        return out

    def spec(self, symbol: str) -> SimpleNamespace | None:
        """单个合约的「天勤 Quote 形状」（预览气泡 / 下单框用 ✓）"""
        symbol = str(symbol or '')
        with self._lock:
            item = self._rows.get(symbol)
            raw = self._raw.get(symbol) or {}
            name = self.name_of(symbol)
        if item is None and not raw:
            if split_symbol(symbol)[1]:
                with self._lock:
                    self._extra_at[symbol] = time.monotonic()
                self._wake.set()
            return None
        return SimpleNamespace(
            symbol=symbol,
            instrument_name=name or str(item.get('name') if item else ''),
            last_price=item.get('last') if item else None,
            bid_price1=item.get('bid_price1') if item else None,
            ask_price1=item.get('ask_price1') if item else None,
            bid_volume1=item.get('bid_volume1') if item else None,
            ask_volume1=item.get('ask_volume1') if item else None,
            volume=item.get('volume') if item else None,
            open=item.get('open') if item else None,
            highest=item.get('high') if item else None,
            lowest=item.get('low') if item else None,
            pre_close=item.get('pre_close') if item else None,
            pre_settlement=item.get('pre_settlement') if item else None,
            upper_limit=None, lower_limit=None,
            price_tick=item.get('price_tick') if item else None,
            datetime=str(item.get('quote_time') or '') if item else '',
        )

    def klines(self, symbol: str, cycle: int, length: int = 500):
        """K 线（只读缓存；未命中 → ``None``，后台线程会补 ✓）

        ⚠ 这里**不发请求**：`_refresh_tabs` 在主线程每拍都调它，
          发请求就会卡窗（币安 REST 一次 200~800ms ✗）。
        """
        symbol = str(symbol or '')
        try:
            cycle = int(cycle or 60)
        except (TypeError, ValueError):
            cycle = 60
        try:
            length = max(1, int(length or 500))
        except (TypeError, ValueError):
            length = 500
        key = (symbol, cycle)
        with self._lock:
            if not self._offline:
                self._wanted[key] = min(length, MAX_KLINE)
                self._wanted_at[key] = time.monotonic()
            entry = self._frames.get(key)
        if entry is None:
            self._wake.set()
            return None
        frame = entry.get('frame')
        bars = int(entry.get('bars') or 0)
        if bars < min(length, MAX_KLINE):
            self._wake.set()          # 用户向左加载更多历史 → 后台全量补 ✓
        if frame is None:
            return None
        from ..feeds import transform_ohlc_frame
        return transform_ohlc_frame(
            frame.tail(length) if length < bars else frame)

    def ensure_klines(self, symbol: str, cycle: int, length: int = 500,
                      timeout: float = 6.0):
        """**同步**取 K 线（缓存没命中就等后台线程填好）✓

        `klines()` 只读缓存（主线程不能等）；MCP 工具 / 回测要「现在就有」→
        用这里：唤醒后台线程 + 轮询到 `timeout` 秒 ✓
        """
        frame = self.klines(symbol, cycle, length)
        if frame is not None and len(frame):
            return frame
        if self._closed or self._offline:
            return frame
        deadline = time.monotonic() + max(0.0, float(timeout))
        while time.monotonic() < deadline and not self._closed:
            self._wake.set()
            try:
                self._step()
            except Exception:                                    # noqa: BLE001
                ...
            frame = self.klines(symbol, cycle, length)
            if frame is not None and len(frame):
                return frame
            time.sleep(0.05)
        return frame

    # ------------------------------------------------------------ 后台
    def _loop(self) -> None:
        # ★ 先把**磁盘缓存**读进内存（几毫秒）→ 首拍就有合约清单，
        #   不必等 exchangeInfo 网络请求（慢网 / 代理不通时能差 20 秒 ✗）
        for exchange in self.exchanges_list:
            try:
                exchange.load_instruments()
            except Exception:                                # noqa: BLE001
                ...
        while not self._stop.is_set():
            try:
                self._step()
            except Exception as error:                       # noqa: BLE001
                self._status.update({'ok': False, 'error': repr(error)})
                desk_print(f'[desk] 加密行情后台异常：{error!r}')
            self._wake.wait(0.35)
            self._wake.clear()

    def _step(self) -> None:
        if self._closed:
            return
        now = time.monotonic()
        with self._lock:
            visible = set(self._visible)
            charts = set(self._charts)
            wanted = dict(self._wanted)
            # 首页自选 / 预览气泡：只保 30 秒（不做成永久订阅，省权重 ✓）
            self._extra_at = {key: stamp for key, stamp
                              in self._extra_at.items()
                              if now - stamp < 30.0}
            extras = set(self._extra_at)
            # ★ 关掉的图表：3 分钟没再调 `klines()` → 停刷新 + 丢缓存，
            #   否则越开越多 K 线任务（每 1 秒 N 个请求，权重会爆 ✗）
            stale = [key for key, stamp in self._wanted_at.items()
                     if now - stamp > 180.0]
            for key in stale:
                self._wanted.pop(key, None)
                self._wanted_at.pop(key, None)
                self._frames.pop(key, None)
        targets = visible | charts | extras
        if targets and now - self._tick_at >= self.ttl:
            self._tick_at = now
            self._refresh_tickers(targets)
        book_targets = charts | set(sorted(visible)[:BOOK_LIMIT])
        self._sync_streams(targets, book_targets)
        if book_targets and now - self._book_at >= max(2.0, self.ttl * 2):
            self._book_at = now
            self._refresh_books(book_targets)
        for (symbol, cycle), length in wanted.items():
            self._refresh_frame(symbol, cycle, length)
        # 合约清单放最后且**不阻塞**：exchangeInfo 可能 10~20 秒；
        # 它如果卡在这里，K 线 / 报价 / 盘口全都会停（用户实测 ✗）
        self._queue_instruments_refresh()

    def _exchange_of(self, prefix: str) -> CryptoExchange | None:
        for item in self.exchanges_list:
            if item.prefix == str(prefix or '').upper():
                return item
        return None

    def _queue_instruments_refresh(self) -> None:
        if self._offline:
            return
        if not any(exchange.stale() for exchange in self.exchanges_list):
            return
        thread = self._inst_thread
        if thread is not None and thread.is_alive():
            return
        self._inst_thread = threading.Thread(
            target=self._refresh_instruments,
            name='desk-crypto-instruments', daemon=True)
        self._inst_thread.start()

    def _refresh_instruments(self) -> None:
        if self._offline:
            return
        for exchange in self.exchanges_list:
            if not exchange.stale():
                continue
            try:
                items = exchange.refresh_instruments()
            except Exception as error:                       # noqa: BLE001
                self._warn('instruments',
                           f'{exchange.describe()} 合约清单失败：{error!r}')
                continue
            self._status.update({'ok': bool(items), 'updated': time.time(),
                                 'error': '' if items else
                                 f'{exchange.describe()} 空清单'})

    def _refresh_tickers(self, targets: set[str]) -> None:
        if self._offline:
            return
        grouped: dict[str, list[str]] = {}
        for symbol in targets:
            prefix, native, _market = split_symbol(symbol)
            if prefix and native:
                grouped.setdefault(prefix, []).append(symbol)
        for prefix, symbols in grouped.items():
            exchange = self._exchange_of(prefix)
            if exchange is None:
                continue
            natives = {symbol: split_symbol(symbol)[1] for symbol in symbols}
            try:
                data = exchange.fetch_tickers(list(natives.values()))
            except Exception as error:                       # noqa: BLE001
                self._status.update({'ok': False, 'error': repr(error)})
                self._warn(f'ticker:{exchange.prefix}',
                           f'{exchange.describe()} 行情失败：{error!r}')
                continue
            if not data:
                self._status.update({'ok': False,
                                     'error': f'{exchange.describe()} 无行情'})
                continue
            for symbol, native in natives.items():
                raw = data.get(native)
                if not raw:
                    continue
                self._apply_tick(symbol, raw)
            self._status['clock'] = time.strftime('%H:%M:%S')

    # ------------------------------------------------------------ WS
    def _sync_streams(self, targets: set[str],
                      book_targets: set[str]) -> None:
        """把「要看的代码」交给各所的 WS 适配器（命名 / 频道由它决定 ✓）"""
        if not self._ws_enabled or self._offline:
            return
        tickers: dict[str, set[str]] = {}
        books: dict[str, set[str]] = {}
        for symbol in targets:
            prefix, native, _market = split_symbol(symbol)
            if prefix:
                tickers.setdefault(prefix, set()).add(native)
        for symbol in book_targets:
            prefix, native, _market = split_symbol(symbol)
            if prefix:
                books.setdefault(prefix, set()).add(native)
        for prefix, natives in tickers.items():
            exchange = self._exchange_of(prefix)
            if exchange is None:
                continue
            maker = getattr(exchange, 'make_stream', None)
            if not callable(maker):
                continue
            names = exchange.stream_names(natives, books.get(prefix, set()))
            if not names:
                continue
            stream = self._streams.get(prefix)
            if stream is None:
                stream = maker(
                    lambda kind, native, payload, p=prefix:
                        self._on_stream_event(p, kind, native, payload))
                if stream is None:
                    continue
                self._streams[prefix] = stream
                stream.start()
            stream.set_streams(names)

    def _on_stream_event(self, prefix: str, kind: str, native: str,
                         payload: dict) -> None:
        """WS 推送（在 WS 线程里）→ 只更新内存缓存，不发任何请求 ✓"""
        try:
            if not native:
                return
            symbol = make_symbol(prefix, native)
            raw = {key: value for key, value in (payload or {}).items()
                   if value is not None}
            if raw:
                self._apply_tick(symbol, raw)
        except Exception as error:                           # noqa: BLE001
            self._ws_error = repr(error)

    def _apply_tick(self, symbol: str, raw: dict) -> None:
        """把一条行情并进缓存（REST 与 WS 共用 ✓）"""
        prefix, native, _market = split_symbol(symbol)
        exchange = self._exchange_of(prefix)
        if exchange is None:
            return
        with self._lock:
            merged = dict(self._raw.get(symbol) or {})
            merged.update(raw)
            self._raw[symbol] = merged
            inst = self._instrument(prefix, native)
            row = self._row_of(symbol, merged, merged, inst, exchange)
            if row is None:
                return
            self._rows[symbol] = row
            if not self.name_of(symbol):
                self.remember({symbol: row.get('name') or ''})
        self._status.update({'ok': True, 'error': '', 'updated': time.time()})

    def _refresh_books(self, targets: set[str]) -> None:
        if self._offline:
            return
        grouped: dict[str, list[str]] = {}
        for symbol in targets:
            prefix, native, _market = split_symbol(symbol)
            if prefix and native:
                grouped.setdefault(prefix, []).append(symbol)
        for prefix, symbols in grouped.items():
            exchange = self._exchange_of(prefix)
            if exchange is None:
                continue
            natives = {symbol: split_symbol(symbol)[1] for symbol in symbols}
            try:
                data = exchange.fetch_books(list(natives.values()))
            except Exception as error:                       # noqa: BLE001
                self._warn(f'book:{exchange.prefix}',
                           f'{exchange.describe()} 盘口失败：{error!r}')
                continue
            with self._lock:
                for symbol, native in natives.items():
                    raw = data.get(native)
                    if not raw:
                        continue
                    merged = dict(self._raw.get(symbol) or {})
                    merged.update(raw)
                    self._raw[symbol] = merged
                    row = self._rows.get(symbol)
                    if row is None:
                        continue
                    # 整条替换（主线程 `quotes()` 复制 dict → 不会读到半截 ✓）
                    self._rows[symbol] = {
                        **row,
                        'bid_price1': finite(raw.get('bidPrice')),
                        'bid_volume1': finite(raw.get('bidQty')),
                        'ask_price1': finite(raw.get('askPrice')),
                        'ask_volume1': finite(raw.get('askQty')),
                    }

    # ------------------------------------------------------------ 行模型
    def _instrument(self, prefix: str, native: str) -> dict:
        exchange = self._exchange_of(prefix)
        if exchange is None:
            return {}
        for item in exchange.load_instruments():
            if item.get('native') == native or item.get('symbol') == \
                    make_symbol(prefix, native):
                return item
        return {}

    def _row_of(self, symbol: str, ticker: dict, book: dict,
                inst: dict, exchange: CryptoExchange) -> dict | None:
        last = finite(ticker.get('lastPrice'))
        if last is None:
            return None
        change = finite(ticker.get('priceChange'))
        percent = finite(ticker.get('priceChangePercent'))
        pre = (last - change) if (change is not None) else None
        tick_size = finite(inst.get('tick_size')) or 0.01
        market = str(inst.get('market') or exchange.market or 'SPOT')
        name = str(inst.get('name') or self.name_of(symbol)
                   or display_name(split_symbol(symbol)[1], market))
        return _symbols.row(
            symbol=symbol,
            name=name,
            last=last,
            bid_price1=finite(book.get('bidPrice'), None),
            bid_volume1=finite(book.get('bidQty'), None),
            ask_price1=finite(book.get('askPrice'), None),
            ask_volume1=finite(book.get('askQty'), None),
            upper_limit=None, lower_limit=None,
            chg=change,
            chg_pct=percent,
            volume=finite(ticker.get('volume')),
            open=finite(ticker.get('openPrice')),
            high=finite(ticker.get('highPrice')),
            low=finite(ticker.get('lowPrice')),
            pre_close=pre, pre_settlement=pre,
            quote_time=_clock_ms(ticker.get('closeTime')),
            price_tick=tick_size,
            decimals=_symbols.decimals_from_tick(tick_size),
        )

    # ------------------------------------------------------------ K 线
    def _refresh_frame(self, symbol: str, cycle: int, length: int) -> None:
        if self._offline:
            return
        key = (symbol, cycle)
        now = time.monotonic()
        with self._lock:
            entry = self._frames.get(key)
        if entry is not None and now - float(entry.get('at') or 0) < KLINE_TTL:
            return
        prefix, native, _market = split_symbol(symbol)
        exchange = self._exchange_of(prefix)
        if exchange is None:
            return
        interval = exchange.interval_of(int(cycle))
        if int(cycle) == 30:
            self._warn('30s', '交易所没有 30 秒周期 → 已用 1 分钟（M1）代替')
        need = max(1, min(int(length or 500), MAX_KLINE))
        have = int(entry.get('bars') or 0) if entry else 0
        try:
            # 缓存够长 → 只补最后 2 根；还没有 / 用户向左加载更多 → 全量 ✓
            if have >= need and have >= 2:
                rows = exchange.fetch_klines(native, interval, 2)
                merge = True
            else:
                rows = self._fetch_paged(exchange, native, interval, need)
                merge = False
        except Exception as error:                           # noqa: BLE001
            self._warn(f'kline:{symbol}:{cycle}',
                       f'{symbol} K 线失败：{error!r}')
            return
        if not rows:
            return
        frame = self._frame_of(rows)
        if frame is None or frame.empty:
            return
        if merge and entry is not None and entry.get('frame') is not None:
            old = entry['frame']
            try:
                import pandas as pd

                frame = pd.concat([old, frame], ignore_index=True)
                frame = frame.drop_duplicates(subset=['datetime'], keep='last')
                frame = frame.sort_values('datetime').reset_index(drop=True)
            except Exception:                                # noqa: BLE001
                ...
        # ★ 增量合并只追加不截断 → 长跑后 frame 会无限增长（MAX_KLINE 只限制
        #   单次拉取长度）。裁到 MAX_KLINE 根：既止住内存增长，也不影响显示 /
        #   向左加载更多历史（需要更长时 have < need 会自动重新全量拉取 ✓）
        try:
            if len(frame) > MAX_KLINE:
                frame = frame.tail(MAX_KLINE).reset_index(drop=True)
        except Exception:                                    # noqa: BLE001
            ...
        bars = len(frame)
        with self._lock:
            self._frames[key] = {'frame': frame, 'bars': bars, 'at': now}

    @staticmethod
    def _fetch_paged(exchange: CryptoExchange, native: str, interval: str,
                     need: int) -> list:
        """往前翻页凑够 ``need`` 根（币安单次上限 1000 ✓）"""
        rows: list = []
        end_ms = 0
        page = max(1, int(getattr(exchange, 'max_klines', 1000) or 1000))
        for _ in range(12):
            want = min(page, need - len(rows))
            chunk = exchange.fetch_klines(native, interval, want, end_ms)
            if not chunk:
                break
            rows = list(chunk) + rows
            if len(rows) >= need or len(chunk) < want:
                break
            try:
                end_ms = int(chunk[0][0]) - 1
            except (IndexError, TypeError, ValueError):
                break
            if end_ms <= 0:
                break
        return rows[-need:] if len(rows) > need else rows

    def _frame_of(self, rows: list):
        try:
            import pandas as pd
        except ImportError:                                  # pragma: no cover
            return None
        data = []
        for item in rows or []:
            try:
                data.append((int(item[0]) * 1_000_000,
                             float(item[1]), float(item[2]), float(item[3]),
                             float(item[4]), float(item[5])))
            except (IndexError, TypeError, ValueError):
                continue
        if not data:
            return None
        frame = pd.DataFrame(data, columns=['datetime', 'open', 'high', 'low',
                                            'close', 'volume'])
        frame = frame.drop_duplicates(subset=['datetime'], keep='last')
        frame = frame.sort_values('datetime').reset_index(drop=True)
        return shift_timezone(frame, offset_hours=TZ_OFFSET_HOURS)

    # ------------------------------------------------------------ 其它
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
        for stream in list(self._streams.values()):
            try:
                stream.stop()
            except Exception:                                # noqa: BLE001
                ...
        self._streams.clear()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.5)
        for exchange in self.exchanges_list:
            try:
                exchange.close()
            except Exception:                                # noqa: BLE001
                ...
        self.api = None

    def fallback_indices(self, count: int = 4,
                         bases: tuple[str, ...] = ('BTC', 'ETH', 'SOL',
                                                   'BNB')) -> list[tuple[str, str]]:
        """还没拉到合约清单时的首页兜底（按第一路现货所的代码风格 ✓）"""
        for exchange in self.exchanges_list:
            if exchange.market != 'SPOT':
                continue
            return [exchange.spot_symbol(base) for base in bases[:count]]
        return []

    #: 兼容 `BaseFeed`：加密没有「合约字典」可清 ✓
    def drop_symbol(self, symbol: str) -> None:
        with self._lock:
            self._rows.pop(str(symbol or ''), None)


def _clock_ms(value, shift_hours: int = TZ_OFFSET_HOURS) -> str:
    """币安 ``closeTime``（UTC 毫秒）→ 本地 ``HH:MM:SS`` ✓"""
    number = finite(value)
    if number is None or number <= 0:
        return ''
    try:
        import datetime as _dt

        stamp = _dt.datetime.fromtimestamp(
            number / 1000.0, _dt.timezone(_dt.timedelta(hours=shift_hours)))
        return stamp.strftime('%H:%M:%S')
    except (OverflowError, OSError, ValueError):
        return ''
