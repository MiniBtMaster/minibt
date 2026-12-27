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

    def _on_symbol_search(self, payload) -> None:
        """输入框 → 匹配**全市场**合约（代码 / 名称，前缀优先 ✓）

        和 miniqt 的「商品代码搜索」一样：**不分当前报价页的类型/交易所**，
        期货（FUT / 主连 / 指数）+ 股票（沪/深/港/美）一起搜 ✓

        第一次搜索时才建全市场索引（后台线程；不在 tick 里自动建 ✓）
        """
        from . import symbol_index as _index

        self.refresh_symbol_index()

        text = str(payload.get('text') or '').strip().lower()
        market = str(payload.get('market') or '')
        rows = self.symbol_index()
        if rows:
            # 索引 ∪ 缓存池（索引可能旧 / 缺新合约，缓存里看过的也要能搜到 ✓）
            known = {row['symbol'] for row in rows}
            for item in self.search_pool():
                if item.get('symbol') and item['symbol'] not in known:
                    rows = rows + [{'symbol': item['symbol'],
                                    'name': item.get('name') or '',
                                    'exchange': item.get('exchange') or '',
                                    'type': item.get('type') or '',
                                    'market': '', 'type_label': '',
                                    # ★ 别名要带过来（全球 / 外汇的中文关键词）✓
                                    'keywords': item.get('keywords') or ''}]
                    known.add(item['symbol'])
            # ★ 全球（Yahoo）目录：静态零成本 → 一起进索引（搜 `spx` / `s&p` ✓）
            known_g = {str(row.get('symbol') or '') for row in rows}
            extra_g = [row for row in self._global_catalog_rows()
                       if row.get('symbol') not in known_g]
            if extra_g:
                rows = list(rows) + extra_g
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
            self._index_jobs = _index.batches(self.feeds, local_only=True)
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'合约索引准备失败：{error!r}', 'warning')
            return
        self._symbol_building = True
        # `force=True`（命令 / 搜索触发）= 用户明确要求 → 不等空闲，立刻建 ✓
        self._index_forced = bool(force)
        self.push_log('开始建立全市场合约索引（后台分批，慢一点但不会卡 ✓）',
                      'info')

