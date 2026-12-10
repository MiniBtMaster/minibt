"""资讯域命令（从 `app.py` 拆出的第七个域）。

包含：快讯 / 要闻 / 个股资料 / 事件圆点 / 相关标的 / 宏观 / 数据源体检，
以及首页财经日历（缓存优先 + 后台刷新回调）。底层数据仍由
:mod:`minibt.desk.info` 提供。

字段仍在 `Desk.__init__`，命令表见 `command_table.py`（本模块 `COMMANDS`）。
"""
from __future__ import annotations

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

    def _on_home_calendar(self, payload=None) -> None:
        """首页「事件日历」：只推**今天剩余**的事件（时间 / 事件 / 前值 ✓）

        * `refresh=True`（用户点右上角刷新）→ 后台重新抓一次再推；
        * 其它调用（打开首页 / 切回首页）→ 只用缓存，不联网 ✓
          （用户要求 2026-11-21：只在打开 / 切回 / 点击刷新时更新）
        """
        payload = payload or {}
        refresh = bool(payload.get('refresh'))
        try:
            from . import info as _info
        except Exception as error:                           # noqa: BLE001
            self.push_log(f'[资讯] 模块不可用：{error}', 'warning')
            return
        data = _info.home_calendar()
        self._home_calendar_events = list(data.get('items') or [])
        self.push({'type': 'home_calendar', **data})
        if refresh or data.get('stale'):
            def done(result) -> None:
                error = (result or {}).get('error') or ''
                if error:
                    self.push_log(f'[资讯] 日历刷新失败：{error}', 'warning')
                    return
                fresh = _info.home_calendar()
                self._home_calendar_events = list(fresh.get('items') or [])
                self.push({'type': 'home_calendar', **fresh})

            _info.refresh_calendar(days=2, on_done=done)

    def _on_info_news(self, payload=None) -> None:
        """资讯中心：读缓存 + 后台刷新（快讯 60s / 要闻 10min ✓）"""
        payload = payload or {}
        kind = str(payload.get('kind') or 'flash').lower()
        symbol = str(payload.get('symbol') or '')
        limit = int(payload.get('limit') or 40)
        query = str(payload.get('query') or '')
        refresh = bool(payload.get('refresh'))
        try:
            from . import info as _info
        except Exception as error:                            # noqa: BLE001
            self.push_log(f'[资讯] 模块不可用：{error}', 'warning')
            return
        data = _info.news(kind, symbol, limit=limit, query=query)
        data['items'] = self._annotate_news_symbols(list(data.get('items')
                                                         or []))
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
                               'page': str(payload.get('page') or '')})
                    return
                fresh = _info.news(kind, symbol, limit=limit)
                fresh['items'] = self._annotate_news_symbols(
                    list(fresh.get('items') or []))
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
        data = _info.calendar(days=days, day=day or None)
        data['page'] = str(payload.get('page') or '')
        self.push({'type': 'info_calendar', **data})
        if refresh or data.get('stale'):
            def done(result) -> None:
                error = (result or {}).get('error') or ''
                if error:
                    self.push_log(f'[资讯] 日历抓取失败：{error}', 'warning')
                    self.push_log('（财经日历需要 AkShare：'
                                  'pip install "minibt[news]"）', 'info')
                    return
                fresh = _info.calendar(days=days, day=day or None)
                fresh['page'] = str(payload.get('page') or '')
                self.push({'type': 'info_calendar', **fresh})

            _info.refresh_calendar(days=max(days, 2), on_done=done)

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
        data = _info.macro(names or None, limit=limit)
        data['page'] = page
        self.push({'type': 'info_macro', **data})
        if not (refresh or data.get('stale')):
            return
        import threading as _threading

        def work() -> None:
            try:
                event = _threading.Event()
                _info.macro(names or None, limit=limit, refresh=True,
                            on_done=lambda _payload: event.set())
                event.wait(20.0)
                fresh = _info.macro(names or None, limit=limit)
            except Exception as error:                        # noqa: BLE001
                fresh = {'ok': False, 'error': str(error), 'items': []}
            fresh['page'] = page
            self.push({'type': 'info_macro', **fresh})

        _threading.Thread(target=work, daemon=True).start()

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

    def _on_info_related(self, payload=None) -> None:
        """自选 + 持仓里出现的**合约 / 名称**（资讯筛选关键词 ✓ v1.3.7-71）"""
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
        self.push({'type': 'info_related', 'symbols': symbols[:60],
                   'names': names[:60]})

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

    COMMANDS: ClassVar[dict[str, str]] = {
        'info_news': '_on_info_news',
        'info_calendar': '_on_info_calendar',
        'home_calendar': '_on_home_calendar',
        'info_status': '_on_info_status',
        'info_clear': '_on_info_clear',
        'info_macro': '_on_info_macro',
        'info_symbol': '_on_info_symbol',
        'info_symbol_events': '_on_info_symbol_events',
        'info_related': '_on_info_related',
    }
