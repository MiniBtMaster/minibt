"""报价页命令（从 `app.py` 拆出的第二个域）。

包含：分类/类型/交易所筛选、合约清单加载与缓存、报价行刷新、
行模型缓存落盘、可见集合（`visible`）处理。

字段（`filter` / `visible` / `_last_rows` / `_quote_cache` 等）仍在
`Desk.__init__` 初始化；这里只放方法，通过多继承混入 `Desk`。
"""
from __future__ import annotations

import json
import os
import time
from typing import ClassVar

from . import protocol as _protocol
from . import symbols as _symbols
from .feeds import FuturesFeed, offline_rows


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
        label = f'{self.filter.get("type") or ""} · ' \
                f'{self.filter.get("exchange") or ""}'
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
            return list(rows)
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
        return out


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
        return rows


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
        current = str(self.filter.get('exchange') or '') or (
            exchanges[0][0] if exchanges else '')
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
        self.filter.update({'market': market, 'type': kind,
                            'exchange': str(payload.get('exchange') or ''),
                            'text': str(payload.get('text') or '')})
        if changed_market:
            self.push(_protocol.patch_chips(
                _symbols.chips(_symbols.types_for(market)), kind))
        if changed_type:
            exchanges = self._exchanges_for(kind)
            self.filter['exchange'] = exchanges[0][0] if exchanges else ''
            self.push(_protocol.patch_chips(_symbols.chips(exchanges),
                                            self.filter['exchange'],
                                            exchanges=True))
        elif not self.filter['exchange']:
            exchanges = self._exchanges_for(kind)
            self.filter['exchange'] = exchanges[0][0] if exchanges else ''
        self.reload_rows()

    # -------------------------------------------------------- 指标

    COMMANDS: ClassVar[dict[str, str]] = {
        'visible': '_on_visible',
        'filter': '_on_filter',
        'quote_chips': '_on_quote_chips',
    }
