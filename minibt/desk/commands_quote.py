"""报价页命令（从 `app.py` 拆出的第二个域）。

包含：分类/类型/交易所筛选、合约清单加载与缓存、报价行刷新、
行模型缓存落盘、可见集合（`visible`）处理。

字段（`filter` / `visible` / `_last_rows` / `_quote_cache` 等）仍在
`Desk.__init__` 初始化；这里只放方法，通过多继承混入 `Desk`。
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, ClassVar

from . import protocol as _protocol
from . import quote_heatmap as _heatmap
from . import market_calendar as _calendar
from . import symbols as _symbols
from .app_helpers import (
    _decimals_from_tick, _indicator_split, _is_online_symbol, _is_stock)
from .feeds import (
    BaseFeed, FuturesFeed, StockFeed, looks_like_contract,
    offline_rows, pick_feed)
from .values import _book_info, _book_pair, _field_local, _num_local

if TYPE_CHECKING:
    from .app import Desk


class QuoteCommands:
    """报价页：合约清单 / 筛选 / 可见行 / 报价缓存 ✓"""

    def _remember_main_indices(self, rows: list[dict]) -> None:
        """行情页拉到「主力」时，记下**中金所前 4 个**（首页市场全景 ✓）"""
        if (self.filter.get('type') or '') != 'CONT_MAIN':
            return
        picks = [(str(row.get('symbol')), str(row.get('name') or ''))
                 for row in rows or []
                 if str(row.get('symbol') or '').upper().startswith('CFFEX.')]
        if len(picks) >= 4:
            self._main_indices = picks[:4]


    def _mark_main_rows(self, rows: list[dict]) -> list[dict]:
        """「期货-主力」列表里的行打上 `main`（前端在代码 / 名称右上角标 M）✓

        ⚠ 只加元数据，**绝不改 symbol 字符串**（改代码会让行情 / 图表订阅失效）
        """
        if (self.filter.get('type') or '') != 'CONT_MAIN':
            return rows
        out = []
        for row in rows or []:
            item = dict(row)
            item['main'] = True
            out.append(item)
        return out


    def _note_main_contracts(self, exchange: str, symbols) -> None:
        """记录某交易所当前真实主力合约（替换旧主力，避免把过期合约也标 M）"""
        clean = {str(symbol).strip() for symbol in (symbols or [])
                 if str(symbol).strip()}
        if not exchange or not clean:
            return
        mapping = getattr(self, '_main_by_exchange', None)
        if mapping is None:
            mapping = {}
            self._main_by_exchange = mapping
        mapping[str(exchange).upper()] = clean
        self._main_symbols_cache = None


    def main_contract_symbols(self) -> set[str]:
        """当前各期货交易所的主力合约（真实合约代码，天勤 query_cont_quotes ✓）

        行情报价 / 商品搜索 / 键盘精灵 / 图表左上角共用这一份集合；
        `feed.contracts('CONT_MAIN', …)` 走异步缓存，首次为空时下一拍 pump
        回来就会补上，因此空结果只缓存 0.5 秒。
        """
        now = time.monotonic()
        cache = getattr(self, '_main_symbols_cache', None)
        if isinstance(cache, tuple) and now < float(cache[0]):
            return set(cache[1])
        mapping = getattr(self, '_main_by_exchange', None)
        if mapping is None:
            mapping = {}
            self._main_by_exchange = mapping
        feeds: list[Any] = []
        for feed in [getattr(self, 'futures', None),
                     *(getattr(self, 'feeds', None) or [])]:
            if feed is None or getattr(feed, 'kind', '') not in (
                    'futures', 'ctp'):
                continue
            if any(feed is seen for seen in feeds):
                continue
            feeds.append(feed)
        for exchange, _label in (
                _symbols.DEFAULT_EXCHANGES.get('CONT_MAIN') or []):
            ex = str(exchange).upper()
            for feed in feeds:
                try:
                    if not getattr(feed, 'available', lambda: False)():
                        continue
                    getter = getattr(feed, 'contracts', None)
                    if not callable(getter):
                        continue
                    rows = [str(symbol) for symbol in (
                        getter('CONT_MAIN', ex) or []) if str(symbol).strip()]
                except Exception:                                # noqa: BLE001
                    rows = []
                if rows:
                    mapping[ex] = set(rows)
                    break
        out: set[str] = set()
        for values in mapping.values():
            out |= values
        ttl = 15.0 if out else 0.5
        self._main_symbols_cache = (now + ttl, frozenset(out))
        return out


    def _refresh_main_symbols_step(self) -> None:
        """主力合约集合变化 → 下发给前端（图表左上角 M 标记实时更新 ✓）"""
        symbols = self.main_contract_symbols()
        signature = tuple(sorted(symbols))
        last = getattr(self, '_main_symbols_sent', None)
        if signature == last:
            return
        if not signature and last is None:
            return
        self._main_symbols_sent = signature
        self.push(_protocol.patch_main_symbols(signature))


    def _quotes_blocked(self) -> bool:
        """数据请求是否处于「冷静期」（慢请求 → 先停几秒 ✓）

        实盘里给**没订阅 / 没权限**的合约取报价，tqsdk 会阻塞到超时；
        目前只在「慢请求」时生效（保留给以后的代理层用 ✓）。
        """
        seen = getattr(self, '_timeout_seen', 0)
        for feed in self.feeds:
            api = getattr(feed, 'api', None)
            timeouts = getattr(api, 'timeouts', None)
            if not timeouts:
                continue
            if len(timeouts) != seen:
                self._timeout_seen = len(timeouts)
                self._quotes_block_until = time.monotonic() + 5.0
                self.push_log(
                    f'行情取数超时：{getattr(api, "last_timeout", "")}'
                    '→ 暂停 5 秒再试', 'warning')
                return True
        return time.monotonic() < getattr(self, '_quotes_block_until', 0.0)


    def reload_rows(self) -> None:
        """按当前筛选重新加载（合约清单走缓存，首屏**分块**推送 ✓）"""
        label = ' · '.join(part for part in (
            str(self.filter.get('type') or ''),
            str(self.filter.get('exchange') or ''),
        ) if part)
        if self.no_service:
            # 离线：只摆**本地缓存**的合约（连上行情后自动换成实时数据 ✓）
            rows = self._cached_rows()
            for index, block in enumerate(_protocol.chunked(rows)):
                self.push(_protocol.patch_rows(block, replace=index == 0))
            if not rows:
                self.push(_protocol.patch_rows([], replace=True))
            self._last_rows = {str(item.get('symbol')): item for item in rows}
            self._search_pool = []
            self._rows_at = time.monotonic()
            if rows:
                self.push(_protocol.patch_status(
                    f'{label} · {len(rows)} 行（离线 · 本地缓存）'))
                self.push_log(
                    f'{label}：离线显示本地缓存的 {len(rows)} 个合约'
                    '（行情不更新，登录后自动刷新）', 'info')
            else:
                self.push(_protocol.patch_status(
                    f'{label} · 0 行（离线 · 无本地缓存）'))
                self.push_log(
                    '离线：还没有本地合约缓存 →「新建 → 登录期货 / 连接股票」'
                    '连上行情后自动加载', 'warning')
            return
        # ★ 合约清单在**主线程**拉：名称已改成小批补（不再一次
        #   `query_symbol_info` 几千个）→ 这里只剩 `query_quotes`（本地
        #   缓存，**不会卡界面**）。反过来，放到后台线程会跨线程碰 tqsdk
        #   → 主线程 `pump()` 抢锁卡死（实盘实测 ✗）
        key = (self.filter.get('type') or '',
               self.filter.get('exchange') or '')
        bust = bool(getattr(self, '_cache_bust', False))
        if (getattr(self, '_real_account', False) and not bust
                and not self._cached_rows()
                and not self._cached_rows(allow_stale=True)):
            # ★ 实盘：后台**不主动**查合约（`query_quotes` 会卡 30 秒 ✗）
            #   第一次请点「刷新」；之后再进来自动用缓存 ✓
            self.push(_protocol.patch_rows([], replace=True))
            self.push(_protocol.patch_status(
                f'{label} · 0 行（点「刷新」加载合约）'))
            self.push_log_once(f'contracts-manual-{label}',
                               f'{label}：实盘不自动查合约，请点「刷新」加载一次'
                               '（之后会缓存 ✓）', 'info')
            return
        # ★ miniqt 同款：换类型 / 交易所先秒开本地缓存，再在后台更新
        #   （合约清单每天更新一次；不能因为网络查询没回来就让页面空着 ✗）
        fresh_rows = ([] if getattr(self, '_cache_bust', False)
                      else self._cached_rows())
        # ★ 手动「刷新」也先显示过期缓存：网络查询慢 / 失败时列表不能空 ✗
        stale_rows = ([] if fresh_rows
                      else self._cached_rows(allow_stale=True))
        cached = fresh_rows or stale_rows
        if (key in self._skip_markets
                and not getattr(self, '_cache_bust', False) and not cached):
            # 这个组合之前取不到 → 直接给空表（不再请求 ✓）
            self.push(_protocol.patch_rows([], replace=True))
            self.push(_protocol.patch_status(f'{label} · 0 行（已跳过）'))
            return
        # 缓存当天有效：新鲜缓存只秒开，不再每次切筛选都发网络查询；
        # 过期 / 手动刷新 / 没有缓存才联网更新 ✓
        fresh = False
        try:
            cache_obj = self.symbol_cache()
            age_fn = getattr(cache_obj, 'age', None) if cache_obj else None
            age = age_fn(self._cache_key()) if callable(age_fn) else None
            # 老缓存对象没有 age()（测试 / 外部实现）→ 仍按命中缓存处理 ✓
            fresh = bool(fresh_rows and (age is None or age <= float(
                getattr(cache_obj, 'ttl', 0) or 0)))
        except Exception:                                    # noqa: BLE001
            fresh = False
        self._rows_from_cache = bool(cached and not fresh)
        if cached:
            for index, block in enumerate(_protocol.chunked(cached)):
                self.push(_protocol.patch_rows(block, replace=index == 0))
            self._last_rows = {str(item.get('symbol'))
                                   : item for item in cached}
            self._search_pool = []
            self._rows_at = time.monotonic()
            self.push(_protocol.patch_status(
                f'{label} · {len(cached)} 行（本地缓存 · 更新中）'))
            self._refresh_ticker(cached)
            if fresh:
                self.push(_protocol.patch_status(
                    f'{label} · {len(cached)} 行（本地缓存）'))
                return
        else:
            self.push(_protocol.patch_rows_loading(f'正在加载 {label} 合约…'))
            self.push(_protocol.patch_status(f'{label} · 加载中…'))
        self._rows_gen += 1
        gen = self._rows_gen
        self._rows_label = label
        try:
            rows = self._rows_for_filter(force=bool(cached))
            error = None
        except Exception as error_:                              # noqa: BLE001
            rows = []
            error = error_

        self._rows_result = (gen, rows, error)
        self._drain_rows_result()


    def _retry_empty_rows(self) -> None:
        """登录后 TqSdk 符号字典/异步查询还没好 → 2 秒后自动重试 ✓

        以前第一次 `CONT_MAIN · DCE` 取空就写进 `_skip_markets`，之后
        永远不再请求，只能手动点「刷新」→ 用户看到期货一直没数据 ✗。
        `_fast_call` 已保证请求不阻塞，所以这里自动重试。
        """
        at = float(getattr(self, '_empty_rows_retry_at', 0.0) or 0.0)
        if not at or time.monotonic() < at:
            return
        self._empty_rows_retry_at = 0.0
        feed = self.current_feed()
        # 只有「会异步就绪」的源才重试：期货（TqSdk 符号字典）/
        # 加密（后台线程拉 exchangeInfo ✓）；股票空表不要误刷 ✗
        if self._rows_loading or getattr(feed, 'kind', '') not in (
                'futures', 'crypto', 'ctp'):
            return
        key = (self.filter.get('type') or '',
               self.filter.get('exchange') or '')
        self._skip_markets.discard(key)
        # ★ 不要每 2 秒重置异步查询：miniqt 实测 DCE 的 query_quotes
        #   可能要 1~2 分钟才回；自动重试只读 pending，手动刷新才 force ✓
        self.reload_rows()


    def _drain_rows_result(self) -> None:
        """主线程：把后台拉回来的合约推给前端（`tick()` 里调用 ✓）"""
        result = self._rows_result
        if result is None:
            return
        self._rows_result = None
        gen, rows, error = result
        self._rows_loading = False
        label = self._rows_label or ''
        if gen != self._rows_gen:
            # 期间切过筛选 → 这份结果过期了，用最新的一次 ✓
            if self._rows_pending:
                self._rows_pending = False
                self._reload_pending = True
            return
        from_cache = bool(getattr(self, '_rows_from_cache', False))
        if error is not None or (not rows and from_cache):
            # 网络刷新失败 / 异步查询还没回来：**保留刚推的本地缓存**，
            # 不把列表清空；2 秒后再试 ✓
            self._rows_from_cache = False
            if from_cache:
                self._empty_rows_retry_at = time.monotonic() + 2.0
                self.push(_protocol.patch_status(
                    f'{label} · 本地缓存 · 行情更新中…'))
                if self._empty_rows_retry_key != label:
                    self._empty_rows_retry_key = label
                    self.push_log(f'{label}：本地缓存已显示，行情更新稍后重试…',
                                  'info')
                return
            self.push_log(f'加载合约失败（{label}）：{error!r}', 'error')
            self.push(_protocol.patch_toast(
                f'加载合约失败：{error!r}', 'error'))
            self.push(_protocol.patch_rows([], replace=True))
            self.push(_protocol.patch_status(f'{label} · 加载失败'))
        else:
            self._rows_from_cache = False
            # ★ 合约清单没变时不要重复 push `rows`：加密行情每 1.5 秒
            #   唤醒后台，若因重试 / 可见集合变化反复 reload，会整页重建 ✗
            signature = tuple(
                (str(row.get('symbol') or ''), str(row.get('name') or ''))
                for row in rows)
            if rows and signature == getattr(self, '_rows_signature', None):
                self._rows_at = time.monotonic()
                self._refresh_ticker(rows)
                return
            self._rows_signature = signature if rows else None
            chunks = _protocol.chunked(rows)
            for index, block in enumerate(chunks):
                self.push(_protocol.patch_rows(block, replace=index == 0))
            if not chunks:
                self.push(_protocol.patch_rows([], replace=True))
            self._last_rows = {str(item.get('symbol')): item for item in rows}
            self._search_pool = []      # 合约集合变了 → 搜索池重建 ✓
            self._rows_at = time.monotonic()
            self._refresh_ticker(rows)
            if (not rows and not self.offline
                    and getattr(self.current_feed(), 'kind', '') in (
                        'futures', 'crypto', 'ctp')):
                # ★ 天勤刚登录时 symbols 可能还没到 → **不要永久跳过**；
                #   2 秒后自动重试（之前会一直 0 行，只能手动刷新 ✗）
                key = (self.filter.get('type') or '',
                       self.filter.get('exchange') or '')
                self._skip_markets.discard(key)
                self._empty_rows_retry_at = time.monotonic() + 2.0
                if self._empty_rows_retry_key != str(key):
                    self._empty_rows_retry_key = str(key)
                    self.push_log(
                        f'{label}：行情源初始化中，2 秒后自动重试…', 'info')
            elif rows:
                self._skip_markets.discard(
                    (self.filter.get('type') or '',
                     self.filter.get('exchange') or ''))
                self._remember_main_indices(rows)
            if rows:
                self.push(_protocol.patch_status(
                    f'{label} · {len(rows)} 行'))
            else:
                detail = '该类型/交易所暂无合约' if not self.offline else '离线演示数据为空'
                self.push(_protocol.patch_status(
                    f'{label} · 0 行（{detail}）'))
                # 说明：上面已经写过一条「清单为空」，这里不再重复刷屏 ✓
        if self._rows_pending:
            self._rows_pending = False
            self._reload_pending = True


    def _cache_key(self) -> str:
        """当前筛选 → 缓存 key（和 `_rows_for_filter` 保持一致 ✓）

        ★ 股票未连接时 `self.stocks is None`，不能靠 `current_feed().kind`
        判断；否则会退成 `FUT:SSE`，读不到 `stock:SSE` 的本地缓存 ✗。
        这里直接看筛选类型：`STOCK` 永远用股票缓存 key ✓。
        """
        feed = self.current_feed()
        kind = 'stock' if (
            (self.filter.get('type') or '').upper() == 'STOCK'
            or (feed is not None and getattr(feed, 'kind', '') == 'stocks')
        ) else 'fut'
        if kind == 'stock':
            return 'stock:' + (self.filter.get('exchange') or '')
        return (f"{self.filter.get('type') or 'FUT'}:"
                f"{self.filter.get('exchange') or ''}")


    def _queue_missing_names(self, rows: list[dict]) -> None:
        """把没有名称的行排队（主线程小批补 ✓；缓存里名称常常是空）"""
        if getattr(self.current_feed(), 'kind', '') != 'futures':
            return
        missing = [str(item.get('symbol')) for item in rows or []
                   if item.get('symbol') and not item.get('name')
                   and '.' in str(item.get('symbol'))
                   and not str(item.get('symbol')).startswith('PYSDK_')]
        if missing:
            self._name_queue = missing[:3000]


    def _valid_rows(self, rows: list[dict]) -> list[dict]:
        """丢掉**明显属于别的交易所**的缓存行（脏缓存会让列表只剩一条 ✗）

        只对「已知交易所前缀」做校验：`CACHED.1` 这种不认识的照旧保留 ✓
        """
        exchange = (self.filter.get('exchange') or '').upper()
        if not exchange:
            return self._mark_main_rows(list(rows))
        known = _symbols.known_exchanges()
        out = []
        for item in rows or []:
            symbol = str(item.get('symbol') or '')
            if '.' not in symbol:
                # ★ 缓存里可能残留 TqSdk 异步查询的 query_id
                #   （`PYSDK_api_...`，没有交易所点号）→ 它不是合约，
                #   留着会 get_quote() 并让行情泵报不存在的 instrument ✗
                continue
            prefix = symbol.split('.')[0].upper()
            if prefix in known and prefix != exchange:
                continue          # 别的交易所的脏行 → 丢掉 ✓
            out.append(item)
        return self._mark_main_rows(out)


    def _cached_rows(self, allow_stale: bool = False) -> list[dict]:
        """本地缓存的合约（`allow_stale=True` = 过期也显示，先兜底 ✓）"""
        cache = self.symbol_cache()
        if cache is None:
            return []
        try:
            getter = getattr(cache, 'get_any' if allow_stale else 'get')
            return self._valid_rows(list(getter(self._cache_key()) or []))
        except Exception:                                        # noqa: BLE001
            return []


    def _rows_for_filter(self, force: bool = False) -> list[dict]:
        """当前筛选的合约行（缓存优先；过期 / force 才联网 ✓）"""
        feed = self.current_feed()
        key = self._cache_key()
        if self.no_service:
            return self._cached_rows(allow_stale=True)  # 离线：旧缓存也显示 ✓
        if self.offline:
            # 显式离线演示模式：保持原来的 demo 行（测试 / 无服务端展示 ✓）
            return offline_rows(60)
        if feed is None or not feed.available():
            # ★ 股票没连富途 / 期货暂时断线：**先读本地缓存**（含过期），
            #   只有缓存也没有时才退回演示数据 ✓。
            #   以前直接 offline_rows(60) → 股票页明明有 stock:SSE 缓存，
            #   却显示 SHFE.demoXX 演示数据（用户实测 ✗）。
            cached = self._cached_rows(allow_stale=True)
            if cached:
                return cached
            return offline_rows(60)
        bust = bool(getattr(self, '_cache_bust', False))
        self._cache_bust = False
        cache = self.symbol_cache()
        if cache is not None and not bust and not force:
            cached = cache.get(key)
            if cached:
                # ★ 缓存里混了别的交易所（脏数据 / 换 key 规则）→ 当作未命中 ✗
                cleaned = self._valid_rows(list(cached))
                if cleaned:
                    self._queue_missing_names(cleaned)
                    return cleaned
        rows = self._fetch_rows(feed, bust=bust)
        if cache is not None and rows:
            try:
                cache.put(key, rows)
            except Exception:                                    # noqa: BLE001
                ...
        return rows


    def _fetch_rows(self, feed, bust: bool = False) -> list[dict]:
        """联网拉一次合约清单（期货补名称；股票自带名称 ✓）"""
        if feed.kind == 'stocks':
            market = self.filter.get('exchange') or 'SSE'
            rows = feed.stock_rows(market)
            if not rows:
                from . import stocks as _stocks
                reason = getattr(_stocks, 'last_error', '') or \
                    'FutuOpenD 未返回数据（检查是否登录 / 是否有行情权限）'
                self.push_log(f'股票清单为空（{market}）：{reason}', 'warning')
                self.push(_protocol.patch_toast(
                    f'股票清单为空：{reason}', 'warning'))
            return rows
        ins_class = self.filter.get('type') or 'FUT'
        exchange = self.filter.get('exchange') or 'SHFE'
        # ★ 先读本地符号（`TqApi` 启动时已下载）；没有再退回联网接口。
        #   联网接口（`query_quotes` / `query_cont_quotes`）在实盘里可能
        #   阻塞 30 秒 → 先用手上有的，别让界面卡住 ✗
        live_contracts = False
        if isinstance(feed, FuturesFeed):
            # ① 本地符号字典（`query_quotes` 之后才有的缓存）✓
            symbols = list(feed.contracts_local(ins_class, exchange) or [])
            if not symbols:
                cached = self._cached_rows()
                if cached and not bust:
                    return cached
            # ② 都没有 → 主线程查（`expired=False` 只要未下市合约，实测 0.02s ✓）
            if not symbols:
                try:
                    symbols = list(feed.contracts(ins_class, exchange) or [])
                    live_contracts = bool(symbols)
                except Exception as error:                       # noqa: BLE001
                    self.push_log(
                        f'{ins_class}/{exchange} 取合约失败：{error!r}',
                        'warning')
                    if '超时' in str(error) or 'Timeout' in type(
                            error).__name__:
                        self.push(_protocol.patch_toast(
                            '查询合约超时（tqsdk 30 秒）→ 再点一次「刷新」'
                            '，或直接打开图表', 'warning'))
                    symbols = []
            if ins_class == 'CONT_MAIN' and live_contracts:
                self._note_main_contracts(exchange, symbols)
        else:
            symbols = feed.contracts(ins_class, exchange)
        rows = []
        missing: list[str] = []
        for symbol in symbols:
            name = feed.name_of(symbol) or self._name_of(symbol)
            if not name:
                missing.append(symbol)
            rows.append(_symbols.row(symbol=symbol, name=name))
        # ★ 名称**不再查** `query_symbol_info`（会把 tqsdk 的 ins_query
        #   通道搞乱 → 之后所有查询 30 秒超时，实盘实测 ✗）：
        #   报价里自带 `instrument_name`，行情一刷名称就补上了 ✓
        return self._mark_main_rows(rows)


    def _push_cached_quotes(self, keys) -> None:
        """先把**缓存**的报价推给前端（首屏立刻有数 ✓）"""
        rows = [self._quote_cache[str(key)] for key in keys
                if str(key) in self._quote_cache]
        if not rows:
            return
        for item in rows:
            item = dict(item)
            spark = self._spark.get(str(item.get('symbol') or ''))
            if spark:
                item['spark'] = spark
            self.push(_protocol.patch_rows_update([item]))


    def _remember_quotes(self, quotes) -> None:
        """更新缓存（最多 3000 行；由 `_save_quote_cache_step` 落盘 ✓）"""
        # ★ 行情录制（如果开着）→ 直接写 CSV，和缓存同一份数据 ✓
        try:
            recorder = getattr(self, '_recorder', None)
            if recorder is not None and recorder.running:
                recorder.capture(quotes)
        except Exception:                                    # noqa: BLE001
            ...
        for item in quotes or []:
            key = str(item.get('symbol') or '')
            if key:
                self._quote_cache[key] = dict(item)
        if len(self._quote_cache) > 3000:
            for key in list(self._quote_cache)[:500]:
                self._quote_cache.pop(key, None)
        self._quote_cache_dirty = True


    def _save_quote_cache_step(self) -> None:
        """每 30 秒最多落盘一次（写完覆盖，文件很小 ✓）"""
        if not self._quote_cache_dirty:
            return
        now = time.monotonic()
        if now - float(self._quote_cache_at) < 30.0:
            return
        self._quote_cache_at = now
        self._quote_cache_dirty = False
        try:
            os.makedirs(os.path.dirname(self.QUOTE_CACHE_FILE), exist_ok=True)
            tmp = self.QUOTE_CACHE_FILE + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as fp:
                json.dump(self._quote_cache, fp, ensure_ascii=False)
            os.replace(tmp, self.QUOTE_CACHE_FILE)
        except Exception:                                        # noqa: BLE001
            ...


    def _on_visible(self, payload) -> None:
        keys = payload.get('keys') or []
        # ★ 前端切走（离开报价页 / 换交易所）时会传空列表或 hidden=True →
        #   可见集合必须清空，否则那些股票会一直占着富途订阅额度 ✗
        if (payload or {}).get('hidden'):
            keys = []
        self.visible = [str(item) for item in keys]
        if not keys:
            pool = getattr(self, '_stock_pool', None)
            if pool is not None:
                pool.set_owner('visible', [])       # 立刻退订 ✓
        if not self._rows_at:
            self.reload_rows()
        # ★ 首屏用缓存（切过去立刻有数，不等 query_quotes ✓）
        if self.visible:
            self._push_cached_quotes(self.visible)


    def _on_quote_chart(self, payload=None) -> None:
        """行情报价「图表」视图：可见卡片迷你图数据通道 ✓"""
        from .quote_chart import get_hub
        get_hub(self).update(dict(payload or {}))

    def _on_quote_chips(self, payload=None) -> None:
        """重新下发报价页的类型 / 交易所 chips。

        报价页关闭再打开时（尤其是右上角全局搜索进入），`flush()` 只在启动
        时发过一次 chips → 新页面会没有类型 / 交易所按钮。这里按当前
        `self.filter` 重发一份 ✓
        """
        kind = str(self.filter.get('type') or 'FUT')
        self.push(_protocol.patch_categories(
            _symbols.chips(_symbols.CATEGORIES),
            self.filter.get('market') or ''))
        self.push(_protocol.patch_chips(
            _symbols.chips(_symbols.types_for(self.filter.get('market'))),
            kind))
        exchanges = self._exchanges_for(kind)
        current = str(self.filter.get('exchange') or '')
        if current not in [key for key, _label in exchanges]:
            current = exchanges[0][0] if exchanges else ''
        self.filter['exchange'] = current
        self.push(_protocol.patch_chips(
            _symbols.chips(exchanges), current, exchanges=True))


    def _on_filter(self, payload) -> None:
        kind = str(payload.get('type') or self.filter.get('type') or 'FUT')
        market = str(payload.get('market', self.filter.get('market') or ''))
        changed_market = market != (self.filter.get('market') or '')
        if changed_market:
            # 换市场 → 类型必须换成这个市场下的第一个（`CRYPTO_SPOT` 等 ✓）
            allowed = [key for key, _label in _symbols.types_for(market)]
            if kind not in allowed:
                kind = allowed[0] if allowed else kind
        changed_type = (kind != self.filter.get('type')) or changed_market
        old_exchange = str(self.filter.get('exchange') or '').upper()
        self.filter.update({'market': market, 'type': kind,
                            'exchange': str(payload.get('exchange') or ''),
                            'text': str(payload.get('text') or '')})
        if changed_market:
            self.push(_protocol.patch_chips(
                _symbols.chips(_symbols.types_for(market)), kind))
        if changed_type:
            exchanges = self._exchanges_for(kind)
            wanted = str(payload.get('exchange') or '').upper()
            keys = [key for key, _label in exchanges]
            if wanted and wanted in keys:
                self.filter['exchange'] = wanted
            else:
                self.filter['exchange'] = exchanges[0][0] if exchanges else ''
            self.push(_protocol.patch_chips(_symbols.chips(exchanges),
                                            self.filter['exchange'],
                                            exchanges=True))
        elif not self.filter['exchange']:
            exchanges = self._exchanges_for(kind)
            self.filter['exchange'] = exchanges[0][0] if exchanges else ''
        self.reload_rows()
        if getattr(self, '_heatmap_active', False):
            changed_exchange = (str(self.filter.get('exchange') or '').upper()
                                != old_exchange)
            cfg = getattr(self, '_heatmap_config', None)
            if isinstance(cfg, dict) and (changed_market or changed_type
                                          or changed_exchange):
                cfg['drill'] = []
            self._on_quote_heatmap({'enabled': True})

    # -------------------------------------------------------- 热力图
    @staticmethod
    def _heatmap_market_of(symbol: str) -> str:
        head = str(symbol or '').split('.', 1)[0].upper()
        if head in _symbols.CRYPTO_EXCHANGES:
            return 'crypto'
        if head in ('SSE', 'SZSE', 'BSE', 'HK', 'US'):
            return 'stocks'
        return 'futures'

    def _heatmap_positions(self) -> dict[str, dict]:
        """持仓信息（symbol → {qty, cost, side, profit}），缓存 10 秒 ✓"""
        now = time.monotonic()
        cached = getattr(self, '_heatmap_pos_info', None)
        if isinstance(cached, tuple) and now - float(cached[0]) < 10.0:
            return dict(cached[1])
        out: dict[str, dict] = {}
        try:
            from . import accounts as _acc
            getter = getattr(self, '_positions_for', None)
            rows = getter('') if callable(getter) else []
            for item in rows or []:
                code = str(_acc.position_symbol(item) or '')
                if not code:
                    continue
                long_vol = _acc._num(
                    _acc._field_any(item, _acc.LONG_VOLUME)) or 0.0
                short_vol = _acc._num(
                    _acc._field_any(item, _acc.SHORT_VOLUME)) or 0.0
                volume = long_vol + short_vol
                if volume <= 0:
                    volume = _acc._num(_acc._field(item, 'volume')) or 0.0
                    long_vol = volume
                if volume <= 0:
                    continue
                long_avg = _acc._num(_acc._field_any(
                    item, _acc.LONG_AVG + ('cost_price', 'avg_price', 'cost')))
                short_avg = _acc._num(_acc._field_any(
                    item, _acc.SHORT_AVG + ('cost_price', 'avg_price', 'cost')))
                notional = 0.0
                weight = 0.0
                if long_vol > 0 and long_avg:
                    notional += long_vol * long_avg
                    weight += long_vol
                if short_vol > 0 and short_avg:
                    notional += short_vol * short_avg
                    weight += short_vol
                cost = notional / weight if weight > 0 else None
                profit = (_acc._num(_acc._field_any(item, _acc.LONG_PROFIT)) or 0.0) \
                    + (_acc._num(_acc._field_any(item, _acc.SHORT_PROFIT)) or 0.0)
                entry = out.setdefault(code, {
                    'qty': 0.0, 'cost': 0.0, 'side': '多', 'profit': 0.0})
                entry['qty'] += volume
                if cost:
                    old_qty = float(entry.get('qty') or 0.0) - volume
                    old_cost = float(entry.get('cost') or 0.0)
                    total = old_qty + volume
                    entry['cost'] = ((old_cost * old_qty + cost * volume) / total
                                     if total > 0 else cost)
                entry['profit'] += profit
                if short_vol > 0 and long_vol <= 0:
                    entry['side'] = '空'
        except Exception:                                        # noqa: BLE001
            out = {}
        self._heatmap_pos_info = (now, out)
        return dict(out)

    def _heatmap_scope_symbols(self, scope: str) -> set[str] | None:
        """范围：`all` → None（不过滤）；`favorites` / `positions` ✓"""
        key = str(scope or 'all').lower()
        if key not in ('favorites', 'positions'):
            return None
        if key == 'favorites':
            try:
                from . import user_prefs as _prefs
                watch = _prefs.watch() or {}
                symbols = {str(item) for item in (watch.get('favorites') or [])}
                for group in watch.get('groups') or []:
                    symbols.update(str(item) for item
                                   in ((group or {}).get('symbols') or []))
                return symbols
            except Exception:                                    # noqa: BLE001
                return set()
        now = time.monotonic()
        cached = getattr(self, '_heatmap_pos_cache', None)
        if isinstance(cached, tuple) and now - float(cached[0]) < 15.0:
            return set(cached[1])
        symbols = set(self._heatmap_positions().keys())
        self._heatmap_pos_cache = (now, symbols)
        return symbols

    def _heatmap_filter_rows(self, rows: list[dict],
                            scope: str | None = None) -> list[dict]:
        """按当前筛选（市场/类型/交易所）+ 范围过滤行 ✓

        搜索框文字不在这里过滤：热力图保留全部方块，前端用 `query`
        高亮命中项（避免搜索结果把热力图变空 ✓）。
        """
        filt = self.filter or {}
        market = str(filt.get('market') or '').lower()
        ins_type = str(filt.get('type') or '').upper()
        exchange = str(filt.get('exchange') or '').upper()
        cfg = getattr(self, '_heatmap_config', None) or {}
        if scope is None:
            scope = str(cfg.get('scope') or 'all')
        scope_key = str(scope).lower()
        if scope_key in ('table', 'screener'):
            raw = cfg.get('symbols')
            symbols = ({str(item) for item in raw if str(item)}
                       if isinstance(raw, list) else None)
        else:
            symbols = self._heatmap_scope_symbols(scope)
        out: list[dict] = []
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            symbol = str(row.get('symbol') or '')
            if not symbol:
                continue
            owner = self._heatmap_market_of(symbol)
            # ★ 筛选器回填：范围就是筛选结果本身 → 不再套报价页当前
            #   市场 / 类型 / 交易所过滤（否则跨市场结果会被筛空 ✗）
            if scope_key != 'screener':
                if market and owner != market:
                    continue
                if ins_type == 'STOCK' and owner != 'stocks':
                    continue
                if ins_type in ('CRYPTO_SPOT', 'CRYPTO_UM', 'CRYPTO_CM') \
                        and owner != 'crypto':
                    continue
                if ins_type in ('FUT', 'CONT_MAIN', 'CONT', 'INDEX',
                                'OPTION') and owner != 'futures':
                    continue
                if exchange and _heatmap.exchange_of(symbol) != exchange:
                    continue
            if symbols is not None and symbol not in symbols:
                continue
            out.append(row)
        return out

    def _heatmap_with_scope_extra(self, rows: list[dict],
                                 fetch_missing: bool = True) -> list[dict]:
        """范围为自选/持仓时，把不在 Top1000 里的标的补进来 ✓"""
        cfg = getattr(self, '_heatmap_config', None) or {}
        scope = str(cfg.get('scope') or 'all').lower()
        if scope not in ('favorites', 'positions', 'table', 'screener'):
            return list(rows or [])
        if scope in ('table', 'screener'):
            raw = cfg.get('symbols')
            symbols = ({str(item) for item in raw if str(item)}
                       if isinstance(raw, list) else set())
        else:
            symbols = self._heatmap_scope_symbols(scope) or set()
        if not symbols:
            return list(rows or [])
        have = {str(row.get('symbol')) for row in rows or []
                if isinstance(row, dict)}
        missing = [symbol for symbol in symbols if symbol not in have]
        if not missing:
            return list(rows or [])
        out = list(rows or [])
        if scope == 'screener' and missing:
            # 筛选器结果来自全市场池（含全球目录 / 缓存）→ 先从这里补齐，
            # 避免只查报价页当前列表导致回填热力图空白 ✓
            try:
                by_symbol = {
                    str(row.get('symbol') or ''): row
                    for row in (self._screener_merged_rows() or [])
                    if isinstance(row, dict)
                    and str(row.get('symbol') or '')
                }
                still_missing: list[str] = []
                for symbol in missing:
                    found = by_symbol.get(symbol)
                    if isinstance(found, dict):
                        out.append(dict(found))
                    else:
                        still_missing.append(symbol)
                missing = still_missing
            except Exception:                                    # noqa: BLE001
                ...
        if not missing:
            return out
        cache = getattr(self, '_quote_cache', None) or {}
        last_rows = getattr(self, '_last_rows', None) or {}
        still: list[str] = []
        for symbol in missing:
            cached = None
            if isinstance(cache, dict):
                cached = cache.get(symbol)
            if not isinstance(cached, dict) and isinstance(last_rows, dict):
                cached = last_rows.get(symbol)
            if isinstance(cached, dict) and cached.get('last') is not None:
                out.append(dict(cached))
            else:
                still.append(symbol)
        if still and fetch_missing:
            try:
                out.extend(_heatmap.fetch_extra_rows(still))
            except Exception:                                    # noqa: BLE001
                ...
        return out

    def _heatmap_rows(self) -> list[dict]:
        """当前筛选范围内的报价行（缓存 + 实时可见行合并）✓"""
        merged: dict[str, dict] = {}
        for symbol, row in (getattr(self, '_quote_cache', None) or {}).items():
            if isinstance(row, dict):
                merged[str(symbol)] = dict(row)
        for symbol, row in (getattr(self, '_last_rows', None) or {}).items():
            if not isinstance(row, dict):
                continue
            base = dict(merged.get(str(symbol)) or {})
            for key, value in row.items():
                if value is not None:
                    base[key] = value
            merged[str(symbol)] = base
        return self._heatmap_filter_rows(list(merged.values()))

    def _heatmap_record_alert(self, symbol: str, name: str, tag: str,
                             chg: float, extra: str = '') -> None:
        """把热力图异动写入全局预警中心（kind=heatmap，只展示不重复检查）✓"""
        alerts = getattr(self, 'alerts', None)
        if not isinstance(alerts, list):
            return
        now = time.time()
        day_start = time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1))
        for item in alerts:
            if (str(item.get('kind') or '') == 'heatmap'
                    and str(item.get('symbol') or '') == symbol
                    and str(item.get('tag') or '') == tag
                    and float(item.get('created_at') or 0) >= day_start):
                return
        try:
            self._alert_seq = int(getattr(self, '_alert_seq', 0) or 0) + 1
        except (TypeError, ValueError):
            self._alert_seq = 1
        message = f'热力图：{name} {tag} {chg:+.2f}%'
        if extra:
            message += f'（{extra}）'
        alert = {
            'id': self._alert_seq, 'symbol': symbol, 'name': name,
            'kind': 'heatmap', 'tag': tag, 'chg_pct': round(chg, 2),
            'price': 0.0, 'cross': tag, 'action': 'none', 'qty': 1,
            'message': message,
            'fired': True, 'paused': False, 'expired': False,
            'created_at': now, 'triggered_at': now,
            'last_fired_at': now, 'page': '', 'cell': None,
            'account': '', 'repeat': False, 'repeat_interval': 0,
            'cycle': 0, 'line': False,
        }
        alerts.append(alert)
        heat = [item for item in alerts
                if str(item.get('kind') or '') == 'heatmap']
        if len(heat) > 200:
            drop = {id(item) for item in heat[:-200]}
            self.alerts = [item for item in alerts if id(item) not in drop]
        log = getattr(self, 'alert_log', None)
        if isinstance(log, list):
            log.append({'kind': 'heatmap', 'symbol': symbol,
                        'name': name, 'tag': tag, 'chg_pct': round(chg, 2),
                        'at': time.strftime('%Y-%m-%d %H:%M:%S')})
            if len(log) > 200:
                del log[:-200]
        try:
            self._save_alerts()
        except Exception:                                        # noqa: BLE001
            ...

    def _heatmap_notify_rows(self, rows: list[dict], market: str,
                            ins_type: str, move_pct: float = 7.0,
                            delta_rows: list[dict] | None = None,
                            delta_minutes: float = 0.0,
                            delta_alert_pct: float = 0.0,
                            delta_amount_ratio: float = 0.0,
                            source_market: str = 'CN',
                            quiet_minutes: float = 0.0,
                            rule_thresholds: dict[str, tuple[float, float]]
                                | None = None) -> None:
        """涨跌停 / 异动 / 区间变化提醒：同一标的同一状态每天只提醒一次 ✓

        ``move_pct <= 0`` = 关闭当日涨跌停 / 异动提醒；
        区间提醒由 ``delta_alert_pct`` / ``delta_amount_ratio`` 单独控制；
        ``quiet_minutes`` = 开盘后 / 收盘前静默区间（只影响区间提醒）✓
        """
        is_stock = (str(market or '').lower() == 'stocks'
                    or str(ins_type or '').upper() == 'STOCK')
        if not is_stock:
            return
        move_pct = float(move_pct or 0.0)
        delta_minutes = float(delta_minutes or 0.0)
        delta_alert_pct = float(delta_alert_pct or 0.0)
        delta_amount_ratio = float(delta_amount_ratio or 0.0)
        has_rules = (isinstance(rule_thresholds, dict)
                     and bool(rule_thresholds))
        has_interval = (isinstance(delta_rows, list) and delta_minutes > 0
                        and (delta_alert_pct > 0 or delta_amount_ratio > 0
                             or has_rules))
        if (has_interval and float(quiet_minutes or 0.0) > 0
                and _heatmap.market_quiet_reason(source_market,
                                                 quiet_minutes)):
            has_interval = False
        if move_pct <= 0 and not has_interval:
            return
        today = time.strftime('%Y-%m-%d')
        seen = getattr(self, '_heatmap_alert_seen', None)
        if not isinstance(seen, dict):
            seen = {}
            self._heatmap_alert_seen = seen
        if getattr(self, '_heatmap_alert_day', '') != today:
            seen.clear()
            self._heatmap_alert_day = today
        # (tag, symbol, name, chg, extra, dedupe_key)
        events: list[tuple[str, str, str, float, str, str]] = []
        if move_pct > 0:
            for row in rows or []:
                if not isinstance(row, dict):
                    continue
                symbol = str(row.get('symbol') or '')
                if not symbol:
                    continue
                flags = row.get('flags') or []
                tags: list[str] = []
                if isinstance(flags, (list, tuple)):
                    if 'limit_up' in flags:
                        tags.append('涨停')
                    if 'limit_down' in flags:
                        tags.append('跌停')
                try:
                    chg = float(row.get('chg_pct'))
                except (TypeError, ValueError):
                    chg = 0.0
                if not tags and abs(chg) >= move_pct:
                    tags.append('异动')
                for tag in tags:
                    key = f'{symbol}:{tag}'
                    if key in seen:
                        continue
                    seen[key] = True
                    events.append((tag, symbol,
                                   str(row.get('name') or symbol), chg,
                                   '', key))
        if has_interval:
            minutes_value = float(delta_minutes)
            label = (str(int(minutes_value)) if minutes_value.is_integer()
                     else f'{minutes_value:g}')
            for row in delta_rows or []:
                if not isinstance(row, dict):
                    continue
                symbol = str(row.get('symbol') or '')
                if not symbol:
                    continue
                try:
                    chg = float(row.get('chg_pct'))
                except (TypeError, ValueError):
                    chg = 0.0
                name = str(row.get('name') or symbol)
                row_pct = delta_alert_pct
                row_ratio = delta_amount_ratio
                if isinstance(rule_thresholds, dict):
                    override = rule_thresholds.get(symbol)
                    if isinstance(override, (tuple, list)) and len(override) >= 2:
                        try:
                            row_pct = float(override[0] or 0)
                            row_ratio = float(override[1] or 0)
                        except (TypeError, ValueError):
                            pass
                if row_pct > 0 and abs(chg) >= row_pct:
                    tag = f'{label}分异动'
                    key = f'{symbol}:{tag}'
                    if key not in seen:
                        seen[key] = True
                        events.append((tag, symbol, name, chg, '', key))
                if row_ratio > 0:
                    try:
                        ratio = float(row.get('interval_amount_ratio'))
                    except (TypeError, ValueError):
                        ratio = 0.0
                    if ratio >= row_ratio:
                        tag = '区间放量'
                        key = f'{symbol}:{tag}:{label}'
                        if key not in seen:
                            seen[key] = True
                            events.append((tag, symbol, name, chg,
                                           f'{ratio:.1f}倍', key))
        if not events:
            return
        counts: dict[str, int] = {}
        for tag, *_rest in events:
            counts[tag] = counts.get(tag, 0) + 1
        summary = '、'.join(f'{tag} {count}'
                           for tag, count in counts.items())
        detail = '、'.join(
            f'{name} {chg:+.2f}%' for _tag, _symbol, name, chg, *_rest
            in events[:8])
        for tag, symbol, name, chg, extra, _key in events[:40]:
            self._heatmap_record_alert(symbol, name, tag, chg, extra=extra)
        try:
            if isinstance(getattr(self, 'alerts', None), list):
                self._push_alerts()
        except Exception:                                        # noqa: BLE001
            ...
        self.push_log(f'[热力图] {summary}：{detail}', 'warning')
        self.push(_protocol.patch_toast(
            f'热力图异动：{summary}', 'warning', detail=detail))
        self.push({
            'type': 'heatmap_alerts',
            'items': [
                {'symbol': symbol, 'name': name, 'tag': tag,
                 'chg_pct': round(chg, 2),
                 'at': time.strftime('%H:%M:%S')}
                for tag, symbol, name, chg, _extra, _key in events[:40]
            ],
        })

    def _push_heatmap_patch(self, rows: list[dict], *, partial: bool = False,
                            source: str = '', error: str = '',
                            stale: bool = False, backoff: float = 0.0,
                            session: str = '') -> None:
        cfg = getattr(self, '_heatmap_config', None) or {}
        market = str(cfg.get('market') or '')
        ins_type = str(cfg.get('type') or '')
        is_stock = (str(market or '').lower() == 'stocks'
                    or str(ins_type or '').upper() == 'STOCK')
        try:
            delta_minutes = float(cfg.get('delta_minutes') or 0)
        except (TypeError, ValueError):
            delta_minutes = 0.0
        try:
            delta_alert_pct = float(cfg.get('delta_alert_pct') or 0)
        except (TypeError, ValueError):
            delta_alert_pct = 0.0
        try:
            delta_amount_ratio = float(cfg.get('delta_amount_ratio') or 0)
        except (TypeError, ValueError):
            delta_amount_ratio = 0.0
        try:
            alert_quiet = float(cfg.get('alert_quiet') or 0)
        except (TypeError, ValueError):
            alert_quiet = 0.0
        source_market = _heatmap.stock_source_market(
            str(cfg.get('exchange') or ''))
        delta_alerts_cfg: dict[str, dict[str, float]] = {}
        raw_delta_alerts = cfg.get('delta_alerts')
        if isinstance(raw_delta_alerts, dict):
            for mk in ('CN', 'HK', 'US'):
                item = raw_delta_alerts.get(mk)
                if not isinstance(item, dict):
                    continue
                try:
                    pct = max(0.0, min(20.0, float(item.get('pct') or 0)))
                except (TypeError, ValueError):
                    pct = delta_alert_pct
                try:
                    ratio = max(0.0, min(20.0,
                        float(item.get('ratio') or 0)))
                except (TypeError, ValueError):
                    ratio = delta_amount_ratio
                delta_alerts_cfg[mk] = {'pct': pct, 'ratio': ratio}
        effective_pct = delta_alert_pct
        effective_ratio = delta_amount_ratio
        if delta_alerts_cfg:
            chosen = delta_alerts_cfg.get(source_market)
            if chosen is None:
                chosen = delta_alerts_cfg.get('CN')
            if isinstance(chosen, dict):
                effective_pct = float(chosen.get('pct') or 0)
                effective_ratio = float(chosen.get('ratio') or 0)
        delta_rules_cfg: list[dict] = []
        raw_rules = cfg.get('delta_rules')
        if isinstance(raw_rules, list):
            for item in raw_rules[:50]:
                if not isinstance(item, dict):
                    continue
                scope = str(item.get('scope') or '').lower()
                if scope not in ('group', 'industry', 'bucket'):
                    continue
                key = str(item.get('key') or '').strip()
                if not key:
                    continue
                try:
                    pct = max(0.0, min(20.0, float(item.get('pct') or 0)))
                except (TypeError, ValueError):
                    pct = 0.0
                try:
                    ratio = max(0.0, min(20.0,
                        float(item.get('ratio') or 0)))
                except (TypeError, ValueError):
                    ratio = 0.0
                delta_rules_cfg.append({
                    'scope': scope, 'key': key[:80],
                    'pct': pct, 'ratio': ratio,
                })
        quiet_reason = ''
        if is_stock and session != 'closed':
            quiet_reason = _heatmap.market_quiet_reason(
                source_market, alert_quiet)
        try:
            self._heatmap_last_rows = {
                str(row.get('symbol')): dict(row)
                for row in rows or []
                if isinstance(row, dict) and str(row.get('symbol') or '')
            }
        except Exception:                                        # noqa: BLE001
            ...
        rows_for_groups = rows
        if delta_minutes > 0 and is_stock:
            rows_for_groups = _heatmap.apply_intraday_delta(
                source_market, rows, delta_minutes)
        rule_thresholds: dict[str, tuple[float, float]] = {}
        rule_meta: dict = {}
        rule_map: dict[str, dict] = {}
        if delta_rules_cfg:
            industry_rules: dict[str, tuple[float, float]] = {}
            bucket_rules: dict[str, tuple[float, float]] = {}
            group_rules_order: list[tuple[str, float, float]] = []
            for rule in delta_rules_cfg:
                pair = (float(rule.get('pct') or 0),
                        float(rule.get('ratio') or 0))
                scope = rule.get('scope')
                if scope == 'industry':
                    industry_rules[str(rule.get('key') or '')] = pair
                elif scope == 'bucket':
                    bucket_rules[str(rule.get('key') or '')] = pair
                else:
                    group_rules_order.append((
                        str(rule.get('key') or ''), pair[0], pair[1]))
            group_symbol_pair: dict[str, tuple[float, float, str]] = {}
            if group_rules_order:
                try:
                    from . import user_prefs as _prefs
                    watch = _prefs.watch() or {}
                except Exception:                                # noqa: BLE001
                    watch = {}
                group_symbols: dict[str, list[str]] = {}
                favorites = [str(symbol) for symbol in
                             (watch.get('favorites') or []) if str(symbol)]
                group_symbols['favorites'] = favorites
                group_symbols['自选'] = favorites
                for group in watch.get('groups') or []:
                    if not isinstance(group, dict):
                        continue
                    symbols = [str(symbol) for symbol in
                               (group.get('symbols') or []) if str(symbol)]
                    gid = str(group.get('id') or '').strip()
                    label = str(group.get('label') or '').strip()
                    if gid:
                        group_symbols.setdefault(gid, []).extend(symbols)
                    if label and label != gid:
                        group_symbols.setdefault(label, []).extend(symbols)
                for key, pct, ratio in group_rules_order:
                    for symbol in group_symbols.get(key, ()):
                        group_symbol_pair[symbol] = (pct, ratio, key)
            bucket_mode = ''
            if bucket_rules:
                levels = _heatmap.levels_for(
                    market, ins_type, str(cfg.get('group') or 'auto'))
                drill_cfg = [str(item)
                             for item in (cfg.get('drill') or []) if str(item)]
                bucket_mode = (levels[len(drill_cfg)]
                               if len(drill_cfg) < len(levels) else 'none')
            rule_counts = {'market': 0, 'industry': 0,
                           'bucket': 0, 'group': 0}
            hit_counts: dict[str, int] = {}
            if industry_rules or bucket_rules or group_symbol_pair:
                for row in rows_for_groups or []:
                    if not isinstance(row, dict):
                        continue
                    symbol = str(row.get('symbol') or '')
                    if not symbol:
                        continue
                    pct, ratio = effective_pct, effective_ratio
                    source = 'market'
                    source_key = ''
                    industry = str(row.get('industry') or '').strip()
                    if industry and industry in industry_rules:
                        pct, ratio = industry_rules[industry]
                        source, source_key = 'industry', industry
                    if bucket_mode and bucket_rules:
                        for gkey in _heatmap._group_keys(
                                row, market=market, ins_type=ins_type,
                                group_mode=bucket_mode):
                            if gkey in bucket_rules:
                                pct, ratio = bucket_rules[gkey]
                                source, source_key = 'bucket', gkey
                    if symbol in group_symbol_pair:
                        gpct, gratio, gkey = group_symbol_pair[symbol]
                        pct, ratio = gpct, gratio
                        source, source_key = 'group', gkey
                    rule_thresholds[symbol] = (pct, ratio)
                    rule_counts[source] = rule_counts.get(source, 0) + 1
                    if source != 'market':
                        hit_key = f'{source}:{source_key}'
                        hit_counts[hit_key] = hit_counts.get(hit_key, 0) + 1
                        if len(rule_map) < 500:
                            rule_map[symbol] = {
                                'source': source, 'key': source_key,
                                'name': source_key or '市场默认',
                                'pct': round(pct, 4),
                                'ratio': round(ratio, 4),
                            }
            else:
                rule_counts['market'] = sum(
                    1 for row in rows_for_groups or []
                    if isinstance(row, dict)
                    and str(row.get('symbol') or ''))
            for item in rule_map.values():
                src_name = str(item.get('source') or '')
                src_key = str(item.get('key') or '')
                item['count'] = (
                    int(rule_counts.get('market', 0))
                    if src_name == 'market' else
                    int(hit_counts.get(f'{src_name}:{src_key}', 0)))
            rule_meta = {
                'counts': rule_counts,
                'rules': [{
                    'scope': str(rule.get('scope') or ''),
                    'key': str(rule.get('key') or ''),
                    'pct': float(rule.get('pct') or 0),
                    'ratio': float(rule.get('ratio') or 0),
                    'count': hit_counts.get(
                        f"{rule.get('scope')}:{rule.get('key')}", 0),
                } for rule in delta_rules_cfg],
                'mapped': len(rule_map),
            }
        if session != 'closed':
            try:
                move_pct = float(cfg.get('alert_move', 7.0) or 0.0)
            except (TypeError, ValueError):
                move_pct = 7.0
            self._heatmap_notify_rows(
                rows, market, ins_type, move_pct=move_pct,
                delta_rows=(rows_for_groups
                            if delta_minutes > 0 and is_stock else None),
                delta_minutes=delta_minutes,
                delta_alert_pct=effective_pct,
                delta_amount_ratio=effective_ratio,
                source_market=source_market,
                quiet_minutes=alert_quiet,
                rule_thresholds=(rule_thresholds
                                 if rule_thresholds and is_stock else None))
        positions = self._heatmap_positions()
        drill = [str(item) for item in (cfg.get('drill') or [])
                 if str(item)]
        groups = _heatmap.build_groups(
            rows_for_groups, market=market, ins_type=ins_type,
            group_mode=str(cfg.get('group') or 'auto'),
            metric=str(cfg.get('metric') or 'amount'), drill=drill,
            positions=positions)
        levels = _heatmap.levels_for(market, ins_type,
                                    str(cfg.get('group') or 'auto'))
        shown = sum(len(group.get('items') or []) for group in groups)
        meta = {
            'metric': str(cfg.get('metric') or 'amount'),
            'group': str(cfg.get('group') or 'auto'),
            'scope': str(cfg.get('scope') or 'all'),
            'delta_minutes': delta_minutes,
            'delta_alert_pct': effective_pct,
            'delta_amount_ratio': effective_ratio,
            'delta_alerts': delta_alerts_cfg,
            'delta_rules': delta_rules_cfg,
            'delta_rule_meta': rule_meta,
            'delta_rule_map': rule_map,
            'alert_quiet': alert_quiet,
            'source_auto_switch': bool(cfg.get('source_auto_switch')),
            'drill': drill,
            'levels': levels,
            'can_drill': bool(levels) and len(drill) < len(levels) - 1,
            'updated': time.strftime('%H:%M:%S'),
            'total': len(rows_for_groups),
            'shown': shown,
            'partial': bool(partial),
            'source': str(source or ''),
            'loading': False,
            'stale': bool(stale),
            'backoff': float(backoff or 0.0),
        }
        try:
            meta['alert_move'] = float(cfg.get('alert_move', 7.0) or 0.0)
        except (TypeError, ValueError):
            meta['alert_move'] = 7.0
        if quiet_reason:
            meta['quiet'] = quiet_reason
        if session:
            meta['session'] = session
        if error:
            meta['error'] = str(error)
        if backoff:
            meta['hint'] = f'接口受限，{int(backoff + 0.5)} 秒后重试'
        try:
            meta['source_pref'] = str(cfg.get('source') or 'auto')
            meta['sources'] = _heatmap.source_health()
            if is_stock:
                meta['recommended'] = _heatmap.recommended_source(
                    source_market)
            meta['snapshots'] = _heatmap.snapshot_stats()
            em = (meta['sources'] or {}).get('eastmoney') or {}
            if (em.get('status') == 'cooldown'
                    and 'eastmoney' not in str(source or '')
                    and not meta.get('hint')):
                remain = int(float(em.get('cooldown') or 0) + 0.5)
                meta['hint'] = f'东财冷却 {remain}s，已切备用源'
        except Exception:                                        # noqa: BLE001
            ...
        self.push({'type': 'heatmap', 'groups': groups, 'meta': meta})

    def _heatmap_on_quotes(self) -> None:
        """期货 / 加密报价更新后节流重算热力图（股票走自己的快照线程）✓"""
        if not getattr(self, '_heatmap_active', False):
            return
        cfg = getattr(self, '_heatmap_config', None) or {}
        if (str(cfg.get('market') or '').lower() == 'stocks'
                or str(cfg.get('type') or '').upper() == 'STOCK'):
            return
        now = time.monotonic()
        if now - float(getattr(self, '_heatmap_push_at', 0.0) or 0.0) < 1.0:
            return
        self._heatmap_push_at = now
        self._push_heatmap_patch(self._heatmap_rows(), partial=False,
                                 source='live')

    @staticmethod
    def _rule_business_name(scope: str, key: str) -> str:
        text = str(key or '').strip()
        scope = str(scope or '').lower()
        if scope == 'industry':
            return text or '行业'
        if scope == 'bucket':
            return _heatmap.EXCHANGE_LABELS.get(
                text.upper(), text or '分组')
        if scope == 'group':
            if text in ('favorites', '自选'):
                return '自选'
            try:
                from . import user_prefs as _prefs
                watch = _prefs.watch() or {}
                for group in watch.get('groups') or []:
                    if isinstance(group, dict) and (
                            str(group.get('id') or '') == text):
                        return str(group.get('label') or text)
            except Exception:                            # noqa: BLE001
                ...
        return text or '规则'

    @staticmethod
    def _rule_threshold_text(pct: Any, ratio: Any) -> str:
        try:
            pct_value = float(pct or 0)
        except (TypeError, ValueError):
            pct_value = 0.0
        try:
            ratio_value = float(ratio or 0)
        except (TypeError, ValueError):
            ratio_value = 0.0
        parts: list[str] = []
        if pct_value > 0:
            parts.append(f'{pct_value:g}%')
        if ratio_value > 0:
            parts.append(f'放量{ratio_value:g}倍')
        return ' / '.join(parts) or '关闭'

    def _heatmap_rule_hit_counts(self, rules: list[dict]) -> dict[str, int]:
        """按当前缓存行估算规则命中数（审计 rule_items 回填用） ✓"""
        counts: dict[str, int] = {}
        if not rules:
            return counts
        cfg = getattr(self, '_heatmap_config', None) or {}
        market = str(cfg.get('market') or '')
        ins_type = str(cfg.get('type') or '')
        raw_rows = getattr(self, '_heatmap_last_rows', None) or {}
        rows = list(raw_rows.values()) if isinstance(raw_rows, dict) else []
        industry_keys = {str(rule.get('key') or '') for rule in rules
                         if str(rule.get('scope') or '') == 'industry'}
        bucket_keys = {str(rule.get('key') or '') for rule in rules
                       if str(rule.get('scope') or '') == 'bucket'}
        group_keys = [str(rule.get('key') or '') for rule in rules
                      if str(rule.get('scope') or '') == 'group']
        group_symbols: dict[str, set[str]] = {}
        if group_keys:
            try:
                from . import user_prefs as _prefs
                watch = _prefs.watch() or {}
            except Exception:                                    # noqa: BLE001
                watch = {}
            favorites = {str(symbol) for symbol in
                         (watch.get('favorites') or []) if str(symbol)}
            group_symbols['favorites'] = favorites
            group_symbols['自选'] = favorites
            for group in watch.get('groups') or []:
                if not isinstance(group, dict):
                    continue
                symbols = {str(symbol) for symbol in
                           (group.get('symbols') or []) if str(symbol)}
                gid = str(group.get('id') or '').strip()
                label = str(group.get('label') or '').strip()
                if gid:
                    group_symbols.setdefault(gid, set()).update(symbols)
                if label and label != gid:
                    group_symbols.setdefault(label, set()).update(symbols)
        bucket_mode = ''
        if bucket_keys:
            levels = _heatmap.levels_for(
                market, ins_type, str(cfg.get('group') or 'auto'))
            drill_cfg = [str(item) for item in (cfg.get('drill') or [])
                         if str(item)]
            bucket_mode = (levels[len(drill_cfg)]
                           if len(drill_cfg) < len(levels) else 'none')
        for row in rows:
            if not isinstance(row, dict):
                continue
            symbol = str(row.get('symbol') or '')
            if not symbol:
                continue
            chosen = ''
            industry = str(row.get('industry') or '').strip()
            if industry and industry in industry_keys:
                chosen = f'industry:{industry}'
            if bucket_mode and bucket_keys:
                for gkey in _heatmap._group_keys(
                        row, market=market, ins_type=ins_type,
                        group_mode=bucket_mode):
                    if gkey in bucket_keys:
                        chosen = f'bucket:{gkey}'
            for gkey in group_keys:
                if symbol in group_symbols.get(gkey, set()):
                    chosen = f'group:{gkey}'
            if chosen:
                counts[chosen] = counts.get(chosen, 0) + 1
        return counts

    def _heatmap_audit(self, kind: str, summary: str,
                       changes: Any = None, ids: Any = None,
                       extra: Any = None) -> None:
        """热力图操作审计（写入 alert_log，随触发记录一起展示 ✓）"""
        try:
            self._record_audit_event(kind, summary, changes, ids,
                                     label='热力图', extra=extra)
        except Exception:                                    # noqa: BLE001
            ...
        try:
            self._save_alerts()
        except Exception:                                    # noqa: BLE001
            ...
        try:
            self._push_alerts()
        except Exception:                                    # noqa: BLE001
            ...

    def _on_heatmap_audit(self, payload=None) -> None:
        """记录热力图前端操作审计（模板应用 / 撤销等 ✓）"""
        payload = payload or {}
        kind = str(payload.get('kind') or 'template_apply')[:40]
        summary = str(payload.get('summary') or '').strip()[:300]
        if not summary:
            return
        changes = payload.get('changes')
        if not isinstance(changes, list):
            changes = []
        extra = payload.get('extra')
        if not isinstance(extra, dict):
            extra = None
        self._heatmap_audit(kind, summary,
                            [str(item) for item in changes[:20]],
                            extra=extra)

    def _on_heatmap_sources(self, payload=None) -> None:
        """刷新行情源健康状态 / 立即探测（源状态菜单打开期间定时拉取 ✓）"""
        payload = payload or {}
        raw_market = str(payload.get('market') or 'CN').upper()
        force = bool(payload.get('probe'))
        markets = ([raw_market]
                   if raw_market in ('CN', 'HK', 'US')
                   else ['CN', 'HK', 'US'])
        market = raw_market if raw_market in ('CN', 'HK', 'US') else 'CN'
        try:
            sources = _heatmap.source_health()
        except Exception:                                    # noqa: BLE001
            sources = {}
        em = (sources or {}).get('eastmoney') or {}
        states = em.get('probe_states') if isinstance(em, dict) else {}
        due_markets = [
            mk for mk in markets
            if isinstance(states, dict) and states.get(mk) == 'due'
        ]
        probe_markets = markets if force else due_markets
        if probe_markets and not getattr(
                self, '_heatmap_probe_busy', False):
            self._heatmap_probe_busy = True
            probe_force = force

            def work() -> None:
                try:
                    for mk in probe_markets:
                        try:
                            if probe_force:
                                _heatmap.force_probe_eastmoney(mk)
                            else:
                                _heatmap.probe_eastmoney(mk)
                        except Exception:                    # noqa: BLE001
                            ...
                finally:
                    self._heatmap_probe_busy = False
                try:
                    self.push({
                        'type': 'heatmap_sources',
                        'sources': _heatmap.source_health(),
                        'recommended': _heatmap.recommended_source(
                            probe_markets[0]),
                    })
                except Exception:                            # noqa: BLE001
                    ...

            threading.Thread(target=work, daemon=True,
                             name='desk-em-probe').start()
        try:
            recommended = _heatmap.recommended_source(market)
        except Exception:                                    # noqa: BLE001
            recommended = ''
        self.push({'type': 'heatmap_sources', 'sources': sources,
                   'recommended': recommended})

    def _push_market_calendar(self, action: str = 'calendar_check',
                              payload: Any = None) -> None:
        """交易日历配置检查 / 刷新 / 本地覆盖管理 → 推 `market_calendar` 补丁 ✓"""
        payload = payload if isinstance(payload, dict) else {}
        override_result: dict[str, Any] = {}
        refreshed = False
        if action == 'calendar_override_clear':
            market = str(payload.get('market') or '').strip().upper()
            try:
                _calendar.clear_override('' if market in ('', 'ALL') else market)
                _calendar.reload()
                override_result = {'ok': True,
                                   'market': market if market else 'ALL'}
            except Exception:                                    # noqa: BLE001
                override_result = {'ok': False, 'reason': 'write-failed'}
        elif action == 'calendar_override_import':
            market = str(payload.get('market') or 'CN').strip().upper()
            section = str(payload.get('section') or 'holidays').strip().lower()
            days = payload.get('days')
            if not isinstance(days, (list, tuple)):
                text = str(payload.get('days_text')
                           or payload.get('text') or '')
                days = [item for item in re.split(r'[\s,;]+', text)
                        if item.strip()]
            try:
                if payload.get('dry_run'):
                    override_result = _calendar.preview_holiday_days(
                        market, days, section=section)
                else:
                    override_result = _calendar.import_holiday_days(
                        market, days, section=section, source='manual')
                _calendar.reload()
            except Exception:                                    # noqa: BLE001
                override_result = {'ok': False, 'reason': 'write-failed'}
        elif action == 'calendar_override_view':
            _calendar.reload()
            override_result = {'ok': True,
                               'view': _calendar.override_info()}
        if action == 'calendar_refresh':
            try:
                refreshed = bool(_heatmap.refresh_trade_calendar(force=True))
            except Exception:                                    # noqa: BLE001
                refreshed = False
            _calendar.reload()
        persisted: dict[str, Any] = {}
        try:
            calendar = _heatmap._load_trade_calendar()
        except Exception:                                        # noqa: BLE001
            calendar = None
        skip_persist = action in ('calendar_override_clear',
                                 'calendar_override_import',
                                 'calendar_override_view')
        if calendar and not skip_persist:
            dates, _first, _last = calendar
            try:
                persisted = _calendar.import_trade_calendar(dates)
            except Exception:                                    # noqa: BLE001
                persisted = {'ok': False, 'reason': 'write-failed'}
            _calendar.reload()
        status = _calendar.status()
        snapshot = _calendar.snapshot()
        if action == 'calendar_refresh':
            ok = refreshed
            message = ('已在线刷新 A 股交易日历并持久化' if refreshed
                       else '在线刷新失败（无网络或缺少 AkShare），已保留现有配置')
        elif action == 'calendar_override_clear':
            ok = bool(override_result.get('ok'))
            market = str(override_result.get('market') or '')
            target = '全部市场' if market in ('', 'ALL') else market
            message = (f'已清除 {target} 本地交易日历覆盖' if ok
                       else '清除本地覆盖失败')
            override_result = {**override_result, 'action': action}
        elif action == 'calendar_override_import':
            ok = bool(override_result.get('ok'))
            dry_run = bool(override_result.get('dry_run'))
            prefix = '预览' if dry_run else '导入'
            if ok and dry_run:
                message = (f"预览 {override_result.get('market')}"
                           f"{override_result.get('section')} 覆盖："
                           f"共 {override_result.get('days')} 天 / 新增 "
                           f"{override_result.get('new_count')} / 重合 "
                           f"{override_result.get('conflict_count')} / 内置保留 "
                           f"{override_result.get('kept_count')}")
            elif ok:
                message = (f"已导入 {override_result.get('market')}"
                           f"{override_result.get('section')} 本地覆盖 "
                           f"{override_result.get('count')} 天")
            elif override_result.get('reason') == 'bad-date':
                bad = '、'.join(str(item) for item in
                               (override_result.get('bad') or [])[:3])
                message = f'{prefix}失败：日期格式不正确（{bad}）'
            else:
                message = f'{prefix}失败：没有可用的交易日日期'
            override_result = {**override_result, 'action': action}
        elif action == 'calendar_override_view':
            ok = True
            message = '已刷新本地交易日历覆盖信息'
        else:
            ok = bool(status.get('ok', True))
            missing = status.get('missing') or []
            message = ('交易日历配置正常' if ok
                       else '配置需补充：' + '、'.join(str(item)
                                                for item in missing))
        self.push({
            'type': 'market_calendar',
            'action': action,
            'ok': ok,
            'refreshed': refreshed,
            'message': message,
            'status': status,
            'persisted': persisted,
            'override_result': override_result,
            'override': snapshot.get('override') or {},
            'holidays': snapshot.get('holidays') or {},
            'half_days': snapshot.get('half_days') or {},
            'years': snapshot.get('years') or {},
            'updated': snapshot.get('updated') or '',
        })
        try:
            self.push_log(f'[交易日历] {message}', 'info' if ok else 'warning')
        except Exception:                                        # noqa: BLE001
            ...

    def _on_quote_heatmap(self, payload=None) -> None:
        """切换 / 刷新热力图（前端 `quote_heatmap` 命令 ✓）"""
        payload = payload or {}
        action = str(payload.get('action') or '').strip().lower()
        if action in ('calendar_check', 'calendar_refresh', 'calendar_status',
                      'calendar_override_clear', 'calendar_override_import',
                      'calendar_override_view'):
            self._push_market_calendar(action, payload)
            return
        prev = getattr(self, '_heatmap_config', None) or {}
        cfg = {**prev, **payload}
        enabled = bool(cfg.get('enabled'))
        self._heatmap_active = enabled
        filt = self.filter or {}
        cfg['market'] = str(filt.get('market') or cfg.get('market') or '')
        cfg['type'] = str(filt.get('type') or cfg.get('type') or '')
        cfg['exchange'] = str(filt.get('exchange') or cfg.get('exchange') or '')
        cfg['metric'] = str(cfg.get('metric') or 'amount')
        cfg['group'] = str(cfg.get('group') or 'auto')
        cfg['scope'] = str(cfg.get('scope') or 'all')
        cfg['source'] = str(cfg.get('source') or 'auto').lower()
        if cfg['source'] not in ('auto', 'eastmoney', 'tencent', 'sina'):
            cfg['source'] = 'auto'
        try:
            cfg['delta_minutes'] = max(0.0, min(120.0,
                float(cfg.get('delta_minutes') or 0)))
        except (TypeError, ValueError):
            cfg['delta_minutes'] = 0.0
        for key_name in ('delta_alert_pct', 'delta_amount_ratio'):
            try:
                cfg[key_name] = max(0.0, min(20.0,
                    float(cfg.get(key_name) or 0)))
            except (TypeError, ValueError):
                cfg[key_name] = 0.0
        raw_delta_alerts = (payload.get('delta_alerts')
                            if 'delta_alerts' in payload
                            else (cfg.get('delta_alerts')
                                  if ('delta_alert_pct' not in payload
                                      and 'delta_amount_ratio' not in payload)
                                  else None))
        delta_alerts: dict[str, dict[str, float]] = {}
        if isinstance(raw_delta_alerts, dict):
            for mk in ('CN', 'HK', 'US'):
                item = raw_delta_alerts.get(mk)
                if not isinstance(item, dict):
                    continue
                try:
                    pct = max(0.0, min(20.0, float(item.get('pct') or 0)))
                except (TypeError, ValueError):
                    pct = cfg['delta_alert_pct']
                try:
                    ratio = max(0.0, min(20.0,
                        float(item.get('ratio') or 0)))
                except (TypeError, ValueError):
                    ratio = cfg['delta_amount_ratio']
                delta_alerts[mk] = {'pct': pct, 'ratio': ratio}
        for mk in ('CN', 'HK', 'US'):
            if mk not in delta_alerts:
                delta_alerts[mk] = {
                    'pct': cfg['delta_alert_pct'],
                    'ratio': cfg['delta_amount_ratio'],
                }
        cfg['delta_alerts'] = delta_alerts
        raw_rules = (payload.get('delta_rules')
                     if 'delta_rules' in payload
                     else cfg.get('delta_rules'))
        delta_rules: list[dict] = []
        if isinstance(raw_rules, list):
            for item in raw_rules[:50]:
                if not isinstance(item, dict):
                    continue
                scope = str(item.get('scope') or '').lower()
                if scope not in ('group', 'industry', 'bucket'):
                    continue
                key = str(item.get('key') or '').strip()
                if not key:
                    continue
                try:
                    pct = max(0.0, min(20.0, float(item.get('pct') or 0)))
                except (TypeError, ValueError):
                    pct = 0.0
                try:
                    ratio = max(0.0, min(20.0,
                        float(item.get('ratio') or 0)))
                except (TypeError, ValueError):
                    ratio = 0.0
                delta_rules.append({
                    'scope': scope, 'key': key[:80],
                    'pct': pct, 'ratio': ratio,
                })
        cfg['delta_rules'] = delta_rules
        prev_rules = [item for item in (prev.get('delta_rules') or [])
                      if isinstance(item, dict)]
        if 'delta_rules' in payload and prev_rules != delta_rules:
            prev_map = {
                (str(item.get('scope') or ''),
                 str(item.get('key') or '')):
                (round(float(item.get('pct') or 0), 4),
                 round(float(item.get('ratio') or 0), 4))
                for item in prev_rules
            }
            new_map = {
                (item['scope'], item['key']):
                (round(float(item['pct']), 4),
                 round(float(item['ratio']), 4))
                for item in delta_rules
            }
            added = [key for key in new_map if key not in prev_map]
            removed = [key for key in prev_map if key not in new_map]
            modified = [key for key in new_map
                        if key in prev_map
                        and new_map[key] != prev_map[key]]
            scope_labels = {
                'industry': '行业', 'bucket': '分组', 'group': '自选',
            }
            changes: list[str] = []
            rule_items: list[dict] = []

            def add_rule_change(action: str, rule_scope: str,
                                rule_key: str) -> None:
                name = self._rule_business_name(rule_scope, rule_key)
                label = scope_labels.get(rule_scope, rule_scope or '规则')
                old_pair = prev_map.get((rule_scope, rule_key))
                new_pair = new_map.get((rule_scope, rule_key))
                old_text = (self._rule_threshold_text(*old_pair)
                            if old_pair else '')
                new_text = (self._rule_threshold_text(*new_pair)
                            if new_pair else '')
                if action == 'add':
                    changes.append(f'新增 {label} {name}（{new_text}）')
                elif action == 'modify':
                    changes.append(
                        f'修改 {label} {name}（{old_text} → {new_text}）')
                else:
                    changes.append(
                        f'删除 {label} {name}（原 {old_text}）')
                pair = new_pair or old_pair or (0.0, 0.0)
                old = old_pair or (0.0, 0.0)
                rule_items.append({
                    'action': action, 'scope': rule_scope,
                    'key': rule_key, 'name': name,
                    'pct': pair[0], 'ratio': pair[1],
                    'old_pct': old[0], 'old_ratio': old[1],
                })

            for rule_scope, rule_key in added:
                add_rule_change('add', rule_scope, rule_key)
            for rule_scope, rule_key in modified:
                add_rule_change('modify', rule_scope, rule_key)
            for rule_scope, rule_key in removed:
                add_rule_change('remove', rule_scope, rule_key)
            hit_counts = self._heatmap_rule_hit_counts(delta_rules)
            for item in rule_items:
                item['count'] = int(hit_counts.get(
                    f"{item.get('scope')}:{item.get('key')}", 0))
            self._heatmap_audit(
                'rule_edit',
                f'区间规则更新：共 {len(delta_rules)} 条'
                f'（新增 {len(added)} / 修改 {len(modified)}'
                f' / 删除 {len(removed)}）',
                changes[:10],
                extra={'rule_items': rule_items[:20]})
        if 'source_auto_switch' in payload:
            cfg['source_auto_switch'] = bool(payload.get('source_auto_switch'))
        elif not isinstance(cfg.get('source_auto_switch'), bool):
            cfg['source_auto_switch'] = False
        prev_auto_switch = bool(prev.get('source_auto_switch'))
        try:
            cfg['alert_quiet'] = max(0.0, min(60.0,
                float(cfg.get('alert_quiet') or 0)))
        except (TypeError, ValueError):
            cfg['alert_quiet'] = 0.0
        try:
            cfg['alert_move'] = max(0.0, min(50.0,
                float(cfg.get('alert_move', 7.0) if cfg.get('alert_move') is not None
                      else 7.0)))
        except (TypeError, ValueError):
            cfg['alert_move'] = 7.0
        if isinstance(payload.get('drill'), (list, tuple)):
            cfg['drill'] = [str(item) for item in payload.get('drill')
                            if str(item).strip()]
        elif not isinstance(cfg.get('drill'), list):
            cfg['drill'] = []
        if isinstance(payload.get('symbols'), (list, tuple)):
            cfg['symbols'] = [str(item) for item in payload.get('symbols')[:3000]
                              if str(item)]
        elif not isinstance(cfg.get('symbols'), list):
            cfg['symbols'] = []
        self._heatmap_config = cfg
        if bool(cfg.get('source_auto_switch')) != prev_auto_switch:
            try:
                self._heatmap_stock_cache = {}
            except Exception:                                    # noqa: BLE001
                ...
        if payload.get('reset_cooldown'):
            try:
                _heatmap.reset_source_cooldown(
                    str(payload.get('reset_market') or ''))
                self._heatmap_stock_cache = {}
            except Exception:                                    # noqa: BLE001
                ...
        for transient in ('reset_cooldown', 'reset_market', 'snapshot_clear',
                          'snapshot_prune', 'snapshot_keep_minutes'):
            cfg.pop(transient, None)
        if payload.get('snapshot_clear') or payload.get('snapshot_prune'):
            try:
                if payload.get('snapshot_clear'):
                    stats = _heatmap.clear_snapshots()
                    self.push(_protocol.patch_toast(
                        '已清空热力图快照', 'success'))
                    self._heatmap_audit(
                        'snapshot_clear',
                        '清空热力图快照'
                        f"（当前 {(stats or {}).get('total_text') or '0B'}）")
                else:
                    keep = float(payload.get('snapshot_keep_minutes') or 10)
                    stats = _heatmap.prune_snapshots(keep)
                    removed = int((stats or {}).get('removed') or 0)
                    self.push(_protocol.patch_toast(
                        f'已清理 {removed} 条旧快照', 'success'))
                    self._heatmap_audit(
                        'snapshot_prune',
                        f'清理旧快照：移除 {removed} 条',
                        [f'保留 {int(keep)} 分钟',
                         f"当前 {(stats or {}).get('total_text') or '0B'}"])
                self.push_log(
                    f"[热力图] 快照清理完成：{(stats or {}).get('total_text') or '0B'}",
                    'info')
            except Exception as error:                            # noqa: BLE001
                self.push(_protocol.patch_toast(
                    f'快照清理失败：{error}', 'warning'))
        gen = int(getattr(self, '_heatmap_gen', 0) or 0) + 1
        self._heatmap_gen = gen
        if not enabled:
            return
        is_stock = (str(cfg.get('market') or '').lower() == 'stocks'
                    or str(cfg.get('type') or '').upper() == 'STOCK')
        if not is_stock:
            rows = self._heatmap_with_scope_extra(
                self._heatmap_rows(),
                fetch_missing=str(cfg.get('scope') or '').lower()
                in ('screener', 'table'))
            self._push_heatmap_patch(rows, partial=False, source='live')
            return
        source_market = _heatmap.stock_source_market(
            str(cfg.get('exchange') or ''))
        try:
            _heatmap.schedule_trade_calendar_refresh()
        except Exception:                                        # noqa: BLE001
            ...
        cache = getattr(self, '_heatmap_stock_cache', None) or {}
        entry = cache.get(source_market) if isinstance(cache, dict) else None
        if isinstance(entry, dict) and entry.get('rows'):
            self._push_heatmap_patch(
                self._heatmap_filter_rows(
                    self._heatmap_with_scope_extra(list(entry['rows']),
                                                  fetch_missing=False)),
                partial=True, source=str(entry.get('source') or ''),
                session='open' if _heatmap.market_is_open(source_market)
                else 'closed')
        else:
            self.push({'type': 'heatmap', 'groups': [], 'meta': {
                'metric': cfg['metric'], 'group': cfg['group'],
                'scope': cfg.get('scope') or 'all',
                'drill': list(cfg.get('drill') or []),
                'updated': time.strftime('%H:%M:%S'), 'total': 0,
                'shown': 0, 'partial': True, 'source': '',
                'loading': True}})

        def work() -> None:
            import time as _time
            while (getattr(self, '_heatmap_gen', 0) == gen
                   and getattr(self, '_heatmap_active', False)):
                cfg_now = getattr(self, '_heatmap_config', None) or {}
                market_now = _heatmap.stock_source_market(
                    str(cfg_now.get('exchange') or ''))
                is_open = _heatmap.market_is_open(market_now)
                rows, source, info = _heatmap.stock_rows_cached(
                    self, market_now, ttl=10.0 if is_open else 300.0,
                    prefer=str(cfg_now.get('source') or 'auto'),
                    auto_switch=bool(cfg_now.get('source_auto_switch')))
                if getattr(self, '_heatmap_gen', 0) != gen:
                    return
                stale = bool(info.get('stale'))
                backoff = float(info.get('backoff') or 0.0)
                session = 'open' if is_open else 'closed'
                if rows:
                    self._push_heatmap_patch(
                        self._heatmap_filter_rows(
                            self._heatmap_with_scope_extra(rows)),
                        partial=True, source=source,
                        stale=stale, backoff=backoff, session=session)
                else:
                    self._push_heatmap_patch(
                        [], partial=True, source=source or '',
                        error=source or '股票行情获取失败',
                        stale=stale, backoff=backoff, session=session)
                ticks = 20 if is_open else 120
                for _ in range(ticks):
                    if (getattr(self, '_heatmap_gen', 0) != gen
                            or not getattr(self, '_heatmap_active', False)):
                        return
                    _time.sleep(0.5)

        threading.Thread(target=work, daemon=True,
                         name='desk-heatmap-stocks').start()

    # -------------------------------------------------------- 指标

    COMMANDS: ClassVar[dict[str, str]] = {
        'visible': '_on_visible',
        'filter': '_on_filter',
        'quote_chips': '_on_quote_chips',
        'quote_heatmap': '_on_quote_heatmap',
        'heatmap_sources': '_on_heatmap_sources',
        'heatmap_audit': '_on_heatmap_audit',
        'quote_chart': '_on_quote_chart',
    }

    def book_payload(self, symbol: str, feed=None,
                     ticks: bool = True, levels: int | None = None) -> dict[str, Any]:
        """5 档买卖 + 12 个字段 + 分笔（股票只有 1 档 ✓）"""
        feed = feed or pick_feed(self.feeds, symbol)
        default_levels = 1 if _is_stock(symbol) else 5
        try:
            requested = int(levels or 0)
        except (TypeError, ValueError):
            requested = 0
        depth_levels = (max(1, min(10, requested)) if requested > 0
                        else default_levels)
        if _is_stock(symbol):
            depth_levels = 1
        caps: dict[str, Any] = {}
        getter = getattr(feed, 'capabilities', None)
        if callable(getter):
            try:
                caps = dict(getter() or {})
            except Exception:                                    # noqa: BLE001
                caps = {}
        book_supported = bool(caps.get('has_book', True))
        payload: dict[str, Any] = {
            'type': 'book', 'symbol': symbol, 'levels': depth_levels,
            'depth': depth_levels,
            'asks': [], 'bids': [], 'info': {}, 'ticks': [],
            'summary': {},
            'source': str(caps.get('source') or ''),
            'delayed': bool(caps.get('delayed')),
            # ★ 该源有没有五档盘口？没有（如 Yahoo）→ 前端显示「该源不提供盘口」
            #   而不是 5 行空表 ✗
            'book_supported': book_supported,
            # ★ 用**该合约所属的行情源**判断能不能下单，不能用报价页当前的
            #   类型筛选（`api_ready()`）—— 报价页停在股票时，期货看盘页的
            #   二级报价 / 市价平仓 / 反手 / 撤单会全部变灰（用户实测 ✗）
            'trading': bool(self.trading
                            and getattr(feed, 'api', None) is not None),
        }
        if not book_supported:
            payload['note'] = (str(caps.get('label') or caps.get('source')
                                   or '该行情源')
                               + ' 不提供五档盘口（只有最新价 / 涨跌）')
            return payload
        # 自定义行情源可能没有 spec / get_position → 空面板即可（不炸 ✓）
        spec = getattr(feed, 'spec', None)
        quote = spec(symbol) if callable(spec) else None
        if quote is None:
            # 没有该合约的行情源 / spec 也要保持档位形状（股票 1 档 / 期货 5 档），
            # 避免前端把「空盘口」当成 0 行布局错位 ✓
            payload['asks'] = [_book_pair(None, None) for _ in range(depth_levels)]
            payload['bids'] = [_book_pair(None, None) for _ in range(depth_levels)]
            return payload
        # ★ 价格小数位：由合约最小变动价位（price_tick）推出来 ✓
        payload['decimals'] = _decimals_from_tick(
            _field_local(quote, 'price_tick') or _field_local(quote, 'tick'))
        payload['price_tick'] = _num_local(_field_local(quote, 'price_tick'))
        payload['volume_multiple'] = _num_local(
            _field_local(quote, 'volume_multiple')) or 1.0
        payload['margin_rate'] = _num_local(
            _field_local(quote, 'margin_rate')) or 0.0
        levels = payload['levels']

        def pair(price_key, volume_key):
            return [_book_pair(getattr(quote, price_key % index, None),
                               getattr(quote, volume_key % index, None))
                    for index in range(1, levels + 1)]

        if levels == 1:
            payload['asks'] = pair('ask_price%d', 'ask_volume%d')
            payload['bids'] = pair('bid_price%d', 'bid_volume%d')
        else:
            payload['asks'] = pair('ask_price%d', 'ask_volume%d')
            payload['bids'] = pair('bid_price%d', 'bid_volume%d')
        payload['info'] = _book_info(quote)
        # ★ 每格买卖盘只需要买一/卖一 + 点差 → 不算分笔（`get_tick_serial`
        #   在大连接上是**同步阻塞**的，多格 × 每拍会把界面拖死 ✗）
        try:
            from . import orderflow as _orderflow
            payload['summary'] = _orderflow.book_summary(
                payload['asks'], payload['bids'])
        except Exception:                                        # noqa: BLE001
            payload['summary'] = {}
        if ticks:
            payload['ticks'] = self._book_ticks(feed, symbol)
            summary = payload.get('summary')
            if isinstance(summary, dict) and payload['ticks']:
                delta = 0.0
                known = 0
                for row in payload['ticks'] or []:
                    direction = str(row.get('direction') or '')
                    volume = _num_local(row.get('volume')) or 0.0
                    if '买' in direction or direction.lower() == 'buy':
                        delta += volume
                        known += 1
                    elif '卖' in direction or direction.lower() == 'sell':
                        delta -= volume
                        known += 1
                if known:
                    summary['tick_delta'] = round(delta, 6)
        try:
            self._record_book(symbol, payload.get('asks') or [],
                              payload.get('bids') or [])
        except Exception:                                        # noqa: BLE001
            ...
        return payload

    def _cached_spark_frame(self, symbol: str):
        """已打开图表里的最新 K 线帧（spark 优先复用，免得再碰 tqsdk）✓"""
        symbol = str(symbol or '')
        if not symbol:
            return None
        try:
            info = (getattr(self, 'tabs', None) or {}).get(symbol)
            if isinstance(info, dict):
                record = info.get('_last_frame')
                if isinstance(record, (tuple, list)) and len(record) >= 3:
                    frame = record[2]
                    if frame is not None and len(frame):
                        return frame
            stores = []
            for info in (getattr(self, 'tabs', None) or {}).values():
                if isinstance(info, dict):
                    stores.append(info)
            for page, info in (getattr(self, '_page_infos', None)
                               or {}).items():
                if isinstance(info, dict):
                    stores.append(info)
            for info in stores:
                layout = info.get('layout') or {}
                cells = list(layout.get('cells') or [])
                for index, cell in enumerate(cells):
                    if not isinstance(cell, dict):
                        continue
                    if str(cell.get('symbol') or '') != symbol:
                        continue
                    record = (info.get('_cell_frames') or {}).get(index)
                    if isinstance(record, (tuple, list)) and len(record) >= 3:
                        frame = record[2]
                        if frame is not None and len(frame):
                            return frame
                for record in (info.get('_cell_frames') or {}).values():
                    if isinstance(record, (tuple, list)) and len(record) >= 3 \
                            and str(record[0] or '') == symbol:
                        frame = record[2]
                        if frame is not None and len(frame):
                            return frame
        except Exception:                                    # noqa: BLE001
            return None
        return None

    def spark_values(self, symbol: str, points: int = 40,
                     ttl: float = None, allow_network: bool = True) -> list:
        """走势 spark：最近 ``points`` 个 **1 分钟**收盘（缓存 ``SPARK_TTL`` ✓）

        ★ 2026-11-22：以前缓存**永不过期**（`if cached: return cached`）→
        报价页那条迷你走势一直画第一次的样子（用户："不会自动更新" ✗）。
        现在缓存 30 秒过期，过期就重取（`ttl=0` 可强制刷新 ✓）
        """
        limit = self.SPARK_TTL if ttl is None else float(ttl)
        cached = self._spark.get(symbol)
        fresh = (time.monotonic()
                 - float(self._spark_ts.get(symbol) or 0.0) < limit)
        if cached and fresh:
            return cached
        # 取过但没数据（停牌 / 没权限）→ 2 分钟内不再重试 ✓
        miss = self.__dict__.setdefault('_spark_miss', {})
        if time.monotonic() - float(miss.get(symbol) or 0) < 120:
            return []
        feed = pick_feed(self.feeds, symbol)
        if feed is None or not feed.available():
            return []
        # ★ 股票：优先用**已订阅的缓存帧**（`stock_api._frames`），不额外请求
        #   —— 以前股票直接 `return`，行情页那列永远是空的（用户反馈 ✗）
        cached_frame = self._cached_spark_frame(symbol)
        if getattr(feed, 'kind', '') == 'stocks' and _is_stock(symbol):
            frames = getattr(feed.api, '_frames', None) or {}
            from .stocks import to_futu_code as _to_code
            code = _to_code(symbol)
            # ⚠ 不能用 `a or b`：DataFrame 的 bool 会抛
            #   "truth value of a DataFrame is ambiguous" ✗
            frame = frames.get((code, 60))
            for period in (300, 900, 1800, 86400):
                if frame is not None and len(frame):
                    break
                frame = frames.get((code, period))
            if (frame is None or not len(frame)) and cached_frame is not None:
                frame = cached_frame
            if frame is None or not len(frame):
                # 缓存里没有 → 走**历史额度**拉日线（不占 100 个订阅额度 ✓）
                #   周期行情刷新（`_refresh_sparks`）允许关掉网络，避免主线程阻塞 ✓
                getter = (getattr(getattr(feed, 'api', None),
                                  'history_bars', None)
                          if allow_network else None)
                if callable(getter):
                    try:
                        frame = getter(symbol, 86400, 120)
                    except Exception:                            # noqa: BLE001
                        frame = None
                    if frame is None or not len(frame):
                        miss[symbol] = time.monotonic()
            # ⚠ 不再为了 spark 去订阅 K 线：富途正股**订阅额度只有 100**，
            #   每只股票拉一次日线会瞬间把额度用光（用户实测：浏览列表时
            #   `订阅额度不足 100/100` 刷屏 ✗）→ 只用**已订阅的缓存帧** ✓
        else:
            if cached_frame is not None:
                frame = cached_frame
            elif allow_network:
                frame = feed.klines(symbol, 60, 120)
            else:
                frame = None
        closes: list = []
        try:
            if frame is not None and len(frame):
                closes = [float(value) for value in
                          frame['close'].tail(120).tolist()
                          if value == value]
        except Exception:                                        # noqa: BLE001
            closes = []
        if len(closes) > points:      # 等间隔抽稀（末位对齐最新一根 ✓）
            step = len(closes) / float(points)
            closes = [closes[min(int(index * step), len(closes) - 1)]
                      for index in range(points - 1)] + [closes[-1]]
        if closes:
            self._spark[symbol] = closes
            self._spark_ts[symbol] = time.monotonic()
        return closes

    def _refresh_ticker(self, rows: list[dict], limit: int = 12) -> None:
        """底部播放条（Ticker-Tape）：按成交量取前 N ✓

        ⚠ 合约清单里的行**没有** `last` / `chg_pct`（那是报价才有的）——
        直接用它们会导致播放条只显示名字（用户实测 ✗）。
        这里把 ``self._last_rows``（最新报价）合并进来，价格 / 涨跌幅就有了 ✓
        """
        if not rows:
            return
        self._ticker_source = list(rows)      # 开关切换时重推用 ✓
        # 记一下「代码 → 中文名」（报价行可能没有名字 ✓）
        names = getattr(self, '_ticker_names', None)
        if names is None:
            names = self._ticker_names = {}
        for row in rows:
            symbol = str(row.get('symbol') or '')
            if symbol and str(row.get('name') or '').strip():
                names[symbol] = str(row['name'])
        merged = []
        for row in rows:
            symbol = str(row.get('symbol') or '')
            latest = self._last_rows.get(symbol) or {}
            item = dict(row)
            for key in ('last', 'chg', 'chg_pct', 'volume', 'decimals'):
                if latest.get(key) is not None:
                    item[key] = latest[key]
            # 报价行里的 name 可能是空 / 就是代码 → 保留清单里的中文名 ✓
            if not str(item.get('name') or '').strip() or item.get('name') == item.get('symbol'):
                item['name'] = (row.get('name')
                                or names.get(str(item.get('symbol') or ''))
                                or '')
            merged.append(item)
        if self._ticker_only_quoted():
            merged = [item for item in merged
                      if item.get('last') is not None]
        if not merged:
            return
        ranked = sorted(merged, key=lambda item: -(item.get('volume') or 0.0))
        # ★ 播放条顺序必须**稳定**：以前每秒按成交量重排，前端 `setData`
        #   发现 symbol 顺序变了就整条重建 → CSS 动画从起点重播，看起来卡顿 ✗
        #   这里按“首次出现顺序”固定；只有新代码加入 / 旧代码消失才改顺序。
        all_symbols = [str(item.get('symbol') or '') for item in ranked
                       if item.get('symbol')]
        previous = list(getattr(self, '_ticker_order', []) or [])
        if previous:
            old = {symbol: index for index, symbol in enumerate(previous)}
            ranked.sort(key=lambda item: old.get(
                str(item.get('symbol') or ''), len(old)))
            now = set(all_symbols)
            self._ticker_order = ([symbol for symbol in previous
                                   if symbol in now]
                                  + [symbol for symbol in all_symbols
                                     if symbol not in old])
        else:
            self._ticker_order = all_symbols
        ranked = ranked[:limit]
        items = [{'symbol': str(item.get('symbol') or ''),
                  'name': str(item.get('name') or ''),
                  'last': item.get('last'),
                  'chg': item.get('chg'),
                  'chg_pct': item.get('chg_pct'),
                  'decimals': item.get('decimals')}
                 for item in ranked if item.get('symbol')]
        if items:
            self.push(_protocol.patch_ticker(items))

    def _refresh_sparks(self) -> None:
        """给**可见行**补「走势」spark（每 5 秒 ≤12 只，避免一次拉爆 ✓）

        期货：拉 120 根 1 分钟线取收盘（结果会缓存）；
        股票：暂不拉（A 股 6500 行，按需在气泡里看，P5 再补）。
        """
        hub = getattr(self, '_quote_chart_hub', None)
        if hub is not None and getattr(hub, 'active', False):
            # ★ 报价页「图表」视图正在用独立通道拉 K 线 → 不再重复拉 spark ✓
            return
        now = time.monotonic()
        if now - self._spark_at < 5.0:
            return
        self._spark_at = now
        feed = self.current_feed()
        if feed is None or not feed.available():
            return
        if feed.kind not in ('futures', 'stocks'):
            return
        if getattr(self, '_real_account', False):
            # ★ 实盘：`get_kline_serial` 会阻塞几十秒（实测 85 秒/拍 ✗）
            #   → 「走势」小图先不刷新（只是列表里那条迷你折线，不影响行情 ✓）
            self.push_log_once(
                'spark-real-skip',
                '实盘账户：行情列表的「走势」小图暂不刷新（避免卡顿）', 'info')
            return
        if self._name_queue:
            return                       # 先补名称（列表可读性优先 ✓）
        # ★ 首页「收藏 / 加入自选」的合约也要有 spark（迷你图 ✓）
        # ★ 看盘页不拉报价页的可见行（可能为空 / 旧筛选）→ 只刷自选列表 ✓
        pool = list(self.visible or []) if self._quotes_visible() else []
        for symbol in getattr(self, '_home_extra', []) or []:
            if symbol not in pool:
                pool.append(symbol)
        # ★ 2026-11-22：以前 `if key not in self._spark` → **只补一次**，
        #   缓存永不过期 → 报价页的迷你走势一直不动（用户实测 ✗）。
        #   现在：缺的 / 过期的都要补，且只推"变了"的（条数 + 末值指纹）✓
        now_ts = time.monotonic()
        ttl = float(self.SPARK_TTL)
        pending = [key for key in pool
                   if key not in self._spark
                   or now_ts - float(self._spark_ts.get(key) or 0.0) >= ttl]
        # 先补"从没取过"的（首屏更快有图），再刷新过期的 ✓
        pending.sort(key=lambda key: (key in self._spark,
                                      float(self._spark_ts.get(key) or 0.0)))
        pending = pending[:max(1, int(self._spark_budget))]
        if not pending:
            return
        updates = []
        for symbol in pending:
            before = self._spark.get(symbol) or []
            # 股票历史日线 / 期货 K 线可能阻塞主线程：周期刷新只用缓存帧
            # （已打开图表 / 已订阅股票缓存）；手动气泡仍允许网络 ✓
            values = self.spark_values(
                symbol, allow_network=not _is_stock(symbol))
            if not values:
                continue
            signature = (len(values), round(float(values[-1]), 6))
            if values == before or self._spark_pushed.get(symbol) == signature:
                continue                     # 没变化 → 不推（省带宽 ✓）
            self._spark_pushed[symbol] = signature
            updates.append({'symbol': symbol, 'spark': values})
        if updates:
            self.push(_protocol.patch_rows_update(updates))


    def _feed_stale_watch(self, feed) -> None:
        """行情源僵死看门狗（用户 2026-12-23：切 9 格后所有合约都没 K 线）

        现场实测（2026-12-23 11:49）：
        * `desk_market klines` 三个合约都是 202 行全 NaN 的占位表；
        * `desk_market depth` 买卖价全 null（`quote` 只是 `_quote_cache` 的旧值）；
        * 网络到天勤很快（TCP 40~56ms / TLS 100ms）；
        * **独立新开一条连接 0.59 秒就拿到 K 线** → 天勤 / 账号正常，
          是 desk 这条 `TqApi` 僵死（`get_kline_serial` 照常返回占位表，
          `wait_update()` 再也不给数据）✗

        这里盯 `feed.update_version`（`pump_update` 里 `wait_update` 返回非
        False 才 +1）：**有订阅却 90 秒没涨** → 用保存的登录信息重连 ✓
        """
        api = getattr(feed, 'api', None)
        if api is None:
            return
        state = getattr(self, '_feed_stale_state', None)
        if not isinstance(state, dict):
            state = self._feed_stale_state = {}
        key = str(getattr(feed, 'kind', '') or 'feed')
        now = time.monotonic()
        wall = time.time()
        # ★ 天勤账户 / 成交推送和行情共用一条连接：只看 update_version 会被
        #   账户推送一直“续命”，哪怕报价 / K 线已经冻结 ✗
        #   期货源改用只随行情变化的 market_version ✓
        if getattr(feed, 'tracks_market_updates', False):
            version = int(getattr(feed, 'market_version', 0) or 0)
        else:
            version = int(getattr(feed, 'update_version', 0) or 0)
        row = state.get(key)
        if not isinstance(row, dict) or row.get('feed') is not feed:
            state[key] = {'feed': feed, 'ver': version, 'at': now,
                          'tried': 0.0, 'wall': wall}
            return
        last_wall = float(row.get('wall') or 0.0)
        row['wall'] = wall
        if version != row.get('ver'):
            row['ver'] = version
            row['at'] = now
            # ★ 行情真的恢复了（哪怕只是旧连接自己恢复）→ 立即清掉
            #   recovering / failed 状态，取消还没触发的自动重连 ✓
            try:
                health = self._feed_health_of(feed)
                if str(health.get('state') or 'live') != 'live':
                    self._note_feed_health(feed, 'live', scope='source')
            except Exception:                                    # noqa: BLE001
                ...
            return
        # ★ 电脑休眠 / 进程被挂起后恢复：先重新观察一个完整窗口，不要刚醒来
        #   就因“上次行情是午休前”立刻重连 ✓
        if last_wall and wall - last_wall > 10.0:
            row['at'] = now
            return
        try:
            in_session = bool(self._looks_like_session())
        except Exception:                                        # noqa: BLE001
            in_session = True
        prev_session = row.get('in_session')
        row['in_session'] = in_session
        # ★ 午休 / 非交易时段本来就没有新行情 → 不要误判僵死而重连 ✓
        if not in_session:
            row['at'] = now
            return
        stale_after = float(self.FEED_STALE_RECONNECT)
        if prev_session is False and now - float(row.get('at') or now) >= stale_after:
            # 刚开市（或从休市恢复）还没等到首笔行情 → 重新给满观察窗 ✓
            row['at'] = now
            return
        if now - float(row.get('at') or now) < stale_after:
            return
        # ★ 只认真实期货合约订阅：本地图表 / 策略名（tv:ADX…、2）曾让
        #   `api._requests` 看起来非空，结果没有真实行情推送 →
        #   每 90 秒空重连一次（2026-12-31 实测 14:15–14:58 连了 27 次）✗
        if not self._live_futures_subscribed(feed):
            row['at'] = now
            return
        # ★ 法定节假日（如元旦 / 春节）没有行情：不要误判为连接断开 ✓
        if getattr(self, '_cn_holidays_enabled', False):
            try:
                from . import cn_holidays as _cn_holidays
                if _cn_holidays.is_holiday_now():
                    row['at'] = now
                    return
            except Exception:                                    # noqa: BLE001
                ...
        if (key == 'futures'
                and bool(getattr(self, '_futures_creds_invalid', False))):
            row['at'] = now
            return
        try:
            health = self._feed_health_of(feed)
        except Exception:                                        # noqa: BLE001
            health = {}
        if (str(health.get('state') or '') in ('recovering', 'connecting')
                and health.get('auto_retry')):
            return
        if getattr(self, '_login_busy', False) or getattr(
                self, '_connect_pending', None):
            return
        if now - float(row.get('tried') or 0.0) < float(
                self.FEED_STALE_RETRY_GAP):
            return
        row['tried'] = now
        row['at'] = now
        try:
            self._schedule_feed_retry(
                feed,
                reason='行情源长时间没有新数据（可能网络断开），稍后自动重连…',
                remedy='正在等待自动重连；也可在「登录」面板手动重新连接',
                scope='network')
        except Exception:                                    # noqa: BLE001
            ...
        self.push_log(
            f'行情源 {key} 长时间没有新数据（K 线只有占位行）→ '
            '已安排自动重连', 'warning')

    def _purge_bad_symbol(self, symbol: str) -> None:
        """把服务端确认不存在的合约从本地合约缓存 / 首页自选里删掉 ✓

        否则下次启动还会从 sqlite 读回 `SHFE.rb2701`，再次订阅、
        再次把行情泵打断（用户看到的就是“每次登录都没数据”）。
        """
        symbol = str(symbol or '')
        if not symbol:
            return
        # ★ 裸代码（`ag2612`）**不能**按后缀模糊匹配：那样会把合法的
        #   `SHFE.ag2612` 一起删掉（用户实测：报价表少一行 / 图表打不开 ✗）
        exact_only = '.' not in symbol

        def match(value: str) -> bool:
            value = str(value or '')
            if exact_only:
                return value == symbol
            return value == symbol or value.endswith('.' + symbol)
        self._last_rows = {key: row for key, row in self._last_rows.items()
                           if not match(key)}
        self._home_extra = [item for item in (self._home_extra or [])
                            if not match(item)]
        cache = None
        try:
            cache = self.symbol_cache()
        except Exception:                                    # noqa: BLE001
            cache = None
        if cache is None:
            return
        try:
            keys = list(cache.keys())
        except Exception:                                    # noqa: BLE001
            return
        for key in keys:
            try:
                rows = cache.get(key)
            except Exception:                                # noqa: BLE001
                continue
            if not rows:
                continue
            cleaned = [row for row in rows
                       if not match(str((row or {}).get('symbol') or ''))]
            if len(cleaned) != len(rows):
                try:
                    cache.put(key, cleaned)
                except Exception:                            # noqa: BLE001
                    ...


    def _market_pump_loop(self) -> None:
        stop = self._market_pump_stop
        while stop is not None and not stop.is_set():
            try:
                if getattr(self, '_login_busy', False):
                    stop.wait(0.05)
                    continue
                feeds = [feed for feed in (
                    getattr(self, 'futures', None),
                    getattr(self, 'stocks', None),
                    getattr(self, 'cryptos', None))
                    if feed is not None]
                active = 0
                for feed in feeds:
                    if stop.is_set():
                        break
                    api = getattr(feed, 'api', None)
                    if not callable(getattr(api, 'wait_update', None)):
                        continue
                    # 后台泵每次只占 12ms（让主线程 `_fast_call` 最多等这么久）✓
                    self._pump_one(feed, min(float(self.PUMP_DEADLINE), 0.012))
                    active += 1
                    # ★ 泵在跑但**一直没有新数据** → 僵死看门狗（自动重连 ✓）
                    try:
                        self._feed_stale_watch(feed)
                    except Exception:                        # noqa: BLE001
                        ...
                    try:
                        self._watch_stock_link(feed)
                    except Exception:                        # noqa: BLE001
                        ...
                self._market_pump_calls = int(
                    getattr(self, '_market_pump_calls', 0)) + 1
                try:
                    close_retired = getattr(self, '_close_retired_feeds', None)
                    if callable(close_retired):
                        close_retired()
                except Exception:                            # noqa: BLE001
                    ...
                if not active:
                    stop.wait(0.05)
                else:
                    # 让出一点 CPU：`wait_update` 已经等了 deadline ✓
                    stop.wait(0.002)
            except Exception as error:                           # noqa: BLE001
                self._market_pump_errors = int(
                    getattr(self, '_market_pump_errors', 0)) + 1
                try:
                    self._pump_error(error)
                except Exception:                                # noqa: BLE001
                    ...
                stop.wait(0.05)

    def _drop_stale_feed_refs(self) -> None:
        """行情源换过（重连 / 切账户）→ 摘掉 tab / 页里缓存的**旧 feed** 引用 ✓

        用户 2026-12-23：重启后第一次图表都正常，但**从自选切合约就再也拿不到
        K 线**（报价有、`depth` 有买卖价，`klines` 全是占位行）。

        `commands_chart.py` 会在切周期时 `info['feed'] = feed`（缓存优先），
        而 `tools._feed_for()` / app.py 里十几处都是
        `info.get('feed') or pick_feed(self.feeds, symbol)` → 自动重连建了
        **新** feed 之后，tab 上还指着旧的（那条连接早就没数据）→ 永远占位 ✗
        """
        alive = {id(feed) for feed in (getattr(self, 'feeds', None) or [])}
        stores: list[Any] = []
        tabs = getattr(self, 'tabs', None)
        if isinstance(tabs, dict):
            stores.extend(tabs.values())
        pages = getattr(self, '_page_infos', None)
        if isinstance(pages, dict):
            stores.extend(pages.values())
        dropped = 0
        for store in stores:
            if not isinstance(store, dict):
                continue
            cached = store.get('feed')
            if cached is None or id(cached) in alive:
                continue
            try:
                store.pop('feed', None)
            except Exception:                                    # noqa: BLE001
                continue
            dropped += 1
            # ★ 旧 feed 的「已推过什么」指纹也不能留（否则以为没变化 → 不推 ✓）
            for key in ('_cell_state', '_cell_cheap_state', '_cell_feed_ver',
                        '_cell_checked_at', '_cell_ind_at', '_cell_ind_key',
                        '_cell_ind_dirty', '_cell_frames', '_cell_pending',
                        '_cell_full_items', '_frame_incomplete_at',
                        '_kline_frame_len', '_kline_bars_len',
                        '_kline_first_time', '_kline_time', '_kline_close',
                        '_kline_high', '_kline_low', '_kline_at',
                        '_kline_checked_at', '_kline_feed_ver',
                        '_kline_cheap_state'):
                store.pop(key, None)
        if dropped:
            try:
                self.push_log(
                    f'行情源已更换 → 清掉 {dropped} 个缓存了旧行情源的页面 ✓',
                    'info')
            except Exception:                                    # noqa: BLE001
                ...

    def _name_of(self, symbol: str) -> str:
        """取行情名称：全市场索引 → 最近报价 → 行情源 → 搜索池 ✓"""
        text = str(symbol or '')
        if not text:
            return ''
        try:
            for row in self.symbol_index() or []:
                if row.get('symbol') == text and row.get('name'):
                    return str(row['name'])
        except Exception:                                        # noqa: BLE001
            ...
        row = (getattr(self, '_last_rows', {}) or {}).get(text) or {}
        if row.get('name'):
            return str(row['name'])
        try:
            feed = self.feed_of(text)
            getter = getattr(feed, 'name_of', None) if feed else None
            if callable(getter):
                name = str(getter(text) or '')
                if name:
                    return name
            # 期货：内存里还没名称 → 从行情引用 / spec 补一次 ✓
            spec_getter = getattr(feed, 'spec', None) if feed else None
            if callable(spec_getter):
                spec = spec_getter(text)
                name = str(getattr(spec, 'instrument_name', '') or '')
                if name:
                    remember = getattr(feed, 'remember', None)
                    if callable(remember):
                        remember({text: name})
                    return name
        except Exception:                                        # noqa: BLE001
            ...
        for item in getattr(self, '_search_pool', []) or []:
            if str(item.get('symbol') or '') == text and item.get('name'):
                return str(item['name'])
        return ''


    def _fill_names_step(self, batch: int = 120) -> None:
        if self._quotes_blocked():
            return
        """把缺名称的合约**分小批**补上（太大会让切报价页卡死 ✗）"""
        if not self._name_queue:
            return
        now = time.monotonic()
        if now - self._name_at < 0.4:
            return
        self._name_at = now
        items = self._name_queue[:batch]
        self._name_queue = self._name_queue[batch:]
        # ★ 只让**期货源**补期货名称：报价页在股票 / 加密时也可能留了
        #   `_name_queue`，以前统一喂给 `current_feed()`（天勤）→
        #   TqSdk 报「账户不支持 SSE.601988 行情」把行情泵带死 ✗
        grouped: dict[object, list[str]] = {}
        for symbol in items:
            feed = pick_feed(self.feeds, symbol)
            if feed is None or getattr(feed, 'kind', '') != 'futures':
                continue
            grouped.setdefault(feed, []).append(symbol)
        updated = []
        for feed, symbols in grouped.items():
            try:
                feed.fill_names(symbols)
            except Exception:                                # noqa: BLE001
                continue
            for symbol in symbols:
                name = feed.name_of(symbol)
                if not name:
                    continue
                row = self._last_rows.get(symbol)
                if row is None or row.get('name') == name:
                    continue
                row['name'] = name
                updated.append(_symbols.row(**row))
        if updated:
            self.push(_protocol.patch_rows_update(updated))

    def _fill_decimals_step(self, batch: int = 5) -> None:
        """小批补合约小数位（**不阻塞**：每次最多 5 个，独占时不跑 ✓）"""
        queue = getattr(self, '_decimals_queue', None)
        if not queue or getattr(self, '_api_exclusive', False):
            return
        if getattr(self, '_real_account', False):
            # 实盘：`get_quote` 也可能阻塞 → 小数位先用默认值 ✓
            self._decimals_queue = []
            return
        now = time.monotonic()
        if now - getattr(self, '_decimals_at', 0.0) < 0.5:
            return
        self._decimals_at = now
        # ★ 小数位队列可能混有**股票**代码；以前统一用 `current_feed()`
        #   （报价页在期货时就是天勤）→ `spec('SSE.601988')` 触发
        #   “账户不支持查看 SSE.601988 行情”把行情泵带死 ✗
        #   现在按每个代码所属源路由：股票只问富途，期货只问天勤 / CTP ✓
        cache = getattr(self, '_decimals_cache', None) or {}
        for symbol in queue[:batch]:
            target = pick_feed(self.feeds, symbol)
            spec = getattr(target, 'spec', None)
            if not callable(spec):
                continue
            try:
                quote = spec(symbol)
            except Exception:                                    # noqa: BLE001
                quote = None
            tick = _num_local(_field_local(quote, 'price_tick'))
            if tick:
                cache[symbol] = _symbols.decimals_from_tick(tick)
                price = _num_local(_field_local(quote, 'last_price'))
                if price:
                    self._last_rows.setdefault(symbol, {})['price_tick'] = tick
        self._decimals_cache = cache
        self._decimals_queue = queue[batch:]

    def _live_main_indices(self) -> tuple:
        """从天勤合约清单取「主力 · 中金所」前 4 个**真实合约** ✓

        首页不再优先用 `KQ.m@CFFEX.IF` 这种主连：某些时点天勤会把主连
        映射到服务端不存在的标的（`rb2701` 实测），订阅后整个行情泵报错。
        合约清单是异步的，第一次可能为空 → 下一拍首页刷新再取 ✓。
        """
        feed = self._channel_feed('futures') or getattr(
            self, 'futures', None)
        if feed is None or not getattr(feed, 'available', lambda: False)():
            return ()
        getter = getattr(feed, 'contracts', None)
        if not callable(getter):
            return ()
        try:
            rows = list(getter('CONT_MAIN', 'CFFEX') or [])
        except Exception:                                        # noqa: BLE001
            rows = []
        picks = []
        for symbol in rows[:4]:
            symbol = str(symbol or '')
            if not symbol:
                continue
            name = ''
            try:
                name = str(feed.name_of(symbol) or '')
            except Exception:                                    # noqa: BLE001
                name = ''
            picks.append((symbol, name))
        if len(picks) >= 4:
            self._main_indices = picks
            return tuple(picks)
        return ()

    def market_map(self) -> dict[str, Any]:
        """告诉前端哪些行情源可用（不可用 → chips 置灰 ✓）

        ``crypto`` / ``crypto_detail`` 是新增的第三类（只读行情）；
        老前端不认这两个字段也不影响 ✓
        """
        crypto = bool(self.cryptos and self.cryptos.available())
        detail: dict[str, Any] = {}
        if crypto:
            try:
                detail = dict(getattr(self.cryptos, 'status', dict)())
            except Exception:                                # noqa: BLE001
                detail = {}
        return {
            'futures': bool(self.futures and self.futures.available()),
            'stocks': bool(self.stocks and self.stocks.available()),
            #: 股票行情已连但交易账户没登录（首页数据源 / 下拉框提醒 ✓）
            'stocks_trade': bool(
                self.stocks and self.stocks.available()
                and callable(getattr(self, '_futu_trade_online', None))
                and self._futu_trade_online()),
            'crypto': crypto,
            'crypto_detail': detail,
            #: 全球市场（Yahoo；免费只读，延迟 15~30 分钟）✓
            'global': bool(getattr(self, 'globals', None)
                           and self.globals.available()),
            'global_delayed': True,
            #: 实时外汇 / 贵金属（Swissquote BBO，免费只读）✓
            'fx': bool(getattr(self, 'fx', None)
                       and self.fx.available()),
            #: MT5（本机 MetaTrader 5 终端；没装/没登录 → False）✓
            'mt5': bool(getattr(self, 'mt5', None)
                        and self.mt5.available()),
            #: 国内期货柜台（CTP）—— 与天勤**同通道**，默认天勤优先 ✓
            'ctp': bool(self.ctp and self.ctp.available()),
            #: 股票柜台交易通道（XTP；行情仍走富途 ✓）
            'xtp': bool(self.stock_trader
                        and getattr(self.stock_trader, 'connected', False)),
            'offline': bool(self.offline or self.no_service),
            'no_service': bool(self.no_service),
        }


    def decimals_of(self, symbol: str, default: int = 2) -> int:
        """合约小数位（**全站唯一来源**：报价页 / 二级报价 / 买卖盘 /
        气泡 / 持仓表 / 预警 都走它 ✓）

        依次尝试：`local_price_tick()`（报价行 → tqsdk 本地合约字典，**都不联网**）
        → 排进 `_decimals_queue` 小批补 → `default`（股票 2 位 ✓）。
        结果缓存在 `self._decimals_cache`。
        """
        symbol = str(symbol or '')
        if not symbol:
            return default
        cache = getattr(self, '_decimals_cache', None)
        if cache is None:
            cache = self._decimals_cache = {}
        if symbol in cache:
            return cache[symbol]
        tick = self.local_price_tick(symbol)
        if not tick:
            # ★ 以前这里会 `feed.spec()` → `api.get_quote(symbol)`：
            #   在**实盘**下会给主连等合约发订阅请求，把 tqsdk 的
            #   ins_query 通道弄坏 → 之后的 `query_quotes` 全部 30 秒超时 ✗
            #   现在只用**缓存**，缺的排进 `_decimals_queue` 由 tick 小批补 ✓
            queue = getattr(self, '_decimals_queue', None)
            if queue is None:
                queue = self._decimals_queue = []
            if symbol not in queue and len(queue) < 500:
                queue.append(symbol)
            return default
        value = _symbols.decimals_from_tick(tick) if tick else default
        cache[symbol] = value
        return value


    def _tail_rows(self, old_rows, new_rows):
        """同一序列的新旧数据 → **尾部增量**；前缀不一致 / 变化太多 → None ✓

        旧的逐行 Python 循环在 1000 根 × 多条线上每拍要几毫秒；这里用
        C 层的列表切片比较（尾部变化通常 1~2 根），语义保持一致 ✓
        """
        old_list = old_rows if isinstance(old_rows, list) else list(
            old_rows or [])
        new_list = new_rows if isinstance(new_rows, list) else list(
            new_rows or [])
        old_len = len(old_list)
        new_len = len(new_list)
        if new_len < old_len:
            return None
        max_tail = int(self.IND_LAST_MAX_ROWS)
        extra = new_len - old_len
        if extra > max_tail:
            return None
        if old_len == 0:
            return list(new_list) if new_len <= max_tail else None
        if old_list == new_list[:old_len]:
            tail = new_list[old_len:]
            return list(tail) if len(tail) <= max_tail else None
        # 只允许旧序列尾部少数几根变化：第 1 个点就变了仍要求整推 ✓
        max_changed = min(max_tail - extra, old_len - 1)
        for changed in range(1, max_changed + 1):
            keep = old_len - changed
            if old_list[:keep] == new_list[:keep]:
                tail = new_list[keep:]
                return list(tail) if len(tail) <= max_tail else None
        return None


    @staticmethod
    def _frame_send_bounds(frame):
        """帧的长度 / 首尾时间戳 / 列名 → 增量发送判断依据 ✓"""
        try:
            columns = tuple(str(col) for col in frame.columns)
            length = len(frame)
        except Exception:                                        # noqa: BLE001
            return None
        first_v = last_v = 0
        last_row_sig = ''
        prev_row_sig = ''
        if length:
            try:
                stamps = frame['datetime']
                first = stamps.iloc[0]
                last = stamps.iloc[-1]
                first_v = int(getattr(first, 'value', first))
                last_v = int(getattr(last, 'value', last))
            except Exception:                                    # noqa: BLE001
                first_v = last_v = 0
            try:
                last_row_sig = '|'.join(
                    str(value) for value in frame.iloc[-1].tolist())
            except Exception:                                    # noqa: BLE001
                last_row_sig = ''
            try:
                if length >= 2:
                    prev_row_sig = '|'.join(
                        str(value) for value in frame.iloc[-2].tolist())
            except Exception:                                    # noqa: BLE001
                prev_row_sig = ''
        return (length, first_v, last_v, columns, last_row_sig, prev_row_sig)

    @staticmethod
    def _has_data(feed, symbol: str) -> bool:
        """这个合约**现在**能不能拿到数据（全部走缓存，不阻塞 ✓）"""
        symbol = str(symbol or '')
        try:
            local = getattr(feed, 'contracts_local', None)
            exchange = symbol.split('.')[0].upper()
            if callable(local) and exchange:
                rows = local('FUT', exchange) or []
                if symbol in {str(item) for item in rows}:
                    return True
        except Exception:                                        # noqa: BLE001
            ...
        if str(getattr(feed, 'kind', '')) == 'stocks':
            # 富途的 `quotes()` 是同步网络请求（可能等超时）→ 体检时不调 ✓
            return True
        try:
            quotes = feed.quotes([symbol]) or []
            for item in quotes:
                for key in ('last', 'last_price', 'bid_price1', 'ask_price1'):
                    value = item.get(key)
                    if isinstance(value, (int, float)) and value > 0:
                        return True
                # 有任意非空报价字段也算（比如只有昨收）✓
                if item:
                    return True
        except Exception:                                        # noqa: BLE001
            ...
        return False


    def _contract_exists(self, symbol: str) -> bool:
        """服务端合约字典 / 本地合约缓存里是否有这个合约（裸代码也能查 ✓）

        `symbol` 不带交易所时就按后缀找（`ag2612` → `SHFE.ag2612`）。
        用于区分「真·不存在的合约」和「别处传了裸代码导致的报错」✓
        """
        symbol = str(symbol or '')
        if not symbol:
            return False
        keys: list[str] = []
        try:
            feed = getattr(self, 'futures', None)
            api = getattr(feed, 'api', None)
            data = getattr(api, '_data', None)
            symbols = (data.get('symbols')
                       if isinstance(data, Mapping) else None)
            if isinstance(symbols, Mapping):
                keys.extend(str(key) for key in symbols)
        except Exception:                                        # noqa: BLE001
            ...
        # ★ 本地缓存 / 自选里已经有的合约也算存在（tqsdk 的 `_data['symbols']`
        #   可能只是局部查询结果；只看它会误判合法合约不存在→被拉黑→图空白 ✗）
        keys.extend(str(key) for key in (self._last_rows or {}))
        keys.extend(str(key) for key in (self._home_extra or []))
        if '.' in symbol:
            return symbol in keys
        return any(key == symbol or key.endswith('.' + symbol)
                   for key in keys)


    def symbol_issue(self, symbol: str) -> str:
        """开图前的合约体检：返回**问题描述**（空串 = 没问题 ✓）

        检查：① 报文格式 `EXCHANGE.code`；② 是否在已知合约里；
        ③ 行情源在不在；④ 能不能取到 K 线。都不阻塞（只做判断 ✓）
        """
        symbol = str(symbol or '').strip()
        if not symbol:
            return '合约代码为空'
        if '.' not in symbol:
            return f'{symbol} 不是合法合约代码（应形如 SHFE.rb2601）'
        # ★ 全球（Yahoo）直通：`GLOBAL.` 后面就是 Yahoo 代码（如 `GLOBAL.NVDA`
        #   / `GLOBAL.0700.HK`），不要求预先在目录里
        #   → Yahoo 查不到会在抓取时 404 → 记 `_bad_symbols` + 提示一次 ✓
        if _symbols.owner_of(symbol) == 'global':
            global_feed = getattr(self, 'globals', None)
            if global_feed is None or not getattr(
                    global_feed, 'available', lambda: False)():
                return '全球行情（Yahoo）未连接 / 已关闭'
            return ''
        if _symbols.owner_of(symbol) == 'fx':
            fx_feed = getattr(self, 'fx', None)
            if fx_feed is None or not getattr(
                    fx_feed, 'available', lambda: False)():
                return '实时外汇（Swissquote）未连接 / 已关闭'
            return ''
        if _symbols.owner_of(symbol) == 'mt5':
            mt5_feed = getattr(self, 'mt5', None)
            if mt5_feed is None or not getattr(
                    mt5_feed, 'available', lambda: False)():
                return 'MT5 未连接（先打开并登录 MetaTrader 5 终端）'
            return ''
        feed = pick_feed(self.feeds, symbol)
        if feed is None:
            return '当前没有连接行情源（先登录期货 / 连接股票）'
        if not feed.available():
            return '行情源未连接'
        # 合约存在性：报价行 / 缓存池 / 全市场索引 / 名称缓存 任一命中即可 ✓
        known = (symbol in self._last_rows
                 or any(str(row.get('symbol')) == symbol
                        for row in (self.search_pool() or []))
                 or bool(feed.name_of(symbol))
                 or any(str(row.get('symbol')) == symbol
                        for row in (self.symbol_index() or [])))
        if not known:
            return (f'{symbol} 不在当前合约清单里'
                    '（可能不存在 / 没有行情权限）')
        return ''

    def _ensure_market_pump(self) -> None:
        """行情泵线程还活着吗？死了就重新拉起来 ✓

        用户 2026-12-23：报价 / K 线**全都没数据** —— 泵线程一旦异常退出，
        界面就只剩缓存值（`_quote_cache`），谁也不会自己去重启它 ✗
        """
        thread = getattr(self, '_market_pump_thread', None)
        if thread is not None and thread.is_alive():
            return
        feeds = [feed for feed in (getattr(self, 'futures', None),
                                   getattr(self, 'stocks', None),
                                   getattr(self, 'cryptos', None))
                 if feed is not None]
        has_api = any(getattr(feed, 'api', None) is not None
                      for feed in feeds)
        if not has_api:
            return
        if getattr(self, '_closed', False):
            return
        now = time.monotonic()
        at = float(getattr(self, '_pump_restart_at', 0.0) or 0.0)
        if now - at < 5.0:
            return
        self._pump_restart_at = now
        self.push_log('行情泵线程已停止 → 正在重新启动…', 'warning')
        try:
            self.start_market_pump()
        except Exception as error:                           # noqa: BLE001
            self.push_log(f'重启行情泵失败：{error!r}', 'warning')


    def _liquidity_snapshots(self, symbol: str) -> list[dict]:
        """Liquidity Heatmap 的盘口快照：内存优先，其次读当日落盘 ✓"""
        symbol = str(symbol or '')
        if not symbol:
            return []
        rows = list((getattr(self, '_book_history', {}) or {}).get(
            symbol) or [])
        stored: list[dict] = []
        try:
            store = getattr(self, '_book_store', None)
            if store is None and not rows:
                store = self._book_store_view()
            if store is not None:
                days = store.days(symbol)
                if days:
                    stored = store.query(symbol, days[-1], limit=2000)
        except Exception:                                        # noqa: BLE001
            stored = []
        if stored:
            merged: dict[int, dict] = {}
            for item in stored:
                merged[int(item.get('stamp') or 0)] = item
            for item in rows:
                merged[int(item.get('stamp') or 0)] = item
            return [merged[key] for key in sorted(merged)][-2000:]
        return rows[-2000:]

    def add_futures(self, tq_auth=None, tq_account=None, api=None,
                    **kwargs) -> Desk:
        """接期货（天勤）。

        Args:
            tq_auth: 天勤账号（``minibt.tq_auth`` 或 dict）
            tq_account: 实盘账户（``minibt.tq_account``）；不给 → 快期模拟
            api: 已建好的 ``TqApi``（直接复用；多账户就传 ``TqMultiAccount`` 的）
        """
        if api is None:
            try:
                from tqsdk import TqAccount, TqApi, TqAuth, TqKq
            except ImportError as error:
                raise ImportError(
                    '期货行情需要 tqsdk： pip install tqsdk') from error
            auth_values = getattr(tq_auth, 'values', None) or (
                tq_auth if isinstance(tq_auth, dict) else None)
            acc_values = getattr(tq_account, 'values', None) or (
                tq_account if isinstance(tq_account, dict) else None)
            auth = TqAuth(**auth_values) if auth_values else None
            target = TqAccount(**acc_values) if acc_values else TqKq()
            api = TqApi(
                target, auth=auth) if auth is not None else TqApi(target)
            self._real_account = bool(acc_values)
        self.futures = FuturesFeed(api, 'futures')
        self.feeds.append(self.futures)
        return self

    def add_stocks(self, host: str = '127.0.0.1', port: int = 11111,
                   sim_account: str = 'desk', trade: bool = None,
                   **kwargs) -> Desk:
        """接股票（富途 OpenD）。连不上只影响股票页，期货照常 ✓

        Args:
            sim_account: 本地模拟盘账本名（默认 ``'desk'``，与别的工具分开）
            trade: ``None``（默认）= **模拟盘自动开启交易**（用富途官方模拟账户
                ✓，用户 2026-11-06）；``False`` = 只行情 + 本地记账；
                ``True`` = 真实交易（`trd_env='REAL'` 时才需要）
        """
        from ..stock_api import StockApi
        env = str(kwargs.get('trd_env') or 'SIMULATE').upper()
        if trade is None:
            # ★ 模拟盘：默认连富途**官方模拟账户**，持仓 / 权益与富途 App 一致 ✓
            trade = env == 'SIMULATE'
        if 'adjust_type' not in kwargs:
            kwargs['adjust_type'] = getattr(self, '_chart_adjust', 'none')
        api = StockApi(host=host, port=port, trade=trade,
                       sim_account=sim_account, **kwargs)
        self.stocks = StockFeed(api, 'stocks')
        self.feeds.append(self.stocks)
        return self


    def _queue_contract_refresh(self, exchange: str, wait: float = 0.0) -> None:
        """后台补一次合约清单（**不阻塞**当前补丁 ✓）

        为什么需要：`_ensure_realtime_contracts` / `_validate_realtime_contracts`
        以前遇到"本地清单为空"就判定合约不存在（明明只是还没下载完）。
        现在改成放行 + 这里排一次重取，下一拍就有清单了。
        """
        exchange = str(exchange or '').strip().upper()
        if not exchange:
            return
        feed = getattr(self, 'futures', None)
        if feed is None:
            return
        try:
            pending = getattr(feed, '_symbol_lists', {}) or {}
            if ('FUT', exchange) in pending:
                return                      # 已经有查询在跑，别再 reset ✓
            feed.reset_symbols('FUT', exchange, force=True)
            self.push_log(f'{exchange}：合约清单后台重取中…', 'info')
        except Exception:                                    # noqa: BLE001
            pass
        if wait > 0:
            time.sleep(min(float(wait), 1.0))

    def _record_book(self, symbol: str, asks, bids, *, stamp=None) -> None:
        """记录一次多档盘口快照（内存用于实时热力图；录制中落 JSONL ✓）"""
        symbol = str(symbol or '')
        ask_rows = self._clean_book_levels(asks)
        bid_rows = self._clean_book_levels(bids)
        if not symbol or (not ask_rows and not bid_rows):
            return
        ts = int(stamp or time.time())
        history = getattr(self, '_book_history', None)
        if history is None:
            history = self._book_history = {}
        rows = history.setdefault(symbol, [])
        row = {'stamp': ts, 'asks': ask_rows, 'bids': bid_rows}
        rows.append(row)
        if len(rows) > 2000:
            del rows[:-2000]
        recorder = getattr(self, '_tick_recorder', None)
        if recorder is not None and recorder.running:
            try:
                self._book_store_view().append(symbol, [row])
            except Exception:                                    # noqa: BLE001
                ...


    def _orderflow_ticks(self, symbol: str, limit: int = 800) -> list[dict]:
        """当前行情源的逐笔（带 direction / stamp）→ 订单流指标用 ✓"""
        try:
            feeds = list(getattr(self, 'feeds', None) or [])
        except Exception:                                        # noqa: BLE001
            feeds = []
        feed = pick_feed(feeds, symbol) if symbol else None
        if feed is None:
            getter = getattr(self, 'current_feed', None)
            if callable(getter):
                try:
                    feed = getter()
                except Exception:                                # noqa: BLE001
                    feed = None
        if feed is None or not symbol:
            return []
        try:
            return list(self._book_ticks(
                feed, symbol, limit=limit, with_stamp=True) or [])
        except Exception:                                        # noqa: BLE001
            return []


    def _exchanges_for(self, kind: str) -> list:
        """类型 → 交易所列表（非全球市场永远返回具体列表 ✓）

        全球市场只分类型、不分交易所 → 返回空列表（前端隐藏交易所行 ✓）；
        加密只列**本进程真正启用**的所（`feed.exchanges()`）；
        没有专门配置 → 退回 `DEFAULT_EXCHANGES`（期货 / 股票旧行为 ✓）
        """
        category = _symbols.MARKET_OF_TYPE.get(str(kind or '').upper(), '')
        if category == 'global':
            return []
        if category == 'crypto':
            feed = self.cryptos
            if feed is not None:
                rows = list(feed.exchanges(kind) or [])
                if rows:
                    return rows
                # 连上了、但没启用这个市场（例如只勾了现货）→ 列表里所有可选所 ✓
            else:
                # **没连**：只显示默认的币安，避免点开欧易 / Bybit 看到空表 ✗
                return [('BINANCE', '币安')]
            rows = _symbols.exchanges_for(category, kind)
            return rows or [('BINANCE', '币安')]
        exchanges = _symbols.DEFAULT_EXCHANGES.get(kind or 'FUT') or []
        return exchanges or [('SHFE', '上期所')]


    def stock_pool_codes(self, limit: int = 40) -> list[str]:
        """「全局股票池」= 自选 / 收藏里的**股票**（miniqt 同款 ✓）

        期货不需要富途订阅（走天勤），所以这里只挑股票；数量按 `limit`
        截断，避免把 100 个正股额度吃满 ✓
        """
        try:
            from . import user_prefs as _prefs
            watch = _prefs.watch() or {}
        except Exception:                                        # noqa: BLE001
            return []
        codes: list[str] = []
        for symbol in watch.get('favorites') or []:
            if _is_stock(symbol) and symbol not in codes:
                codes.append(str(symbol))
        for group in watch.get('groups') or []:
            for symbol in (group or {}).get('symbols') or []:
                if _is_stock(symbol) and symbol not in codes:
                    codes.append(str(symbol))
        return codes[:max(0, int(limit))]


    def _online_symbols(self, symbols,
                        *, check_local: bool = False) -> list[str]:
        """过滤成可订阅在线行情的合约代码（本地 CSV 裸名直接跳过 ✓）

        本地数据只在本地图表读取，不参与在线报价 / 迷你图请求。
        ``check_local`` 仅在高频刷新路径之外（接收 symbols 时）查本地库。
        """
        local_names: set[str] = set()
        if check_local:
            local_names = self._local_dataset_names()
        out: list[str] = []
        for raw in symbols or []:
            symbol = str(raw or '').strip()
            if not symbol or not _is_online_symbol(symbol):
                continue
            if symbol in local_names:
                continue
            if symbol not in out:
                out.append(symbol)
        return out


    def is_local_symbol(self, symbol: str = '') -> bool:
        """这个合约是不是**本地图表里的 CSV**（不是实时行情合约 ✓）

        本地图表只能关联**本地模拟账户**：切实盘 / 快期模拟都不能动它
        （用户 2026-11-2x 要求 ✓）。
        """
        name = str(symbol or '')
        if not name:
            return False
        # ★ 同时开着同名的**实时图表** → 以实时为准（真合约不能被当成本地 CSV）
        if name in (getattr(self, 'tabs', None) or {}):
            return False
        for cells in (getattr(self, '_local_pages', {}) or {}).values():
            if name in {str(value) for value in (cells or {}).values()}:
                return True
        for value in (getattr(self, '_local_cell_names', {}) or {}).values():
            if str(value) == name:
                return True
        return False


    def feed_priority(self) -> list[str]:
        """期货通道的源优先级（默认 ``futures,ctp`` = **天勤优先** ✓）

        可用「设置 → feed_priority_futures」或环境变量
        ``MINIBT_DESK_FEED_PRIORITY`` 改（`ctp,futures` = CTP 优先）。
        """
        raw = ''
        try:
            from . import user_prefs as _prefs
            raw = str(_prefs.settings().get('feed_priority_futures') or '')
        except Exception:                                        # noqa: BLE001
            raw = ''
        raw = raw or os.environ.get('MINIBT_DESK_FEED_PRIORITY') or ''
        order = [item.strip().lower() for item in str(raw).split(',')
                 if item.strip()]
        for name in ('futures', 'ctp'):
            if name not in order:
                order.append(name)
        return order


    def feed_of(self, symbol: str = ''):
        """某合约所属的行情源（**下单 / 账户以它为准** ✓）

        以前 `Trading` / `AccountView` 都用 `current_feed()` —— 那个只跟着
        **报价页的类型筛选**走：报价页停在「股票」时，在看盘页给期货合约下单
        会被发到**股票本地模拟盘**（日志显示下单成功、成交，但天勤账户没持仓 ✗）。
        现在优先按合约前缀选行情源 ✓
        """
        symbol = str(symbol or '').strip()
        if symbol:
            feed = pick_feed(self.feeds, symbol)
            if feed is not None and getattr(feed, 'api', None) is not None:
                return feed
        # 没有符号 → 用当前**打开着的看盘 tab**（再退回报价页筛选）
        for key in list(self.tabs):
            feed = pick_feed(self.feeds, key)
            if feed is not None and getattr(feed, 'api', None) is not None:
                return feed
        return self.current_feed()

    def _sync_stock_pool(self, feed) -> None:
        """把「自选股票」灌进订阅池的 `pool` 来源（进池即订阅 ✓）"""
        from .stocks import to_futu_code as _to_code
        pool = getattr(self, '_stock_pool', None)
        if pool is None or pool.api is not getattr(feed, 'api', None):
            from .stocks import SubscriptionPool as _Pool
            pool = _Pool(getattr(feed, 'api', None))
            self._stock_pool = pool
        # 自选可能会变（首页加/删自选）→ 每 5 秒才重算一次 ✓
        now = time.monotonic()
        if now - float(getattr(self, '_pool_at', 0) or 0) < 5.0:
            return
        self._pool_at = now
        try:
            pool.set_owner('pool', [_to_code(code)
                                    for code in self.stock_pool_codes()])
        except Exception:                                        # noqa: BLE001
            ...


    def symbol_index(self) -> list[dict]:
        """全市场合约索引（**所有**类型 / 交易所 / 股票市场 ✓）

        第一次：读 sqlite 缓存；过期 → **后台线程**重建（不卡 UI）；
        重建好了再推一次 `symbol_index` 补丁，搜索框自动变全 ✓
        """
        from . import symbol_index as _index

        if getattr(self, '_symbol_rows', None):
            return self._symbol_rows
        if _index.disabled():                 # 测试 / 断网：只搜缓存 ✓
            self._symbol_rows = []
            return self._symbol_rows
        self._symbol_rows = _index.load() or []
        if _index.stale() and not getattr(self, '_symbol_building', False):
            self.start_symbol_index(force=True)   # 过期就直接重建（分批 ✓）
        return self._symbol_rows


    @classmethod
    def cycle_label(cls, cycle: int) -> str:
        """周期 → 中文标签（`300` → `5分`；自定义 → `90秒` ✓）"""
        value = int(cycle or 0)
        for seconds, label in _protocol.PERIOD_MENU:
            if int(seconds) == value:
                return str(label)
        if value < 60:
            return f'{value}秒'
        if value % 604800 == 0:
            return f'{value // 604800}周'
        if value % 86400 == 0:
            return f'{value // 86400}天'
        if value % 3600 == 0:
            return f'{value // 3600}时'
        if value % 60 == 0:
            return f'{value // 60}分'
        return f'{value}秒'


    @staticmethod
    def _clean_book_levels(levels) -> list[list[float]]:
        out: list[list[float]] = []
        for row in levels or []:
            if isinstance(row, dict):
                price = _num_local(row.get('price'))
                volume = _num_local(row.get('volume'))
            elif isinstance(row, (list, tuple)) and len(row) >= 2:
                price = _num_local(row[0])
                volume = _num_local(row[1])
            else:
                continue
            if price is None or price <= 0:
                continue
            out.append([float(price), max(0.0, float(volume or 0.0))])
            if len(out) >= 5:
                break
        return out

    def _orderflow_items(self, symbol: str, frame, entries: list,
                         limit: int = 600, tail_rows: int = 0) -> list:
        from . import orderflow as _orderflow
        keys: list[str] = []
        for entry in entries or []:
            key = _indicator_split(str(entry.get('key') or ''))[0].upper()
            if key in _orderflow.KEYS and key not in keys:
                keys.append(key)
        if not keys:
            return []
        items, _meta = _orderflow.build_items(
            symbol, frame, keys,
            tick_provider=lambda: self._orderflow_ticks(symbol),
            book_provider=lambda: self._liquidity_snapshots(symbol),
            limit=limit, tail_rows=tail_rows)
        return items


    def _cached_main_indices(self) -> tuple:
        """从合约缓存里读「主力 · 中金所」前 4 个（不用联网 ✓）

        这样**刚启动、还没打开行情报价**时，市场全景也是真实主力合约
        （`CFFEX.IC2612` 这种），和行情报价「主力 · 中金所」一致 ✓
        """
        try:
            cache = self.symbol_cache()
            rows = cache.get('CONT_MAIN:CFFEX') if cache is not None else None
        except Exception:                                        # noqa: BLE001
            rows = None
        picks = [(str(row.get('symbol')), str(row.get('name') or ''))
                 for row in rows or []
                 if str(row.get('symbol') or '').upper().startswith('CFFEX.')]
        return tuple(picks[:4]) if len(picks) >= 4 else ()


    def _ctp_main_indices(self) -> tuple:
        """只有 CTP 时首页「市场全景」：各交易所前 4 个**真实合约** ✓"""
        feed = self._channel_feed('futures')
        if feed is None or getattr(feed, 'kind', '') != 'ctp':
            return ()
        for exchange in ('CFFEX', 'SHFE', 'DCE', 'CZCE', 'INE', 'GFEX'):
            try:
                rows = list(feed.contracts('FUT', exchange) or [])
            except Exception:                                # noqa: BLE001
                rows = []
            if len(rows) >= 4:
                return tuple((symbol, feed.name_of(symbol))
                             for symbol in rows[:4])
        return ()


    def _crypto_main_indices(self) -> tuple:
        """加密首页「市场全景」：合约清单里的主流币前 4（BTC/ETH/…）✓"""
        feed = getattr(self, 'cryptos', None)
        if feed is None or not getattr(feed, 'available', lambda: False)():
            return ()
        getter = getattr(feed, 'top_symbols', None)
        if not callable(getter):
            return ()
        try:
            picks = tuple(getter(4))
        except Exception:                                        # noqa: BLE001
            return ()
        return picks if len(picks) >= 4 else ()


    @staticmethod
    def _feed_subscribed(feed) -> bool:
        """这个行情源现在**有没有订阅**（没订阅当然不会有数据 ✓）"""
        api = getattr(feed, 'api', None)
        requests = getattr(api, '_requests', None)
        if not isinstance(requests, dict):
            return False
        for bucket in ('klines', 'quotes', 'ticks'):
            rows = requests.get(bucket)
            try:
                if rows:
                    return True
            except Exception:                                # noqa: BLE001
                continue
        return False

    def _live_futures_subscribed(self, feed) -> bool:
        """是否真的有**存活期货图表 / 合约**订阅（过滤 tv: 本地代号）✓

        只看 ``api._requests`` 是否非空会被本地图表 / 指标名（``tv:ADX…``）
        或账户查询误骗：这类请求不会产生行情推送，僵死看门狗却会每 90 秒
        安排一次无意义重连。这里优先看当前图表 tab / 布局里真实存在的期货
        合约；没有 tab 结构（单测替身）时再退回请求键里找合法合约代码 ✓
        """
        kind = str(getattr(feed, 'kind', '') or '')
        if kind != 'futures':
            return self._feed_subscribed(feed)
        try:
            from .feeds import looks_like_contract
        except Exception:                                    # noqa: BLE001
            def looks_like_contract(symbol: str) -> bool:
                text = str(symbol or '')
                return bool(text) and '.' in text and not text.startswith('tv:')
        valid_fn = getattr(feed, 'valid_symbol', None)

        def ok(symbol) -> bool:
            text = str(symbol or '').strip()
            if not text or not looks_like_contract(text):
                return False
            if callable(valid_fn):
                try:
                    if not valid_fn(text):
                        return False
                except Exception:                            # noqa: BLE001
                    return False
            return True

        tabs = getattr(self, 'tabs', None)
        pages = getattr(self, '_page_infos', None)
        has_tab_store = isinstance(tabs, dict) or isinstance(pages, dict)
        if has_tab_store:
            try:
                for symbol in (self._chart_symbols() or []):
                    if ok(symbol):
                        return True
            except Exception:                                # noqa: BLE001
                ...
            # 多布局页 / 单页状态里也可能保存了 layout 合约 ✓
            for store in (tabs, pages):
                if not isinstance(store, dict):
                    continue
                for symbol, info in store.items():
                    if ok(symbol):
                        return True
                    if not isinstance(info, dict):
                        continue
                    if ok(info.get('symbol')):
                        return True
                    layout = info.get('layout')
                    if isinstance(layout, dict):
                        for item in (layout.get('symbols') or []):
                            if ok(item):
                                return True
        # 再检查 TqApi 的真实请求键（只认合法合约代码；
        # tv: 本地图表 / 指标名 / 裸数字等都会被 ok() 过滤 ✓）
        api = getattr(feed, 'api', None)
        requests = getattr(api, '_requests', None)
        if not isinstance(requests, dict):
            return False
        for bucket in ('klines', 'quotes', 'ticks'):
            rows = requests.get(bucket)
            if not rows:
                continue
            try:
                keys = list(rows.keys()) if isinstance(rows, dict) else list(rows)
            except Exception:                                # noqa: BLE001
                continue
            for key in keys:
                stack = [key]
                while stack:
                    item = stack.pop()
                    if isinstance(item, (tuple, list)):
                        stack.extend(item)
                    elif ok(item):
                        return True
        return False


    def _reorder_feeds(self) -> None:
        """按优先级重排 `feeds`（只影响**同通道**取第一个的顺序 ✓）"""
        order = self.feed_priority()

        def rank(feed) -> int:
            kind = str(getattr(feed, 'kind', '')).lower()
            return order.index(kind) if kind in order else len(order)

        try:
            self.feeds.sort(key=rank)
        except Exception:                                        # noqa: BLE001
            ...


    def current_feed(self) -> BaseFeed | None:
        """当前筛选对应的行情源（类型 → 源走注册表 ✓）

        ★ 加密 / 股票**没连就返回 None**：不能让 `CRYPTO_SPOT` 落到天勤，
          否则 `get_quote('BINANCE.BTCUSDT')` 会把行情泵带死 ✗
        ★ 期货走通道：天勤优先，CTP 兜底（或用户改成 CTP 优先）✓
        """
        kind = self.filter.get('type') or 'FUT'
        owner = _symbols.owner_of_type(kind)
        if owner == 'stocks':
            return self.stocks
        if owner == 'crypto':
            return self.cryptos
        # ★ 全球市场（Yahoo）：没连就返回 None（不能落到期货源 ✗）
        if owner == 'global':
            return getattr(self, 'globals', None)
        # ★ 实时外汇 / 贵金属（Swissquote）
        if owner == 'fx':
            return getattr(self, 'fx', None)
        # ★ MT5 券商行情
        if owner == 'mt5':
            return getattr(self, 'mt5', None)
        return self._channel_feed('futures') or self.stocks

    def _channel_feed(self, channel: str) -> BaseFeed | None:
        """通道里**第一个可用**的源（同通道按 `feeds` 顺序 = 优先级 ✓）

        期货通道同时可能有天勤（`kind='futures'`）与 CTP（`kind='ctp'`），
        默认天勤在前（`feed_priority()`），所以行情默认走天勤 ✓
        """
        for feed in list(getattr(self, 'feeds', []) or []):
            if getattr(feed, 'channel', getattr(feed, 'kind', '')) != channel:
                continue
            if getattr(feed, 'available', lambda: False)():
                return feed
        return None


    def symbol_cache(self):
        """合约清单缓存（惰性建库；失败 → ``None`` 而不是抛错 ✓）"""
        if not self._cache_ready:
            self._cache_ready = True
            try:
                from .symbol_cache import SymbolCache
                self._cache = SymbolCache()
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 合约缓存不可用: {error!r}')
                self._cache = None
        return self._cache


    def _drop_bad_subscription(self, bad) -> None:
        """把这个代码从行情源的订阅 / 缓存里彻底摘掉 ✓"""
        for feed in (getattr(self, 'futures', None),
                     getattr(self, 'stocks', None)):
            drop = getattr(feed, 'drop_symbol', None)
            if callable(drop):
                try:
                    drop(bad)
                except Exception:                                # noqa: BLE001
                    ...
        self._purge_bad_symbol(bad)

    def _pump_real_bad(self, text: str, local_names: set,
                       noise: list) -> bool:
        """这条异常里还有没有**真·合约**（需要按 warning 提示的）✓"""
        for bad in re.findall(r'\[([A-Za-z0-9_.]+)\]', text) + re.findall(r'instrument:\s*([A-Za-z0-9_.]+)', text):
            name = str(bad)
            if name.startswith('PYSDK_') or name in noise:
                continue
            if name in local_names or not looks_like_contract(name):
                continue
            return True
        return False


    def _pump_feeds(self, span: float) -> None:
        if getattr(self, '_login_busy', False):
            # ★ 登录线程正在建 TqApi / 用 api → 主线程**别碰**（会卡死 ✗）
            return
        feed_list = [feed for feed in (getattr(self, 'futures', None),
                                       getattr(self, 'stocks', None),
                                       getattr(self, 'cryptos', None))
                     if feed is not None]
        for feed in feed_list:
            self._pump_one(feed, span)


    @staticmethod
    def _quotes_all_empty(quotes) -> bool:
        """这批报价里**没有一个是有效的最新价**（盘前 / 休市 / 无行情权限 ✓）"""
        rows = [item for item in (quotes or []) if item]
        if not rows:
            return False
        for item in rows:
            if item.get('last') is not None:
                return False
        return True


    def _crypto_fallback_indices(self) -> tuple:
        """加密首页兜底：按**已启用的现货所**造 BTC/ETH/SOL/BNB ✓"""
        feed = getattr(self, 'cryptos', None)
        getter = getattr(feed, 'fallback_indices', None)
        if not callable(getter):
            return ()
        try:
            return tuple(getter(4))
        except Exception:                                        # noqa: BLE001
            return ()


    def _note_feed_health(self, feed, state: str, reason: str = '',
                          remedy: str = '', retry_at: float | None = None,
                          scope: str = 'source', error: str = '',
                          attempt: int | None = None,
                          auto_retry: bool | None = None) -> dict:
        return self._feed_health_manager().note(
            feed, state, reason=reason, remedy=remedy, retry_at=retry_at,
            scope=scope, error=error, attempt=attempt, auto_retry=auto_retry)


    def feed_windows(self):
        """共享行情窗口注册表（按 symbol / cycle / window 复用 + 5s 释放）"""
        registry = getattr(self, '_feed_window_registry', None)
        if registry is None:
            from .feed_windows import FeedWindowRegistry
            registry = self._feed_window_registry = FeedWindowRegistry(
                release_delay=5.0)
        return registry


    @staticmethod
    def _frame_stamp(frame) -> int:
        """K 线最后一根的纳秒时间戳（和 `_ind_cache` 对齐 ✓）"""
        if frame is None or len(frame) == 0:
            return 0
        try:
            value = frame['datetime'].iloc[-1]
            return int(getattr(value, 'value', value))
        except Exception:                                        # noqa: BLE001
            return 0


    def _capture_ticks(self, symbol: str, rows) -> int:
        """录制器开启时顺手落盘逐笔（异常绝不阻断行情 / 盘口 ✓）"""
        recorder = getattr(self, '_tick_recorder', None)
        if recorder is None or not recorder.running:
            return 0
        try:
            return int(recorder.capture(str(symbol or ''), list(rows or [])))
        except Exception:                                        # noqa: BLE001
            return 0

