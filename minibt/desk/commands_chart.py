"""图表页命令（从 `app.py` 拆出的第三个域）。

包含：tab / 周期 / 布局页状态、K 线刷新（全量 vs 增量判断）、
开图 / 关图 / 换周期、可见图表订阅同步。

字段仍在 `Desk.__init__`，命令表仍在 `app.py`。
"""
from __future__ import annotations

# ruff: noqa: B023  (闭包在循环里立即执行，安全)
import os
import time
from typing import Any, ClassVar

from . import protocol as _protocol
from . import symbols as _symbols
from .feeds import pick_feed
from .kline_utils import kline_signature as _kline_signature


def _chart_is_stock(symbol: str) -> bool:
    """股票代码（`SSE.` / `SH.` / `HK.` / `US.`）—— 本模块内部用 ✓"""
    return _symbols.owner_of(str(symbol or '')) == 'stocks'


class ChartCommands:
    """图表页：tab / 周期 / K 线刷新 ✓"""

    @staticmethod
    def _page_tag(page: str = '') -> dict[str, Any]:
        """补丁里带 `page`（前端据此**只**给这一页，不再落到"激活页"）✓"""
        page = str(page or '')
        return {'page': page} if page else {}


    def _page_info(self, page: str = '', symbol: str = '') -> dict:
        """实时页的**页级**状态（`page` 空 → `self.tabs[symbol]` 兼容 ✓）"""
        page = str(page or '')
        symbol = str(symbol or '')
        if not page:
            if symbol:
                return self.tabs.setdefault(symbol, {})
            return {}
        # ★ 规范页 id（`chart:SYMBOL`，即第一页）直接用**合约级** dict：
        #   这样所有老代码（按 symbol 写策略 / 布局）照旧生效，第一页行为不变 ✓
        if symbol and page == f'chart:{symbol}':
            return self.tabs.setdefault(symbol, {})
        store = getattr(self, '_page_infos', None)
        if store is None:
            store = self._page_infos = {}
        info = store.get(page)
        if not isinstance(info, self._PageInfo):
            info = self._PageInfo(self.tabs.setdefault(symbol, {})
                                  if symbol else {},
                                  symbol=symbol)
            store[page] = info
        elif symbol:
            dict.__setitem__(info, 'symbol', symbol)
            info.parent = self.tabs.setdefault(symbol, {})
        return info

    def tab_length(self, info: dict | None = None) -> int:
        """当前图表应使用的 K 线长度。

        初始 = **设置 → 图表配置 → 期货数据长度**（`chart_data_length`）；
        用户向左加载无限历史后 = 已加载根数（至少仍是该设置值）。
        指标 / 策略 / K 线必须共用这个长度，否则左侧会出现“只有指标线”✗。
        """
        try:
            loaded = int((info or {}).get('loaded_len') or 0)
        except (TypeError, ValueError):
            loaded = 0
        return max(int(self.data_length() or 0), loaded)

    # ---- K 线「已推了什么」的状态（全量 / 增量判断用 ✓）----
    @staticmethod
    def _note_kline_state(info: dict, bars, frame_len: int = 0) -> None:
        """刚给前端**全量**推了一帧 → 记下根数 / 首尾时间 ✓

        ⚠ `_kline_bars_len` 存的是**有数据的根数**（占位行不算）；
        `frame_len` 只是天勤那张表的原始长度（定长，仅排查用）。
        下次 `_refresh_tabs` 用它们判断要不要再全量替换 ✓。
        """
        bars = list(bars or [])
        info['_kline_frame_len'] = int(frame_len or 0)
        info['_kline_bars_len'] = len(bars)
        info['_kline_first_time'] = int(
            (bars[0].get('time') if bars else 0) or 0)
        info['_kline_time'] = int((bars[-1].get('time') if bars else 0) or 0)
        info['_kline_close'] = float(
            (bars[-1].get('close') if bars else 0.0) or 0.0)
        # ★ 高 / 低也要记：一字线被撑开时**收盘价可能没变**（用户 2026-11-05）
        info['_kline_high'] = float(
            (bars[-1].get('high') if bars else 0.0) or 0.0)
        info['_kline_low'] = float(
            (bars[-1].get('low') if bars else 0.0) or 0.0)
        info['_kline_at'] = time.monotonic()

    @staticmethod
    def _reset_kline_state(info: dict) -> None:
        """下一拍必须**全量**重推（切周期 / 换合约 / 重登行情源 ✓）"""
        for key in ('_kline_frame_len', '_kline_bars_len', '_kline_first_time',
                    '_kline_time', '_kline_close', '_kline_high', '_kline_low',
                    '_kline_at'):
            info.pop(key, None)


    def _refresh_tabs(self) -> None:
        if self._quotes_blocked():
            return
        """已打开的看盘 tab：K 线增量 + 二级报价 + 持仓 ✓"""
        profile = os.environ.get('MINIBT_DESK_PROFILE') == '1'
        timings = {}

        def timed(name, fn):
            if not profile:
                return fn()
            before = time.perf_counter()
            value = fn()
            timings[name] = time.perf_counter() - before
            return value

        for symbol in list(self.tabs):
            info = self.tabs[symbol] or {}
            # ★ 换周期看门狗：超过上限还没拿到新周期的 K 线 → 退回原周期 ✓
            #   （用户 2026-11-26：切不过去时工具栏不能停在那个周期上）
            timed('cycle_wait',
                  lambda: self._watch_cycle_warmup(symbol, info))
            layout = dict(info.get('layout') or {})
            layout_symbols = [str(item or '') for item
                              in (layout.get('symbols') or [])]
            # ★ 自动布局后，第 1 格可能是策略里的另一个合约（≠ tab 名）
            #   → 第 1 格也按 layout.symbols[0] 取数，否则图上还是旧合约 ✗
            cell0_symbol = layout_symbols[0] if layout_symbols else symbol
            feed = (pick_feed(self.feeds, cell0_symbol)
                    or info.get('feed') or self.current_feed())
            if feed is None:
                continue
            length = self.tab_length(info)
            # ★ 早于取数：先看行情有没有停更 / 刚恢复（恢复时立刻全量重拉 ✓）
            timed('resume', lambda: self._watch_market_resume(symbol, info))
            frame = timed('klines', lambda: feed.klines(
                cell0_symbol, info.get('cycle') or 60, length))
            # ★ 富途日线偶尔多回一根：先裁 frame 再算指纹，否则 `count`
            #   会在 300/301 间变化 → 每一拍都 full_replace（画面反复重绘）✗
            if frame is not None and len(frame) > int(length):
                frame = frame.tail(int(length)).reset_index(drop=True)
            frame_len = len(frame) if frame is not None else 0
            # ★ 「根数」必须数**真正有数据的**行：天勤的 `get_kline_serial`
            #   在历史还没下载完时返回的是**定长占位表**（`datetime = 0`、
            #   OHLC 全 NaN），`len(frame)` 从头到尾都等于请求宽度 → 以前
            #   永远判不出「长度变了」→ 只推增量 2 根 → 图表打开只剩 2 根
            #   K 线（用户实测 ✗）。
            count, first_time, _last = timed(
                'kline_sig', lambda: _kline_signature(frame))
            # ★ 新周期的数据到了 → 结束“等数据”状态（下面会自动全量上图 ✓）
            if count:
                self._watch_cycle_warmup(symbol, info, 0)
            full_replace = bool(count and (
                count != int(info.get('_kline_bars_len') or 0)
                or first_time != int(info.get('_kline_first_time') or 0)))
            bars = timed('bars', lambda: _protocol.bars_from_frame(
                frame, 0 if full_replace else 2))
            if full_replace and len(bars) > length:
                bars = bars[-int(length):]
            if bars:
                # 正常增量只推「上一根 + 最后一根」；首次 / 新 K 线后第一拍
                # 用 full_replace 把完整历史补上 ✓
                last_time = int(bars[-1].get('time') or 0)
                last_close = float(bars[-1].get('close') or 0.0)
                last_high = float(bars[-1].get('high') or 0.0)
                last_low = float(bars[-1].get('low') or 0.0)
                if full_replace or (last_time != info.get('_kline_time')
                                    or last_close != info.get('_kline_close')
                                    or last_high != info.get('_kline_high')
                                    or last_low != info.get('_kline_low')
                                    or time.monotonic()
                                    - float(info.get('_kline_at') or 0) >= 1.0):
                    if full_replace:
                        self._note_kline_state(info, bars, frame_len)
                    else:
                        info['_kline_time'] = last_time
                        info['_kline_close'] = last_close
                        info['_kline_high'] = last_high
                        info['_kline_low'] = last_low
                        info['_kline_at'] = time.monotonic()
                    payload = _protocol.patch_kline(
                        symbol, bars if full_replace else bars[-2:],
                        replace=full_replace)
                    if cell0_symbol != symbol:
                        # ★ 策略把格 1 换成了别的合约（`DCE.l2701`）：
                        #   这份数据只属于**拥有该布局的页**（规范页）✓
                        payload['cell'] = 0
                        payload['page'] = f'chart:{symbol}'
                    timed('kline_push', lambda: self.push(payload))
                    if cell0_symbol != symbol:
                        # ★ 同合约的**其它页**（单格、看的是本 tab 合约）→
                        #   用 `symbol` 自己再取一份补上，否则它们会被上面那份
                        #   "别的合约"覆盖（用户 2026-11-20：过一会儿 ad2612
                        #   就变成 7900 的合约 ✗）
                        try:
                            own = feed.klines(symbol,
                                              info.get('cycle') or 60, length)
                            own_bars = _protocol.bars_from_frame(
                                own, 0 if full_replace else 2)
                        except Exception:                        # noqa: BLE001
                            own_bars = []
                        if own_bars:
                            timed('kline_push_own', lambda: self.push(
                                _protocol.patch_kline(
                                    symbol,
                                    own_bars if full_replace else own_bars[-2:],
                                    replace=full_replace)))
            # ★ 二级报价推送**焦点合约**（鼠标最后点的那一格），不是格 1 ✗
            page_id = f'chart:{symbol}'
            focus_symbol = self._book_focus.get(page_id) or cell0_symbol
            focus_feed = (pick_feed(self.feeds, focus_symbol) or feed)
            book = timed('book', lambda: self.book_payload(
                focus_symbol, focus_feed))
            book['symbol'] = focus_symbol
            book['page'] = page_id
            timed('book_push', lambda: self.push(book))
            position = timed('position', lambda: self.position_payload(
                cell0_symbol, feed))
            position['cell'] = 0           # 多布局：第 1 格 ✓
            if cell0_symbol != symbol:
                position['page'] = f'chart:{symbol}'   # 只给拥有布局的页 ✓
            timed('position_push', lambda: self.push(position))
            if symbol not in self.replay_symbols:
                def push_cell0_orders() -> None:
                    """第 1 格的挂单线（`symbol` 用主 tab 找 page，
                    数据按 `cell0_symbol` 筛 ✓）"""
                    payload = self.orders_payload(cell0_symbol)
                    payload['symbol'] = symbol
                    # ★ v1.3.8-2：同上（`cell0_symbol` 才是这一格的合约 ✓）
                    payload['cell_symbol'] = cell0_symbol
                    payload['cell'] = 0
                    if cell0_symbol != symbol:
                        payload['page'] = f'chart:{symbol}'
                    self.push(payload)

                timed('orders', push_cell0_orders)
            timed('cell_bars', lambda: self._push_cell_bars(symbol, info))
            timed('strategy', lambda: self._update_strategy_items(
                symbol, info, frame, main_symbol=cell0_symbol))
            timed('indicator', lambda: self._refresh_indicators(
                symbol, info, bars, frame))
        if profile and timings:
            detail = ' '.join(f'{name}={value:.3f}s'
                              for name, value in sorted(
                                  timings.items(),
                                  key=lambda item: item[1], reverse=True))
            self.push_log(f'[性能] 看盘 tab 明细：{detail}', 'info')

    # -------------------------------------------------------- 交易
    # ------------------------------------------------ 扩展功能（门面）

    def _reload_tab_klines(self, symbol: str, info: dict) -> None:
        """**只**重拉某一个 tab 的 K 线（行情恢复 / 断线重连 ✓）"""
        feed = info.get('feed') or pick_feed(self.feeds, symbol)
        if feed is None:
            return
        cycle = int(info.get('cycle') or 60)
        length = self.tab_length(info)
        frame = feed.klines(symbol, cycle, length)
        bars = _protocol.bars_from_frame(frame) if frame is not None else []
        if len(bars) > length:
            bars = bars[-int(length):]
        self._reset_kline_state(info)
        if bars:
            self._note_kline_state(
                info, bars, len(frame) if frame is not None else 0)
            self.push(_protocol.patch_kline(symbol, bars, True))
        # 格子（多布局）也要重拉，否则第 2..N 格还停在旧价格 ✓
        state = info.get('_cell_state')
        if isinstance(state, dict):
            state.clear()


    def _reload_klines(self) -> None:
        """按新的 `chart_history` 重新拉一遍已打开 tab 的 K 线 ✓"""
        for symbol, info in list(self.tabs.items()):
            feed = info.get('feed') or pick_feed(self.feeds, symbol)
            if feed is None:
                continue
            length = self.data_length()
            frame = feed.klines(symbol, info.get('cycle') or 60, length)
            info['loaded_len'] = length
            self._reset_kline_state(info)     # 长度变了 → 全量重推 ✓
            bars = _protocol.bars_from_frame(frame)
            self._note_kline_state(
                info, bars, len(frame) if frame is not None else 0)
            if bars:
                self.push(dict(_protocol.patch_kline(symbol, bars, True),
                               length=length,
                               data_length=self.chart_lengths()[1]))
        # 说明：恢复默认 / 改数据长度会各触发一次刷新，原日志会重复刷屏；
        #       只在需要排查时打开（用户要求默认静默 ✓）。
        # self.push_log(f'图表数据长度 → {self.candles_length()} 根', 'info')


    def _watch_market_resume(self, symbol: str, info: dict) -> None:
        """行情**停更 / 恢复**监控（用户实测 2026-11-03 ✗）

        午休（11:30–13:00）后，天勤的 K 线 / 报价会恢复推送；但 desk 只按
        "最后一根 K 线有没有变"判断要不要补数据，一旦某段时间里 tqsdk 没把
        新 bar 推上来（或 `wait_update` 那次丢了），图就会**冻在上午的价格**，
        用户看到的"现价"其实是上午的 → 误判盈亏 ✗。

        这里按「最后一根 bar 多久没动」判断：

        * 超过 `STALE_AFTER` 秒 → 记一笔日志（**只记一次**，不刷屏）；
        * 之后数据又动了（`_kline_at` 被刷新）→ **全量重拉**这一页的 K 线，
          并提示「行情已恢复」（相当于开盘自动补数据 ✓）。
        """
        last = float(info.get('_kline_at') or 0.0)
        if not last:
            return
        idle = time.monotonic() - last
        stale = bool(info.get('_market_stale'))
        if idle > self.STALE_AFTER:
            if not stale:
                info['_market_stale'] = True
                info['_market_stale_at'] = time.monotonic()
                if self._looks_like_session():
                    self.push_log(
                        f'{symbol} 行情已 {int(idle)} 秒没有更新（休市 / 断线？）',
                        'warning')
                    # ★ v1.3.7-92：交易时段停更 → 可按规则推手机 ✓
                    try:
                        _ops = self.ops_view()
                        if _ops is not None:
                            _ops.notify_rule(
                                'data_stale', f'行情停更：{symbol}',
                                f'{int(idle)} 秒没有新行情（休市 / 断线？）',
                                key=symbol, symbol=symbol)
                    except Exception:                        # noqa: BLE001
                        ...
            return
        if not stale:
            return
        # ★ 恢复了：清标记 + 全量重拉（`_reset_kline_state` 保证整帧重推 ✓）
        info['_market_stale'] = False
        paused = time.monotonic() - float(info.get('_market_stale_at') or 0.0)
        if paused < 1.0:
            return
        self.push_log(f'{symbol} 行情已恢复（停更 {int(paused)} 秒），重新拉取数据',
                      'success')
        self.push(_protocol.patch_toast(
            f'{symbol} 行情已恢复，正在补齐数据…', 'info'))
        self._reload_tab_klines(symbol, info)


    @staticmethod
    def _looks_like_session(now: float | None = None) -> bool:
        """现在像不像**交易时段**（周一到周五，09:00–15:00 / 21:00–次日 02:30）✓

        只用来决定"要不要提示行情停了"，不参与任何交易逻辑 ✓
        """
        stamp = time.localtime(time.time() if now is None else now)
        if stamp.tm_wday >= 5:                       # 周六 / 周日
            return False
        minutes = stamp.tm_hour * 60 + stamp.tm_min
        return (9 * 60 <= minutes <= 15 * 60) or (21 * 60 <= minutes
                                                  or minutes <= 150)


    def _chart_symbols(self) -> list[str]:
        """所有打开着的图表 / 多布局格子里的代码（订阅用 ✓）"""
        out: list[str] = []
        for symbol, info in (self.tabs or {}).items():
            candidates = [str(info.get('symbol') or symbol)]
            layout = dict(info.get('layout') or {})
            candidates.extend(str(item or '') for item
                              in (layout.get('symbols') or []))
            for item in candidates:
                if item and item not in out:
                    out.append(item)
        return out


    def _sync_chart_subscriptions(self) -> None:
        """把「正在画图的代码」推给各行情源（加密 K 线 / 盘口订阅 ✓）"""
        charts = self._chart_symbols()
        for feed in list(getattr(self, 'feeds', []) or []):
            setter = getattr(feed, 'set_charts', None)
            if not callable(setter):
                continue
            try:
                setter(charts)
            except Exception:                                    # noqa: BLE001
                ...


    def _on_open_chart(self, payload) -> None:
        symbol = str(payload.get('symbol') or '')
        if not symbol:
            return
        # ★ `tab_id` = 前端页签 id（`chart:SHFE.ad2612` / `…~2`）。
        #   同一合约开多页时，**策略 / 布局**按这一页取，不再共享 ✓
        #   （⚠ 下面原有的 `page = f'chart:{symbol}'` 是**账户/买卖盘**的页键，
        #     两者不是一个东西，别混用）
        tab_id = str((payload or {}).get('page') or '')
        if not tab_id and (payload or {}).get('new'):
            # ★ 同合约多开：算一个空闲页签 id（`chart:X~2`…）→ 推 `open_tab`
            #   时带上它，前端就会**新开一页**并把 pageId 对齐（2026-11-22）✓
            tab_id = self._unique_page_tag(symbol)
        if tab_id:
            self._page_info(tab_id, symbol)
        feed = pick_feed(self.feeds, symbol)
        # ★ 先做 **1 秒行情体检**：服务器维护 / 断线时直接不开图，
        #   不要让 `get_kline_serial` / 合约查询把主线程卡几分钟 ✓
        if (feed is not None
                and getattr(feed, 'available', lambda: False)()
                and getattr(feed, 'api', None) is not None):
            reason = self._preflight(symbol)
            if reason:
                self.push_log(f'打开图表失败：{reason}', 'error')
                self.push(_protocol.patch_toast(reason, 'error',
                                                detail=symbol))
                self.push_alert('行情不可用', reason, detail=symbol,
                                level='warning')
                return
        issue = ''
        # ★ v1.3.7-67：股票（富途）**不做合约清单校验** —— `symbol_issue()`
        #   会去查天勤合约表（多账户 / 刚登录时可能几秒）→ 开图一直转圈 ✗
        if not _chart_is_stock(symbol):
            try:
                issue = self.symbol_issue(symbol)
            except Exception:                                    # noqa: BLE001
                issue = ''
        # ★ 一般桌面端开图：合约没在缓存里 → 先强制重取一次合约清单；
        #   仍找不到才提醒并跳过（用户要求：不要第一次误杀合法合约）✓
        if issue and feed is not None and getattr(
                feed, 'available', lambda: False)() and not _chart_is_stock(symbol) and not symbol.startswith('KQ.'):
            exchange = symbol.split('.')[0].upper()
            known = self._refresh_futures_contracts(feed, exchange)
            if symbol in known:
                issue = ''
        if issue:
            self.push_log(f'打开图表：{issue}', 'warning')
            self.push(_protocol.patch_toast(f'打开图表：{issue}', 'warning'))
            if (feed is not None
                    and getattr(feed, 'available', lambda: False)()
                    and not _chart_is_stock(symbol)
                    and not symbol.startswith('KQ.')):
                self.push_alert('合约不存在 / 无法加载',
                                issue, detail=symbol, level='warning')
                return
        cycle = int(payload.get('cycle') or (
            86400 if _chart_is_stock(symbol) else 60))
        # 保留已有状态（指标选择、指标节流时间戳…）✓
        #   行情 / 指标写 **symbol 级**（两页共享）；策略 / 布局读**页级** ✓
        tab_name = str(payload.get('name') or '') or self._name_of(symbol)
        base = self.tabs.setdefault(symbol, {})
        base.update({'feed': feed, 'cycle': cycle, 'name': tab_name})
        info = (self._page_info(tab_id, symbol) if tab_id else base)
        self.push({**_protocol.patch_open_tab(symbol, tab_name, cycle),
            **self._page_tag(tab_id)})
        # ★ 首次打开这一页 → 按**格 1 的合约**自动选账户（用户 2026-11-05 ✓）
        #   股票 → 富途模拟；期货 → 快期模拟（**即使是实盘也默认快期模拟**）。
        #   之后用户自己切的账户一律保留（只初始化一次 ✓）
        page_key = f'chart:{symbol}'
        cell_key = f'{page_key}#0'
        if cell_key not in self._account_keys and page_key not in self._account_keys:
            # ★ 用户 2026-11-24：新开实时图表 → 用首页 / 其它图表里切到的
            #   **默认账户**起步（股票仍固定富途模拟，期货才可选 kq / real ✓）
            self._set_account_key(cell_key, self._default_account_for(symbol),
                                  '开图默认')
        # ★ 初始长度 = 设置 → 图表配置 → 期货数据长度（`chart_data_length`）；
        #   指标 / 策略使用同一个 `tab_length`，避免左侧只有指标线、没有 K 线 ✗
        data_length = self.data_length()
        frame = feed.klines(symbol, cycle, data_length) if feed else None
        if frame is not None and len(frame) > int(data_length):
            frame = frame.tail(int(data_length)).reset_index(drop=True)
        base['loaded_len'] = data_length
        bars = _protocol.bars_from_frame(frame)
        length = self.tab_length(info)
        if len(bars) > length:
            bars = bars[-int(length):]
        self._reset_kline_state(info)
        self._note_kline_state(
            info, bars, len(frame) if frame is not None else 0)
        self.push(_protocol.patch_kline(symbol, bars, True))
        if not bars:
            # 天勤刚订阅时返回的是**定长占位表**（时间 0 / 价格 NaN）→
            # 不是“没数据”，而是历史还在路上（`_fast_call` 不等初始化 ✓），
            # 下一拍 `_refresh_tabs` 会自动全量补上 ✓
            if frame is not None and len(frame):
                self.push_log(f'{symbol} K 线加载中…', 'info')
            else:
                self.push_log(f'{symbol} 没有 K 线数据'
                              '（该合约可能没有行情权限 / 已停牌）', 'warning')
                self.push(_protocol.patch_toast(
                    f'{symbol} 没有 K 线数据（检查行情权限）', 'warning'))
        self.push(self.book_payload(symbol, feed))
        self.push(self.position_payload(symbol, feed))
        page = f'chart:{symbol}'
        own = self.account_key_for(f'{page}#0')
        account = self.account_payload(symbol=symbol, key=own)
        account['symbol'] = symbol
        account['page'] = page
        account['cell'] = 0                    # 格 1（多布局每格独立 ✓）
        self.push(account)
        kind = self.account_kind_payload()
        kind['page'] = page
        kind['cell'] = 0
        kind['active'] = own
        self.push(kind)
        state = self.trading_state(symbol)
        state['page'] = page
        state['cell'] = 0
        self.push(state)
        self.push(self.indicator_payload(symbol, page=tab_id))
        if info.get('chart_type'):
            self.push({**self._page_tag(tab_id), 'type': 'chart_type',
                       'symbol': symbol, 'kind': info['chart_type']})
        layout = info.get('layout') or {}
        if layout.get('cols') or layout.get('rows'):
            self.push({**self._page_tag(tab_id), 'type': 'layout',
                       'symbol': symbol,
                       'cols': int(layout.get('cols') or 1),
                       'rows': int(layout.get('rows') or 1),
                       'symbols': list(layout.get('symbols') or [symbol]),
                       'names': [self._name_of(str(item or ''))
                                 for item in (layout.get('symbols')
                                              or [symbol])],
                       'cycle': int(info.get('cycle') or 60)})


    def _on_close_chart(self, payload) -> None:
        """关图表页：`page` 精确关某一页；只给 `symbol` 则关它的**所有页** ✓

        ★ 2026-11-22：以前只 `tabs.pop(symbol)`、**不推 `close_tab`** → MCP / PI
        调 `desk_close_chart` 时界面上的图表还留着（工具描述却写"关闭图表" ✗）。
        现在：
        * 真的推 `close_tab`（带 `page`，同合约多页也能精确关 ✓）；
        * 关某一页时**不动**其它页（`tabs[symbol]` 只有规范页被关时才删）；
        * 顺手清掉该页的策略 / 回放 / 指标缓存 ✓
        """
        payload = payload or {}
        page = str(payload.get('page') or '')
        symbol = str(payload.get('symbol') or '')
        canonical = f'chart:{symbol}' if symbol else ''
        targets = [page] if page else self._pages_of_symbol(symbol)
        if not page and symbol and not targets:
            targets = [canonical]        # 兜底：至少把规范页关掉 ✓
        for item in targets:
            if symbol and item == canonical:
                self.tabs.pop(symbol, None)
            self._page_infos.pop(item, None)
            for store_name in ('_local_indicators',):
                store = getattr(self, store_name, None)
                if isinstance(store, dict):
                    store.pop(item, None)
            getattr(self, '_local_overlays', {}).pop(item, None)
            self.push({'type': 'close_tab', 'page': item,
                       'symbol': symbol or item[len('chart:'):].split('~')[0]})
        if not page and symbol:
            # 兜底再推一条"按合约关"（前端会把 `chart:SYMBOL` 关掉，幂等 ✓）
            self.push({'type': 'close_tab', 'symbol': symbol})
            self.replay_symbols.discard(symbol)
            self._replay_open_symbols.discard(symbol)

    #: 支持的周期（秒）—— 和前端 `CYCLE_GROUPS` / `protocol.PERIOD_MENU` 对齐 ✓
    CYCLES_SUPPORTED = (1, 5, 15, 30, 60, 180, 300, 900, 1800, 2700, 3600,
                        7200, 14400, 86400, 172800, 259200, 604800, 2592000)

    def _on_set_cycle(self, payload) -> None:
        """换周期 —— **按格**（多布局每格可以不同周期 ✓）

        用户 2026-11-03：以前工具栏周期只对**格 1** 生效，右键菜单却把
        **所有格**都换掉 ✗。现在带 `cell`：只换那一格（第 1 格同时更新
        页面周期 `info['cycle']`，tab 名 / 回放 / 画线键仍以它为准）。
        """
        symbol = str(payload.get('symbol') or '')
        try:
            cycle = max(1, int(payload.get('cycle') or 60))
        except (TypeError, ValueError):
            cycle = 60
        if payload.get('local'):
            # ★ 本地图表：周期由 CSV 的 `duration` 决定，**不可切换**（前端按钮也是灰的）
            message = ('本地图表的周期由数据文件决定（不可切换）；'
                       '要换周期请换一份 CSV，或改用实时图表')
            self.push(_protocol.patch_toast(message, 'info'))
            self.push_log(message, 'info')
            self._cycle_error = message
            return False
        tab = self._resolve_tab_symbol(symbol) or symbol
        info = dict(self.tabs.get(tab) or {})
        try:
            cell = max(0, int(payload.get('cell') or 0))
        except (TypeError, ValueError):
            cell = 0
        # ★ 不支持的周期**直接拒绝**：以前照样写进 `info['cycle']` 再去订阅
        #   天勤 → 拿回空 DataFrame → 推一个 `reset` 的 kline 补丁 →
        #   **图表被清空**，看起来就是"切不过去"（用户 2026-11-08 实测 ✗）
        if cycle not in self.CYCLES_SUPPORTED:
            message = (f'不支持的周期：{payload.get("cycle")!r}（周期单位是秒，'
                       '5 分钟 = 300）')
            self.push(_protocol.patch_toast(message, 'warning'))
            self._push_cycle_revert(tab, info, cell)
            self.push_log(message, 'warning')
            return False
        # ★ 图表上有策略时**不能换周期**（用户 2026-11-22）：
        #   策略的合约 / 指标是按固定周期建的，换周期取不到对应数据 →
        #   以前静默失败 / 图上什么都没变，现在明确提醒先删策略 ✓
        strategy = (info.get('strategy') or {}).get('name') or ''
        if strategy:
            message = (f'该图表已加载策略「{strategy}」：策略里的合约是**固定周期**的，'
                       '切换周期与策略冲突 → 请先删除策略，再切换周期'
                       '（指标不受影响，有指标也能换周期 ✓）')
            try:
                self.push_alert('先删除策略再切换周期', message,
                                detail='策略以固定周期的 K 线计算指标；'
                                       '换周期后取不到该合约对应周期的数据。',
                                level='warning')
            except Exception:                                    # noqa: BLE001
                ...
            self.push(_protocol.patch_toast(message, 'warning'))
            self.push_log(message, 'warning')
            self._cycle_error = message
            self._push_cycle_revert(tab, info, cell)
            return False
        feed = (info.get('feed') or pick_feed(self.feeds, tab)
                or self.current_feed())
        layout = dict(info.get('layout') or {})
        symbols = [str(item or '') for item in (layout.get('symbols') or [])]
        cycles = [int(item or 0) for item in (layout.get('cycles') or [])]
        while len(cycles) <= cell:
            cycles.append(0)
        # 这一格自己的合约（多布局每格不同）
        # ★ 格 1 也可能**不是** tab 合约（策略自动布局：`layout.symbols[0]`
        #   是策略里的合约）→ 以前只对 `cell > 0` 取格合约 → 切格 1 的周期
        #   拿的是**另一个合约**的数据（推上去还会被前端按错格路由 ✗）
        target = tab
        if cell < len(symbols) and symbols[cell]:
            target = symbols[cell]
        target_feed = pick_feed(self.feeds, target) or feed
        # ★ **先取数据、后改状态**：取不到就别动 `info['cycle']` / `tabs`，
        #   否则 tab 显示 5 分、图里还是旧数据（甚至被空 kline 清空）✗
        frame = (target_feed.klines(target, cycle, self.tab_length(info))
                 if target_feed is not None else None)
        bars = _protocol.bars_from_frame(frame) if frame is not None else []
        feed_ready = bool(target_feed is not None
                          and getattr(target_feed, 'available', lambda: True)())
        # ★ 用户 2026-11-26：「有指标时切换周期又不行了」
        #   真凶**不是指标**：天勤**第一次订阅某个周期**时，
        #   `get_kline_serial` 头几拍只有占位行（历史还在下载）→ 这里拿到
        #   空 `bars` 就直接拒绝 → 同一个周期「第一次切永远失败、再切一次
        #   才好」✗（有指标时线上的缓存更明显，才让人以为是指标挡的）。
        #   现在：**先接受**该周期（工具栏照常显示新周期），图**一个字节都不动**
        #   （绝不推空 kline 清屏），刷新节拍拿到数据后自动全量上图；
        #   超过 `CYCLE_WARMUP_SECONDS` 还没数据 → 自动退回原周期 ✓
        #
        #   ⚠ 只有“根本没有行情源”（`target_feed is None`，离线 / 单测）才照旧
        #     直接记录并推补丁 —— 那种情况本来就没数据可保，也不会“卡住”✓
        no_feed = target_feed is None
        pending = info.get('_cycle_wait')
        # 上一次切换还在等数据（同一格）→ 继续沿用**图上真实显示**的周期 ✓
        carried = (int(pending.get('previous') or 0)
                   if isinstance(pending, dict)
                   and int(pending.get('cell') or 0) == cell else 0)
        previous = carried or (
            int(info.get('cycle') or 0) if cell == 0
            else int(cycles[cell] or info.get('cycle') or 0))
        previous = int(previous or cycle)
        # ★ 点的是**当前就是这个**的周期 → 什么都不用做（别再起一次“等数据”✗）
        same_cycle = bool(cycle == previous and not carried)
        # ★ 有行情源但首拍没数据 → 一律进“等数据”状态（哪怕 api 暂时不可用），
        #   这样最坏情况也只是 20 秒后**退回原周期**，不会静默地停在错的周期上 ✗
        warmup = bool(target_feed is not None and not bars and not same_cycle)
        cycles[cell] = cycle
        layout['cycles'] = cycles
        info['layout'] = layout
        info['feed'] = feed
        if cell == 0:
            info['cycle'] = cycle           # 页面主周期 ✓
        if warmup:
            info['_cycle_wait'] = {'cell': int(cell), 'cycle': int(cycle),
                                   'previous': previous,
                                   'label': self.cycle_label(cycle),
                                   'at': time.monotonic(),
                                   'frame_len': (len(frame)
                                                 if frame is not None else -1),
                                   'feed_ready': feed_ready}
        else:
            # 只清自己这一格的等待标记（别格的计时器不能误杀 ✓）
            if not isinstance(pending, dict) \
                    or int(pending.get('cell') or 0) == cell:
                info.pop('_cycle_wait', None)
        self.tabs[tab] = info
        if cell == 0:
            self._reset_kline_state(info)
            if bars:
                self._note_kline_state(
                    info, bars, len(frame) if frame is not None else 0)
                self.tabs[tab] = info
                payload = _protocol.patch_kline(tab, bars, True)
                # ★ 格 1 装的是**另一个合约**（策略自动布局）→ 必须带
                #   `cell` + `page`，否则前端按合约找不到格位（`cellIndexOf`
                #   为 -1 且多格 → 直接跳过）→ 图不刷新，看起来就是
                #   "有概率切不过去"✗（和 `_refresh_tabs` 同一口径 ✓）
                if target != tab:
                    payload['cell'] = 0
                    payload['page'] = f'chart:{tab}'
                self.push(payload)
                # ★ 切周期成功 → **单独**推一个 `cycle` 确认（前端靠它取消
                #   “切失败就退回”的兜底计时器）。**不能**挂在每一拍的 kline 上：
                #   同合约开两页时 kline 是广播的，会把另一页的周期也改掉 →
                #   那一页的画线键（`合约|周期`）跟着变 → 画线看起来“消失”✗
                self.push({'type': 'cycle', 'symbol': tab, 'cell': 0,
                           'cycle': int(cycle)})
            elif no_feed:
                # 离线 desk / 单测：没有行情源 → 照旧推（空）kline 把周期同步过去 ✓
                self._note_kline_state(info, [], 0)
                self.tabs[tab] = info
                self.push(_protocol.patch_kline(tab, [], True))
            elif warmup:
                message = (f'正在取 {self.cycle_label(cycle)} 的 K 线'
                           '（该周期首次切换要先下载历史，图稍后自动刷新）')
                self.push(_protocol.patch_toast(message, 'info'))
                self.push_log(message, 'info')
        else:
            # 丢掉这一格的指纹 → 下一拍按新周期推全量 ✓
            state = info.get('_cell_state')
            if isinstance(state, dict):
                state.pop(cell, None)
            self.tabs[tab] = info
            if bars or no_feed:
                # ★ 带上 `cycle`：前端靠它把「工具栏周期」同步成这一格的周期
                #   （以前只有 kline，前端不知道第 2 格是多少分钟 ✗ 用户 2026-11-08）
                # ★ 再带上 `page`（只给**拥有这份布局的页**）：否则同一合约的
                #   单格第二页也会把 `cell=n` 的数据画进自己的图上 ✗
                #   （与 `_push_cell_bars` 同一口径 ✓）
                self.push(dict(_protocol.patch_kline(tab, bars, True),
                               cell=cell, cycle=cycle,
                               page=f'chart:{tab}'))
            elif warmup:
                # 先不推（空 kline 会把这一格清空 ✗）→ 下一拍拿到数据再推 ✓
                self.push_log(f'正在取第 {cell + 1} 格 '
                              f'{self.cycle_label(cycle)} 的 K 线…', 'info')
        # ★ 2026-11-22 用户要求：**有指标也能换周期** ——
        #   以前 kline 换新周期了，但指标缓存（`_ind_bar` / `_ind_cache`）
        #   还按旧周期算过 → 不再重算 → 图上还是旧周期的线，看着像"切不过去" ✗
        #   现在：丢掉这一格的指标缓存 → **立刻按新周期重算并下发**
        #   （等价于"先删指标 → 换周期 → 再把指标加回来"，指标 key / 参数不变 ✓）
        try:
            if cell == 0:
                for key in ('_ind_bar', '_ind_at', '_ind_cache'):
                    info.pop(key, None)
                self.tabs[tab] = info
                if bars and info.get('indicators'):
                    self.push(self.indicator_payload(tab))
            else:
                cells_now = (info.get('layout') or {}).get('cells') or []
                items = (cells_now[cell].get('indicators') or []
                         if cell < len(cells_now)
                         and isinstance(cells_now[cell], dict) else [])
                if items and bars:
                    payload = self._cell_indicator_payload(
                        tab, info, cell, target, items)
                    payload['cycle'] = cycle
                    self.push(payload)
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'换周期后重算指标失败：{error!r}', 'warning')
        return True

    #: 换周期「数据在路上」的上限（秒）
    #: 天勤新周期的 serial 首拍只有占位行（历史还在下载），一般几秒就有数据；
    #: 超过这个时间还是没有 → 认为该周期真的取不到，退回原周期 ✓
    CYCLE_WARMUP_SECONDS = 20.0

    COMMANDS: ClassVar[dict[str, str]] = {
        'open_chart': '_on_open_chart',
        'close_chart': '_on_close_chart',
        'set_cycle': '_on_set_cycle',
    }
