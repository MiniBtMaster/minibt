# -*- coding: utf-8 -*-
"""symbol_search 命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

from typing import Any

from . import protocol as _protocol

__all__ = ['SearchCommands']


class SearchCommands:
    COMMANDS = {
        'symbol_search': '_on_symbol_search',
    }

    @staticmethod
    def _global_catalog_rows() -> list[dict]:
        """全球（Yahoo）+ 实时外汇（Swissquote）静态目录 → 搜索行 ✓"""
        rows: list[dict] = []
        try:
            from .global_market import catalog_rows
            rows.extend(catalog_rows())
        except Exception:                                        # noqa: BLE001
            ...
        try:
            from .fx_feed import catalog_rows as _fx_rows
            rows.extend(_fx_rows())
        except Exception:                                        # noqa: BLE001
            ...
        return rows

    def _crypto_catalog_rows(self) -> list[dict]:
        """当前已启用加密行情的全部合约（只读本地清单 / 缓存，不联网 ✓）

        全市场索引可能是加密登录之前建的（或建索引时 `feeds` 里还没有
        crypto）→ 搜索时现场合并当前 crypto feed 的合约，保证币安现货 /
        合约等品种一定搜得到（商品搜索 / 键盘精灵共用 ✓）。
        """
        from . import symbol_index as _index
        feeds: list[Any] = []
        for item in [getattr(self, 'cryptos', None),
                     *(getattr(self, 'feeds', None) or [])]:
            if item is None or getattr(item, 'kind', '') != 'crypto':
                continue
            if any(item is seen for seen in feeds):
                continue
            feeds.append(item)
        rows: list[dict] = []
        seen: set[str] = set()
        for feed in feeds:
            try:
                if not feed.available():
                    continue
            except Exception:                                    # noqa: BLE001
                continue
            for kind in _index.CRYPTO_CLASSES:
                try:
                    pairs = list(feed.exchanges(kind) or [])
                except Exception:                                # noqa: BLE001
                    pairs = []
                for exchange, label in pairs:
                    try:
                        names = list(feed.contracts(kind, exchange) or [])
                    except Exception:                            # noqa: BLE001
                        names = []
                    for symbol in names:
                        symbol = str(symbol or '').strip()
                        if not symbol or symbol in seen:
                            continue
                        seen.add(symbol)
                        try:
                            name = str(feed.name_of(symbol) or '')
                        except Exception:                        # noqa: BLE001
                            name = ''
                        if not name:
                            try:
                                from .crypto import symbols as _cs
                                _head, native, market = _cs.split_symbol(
                                    symbol)
                                name = _cs.display_name(native, market)
                            except Exception:                    # noqa: BLE001
                                name = ''
                        rows.append({
                            'symbol': symbol, 'name': name,
                            'exchange': str(exchange or ''),
                            'type': kind,
                            'market': str(label or ''),
                            'type_label': _index.TYPE_LABELS.get(kind, kind),
                        })
        return rows

    def _live_market_rows(self, rows: list[dict]) -> list[dict]:
        """索引没覆盖到的**当前可用行情源**合约（期货/股票/MT5/IB）✓

        全市场索引只登记天勤/CTP、富途、加密三类；指数旧 / 刚登录时
        搜索现场补当前 feed 的本地合约清单，保证所有已接入接口都搜得到。
        """
        from . import symbol_index as _index
        from . import symbols as _symbols
        feeds: list[Any] = []
        for item in list(getattr(self, 'feeds', None) or []):
            if item is not None and not any(item is seen for seen in feeds):
                feeds.append(item)

        def ok(item) -> bool:
            try:
                return bool(getattr(item, 'available', lambda: False)())
            except Exception:                                    # noqa: BLE001
                return False

        out: list[dict] = []
        known = {str(row.get('symbol') or '') for row in rows}
        have_types = {str(row.get('type') or '').upper() for row in rows}

        def add(symbol, name, exchange, kind, market, label='') -> None:
            symbol = str(symbol or '').strip()
            if not symbol or symbol in known:
                return
            known.add(symbol)
            out.append({
                'symbol': symbol, 'name': str(name or ''),
                'exchange': str(exchange or ''), 'type': kind,
                'market': str(market or ''),
                'type_label': str(label or
                                  _index.TYPE_LABELS.get(kind, kind)),
            })

        # ---- 期货（天勤优先，其次 CTP）：索引里完全没有期货行时才补本地清单 ----
        if not have_types & {'FUT', 'CONT_MAIN', 'INDEX'}:
            futures = next((item for item in feeds
                            if getattr(item, 'kind', '') == 'futures'
                            and ok(item)), None)
            if futures is None:
                futures = next((item for item in feeds
                                if getattr(item, 'kind', '') == 'ctp'
                                and ok(item)), None)
            if futures is not None:
                for kind in _index.FUTURES_CLASSES:
                    for exchange, label in (
                            _symbols.DEFAULT_EXCHANGES.get(kind) or []):
                        try:
                            getter = getattr(futures, 'contracts_local', None)
                            names = (getter(kind, exchange) if callable(getter)
                                     else futures.contracts(kind, exchange)) or []
                        except Exception:                        # noqa: BLE001
                            names = []
                        for symbol in names:
                            try:
                                name = futures.name_of(symbol)
                            except Exception:                    # noqa: BLE001
                                name = ''
                            add(symbol, name, exchange, kind, label)

        # ---- 股票：索引里没有股票行时，补当前富途本地清单 ----
        if 'STOCK' not in have_types:
            stocks = next((item for item in feeds
                           if getattr(item, 'kind', '') == 'stocks'
                           and ok(item)), None)
            if stocks is not None:
                for exchange, label in (
                        _symbols.DEFAULT_EXCHANGES.get('STOCK') or []):
                    try:
                        items = stocks.stock_rows(exchange) or []
                    except Exception:                            # noqa: BLE001
                        items = []
                    for item in items:
                        add(str(item.get('symbol') or ''),
                            str(item.get('name') or ''),
                            exchange, 'STOCK', label)

        # ---- MT5 / IB（全市场索引本来就不收录，连上就现场补 ✓）----
        for feed in feeds:
            kind = str(getattr(feed, 'kind', '') or '')
            if kind == 'mt5' and ok(feed):
                for exchange, label in feed.exchanges('MT5_CFD') or []:
                    try:
                        names = feed.contracts('MT5_CFD', exchange) or []
                    except Exception:                            # noqa: BLE001
                        names = []
                    for symbol in names:
                        try:
                            name = feed.name_of(symbol)
                        except Exception:                            # noqa: BLE001
                            name = ''
                        add(symbol, name, exchange, 'MT5_CFD', label)
            elif kind == 'ib' and ok(feed):
                for exchange, label in feed.exchanges('IB_FUT') or []:
                    try:
                        names = feed.contracts('IB_FUT', exchange) or []
                    except Exception:                            # noqa: BLE001
                        names = []
                    for symbol in names:
                        try:
                            name = feed.name_of(symbol)
                        except Exception:                            # noqa: BLE001
                            name = ''
                        add(symbol, name, exchange, 'IB_MKT', label)
        return out

    def _search_candidates(self) -> list[dict]:
        """商品搜索 / 键盘精灵共用的全量候选 ✓

        全市场索引 ∪ 缓存池 ∪ 全球 / 外汇静态目录 ∪ 当前加密行情合约
        ∪ 当前可用行情源（期货 / 股票 / MT5 / IB）本地合约。
        这样索引没建好、索引旧、或刚登录新行情源时也能搜到全部接口。
        """
        from . import symbol_index as _index
        rows = list(self.symbol_index() or [])
        rows.extend(self._live_market_rows(rows))
        known = {str(row.get('symbol') or '') for row in rows}
        extra_sets = [self.search_pool(), self._global_catalog_rows(),
                      self._crypto_catalog_rows()]
        for extra in extra_sets:
            for item in extra:
                symbol = str(item.get('symbol') or '').strip()
                if not symbol or symbol in known:
                    continue
                known.add(symbol)
                kind = str(item.get('type') or '')
                rows.append({
                    'symbol': symbol,
                    'name': str(item.get('name') or ''),
                    'exchange': str(item.get('exchange') or ''),
                    'type': kind,
                    'market': str(item.get('market') or ''),
                    'type_label': str(item.get('type_label') or
                                       _index.TYPE_LABELS.get(kind, kind)),
                    # ★ 别名要带过来（全球 / 外汇的中文关键词）✓
                    'keywords': str(item.get('keywords') or ''),
                })
        for row in rows:
            if not str(row.get('type_label') or ''):
                kind = str(row.get('type') or '')
                row['type_label'] = _index.TYPE_LABELS.get(kind, kind)
        # ★ 期货主力标记：只加元数据，绝不改 symbol 字符串 ✓
        try:
            mains = self.main_contract_symbols()
        except Exception:                                        # noqa: BLE001
            mains = set()
        for row in rows:
            row['main'] = bool(str(row.get('symbol') or '') in mains)
        return rows

    def _on_symbol_search(self, payload) -> None:
        """输入框 → 匹配**全市场**合约（代码 / 名称，前缀优先 ✓）

        和 miniqt 的「商品代码搜索」一样：**不分当前报价页的类型/交易所**，
        期货（FUT / 主连 / 指数）+ 股票（沪/深/港/美）+ 加密 + 全球一起搜 ✓

        第一次搜索时才建全市场索引（后台线程；不在 tick 里自动建 ✓）
        """
        from . import symbol_index as _index

        self.refresh_symbol_index()

        text = str(payload.get('text') or '').strip().lower()
        market = str(payload.get('market') or '')
        rows = self._search_candidates()
        if rows:
            items = _index.search(rows, text, market)
            for item in items:
                if not str(item.get('name') or ''):
                    item['name'] = self._name_of(
                        str(item.get('symbol') or ''))
                # ★ 索引分支以前不填 type_label → 全球品种（GLOBAL_INDEX 等）
                #   在结果里没有中文类型标签 ✗
                if not str(item.get('type_label') or ''):
                    kind = str(item.get('type') or '')
                    item['type_label'] = _index.TYPE_LABELS.get(kind, kind)
            self.push({'type': 'symbol_search',
                       'items': items,
                       'markets': _index.markets_payload(),
                       'market': market,
                       'total': len(rows),
                       'loading': bool(getattr(self, '_symbol_building',
                                               False))})
            return
        pool = self.search_pool()
        # ★ 索引还没建好时，全球目录也要在（否则搜不到 SPX ✗）
        known_p = {str(row.get('symbol') or '') for row in pool}
        extra_p = [row for row in self._global_catalog_rows()
                   if row.get('symbol') not in known_p]
        if extra_p:
            pool = list(pool) + extra_p
        if not text:
            items = pool[:50]
        else:
            def score(item):
                symbol = item['symbol'].lower()
                name = item['name'].lower()
                if symbol.startswith(text):
                    return (0, symbol)
                if text in symbol:
                    return (1, symbol)
                if name.startswith(text):
                    return (2, name)
                if text in name:
                    return (3, name)
                return (9, symbol)

            matched = [item for item in pool if score(item)[0] < 9]
            matched.sort(key=score)
            items = matched[:50]
        from . import symbol_index as _index
        for item in items:
            if not str(item.get('name') or ''):
                item['name'] = self._name_of(str(item.get('symbol') or ''))
            item['type_label'] = _index.TYPE_LABELS.get(
                str(item.get('type') or ''), str(item.get('type') or ''))
        self.push({'type': 'symbol_search', 'items': items,
                   'markets': _index.markets_payload(),
                   'market': market,
                   'total': len(pool),
                   'loading': bool(getattr(self, '_symbol_building', False)),
                   'indexed': False})

    def search_pool(self) -> list[dict]:
        """所有类型/交易所的合约（缓存优先，不额外联网 ✓）"""
        if self._search_pool:
            return self._search_pool
        pool: list[dict] = []
        seen = set()
        cache = self.symbol_cache()
        keys = list(cache.keys()) if cache is not None else []
        for key in keys:
            try:
                rows = cache.get(key) or []
            except Exception:                                    # noqa: BLE001
                rows = []
            kind, _, exchange = key.partition(':')
            for row in rows:
                symbol = str(row.get('symbol') or '')
                if not symbol or symbol in seen:
                    continue
                seen.add(symbol)
                pool.append({'symbol': symbol,
                             'name': str(row.get('name') or ''),
                             'exchange': exchange,
                             'type': kind})
        for row in self._last_rows.values():
            symbol = str(row.get('symbol') or '')
            if not symbol or symbol in seen:
                continue
            seen.add(symbol)
            pool.append({'symbol': symbol, 'name': str(row.get('name') or ''),
                         'exchange': str(row.get('exchange') or ''),
                         'type': str(self.filter.get('type') or '')})
        # ★ 全球（Yahoo）静态目录也算「合约」（`symbol_issue` 也靠这里判 known ✓）
        for row in self._global_catalog_rows():
            symbol = str(row.get('symbol') or '')
            if not symbol or symbol in seen:
                continue
            seen.add(symbol)
            pool.append(row)
        self._search_pool = pool
        return pool


    def refresh_symbol_index(self, force: bool = False) -> None:
        """**增量更新**索引：只补新上市 / 新标的（不必整天重建 ✓）

        已有索引 → `symbol_index.refresh()`（增量）；没有 → 全量。
        `force=True` 时无视节流（命令 / `--check` 用 ✓）。
        """
        import time as _time

        from . import symbol_index as _index
        if _index.disabled():                  # 测试 / 断网：不建索引 ✓
            return
        now = _time.monotonic()
        last = getattr(self, '_symbol_refresh_at', 0.0)
        if not force and now - last < 3600:      # 一小时最多一次 ✓
            return
        if getattr(self, '_symbol_building', False):
            return
        # ★ 索引**在主线程分批建**（每拍一个市场）：跨线程碰 tqsdk 会和
        #   主线程 `pump()` 抢锁 → 界面卡死（实盘实测 ✗）
        if not hasattr(self, '_symbol_rows'):
            self._symbol_rows = _index.load() or []
        try:
            # ★ `local_only=True`：只读已下载的合约字典，绝不触发网络查询
            #   （`query_quotes` 实盘会阻塞 30 秒 → 界面卡几分钟 ✗）
            # ★ 传 callable 而不是此刻的列表：分批建索引期间登录了加密 /
            #   切换了行情源，后续批次也能看到最新的 `self.feeds` ✓
            self._index_jobs = _index.batches(lambda: self.feeds, local_only=True)
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'合约索引准备失败：{error!r}', 'warning')
            return
        self._symbol_refresh_at = now
        self._symbol_building = True
        # `force=True`（命令 / 搜索触发）= 用户明确要求 → 不等空闲，立刻建 ✓
        self._index_forced = bool(force)
        self.push_log('开始建立全市场合约索引（后台分批，慢一点但不会卡 ✓）',
                      'info')

