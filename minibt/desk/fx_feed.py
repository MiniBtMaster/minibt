# -*- coding: utf-8 -*-
"""实时外汇 / 贵金属（**Swissquote 公开 BBO**）✓

为什么单开一路：`GlobalFeed`（Yahoo）给的是**延迟 15~30 分钟**的报价历史；
Swissquote 的公开 BBO 接口是**真实时一档买卖价**（实测 ~600–750ms / 次），
而且**无需账号 / 无 key**。所以：

* **报价** → 走这里（实时）：`FX.EURUSD` / `FX.XAUUSD` / `FX.XAGUSD` …
* **历史 K 线** → 委托给 `GlobalFeed`（Yahoo，延迟）：
  * 15 个 FX 对 → Yahoo `<PAIR>=X`（实测都有，如 `EURUSD=X`）
  * 4 个金属现货没有 Yahoo 历史 → 用**期货**代替
    （`XAUUSD→GC=F`、`XAGUSD→SI=F`、`XPTUSD→PL=F`、`XPDUSD→PA=F`），
    注意现货报价（这里）与期货历史（Yahoo）有基差，看趋势可以，别当同一序列 ✗

接口形态（实测 2026-12-25）::

    GET https://forex-data-feed.swissquote.com/public-quotes/bboquotes/
        instrument/EUR/USD
    → [{"topo": {"platform": …, "server": …},
         "spreadProfilePrices": [
            {"spreadProfile": "premium", "bid": 1.07093, "ask": 1.0711},
            {"spreadProfile": "prime",   "bid": 1.07095, "ask": 1.07109},
            {"spreadProfile": "elite",   "bid": 1.071,   "ask": 1.07103}],
         "ts": 1798149600076}, …]        # 多个 server 各一块；ts 是毫秒

取 `elite` 档（点差 0，最接近裸价）；没有就用 `prime` / 第一档。

结构与 `GlobalFeed` 一致（desk 网络铁律）：**后台 daemon 线程** `desk-fx`
跑全部 HTTP；主线程 `quotes()` / `spec()` / `klines()` 只读缓存，立即返回 ✓
"""
from __future__ import annotations

import os
import threading
import time
import urllib.parse
from types import SimpleNamespace
from typing import Any

from . import symbols as _symbols
from .feeds import BaseFeed, desk_print

#: desk 代码前缀（`FX.<PAIR>` ✓）
FX_PREFIX = 'FX'

#: Swissquote 公开 BBO 端点（无需 key）✓
BBO_URL = ('https://forex-data-feed.swissquote.com/public-quotes/bboquotes/'
           'instrument/{instrument}')

#: 报价轮询间隔（秒）—— 实测单次 ~600ms，3 秒一轮够实时且不冒犯对方 ✓
POLL_TTL = 3.0
#: 单次 HTTP 超时（秒）
REQUEST_TIMEOUT = 6.0
#: 并发拉几个品种（19 个品种一轮别串行 12 秒 ✗）
FETCH_WORKERS = 6
#: `dataGranularity` 类：报价行保留多少毫秒
STALE_MS = 60000.0

