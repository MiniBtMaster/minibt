# -*- coding: utf-8 -*-
"""HomeCommands（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import json
import threading
import time
from typing import Any
from . import protocol as _protocol
from . import symbols as _symbols
from .app_helpers import (
    _is_stock, _compact_num, HOME_FUTURES_INDICES, HOME_FUTURES_WATCH,
    HOME_CRYPTO_INDICES, HOME_STOCK_INDICES, HOME_STOCK_WATCH,
    _home_global_groups)
from .feeds import pick_feed

__all__ = ['HomeCommands']


class HomeCommands:
    COMMANDS = {
        'default_realtime': '_on_default_realtime',
        'home': '_on_home',
        'home_main': '_on_home_main',
        'home_preview': '_on_home_preview',
        'home_refresh': '_on_home_refresh',
        'home_symbols': '_on_home_symbols',
    }

    def _on_default_realtime(self, payload=None) -> None:
        """「＋ → 实时图表」没有合约时：取主力 + 上期所第一个合约 ✓

        优先读全市场索引（本地 sqlite，秒回）；索引还没好时读 symbol_cache；
        最后兜底到上期所主力螺纹 `KQ.m@SHFE.rb`，保证不会打开空白页。
        """
        # 实时图表只有在**天勤已连接**时才能正常拉 K 线；没连 → 空白图表
        futures = getattr(self, 'futures', None)
        if futures is None or not getattr(futures, 'available', lambda: False)():
            self.push({'type': 'default_realtime', 'symbol': '', 'name': ''})
            return
        symbol = ''
        name = ''
        try:
            rows = self.symbol_index() or []
        except Exception:                                        # noqa: BLE001
            rows = []
        for row in rows:
            if str(row.get('type') or '').upper() != 'CONT_MAIN':
                continue
            if str(row.get('exchange') or '').upper() != 'SHFE':
                continue
            symbol = str(row.get('symbol') or '')
            name = str(row.get('name') or '')
            if symbol:
                break
        if not symbol:
            cache = self.symbol_cache()
            if cache is not None:
                try:
                    cached = cache.get('CONT_MAIN:SHFE') or []
                except Exception:                                # noqa: BLE001
                    cached = []
                for row in cached:
                    symbol = str(row.get('symbol') or '')
                    name = str(row.get('name') or '')
                    if symbol:
                        break
        if not symbol:
            feed = self.futures
            getter = getattr(feed, 'contracts', None)
            if callable(getter):
                try:
                    candidates = list(getter('CONT_MAIN', 'SHFE') or [])
                except Exception:                                # noqa: BLE001
                    candidates = []
                if candidates:
                    symbol = str(candidates[0])
                    try:
                        name = str(feed.name_of(symbol) or '')
                    except Exception:                            # noqa: BLE001
                        name = ''
        if not symbol:
            # ★ 不要再用 `KQ.m@SHFE.rb` 兜底：天勤某些时点会把它映射到
            #   服务端已不存在的 `rb2701`，订阅后 wait_update 直接抛
            #   GraphQL 错误 → 整个行情泵被拖死（本轮实测 ✗）。
            #   实在没有合约就打开空白图表 + 商品搜索。
            self.push({'type': 'default_realtime', 'symbol': '',
                       'name': ''})
            return
        self.push({'type': 'default_realtime', 'symbol': symbol,
                   'name': name})


    def _on_home(self, payload) -> None:
        """首页可见性：可见才推 home 补丁（不可见时 tick 不刷）✓

        ★ 用户 2026-12-09「启动时省略号不动，界面像卡住」——事件日历
        （AkShare 冷启动实测 **578ms**）以前算在首帧里 → Qt 主线程被占满，
        启动动画停住 ✗。现在：先推**不含 events** 的首页（毫秒级），日历在
        后台抓完再推 `home_calendar` 补丁（前端 `home.setCalendar` ✓）
        """
        self._home_active = bool((payload or {}).get('active', True))
        if not self._home_active:
            return
        self._home_at = 0.0
        self.push(self.home_payload(full=True, with_events=False))
        self._refresh_home_events_async()


    def _on_home_main(self, payload) -> None:
        """首页「主力」分类：某交易所的主力合约（**先读缓存**，没有再查 ✓）

        `query_cont_quotes` 在实盘会阻塞 → 缓存优先；查到的结果写回缓存，
        下次秒开 ✓
        """
        exchange = str((payload or {}).get('exchange') or 'CFFEX').upper()
        cache = self.symbol_cache()
        key = f'CONT_MAIN:{exchange}'
        rows = []
        if cache is not None:
            try:
                rows = list(cache.get(key) or [])
            except Exception:                                    # noqa: BLE001
                rows = []
        if not rows:
            # ★ 市场全景 / 主力始终由**天勤**负责；不能跟报价页筛选
            #   （股票页时 current_feed 是富途，会取不到主力 ✗）
            feed = self.futures or self.current_feed()
            getter = getattr(feed, 'contracts', None)
            if callable(getter):
                try:
                    symbols = list(getter('CONT_MAIN', exchange) or [])
                except Exception as error:                       # noqa: BLE001
                    self.push_log(f'主力（{exchange}）取合约失败：{error!r}',
                                  'warning')
                    symbols = []
                rows = [_symbols.row(symbol=symbol,
                                     name=getattr(feed, 'name_of', lambda s: '')(
                                         symbol) or '')
                        for symbol in symbols]
                if rows and cache is not None:
                    try:
                        cache.put(key, rows)
                    except Exception:                            # noqa: BLE001
                        ...
        self._remember_main_indices(rows)
        if not rows and self.futures is not None:
            self._home_main_retry_exchange = exchange
            self._home_main_retry_at = time.monotonic() + 2.0
        else:
            self._home_main_retry_exchange = ''
            self._home_main_retry_at = 0.0
        # ★ 带上报价（复用 `_last_rows` 缓存；缺的最多补拉 12 个 ✓）
        pairs = [(str(row.get('symbol') or ''), str(row.get('name') or ''))
                 for row in rows]
        quoted = self._home_rows(
            pairs, full=False, allow_spark=False,
            limit=12 if self._real_account else 200)
        # 这些合约也并进首页刷新（每 2 秒更新价格 ✓）
        extra = [symbol for symbol, _ in pairs if symbol]
        self._home_extra = list(dict.fromkeys(
            [item for item in (self._home_extra or [])
             if item not in extra] + extra))[:200]
        self.push({'type': 'home_main', 'exchange': exchange,
                   'rows': quoted})


    def _on_home_preview(self, payload) -> None:
        """首页「迷你图」：返回最近 200 根 K 线（在线 / 本地静态 ✓）"""
        symbol = str((payload or {}).get('symbol') or '')
        if not symbol:
            return
        try:
            cycle = int((payload or {}).get('cycle') or 300)
        except (TypeError, ValueError):
            cycle = 300
        cycle = cycle if cycle > 0 else 300
        # ★ 前端说「这是本地数据」→ **直接**读本地静态 CSV（永不碰在线行情 ✓）
        #   用户 2026-12-23：本地数据集`l2609_60` 曾被当天勤合约订阅 →
        #   行情泵每拍 `contains non-existent instrument` 告警 ✗
        if (payload or {}).get('local'):
            self._push_local_home_preview(symbol, cycle)
            return
        if not self._online_symbols([symbol], check_local=True):
            self._push_local_home_preview(symbol, cycle)
            return                           # 本地 CSV：只读本地静态数据 ✓
        feed = pick_feed(self.feeds, symbol)
        bars: list[dict] = []
        if feed is not None and feed.available():
            try:
                frame = feed.klines(symbol, cycle, 200)
                bars = _protocol.bars_from_frame(frame)
            except Exception:                                    # noqa: BLE001
                bars = []
        self.push({'type': 'home_preview', 'symbol': symbol,
                   'cycle': cycle, 'bars': bars[-200:],
                   # ★ `pending` = 数据还没到（天勤刚订阅时是占位表）→
                   #   前端会 1.5 秒后自动重试，不会永远停在迷你折线 ✓
                   'pending': not bars})


    def _push_local_home_preview(self, symbol: str, cycle: int) -> None:
        """首页迷你图：本地 CSV 直接读静态 JSON（不联网、不订阅 ✓）"""
        try:
            store = self.local_store()
            resolved = store.resolve_name(symbol) or symbol
            info = store.info(resolved)
            name = str(info.get('name') or resolved)
            preview = getattr(store, 'preview_bars', None)
            if callable(preview):
                bars = preview(name, 200)
            else:                                                # 老 LocalStore 兼容
                frame = store.frame(name)
                bars = _protocol.bars_from_frame(frame, 200)
            duration = int(info.get('duration') or 0)
            rows = int(info.get('rows') or 0)
        except Exception:                                    # noqa: BLE001
            return
        payload = {'type': 'home_preview', 'symbol': symbol,
                   'cycle': cycle, 'bars': bars[-200:],
                   'pending': False, 'local': True, 'name': name}
        if duration > 0:
            payload['duration'] = duration
        if rows > 0:
            payload['rows'] = rows
        self.push(payload)


    def _on_home_refresh(self, _payload=None) -> None:
        self._home_at = 0.0
        self.push(self.home_payload(full=True))


    def _on_home_symbols(self, payload) -> None:
        symbols = (payload or {}).get('symbols') or []
        if not isinstance(symbols, (list, tuple)):
            symbols = [symbols]
        # ★ 收藏 / 各分组加入的合约 → 记住，之后每 2 秒跟着首页刷新 ✓
        #   ★ 本地 CSV 名 / 非合约代码：跳过，不进入在线行情订阅 ✓
        items = self._online_symbols(symbols, check_local=True)[:200]
        self._home_extra = list(items)
        if not items:
            return
        self.push(self.home_payload(symbols=items))

    def _home_rows(self, pairs, *, full: bool = False,
                   allow_spark: bool = None,
                   limit: int = 200,
                   refresh: bool = True) -> list[dict]:
        """首页行：**先用行情报价里已取到的报价**，没有再补拉（最多 12 个 ✓）

        这样首页和「行情报价」是同一份数据（用户要求），也不会因为再发一轮
        请求把实盘卡住 ✓
        """
        pairs = [(str(symbol), str(name or '')) for symbol, name in pairs]
        if not pairs:
            return []
        by_symbol: dict[str, dict] = {}
        if not refresh:
            for symbol, _ in pairs:
                cached = self._last_rows.get(symbol)
                if cached and cached.get('last') is not None:
                    by_symbol[symbol] = dict(cached)
        # ★ 首页自选每 2 秒刷新时必须重新取行情；以前全部命中
        #   `_last_rows` 缓存 → 股票自选永远停在第一次报价 ✗
        missing = [(symbol, name) for symbol, name in pairs
                   if refresh or symbol not in by_symbol]
        missing = missing[:max(0, int(limit))]
        if missing:
            buckets: dict[Any, list[tuple]] = {}
            for symbol, name in missing:
                # ★ 股票源没连 → **不要**退回当前（可能是天勤）源：
                #   否则 TqSdk 会收到 SSE.601988 并报“账户不支持行情”✗
                feed = pick_feed(self.feeds, symbol)
                if feed is None:
                    continue
                buckets.setdefault(feed, []).append((symbol, name))
            for feed, items in buckets.items():
                if feed is None:
                    continue
                try:
                    quotes = feed.quotes([symbol for symbol, _ in items])
                except Exception:                                # noqa: BLE001
                    quotes = []
                # ★ 行级元数据（source / delay）→ 首页也能标「延迟」✓
                try:
                    caps = dict(getattr(feed, 'capabilities', lambda: {})()
                                or {})
                except Exception:                                # noqa: BLE001
                    caps = {}
                fb_source = str(caps.get('source')
                                or getattr(feed, 'kind', ''))
                fb_delay = (str(caps.get('publish_delay') or '')
                            if caps.get('delayed') else '')
                for item in quotes or []:
                    if not item:
                        continue
                    if not item.get('source'):
                        item['source'] = fb_source
                    if fb_delay and not item.get('delay'):
                        item['delay'] = fb_delay
                    symbol = str(item.get('symbol') or '')
                    by_symbol[symbol] = item
                    # ★ 顺手缓存 → 下次只补**还没报价**的 12 个（否则永远
                    #   在补同一批 ✗，主力 40 个合约要滚很久才有价格）
                    if symbol and item.get('last') is not None:
                        self._last_rows[symbol] = item
        rows = []
        for symbol, fallback_name in pairs:
            item = dict(by_symbol.get(symbol) or {})
            name = str(item.get('name') or fallback_name or '')
            if not name:
                name = self._name_of(symbol) or symbol
            item['symbol'] = symbol
            item['name'] = name
            if item.get('decimals') is None:
                item['decimals'] = self.decimals_of(symbol)
            spark = self._spark.get(symbol)
            # ★ 只在**首页可见**时才现算 spark，且最多 4 个（实测：实盘给
            #   16 个合约拉 K 线会卡很久 ✗）；其余用缓存 ✓
            #   `allow_spark` 由调用方决定：**市场全景 4 张卡**即使实盘也允许
            #   （实测每个 0.1~0.2 秒 ✓），自选行则实盘不拉 ✓
            allow = (not getattr(self, '_real_account', False)
                     if allow_spark is None else bool(allow_spark))
            if full and not spark and len(by_symbol) <= 4 and allow:
                try:
                    spark = self.spark_values(symbol, 32)
                except Exception:                                # noqa: BLE001
                    spark = []
            if spark:
                item['spark'] = spark
            rows.append(item)
        return rows


    def home_signals(self, rows: list[dict]) -> list[dict]:
        """首页「今日信号」：用真实涨跌幅 / 成交量生成，不编造策略信号 ✓"""
        valid = [item for item in rows
                 if item.get('last') is not None
                 and item.get('chg_pct') is not None]
        if not valid:
            return []
        ranked = sorted(valid, key=lambda item: float(
            item.get('chg_pct') or 0))
        picked: list[dict] = []
        seen = set()

        def add(item, tone, badge, text):
            symbol = str(item.get('symbol') or '')
            if symbol in seen:
                return
            seen.add(symbol)
            picked.append({
                'tone': tone, 'badge': badge, 'symbol': symbol,
                'name': str(item.get('name') or ''),
                'text': text,
                'meta': f"{item.get('chg_pct', 0):+.2f}% · 成交 "
                        f"{_compact_num(item.get('volume'))}",
                'time': str(item.get('quote_time') or ''),
            })

        for item in ranked[-2:][::-1]:
            add(item, 'blue', '强势',
                f"涨幅 {float(item.get('chg_pct') or 0):+.2f}%")
        if ranked:
            add(ranked[0], 'amber', '回落',
                f"跌幅 {float(ranked[0].get('chg_pct') or 0):+.2f}%")
        vol = sorted(valid, key=lambda item: -float(item.get('volume') or 0))
        if vol:
            add(vol[0], 'violet', '活跃',
                f"成交量 {_compact_num(vol[0].get('volume'))}")
        return picked[:3]

    def home_account(self) -> dict[str, Any]:
        """首页账户卡：快期模拟 / 富途模拟可切换 ✓

        两个账户可能同时在线；账户卡用 `home_account_kind` 决定显示哪个。
        没登录的那个选项不可用（前端置灰）。
        """
        catalog = self.account_catalog()
        active_key = self.home_key()
        # ★ 选项 = **统一目录**（快期模拟 / 富途模拟 / TqAccount）✓
        choices = [{'key': item['key'], 'label': item['label'],
                    'kind': item['kind'], 'available': item['available']}
                   for item in catalog]
        # ★ 一律以 `active_account_key()` 为准（它已经保证是"可用"的 key）——
        #   以前这里还有一层 `selected not in available` 的兜底，会把 selected
        #   改回 futures，而 key 仍是 real → 标签是实盘、数值是模拟 ✗
        selected = 'stocks' if active_key == 'futu' else 'futures'
        self._home_account_kind = selected
        stock_symbol_default = 'SH.600000'
        futures_symbol_default = HOME_FUTURES_INDICES[0][0]
        view = self.account_view()
        summary: dict[str, Any] = {}
        if view is not None:
            try:
                if selected == 'futures':
                    symbol = next((name for name in self.tabs
                                   if not _is_stock(name)),
                                  futures_symbol_default)
                    summary = view.summary(symbol, active_key)
                else:
                    symbol = next((name for name in self.tabs
                                   if _is_stock(name)), stock_symbol_default)
                    summary = view.summary(symbol, active_key)
            except Exception as error:                           # noqa: BLE001
                self.push_log(
                    f'读取账户摘要失败（{selected}）：{error!r}', 'warning')
                summary = {}
        label = next((item['label'] for item in choices
                      if item['key'] == active_key), '快期模拟')
        result = dict(summary or {})
        result.update({
            'kind': selected,
            'key': active_key,
            'label': label,
            'labels': [item['label'] for item in choices],
            'index': [item['key'] for item in choices].index(active_key)
            if active_key in [item['key'] for item in choices] else 0,
            'choices': choices,
            'active': active_key,
        })
        return result


    def home_payload(self, *, full: bool = True, symbols=None,
                     with_events: bool = True,
                     light: bool = False) -> dict[str, Any]:
        """首页补丁：连接状态 + 指数 + 自选 + 信号 + 账户 ✓

        ``with_events=False``：不拉事件日历（每 2 秒的 `home_update` 用）——
        日历只在打开 / 切回首页、点刷新时更新，这样滚动位置也不会被
        周期性重绘顶回顶部（用户 2026-11-24 实测 ✗）。

        ``light=True``：首页**不可见**（看盘页右侧自选还需要价格）→ 只用
        已有报价缓存拼自选行，跳过全球面板 / 信号 / 账户 / 行情重拉 ✓
        """
        markets = self.market_map()
        if symbols is not None:
            clean = self._online_symbols(symbols, check_local=True)
            rows = self._home_rows([(str(item), '') for item in clean],
                                   full=False)
            return {'type': 'home_symbols', 'rows': rows}
        source, index_pairs, watch_pairs = self._home_pairs()
        if light:
            watchlist = []
            if self._home_extra:
                extra_pairs = [(symbol, '')
                               for symbol in self._online_symbols(
                                   self._home_extra, check_local=True)[:200]]
                if extra_pairs:
                    watchlist = self._home_rows(
                        extra_pairs, full=False, refresh=False)
            return {'type': 'home', 'markets': markets,
                    'source': source, 'watchlist': watchlist,
                    'indices': [], 'empty': False}
        if not source:
            payload = {'type': 'home', 'markets': markets, 'empty': True,
                       'indices': [], 'watchlist': [], 'signals': [],
                       # ★ 没有国内行情源时**照样给全球面板**（Yahoo 免费）✓
                       'global': self.global_payload(full=full),
                       'account': {}}
            if with_events:
                payload['events'] = self.home_events()
            return payload
        indices = self._home_rows(index_pairs, full=full,
                                  allow_spark=True)
        watchlist = self._home_rows(watch_pairs, full=full)
        # ★ 收藏 / 各分组手动加入的合约也并进自选（实时跟着刷 ✓）
        if self._home_extra:
            known = {str(item.get('symbol')) for item in watchlist}
            extra_pairs = [(symbol, '')
                           for symbol in self._online_symbols(self._home_extra)
                           if symbol not in known][:200]
            if extra_pairs:
                watchlist = watchlist + self._home_rows(extra_pairs,
                                                        full=full)
        if source == 'stocks' and indices and not any(
                item.get('last') is not None for item in indices):
            indices = watchlist[:4]
        payload = {
            'type': 'home',
            'markets': markets,
            'source': source,
            'indices': indices,
            'watchlist': watchlist,
            # ★ 全球市场（Yahoo）：全球指数 / 外汇 / 商品 / 美债 / 加密 ✓
            'global': self.global_payload(full=full),
            # 自选为空时（默认）用**市场全景**的行情算信号 ✓
            'signals': self.home_signals(watchlist or indices),
            'account': self.home_account(),
            'empty': False,
        }
        if with_events:
            payload['events'] = self.home_events()
        return payload

    def global_payload(self, *, full: bool = False) -> dict[str, Any]:
        """首页「全球市场」面板：分组 + 行情行 ✓

        * 数据来自 `GlobalFeed`（Yahoo，免费只读，**延迟 15~30 分钟**）；
        * `_home_rows()` 只读 GlobalFeed 的内存缓存（后台线程去拉 HTTP）
          → 主线程不会被网络卡住 ✓；
        * 没连/离线时 `available=False`，前端只显示一行提示 ✓。
        """
        feed = getattr(self, 'globals', None)
        available = bool(feed is not None
                         and getattr(feed, 'available', lambda: False)())
        if not available:
            return {'available': False, 'groups': [], 'source': 'Yahoo',
                    'delayed': True,
                    'note': '全球行情未启用（Yahoo；离线 / 已关闭）',
                    'note_en': 'Global markets (Yahoo) unavailable (offline / disabled)'}
        try:
            feed.warm()              # 把面板里的品种排进后台刷新队列 ✓
        except Exception:                                        # noqa: BLE001
            ...
        try:
            from .global_market import GROUP_NAMES_EN as _names_en
        except Exception:                                        # noqa: BLE001
            _names_en = {}
        # ★ 实时外汇 / 贵金属（Swissquote BBO）→ 排在最前面（真实时一档）✓
        groups: list[dict[str, Any]] = []
        try:
            fx_feed = getattr(self, 'fx', None)
            if fx_feed is not None and getattr(
                    fx_feed, 'available', lambda: False)():
                from .fx_feed import FX_GROUPS as _FX_GROUPS
                from .fx_feed import GROUP_NAMES_EN as _FX_EN
                from .fx_feed import INSTRUMENTS as _FX_INSTR
                fx_feed.warm()
                fx_groups = []
                for name, symbols in _FX_GROUPS:
                    pairs = tuple((item, str((_FX_INSTR.get(item) or {})
                                             .get('name') or item))
                                  for item in symbols)
                    try:
                        fx_rows = self._home_rows(list(pairs), full=full,
                                                  allow_spark=False)
                    except Exception:                        # noqa: BLE001
                        fx_rows = []
                    fx_groups.append({'name': name,
                                      'name_en': str(_FX_EN.get(name) or name),
                                      'items': fx_rows,
                                      'live': True})
                groups = fx_groups + list(groups)
        except Exception:                                        # noqa: BLE001
            ...
        for name, pairs in _home_global_groups():
            try:
                rows = self._home_rows(list(pairs), full=full,
                                       allow_spark=False)
            except Exception:                                    # noqa: BLE001
                rows = []
            groups.append({'name': name,
                           'name_en': str(_names_en.get(name) or name),
                           'items': rows})
        status: dict[str, Any] = {}
        try:
            status = dict(feed.status() or {})
        except Exception:                                        # noqa: BLE001
            status = {}
        return {
            'available': True,
            'groups': groups,
            'source': 'Yahoo Finance',
            # ★ 必须让用户知道这不是实时数据（分钟线延迟 15~30 分钟 ✓）
            'delayed': True,
            'delay_note': '延迟约 15~30 分钟',
            'updated': float(status.get('updated') or 0.0),
            'error': str(status.get('error') or ''),
        }

    def _home_pairs(self):
        """首页指数 / 自选合约：**优先直接用行情报价里的合约**（用户要求 ✓）

        以前用写死的 `KQ.m@…`（主连）+ 固定清单：
        * 主连不能交易、实盘还打不开图 ✗
        * 首页要再发一轮报价请求（慢 / 会卡）✗
        现在直接用「行情报价当前列表」里**已经有报价**的合约（同源 ✓）：
        按成交量取前几个做「市场全景」，其余做「自选」；列表为空才回退写死清单。
        """
        markets = self.market_map()
        # ★ 市场全景：期货 = **主力 · 中金所**前 4 个（用户要求 ✓）
        #   只有股票时用股票指数 / 龙头 ✓
        if markets['futures'] or markets.get('ctp'):
            indices = (tuple(self._main_indices)
                       or self._live_main_indices()
                       or self._cached_main_indices()
                       or self._ctp_main_indices()
                       or HOME_FUTURES_INDICES)
            source = 'futures'
        elif markets.get('crypto'):
            indices = (self._crypto_main_indices()
                       or self._crypto_fallback_indices()
                       or HOME_CRYPTO_INDICES)
            source = 'crypto'
        elif markets['stocks']:
            indices = HOME_STOCK_INDICES
            source = 'stocks'
        else:
            return '', (), ()
        # ★ 自选**不再**用后端默认清单（用户要求：除收藏 / 最近打开外，
        #   所有自选都由用户在「行情报价 → 右键 → 加入自选」里添加 ✓）
        #   自选行由 `_home_extra`（收藏 + 用户加入的）补 ✓
        return source, indices[:4], ()

    def _refresh_home(self) -> None:
        """首页 / 图表页可见时，每 2 秒更新一次价格 / 信号（不拉全市场）✓"""
        if not self._home_active and not self._chart_visible():
            return
        now = time.monotonic()
        if now - self._home_at < 2.0:
            return
        self._home_at = now
        # 主力列表当时为空（TqSdk symbols 还没下来）→ 自动补查一次 ✓
        retry = str(getattr(self, '_home_main_retry_exchange', '') or '')
        if retry and now >= float(
                getattr(self, '_home_main_retry_at', 0.0) or 0.0):
            self._home_main_retry_exchange = ''
            self._home_main_retry_at = 0.0
            try:
                self._on_home_main({'exchange': retry})
            except Exception:                                    # noqa: BLE001
                ...
        # ★ 不拉 events：事件日历一天只变一次，只在打开 / 切回首页、点 ⟳
        #   刷新时通过 `home_calendar` 更新（用户 2026-11-24 要求 ✓）
        # ★ 看盘页（首页不可见）只需要右侧自选的价格 → light 模式只读缓存，
        #   不再每 2 秒重建 global / signals / account ✓
        payload = self.home_payload(
            full=False, with_events=False, light=not self._home_active)
        payload['type'] = 'home_update'
        self.push(payload)

    def _refresh_home_events_async(self) -> None:
        """后台刷新首页事件日历 → 算完推 `home_calendar`（不卡首帧 ✓）"""
        if getattr(self, '_home_events_busy', False):
            return
        self._home_events_busy = True

        def work() -> None:
            events = []
            try:
                events = self.home_events()
            except Exception:                                    # noqa: BLE001
                events = []
            finally:
                self._home_events_busy = False
            if events:
                self.push({'type': 'home_calendar', 'events': events})

        threading.Thread(target=work, name='desk-home-events',
                         daemon=True).start()

