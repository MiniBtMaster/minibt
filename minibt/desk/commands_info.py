"""资讯域命令（从 `app.py` 拆出的第七个域）。

包含：快讯 / 要闻 / 个股资料 / 事件圆点 / 相关标的 / 宏观 / 数据源体检，
以及首页财经日历（缓存优先 + 后台刷新回调）。底层数据仍由
:mod:`minibt.desk.info` 提供。

字段仍在 `Desk.__init__`，命令表见 `command_table.py`（本模块 `COMMANDS`）。
"""
from __future__ import annotations

import threading
import time
from typing import Any, ClassVar

from . import symbols as _symbols


def _info_is_stock(symbol: str) -> bool:
    """股票代码（`SSE.` / `SZSE.` / `SH.` / `SZ.` / `HK.` / `US.`）✓"""
    return _symbols.owner_of(str(symbol or '')) == 'stocks'


class InfoCommands:
    """资讯 / 财经日历 / 事件 ✓"""

    def home_events(self) -> list[dict]:
        """首页「事件日历」：真实财经日历（缓存优先，取不到回退静态 ✓）

        ★ 用户 2026-11-08：以前是两条写死的假数据 → 现在走 `info` 服务
          （AkShare `news_economic_baidu`，缓存 6 小时）；冷启动先返回缓存 /
          兜底，同时后台抓一次，抓完推 `info_calendar` 让首页立即刷新 ✓
        """
        fallback = [
            {'time': '20:30', 'text': '美国初请失业金人数', 'tail': '宏观',
             'tone': 'amber'},
            {'time': '22:00', 'text': '欧洲央行利率决议', 'tail': '宏观',
             'tone': 'blue'},
        ]
        try:
            from . import info as _info
            data = _info.home_calendar()
            events = data.get('items') or fallback
            self._home_calendar_events = list(events)
            if data.get('stale'):
                _info.refresh_calendar(days=2,
                                       on_done=self._on_info_calendar_done)
            return events
        except Exception:                                    # noqa: BLE001
            return fallback

    def _on_info_calendar_done(self, payload) -> None:
        """后台抓完日历 → 首页立刻换成真实数据（不刷新整页 ✓）"""
        result = (payload or {}).get('result') or {}
        error = (payload or {}).get('error') or ''
        if error:
            self.push_log(f'[资讯] 财经日历抓取失败：{error}', 'warning')
        if not result.get('items'):
            return
        try:
            from . import info as _info
            data = _info.home_calendar()
        except Exception:                                    # noqa: BLE001
            return
        self._home_calendar_events = list(data.get('items') or [])
        self.push({'type': 'info_calendar', 'events': self._home_calendar_events,
                   'count': result.get('saved') or 0})
        self.push({'type': 'home_calendar', **data})

    #: 首页日历「同一份结果」缓存多久（秒）——切回首页不重算 ✓
    HOME_CALENDAR_TTL = 2.0

    def _home_calendar_memo(self, refresh: bool):
        """缓存命中直接给数据；否则发一个序号（过期结果会被丢掉 ✓）"""
        memo = getattr(self, '_home_calendar_cache', None)
        if not isinstance(memo, dict):
            memo = self._home_calendar_cache = {}
        hit = memo.get('data')
        if (not refresh and isinstance(hit, (tuple, list)) and len(hit) == 2
                and (time.monotonic() - float(hit[0] or 0.0))
                < float(self.HOME_CALENDAR_TTL)):
            return int(getattr(self, '_home_calendar_seq', 0) or 0), hit[1]
        seq = int(getattr(self, '_home_calendar_seq', 0) or 0) + 1
        self._home_calendar_seq = seq
        return seq, None

    def _home_calendar_push(self, _info, seq: int):
        """后台算日历 → 还是最新那次请求就 push（返回数据，失败返回 None ✓）"""
        try:
            data = _info.home_calendar()
        except Exception as error:                            # noqa: BLE001
            self.push_log(f'[资讯] 日历读取失败：{error!r}', 'warning')
            return None
        self._home_calendar_events = list(data.get('items') or [])
        memo = getattr(self, '_home_calendar_cache', None)
        if isinstance(memo, dict):
            memo['data'] = (time.monotonic(), data)
        if int(getattr(self, '_home_calendar_seq', 0) or 0) == seq:
            self.push({'type': 'home_calendar', **data})
        return data

    def _home_calendar_done(self, _info, result) -> None:
        """后台抓完日历 → 换成新鲜数据再推一次 ✓"""
        error = (result or {}).get('error') or ''
        if error:
            self.push_log(f'[资讯] 日历刷新失败：{error}', 'warning')
            return
        try:
            fresh = _info.home_calendar()
        except Exception:                                    # noqa: BLE001
            return
        self._home_calendar_events = list(fresh.get('items') or [])
        memo = getattr(self, '_home_calendar_cache', None)
        if isinstance(memo, dict):
            memo['data'] = (time.monotonic(), fresh)
        self.push({'type': 'home_calendar', **fresh})

    def _home_calendar_spawn(self, work) -> None:
        """丢后台线程；起不了线程就退回同步（结果至少能出来 ✓）"""
        try:
            threading.Thread(target=work, name='desk-home-calendar',
                             daemon=True).start()
        except Exception:                                    # noqa: BLE001
            work()

    def _on_home_calendar(self, payload=None) -> None:
        """首页「事件日历」：只推**今天**的事件（时间 / 事件 / 前值 ✓）

        `refresh=True`（点右上角刷新）→ 后台重抓一次；其它情况只用缓存 ✓
        ★ 用户 2026-12-26：同步做要 2.3s（首次 import akshare）且跑在 Qt 主线程
        → 切回首页卡 2~3s ✗ → 现在丢**后台线程** + 2s 缓存 ✓
        """
        payload = payload or {}
        refresh = bool(payload.get('refresh'))
        try:
            from . import info as _info
        except Exception as error:                           # noqa: BLE001
            self.push_log(f'[资讯] 模块不可用：{error}', 'warning')
            return
        seq, cached = self._home_calendar_memo(refresh)
        if cached is not None:
            self.push({'type': 'home_calendar', **cached})
            return

        def work() -> None:
            data = self._home_calendar_push(_info, seq)
            if data and (refresh or data.get('stale')):
                _info.refresh_calendar(
                    days=2,
                    on_done=lambda res: self._home_calendar_done(_info, res))

        self._home_calendar_spawn(work)

    def _on_info_news(self, payload=None) -> None:
        """资讯中心：读缓存 + 后台刷新（快讯 60s / 要闻 10min ✓）"""
        payload = payload or {}
        kind = str(payload.get('kind') or 'flash').lower()
        symbol = str(payload.get('symbol') or '')
        limit = int(payload.get('limit') or 40)
        query = str(payload.get('query') or '')
        refresh = bool(payload.get('refresh'))
        raw_sources = payload.get('sources')
        if isinstance(raw_sources, str):
            source_names = [raw_sources]
        elif isinstance(raw_sources, (list, tuple)):
            source_names = [str(item) for item in raw_sources if item]
        elif raw_sources:
            source_names = [str(raw_sources)]
        else:
            source_names = []
        since = str(payload.get('since') or '')
        until = str(payload.get('until') or '')
        raw_symbols = payload.get('symbols')
        if isinstance(raw_symbols, str):
            symbol_filters = [raw_symbols] if raw_symbols else []
        elif isinstance(raw_symbols, (list, tuple)):
            symbol_filters = [str(item) for item in raw_symbols if item]
        else:
            symbol_filters = []
        only_watchlist = bool(payload.get('only_watchlist'))
        try:
            from . import info as _info
        except Exception as error:                            # noqa: BLE001
            self.push_log(f'[资讯] 模块不可用：{error}', 'warning')
            return
        data = _info.news(kind, symbol, limit=limit, query=query,
                          sources=source_names, since=since, until=until,
                          symbols=symbol_filters)
        data['items'] = self._annotate_news_symbols(list(data.get('items')
                                                         or []))
        if only_watchlist and not query:
            data['items'] = self._filter_watch_news(data['items'])
            data['count'] = len(data['items'])
        data['page'] = str(payload.get('page') or '')
        self.push({'type': 'info_news', **data})
        if query:
            return
        if refresh or data.get('stale'):
            def done(result) -> None:
                error = (result or {}).get('error') or ''
                if error:
                    self.push_log(f'[资讯] {kind} 抓取失败：{error}',
                                  'warning')
                    self.push({'type': 'info_news', 'kind': kind,
                               'symbol': symbol, 'ok': False,
                               'error': error,
                               'sources': _info.sources_status().get('items')
                               or [],
                               'page': str(payload.get('page') or '')})
                    return
                fresh = _info.news(kind, symbol, limit=limit,
                                   sources=source_names, since=since,
                                   until=until, symbols=symbol_filters)
                fresh['items'] = self._annotate_news_symbols(
                    list(fresh.get('items') or []))
                if only_watchlist and not query:
                    fresh['items'] = self._filter_watch_news(fresh['items'])
                    fresh['count'] = len(fresh['items'])
                fresh['page'] = str(payload.get('page') or '')
                self.push({'type': 'info_news', **fresh})

            _info.refresh_news(kind, symbol, limit=limit, on_done=done)

    def _on_info_calendar(self, payload=None) -> None:
        """财经日历：`day='YYYY-MM-DD'` 精确某天，或 `days=N` ✓"""
        payload = payload or {}
        day = str(payload.get('day') or '')
        days = int(payload.get('days') or 3)
        refresh = bool(payload.get('refresh'))
        try:
            from . import info as _info
        except Exception as error:                            # noqa: BLE001
            self.push_log(f'[资讯] 模块不可用：{error}', 'warning')
            return
        raw_sources = payload.get('sources')
        if isinstance(raw_sources, str):
            source_names = [raw_sources]
        elif isinstance(raw_sources, (list, tuple)):
            source_names = [str(item) for item in raw_sources if item]
        elif raw_sources:
            source_names = [str(raw_sources)]
        else:
            source_names = []
        regions = payload.get('regions') or payload.get('region') or []
        importance = payload.get('importance') or []
        categories = payload.get('categories') or payload.get('category') or []
        start = str(payload.get('from') or payload.get('start') or '')
        end = str(payload.get('to') or payload.get('end') or '')
        data = _info.calendar(
            days=days, day=day or None, sources=source_names,
            regions=regions, importance=importance,
            categories=categories, start=start, end=end)
        data['page'] = str(payload.get('page') or '')
        self.push({'type': 'info_calendar', **data})
        if refresh or data.get('stale'):
            def done(result) -> None:
                error = (result or {}).get('error') or ''
                if error:
                    self.push_log(f'[资讯] 日历抓取失败：{error}', 'warning')
                    self.push_log('（财经日历需要 AkShare：'
                                  'pip install "minibt[news]"）', 'info')
                    self.push({'type': 'info_calendar',
                               'ok': False, 'error': error,
                               'sources': _info.sources_status().get('items')
                               or [],
                               'page': str(payload.get('page') or '')})
                    return
                fresh = _info.calendar(
                    days=days, day=day or None, sources=source_names,
                    regions=regions, importance=importance,
                    categories=categories, start=start, end=end)
                fresh['page'] = str(payload.get('page') or '')
                self.push({'type': 'info_calendar', **fresh})

            # ★ 2026-12-26：把**要查的那天**传下去（以前永远从今天起抓 →
            #   查「下周三」或历史某天时那一格永远是空的 ✗）
            first_day = str(day or start or '').strip()[:10]
            _info.refresh_calendar(
                days=1 if day else max(days, 2),
                start=first_day or None, on_done=done)

    def _core_macro_keys(self) -> tuple:
        """冷启动先抓的那批序列（中国 + 各国央行利率）✓"""
        try:
            from .info import providers as _providers
            return tuple(getattr(_providers, 'CORE_MACRO_KEYS', ()) or ())
        except Exception:                                    # noqa: BLE001
            return ()

    def _on_info_macro(self, payload=None) -> None:
        """宏观指标（GDP / CPI / PMI / PPI / M2）：**后台线程**算 + 推送 ✓

        ★ 实测一次 6 条序列要 2~3 秒 → 不能占主线程（否则界面报「卡顿」✗）
        """
        payload = payload or {}
        names = [str(item) for item in (payload.get('names') or []) if item]
        limit = int(payload.get('limit') or 12)
        refresh = bool(payload.get('refresh'))
        page = str(payload.get('page') or '')
        try:
            from . import info as _info
        except Exception as error:                            # noqa: BLE001
            self.push_log(f'[资讯] 模块不可用：{error}', 'warning')
            return
        # ★ v1.3.7-70：**先推缓存**（立刻有内容），只有过期 / 手动刷新才抓
        # ★ 2026-12-26：第一次是 **peek（spawn=False）** —— 先看看缺哪几条，
        #   再决定分不分波；否则这次调用就把后台抓取占住了，后面的 `on_done`
        #   会被「不并发」挡掉 → 抓完也没人推 ✗
        data = _info.macro(names or None, limit=limit, spawn=False)
        data['page'] = page
        self.push({'type': 'info_macro', **data})
        if not (refresh or data.get('stale')):
            return
        # ★ 2026-12-26：**抓完就推**。以前是 `event.wait(20.0)` 死等 —— 冷启动
        #   全量 31 条 ≈ 20s 正好卡在边界，网络慢一点就永远推不出去 ✗
        #   另外「缺得多」时**分两波**：先抓「中国 8 条 + 央行利率 5 条」（≈8s 有内容），
        #   剩下的补完再推一次 ✓
        pending = list(data.get('pending') or [])
        core = [key for key in pending if key in set(self._core_macro_keys())]
        split = bool(core) and len(pending) > 12 and not names

        def push_fresh() -> dict:
            # 只读快照（不新起抓取）→ 把当前状态推给界面 ✓
            fresh = _info.macro(names or None, limit=limit, spawn=False)
            fresh['page'] = page
            self.push({'type': 'info_macro', **fresh})
            return fresh

        def wave2(_payload=None) -> None:
            push_fresh()                     # 第二波（剩下的）补完 → 再推一次 ✓

        def wave1_done(_payload=None) -> None:
            fresh = push_fresh()
            if split and list(fresh.get('pending') or []):
                _info.macro(None, limit=limit, on_done=wave2)

        if split:
            started = _info.macro(core, limit=limit, refresh=True,
                                  on_done=wave1_done)
        else:
            started = _info.macro(names or None, limit=limit,
                                  refresh=bool(refresh), on_done=wave1_done)
        if not started.get('spawned'):
            # 已经在抓（同一个 key 不并发）→ 那次抓完自己会推，这里不用再等 ✓
            self.push_log('[资讯] 宏观：后台正在抓取，稍后自动刷新', 'info')

    def _on_info_symbol(self, payload=None) -> None:
        """标的资料：**后台线程**取数（合约规则 + 库存 + 基差 实测 3 秒 ✗）"""
        payload = payload or {}
        symbol = str(payload.get('symbol') or '')
        if not symbol:
            self.push_log('[资讯] info_symbol 需要 symbol', 'warning')
            return
        page = str(payload.get('page') or '')
        name = str(payload.get('name') or '')
        if not name:
            try:
                name = str(self._name_of(symbol) or '')
            except Exception:                                # noqa: BLE001
                name = ''
        try:
            from . import info as _info
        except Exception as error:                            # noqa: BLE001
            self.push_log(f'[资讯] 模块不可用：{error}', 'warning')
            return
        import threading as _threading

        def work() -> None:
            try:
                data = _info.symbol_info(symbol, self)
            except Exception as error:                        # noqa: BLE001
                data = {'ok': False, 'symbol': symbol,
                        'error': f'{type(error).__name__}: {error}'}
            data['name'] = name
            data['page'] = page
            if data.get('ok') and isinstance(data.get('profile'), dict):
                items = data['profile'].get('items') or []
                if not items and name:
                    data['profile']['items'] = [{'label': '名称',
                                                 'value': name}]
            # ★ v1.3.7-67：金融小插件（Company Profile / Fundamental Data /
            #   Technical Analysis / Top Stories）需要的数据一次给全 ✓
            try:
                data.update(self._symbol_widgets(
                    symbol, data,
                    period=int(payload.get('period') or 0),
                    cycle=int(payload.get('cycle') or 0)))
            except Exception as error:                        # noqa: BLE001
                self.push_log(f'[资讯] {symbol} 插件数据失败：{error}', 'warning')
            self.push({'type': 'info_symbol', **data})
            # ★ F10 单独补丁：首屏先显示概况 / 财务 / 公告，F10 在后台取 ✓
            if data.get('ok') and _info.providers.is_stock(symbol):
                def f10_work() -> None:
                    self.push_log(f'[资讯] {symbol} F10 加载中…'
                                  '（首次约 10~30 秒，之后走缓存）', 'info')
                    try:
                        f10 = _info.stock_f10(symbol)
                    except Exception as error:            # noqa: BLE001
                        f10 = {'symbol': symbol, 'groups': [],
                               'error': f'{type(error).__name__}: {error}'}
                    self.push({'type': 'info_f10', 'symbol': symbol,
                               'page': page, 'f10': f10})
                    self.push_log(
                        f'[资讯] {symbol} F10 第一批已加载，'
                        '第二批继续后台获取…', 'info')
                    # 第二批（公司大事 / 龙虎榜 / 资金 / 点评）随后追加 ✓
                    try:
                        extra = _info.stock_f10(symbol, extra=True)
                    except Exception as error:            # noqa: BLE001
                        extra = {'symbol': symbol, 'groups': [],
                                 'error': f'{type(error).__name__}: {error}'}
                    self.push({'type': 'info_f10', 'symbol': symbol,
                               'page': page, 'append': True,
                               'f10': extra})
                _threading.Thread(target=f10_work, daemon=True).start()

        _threading.Thread(target=work, daemon=True).start()

    def _on_info_symbol_events(self, payload=None) -> None:
        """**标的专属事件**（图上圆点用）：公告 / 品种相关日历 ✓

        ★ 用户 2026-11-08：宏观日历不画在 K 线上 —— 只有「跟这个标的有关」的
          事件才打点（股票 = 公告日期；期货 = 事件文本里带品种名的日历）✓
        """
        payload = payload or {}
        symbol = str(payload.get('symbol') or '')
        page = str(payload.get('page') or '')
        if not symbol:
            return
        # ★ 用户 2026-11-08：这个命令实测**阻塞主线程 4 秒**（要取合约规则 /
        #   公告）→ 期间点页签没反应，看起来像「标签可多选但界面不切换」✗
        #   现在丢后台线程，算完再推补丁 ✓
        import threading as _threading

        def work() -> None:
            try:
                from . import info as _info
                from . import user_prefs as _prefs
                all_events = bool(_prefs.settings().get('chart_events_all'))
                data = _info.symbol_events(symbol, self,
                                           all_events=all_events)
            except Exception as error:                        # noqa: BLE001
                data = {'ok': False,
                        'error': f'{type(error).__name__}: {error}',
                        'items': []}
            data['symbol'] = symbol
            data['page'] = page
            self.push({'type': 'info_symbol_events', **data})

        _threading.Thread(target=work, daemon=True).start()

    def _symbol_widgets(self, symbol: str, data: dict,
                        period: int = 0, cycle: int = 0) -> dict[str, Any]:
        """标的资讯页的插件数据（v1.3.7-67 ✓）

        * **Company Profile**：`quote`（名称 / 最新 / 涨跌幅 / 高低 / 量）
          + `profile_text`（简介 / 合约说明）；
        * **Fundamental Data**：`fundamentals`（`[{name, value}]`，缺的填 `-`）；
        * **Technical Analysis**：`technical`（`pylightcharts` 的 `ta_summary`）；
        * **Top Stories**：`stories`（公告 + 资讯，带时间 / 来源 / 链接）。
        """
        out: dict[str, Any] = {}
        info = (self.tabs.get(symbol) or {})
        # ★ 用户 2026-11-08：技术面可选周期（空 = 页面周期 ✓）
        cycle = int(cycle or info.get('cycle')
                    or (86400 if _info_is_stock(symbol) else 60))
        frame = None
        try:
            frame = self._strategy_frame(symbol, info, cycle)
        except Exception:                                    # noqa: BLE001
            frame = None
        # ---- Company Profile：报价 ----
        quote: dict[str, Any] = {'symbol': symbol,
                                 'name': str(data.get('name') or '')}
        try:
            cache = getattr(self, '_quote_cache', {}) or {}
            row = cache.get(symbol) or {}
            for key, field in (('last', 'last_price'), ('high', 'high'),
                               ('low', 'low'), ('open', 'open'),
                               ('pre_close', 'pre_close'),
                               ('volume', 'volume'),
                               ('open_interest', 'open_interest')):
                value = row.get(field)
                if value is not None and str(value) != '':
                    quote[key] = value
            if row.get('change_pct') is not None:
                quote['chg_pct'] = row.get('change_pct')
        except Exception:                                    # noqa: BLE001
            ...
        if frame is not None and len(frame):
            try:
                last = float(frame['close'].iloc[-1])
                quote.setdefault('last', round(last, 4))
                if len(frame) > 1:
                    prev = float(frame['close'].iloc[-2])
                    if prev:
                        quote.setdefault(
                            'chg_pct', round((last / prev - 1) * 100, 3))
                for key, column in (('high', 'high'), ('low', 'low'),
                                    ('open', 'open')):
                    if key not in quote and column in frame.columns:
                        value = float(frame[column].iloc[-1])
                        quote[key] = round(value, 4)
                if 'volume' in frame.columns:
                    quote.setdefault('volume',
                                     round(float(frame['volume'].iloc[-1]), 2))
                # 迷你 sparkline（最近 60 个收盘 ✓）
                close = frame['close'].astype('float64').tolist()[-60:]
                quote['spark'] = [round(float(item), 4) for item in close]
            except Exception:                                # noqa: BLE001
                ...
        out['quote'] = quote

        # ---- Company Profile：简介 / 合约说明 ----
        profile = data.get('profile') or {}
        items = profile.get('items') or []
        lines = [f"{row.get('label')}：{row.get('value')}"
                 for row in items if str(row.get('value') or '').strip()]
        contract = data.get('contract') or {}
        first = (contract.get('items') or [{}])[0]
        if first.get('variety'):
            lines.insert(
                0, f"{first.get('variety')} · {first.get('exchange')}")
            if first.get('note'):
                lines.append(str(first['note']))
        if not lines:
            lines = [f'{data.get("name") or symbol}：暂无简介']
        out['profile_text'] = '\n'.join(lines)

        # ---- Fundamental Data（缺的填 `-` ✓）----
        rows: list[dict[str, Any]] = []
        if data.get('kind') == 'stock' or _info_is_stock(symbol):
            financials = data.get('financials') or {}
            periods = financials.get('periods') or []
            # ★ 报告期可选（`period` = 第几个，默认最新 ✓）
            index = max(0, min(int(period or 0), max(0, len(periods) - 1)))
            active = periods[index] if periods else ''
            for row in (financials.get('items') or [])[:14]:
                value = (row.get('values') or {}).get(active, '')
                rows.append({'name': str(row.get('name') or ''),
                             'value': str(value or '-') or '-'})
            out['periods'] = periods
            out['period_index'] = index
            if active:
                rows.insert(0, {'name': '报告期', 'value': active})
        else:
            for label, key in (('保证金比例', 'margin'), ('涨跌停幅度', 'limit'),
                               ('合约乘数', 'multiple'),
                               ('最小变动价位', 'tick'),
                               ('交易所', 'exchange')):
                value = first.get(key)
                rows.append({'name': label,
                             'value': str(value) if value not in (None, '')
                             else '-'})
            latest = (data.get('inventory') or {}).get('latest') or {}
            rows.append({'name': '库存（最新）',
                         'value': str(latest.get('inventory') or '-')})
            rows.append({'name': '库存日期',
                         'value': str(latest.get('date') or '-')})
            basis = data.get('basis') or {}
            rows.append({'name': '现货价',
                         'value': str(basis.get('spot_price') or '-')})
            rows.append({'name': '主力基差',
                         'value': str(basis.get('dominant_basis') or '-')})
        out['fundamentals'] = rows

        # ---- Technical Analysis（用同一份 K 线算 ✓）----
        if frame is not None and len(frame) >= 2:
            try:
                from . import ta as _ta
                tech = _ta.snapshot(frame)
                tech['cycle'] = cycle
                out['technical'] = tech
                out['ta_options'] = _ta.options()
            except Exception as error:                        # noqa: BLE001
                out['technical'] = {'score': 0.0, 'counts': {},
                                    'oscillators': [], 'moving_averages': [],
                                    'groups': [], 'error': str(error)}

        # ---- Top Stories（公告在前，资讯在后 ✓）----
        stories: list[dict[str, Any]] = []
        for row in (data.get('notices') or {}).get('items') or []:
            stories.append({'title': f"[公告] {row.get('title') or ''}",
                            'source': '公告', 'time': str(row.get('date') or ''),
                            'url': ''})
        try:
            import threading as _threading                                        # noqa: I001
            from . import info as _info2
            kind = 'stock' if _info_is_stock(symbol) else 'futures'
            variety = str(first.get('variety') or '')
            name = str((data.get('quote') or {}).get('name')
                       or data.get('name') or '')
            # ★ v1.3.7-70：**专属源 + 全市场关键词匹配**（合并去重 ✓）
            news = _info2.symbol_news(symbol, name=name, variety=variety,
                                      kind=kind, limit=18)
            if not (news.get('items') or []):
                event = _threading.Event()
                _info2.refresh_symbol_news(
                    symbol, name=name, variety=variety, kind=kind, limit=18,
                    on_done=lambda _payload: event.set())
                event.wait(15.0)
                news = _info2.symbol_news(symbol, name=name,
                                          variety=variety, kind=kind,
                                          limit=18)
            for row in news.get('items') or []:
                stories.append({'title': str(row.get('title') or ''),
                                'source': str(row.get('source') or ''),
                                'time': str(row.get('published') or ''),
                                'url': str(row.get('url') or '')})
        except Exception:                                    # noqa: BLE001
            ...
        out['stories'] = stories[:24]
        return out

    def _name_map(self) -> dict[str, str]:
        """`{名称: symbol}`（来自全市场索引；只收**3 字以上**的名称 ✓）

        为什么不用「已打开图表 + 自选」：用户 2026-11-08 反馈 —— 没打开个股
        图表时右键显示「找不到标的」，打开后又能找到 ✗。资讯认标的应该看
        **全市场名称**，不该被"开没开图表"左右。
        """
        now = time.time()
        if self._NAME_MAP and now - self._NAME_MAP_AT < 600:
            return self._NAME_MAP
        mapping: dict[str, str] = {}
        try:
            for row in self.symbol_index() or []:
                name = str(row.get('name') or '').strip()
                symbol = str(row.get('symbol') or '').strip()
                # 2 字名称歧义太大（「东方」「中国」…）→ 只收 3 字以上 ✓
                if len(name) >= 3 and symbol:
                    mapping.setdefault(name, symbol)
        except Exception:                                    # noqa: BLE001
            mapping = {}
        self._NAME_MAP = mapping
        self._NAME_MAP_AT = now
        return mapping

    def _annotate_news_symbols(self, items: list[dict]) -> list[dict]:
        """给资讯条目补 `symbol`（标题 / 摘要里出现**全市场名称或代码** ✓）"""
        names = self._name_map()
        if not items:
            return items
        for item in items:
            if item.get('symbol'):
                continue
            text = f"{item.get('title') or ''} {item.get('summary') or ''}"
            hit = ''
            # ① 名称：用 3~6 字滑窗查表（命中最长的那个 ✓）
            for size in (6, 5, 4, 3):
                for index in range(max(0, len(text) - size + 1)):
                    key = text[index:index + size]
                    symbol = names.get(key)
                    if symbol:
                        hit = symbol
                        break
                if hit:
                    break
            # ② 代码：期货 `SHFE.ag2612` / A 股 6 位
            if not hit:
                import re as _re
                match = _re.search(r'\b([A-Z]{2,6}\.[a-zA-Z]{1,3}\d{3,4})\b',
                                   text)
                if match:
                    hit = match.group(1)
                else:
                    match = _re.search(r'\b(6\d{5}|0\d{5}|3\d{5})\b', text)
                    if match:
                        hit = ('SSE.' if match.group(1).startswith('6')
                               else 'SZSE.') + match.group(1)
            if hit:
                item['symbol'] = hit
        return items

    def _related_context(self) -> tuple[list[str], list[str]]:
        """自选 + 持仓 + 已打开图表里的合约 / 名称 ✓"""
        symbols: list[str] = []
        for item in (getattr(self, 'watchlist', None) or []):
            symbol = str(item or '')
            if symbol and symbol not in symbols:
                symbols.append(symbol)
        try:
            tabs = list((getattr(self, 'tabs', None) or {}).keys())
        except Exception:                                        # noqa: BLE001
            tabs = []
        for symbol in tabs:
            if symbol and symbol not in symbols:
                symbols.append(symbol)
        try:
            view = self.account_view()
            table = (view.tables(limit=80) or {}).get('positions') or {}
            for row in table.get('rows') or []:
                symbol = str((row or {}).get('代码') or '')
                if symbol and symbol not in symbols:
                    symbols.append(symbol)
        except Exception:                                        # noqa: BLE001
            ...
        names: list[str] = []
        for symbol in symbols:
            try:
                name = str(self._name_of(symbol) or '')
            except Exception:                                    # noqa: BLE001
                name = ''
            if name and name not in names:
                names.append(name)
        return symbols[:60], names[:60]

    def _filter_watch_news(self, items: list[dict]) -> list[dict]:
        """只保留跟自选 / 持仓 / 已打开合约有关的资讯 ✓"""
        symbols, names = self._related_context()
        if not symbols and not names:
            return []
        out: list[dict] = []
        for item in items:
            sym = str(item.get('symbol') or '')
            text = f"{item.get('title') or ''} {item.get('summary') or ''}"
            if (sym and sym in symbols) or any(
                    name and name in text for name in names) or any(
                    symbol and symbol in text for symbol in symbols):
                out.append(item)
        return out

    def _on_info_related(self, payload=None) -> None:
        """自选 + 持仓里出现的**合约 / 名称**（资讯筛选关键词 ✓ v1.3.7-71）"""
        symbols, names = self._related_context()
        self.push({'type': 'info_related', 'symbols': symbols,
                   'names': names})

    def _on_info_status(self, payload=None) -> None:
        """数据源体检：AkShare 装了没 / 缓存条数 / 上次错误 ✓"""
        try:
            from . import info as _info
            data = _info.status()
        except Exception as error:                            # noqa: BLE001
            data = {'ok': False, 'installed': False,
                    'error': f'{type(error).__name__}: {error}'}
        self.push({'type': 'info_status', **data})

    def _on_info_clear(self, payload=None) -> None:
        """清空资讯缓存（不动配置 ✓）"""
        try:
            from . import info as _info
            data = _info.clear()
            self.push_log('[资讯] 缓存已清空', 'info')
        except Exception as error:                            # noqa: BLE001
            data = {'ok': False, 'error': str(error)}
        self.push({'type': 'info_status', **data})

    def _on_info_sources(self, payload=None) -> None:
        """数据源注册表：列表 + 启停 + 健康度（9.7 N1 ✓）"""
        try:
            from . import info as _info
            data = _info.sources_status()
        except Exception as error:                            # noqa: BLE001
            data = {'ok': False, 'items': [],
                    'error': f'{type(error).__name__}: {error}'}
        self.push({'type': 'info_sources', **data})

    def _on_source_config(self, payload=None) -> None:
        """启停 / 保存来源 key（返回脱敏状态；key 不写日志 ✓）"""
        payload = dict(payload or {})
        action = str(payload.get('action')
                     or ('set' if payload.get('name') else 'list')).lower()
        name = str(payload.get('name') or '').strip()
        try:
            from .info import providers as _providers
            from .info import sources as _sources
            if action in ('list', 'sources'):
                data = {**_sources.status(),
                        'installed': bool(
                            _providers.akshare_info().get('installed'))}
            elif action in ('set', 'save', 'update', 'enable', 'disable',
                            'clear_key'):
                if not name:
                    raise ValueError('source_config 需要 name')
                enabled = None
                if action == 'enable':
                    enabled = True
                elif action == 'disable':
                    enabled = False
                elif 'enabled' in payload:
                    enabled = bool(payload.get('enabled'))
                api_key = (payload.get('api_key')
                           if 'api_key' in payload else None)
                clear_key = bool(payload.get('clear_key')) \
                    or action == 'clear_key'
                config = _sources.set_source_config(
                    name, enabled=enabled, api_key=api_key,
                    clear_key=clear_key)
                data = {**_sources.status(), 'config': config}
            else:
                raise ValueError(
                    f'未知 source_config 动作：{action!r}'
                    '（list / set / enable / disable / clear_key）')
        except Exception as error:                            # noqa: BLE001
            message = (str(error) if isinstance(error, ValueError)
                       else f'{type(error).__name__}: {error}')
            self.push_log(f'[资讯] source_config 失败：{message}', 'warning')
            self.push({'type': 'info_sources', 'ok': False,
                       'error': message, 'items': []})
            return
        if action in ('set', 'save', 'update', 'enable', 'disable',
                      'clear_key'):
            self.push_log(f'[资讯] 数据源配置已更新：{name}', 'info')
        self.push({'type': 'info_sources', **data})

    def _on_info_events(self, payload=None) -> None:
        """B4：标的公告 / 财报 / 公司行动事件流（缓存优先 + 后台刷新）✓"""
        payload = payload or {}
        symbol = str(payload.get('symbol') or '').strip()
        page = str(payload.get('page') or '')
        limit = int(payload.get('limit') or 60)
        refresh = bool(payload.get('refresh'))
        if not symbol:
            self.push_log('[资讯] info_events 需要 symbol', 'warning')
            return
        try:
            from . import info as _info
        except Exception as error:                            # noqa: BLE001
            self.push_log(f'[资讯] 模块不可用：{error}', 'warning')
            return
        data = _info.symbol_event_stream(symbol, limit=limit)
        data['page'] = page
        self.push({'type': 'info_events', **data})
        if not (refresh or data.get('stale')):
            return

        def done(_result) -> None:
            fresh = _info.symbol_event_stream(symbol, limit=limit)
            fresh['page'] = page
            self.push({'type': 'info_events', **fresh})

        _info.refresh_symbol_event_stream(
            symbol, limit=limit, on_done=done)

    def _on_info_event_detail(self, payload=None) -> None:
        """B4：事件详情 / 正文（按需抓取 + 有界缓存）✓"""
        payload = payload or {}
        event_id = str(payload.get('id') or payload.get('event_id') or '')
        url = str(payload.get('url') or '')
        title = str(payload.get('title') or '')
        source = str(payload.get('source') or '')
        page = str(payload.get('page') or '')
        refresh = bool(payload.get('refresh'))
        if not (event_id or url):
            self.push({'type': 'info_event_detail', 'ok': False,
                       'error': '需要事件 id 或链接', 'content': '',
                       'page': page})
            return
        try:
            from . import info as _info
        except Exception as error:                            # noqa: BLE001
            self.push({'type': 'info_event_detail', 'ok': False,
                       'error': str(error), 'content': '', 'page': page})
            return
        import threading as _threading

        def work() -> None:
            try:
                data = _info.event_detail(
                    event_id=event_id, url=url, title=title,
                    source=source, refresh=refresh)
            except Exception as error:                        # noqa: BLE001
                data = {'ok': False, 'content': '',
                        'error': f'{type(error).__name__}: {error}'}
            data['page'] = page
            data.setdefault('id', event_id)
            data.setdefault('url', url)
            self.push({'type': 'info_event_detail', **data})

        _threading.Thread(target=work, daemon=True).start()

    COMMANDS: ClassVar[dict[str, str]] = {
        'info_news': '_on_info_news',
        'info_events': '_on_info_events',
        'info_event_detail': '_on_info_event_detail',
        'info_calendar': '_on_info_calendar',
        'home_calendar': '_on_home_calendar',
        'info_status': '_on_info_status',
        'info_clear': '_on_info_clear',
        'info_macro': '_on_info_macro',
        'info_symbol': '_on_info_symbol',
        'info_symbol_events': '_on_info_symbol_events',
        'info_related': '_on_info_related',
        'info_sources': '_on_info_sources',
        'source_config': '_on_source_config',
    }