#: 品种目录：desk 代码 → Swissquote 品种 / 名称 / 最小变动 / 历史映射 ✓
INSTRUMENTS: dict[str, dict[str, Any]] = {
    # ---------------------------------------------------------------- 外汇
    'FX.EURUSD': {'instrument': 'EUR/USD', 'name': 'EUR/USD',
                  'tick': 0.0001, 'history': 'GLOBAL.EURUSD'},
    'FX.GBPUSD': {'instrument': 'GBP/USD', 'name': 'GBP/USD',
                  'tick': 0.0001, 'history': 'GLOBAL.GBPUSD'},
    'FX.USDJPY': {'instrument': 'USD/JPY', 'name': 'USD/JPY',
                  'tick': 0.01, 'history': 'GLOBAL.USDJPY'},
    'FX.USDCHF': {'instrument': 'USD/CHF', 'name': 'USD/CHF',
                  'tick': 0.0001, 'history': 'GLOBAL.USDCHF'},
    'FX.USDCAD': {'instrument': 'USD/CAD', 'name': 'USD/CAD',
                  'tick': 0.0001, 'history': 'GLOBAL.USDCAD'},
    'FX.AUDUSD': {'instrument': 'AUD/USD', 'name': 'AUD/USD',
                  'tick': 0.0001, 'history': 'GLOBAL.AUDUSD'},
    'FX.NZDUSD': {'instrument': 'NZD/USD', 'name': 'NZD/USD',
                  'tick': 0.0001, 'history': 'GLOBAL.NZDUSD'},
    'FX.USDCNH': {'instrument': 'USD/CNH', 'name': 'USD/CNH',
                  'tick': 0.0001, 'history': 'GLOBAL.USDCNH'},
    'FX.USDSGD': {'instrument': 'USD/SGD', 'name': 'USD/SGD',
                  'tick': 0.0001, 'history': 'GLOBAL.USDSGD'},
    'FX.USDHKD': {'instrument': 'USD/HKD', 'name': 'USD/HKD',
                  'tick': 0.0001, 'history': 'GLOBAL.USDHKD'},
    'FX.EURJPY': {'instrument': 'EUR/JPY', 'name': 'EUR/JPY',
                  'tick': 0.01, 'history': 'GLOBAL.EURJPY'},
    'FX.GBPJPY': {'instrument': 'GBP/JPY', 'name': 'GBP/JPY',
                  'tick': 0.01, 'history': 'GLOBAL.GBPJPY'},
    'FX.AUDJPY': {'instrument': 'AUD/JPY', 'name': 'AUD/JPY',
                  'tick': 0.01, 'history': 'GLOBAL.AUDJPY'},
    'FX.EURGBP': {'instrument': 'EUR/GBP', 'name': 'EUR/GBP',
                  'tick': 0.0001, 'history': 'GLOBAL.EURGBP'},
    'FX.EURCHF': {'instrument': 'EUR/CHF', 'name': 'EUR/CHF',
                  'tick': 0.0001, 'history': 'GLOBAL.EURCHF'},
    # ------------------------------------------------------- 贵金属（现货）
    'FX.XAUUSD': {'instrument': 'XAU/USD', 'name': 'Gold Spot',
                  'tick': 0.01, 'history': 'GLOBAL.GC'},
    'FX.XAGUSD': {'instrument': 'XAG/USD', 'name': 'Silver Spot',
                  'tick': 0.001, 'history': 'GLOBAL.SI'},
    'FX.XPTUSD': {'instrument': 'XPT/USD', 'name': 'Platinum Spot',
                  'tick': 0.01, 'history': 'GLOBAL.PL'},
    'FX.XPDUSD': {'instrument': 'XPD/USD', 'name': 'Palladium Spot',
                  'tick': 0.01, 'history': 'GLOBAL.PA'},
}

#: 首页「外汇现货（实时）」面板分组 ✓
FX_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ('外汇 · 实时', ('FX.EURUSD', 'FX.GBPUSD', 'FX.USDJPY', 'FX.USDCNH',
                    'FX.AUDUSD', 'FX.USDHKD')),
    ('贵金属 · 现货', ('FX.XAUUSD', 'FX.XAGUSD', 'FX.XPTUSD', 'FX.XPDUSD')),
)

#: 分组英文名（desk 支持中英切换 ✓）
GROUP_NAMES_EN: dict[str, str] = {
    '外汇 · 实时': 'FX (live)',
    '贵金属 · 现货': 'Metals (spot)',
}

#: 中文别名（搜索用）✓
CN_NAMES: dict[str, str] = {
    'FX.EURUSD': '欧元美元 欧元',
    'FX.GBPUSD': '英镑美元 英镑',
    'FX.USDJPY': '美元日元 日元',
    'FX.USDCHF': '美元瑞郎 瑞郎',
    'FX.USDCAD': '美元加元 加元',
    'FX.AUDUSD': '澳元美元 澳元',
    'FX.NZDUSD': '纽元美元 纽元',
    'FX.USDCNH': '美元离岸人民币 人民币 汇率',
    'FX.USDSGD': '美元新加坡元 新元',
    'FX.USDHKD': '美元港币 港币',
    'FX.EURJPY': '欧元日元',
    'FX.GBPJPY': '英镑日元',
    'FX.AUDJPY': '澳元日元',
    'FX.EURGBP': '欧元英镑',
    'FX.EURCHF': '欧元瑞郎',
    'FX.XAUUSD': '黄金 现货黄金 伦敦金 金价',
    'FX.XAGUSD': '白银 现货白银 银价',
    'FX.XPTUSD': '铂 铂金 现货铂金',
    'FX.XPDUSD': '钯 钯金 现货钯金',
}

#: 类型中文（chips / 搜索）
TYPE_LABELS: dict[str, str] = {'FX_SPOT': '外汇现货（实时）'}


def is_fx(symbol: str) -> bool:
    """是不是实时外汇/贵金属代码（`FX.*` ✓）"""
    return str(symbol or '').strip().upper().startswith(FX_PREFIX + '.')


def catalog_rows() -> list[dict[str, Any]]:
    """目录 → 搜索索引行（静态、不发网络 ✓）"""
    out = []
    for symbol, item in INSTRUMENTS.items():
        alias = str(CN_NAMES.get(symbol) or '')
        out.append({
            'symbol': symbol,
            'name': str(item.get('name') or ''),
            'exchange': 'SWISSQUOTE',
            'type': 'FX_SPOT',
            'market': 'global',
            'type_label': TYPE_LABELS.get('FX_SPOT', '外汇现货'),
            'keywords': (alias + ' ' + str(item.get('name') or '')).strip(),
        })
    return out


def _finite(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float('inf'), float('-inf')):
        return None
    return number


def pick_price(payload: Any) -> tuple[float, float, int] | None:
    """Swissquote BBO 返回 → `(bid, ask, ts_ms)`；挑 `elite` 档（点差最小）✓"""
    blocks = payload if isinstance(payload, list) else []
    for block in blocks:
        if not isinstance(block, dict):
            continue
        prices = block.get('spreadProfilePrices') or []
        picked = None
        for item in prices:
            if not isinstance(item, dict):
                continue
            bid = _finite(item.get('bid'))
            ask = _finite(item.get('ask'))
            if bid is None or ask is None or bid <= 0 or ask <= 0:
                continue
            if str(item.get('spreadProfile') or '').lower() == 'elite':
                picked = (bid, ask)
                break
            if picked is None:
                picked = (bid, ask)
        if picked is not None:
            stamp = int(_finite(block.get('ts')) or 0)
            return picked[0], picked[1], stamp
    return None


def _clock_ms(value) -> str:
    """毫秒时间戳 → 本地 `HH:MM:SS` ✓"""
    number = _finite(value)
    if number is None or number <= 0:
        return ''
    try:
        import datetime as _dt

        stamp = _dt.datetime.fromtimestamp(number / 1000.0)
        return stamp.strftime('%H:%M:%S')
    except (OverflowError, OSError, ValueError):
        return ''


def _http_json(url: str, timeout: float = REQUEST_TIMEOUT, proxy: str = ''):
    """GET → JSON（代理走 `global_market.proxy_of()`；失败抛异常）✓"""
    import json
    import urllib.request

    from .global_market import USER_AGENT, proxy_of

    address = proxy or proxy_of()
    opener = (urllib.request.build_opener(
        urllib.request.ProxyHandler({'http': address, 'https': address}))
        if address else urllib.request.build_opener())
    request = urllib.request.Request(
        url, headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'})
    with opener.open(request, timeout=float(timeout)) as response:
        return json.loads(response.read().decode('utf-8', errors='ignore'))


class FxFeed(BaseFeed):
    """实时外汇 / 贵金属（Swissquote BBO；只读 ✓）"""

    kind = 'fx'
    channel = 'fx'
    label = '外汇 / 贵金属（Swissquote 实时）'
    source_id = 'swissquote'
    #: ★ 真实时一档 BBO（不是延迟数据）✓
    live = 'realtime'
    publish_delay = ''
    #: 只有一档买卖价（没有五档盘口）✓
    has_book = False
    price_basis = ''
    supports_trade = False
    read_only_reason = 'Swissquote 只提供报价（BBO），不支持下单'
    time_shift_hours = 0
    quote_shift_hours = 0

    def __init__(self, *, offline: bool | None = None,
                 history=None, ttl: float = 0.0) -> None:
        super().__init__(None, 'fx')
        env_offline = str(os.environ.get('MINIBT_DESK_FX_OFFLINE')
                          or '').strip().lower() in ('1', 'true', 'yes', 'on')
        self._offline = env_offline if offline is None else bool(offline)
        try:
            self.poll_ttl = max(1.0, float(
                ttl or os.environ.get('MINIBT_DESK_FX_TTL') or POLL_TTL))
        except (TypeError, ValueError):
            self.poll_ttl = POLL_TTL
        #: 历史 K 线委托给谁（`GlobalFeed`；可为 None → `klines()` 返回 None）✓
        self.history = history
        self._lock = threading.RLock()
        self._rows: dict[str, dict] = {}
        self._visible: set[str] = set()
        self._charts: set[str] = set()
        self._extra_at: dict[str, float] = {}
        self._quote_at = 0.0
        self._closed = False
        self._warned: set[str] = set()
        self._fails = 0
        self._status: dict[str, Any] = {'ok': False, 'error': '',
                                        'updated': 0.0, 'rounds': 0}
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        if not self._offline:
            self._thread = threading.Thread(
                target=self._loop, name='desk-fx', daemon=True)
            self._thread.start()

    # ------------------------------------------------------------ 能力
    def available(self) -> bool:
        return not self._offline and not self._closed

    def status(self) -> dict[str, Any]:
        with self._lock:
            state = dict(self._status)
            state['rounds'] = int(state.get('rounds') or 0)
        state['fails'] = int(self._fails)
        state['instruments'] = len(INSTRUMENTS)
        return state

    def exchanges(self, ins_class: str) -> list:
        if str(ins_class or '').upper() == 'FX_SPOT':
            return [('SWISSQUOTE', 'Swissquote')]
        return []

    def set_visible(self, symbols: list[str]) -> None:
        with self._lock:
            self._visible = {str(item) for item in (symbols or [])
                             if is_fx(item)}
        self._wake.set()

    def set_charts(self, symbols: list[str]) -> None:
        with self._lock:
            self._charts = {str(item) for item in (symbols or [])
                            if is_fx(item)}
        self._wake.set()

    def warm(self) -> None:
        """预热：首页面板要的那几个先拉 ✓"""
        self._touch([symbol for _name, items in FX_GROUPS
                     for symbol in items])
        self._wake.set()

    # ------------------------------------------------------------ 清单 / 名称
    def name_of(self, symbol: str) -> str:
        item = INSTRUMENTS.get(str(symbol or ''))
        if item:
            return str(item.get('name') or '')
        return super().name_of(symbol)

    def valid_symbol(self, symbol: str) -> bool:
        return is_fx(symbol)

    def contracts(self, ins_class: str, exchange: str = '') -> list[str]:
        want = str(ins_class or '').upper()
        if want and want != 'FX_SPOT':
            return []
        return list(INSTRUMENTS)

    def contracts_local(self, ins_class: str, exchange: str = '') -> list[str]:
        return self.contracts(ins_class, exchange)

    # ------------------------------------------------------------ 报价
    def _touch(self, symbols) -> None:
        now = time.monotonic()
        with self._lock:
            for symbol in symbols or []:
                text = str(symbol or '')
                if text and is_fx(text):
                    self._extra_at[text] = now

    def quotes(self, symbols: list[str]) -> list[dict]:
        """批量报价（**只读缓存**；缺的排进后台 ✓）"""
        out: list[dict] = []
        missing: list[str] = []
        with self._lock:
            for symbol in symbols or []:
                text = str(symbol or '')
                item = self._rows.get(text)
                if item is not None:
                    out.append(dict(item))
                elif is_fx(text):
                    missing.append(text)
        if missing:
            self._touch(missing)
            self._wake.set()
        return out

    def spec(self, symbol: str):
        """单个品种的「天勤 Quote 形状」✓"""
        symbol = str(symbol or '')
        with self._lock:
            item = self._rows.get(symbol)
        if item is None:
            if is_fx(symbol):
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

    # ------------------------------------------------------------ K 线（委托 Yahoo）
    def _history_symbol(self, symbol: str) -> str:
        item = INSTRUMENTS.get(str(symbol or ''))
        return str(item.get('history') or '') if item else ''

    def _dukascopy_frame(self, symbol: str, cycle: int, length: int = 500):
        """Dukascopy 历史（**默认关**：`MINIBT_DESK_DUKA=1` 才走）✓

        逐小时抓 tick → 聚合成 K 线；抓不到 / 没开 → None（退回 Yahoo）
        """
        try:
            from . import dukascopy as _duka
        except Exception:                                        # noqa: BLE001
            return None
        if not _duka.enabled():
            return None
        item = INSTRUMENTS.get(str(symbol or '')) or {}
        instrument = str(item.get('instrument') or '').replace('/', '')
        if not instrument or instrument.upper() not in _duka.INSTRUMENT_DIGITS:
            return None
        try:
            hours = max(1, min(int(length or 60), _duka.MAX_HOURS))
            rows = _duka.klines(instrument, int(cycle), hours=hours)
        except Exception:                                        # noqa: BLE001
            return None
        if not rows:
            return None
        try:
            import pandas as pd

            frame = pd.DataFrame(rows, columns=['datetime', 'open', 'high',
                                                'low', 'close', 'volume'])
            frame['datetime'] = (frame['datetime'].astype('int64')
                                 * 10 ** 9)
            frame['symbol'] = str(symbol)
            frame['duration'] = int(cycle)
            return frame.tail(int(length or 500)).reset_index(drop=True)
        except Exception:                                        # noqa: BLE001
            return None

    def klines(self, symbol: str, cycle: int, length: int = 500):
        """K 线：**委托 `GlobalFeed`（Yahoo 历史）**；没有 history 就返回 None ✓

        `MINIBT_DESK_DUKA=1` 时先用 Dukascopy（真 tick 聚合），失败再退 Yahoo ✓
        """
        local = self._dukascopy_frame(symbol, cycle, length)
        if local is not None and len(local):
            return local
        target = self._history_symbol(symbol)
        if not target or self.history is None:
            return None
        try:
            return self.history.klines(target, cycle, length)
        except Exception:                                        # noqa: BLE001
            return None

    def ensure_klines(self, symbol: str, cycle: int, length: int = 500,
                      timeout: float = 6.0):
        """同步取 K 线（Dukascopy 开着就先试它；否则转 `GlobalFeed`）✓"""
        local = self._dukascopy_frame(symbol, cycle, length)
        if local is not None and len(local):
            return local
        target = self._history_symbol(symbol)
        if not target or self.history is None:
            return None
        try:
            return self.history.ensure_klines(target, cycle, length,
                                              timeout=timeout)
        except Exception:                                        # noqa: BLE001
            return None

    # ------------------------------------------------------------ 后台线程
    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._step()
            except Exception as error:                           # noqa: BLE001
                with self._lock:
                    self._status.update({'ok': False, 'error': repr(error)})
                desk_print(f'[desk] 外汇行情后台异常：{error!r}')
            self._wake.wait(0.5)
            self._wake.clear()

    def _step(self) -> None:
        if self._closed or self._offline:
            return
        now = time.monotonic()
        with self._lock:
            self._status['rounds'] = int(self._status.get('rounds') or 0) + 1
            self._extra_at = {key: stamp for key, stamp
                              in self._extra_at.items()
                              if now - stamp < 60.0}
            targets = sorted(set(self._visible) | set(self._charts)
                             | set(self._extra_at))
        if not targets or now - self._quote_at < self.poll_ttl:
            return
        self._quote_at = now
        self._refresh_quotes(targets)

    def _refresh_quotes(self, symbols: list[str]) -> None:
        """并发拉 Swissquote BBO（19 个品种一轮 ~1 秒）✓"""
        import concurrent.futures as _cf

        def fetch(symbol: str):
            instrument = str((INSTRUMENTS.get(symbol) or {})
                             .get('instrument') or '')
            if not instrument:
                return symbol, None, 'no-instrument'
            url = BBO_URL.format(instrument=urllib.parse.quote(instrument))
            try:
                return symbol, _http_json(url), ''
            except Exception as error:                           # noqa: BLE001
                return symbol, None, repr(error)

        rows: dict[str, dict] = {}
        errors: list[str] = []
        with _cf.ThreadPoolExecutor(max_workers=FETCH_WORKERS) as pool:
            for symbol, payload, error in pool.map(fetch, symbols):
                if error or not payload:
                    errors.append(f'{symbol}: {error or "empty"}')
                    continue
                row = self._row_of(symbol, payload)
                if row is not None:
                    rows[symbol] = row
        if rows:
            with self._lock:
                self._rows.update(rows)
                self._status.update({'ok': True, 'error': '',
                                     'updated': time.time()})
            self._fails = 0
            return
        self._fails += 1
        text = '; '.join(errors[:2]) or '无数据'
        with self._lock:
            self._status.update({'ok': False, 'error': text[:200]})
        self._warn('fx:' + (symbols[0] if symbols else ''),
                   f'Swissquote BBO 失败：{text[:120]}')

    def _row_of(self, symbol: str, payload: Any) -> dict | None:
        """Swissquote BBO → desk 报价行 ✓"""
        parsed = pick_price(payload)
        if parsed is None:
            return None
        bid, ask, stamp = parsed
        mid = (bid + ask) / 2.0
        meta = INSTRUMENTS.get(symbol) or {}
        tick = _finite(meta.get('tick')) or 0.0001
        # 昨收（用于涨跌）：优先问历史源（Yahoo 的 previousClose），没有就不给 ✓
        pre_close = None
        target = self._history_symbol(symbol)
        if target and self.history is not None:
            try:
                rows = self.history.quotes([target]) or []
                if rows:
                    pre_close = _finite(rows[0].get('pre_close'))
            except Exception:                                    # noqa: BLE001
                pre_close = None
        chg = (mid - pre_close) if pre_close else None
        chg_pct = (chg / pre_close * 100.0) if (chg is not None
                                                and pre_close) else None
        return _symbols.row(
            symbol=symbol,
            name=str(meta.get('name') or self.name_of(symbol) or symbol),
            last=mid,
            bid_price1=bid, bid_volume1=None,
            ask_price1=ask, ask_volume1=None,
            upper_limit=None, lower_limit=None,
            chg=chg, chg_pct=chg_pct,
            volume=None, open=None, high=None, low=None,
            pre_close=pre_close, pre_settlement=pre_close,
            quote_time=_clock_ms(stamp),
            price_tick=tick,
            decimals=_symbols.decimals_from_tick(tick),
            spark=None,
            # ★ 行级元数据：实时源 → 没有 delay ✓
            source='swissquote',
            delay='',
        )

    # ------------------------------------------------------------ 其它
    def drop_symbol(self, symbol: str) -> None:
        with self._lock:
            self._rows.pop(str(symbol or ''), None)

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


__all__ = ['FxFeed', 'INSTRUMENTS', 'FX_GROUPS', 'CN_NAMES', 'is_fx',
           'pick_price', 'catalog_rows', 'BBO_URL', 'FX_PREFIX']
