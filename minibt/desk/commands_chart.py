"""图表页命令（从 `app.py` 拆出的第三个域）。

包含：tab / 周期 / 布局页状态、K 线刷新（全量 vs 增量判断）、
开图 / 关图 / 换周期、可见图表订阅同步。

字段仍在 `Desk.__init__`，命令表仍在 `app.py`。
"""
from __future__ import annotations

# ruff: noqa: B023  (闭包在循环里立即执行，安全)
import json
import os
import time
from typing import Any, ClassVar

from . import data_quality as _data_quality
from . import market_sessions as _market_sessions
from . import protocol as _protocol
from . import symbols as _symbols
from .i18n import t
from .feeds import pick_feed
from .kline_utils import (
    frame_looks_incomplete as _frame_looks_incomplete,
    kline_signature as _kline_signature,
)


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
        # ★ 用实例自己的 dict：`_page_infos` 是类属性 `{}` 时以前直接原地改它
        #   → 多个 Desk 实例 / 测试之间互相串页信息 ✗
        store = self.__dict__.get('_page_infos')
        if not isinstance(store, dict):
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
        info.page = page
        return info

    def _save_page_info(self, tab: str, info: dict) -> None:
        """保存页状态：规范页 / 普通 dict 写回 `self.tabs[tab]`；页包装器写本地即持久 ✓"""
        if isinstance(info, self._PageInfo):
            return
        self.tabs[tab] = info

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
                    '_kline_at', '_kline_checked_at', '_kline_feed_ver',
                    '_kline_cheap_state', '_last_closed_time',
                    '_last_bar_change_from'):
            info.pop(key, None)

    @staticmethod
    def _cell_kline_key(frame, count=None, first=None, last=None) -> tuple:
        """格 2..N 的 K 线指纹（和 `_push_cell_bars` 判定口径完全一致）✓"""
        if count is None or first is None or last is None:
            count, first, last = _kline_signature(frame)
        try:
            close = round(float(frame['close'].iloc[-1]), 6)
            high = round(float(frame['high'].iloc[-1]), 6)
            low = round(float(frame['low'].iloc[-1]), 6)
        except Exception:                                        # noqa: BLE001
            close = high = low = 0.0
        return (int(count), int(first), int(last), close, high, low)

    @staticmethod
    def _frame_incomplete_hold(info: dict, cell: int, frame) -> bool:
        """占位表（只有 2 根有效 K 线）先等历史下载；最多等 2.5 秒兜底 ✓"""
        marks = info.get('_frame_incomplete_at')
        if not isinstance(marks, dict):
            marks = info['_frame_incomplete_at'] = {}
        if not _frame_looks_incomplete(frame):
            marks.pop(int(cell), None)
            return False
        now = time.monotonic()
        started = float(marks.setdefault(int(cell), now))
        return now - started < 2.5

    @staticmethod
    def _cache_kline_frame(info: dict, symbol: str, cycle: int, frame,
                           cell: int | None = None) -> None:
        """缓存最近一帧有效 K 线（按 合约 + 周期）✓

        ★ 实时图表回放必须**任何时段**都能用（午休 / 收盘 / 周末）：
          图表已经显示出来的历史 K 线可能比行情源下一次 `get_kline_serial`
          更可靠（新长度 / 新周期首拍会返回占位表）；回放先复用这份缓存，
          不必等网络重新下载，也不会误报「没有可用的历史 K 线」✗。
        """
        if frame is None or not hasattr(frame, 'to_dict'):
            return
        try:
            snapshot = frame.copy() if hasattr(frame, 'copy') else frame
        except Exception:                                        # noqa: BLE001
            snapshot = frame
        record = (str(symbol or ''), int(cycle or 0), snapshot)
        if cell is None:
            info['_last_frame'] = record
        else:
            info.setdefault('_cell_frames', {})[int(cell)] = record


    def _refresh_tabs(self) -> None:
        if self._quotes_blocked():
            return
        """已打开的看盘 tab：K 线增量 + 二级报价 + 持仓 ✓"""
        # ★ 回放等新周期 / 新长度历史下载完成 → 下一拍自动续上（非阻塞）✓
        try:
            self._retry_pending_replays()
        except Exception:                                        # noqa: BLE001
            ...
        profile = os.environ.get('MINIBT_DESK_PROFILE') == '1'
        timings = {}
        refresh_started = time.perf_counter()

        def timed(name, fn):
            before = time.perf_counter()
            value = fn()
            timings[name] = timings.get(name, 0.0) + (
                time.perf_counter() - before)
            return value

        # ★ P0-4：按当前可见页刷新（后台 tab 降频：每 4 拍 = 2s 一次）
        #   - 旧客户端没上报 page/symbol → 保持全量刷新（兼容测试 ✓）
        #   - 激活页的 symbol → 每拍刷新；隐藏 tab → 每 4 拍一次
        state = getattr(self, 'ui_state', None) or {}
        page_id = str(state.get('page') or '')
        active_symbol = str(state.get('symbol') or '')
        if not active_symbol and page_id.startswith('chart:'):
            active_symbol = page_id[len('chart:'):].split('~', 1)[0]
        has_page_hint = bool(page_id or state.get('symbol'))
        self._refresh_tabs_seq = int(
            getattr(self, '_refresh_tabs_seq', 0) or 0) + 1
        # ★ 隐藏 tab 不再同一拍一起刷新（8 个 tab 会凑成 300ms 尖峰）：
        #   每拍只轮转 1 个隐藏 tab（没有激活图表时 2 个），平滑分摊 CPU ✓
        allowed_bg: set = set()
        if has_page_hint:
            hidden = [item for item in self.tabs if item != active_symbol]
            if hidden:
                budget = 1 if active_symbol else 2
                cursor = int(getattr(self, '_bg_refresh_cursor', 0) or 0)
                for offset in range(min(budget, len(hidden))):
                    allowed_bg.add(hidden[(cursor + offset) % len(hidden)])
                self._bg_refresh_cursor = (cursor + budget) % len(hidden)
        for symbol in list(self.tabs):
            info = self.tabs[symbol] or {}
            # ★ 用户点了「停止加载」：这一页不再取数 / 重试 / 算指标，
            #   直到点「重试」或重新 open_chart 才恢复 ✓
            if info.get('_load_cancelled'):
                continue
            if (has_page_hint and symbol != active_symbol
                    and symbol not in allowed_bg):
                # 隐藏页：这拍不取数 / 不算指标 / 不推补丁 → 留给轮转拍
                continue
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
            # ★ Talyx 式断线：先暂停每拍重试；行情源恢复 live 并冷却后
            #   自动重试一次，避免重连后永久卡在「行情断开」✓
            if info.get('_market_disconnected'):
                if self._maybe_auto_retry_market_disconnected(info, feed):
                    timed('market_status', lambda: self._maybe_push_market_status(
                        symbol, info, feed))
                    continue
            if (feed is not None and not getattr(self, 'offline', False)
                    and not bool(getattr(feed, 'available', lambda: True)())):
                self._mark_market_disconnected(
                    symbol, info, feed, '行情连接已断开（行情源未连接）')
                continue
            # ★ A8 前半：行情状态 / 失败原因 / 重试（状态变化才推，不刷屏）✓
            if not info.get('_market_retry_pending'):
                timed('market_status', lambda: self._maybe_push_market_status(
                    symbol, info, feed))
            if feed is None:
                continue
            length = self.tab_length(info)
            # ★ 早于取数：先看行情有没有停更 / 刚恢复（恢复时立刻全量重拉 ✓）
            timed('resume', lambda: self._watch_market_resume(symbol, info))
            # ★ 行情源版本未变（安静时段 / 休市）→ 跳过 K 线取数 / 签名 /
            #   指标重算，只更新盘口 / 持仓 / 挂单（首拍 / 切周期不跳过）✓
            version_getter = getattr(feed, 'symbol_version', None)
            feed_version = (version_getter(cell0_symbol)
                            if callable(version_getter)
                            else getattr(feed, 'update_version', None))
            version_changed = bool(
                feed_version is not None
                and info.get('_kline_feed_ver') is not None
                and info.get('_kline_feed_ver') != feed_version)
            # ★ 只有之前已经拿到**真实 K 线**时才能按版本跳过；
            #   占位表不能把 `_kline_feed_ver` 写进去（否则新切合约的按合约
            #   版本是 0 → 后续每拍都跳过，图永远空白 ✗）
            prev_bars = int(info.get('_kline_bars_len') or 0)
            # ★ 版本相同也要每隔几秒强制校验一次：如果行情源的按合约版本
            #   追踪失效（is_changing 异常等），不能永久跳过取数 → 图表停更 ✗
            checked_at = float(info.get('_kline_checked_at') or 0.0)
            now_mono = time.monotonic()
            if (feed_version is not None
                    and info.get('_kline_feed_ver') == feed_version
                    and prev_bars > 0
                    and not info.get('_cycle_wait')
                    and now_mono - checked_at < 2.0):
                self._push_watch_payloads(symbol, cell0_symbol, feed, timed,
                                          skip_market=True)
                changed_pages: list = []
                timed('cell_bars', lambda: self._push_cell_bars_pages(
                    symbol, info, changed_out=changed_pages))
                if changed_pages:
                    timed(
                        'page_sidecars',
                        lambda: self._refresh_page_cell0_sidecars(
                            symbol, changed_pages))
                # ★ 第 60 轮：行情版本未变会跳过本拍指标/策略合并；若此时已有
                #   暂存的策略补丁（后台策略结果在 tick 开头应用），先别在
                #   `_flush_deferred_indicator_pushes` 单独推出去 → 留到下一次
                #   真实刷新与指标尾部增量合并成一条补丁 ✓
                if isinstance(info.get('_pending_strategy_payload'), dict) \
                        and info.get('indicators'):
                    info['_ind_defer_hold'] = True
                # ★ 第 74 轮：非规范页（chart:X~2）的暂存策略补丁也要 hold；
                #   否则 `_flush_deferred_indicator_pushes` 会在本拍单独推一条
                #   策略补丁，不能与本页下一次指标尾部增量合并 ✗
                self._hold_pending_strategy_pages(symbol, info)
                continue
            info['_kline_checked_at'] = now_mono
            fetch_error = False
            try:
                frame = timed('klines', lambda: self._window_klines(
                    feed, cell0_symbol, info.get('cycle') or 60, length,
                    owner=f'chart:{symbol}#0', window='latest',
                    # 行情版本变了 → 不命中旧窗口缓存，立即重新取数 ✓
                    ttl=(0 if (version_changed or info.get('_cycle_wait'))
                         else None)))
            except Exception:                                    # noqa: BLE001
                frame = None
                fetch_error = True
            # ★ 富途日线偶尔多回一根：先裁 frame 再算指纹，否则 `count`
            #   会在 300/301 间变化 → 每一拍都 full_replace（画面反复重绘）✗
            if frame is not None and len(frame) > int(length):
                frame = frame.tail(int(length)).reset_index(drop=True)
            frame_len = len(frame) if frame is not None else 0
            # ★ 廉价尾部指纹：同一根 K 线里只有报价波动 / 其他合约更新时，
            #   跳过全列 numpy 签名 + bars 重建 + 指标刷新（仍推盘口 / 持仓）✓
            cheap_state = None
            try:
                if frame is not None and frame_len:
                    stamps = frame['datetime']
                    last_stamp = int(stamps.iloc[-1])
                    last_close = float(frame['close'].iloc[-1])
                    # ★ 占位表（时间 0 / NaN）不算有效尾巴，不能拿它跳过取数
                    if last_stamp > 0 and last_close == last_close:
                        cheap_state = (
                            int(frame_len), int(stamps.iloc[0]),
                            last_stamp,
                            round(float(frame['open'].iloc[-1]), 6),
                            round(float(frame['high'].iloc[-1]), 6),
                            round(float(frame['low'].iloc[-1]), 6),
                            round(last_close, 6),
                            round(float(frame['volume'].iloc[-1]), 6),
                            str(cell0_symbol), int(info.get('cycle') or 60),
                        )
            except Exception:                                    # noqa: BLE001
                cheap_state = None
            if (cheap_state is not None
                    and prev_bars > 0
                    and info.get('_kline_cheap_state') == cheap_state
                    and not info.get('_cycle_wait')):
                info['_kline_feed_ver'] = feed_version
                self._push_watch_payloads(symbol, cell0_symbol, feed, timed)
                frame_cache = ({(id(feed), str(cell0_symbol),
                                 int(info.get('cycle') or 60)): frame}
                               if frame is not None else {})
                changed_pages: list = []
                timed('cell_bars', lambda: self._push_cell_bars_pages(
                    symbol, info, frame_cache, changed_out=changed_pages))
                if changed_pages:
                    timed(
                        'page_sidecars',
                        lambda: self._refresh_page_cell0_sidecars(
                            symbol, changed_pages))
                continue
            # ★ 「根数」必须数**真正有数据的**行：天勤的 `get_kline_serial`
            #   在历史还没下载完时返回的是**定长占位表**（`datetime = 0`、
            #   OHLC 全 NaN），`len(frame)` 从头到尾都等于请求宽度 → 以前
            #   永远判不出「长度变了」→ 只推增量 2 根 → 图表打开只剩 2 根
            #   K 线（用户实测 ✗）。
            count, first_time, _last = timed(
                'kline_sig', lambda: _kline_signature(frame))
            now_fail = time.monotonic()
            if count == 0:
                if fetch_error:
                    err_since = float(info.get('_kline_error_since') or 0.0)
                    if not err_since:
                        info['_kline_error_since'] = now_fail
                    elif now_fail - err_since >= 2.0:
                        self._mark_market_disconnected(
                            symbol, info, feed,
                            '行情请求失败（网络 / 行情源可能已断开）')
                        continue
                else:
                    empty_since = float(info.get('_kline_empty_since') or 0.0)
                    available = True
                    try:
                        available = bool(feed.available())
                    except Exception:                        # noqa: BLE001
                        available = False
                    grace = float(self.KLINE_EMPTY_GRACE)
                    if available and not self.offline:
                        try:
                            health = self._feed_health_of(feed)
                            if str(health.get('state') or '') == 'live':
                                # ★ 刚重连 / 刚切账户后历史从免费行情源下载较慢，
                                #   源已 live 时别 15 秒就判“行情断开”吓人 ✓
                                grace = max(grace, float(
                                    getattr(self, 'KLINE_EMPTY_GRACE_LIVE',
                                            45.0)))
                        except Exception:                    # noqa: BLE001
                            ...
                    if not empty_since:
                        info['_kline_empty_since'] = now_fail
                    elif (now_fail - empty_since >= grace
                          and not info.get('_cycle_wait')):
                        # ★ 刚启动 / 刚订阅时 TqSdk 历史常要 5~10 秒才从占位表
                        #   变成有效 K 线：以前 4 秒就判「行情无数据」并停掉整页
                        #   刷新 → 图看起来连不上（紧接着点重连又容易叠加别的问题）。
                        #   宽限提高；而且行情源本身可用时只标记这一页，不写坏
                        #   全局行情源状态（右侧栏 failed vs 首页 connected ✗）✓
                        self._mark_market_disconnected(
                            symbol, info, feed,
                            '行情无数据（网络 / 行情源可能已断开）',
                            note_feed=not available)
                        continue
            else:
                info.pop('_kline_empty_since', None)
                info.pop('_kline_error_since', None)
                if info.pop('_market_retry_pending', None):
                    # 断线自动重试成功 → 主动推一次 live 状态，清掉左上角断线提示 ✓
                    info.pop('_market_status_sig', None)
                    try:
                        self._maybe_push_market_status(symbol, info, feed)
                    except Exception:                        # noqa: BLE001
                        ...
            wait = info.get('_cycle_wait')
            wait_cycle = int(wait.get('cycle') or 0) if isinstance(
                wait, dict) else 0
            wait_cell = int(wait.get('cell') or 0) if isinstance(
                wait, dict) else -1
            waiting_this_cycle = bool(
                wait_cycle and wait_cell == 0
                and wait_cycle == int(info.get('cycle') or 60))
            using_fallback = False
            current_cycle = int(info.get('cycle') or 60)
            fallback_cycle = 0
            # ★ 新周期首拍还没历史（占位表）：继续用**上一个周期**的 K 线刷新图表，
            #   避免等历史期间整张图停更；数据到达后再无缝全量切过去 ✓
            if count == 0 and waiting_this_cycle:
                fallback_cycle = int((wait or {}).get('previous') or 0)
            elif count == 0:
                # 兜底：即使等待标记意外丢失，也尝试用最近一次有效周期刷新图表
                good_cycle = int(info.get('_cycle_good') or 0)
                if good_cycle > 0 and good_cycle != current_cycle:
                    fallback_cycle = good_cycle
            if (count == 0 and fallback_cycle > 0
                    and fallback_cycle != current_cycle):
                try:
                    fallback = timed(
                        'klines_fallback',
                        lambda: feed.klines(
                            cell0_symbol, fallback_cycle, length))
                except Exception:                                # noqa: BLE001
                    fallback = None
                if fallback is not None and len(fallback) > int(length):
                    fallback = fallback.tail(
                        int(length)).reset_index(drop=True)
                f_count, f_first, _ = timed(
                    'kline_sig_fallback',
                    lambda: _kline_signature(fallback))
                if f_count:
                    frame = fallback
                    count, first_time = f_count, f_first
                    using_fallback = True
            # ★ 只有**真正拿到有效 K 线**后才记 feed 版本；占位表 / fallback
            #   不能记，否则新切合约（按合约版本初始为 0）会永远跳过取数 ✗
            if count and frame is not None and feed_version is not None \
                    and not using_fallback:
                info['_kline_feed_ver'] = feed_version
            # ★ 新周期的数据到了 → 结束“等数据”状态（下面会自动全量上图 ✓）
            arriving_new = bool(count and waiting_this_cycle
                                and not using_fallback)
            if count and not using_fallback:
                info['_cycle_good'] = current_cycle
                self._watch_cycle_warmup(symbol, info, 0)
            full_replace = bool(count and (
                arriving_new
                or count != int(info.get('_kline_bars_len') or 0)
                or first_time != int(info.get('_kline_first_time') or 0)))
            bars = timed('bars', lambda: _protocol.bars_from_frame(
                frame, 0 if full_replace else 2))
            if full_replace and len(bars) > length:
                bars = bars[-int(length):]
            # ★ 天勤占位表只有 2 根有效 K 线（其余全 NaN）→ 先别推，
            #   否则正常图会瞬间缩成 2 根（单图 / 多布局切换都会闪）✓
            if (bars and _frame_looks_incomplete(frame, count)
                    and self._frame_incomplete_hold(info, 0, frame)):
                bars = []
            if bars:
                # 正常增量只推「上一根 + 最后一根」；首次 / 新 K 线后第一拍
                # 用 full_replace 把完整历史补上 ✓
                last_time = int(bars[-1].get('time') or 0)
                last_close = float(bars[-1].get('close') or 0.0)
                last_high = float(bars[-1].get('high') or 0.0)
                last_low = float(bars[-1].get('low') or 0.0)
                data_changed = bool(
                    full_replace
                    or last_time != info.get('_kline_time')
                    or last_close != info.get('_kline_close')
                    or last_high != info.get('_kline_high')
                    or last_low != info.get('_kline_low'))
                if data_changed or time.monotonic() - float(
                        info.get('_kline_at') or 0) >= 1.0:
                    prev_time = int(info.get('_kline_time') or 0)
                    if last_time > prev_time > 0:
                        # ★ A8：bar 切换 = 上一根 live bar 已闭合 → 记下供告警门控 ✓
                        info['_last_closed_time'] = prev_time
                        info['_last_bar_change_from'] = prev_time
                        info['_last_closed_at'] = time.time()
                    if full_replace:
                        self._note_kline_state(info, bars, frame_len)
                    else:
                        info['_kline_time'] = last_time
                        info['_kline_close'] = last_close
                        info['_kline_high'] = last_high
                        info['_kline_low'] = last_low
                        info['_kline_at'] = time.monotonic()
                    if count and frame is not None and (
                            data_changed or '_last_frame' not in info):
                        self._cache_kline_frame(
                            info, cell0_symbol,
                            fallback_cycle if using_fallback else current_cycle,
                            frame)
                    payload = _protocol.patch_kline(
                        symbol, bars if full_replace else bars[-2:],
                        replace=full_replace)
                    if cell0_symbol != symbol:
                        # ★ 策略把格 1 换成了别的合约（`DCE.l2701`）：
                        #   这份数据只属于**拥有该布局的页**（规范页）✓
                        payload['cell'] = 0
                        payload['page'] = f'chart:{symbol}'
                    timed('kline_push', lambda: self.push(payload))
                    if arriving_new:
                        # 占位表等待完成 → 通知前端确认新周期（前端不提前改显示）✓
                        self.push({'type': 'cycle', 'symbol': symbol,
                                   'cell': 0,
                                   'cycle': int(info.get('cycle') or 60)})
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
            self._push_watch_payloads(symbol, cell0_symbol, feed, timed)
            frame_cache = {}
            if frame is not None and not using_fallback:
                frame_cache[(id(feed), str(cell0_symbol),
                             int(info.get('cycle') or 60))] = frame
            timed('cell_bars', lambda: self._push_cell_bars_pages(
                symbol, info, frame_cache))
            timed('strategy', lambda: self._update_strategy_pages(
                symbol, info, frame, frame_cache,
                main_symbol=cell0_symbol, defer_push=True))
            timed('overlays', lambda: self._update_realtime_overlays(
                symbol, info, frame, main_symbol=cell0_symbol))
            ind_cycle = (fallback_cycle if using_fallback
                         else current_cycle)
            info['_ind_defer_hold'] = False
            timed('indicator', lambda: self._refresh_indicators(
                symbol, info, bars, frame, frame_cycle=ind_cycle))
            if cheap_state is not None:
                info['_kline_cheap_state'] = cheap_state
        refresh_total = time.perf_counter() - refresh_started
        if timings and (profile or refresh_total >= 0.4):
            detail = ' '.join(f'{name}={value:.3f}s'
                              for name, value in sorted(
                                  timings.items(),
                                  key=lambda item: item[1], reverse=True))
            self.push_log(
                f'[性能] 看盘 tab 明细（共 {refresh_total:.2f}s）：{detail}',
                'info')
        try:
            self._flush_deferred_indicator_pushes()
        except Exception:                                        # noqa: BLE001
            ...

    def _refresh_page_cell0(self, tab: str, page_info: dict, page: str,
                            frame_cache: dict | None = None,
                            changed_out: list | None = None) -> None:
        """第 63 轮：非规范页（`chart:X~2`）第 1 格（cell0）的页级刷新 ✓

        以前 `_refresh_tabs` 只刷新规范页 `tabs[X]` 的 cell0；第 2 页单格
        （`layout.symbols` 只有 1 个）在 `_push_cell_bars_pages` 里被直接
        `continue` 跳过 → 第 2 页 K 线 / 指标停在打开时快照，换周期 / 新
        行情都不会动。这里用页级 `_kline_*` / `_ind_cache` 状态逐页刷新
        cell0：全量/增量判断、补丁带 `page`、指标也只推本页 ✓
        """
        if page_info.get('_load_cancelled') or page_info.get(
                '_market_disconnected'):
            return
        layout = page_info.get('layout') or {}
        cells = layout.get('cells') if isinstance(layout, dict) else None
        symbols = layout.get('symbols') if isinstance(layout, dict) else None
        cell0_symbol = ''
        if isinstance(cells, list) and cells and isinstance(cells[0], dict):
            cell0_symbol = str(cells[0].get('symbol') or '')
        if not cell0_symbol and isinstance(symbols, list) and symbols:
            cell0_symbol = str(symbols[0] or '')
        if not cell0_symbol:
            cell0_symbol = str(tab or '')
        feed = (pick_feed(self.feeds, cell0_symbol)
                or page_info.get('feed') or self.current_feed())
        if feed is None:
            return
        cycle = int(page_info.get('cycle') or 60)
        length = self.tab_length(page_info)
        version_getter = getattr(feed, 'symbol_version', None)
        feed_version = (version_getter(cell0_symbol)
                        if callable(version_getter)
                        else getattr(feed, 'update_version', None))
        prev_bars = int(page_info.get('_kline_bars_len') or 0)
        now_mono = time.monotonic()
        checked_at = float(page_info.get('_kline_checked_at') or 0.0)
        if (feed_version is not None
                and page_info.get('_kline_feed_ver') == feed_version
                and prev_bars > 0
                and not page_info.get('_cycle_wait')
                and now_mono - checked_at < 2.0):
            return
        page_info['_kline_checked_at'] = now_mono
        cache_key = (id(feed), str(cell0_symbol), int(cycle))
        frame = None
        if isinstance(frame_cache, dict):
            frame = frame_cache.get(cache_key)
        if frame is None:
            try:
                frame = self._window_klines(
                    feed, cell0_symbol, cycle, length,
                    owner=f'{page}#0', window='latest',
                    ttl=(0 if (page_info.get('_cycle_wait')
                               or feed_version != page_info.get(
                                   '_kline_feed_ver')) else None))
            except Exception:                                    # noqa: BLE001
                frame = None
            if frame is not None and isinstance(frame_cache, dict):
                frame_cache[cache_key] = frame
        if frame is not None and len(frame) > int(length):
            frame = frame.tail(int(length)).reset_index(drop=True)
        count, first_time, _last = _kline_signature(frame)
        page_info['_kline_feed_ver'] = feed_version
        if not count:
            return
        if (_frame_looks_incomplete(frame, count)
                and self._frame_incomplete_hold(page_info, 0, frame)):
            return
        wait = page_info.get('_cycle_wait')
        if isinstance(wait, dict) and int(wait.get('cell') or 0) == 0:
            self._watch_cycle_warmup(tab, page_info, 0, page=page)
        before_len = int(page_info.get('_kline_bars_len') or 0)
        before_first = int(page_info.get('_kline_first_time') or 0)
        full = bool(before_len == 0 or count != before_len
                    or int(first_time) != before_first)
        bars = _protocol.bars_from_frame(frame, 0 if full else 2)
        if full and len(bars) > int(length):
            bars = bars[-int(length):]
        if not bars:
            return
        last_bar = bars[-1] or {}
        last_time = int(last_bar.get('time') or 0)
        try:
            last_close = float(last_bar.get('close') or 0.0)
            last_high = float(last_bar.get('high') or 0.0)
            last_low = float(last_bar.get('low') or 0.0)
        except (TypeError, ValueError):
            last_close = last_high = last_low = 0.0
        changed = bool(
            full
            or last_time != page_info.get('_kline_time')
            or last_close != page_info.get('_kline_close')
            or last_high != page_info.get('_kline_high')
            or last_low != page_info.get('_kline_low')
            or time.monotonic() - float(page_info.get('_kline_at') or 0) >= 1.0
        )
        if not changed:
            return
        prev_time = int(page_info.get('_kline_time') or 0)
        if last_time > prev_time > 0:
            # ★ 第 65 轮：页级收盘标记（供告警门控 / 收盘事件使用）✓
            page_info['_last_closed_time'] = prev_time
            page_info['_last_bar_change_from'] = prev_time
            page_info['_last_closed_at'] = time.time()
        if full:
            self._note_kline_state(page_info, bars, len(frame))
            self._cache_kline_frame(page_info, cell0_symbol, cycle, frame)
        else:
            page_info['_kline_time'] = last_time
            page_info['_kline_close'] = last_close
            page_info['_kline_high'] = last_high
            page_info['_kline_low'] = last_low
            page_info['_kline_at'] = time.monotonic()
        payload = _protocol.patch_kline(
            tab, bars if full else bars[-2:], replace=full)
        payload['cell'] = 0
        payload['page'] = page
        payload['cycle'] = int(cycle)
        self.push(payload)
        if isinstance(changed_out, list):
            # ★ 第 65 轮：早停分支（规范页版本 / 廉价指纹未变）也要给本页补跑
            #   策略 + 只读叠加 → 带出上下文，由调用方只刷新这一页 ✓
            changed_out.append({
                'page': page, 'info': page_info, 'frame': frame,
                'bars': bars, 'cycle': int(cycle),
                'symbol': cell0_symbol, 'tab': tab,
                'full': bool(full),
            })
        if page_info.get('indicators') and changed_out is None:
            # 早停分支（changed_out 非 None）交给 sidecar：先跑策略 defer，
            # 再刷新指标合并成一条补丁（第 66 轮）✓
            try:
                self._refresh_indicators(
                    tab, page_info, bars, frame, _page=page,
                    frame_cycle=cycle)
            except Exception as error:                           # noqa: BLE001
                self.push_log(
                    f'多页 {page} 第 1 格指标刷新失败：{error!r}', 'warning')

    def _hold_pending_strategy_pages(self, symbol: str, info: dict) -> None:
        """第 74 轮：早停拍里把非规范页的暂存策略补丁一并 hold ✓

        规范页在 `_refresh_tabs` 早停分支已直接置 `_ind_defer_hold`；同合约
        追加页（`chart:X~2`）的异步策略结果下一拍落入 `_pending_strategy_payload`
        后，若本拍没有触发该页 sidecar，`_flush_deferred_indicator_pushes`
        会立刻单独推一条策略补丁，下一次指标刷新又推一条 → 稳态交替两条 ✗。
        这里只给「有指标且有 pending」的非规范页置 hold，等本页 sidecar 的
        `_refresh_indicators` 合并。
        """
        canonical = f'chart:{symbol}'
        try:
            pages = self._pages_of(symbol)
        except Exception:                                    # noqa: BLE001
            pages = []
        for page in pages or []:
            if page == canonical:
                continue
            try:
                page_info = self._page_info(page, symbol)
            except Exception:                                # noqa: BLE001
                continue
            if (isinstance(page_info, dict)
                    and isinstance(page_info.get('_pending_strategy_payload'),
                                   dict)
                    and page_info.get('indicators')):
                page_info['_ind_defer_hold'] = True

    def _refresh_page_cell0_sidecars(self, symbol: str, contexts: list) -> None:
        """第 65 轮：早停分支里只给发生变化的非规范页补跑策略 / 只读叠加 ✓

        `_refresh_tabs()` 在规范页行情版本未变或廉价指纹未变时会直接
        `continue`，常规路径里的 `_update_strategy_pages()` /
        `_update_realtime_overlays()` 都不会执行。若第 2 页 cell0 是独立
        合约 / 周期，它的 K 线 / 指标由 `_refresh_page_cell0()` 刷新了，但
        策略线、只读叠加仍会停在旧快照。这里只处理本页，不碰规范页 ✓
        """
        for ctx in contexts or []:
            if not isinstance(ctx, dict):
                continue
            page = str(ctx.get('page') or '')
            page_info = ctx.get('info')
            frame = ctx.get('frame')
            if (not page or not isinstance(page_info, dict)
                    or frame is None or len(frame) == 0):
                continue
            page_main = str(ctx.get('symbol') or symbol or '')
            cycle = int(ctx.get('cycle') or page_info.get('cycle') or 60)
            if page_info.get('strategy_runner') is not None:
                try:
                    # ★ 第 66 轮：先策略 defer，再刷新指标 → `_refresh_indicators`
                    #   能看到 `_pending_strategy_payload`，与指标尾部增量合并，
                    #   避免早停分支多出一条独立策略补丁 ✓
                    self._update_strategy_items(
                        symbol, page_info, frame, main_symbol=page_main,
                        defer_push=True, page=page)
                except Exception as error:                        # noqa: BLE001
                    try:
                        self.push_log(
                            f'多页 {page} 第 1 格策略刷新失败：{error!r}',
                            'warning')
                    except Exception:                             # noqa: BLE001
                        ...
            try:
                self._update_realtime_overlays(
                    symbol, page_info, frame, main_symbol=page_main,
                    only_page=page)
            except Exception as error:                            # noqa: BLE001
                try:
                    self.push_log(
                        f'多页 {page} 第 1 格只读叠加刷新失败：{error!r}',
                        'warning')
                except Exception:                                 # noqa: BLE001
                    ...
            if page_info.get('indicators'):
                # ★ 第 74 轮：本页 sidecar 进入指标刷新前先解除 hold；若本拍
                #   因同根同价 / 节流没合并掉暂存策略，再重新 hold，避免在
                #   `_flush_deferred_indicator_pushes` 单独推策略补丁 ✓
                page_info['_ind_defer_hold'] = False
                try:
                    bars = ctx.get('bars') or []
                    self._refresh_indicators(
                        symbol, page_info, bars, frame, _page=page,
                        frame_cycle=cycle)
                except Exception as error:                        # noqa: BLE001
                    try:
                        self.push_log(
                            f'多页 {page} 第 1 格指标刷新失败：{error!r}',
                            'warning')
                    except Exception:                             # noqa: BLE001
                        ...
                finally:
                    if isinstance(page_info.get('_pending_strategy_payload'),
                                  dict) and page_info.get('indicators'):
                        page_info['_ind_defer_hold'] = True

    def _push_cell_bars_pages(self, symbol: str, info: dict,
                              frame_cache: dict | None = None,
                              changed_out: list | None = None) -> None:
        """第 55 轮：同合约多页的多格 K 线 / 指标按页刷新 ✓

        以前 `_refresh_tabs` 只对规范页 `info` 调 `_push_cell_bars`，第 2 页
        （`chart:X~2`）的多格布局（cell 1..N）在后台永远收不到 K 线 / 指标
        补丁，只有切页/重放时的整份快照。这里按 `_pages_of(symbol)` 逐页扇出，
        每页用各自页级 `_cell_*` 缓存与 `page` 标签，互不污染 ✓
        """
        pages = self._pages_of(symbol) or [f'chart:{symbol}']
        canonical = f'chart:{symbol}'
        for page in pages:
            page_info = (info if page == canonical
                         else self._page_info(page, symbol))
            if not isinstance(page_info, dict):
                continue
            if page != canonical:
                # 第 56 轮：非规范页也有自己的 `_cycle_wait`（切格周期时写入）；
                # 这里每拍跑一次超时看门狗 → 超时退回并只通知本页 ✓
                self._watch_cycle_warmup(symbol, page_info, None, page=page)
                # ★ 第 63 轮：第 2 页第 1 格（cell0）也要页级刷新（含单格页）；
                #   以前单格页直接 continue → 第 2 页 K 线 / 指标永远停在快照 ✗
                try:
                    self._refresh_page_cell0(
                        symbol, page_info, page, frame_cache, changed_out)
                except Exception as error:                    # noqa: BLE001
                    try:
                        self.push_log(
                            f'多页 {page} 第 1 格刷新失败：{error!r}',
                            'warning')
                    except Exception:                         # noqa: BLE001
                        ...
                layout = page_info.get('layout') or {}
                symbols = layout.get('symbols') if isinstance(
                    layout, dict) else None
                if not isinstance(symbols, list) or len(symbols) <= 1:
                    continue
            try:
                self._push_cell_bars(symbol, page_info, frame_cache,
                                     page=page)
            except Exception as error:                        # noqa: BLE001
                try:
                    self.push_log(
                        f'多格页 {page} 刷新失败：{error!r}', 'warning')
                except Exception:                             # noqa: BLE001
                    ...


    def _update_strategy_pages(self, symbol: str, info: dict, frame,
                               frame_cache=None, main_symbol: str = '',
                               defer_push: bool = True) -> None:
        """第 53 轮：同合约多页（`chart:X` / `chart:X~2`）逐页推进策略 ✓

        以前 `_refresh_tabs` 只对规范页 `tabs[symbol]` 调一次
        `_update_strategy_items`，第二页的 strategy_runner 永远不 advance →
        策略线停在打开时的静态缓存。这里按 `_pages_of(symbol)` 每页各推一次，
        `defer_push=True` 时每页只暂存一条策略补丁，由随后的
        `_refresh_indicators` 按页合并，保证每页每拍 ≤1 条主补丁 ✓
        """
        pages = self._pages_of(symbol) or [f'chart:{symbol}']
        for page in pages:
            page_info = (info if page == f'chart:{symbol}'
                         else self._page_info(page, symbol))
            if (not isinstance(page_info, dict)
                    or page_info.get('strategy_runner') is None):
                continue
            page_main = str(main_symbol or symbol)
            page_frame = frame
            layout = page_info.get('layout') or {}
            cells = layout.get('cells') if isinstance(layout, dict) else None
            if isinstance(cells, list) and cells and isinstance(cells[0], dict):
                cell0 = str(cells[0].get('symbol') or '')
                if cell0 and cell0 != page_main:
                    page_main = cell0
                    page_frame = self._strategy_page_frame(
                        page_info, cell0, symbol, frame, frame_cache)
            try:
                self._update_strategy_items(
                    symbol, page_info, page_frame,
                    main_symbol=page_main, defer_push=defer_push, page=page)
            except Exception as error:                        # noqa: BLE001
                try:
                    self.push_log(
                        f'策略页 {page} 刷新失败：{error!r}', 'warning')
                except Exception:                             # noqa: BLE001
                    ...

    def _strategy_page_frame(self, page_info: dict, cell0: str,
                             symbol: str, fallback_frame, frame_cache=None):
        """非规范页第 1 格是别的合约时，取该合约 K 线（失败回退主 frame）✓"""
        if cell0 == symbol:
            return fallback_frame
        try:
            feed = pick_feed(self.feeds, cell0) or page_info.get('feed')
        except Exception:                                     # noqa: BLE001
            feed = None
        if feed is None or getattr(self, 'offline', False):
            return fallback_frame
        cycle = int(page_info.get('cycle') or 60)
        key = (id(feed), str(cell0), cycle)
        cached = frame_cache.get(key) if isinstance(frame_cache, dict) else None
        if cached is not None:
            return cached
        try:
            frame = self._window_klines(
                feed, cell0, cycle, self.tab_length(page_info),
                owner=f'strategy:{cell0}', window='latest')
            if isinstance(frame_cache, dict) and frame is not None:
                frame_cache[key] = frame
            return frame
        except Exception:                                     # noqa: BLE001
            return fallback_frame

    def _push_watch_payloads(self, symbol: str, cell0_symbol: str, feed,
                             timed=None, skip_market: bool = False) -> None:
        """推第 1 格的二级报价 / 持仓 / 挂单（K 线跳过时也要继续刷新）✓

        ``skip_market=True``：行情源版本未变（安静时段）→ 连盘口 payload
        都不构建（定位到去重之前）；持仓 / 挂单仍按交易状态刷新 ✓
        """
        def run(name, fn):
            return timed(name, fn) if timed is not None else fn()

        page_id = f'chart:{symbol}'
        if not skip_market:
            # ★ 二级报价推送**焦点合约**（鼠标最后点的那一格），不是格 1 ✗
            focus_symbol = self._book_focus.get(page_id) or cell0_symbol
            focus_feed = (pick_feed(self.feeds, focus_symbol) or feed)
            # ★ 分笔 `get_tick_serial` 是同步阻塞调用：只有打开买卖盘 👁
            #   且焦点格命中时才带分笔；否则只推五档 / 买一卖一 ✓
            watched = (getattr(self, '_book_watch', None) or {}).get(
                page_id) or {}
            panel_on = page_id in (
                getattr(self, '_book_panel_visible', None) or set())
            want_ticks = bool(panel_on or (focus_symbol and any(
                str(value) == str(focus_symbol)
                for value in watched.values())))
            def build_book():
                try:
                    return self.book_payload(
                        focus_symbol, focus_feed, ticks=want_ticks)
                except TypeError:
                    return self.book_payload(focus_symbol, focus_feed)

            book = run('book', build_book)
            book['symbol'] = focus_symbol
            book['page'] = page_id
            run('book_push', lambda: self.push(book))
        position = run('position', lambda: self._cached_position_for_push(
            cell0_symbol, feed))
        position['cell'] = 0           # 多布局：第 1 格 ✓
        if cell0_symbol != symbol:
            position['page'] = f'chart:{symbol}'   # 只给拥有布局的页 ✓
        run('position_push', lambda: self.push(position))
        if symbol not in self.replay_symbols:
            def push_cell0_orders() -> None:
                """第 1 格的挂单线（`symbol` 用主 tab 找 page，
                数据按 `cell0_symbol` 筛 ✓）"""
                payload = self.orders_payload(cell0_symbol)
                payload['symbol'] = symbol
                payload['cell_symbol'] = cell0_symbol
                payload['cell'] = 0
                if cell0_symbol != symbol:
                    payload['page'] = f'chart:{symbol}'
                self.push(payload)

            run('orders', push_cell0_orders)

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
        # ★ A8：重拉整帧 / 恢复行情 → 告警先只建基线 ✓
        info['_alert_recovery_until'] = time.time() + 2.0
        if bars:
            self._note_kline_state(
                info, bars, len(frame) if frame is not None else 0)
            if frame is not None:
                self._cache_kline_frame(info, symbol, cycle, frame)
            self.push(_protocol.patch_kline(symbol, bars, True))
        # 格子（多布局）也要重拉，否则第 2..N 格还停在旧价格 ✓
        for key in ('_cell_state', '_cell_feed_ver', '_cell_cheap_state',
                    '_cell_full_items', '_cell_ind_key'):
            state = info.get(key)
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
            # ★ 复权 / 重启后缓存帧作废（回放也按新复权取历史）✓
            info.pop('_last_frame', None)
            info.pop('_cell_frames', None)
            # ★ 实际对数切换 / 恢复默认 → 派生缓存全部作废，避免旧价格锚点
            #   继续被用来增量合并或后台线程回推（旧信号残留把新图压扁 ✗）
            for key in ('_ind_cache', '_ind_bar', '_ind_at',
                        '_strat_bar', '_strat_at', '_cell_state',
                        '_cell_feed_ver', '_cell_cheap_state',
                        '_cell_items', '_cell_pending', '_cell_ind_at',
                        '_cell_full_items', '_cell_ind_key'):
                info.pop(key, None)
            bars = _protocol.bars_from_frame(frame)
            self._note_kline_state(
                info, bars, len(frame) if frame is not None else 0)
            if bars:
                if frame is not None:
                    self._cache_kline_frame(
                        info, symbol, int(info.get('cycle') or 60), frame)
                self.push(dict(_protocol.patch_kline(symbol, bars, True),
                               length=length,
                               data_length=self.chart_lengths()[1]))
                # ★ 立刻按新 frame 重推指标（不等下一拍节拍器；否则图例已变
                #   但旧叠加线 / 旧交易信号还在，主图价格轴会被拉回旧尺度 ✗）
                if info.get('indicators'):
                    try:
                        self._refresh_indicators(symbol, info, bars, frame)
                    except Exception:                            # noqa: BLE001
                        ...
        # 说明：恢复默认 / 改数据长度会各触发一次刷新，原日志会重复刷屏；
        #       只在需要排查时打开（用户要求默认静默 ✓）。
        # self.push_log(f'图表数据长度 → {self.candles_length()} 根', 'info')


    #: 打开 / 切换后还没有有效 K 线（占位表）的宽限秒数（TqSdk 首载历史）✓
    KLINE_EMPTY_GRACE = 15.0
    #: 行情源已 live（例如刚重连 / 刚切账户）时历史占位表的更宽松宽限 ✓
    KLINE_EMPTY_GRACE_LIVE = 45.0
    #: 页面被标记「行情断开」后，行情源 live 时每隔多少秒自动重试一次 ✓
    MARKET_DISCONNECT_RETRY_GAP = 25.0

    def _maybe_auto_retry_market_disconnected(self, info: dict,
                                              feed=None) -> bool:
        """断线暂停中的页面是否继续等待；需要自动重试时清标记并返回 False ✓"""
        if not isinstance(info, dict) or not info.get('_market_disconnected'):
            return False
        if info.get('_load_cancelled'):
            return True
        feed_ok = bool(feed is not None
                       and not getattr(self, 'offline', False)
                       and not getattr(self, '_login_busy', False))
        if feed_ok:
            try:
                feed_ok = bool(feed.available())
            except Exception:                                    # noqa: BLE001
                feed_ok = False
        age = time.time() - float(info.get('_market_disconnected_at') or 0.0)
        if not (feed_ok and age >= float(
                self.MARKET_DISCONNECT_RETRY_GAP)):
            return True
        try:
            self._reset_kline_state(info)
        except Exception:                                        # noqa: BLE001
            ...
        self._reset_disconnected_info(info)
        info['_market_retry_pending'] = True
        info['_kline_checked_at'] = 0.0
        return False

    def _mark_market_disconnected(self, symbol: str, info: dict,
                                  feed=None, reason: str = '行情连接已断开',
                                  *, note_feed: bool = True) -> None:
        """行情断开 → 停止这一页自动刷新 / 自动重连，等用户点「重连」✓

        对齐 TalyxTerminal：网络断了不要把主线程每拍拖进重试；在图表左上角
        指标标签里显示「行情断开 + 重连」，点重连才重新尝试 ✓
        """
        if not isinstance(info, dict):
            return
        if info.get('_market_disconnected'):
            return
        text = str(reason or '行情连接已断开')
        info['_market_disconnected'] = True
        info['_market_disconnected_reason'] = text
        info['_market_disconnected_at'] = time.time()
        info.pop('_market_retry_pending', None)
        info.pop('_cycle_wait', None)
        info.pop('_kline_empty_since', None)
        info.pop('_kline_error_since', None)
        if feed is None:
            try:
                feed = info.get('feed') or pick_feed(
                    getattr(self, 'feeds', None) or [], symbol)
            except Exception:                                    # noqa: BLE001
                feed = None
        if feed is not None and note_feed:
            try:
                self._note_feed_health(
                    feed, 'failed', reason=text,
                    remedy='点击图表左上角「重连」重新连接',
                    retry_at=None, scope='network', auto_retry=False)
            except Exception:                                    # noqa: BLE001
                ...
        try:
            self.push_log(
                f'{symbol} {text}（已停止自动刷新，点击图表左上角「重连」重新连接）',
                'warning')
        except Exception:                                        # noqa: BLE001
            ...
        try:
            self._maybe_push_market_status(symbol, info, feed)
        except Exception:                                        # noqa: BLE001
            ...

    @staticmethod
    def _reset_disconnected_info(info: dict) -> None:
        if not isinstance(info, dict):
            return
        for key in ('_market_disconnected', '_market_disconnected_reason',
                    '_market_disconnected_at', '_market_retry_pending',
                    '_kline_empty_since',
                    '_kline_error_since', '_load_cancelled',
                    '_load_cancelled_at'):
            info.pop(key, None)

    def _clear_market_disconnected_tabs(self, kind: str = '') -> int:
        """手动「重连」/ 登录成功 → 清掉断线暂停标记，允许下一拍重新取数 ✓"""
        target = str(kind or '').strip().lower()
        stores: list[dict] = []
        tabs = getattr(self, 'tabs', None)
        if isinstance(tabs, dict):
            stores.extend(info for info in tabs.values()
                          if isinstance(info, dict))
        pages = getattr(self, '_page_infos', None)
        if isinstance(pages, dict):
            stores.extend(info for info in pages.values()
                          if isinstance(info, dict))
        cleared = 0
        for info in stores:
            if not isinstance(info, dict):
                continue
            feed = info.get('feed')
            fk = str(getattr(feed, 'kind', '') or '').lower() if feed else ''
            if target not in ('', 'all', 'reset') and fk and fk != target:
                continue
            if not (info.get('_market_disconnected')
                    or info.get('_load_cancelled')):
                continue
            self._reset_disconnected_info(info)
            try:
                self._reset_kline_state(info)
            except Exception:                                    # noqa: BLE001
                ...
            cleared += 1
        return cleared

    def market_status_for(self, symbol: str, info: dict | None = None,
                          feed=None) -> dict[str, Any]:
        """当前行情状态 → 前端内联状态条（A8 前半：展示 / 原因 / 重试）✓

        状态：``connecting / live / delayed / history / closed /
        recovering / failed``（对齐 Talyx 的状态机词汇，先做展示层）✓
        """
        symbol = str(symbol or '')
        info = info or {}
        feeds = getattr(self, 'feeds', None) or []
        if feed is None:
            feed = pick_feed(feeds, symbol)
        if isinstance(info, dict) and info.get('_market_disconnected'):
            reason_text = str(info.get('_market_disconnected_reason')
                              or '行情连接已断开')
            payload = {
                'type': 'market_status', 'symbol': symbol,
                'status': 'failed', 'reason': reason_text,
                'remedy': '点击图表左上角「重连」重新连接',
                'retry': True, 'cycle': int(info.get('cycle') or 0),
                'local': False, 'at': time.time(),
                'disconnected': True, 'manual_reconnect': True,
                'scope': 'network', 'scope_label': '行情断开',
            }
            try:
                source_kind = str(getattr(feed, 'kind', '') or '') if feed else ''
                if source_kind:
                    payload['source'] = source_kind
                payload['auto_retry_paused'] = bool(
                    self._feed_auto_retry_paused())
                sources = self._feed_health_snapshot()
                if sources:
                    payload['sources'] = sources
            except Exception:                                    # noqa: BLE001
                ...
            return payload
        status = 'live'
        reason = ''
        remedy = ''
        retry = False
        scope = 'symbol'
        scope_label = ''
        source_kind = str(getattr(feed, 'kind', '') or '')
        retry_at = None
        health = {}
        try:
            health = (self._feed_health_of(feed)
                      if feed is not None else {})
        except Exception:                                    # noqa: BLE001
            health = {}
        hstate = str(health.get('state') or '')
        if not symbol:
            status, reason, remedy = 'failed', '未选择合约', '请输入或搜索合约后重试'
            retry = False
        elif feed is None:
            status, reason = 'failed', '未连接行情源'
            remedy = '请先登录 / 连接对应数据源，再点重试'
            retry = True
            scope, scope_label = 'source', '行情源未连接'
        elif not getattr(feed, 'available', lambda: False)():
            status = 'failed'
            reason = str(health.get('reason') or '未连接行情源')
            remedy = str(health.get('remedy')
                         or '请先登录 / 连接对应数据源，再点重试')
            retry = True
            scope = str(health.get('scope') or 'source')
            scope_label = '行情源断开'
            retry_at = health.get('retry_at')
        elif hstate in ('failed', 'recovering', 'connecting', 'degraded'):
            status = {'failed': 'failed', 'recovering': 'recovering',
                      'connecting': 'connecting',
                      'degraded': 'delayed'}.get(hstate, 'failed')
            reason = str(health.get('reason') or {
                'failed': '行情源异常', 'recovering': '行情恢复中…',
                'connecting': '正在连接行情…', 'degraded': '行情延迟',
            }.get(hstate, '行情状态异常'))
            remedy = str(health.get('remedy') or '')
            retry = True
            scope = str(health.get('scope') or 'source')
            scope_label = ('行情源恢复中' if status == 'recovering'
                           else ('正在连接行情' if status == 'connecting'
                                 else ('行情延迟' if status == 'delayed'
                                       else '行情源异常')))
            retry_at = health.get('retry_at')
        else:
            stale = bool(info.get('_market_stale'))
            cycle_wait = info.get('_cycle_wait')
            if stale:
                idle = max(0.0, float(info.get('_market_stale_idle') or 0.0))
                if not idle:
                    idle = max(0.0, time.monotonic() - float(
                        info.get('_market_stale_at') or time.monotonic()))
                last = float(info.get('_kline_at') or 0.0)
                if last:
                    idle = max(idle, time.monotonic() - last)
                session = (_market_sessions.session_state(symbol)
                           if symbol else {})
                try:
                    in_session = bool(self._looks_like_session(symbol=symbol))
                except Exception:                                # noqa: BLE001
                    in_session = True
                if in_session:
                    status = 'delayed'
                    scope = 'network'
                    scope_label = '网络 / 行情延迟'
                    if session.get('known') and session.get('open') is True:
                        reason = (f'行情已 {int(idle)} 秒无更新'
                                  '（交易时段内，可能是数据源延迟 / 断线）')
                    else:
                        reason = (f'行情已 {int(idle)} 秒无更新'
                                  '（未识别交易时段，可能是休市或数据延迟）')
                    remedy = '行情恢复后会自动补齐，也可点重试'
                    retry = True
                else:
                    status = 'closed'
                    reason = '非交易时段 / 休市，暂无新行情'
                    remedy = ''
                    retry = False
                    scope = 'market'
                    scope_label = '休市 / 非交易时段'
                    if session.get('known') and session.get('open') is False:
                        reason = _market_sessions.closed_reason(session)
            elif isinstance(cycle_wait, dict):
                status = 'connecting'
                reason = '正在切换周期，等待历史数据…'
                remedy = ''
                retry = True
                scope = 'symbol'
                scope_label = '正在加载历史'
        payload = {
            'type': 'market_status',
            'symbol': symbol,
            'status': status,
            'reason': reason,
            'remedy': remedy,
            'retry': bool(retry),
            'cycle': int(info.get('cycle') or 0),
            'local': False,
            'at': time.time(),
        }
        if source_kind:
            payload['source'] = source_kind
        if scope:
            payload['scope'] = scope
        if scope_label:
            payload['scope_label'] = scope_label
        # ★ Talyx 式区分：单个源失败 vs 多个源同时不可用（整体网络）
        if scope == 'network' and feed is not None:
            try:
                out_scope, out_label = self._feed_outage_scope(feed, health)
                if out_scope:
                    scope = out_scope
                if out_label:
                    scope_label = out_label
            except Exception:                                # noqa: BLE001
                ...
        if scope and scope != 'symbol':
            payload['scope'] = scope
        elif 'scope' in payload:
            payload['scope'] = payload['scope']
        if scope_label:
            payload['scope_label'] = scope_label
        if retry_at:
            try:
                payload['retry_at'] = float(retry_at)
            except (TypeError, ValueError):
                pass
        try:
            payload['auto_retry_paused'] = bool(
                self._feed_auto_retry_paused())
            sources = self._feed_health_snapshot()
            if sources:
                payload['sources'] = sources
        except Exception:                                    # noqa: BLE001
            ...
        # ★ 收盘提示「同一品种 + 同一收盘时段」只提示一次：前端按 notice_key 去重 ✓
        if status == 'closed' and symbol:
            session = _market_sessions.session_state(symbol)
            if session.get('known') and session.get('open') is False:
                notice_key = str(session.get('notice_key') or '')
                if notice_key:
                    payload['notice_key'] = notice_key
                payload['market'] = str(session.get('market') or '')
                if session.get('session_end') is not None:
                    payload['session_end'] = float(session['session_end'])
                if session.get('next_open') is not None:
                    payload['next_open'] = float(session['next_open'])
        elif status in ('delayed', 'closed') and symbol:
            session = _market_sessions.session_state(symbol)
            market = str(session.get('market') or '')
            if market:
                payload['market'] = market
            if session.get('known') is False:
                payload['session_unknown'] = True
        # ★ 数据质量 / 来源：状态条 / 水印徽标 / 右侧面板统一消费 ✓
        try:
            frame = None
            cached = info.get('_last_frame')
            if isinstance(cached, (tuple, list)) and len(cached) >= 3:
                frame = cached[2]
            dq_info = dict(info)
            if status not in ('delayed', 'failed', 'recovering'):
                # ★ 恢复 live / 休市后清掉旧的延迟标记 → 数据质量提示同步恢复 ✓
                dq_info['_market_stale'] = False
                dq_info['delayed'] = False
            payload['data_quality'] = _data_quality.quality_for(
                symbol, info=dq_info, frame=frame, feed=feed,
                local=False,
                delayed=(status in ('delayed', 'failed', 'recovering')),
                stale=False if status == 'closed' else None)
        except Exception:                                    # noqa: BLE001
            ...
        return payload

    def _maybe_push_market_status(self, symbol: str, info: dict,
                                  feed=None) -> dict[str, Any]:
        """状态变化时才推 `market_status` 补丁（同一秒不重复）✓"""
        payload = self.market_status_for(symbol, info, feed=feed)
        notice_key = str(payload.get('notice_key') or '')
        dq = payload.get('data_quality') or {}
        sig = (payload.get('status'), payload.get('reason'),
               payload.get('retry'), notice_key,
               bool(payload.get('disconnected')),
               dq.get('kind'), dq.get('gap_count'), dq.get('complete'),
               dq.get('synthetic'))
        if info.get('_market_status_sig') == sig:
            return payload
        info['_market_status_sig'] = sig
        # ★ 同一收盘时段（同 notice_key）同一进程全局只推一次：
        #   多个页面 / 同品种重开也不会再次弹出 ✓
        if payload.get('status') == 'closed' and notice_key:
            seen = getattr(self, '_market_notice_seen', None)
            if not isinstance(seen, set):
                seen = self._market_notice_seen = set()
            if notice_key in seen:
                return payload
            seen.add(notice_key)
            if len(seen) > 200:
                for old_key in list(seen)[:50]:
                    seen.discard(old_key)
        self.push(payload)
        return payload

    def _watch_market_resume(self, symbol: str, info: dict) -> None:
        """行情**停更 / 恢复**监控（用户实测 2026-11-03 ✗）

        午休（11:30–13:30，商品期货）后，天勤的 K 线 / 报价会恢复推送；但 desk 只按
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
                info['_market_stale_idle'] = float(idle)
                if self._looks_like_session(symbol=symbol):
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
        # ★ A8：恢复期只建基线，不拿恢复瞬间的价格误触发告警 ✓
        info['_alert_recovery_until'] = time.time() + 2.0
        info.pop('_last_closed_time', None)
        info.pop('_last_bar_change_from', None)
        paused = time.monotonic() - float(info.get('_market_stale_at') or 0.0)
        if paused < 1.0:
            return
        self.push_log(f'{symbol} 行情已恢复（停更 {int(paused)} 秒），重新拉取数据',
                      'success')
        self.push(_protocol.patch_toast(
            f'{symbol} 行情已恢复，正在补齐数据…', 'info'))
        self._reload_tab_klines(symbol, info)


    @staticmethod
    def _looks_like_session(now: float | None = None,
                            symbol: str = '') -> bool:
        """按交易时段表判断是否处于交易时段（国内精确，国外按交易所时区）✓

        未知市场 / 外盘期货没有日历 → 返回 True（保守：按「数据延迟」处理，
        不武断报「休市」）。只用于提示 / 自愈，不参与交易逻辑 ✓
        """
        try:
            state = _market_sessions.session_state(
                str(symbol or 'SHFE.au'), now=now)
            if state.get('open') is None:
                return True
            return bool(state.get('open'))
        except Exception:                                    # noqa: BLE001
            return True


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
        # ★ 股票 / 加密的行情源没连时**不要建页**：
        #   否则 `_refresh_tabs` 拿不到 feed，页面会一直空白 / 卡在加载态 ✗
        #   （启动恢复已在 `flush()` 里过滤；这里兜住搜索 / 首页直接打开）
        reason = self._session_tab_reason(symbol)
        if reason and _symbols.owner_of(symbol) in ('stocks', 'crypto'):
            self.push_log(f'打开图表失败：{reason}', 'warning')
            self.push(_protocol.patch_toast(
                t('打开图表失败：{reason}', reason=str(reason)),
                'warning', detail=symbol))
            self.push({'type': 'market_status', 'symbol': symbol,
                       'status': 'failed', 'reason': str(reason),
                       'remedy': '连接对应行情源后点重试', 'retry': True,
                       'local': False})
            if tab_id:
                self.push(_protocol.patch_close_tab(symbol, tab_id))
            return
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
                self.push({'type': 'market_status', 'symbol': symbol,
                           'status': 'failed', 'reason': reason,
                           'remedy': '行情不可用时稍后点重试', 'retry': True,
                           'local': False})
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
            self.push({'type': 'market_status', 'symbol': symbol,
                       'status': 'failed', 'reason': issue,
                       'remedy': '检查合约代码 / 行情权限后重试',
                       'retry': True, 'local': False})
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
        self._reset_disconnected_info(base)
        base.update({'feed': feed, 'cycle': cycle, 'name': tab_name})
        info = (self._page_info(tab_id, symbol) if tab_id else base)
        try:
            self._reset_disconnected_info(info)
        except Exception:                                    # noqa: BLE001
            ...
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
        frame = (self._window_klines(
            feed, symbol, cycle, data_length, owner=f'{page_key}#0',
            window='latest') if feed else None)
        if frame is not None and len(frame) > int(data_length):
            frame = frame.tail(int(data_length)).reset_index(drop=True)
        base['loaded_len'] = data_length
        bars = _protocol.bars_from_frame(frame)
        length = self.tab_length(info)
        if len(bars) > length:
            bars = bars[-int(length):]
        self._reset_kline_state(info)
        # ★ 天勤首拍占位表只有 2 根有效 K 线 → 先等下一拍历史下载完，
        #   不把 2 根当全量推（否则打开新图瞬间闪 2 根）✓
        if (bars and _frame_looks_incomplete(frame)
                and self._frame_incomplete_hold(info, 0, frame)):
            bars = []
        if bars:
            self._note_kline_state(
                info, bars, len(frame) if frame is not None else 0)
        self.push(_protocol.patch_kline(symbol, bars, True))
        if not bars:
            # 天勤刚订阅时返回的是**定长占位表**（时间 0 / 价格 NaN）→
            # 不是“没数据”，而是历史还在路上（`_fast_call` 不等初始化 ✓），
            # 下一拍 `_refresh_tabs` 会自动全量补上 ✓
            if frame is not None and len(frame):
                self.push_log(f'{symbol} K 线加载中…', 'info')
                self.push({'type': 'market_status', 'symbol': symbol,
                           'status': 'connecting',
                           'reason': '正在加载 K 线数据…', 'remedy': '',
                           'retry': True, 'local': False})
            else:
                self.push_log(f'{symbol} 没有 K 线数据'
                              '（该合约可能没有行情权限 / 已停牌）', 'warning')
                self.push(_protocol.patch_toast(
                    f'{symbol} 没有 K 线数据（检查行情权限）', 'warning'))
                self.push({'type': 'market_status', 'symbol': symbol,
                           'status': 'failed',
                           'reason': f'{symbol} 没有 K 线数据',
                           'remedy': '检查行情权限 / 合约是否停牌后重试',
                           'retry': True, 'local': False})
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


    def _on_market_sources(self, payload=None) -> None:
        """推一份统一行情源状态快照（右侧行情源面板 / 状态条 Sources 用）✓"""
        try:
            rows = self._feed_health_snapshot()
        except Exception:                                        # noqa: BLE001
            rows = []
        self.push({'type': 'market_sources', 'sources': rows,
                   'auto_retry_paused': bool(
                       self._feed_auto_retry_paused()),
                   'at': time.time()})

    def _on_reconnect_source(self, payload=None) -> None:
        """手动重连某个行情源（单源按钮 / 状态条菜单）✓

        只对已有保存凭据的源自动重连；没有凭据时引导去登录面板。
        """
        data = payload or {}
        kind = str(data.get('kind') or '').strip().lower()
        force = bool(data.get('force'))
        if not kind:
            return
        # ★ 手动「重连」→ 清除该源图表的断线暂停标记（下一拍重新尝试）✓
        try:
            self._clear_market_disconnected_tabs(kind)
        except Exception:                                        # noqa: BLE001
            ...
        if force and kind not in ('all', 'reset'):
            # 手动强制刷新：绕过退避计数 / 总时长上限，立即重连该源 ✓
            for feed in list(getattr(self, 'feeds', None) or []):
                if str(getattr(feed, 'kind', '') or '') != kind:
                    continue
                row = self._feed_health_of(feed)
                if row and str(row.get('state') or '') != 'live':
                    self._note_feed_health(
                        feed, str(row.get('state') or 'failed'),
                        reason=str(row.get('reason') or ''),
                        remedy=str(row.get('remedy') or ''),
                        retry_at=None, scope=str(row.get('scope') or 'source'),
                        error=str(row.get('error') or ''),
                        attempt=0, auto_retry=True)
        if kind in ('all', 'reset'):
            reset = 0
            if kind == 'all':
                forced = getattr(self, '_feed_force_retry', None)
                if not isinstance(forced, set):
                    forced = self._feed_force_retry = set()
                for feed in list(getattr(self, 'feeds', None) or []):
                    fk = str(getattr(feed, 'kind', '') or '')
                    if fk:
                        forced.add(fk)
            for feed in list(getattr(self, 'feeds', None) or []):
                row = self._feed_health_of(feed)
                if not row or str(row.get('state') or '') == 'live':
                    continue
                if kind == 'all' or force:
                    self._note_feed_health(
                        feed, 'recovering',
                        reason=str(row.get('reason') or '手动重试行情源…'),
                        remedy=str(row.get('remedy') or '正在重试'),
                        retry_at=time.time(),
                        scope=str(row.get('scope') or 'source'),
                        error=str(row.get('error') or ''),
                        attempt=0, auto_retry=True)
                else:
                    self._note_feed_health(
                        feed, str(row.get('state') or 'failed'),
                        reason=str(row.get('reason') or ''),
                        remedy=str(row.get('remedy') or ''),
                        retry_at=row.get('retry_at'),
                        scope=str(row.get('scope') or 'source'),
                        error=str(row.get('error') or ''),
                        attempt=0,
                        auto_retry=bool(row.get('auto_retry')))
                reset += 1
            text = ('已提交全部异常行情源重连，稍后依次尝试'
                    if kind == 'all' else '已重置全部行情源退避计数')
            if not reset:
                text = '所有行情源当前都正常'
            self.push(_protocol.patch_toast(text, 'info'))
            self.push_log(text, 'info')
            try:
                self._on_market_sources({})
            except Exception:                                # noqa: BLE001
                ...
            return
        def open_login_notice(kind_name: str, error: str) -> None:
            row = self._feed_health_of(kind_name)
            retry_at = row.get('retry_at')
            self.push(_protocol.patch_toast(error, 'warning'))
            self.push({'type': 'open_login', 'kind': kind_name,
                       'error': error,
                       'retry_at': float(retry_at) if retry_at else None,
                       'at': time.time()})

        if kind == 'futures':
            feed = getattr(self, 'futures', None)
            if feed is None:
                try:
                    saved = self.login_payload('futures') or {}
                except Exception:                                # noqa: BLE001
                    saved = {}
                if saved.get('username') and saved.get('password'):
                    self._reconnect_watch_kind = kind
                    self._on_connect_futures({**saved, 'force': False})
                    return
                open_login_notice(
                    kind, '缺少天勤登录信息 / 密码，请在「登录 → 期货」填写后连接')
                return
            try:
                if not getattr(self, '_login_futures', None):
                    self._login_futures = dict(
                        self.login_payload('futures') or {})
                creds = self._login_futures or {}
                if not creds.get('username') or not creds.get('password'):
                    open_login_notice(
                        'futures',
                        '缺少天勤登录信息 / 密码，请在「登录 → 期货」重新输入')
                    return
                self._reconnect_watch_kind = kind
                self._note_feed_health(
                    feed, 'connecting', reason='正在手动重连天勤行情…',
                    remedy='请稍候', retry_at=time.time() + 8.0,
                    scope='network', auto_retry=True)
                self.push_log('手动重连行情源：期货（天勤）', 'info')
                self._reconnect_feed(feed)
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'手动重连期货行情失败：{error!r}', 'warning')
                open_login_notice('futures', f'重连天勤失败：{error}')
            return
        if kind in ('crypto', 'ctp', 'xtp'):
            try:
                saved = dict(self.login_payload(kind) or {})
            except Exception:                                    # noqa: BLE001
                saved = {}
            if kind != 'crypto' and not saved.get('password'):
                open_login_notice(kind, f'缺少 {kind} 登录密码，请在对应登录面板填写')
                return
            self._reconnect_watch_kind = kind
            if kind == 'crypto':
                self._on_connect_crypto(saved)
            elif kind == 'ctp':
                self._on_connect_ctp(saved)
            else:
                self._on_connect_xtp(saved)
            return
        if kind == 'stocks':
            try:
                saved = dict(self.login_payload('stocks') or {})
            except Exception:                                    # noqa: BLE001
                saved = {}
            self._reconnect_watch_kind = kind
            feed = getattr(self, 'stocks', None)
            if feed is not None and feed.available():
                # 已健康时只探测/刷新，不重复建上下文
                self.push(_protocol.patch_toast(
                    '股票行情已连接，无需重复连接', 'info'))
                return
            if feed is not None:
                try:
                    feed.close()
                except Exception:                                # noqa: BLE001
                    ...
                try:
                    self.feeds = [item for item in self.feeds
                                  if item is not feed]
                except Exception:                                # noqa: BLE001
                    ...
                self.stocks = None
            self._on_connect_stocks(saved)
            return
        # 其它行情源（全球 / 外汇 / MT5 / IB 等）：没有独立重连入口时
        # 至少已清除断线暂停标记，让下一拍重新尝试拉取一次 ✓
        self.push(_protocol.patch_toast(
            f'正在重新连接 {kind} 行情源…', 'info'))
        self.push_log(f'手动重连行情源：{kind}', 'info')

    def _on_cancel_chart_load(self, payload=None) -> None:
        """停止当前页面加载（不关页 / 不删缓存；点「重试」可恢复）✓

        主线程只改状态 + 推一条 `market_status(cancelled)`，不碰网络。
        之后 `_refresh_tabs` 会跳过这一页，避免断线时每拍继续排队 / 重试。
        """
        data = payload or {}
        page = str(data.get('page') or '')
        symbol = str(data.get('symbol') or '')
        local = bool(data.get('local'))
        if not symbol and page.startswith('chart:'):
            symbol = page[len('chart:'):].split('~', 1)[0]
        if symbol and not local:
            info = self.tabs.get(symbol)
            if isinstance(info, dict):
                info['_load_cancelled'] = True
                info['_load_cancelled_at'] = time.time()
                info.pop('_cycle_wait', None)
            if page and page != f'chart:{symbol}':
                store = getattr(self, '_page_infos', None) or {}
                pinfo = store.get(page)
                if isinstance(pinfo, dict):
                    pinfo['_load_cancelled'] = True
                    pinfo['_load_cancelled_at'] = time.time()
        key = page or (f'chart:{symbol}' if symbol else '')
        cancelled = getattr(self, '_chart_load_cancelled', None)
        if not isinstance(cancelled, dict):
            cancelled = self._chart_load_cancelled = {}
        if key:
            cancelled[key] = time.time()
        if not symbol and not key:
            return
        text = '已停止加载当前页面' if not local else '已停止加载本地数据'
        self.push_log(f'{symbol or key}：{text}（点「重试」可重新加载）', 'info')
        self.push({
            'type': 'market_status', 'symbol': symbol,
            'status': 'cancelled', 'reason': text,
            'remedy': '点「重试」重新加载', 'retry': True,
            'page': page or (f'chart:{symbol}' if symbol else ''),
            'local': local, 'at': time.time(),
        })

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
            # 关页 → 停止比较商品后台刷新，避免推给已关闭页 ✓
            try:
                watches = getattr(self, '_compare_watch', {})
                pending = getattr(self, '_compare_pending', {})
                for key in list(watches.keys()):
                    if str(key).startswith(f'{item}|'):
                        watches.pop(key, None)
                for key in list(pending.keys()):
                    if str(key).startswith(f'{item}|'):
                        pending.pop(key, None)
            except Exception:                                    # noqa: BLE001
                pass
            for store_name in ('_local_indicators',):
                store = getattr(self, store_name, None)
                if isinstance(store, dict):
                    store.pop(item, None)
            getattr(self, '_local_overlays', {}).pop(item, None)
            for record in (getattr(self, '_realtime_overlays', {})
                           .pop(item, None) or []):
                runner = (record or {}).get('runner')
                if runner is not None and callable(
                        getattr(runner, 'dispose', None)):
                    try:
                        runner.dispose()
                    except Exception:                        # noqa: BLE001
                        ...
            try:
                self.feed_windows().release_owner_prefix(str(item))
            except Exception:                                    # noqa: BLE001
                ...
            try:
                getter = getattr(self, 'indicator_instances', None)
                if callable(getter):
                    getter().release_owner_prefix(str(item))
            except Exception:                                    # noqa: BLE001
                ...
            try:
                getter = getattr(self, 'indicator_jobs', None)
                if callable(getter):
                    getter().cancel_owner_prefix(str(item))
            except Exception:                                    # noqa: BLE001
                ...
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

    def _local_set_cycle(self, payload, cycle: int) -> bool:
        """本地图表切换周期：按需用 `minibt.KLine.resample` 重采样 ✓

        规则：
        * 目标周期 < 本地数据原始周期 → 拒绝并提醒；
        * 目标周期 == 原始周期 → 直接恢复原始 K 线；
        * 目标周期 > 原始周期 → 才调用 KLine.resample；
        * 重采样失败 / 返回空数据 / 非整数倍 → toast 提醒，
          **不推 local_kline、不改当前图表周期**。
        """
        payload = payload or {}
        page = str(payload.get('page')
                   or getattr(self, '_active_local_page', '') or '')
        try:
            cell = max(0, int(payload.get('cell') or 0))
        except (TypeError, ValueError):
            cell = 0
        pages = getattr(self, '_local_pages', {}) or {}
        page_cells = pages.get(page) or {}
        if not isinstance(page_cells, dict):
            page_cells = {}
        names = getattr(self, '_local_cell_names', {}) or {}
        name = str(payload.get('name')
                   or page_cells.get(cell)
                   or (names.get(cell) if isinstance(names, dict) else '')
                   or '')
        if not name:
            candidate = str(payload.get('symbol') or '')
            known = set()
            if isinstance(names, dict):
                known.update(str(value) for value in names.values() if value)
            for cells in (pages or {}).values():
                if isinstance(cells, dict):
                    known.update(str(value) for value in cells.values()
                                 if value)
            if candidate and candidate in known:
                name = candidate

        def fail(message: str) -> bool:
            self._cycle_error = message
            self.push_log(message, 'warning')
            self.push(_protocol.patch_toast(
                message, 'warning', placement='top'))
            return False

        if not name:
            return fail('切换周期失败：本地图表还没有加载数据')
        strategies = getattr(self, '_local_strategies', {}) or {}
        record = strategies.get(page) or strategies.get(
            self._local_state_key(name, page)) or {}
        if record.get('path') and record.get('name'):
            return fail(
                f'该本地图表已加载策略「{record.get("name")}」：'
                '策略按数据文件的周期计算，切换周期与策略冲突 → '
                '请先删除策略，再切换周期')

        mode = self._local_adjust_mode(page)
        online_frames = getattr(self, '_local_online_frames', None) or {}
        base_frame = online_frames.get((page, cell))
        if base_frame is None:
            base_frame = (getattr(self, '_tv_frames', {}) or {}).get(
                self._local_state_key(name, page))
        info = {}
        try:
            info = dict(self.local_store().info(name) or {})
        except Exception:                                    # noqa: BLE001
            info = {}
        if base_frame is None:
            try:
                base_frame = self.local_store().frame(name, adjust=mode)
            except Exception as error:                       # noqa: BLE001
                return fail(f'切换周期失败：读取本地数据失败（{error}）')
        if base_frame is None or len(base_frame) == 0:
            return fail(f'切换周期失败：{name} 没有可用的 K 线')
        try:
            base_cycle = int(base_frame['duration'].iloc[0])
        except Exception:                                    # noqa: BLE001
            base_cycle = int(info.get('duration') or 60) or 60
        if base_cycle <= 0:
            base_cycle = 60
        target = int(cycle or 0)
        base_label = self.cycle_label(base_cycle)
        target_label = self.cycle_label(target)
        if target < base_cycle:
            return fail(
                f'切换周期失败：本地数据周期为 {base_label}，'
                f'{target_label} 低于数据周期，不可用 → 已保持原周期')

        try:
            symbol = str(base_frame['symbol'].iloc[0])
        except Exception:                                    # noqa: BLE001
            symbol = str(info.get('symbol') or name)
        try:
            price_tick = float(base_frame['price_tick'].iloc[0])
        except Exception:                                    # noqa: BLE001
            price_tick = 0.0
        if price_tick <= 0:
            try:
                price_tick = float(info.get('price_tick') or 0.0)
            except Exception:                                # noqa: BLE001
                price_tick = 0.0
        if price_tick <= 0:
            price_tick = 0.01
        try:
            volume_multiple = float(
                base_frame['volume_multiple'].iloc[0])
        except Exception:                                    # noqa: BLE001
            volume_multiple = 1.0
        try:
            adjust_available = bool(
                self.local_store().adjust_available(name))
        except Exception:                                    # noqa: BLE001
            adjust_available = False

        resampled_store = getattr(self, '_local_resampled_frames', None)
        if not isinstance(resampled_store, dict):
            resampled_store = self._local_resampled_frames = {}
        if target == base_cycle:
            new_frame = base_frame.copy()
            resampled_store.pop((page, cell), None)
        else:
            try:
                import pandas as pd
                from ..indicators.core import KLine as _KLine
                work = base_frame.copy().reset_index(drop=True)
                for column, default in (
                        ('symbol', symbol), ('duration', base_cycle),
                        ('price_tick', price_tick),
                        ('volume_multiple', volume_multiple)):
                    if column not in work.columns:
                        work[column] = default
                if not pd.api.types.is_numeric_dtype(work['datetime']):
                    work['datetime'] = pd.to_datetime(
                        work['datetime']).astype('int64')
                kline = _KLine(work)
                resampled = kline.resample(int(target))
                out = getattr(resampled, 'kline_object', None)
                if out is None or len(out) == 0:
                    raise ValueError('重采样结果为空')
                out = out.copy()
                out['datetime'] = pd.to_datetime(
                    out['datetime']).astype('int64')
                out['symbol'] = symbol
                out['duration'] = int(target)
                out['price_tick'] = price_tick
                out['volume_multiple'] = volume_multiple
                new_frame = out
            except Exception as error:                       # noqa: BLE001
                return fail(
                    f'切换周期失败：无法将 {name} 从 {base_label} '
                    f'重采样为 {target_label}（{error}）'
                    ' → 已保持原周期')
        try:
            bars = _protocol.bars_from_frame(new_frame)
        except Exception:                                    # noqa: BLE001
            bars = []
        if not bars:
            return fail(
                f'切换周期失败：{target_label} 重采样后没有 K 线数据'
                ' → 已保持原周期')
        if target > base_cycle:
            resampled_store[(page, cell)] = {
                'name': name, 'base_cycle': int(base_cycle),
                'cycle': int(target), 'frame': new_frame,
            }
        else:
            resampled_store.pop((page, cell), None)
        try:
            decimals = int(_symbols.decimals_from_tick(price_tick))
        except Exception:                                    # noqa: BLE001
            decimals = 2
        try:
            cycle_quality = _data_quality.quality_for(
                symbol, info={'cycle': int(target)}, frame=new_frame,
                bars=bars, local=True, source='local')
        except Exception:                                    # noqa: BLE001
            cycle_quality = {}
        try:
            data_tz = ('UTC' if self.local_store().time_is_numeric(name)
                       else 'wall')
        except Exception:                                    # noqa: BLE001
            data_tz = 'UTC'
        patch = {
            'type': 'local_kline', 'name': name, 'symbol': symbol,
            'duration': int(target), 'base_duration': int(base_cycle),
            'cycle_changed': True,
            'decimals': decimals, 'price_tick': price_tick,
            'volume_multiple': volume_multiple, 'bars': bars,
            'data_timezone': data_tz,
            'adjust': mode, 'adjust_available': adjust_available,
            'cell': int(cell),
        }
        if cycle_quality:
            patch['data_quality'] = cycle_quality
        if page:
            patch['page'] = page
        self.push(patch)
        try:
            out_indicator = self._local_indicator_payload(
                name, int(cell), page=page)
            if page:
                out_indicator['page'] = page
            self.push(out_indicator)
        except Exception as error:                           # noqa: BLE001
            self.push_log(
                f'切换周期后重算指标失败：{error!r}', 'warning')
        # ★ 重采样后只读叠加按新 frame 自动重算（不跑 next）✓
        if page and (getattr(self, '_local_overlays', None) or {}).get(page):
            try:
                self._refresh_local_overlays(page)
            except Exception as error:                       # noqa: BLE001
                self.push_log(f'只读叠加刷新失败：{error!r}', 'warning')
        self.push_log(
            f'本地图表：{name} 周期 {base_label} → {target_label}'
            f'（{len(bars)} 根）', 'info')
        self._cycle_error = ''
        return True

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
            # ★ 本地图表：按需重采样到更大周期（失败保持原周期 ✓）
            return self._local_set_cycle(payload, cycle)
        tab = self._resolve_tab_symbol(symbol) or symbol
        try:
            cell = max(0, int(payload.get('cell') or 0))
        except (TypeError, ValueError):
            cell = 0
        # ★ 第 56 轮：同合约第 2 页（`chart:X~2`）的**格 2..N** 换周期要落到
        #   本页 layout / `_cycle_wait`，不能复制规范页 dict 再写回 tabs
        #   （以前会静默改成规范页周期，第 2 页的格周期完全不动 ✗）。
        #   ⚠ 格 1（cell=0）仍是页面主周期 / 行情广播链路（`_refresh_tabs`
        #     只按规范页 cell0 取数喂所有页），所以 cell=0 保持旧的规范页路径，
        #     避免第 2 页格 1 改周期后下一拍又被规范页 K 线覆盖（后续再做页级
        #     cell0 刷新时再全量开放）。
        page = str(payload.get('page') or '')
        page_key = f'chart:{tab}'
        if cell > 0 and page.startswith('chart:'):
            owner = self._page_symbol(page)
            if owner and owner in self.tabs:
                tab = owner
                page_key = page
        canonical_page = f'chart:{tab}'
        if page_key == canonical_page:
            info = dict(self.tabs.get(tab) or {})
        else:
            info = self._page_info(page_key, tab)
        # ★ 周期是否支持要按行情源判断（天勤日线以内支持任意整数秒）→
        #   在解析出 target_feed 之后再校验；见下方 ✓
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
            self._push_cycle_revert(
                tab, info, cell, page=page_key if cell > 0 else '')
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
        feed_ready = bool(target_feed is not None
                          and getattr(target_feed, 'available', lambda: True)())
        cycle_error = ''
        feed_kind = str(getattr(target_feed, 'kind', '') or '')
        tianqin = feed_kind == 'futures'
        # ★ 天勤（tqsdk）：日线以内（1~86400 秒）支持**任意整数秒**；
        #   日线以上只支持整天且最大 28 天（86400*28）✓
        if tianqin:
            allowed_cycle = bool(
                1 <= int(cycle) <= 86400
                or (int(cycle) <= 86400 * 28
                    and int(cycle) % 86400 == 0))
        else:
            allowed_cycle = int(cycle) in self.CYCLES_SUPPORTED
        if not allowed_cycle:
            label = self.cycle_label(cycle)
            if tianqin and int(cycle) > 86400 * 28:
                message = (f'切换周期失败：天勤行情最大支持 28 天周期，'
                           f'{label} 暂不支持 → 已保持原周期')
            elif tianqin:
                message = (
                    f'不支持的周期：{payload.get("cycle")!r}'
                    '（天勤日线以内支持任意秒；日线以上需整天且不超过 28 天）')
            else:
                message = (f'不支持的周期：{payload.get("cycle")!r}'
                           '（周期单位是秒，5 分钟 = 300）')
            self._cycle_error = message
            self.push_log(message, 'warning')
            self.push(_protocol.patch_toast(message, 'warning',
                                            placement='top'))
            self._push_cycle_revert(
                tab, info, cell, page=page_key if cell > 0 else '')
            return False
        if target_feed is None:
            frame = None
        else:
            try:
                frame = target_feed.klines(
                    target, cycle, self.tab_length(info))
            except Exception as error:                           # noqa: BLE001
                frame = None
                cycle_error = str(error)
        bars = _protocol.bars_from_frame(frame) if frame is not None else []
        # ★ 行情源可用但 `klines()` 直接失败 / 返回 None = 该周期确实取不到
        #   （不支持 / 无权限 / 异常）→ **先提醒并保持原周期**，不进入等待、
        #   不改 toolbar / 不改图表数据，图表继续按旧周期刷新 ✓
        empty_frame = bool(frame is not None
                           and hasattr(frame, '__len__')
                           and len(frame) == 0)
        if feed_ready and (frame is None or empty_frame):
            label = self.cycle_label(cycle)
            suffix = f'（{cycle_error}）' if cycle_error else ''
            message = (f'切换周期失败：无法获取 {label} 的 K 线{suffix}'
                       '（该周期可能不支持 / 行情源无数据）→ 已保持原周期')
            self._cycle_error = message
            self.push_log(message, 'warning')
            self.push(_protocol.patch_toast(message, 'warning',
                                            placement='top'))
            self._push_cycle_revert(
                tab, info, cell, page=page_key if cell > 0 else '')
            return False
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
        no_feed = not feed_ready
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
        warmup = bool(feed_ready and target_feed is not None
                      and not bars and not same_cycle)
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
        self._save_page_info(tab, info)
        if cell == 0:
            self._reset_kline_state(info)
            if bars:
                info['_cycle_good'] = int(cycle)
                self._note_kline_state(
                    info, bars, len(frame) if frame is not None else 0)
                self._save_page_info(tab, info)
                payload = _protocol.patch_kline(tab, bars, True)
                # ★ 格 1 装的是**另一个合约**（策略自动布局）→ 必须带
                #   `cell` + `page`，否则前端按合约找不到格位（`cellIndexOf`
                #   为 -1 且多格 → 直接跳过）→ 图不刷新，看起来就是
                #   "有概率切不过去"✗（和 `_refresh_tabs` 同一口径 ✓）
                if target != tab:
                    payload['cell'] = 0
                    payload.update(page=f'chart:{tab}')
                elif page_key != f'chart:{tab}':
                    payload['cell'] = 0
                    payload['page'] = page_key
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
                self._save_page_info(tab, info)
                empty = _protocol.patch_kline(tab, [], True)
                if page_key != f'chart:{tab}':
                    empty['page'] = page_key
                self.push(empty)
            elif warmup:
                message = (f'正在取 {self.cycle_label(cycle)} 的 K 线'
                           '（该周期首次切换要先下载历史，图稍后自动刷新）')
                self.push(_protocol.patch_toast(message, 'info'))
                self.push_log(message, 'info')
        else:
            # 丢掉这一格的指纹 / 指标缓存 → 下一拍按新周期推全量 ✓
            for state_key in ('_cell_state', '_cell_feed_ver',
                              '_cell_cheap_state'):
                state = info.get(state_key)
                if isinstance(state, dict):
                    state.pop(cell, None)
            for cache_key in ('_cell_items', '_cell_pending',
                              '_cell_custom_busy', '_cell_ind_at',
                              '_cell_full_items', '_cell_ind_key'):
                cache = info.get(cache_key)
                if isinstance(cache, dict):
                    cache.pop(cell, None)
            # ★ 周期已切：即使新周期首拍还是占位表 / 走旧周期 fallback，
            #   也必须标记该格指标待重算；否则等 fallback 刷新完 `_cell_ind_at`
            #   后，新周期第一帧会被指标节流跳过 → 旧周期指标永久残留，
            #   时间轴多出旧周期时间戳，K 线之间出现一格空隔（用户实测）✗
            ind_dirty = info.get('_cell_ind_dirty')
            if not isinstance(ind_dirty, dict):
                ind_dirty = info['_cell_ind_dirty'] = {}
            ind_dirty[cell] = True
            self._save_page_info(tab, info)
            if bars or no_feed:
                # ★ 带上 `cycle`：前端靠它把「工具栏周期」同步成这一格的周期
                #   （以前只有 kline，前端不知道第 2 格是多少分钟 ✗ 用户 2026-11-08）
                # ★ 再带上 `page`（只给**拥有这份布局的页**）：否则同一合约的
                #   单格第二页也会把 `cell=n` 的数据画进自己的图上 ✗
                #   （与 `_push_cell_bars` 同一口径 ✓）
                self.push(dict(_protocol.patch_kline(tab, bars, True),
                               cell=cell, cycle=cycle,
                               page=page_key))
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
                self._save_page_info(tab, info)
                if bars and info.get('indicators'):
                    self.push(self.indicator_payload(
                        tab, frame=frame, page=page_key,
                        frame_cycle=int(cycle)))
            else:
                cells_now = (info.get('layout') or {}).get('cells') or []
                items = (cells_now[cell].get('indicators') or []
                         if cell < len(cells_now)
                         and isinstance(cells_now[cell], dict) else [])
                if items and bars:
                    # ★ 用**同一份新周期 frame** 重算指标（不能让指标回退
                    #   旧周期 / 默认 1 分钟，否则切 2→5 后 MACD 比 K 线密 ✗）
                    payload = self._cell_indicator_payload(
                        tab, info, cell, target, items, frame=frame,
                        page=page_key)
                    payload['cycle'] = int(cycle)
                    if not payload.get('dataMissing'):
                        self.push(payload)
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'换周期后重算指标失败：{error!r}', 'warning')
        return True

    #: 换周期「数据在路上」的上限（秒）
    #: 天勤新周期的 serial 首拍只有占位行（历史还在下载），一般几秒就有数据；
    #: 超过这个时间还是没有 → 认为该周期真的取不到，退回原周期 ✓
    CYCLE_WARMUP_SECONDS = 20.0

    def _on_compare_load(self, payload=None) -> None:
        """比较商品 K 线：实时走行情源，本地走 CSV；前端按页 / 格挂第二组 series ✓"""
        payload = payload or {}
        symbol = str(payload.get('symbol') or '')
        if not symbol:
            return
        local = bool(payload.get('local'))
        cycle = int(payload.get('cycle') or 60)
        page = str(payload.get('page') or '')
        try:
            cell = max(0, int(payload.get('cell') or 0))
        except (TypeError, ValueError):
            cell = 0
        # ★ 比较商品不能是当前图表合约自身（前端已过滤 + 拦截，这里后端再兜底）✓
        main_symbol = str(payload.get('main_symbol') or '')
        if not main_symbol:
            try:
                main_symbol = self._cell_symbol(page, cell)
            except Exception:                                    # noqa: BLE001
                main_symbol = ''
        if main_symbol and symbol == main_symbol:
            message = '比较商品不能选择当前图表合约自身'
            self.push_log(message, 'warning')
            self.push(_protocol.patch_toast(message, 'warning'))
            return
        if local:
            try:
                bars = list(self.local_store().bars(symbol))
                info = self.local_store().info(symbol)
                name = str(info.get('name') or symbol)
                cycle = int(info.get('duration') or cycle)
            except Exception as error:                            # noqa: BLE001
                self.push(_protocol.patch_toast(
                    f'比较商品加载失败：{error}', 'warning'))
                return
            if not bars:
                self.push(_protocol.patch_toast(
                    f'比较商品 {symbol} 没有 K 线', 'warning'))
                return
            self._push_compare(symbol, name, cycle, bars, page, cell,
                               str(payload.get('mode') or 'price'), True)
            return
        # ★ 实时比较商品：首次 get_kline_serial 往往先返回占位表（全 0 / NaN），
        #   直接判「没有 K 线」会让用户点了没反应。先尝试一次，拿不到就排队，
        #   由 tick 每拍重试（最多 ~12 秒）→ 等 tqsdk 下载完再推 ✓
        self._remember_compare_watch(page, cell, symbol, cycle,
                                     str(payload.get('mode') or 'price'))
        bars = self._compare_realtime_bars(symbol, cycle)
        if bars:
            self._push_compare(
                symbol, self._name_of(symbol), cycle, bars, page, cell,
                str(payload.get('mode') or 'price'), False)
            return
        pending = getattr(self, '_compare_pending', None)
        if pending is None:
            pending = self._compare_pending = {}
        pending[f'{page}|{cell}'] = {
            'symbol': symbol, 'cycle': cycle, 'page': page, 'cell': cell,
            'mode': str(payload.get('mode') or 'price'),
            'until': time.monotonic() + 12.0,
        }

    def _compare_realtime_bars(self, symbol: str, cycle: int) -> list[dict]:
        """实时比较商品 K 线；行情源不可用 / 占位表 → 空列表 ✓"""
        feed = pick_feed(self.feeds, symbol)
        if feed is None:
            channel = _symbols.owner_of(str(symbol or ''))
            # 期货 / 未知前缀才允许退回当前源；股票 / 加密不能串源 ✓
            if channel not in ('stocks', 'crypto'):
                feed = self.current_feed()
        if feed is None or not getattr(feed, 'available', lambda: False)():
            return []
        try:
            length = max(100, int(self.data_length() or 0))
            frame = feed.klines(symbol, cycle, length)
            return _protocol.bars_from_frame(frame)
        except Exception:                                        # noqa: BLE001
            return []

    def _push_compare(self, symbol: str, name: str, cycle: int,
                      bars: list[dict], page: str, cell: int,
                      mode: str, local: bool) -> None:
        self.push({'type': 'compare_kline', 'symbol': symbol,
                   'name': name, 'cycle': cycle, 'bars': bars,
                   'page': page, 'cell': cell, 'mode': mode,
                   'local': local})

    def _poll_compare_pending(self) -> None:
        """tick：实时比较商品拿不到 K 线时重试（tqsdk 首拍占位表 ✓）"""
        pending = getattr(self, '_compare_pending', None)
        if not pending:
            return
        now = time.monotonic()
        for key, item in list(pending.items()):
            symbol = str(item.get('symbol') or '')
            if not symbol or now > float(item.get('until') or 0):
                pending.pop(key, None)
                if symbol and now > float(item.get('until') or 0):
                    self.push(_protocol.patch_toast(
                        f'比较商品 {symbol} 没有 K 线', 'warning'))
                continue
            bars = self._compare_realtime_bars(
                symbol, int(item.get('cycle') or 60))
            if not bars:
                continue
            pending.pop(key, None)
            self._push_compare(
                symbol, self._name_of(symbol), int(item.get('cycle') or 60),
                bars, str(item.get('page') or ''), int(item.get('cell') or 0),
                str(item.get('mode') or 'price'), False)

    def _remember_compare_watch(self, page: str, cell: int, symbol: str,
                                cycle: int, mode: str) -> None:
        watches = getattr(self, '_compare_watch', None)
        if watches is None:
            watches = self._compare_watch = {}
        key = f'{page}|{cell}'
        old = watches.get(key) or {}
        watches[key] = {
            'page': page, 'cell': cell, 'symbol': symbol,
            'cycle': int(cycle or 60), 'mode': mode or 'price',
            'sig': old.get('sig') if old.get('symbol') == symbol
                   and old.get('cycle') == int(cycle or 60) else None,
        }

    def _on_compare_remove(self, payload=None) -> None:
        payload = payload or {}
        page = str(payload.get('page') or '')
        try:
            cell = max(0, int(payload.get('cell') or 0))
        except (TypeError, ValueError):
            cell = 0
        key = f'{page}|{cell}'
        try:
            getattr(self, '_compare_watch', {}).pop(key, None)
            getattr(self, '_compare_pending', {}).pop(key, None)
        except Exception:                                        # noqa: BLE001
            pass

    def _refresh_compare_watch(self) -> None:
        """tick：实时比较商品跟随主图周期刷新（线 / 蜡烛）✓"""
        watches = getattr(self, '_compare_watch', None)
        if not watches:
            return
        now = time.monotonic()
        if now - float(getattr(self, '_compare_watch_at', 0.0)) < 1.0:
            return
        self._compare_watch_at = now
        budget = 4
        for key, item in list(watches.items()):
            if budget <= 0:
                return
            symbol = str(item.get('symbol') or '')
            if not symbol:
                watches.pop(key, None)
                continue
            bars = self._compare_realtime_bars(
                symbol, int(item.get('cycle') or 60))
            if not bars:
                continue
            tail = bars[-1]
            sig = (len(bars), tail.get('time'), tail.get('close'))
            if sig == item.get('sig'):
                continue
            item['sig'] = sig
            self._push_compare(
                symbol, self._name_of(symbol), int(item.get('cycle') or 60),
                bars, str(item.get('page') or ''), int(item.get('cell') or 0),
                str(item.get('mode') or 'price'), False)
            budget -= 1

    # ---------------------------------------------------- 研究图层（M4）
    def _research_for_info_cell(self, info: dict, cell: int = 0,
                                symbol: str = ''):
        from . import research_layer as _layer
        layers = (info.get('research_layers')
                  if isinstance(info, dict) else None)
        return _layer.cell_result(layers, cell, symbol)

    def _research_for_local_cell(self, name: str, cell: int = 0,
                                 page: str = '', symbol: str = ''):
        from . import research_layer as _layer
        store = getattr(self, '_local_research_layers', None)
        if not isinstance(store, dict):
            return [], []
        key = self._local_state_key(name, page)
        layers = store.get(key)
        return _layer.cell_result(layers, cell, symbol or name)

    def _install_research_entry(self, info: dict, cell: int,
                                entry: dict) -> None:
        layers = info.get('research_layers') if isinstance(info, dict) else None
        if not isinstance(layers, dict):
            layers = {}
            info['research_layers'] = layers
        index = max(0, int(cell or 0))
        layers[index] = dict(entry)
        notified = info.get('_research_notified')
        if isinstance(notified, dict):
            notified.pop(str(index), None)

    def _install_local_research_entry(self, name: str, cell: int,
                                      entry: dict, page: str = '') -> None:
        store = getattr(self, '_local_research_layers', None)
        if not isinstance(store, dict):
            store = self._local_research_layers = {}
        key = self._local_state_key(name, page)
        bucket = store.get(key)
        if not isinstance(bucket, dict):
            bucket = {}
            store[key] = bucket
        index = max(0, int(cell or 0))
        bucket[index] = dict(entry)
        notified = getattr(self, '_local_research_notified', None)
        if isinstance(notified, dict):
            notified.pop(f'{key}:{index}', None)

    def _drop_research_entry(self, info: dict, cell: int = 0,
                             snapshot_id: str = '') -> bool:
        from . import research_layer as _layer
        layers = info.get('research_layers') if isinstance(info, dict) else None
        if not isinstance(layers, dict):
            return False
        index = max(0, int(cell or 0))
        entry = layers.get(index)
        if entry is None:
            entry = layers.get(str(index))
        if not isinstance(entry, dict):
            return False
        if snapshot_id and _layer.snapshot_id_of(entry) != snapshot_id:
            return False
        layers.pop(index, None)
        layers.pop(str(index), None)
        return True

    def _drop_local_research_entry(self, name: str, cell: int = 0,
                                   page: str = '',
                                   snapshot_id: str = '') -> bool:
        from . import research_layer as _layer
        store = getattr(self, '_local_research_layers', None)
        if not isinstance(store, dict):
            return False
        key = self._local_state_key(name, page)
        bucket = store.get(key)
        if not isinstance(bucket, dict):
            return False
        index = max(0, int(cell or 0))
        entry = bucket.get(index)
        if entry is None:
            entry = bucket.get(str(index))
        if not isinstance(entry, dict):
            return False
        if snapshot_id and _layer.snapshot_id_of(entry) != snapshot_id:
            return False
        bucket.pop(index, None)
        bucket.pop(str(index), None)
        if not bucket:
            store.pop(key, None)
        return True

    def _notify_research_mismatch(self, entry: dict, symbol: str, *,
                                  info: dict | None = None,
                                  notify_key: str = '') -> None:
        """标的不匹配时隐藏并提醒一次（同一 snapshot/原因不重复弹）✓"""
        from . import research_layer as _layer
        if not isinstance(entry, dict):
            return
        reason = _layer.mismatch_reason(entry, symbol)
        if info is not None:
            store = info.get('_research_notified')
            if not isinstance(store, dict):
                store = {}
                info['_research_notified'] = store
        elif notify_key:
            all_store = getattr(self, '_local_research_notified', None)
            if not isinstance(all_store, dict):
                all_store = self._local_research_notified = {}
            store = all_store
        else:
            return
        key = notify_key or _layer.snapshot_id_of(entry)
        if not reason:
            store.pop(key, None)
            return
        token = f'{_layer.snapshot_id_of(entry)}|{reason}'
        if store.get(key) == token:
            return
        store[key] = token
        message = f'{reason}（研究图层已隐藏）'
        self.push_log(message, 'warning')
        self.push(_protocol.patch_toast(message, 'warning'))

    def _research_frame_times(self, symbol: str, *, local: bool = False,
                              cycle: int = 60, info: dict | None = None,
                              page: str = '') -> list[int] | None:
        from .protocol import frame_seconds
        try:
            frame = None
            if local:
                name = str(symbol or '')
                try:
                    frame = self.local_store().frame(name)
                except Exception:                                # noqa: BLE001
                    live = (getattr(self, '_tv_frames', {}) or {}).get(
                        self._local_state_key(name, page))
                    frame = live
            else:
                feed = pick_feed(self.feeds, symbol) or self.current_feed()
                if feed is not None and symbol:
                    length = (self.tab_length(info)
                              if info is not None and hasattr(
                                  self, 'tab_length') else 500)
                    frame = feed.klines(symbol, max(1, int(cycle or 60)),
                                        length)
            if frame is not None and len(frame) and 'datetime' in frame.columns:
                return frame_seconds(frame['datetime'])
        except Exception:                                        # noqa: BLE001
            return None
        return None

    def _load_research_entry(self, payload: dict, *, symbol: str,
                             frame_times=None) -> dict:
        from . import research_layer as _layer
        version_id = str(payload.get('snapshot_id')
                         or payload.get('snapshotId')
                         or payload.get('version_id') or '')
        if not version_id:
            raise ValueError('research_layer 需要 snapshot_id / version_id')
        root = str(payload.get('root') or _layer.default_root())
        verify = bool(payload.get('verify'))

        def _times():
            return frame_times() if callable(frame_times) else frame_times

        try:
            return _layer.load_snapshot_layer(
                root, version_id, chart_symbol=symbol, verify=verify)
        except ValueError as error:
            if '时间轴' not in str(error) or frame_times is None:
                raise
            return _layer.load_snapshot_layer(
                root, version_id, chart_symbol=symbol,
                frame_times=_times(), verify=verify)

    def _resolve_research_snapshot(self, payload: dict) -> tuple[str, str]:
        """snapshot_id / run_id → (version_id, run_id)

        ``run_id`` 首次叠加时从台账产物发布一份不可变快照，之后复用同一
        ``source_run_id`` 的快照，不重复写文件、不触发策略重算 ✓
        """
        version_id = str(payload.get('snapshot_id') or payload.get('snapshotId')
                         or payload.get('version_id') or '')
        run_id = str(payload.get('run_id') or payload.get('runId') or '')
        if version_id:
            return version_id, run_id
        if not run_id:
            raise ValueError('research_layer 需要 snapshot_id / run_id')
        from . import lab_api
        from . import research_layer as _layer
        from ..lab.snapshots import SnapshotStore
        root = str(payload.get('root') or _layer.default_root())
        store = SnapshotStore(root)
        for item in store.list(limit=500):
            if (str(item.get('source_run_id') or '') == run_id
                    and item.get('has_payload')):
                return str(item.get('version_id') or ''), run_id
        published = lab_api.snapshot({
            'action': 'publish', 'root': root, 'run_id': run_id,
            'kind': 'strategy',
            **({'name': str(payload.get('name') or '')}
               if payload.get('name') else {}),
        })
        version_id = str(published.get('version_id') or '')
        if not version_id:
            raise ValueError(f'实验 {run_id} 没有生成可用的研究快照')
        record = store.get(version_id) or {}
        embedded = (record.get('payload')
                    if isinstance(record.get('payload'), dict) else {})
        if not any(embedded.get(key) for key in
                   ('returns', 'equity', 'trades', 'signals', 'curve')):
            raise ValueError(f'实验 {run_id} 没有可叠加的权益 / 收益数据')
        return version_id, run_id

    def _restore_research_layer(self, info: dict | None, cell: int,
                                research: dict, *, symbol: str,
                                local: bool = False, name: str = '',
                                page: str = '', cycle: int = 60):
        from . import research_layer as _layer
        snapshot_id = str(research.get('snapshotId')
                          or research.get('snapshot_id') or '')
        if not snapshot_id:
            return None
        try:
            entry = self._load_research_entry(
                {'snapshot_id': snapshot_id},
                symbol=symbol,
                frame_times=(lambda: self._research_frame_times(
                    name or symbol, local=True, page=page)) if local else
                (lambda: self._research_frame_times(
                    symbol, cycle=cycle, info=info)))
        except Exception as error:                               # noqa: BLE001
            message = f'研究图层快照无法恢复（{snapshot_id}）：{error}'
            self.push_log(message, 'warning')
            self.push(_protocol.patch_toast(message, 'warning'))
            return None
        if local:
            self._install_local_research_entry(name or symbol, cell, entry,
                                               page=page)
            self._notify_research_mismatch(
                entry, symbol,
                notify_key=f'{self._local_state_key(name or symbol, page)}:{int(cell)}')
        else:
            self._install_research_entry(info or {}, cell, entry)
            self._notify_research_mismatch(entry, symbol, info=info or {},
                                           notify_key=str(int(cell)))
        return entry

    def _on_research_layer(self, payload=None) -> None:
        """研究结果→图表只读图层：action = apply / remove / list ✓

        ``apply`` 同时接受 ``snapshot_id`` 或 ``run_id``（后者自动从实验
        台账产物发布 / 复用快照 ✓）。
        """
        from . import research_layer as _layer
        payload = dict(payload or {})
        action = str(payload.get('action') or 'apply').strip().lower()
        local = bool(payload.get('local'))
        cell = max(0, int(payload.get('cell') or 0))
        page = str(payload.get('page') or '')
        version_id = str(payload.get('snapshot_id')
                         or payload.get('snapshotId')
                         or payload.get('version_id') or '')
        if action not in ('remove', 'delete', 'clear', 'list'):
            try:
                version_id, _run_id = self._resolve_research_snapshot(payload)
                payload['snapshot_id'] = version_id
            except Exception as error:                           # noqa: BLE001
                message = f'研究图层加载失败：{error}'
                self.push_log(message, 'error')
                self.push(_protocol.patch_toast(message, 'warning'))
                return
        if local:
            name = str(payload.get('symbol') or '')
            if not name and page:
                cells = (getattr(self, '_local_pages', {}) or {}).get(page, {})
                if isinstance(cells, dict):
                    name = str(cells.get(cell)
                               or cells.get(0)
                               or next(iter(cells.values()), '') or '')
            if not name and action == 'list':
                for pid, cells in (getattr(self, '_local_pages', {}) or {}).items():
                    if not isinstance(cells, dict):
                        continue
                    value = (cells.get(cell) or cells.get(0)
                             or next(iter(cells.values()), ''))
                    if value:
                        page = page or str(pid)
                        name = str(value)
                        break
                if not name:
                    self.push({'type': 'research_layers', 'local': True,
                               'page': page, 'symbol': '', 'cell': cell,
                               'items': []})
                    return
            if not name:
                self.push(_protocol.patch_toast(
                    '本地图表没有数据，无法叠加研究图层', 'warning'))
                return
            if action in ('remove', 'delete', 'clear'):
                removed = self._drop_local_research_entry(
                    name, cell, page, version_id)
                self.push(self._local_indicator_payload(name, cell,
                                                        page=page))
                store = getattr(self, '_local_research_layers', {}) or {}
                bucket = store.get(self._local_state_key(name, page)) or {}
                _items, descs = _layer.cell_result(bucket, cell, name)
                self.push({'type': 'research_layers', 'local': True,
                           'page': page, 'symbol': name, 'cell': cell,
                           'items': descs})
                self.push(_protocol.patch_toast(
                    '已移除研究图层' if removed else '没有可移除的研究图层',
                    'success' if removed else 'warning'))
                return
            if action == 'list':
                store = getattr(self, '_local_research_layers', {}) or {}
                bucket = store.get(self._local_state_key(name, page)) or {}
                descs = [_layer.descriptor(
                    entry,
                    visible=bool(_layer.symbol_matches(
                        entry.get('instrument'), name)),
                    reason=_layer.mismatch_reason(entry, name))
                    for entry in bucket.values() if isinstance(entry, dict)]
                self.push({'type': 'research_layers', 'local': True,
                           'page': page, 'symbol': name, 'cell': cell,
                           'items': descs})
                return
            try:
                entry = self._load_research_entry(
                    payload, symbol=name,
                    frame_times=lambda: self._research_frame_times(
                        name, local=True, page=page))
            except Exception as error:                           # noqa: BLE001
                message = f'研究图层加载失败：{error}'
                self.push_log(message, 'error')
                self.push(_protocol.patch_toast(message, 'warning'))
                return
            self._install_local_research_entry(name, cell, entry, page=page)
            self._notify_research_mismatch(
                entry, name,
                notify_key=f'{self._local_state_key(name, page)}:{cell}')
            self.push(self._local_indicator_payload(name, cell, page=page))
            store = getattr(self, '_local_research_layers', {}) or {}
            bucket = store.get(self._local_state_key(name, page)) or {}
            _items, descs = _layer.cell_result(bucket, cell, name)
            self.push({'type': 'research_layers', 'local': True,
                       'page': page, 'symbol': name, 'cell': cell,
                       'items': descs})
            label = entry.get('name') or entry.get('snapshot_id') or version_id
            self.push_log(f'已叠加研究图层：{label}', 'success')
            self.push(_protocol.patch_toast(f'已叠加研究图层：{label}',
                                            'success'))
            return
        # 实时图表
        if action == 'list' and not self.tabs:
            # 没有实时图表时，list 回退到本地图表（实验室叠图常用本地 CSV ✓）
            for pid, cells in (getattr(self, '_local_pages', {}) or {}).items():
                if not isinstance(cells, dict):
                    continue
                name = str(cells.get(cell) or cells.get(0)
                           or next(iter(cells.values()), '') or '')
                if not name:
                    continue
                store = getattr(self, '_local_research_layers', {}) or {}
                bucket = store.get(self._local_state_key(name, str(pid))) or {}
                descs = [_layer.descriptor(
                    entry,
                    visible=bool(_layer.symbol_matches(
                        entry.get('instrument'), name)),
                    reason=_layer.mismatch_reason(entry, name))
                    for entry in bucket.values() if isinstance(entry, dict)]
                self.push({'type': 'research_layers', 'local': True,
                           'page': str(pid), 'symbol': name, 'cell': cell,
                           'items': descs})
                return
            self.push({'type': 'research_layers', 'symbol': '',
                       'cell': cell, 'items': []})
            return
        symbol = (self._resolve_tab_symbol(str(payload.get('symbol') or ''))
                  or next(iter(self.tabs), ''))
        if not symbol:
            if action == 'list':
                self.push({'type': 'research_layers', 'symbol': '',
                           'cell': cell, 'items': []})
                return
            self.push(_protocol.patch_toast('先打开图表再加研究图层',
                                            'warning'))
            return
        info = (self._page_info(page, symbol) if page
                else self.tabs.setdefault(symbol, {}))
        layout = dict(info.get('layout') or {})
        symbols = [str(item or '') for item in
                   (layout.get('symbols') or [])] or [symbol]
        cell_symbol = (symbols[cell]
                       if cell < len(symbols) and symbols[cell] else symbol)
        cycles = [int(item or 0) for item in (layout.get('cycles') or [])]
        cell_cycle = (cycles[cell] if cell < len(cycles) and cycles[cell]
                      else int(info.get('cycle') or 60))
        if action in ('remove', 'delete', 'clear'):
            removed = self._drop_research_entry(info, cell, version_id)
            self.push(self.indicator_payload(symbol, page=page))
            self._push_cell_indicators(symbol, info, page=page)
            _items, descs = _layer.cell_result(
                info.get('research_layers'), cell, cell_symbol)
            self.push({**self._page_tag(page), 'type': 'research_layers',
                       'symbol': symbol, 'cell': cell,
                       'cellSymbol': cell_symbol, 'items': descs})
            self.push(_protocol.patch_toast(
                '已移除研究图层' if removed else '没有可移除的研究图层',
                'success' if removed else 'warning'))
            return
        if action == 'list':
            layers = info.get('research_layers') if isinstance(
                info.get('research_layers'), dict) else {}
            descs = [_layer.descriptor(entry) for entry in layers.values()
                     if isinstance(entry, dict)]
            self.push({**self._page_tag(page), 'type': 'research_layers',
                       'symbol': symbol, 'cell': cell, 'items': descs})
            return
        try:
            entry = self._load_research_entry(
                payload, symbol=cell_symbol,
                frame_times=lambda: self._research_frame_times(
                    cell_symbol, cycle=cell_cycle, info=info))
        except Exception as error:                               # noqa: BLE001
            message = f'研究图层加载失败：{error}'
            self.push_log(message, 'error')
            self.push(_protocol.patch_toast(message, 'warning'))
            return
        self._install_research_entry(info, cell, entry)
        self._notify_research_mismatch(entry, cell_symbol, info=info,
                                       notify_key=str(cell))
        _items, descs = _layer.cell_result(
            info.get('research_layers'), cell, cell_symbol)
        self.push({**self._page_tag(page), 'type': 'research_layers',
                   'symbol': symbol, 'cell': cell,
                   'cellSymbol': cell_symbol, 'items': descs})
        if cell == 0:
            self.push(self.indicator_payload(symbol, page=page))
        else:
            cells = layout.get('cells') or []
            cell_indicators = []
            if cell < len(cells) and isinstance(cells[cell], dict):
                cell_indicators = list(cells[cell].get('indicators') or [])
            try:
                payload_out = self._cell_indicator_payload(
                    symbol, info, cell, cell_symbol, cell_indicators)
                if page:
                    payload_out['page'] = page
                self.push(payload_out)
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'研究图层推送失败：{error!r}', 'warning')
                self.push(self.indicator_payload(symbol, page=page))
        label = entry.get('name') or entry.get('snapshot_id') or version_id
        self.push_log(f'已叠加研究图层：{label}', 'success')
        self.push(_protocol.patch_toast(f'已叠加研究图层：{label}',
                                        'success'))

    # -------------------------------------------------------- 订单流 Phase B
    def _footprint_ticks(self, symbol: str, payload: dict):
        """Footprint 逐笔来源：指定交易日 → 落盘；否则 live 优先，失败回退最近一天 ✓"""
        from . import footprint as _fp
        data = payload or {}
        store = self.tick_recorder_view().store
        day = str(data.get('day') or '').replace('-', '')
        start = int(data.get('start') or 0)
        end = int(data.get('end') or 0)
        limit = int(data.get('tick_limit') or 0)
        if day:
            return (store.query(symbol, day, start=start, end=end, limit=limit),
                    f'store:{day}')
        tick_limit = int(data.get('tick_limit') or 800)
        live: list = []
        try:
            live = list(self._orderflow_ticks(symbol, limit=tick_limit) or [])
        except Exception:                                        # noqa: BLE001
            live = []
        if live:
            return live, 'live'
        days = store.days(symbol)
        if days:
            return store.query(symbol, days[-1], limit=limit), f'store:{days[-1]}'
        return [], ''

    def _footprint_result(self, payload=None):
        from . import footprint as _fp
        data = payload or {}
        symbol = str(data.get('symbol') or '') or next(iter(self.tabs or {}), '')
        try:
            cell = int(data.get('cell') or 0)
        except (TypeError, ValueError):
            cell = 0
        try:
            cycle = int(data.get('cycle') or 0)
        except (TypeError, ValueError):
            cycle = 0
        if not cycle:
            info = (self.tabs or {}).get(symbol) or {}
            try:
                cycle = int(info.get('cycle') or 0)
            except (TypeError, ValueError):
                cycle = 0
        try:
            bar_seconds = int(data.get('bar_seconds') or 0) or cycle or 60
        except (TypeError, ValueError):
            bar_seconds = 60
        try:
            price_step = float(data.get('price_step') or 0)
        except (TypeError, ValueError):
            price_step = 0.0
        try:
            ratio = float(data.get('imbalance_ratio')
                          or _fp.DEFAULT_IMBALANCE_RATIO)
        except (TypeError, ValueError):
            ratio = _fp.DEFAULT_IMBALANCE_RATIO
        try:
            min_run = int(data.get('min_imbalance_run')
                          or _fp.DEFAULT_MIN_IMBALANCE_RUN)
        except (TypeError, ValueError):
            min_run = _fp.DEFAULT_MIN_IMBALANCE_RUN
        try:
            limit = int(data.get('limit') or 0)
        except (TypeError, ValueError):
            limit = 0
        try:
            max_bars = int(data.get('max_bars') or 0)
        except (TypeError, ValueError):
            max_bars = 0
        ticks, source = self._footprint_ticks(symbol, data)
        bars, meta = _fp.build_footprint(
            symbol, ticks=ticks, bar_seconds=bar_seconds,
            price_step=price_step, imbalance_ratio=ratio,
            min_imbalance_run=min_run, limit=limit, max_bars=max_bars)
        meta['source'] = source
        meta['cell'] = cell
        meta['cycle'] = cycle
        return bars, meta, symbol, cell, cycle

    def push_footprint_patch(self, symbol: str, *, cell: int = 0,
                             cycle: int = 0) -> None:
        """计算并推送 Footprint 补丁（图表类型切到 footprint 时调用 ✓）"""
        try:
            bars, meta, symbol, cell, cycle = self._footprint_result({
                'symbol': symbol, 'cell': cell, 'cycle': cycle})
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'Footprint 计算失败：{error!r}', 'warning')
            return
        self.push({'type': 'footprint', 'symbol': symbol, 'cell': cell,
                   'cycle': cycle, 'bars': bars, 'meta': meta})

    def _volume_profile_intrabar(self, data: dict) -> None:
        """成交量分布：用实时 / 录制逐笔计算 POC / VAH / VAL（无逐笔返回 ok=false）✓"""
        from . import volume_profile as _vp
        symbol = str(data.get('symbol') or '')
        request_id = str(data.get('request_id') or '')
        drawing_id = str(data.get('drawing_id') or '')
        page = str(data.get('page') or '')
        try:
            cell = int(data.get('cell') or 0)
        except (TypeError, ValueError):
            cell = 0
        try:
            from_ts = float(data.get('from') or 0)
            to_ts = float(data.get('to') or 0)
        except (TypeError, ValueError):
            from_ts = to_ts = 0.0
        try:
            bins = int(data.get('bins') or 24)
        except (TypeError, ValueError):
            bins = 24
        try:
            tick_days = max(1, min(30, int(data.get('tick_days')
                                           or data.get('max_days') or 5)))
        except (TypeError, ValueError):
            tick_days = 5
        try:
            percent = float(data.get('value_area_percent')
                            or data.get('value_area_percent') or 70)
        except (TypeError, ValueError):
            percent = 70.0
        base = {
            'type': 'volume_profile_intrabar',
            'symbol': symbol, 'cell': cell, 'page': page,
            'drawing_id': drawing_id, 'request_id': request_id,
        }
        if not symbol or not (max(from_ts, to_ts) > 0):
            self.push({**base, 'ok': False, 'result': None,
                       'reason': '区间无效', 'source': ''})
            return
        attempts: list[tuple[str, list]] = []
        try:
            live = list(self._orderflow_ticks(symbol, limit=2000) or [])
        except Exception:                                    # noqa: BLE001
            live = []
        if live:
            attempts.append(('live', live))
        try:
            store = self.tick_recorder_view().store
            days = store.days(symbol)
            for day in days[-tick_days:]:
                rows = store.query(symbol, day, start=int(from_ts),
                                   end=int(to_ts), limit=0)
                if rows:
                    attempts.append((f'store:{day}', rows))
        except Exception:                                    # noqa: BLE001
            ...
        # O7 CSV tick 导入（可直接贴 CSV 或给本地路径）✓
        csv_rows: list = []
        csv_text = str(data.get('csv') or '')
        csv_path = str(data.get('csv_path') or data.get('path') or '')
        if not csv_text and csv_path:
            try:
                with open(csv_path, 'r', encoding='utf-8-sig') as handle:
                    csv_text = handle.read()
            except OSError as error:
                self.push_log(f'逐笔 CSV 读取失败：{error!r}', 'warning')
                csv_text = ''
        if csv_text.strip():
            try:
                csv_rows = _vp.parse_tick_csv(csv_text)
            except Exception:                                # noqa: BLE001
                csv_rows = []
            if csv_rows:
                if data.get('store_ticks'):
                    try:
                        self.tick_recorder_view().store.append(
                            symbol, csv_rows)
                    except Exception:                        # noqa: BLE001
                        ...
                attempts.append(('csv', csv_rows))
        for source, ticks in attempts:
            result = _vp.build_tick_volume_profile(
                ticks, from_ts, to_ts, bins, percent)
            if result:
                self.push({**base, 'ok': True, 'result': result,
                           'source': source})
                return
        # O7 低周期 K 线兜底（无逐笔时近似分布）✓
        if data.get('use_bars_fallback', True) is not False:
            bars = self._volume_profile_fallback_bars(symbol)
            result = _vp.build_bar_volume_profile(
                bars, from_ts, to_ts, bins, percent)
            if result:
                self.push({**base, 'ok': True, 'result': result,
                           'source': 'bars'})
                return
        self.push({**base, 'ok': False, 'result': None,
                   'source': '', 'reason': '区间内没有逐笔数据'})

    def _volume_profile_fallback_bars(self, symbol: str) -> list[dict]:
        """B9 低周期 K 线多级兜底：优先最小周期缓存帧，其次 1m / 5m ✓"""
        from . import protocol as _proto
        symbol = str(symbol or '')
        records: list[tuple[int, object]] = []
        try:
            info = (self.tabs or {}).get(symbol) or {}
            record = info.get('_last_frame')
            if isinstance(record, tuple) and len(record) >= 3:
                records.append((int(record[1] or 0), record[2]))
            for cell_record in (info.get('_cell_frames') or {}).values():
                if isinstance(cell_record, tuple) and len(cell_record) >= 3:
                    records.append((int(cell_record[1] or 0),
                                    cell_record[2]))
        except Exception:                                        # noqa: B001
            ...
        records.sort(key=lambda item: item[0] if item[0] > 0 else 10 ** 9)
        for _cycle, frame in records:
            try:
                if hasattr(frame, 'to_dict') or isinstance(frame, (list, tuple)):
                    bars = _proto.bars_from_frame(frame)
                    if bars:
                        return list(bars)
            except Exception:                                    # noqa: BLE001
                continue
        try:
            feed = getattr(self, 'feed', None)
            if feed is not None and hasattr(feed, 'klines'):
                for cycle in (60, 300, 900):
                    frame = feed.klines(symbol, cycle, 300)
                    if frame is not None:
                        bars = list(_proto.bars_from_frame(frame) or [])
                        if bars:
                            return bars
        except Exception:                                        # noqa: BLE001
            ...
        return []

    def _import_ticks_csv(self, data: dict) -> None:
        """O7 导入 CSV 逐笔到按天落盘的 TickStore ✓"""
        from . import volume_profile as _vp
        symbol = str(data.get('symbol') or '')
        csv_text = str(data.get('csv') or '')
        csv_path = str(data.get('csv_path') or data.get('path') or '')
        base = {'type': 'orderflow_import', 'symbol': symbol}
        if not csv_text and csv_path:
            try:
                with open(csv_path, 'r', encoding='utf-8-sig') as handle:
                    csv_text = handle.read()
            except OSError as error:
                self.push({**base, 'ok': False, 'parsed': 0, 'stored': 0,
                           'reason': f'读取失败：{error}'})
                self.push(_protocol.patch_toast(
                    f'逐笔 CSV 读取失败：{error}', 'warning'))
                return
        rows = _vp.parse_tick_csv(csv_text)
        if not symbol or not rows:
            reason = '缺少合约' if not symbol else '没有有效的逐笔行'
            self.push({**base, 'ok': False, 'parsed': len(rows),
                       'stored': 0, 'reason': reason})
            self.push(_protocol.patch_toast(
                f'逐笔 CSV 导入失败：{reason}', 'warning'))
            return
        stored = self.tick_recorder_view().store.append(symbol, rows)
        self.push({**base, 'ok': True, 'parsed': len(rows),
                   'stored': stored})
        self.push_log(
            f'已导入逐笔 CSV：{symbol} 解析 {len(rows)} 条，写入 {stored} 条',
            'success')
        self.push(_protocol.patch_toast(
            f'已导入逐笔 CSV：{stored} 条', 'success',
            detail=f'{symbol} · 解析 {len(rows)} 条'))

    def _on_footprint(self, payload=None) -> None:
        """Footprint 数据（实时逐笔 / 本地按天落盘回读）✓"""
        data = payload or {}
        action = str(data.get('action') or 'get').lower()
        if action == 'volume_profile':
            self._volume_profile_intrabar(data)
            return
        if action == 'import_ticks':
            self._import_ticks_csv(data)
            return
        if action == 'days':
            symbol = str(data.get('symbol') or '')
            store = self.tick_recorder_view().store
            days = store.days(symbol)
            self.push({'type': 'orderflow_ticks', 'symbol': symbol,
                       'days': days, 'items': [], 'count': 0})
            return
        try:
            bars, meta, symbol, cell, cycle = self._footprint_result(data)
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'Footprint 计算失败：{error!r}', 'warning')
            self.push(_protocol.patch_toast(
                f'Footprint 计算失败：{error}', 'warning'))
            return
        self.push({'type': 'footprint', 'symbol': symbol, 'cell': cell,
                   'cycle': cycle, 'bars': bars, 'meta': meta})
        if action == 'get' and not bars and data.get('notify'):
            self.push(_protocol.patch_toast(meta.get('reason') or
                                            '没有逐笔数据', 'info'))

    def _on_orderflow_record(self, payload=None) -> None:
        """逐笔 / 盘口按天录制（start / stop / status / query / days）✓"""
        data = payload or {}
        action = str(data.get('action') or 'status').lower()
        recorder = self.tick_recorder_view()
        if action == 'start':
            symbols = data.get('symbols') or []
            if isinstance(symbols, str):
                symbols = [item.strip() for item in
                           symbols.replace('，', ',').split(',') if item.strip()]
            if not symbols:
                symbols = list((self.tabs or {}).keys())[:50]
            status = recorder.start(symbols)
            self.push({'type': 'orderflow_record', **status})
            self.push_log(
                f'开始录制逐笔 {status.get("symbols", 0)} 个合约 → '
                f'{status.get("folder", "")}', 'success')
            self.push(_protocol.patch_toast(
                '逐笔录制已开始', 'success',
                detail=str(status.get('folder') or '')))
            return
        if action == 'stop':
            status = recorder.stop()
            self.push({'type': 'orderflow_record', **status})
            self.push_log(f'逐笔录制已停止：{status.get("rows", 0)} 条 → '
                          f'{status.get("folder", "")}', 'info')
            self.push(_protocol.patch_toast('逐笔录制已停止', 'info',
                                           detail=str(status.get('rows', 0))))
            return
        if action in ('query', 'days'):
            symbol = str(data.get('symbol') or '') or next(
                iter(self.tabs or {}), '')
            store = recorder.store
            if action == 'days':
                self.push({'type': 'orderflow_ticks', 'symbol': symbol,
                           'days': store.days(symbol), 'items': [], 'count': 0})
                return
            rows = store.query(
                symbol, str(data.get('day') or ''),
                start=int(data.get('start') or 0),
                end=int(data.get('end') or 0),
                limit=int(data.get('limit') or 0))
            self.push({'type': 'orderflow_ticks', 'symbol': symbol,
                       'day': str(data.get('day') or ''),
                       'items': rows, 'count': len(rows)})
            return
        status = recorder.status()
        status['store'] = recorder.store.status()
        self.push({'type': 'orderflow_record', **status})

    COMMANDS: ClassVar[dict[str, str]] = {
        'open_chart': '_on_open_chart',
        'close_chart': '_on_close_chart',
        'cancel_chart_load': '_on_cancel_chart_load',
        'market_sources': '_on_market_sources',
        'reconnect_source': '_on_reconnect_source',
        'set_cycle': '_on_set_cycle',
        'compare_load': '_on_compare_load',
        'compare_remove': '_on_compare_remove',
        'research_layer': '_on_research_layer',
        'orderflow_record': '_on_orderflow_record',
        'footprint': '_on_footprint',
    }

    def _register_derived_periods(self, runner, name: str, frames=None) -> list[str]:
        """把策略里 `resample()` 出来的**多周期 K 线**注册成"虚拟数据" ✓

        用户 2026-11-26：desk 本地图表加载多周期策略时，5 分钟那条 K 线没有
        CSV → 以前它**根本没有格子**（只有它的 RSI 跑到主图副图上 ✗）。
        现在：

        1. 给派生周期起一个虚拟数据名 ``<源CSV>#<周期>``（如
           ``DCE_l2701_60#300``）→ `LocalStore.register_frame()` 存起来
           （`frame/bars/info` 都能读到 ✓）；
        2. `runner.dataset_alias[plot_id] = 虚拟名` → `collect()` 会把这条
           K 线**自己的指标**分到虚拟名那一组；
        3. 返回虚拟名列表，调用方据此把 desk 切成**左右多布局**（一格一条 K 线）。

        真实 CSV 的多周期（`get_kline('x_300')`，`isresample=False`）不在这里
        处理 —— 它本身就是一份本地数据、已经是一个格子 ✓
        """
        strategy = getattr(runner, 'strategy', None)
        if strategy is None:
            return []
        klines = list((getattr(strategy, '_btklinedataset', {}) or {}).values())
        if len(klines) < 2:
            return []
        store = self.local_store()
        try:
            loaded = {str(item[0]) for item in (frames or [])
                      if isinstance(item, (list, tuple)) and item}
        except Exception:                                        # noqa: BLE001
            loaded = set()
        aliases: list[str] = []
        for kline in klines:
            try:
                plot_id = int(getattr(kline, 'plot_id', 0) or 0)
                cycle = int(getattr(kline, 'cycle', 0) or 0)
            except (TypeError, ValueError):
                continue
            if not bool(getattr(kline, 'isresample', False)):
                continue                      # 真实 CSV：它自己就是一个格子 ✓
            base = ''
            try:
                base = str(runner.source_of(plot_id) or '')
            except Exception:                                    # noqa: BLE001
                base = ''
            if not base:
                base = str(name or '')
            alias = f'{base}#{cycle}'
            frame = getattr(kline, 'pandas_object', None)
            if frame is None or getattr(frame, 'empty', True):
                continue
            frame = frame.copy().reset_index(drop=True)
            # KLine → 本地数据的列（`LocalStore` / 前端都按这套列读 ✓）
            try:
                base_frame = store.frame(base) if base in loaded else None
            except Exception:                                    # noqa: BLE001
                base_frame = None
            symbol = str(getattr(kline, 'symbol', '') or '')
            if not symbol or symbol.lower() == 'symbol':
                # 兜底：用源 CSV 的合约名（策略帧注入时 symbol 可能只是占位 ✓）
                try:
                    symbol = str(base_frame['symbol'].iloc[0]) if                         base_frame is not None else base
                except Exception:                            # noqa: BLE001
                    symbol = base
            info = {'symbol': symbol, 'duration': cycle}
            if base_frame is not None:
                for column in ('price_tick', 'volume_multiple'):
                    try:
                        info[column] = base_frame[column].iloc[0]
                    except Exception:                            # noqa: BLE001
                        continue
            for column, value in info.items():
                if column not in frame.columns:
                    frame[column] = value
            store.register_frame(alias, frame)
            try:
                runner.dataset_alias = {
                    **(getattr(runner, 'dataset_alias', None) or {}),
                    plot_id: alias,
                }
            except Exception:                                    # noqa: BLE001
                ...
            aliases.append(alias)
            self.push_log(
                f'多周期 {cycle} 秒（{getattr(kline, "symbol", "")}）→ '
                f'虚拟数据 {alias}（{len(frame)} 根）', 'info')
        return aliases

    def _build_frame_request(self, key: str, frame, base_args,
                             force_full: bool = False):
        """构造 worker 请求参数：整帧 / 尾部增量 / 帧未变 ✓

        返回 `(args, new_state)`；调用成功后把 `new_state` 写回父进程缓存。
        """
        from .worker import encode_frame
        args = dict(base_args or {})
        args['frame_key'] = key
        for field in ('frame', 'frame_tail', 'frame_base',
                      'frame_base_rows', 'frame_unchanged'):
            args.pop(field, None)
        if frame is None:
            args['frame'] = None
            return args, None
        bounds = self._frame_send_bounds(frame)
        if bounds is None:
            args['frame'] = encode_frame(frame)
            return args, None
        (length, first_v, last_v, columns, last_row_sig,
         prev_row_sig) = bounds
        sig = json.dumps(
            [int(length), int(first_v), int(last_v), list(columns),
             last_row_sig, prev_row_sig],
            ensure_ascii=False)
        args['frame_sig'] = sig
        new_state = {
            'sig': sig, 'length': int(length), 'first': int(first_v),
            'last': int(last_v), 'columns': columns,
            'row': last_row_sig, 'prev': prev_row_sig,
        }
        disabled = str(os.environ.get('MINIBT_DESK_FRAME_DELTA')
                       or '').strip().lower() in self._FRAME_DELTA_DISABLED_VALUES
        state = self._frame_send_state.get(key)
        use_delta = bool(
            not force_full and not disabled and state is not None
            and first_v > 0 and last_v >= 0
            and tuple(state.get('columns') or ()) == columns
            and int(state.get('first') or 0) == int(first_v)
            and int(state.get('last') or 0) <= int(last_v)
            # 倒数第二行也必须一致：周期切换/历史整段替换时首尾可能
            # 相同但中间密度已变 → 不能只发尾部增量 ✗
            and str(state.get('prev') or '') == prev_row_sig
            and length >= int(state.get('length') or 0) > 0)
        if use_delta:
            args['frame_base'] = str(state.get('sig') or '')
            if (sig == state.get('sig')
                    and length == int(state.get('length') or 0)):
                args['frame_unchanged'] = True
            else:
                base_rows = max(0, int(state.get('length') or 0) - 1)
                try:
                    tail = frame.iloc[base_rows:].reset_index(drop=True)
                except Exception:                                # noqa: BLE001
                    tail = frame.iloc[base_rows:]
                args['frame_base_rows'] = int(base_rows)
                args['frame_tail'] = encode_frame(tail)
            return args, new_state
        args['frame'] = self._encoded_frame(key, frame, sig)
        return args, new_state

    def set_cycle(self, symbol: str = '', cycle=300, cell: int = 0) -> dict[str, Any]:
        """换周期（**校验过再动手**；工具 / 预警 / 脚本都走这里 ✓）

        * 周期不在支持清单里 → 直接回错误（**不改** tab 状态、不清图 ✗）；
        * 首拍取不到 K 线（天勤新周期的历史还在下载）→ **先接受**这个周期，
          图不动，刷新节拍拿到数据后自动全量上图（超过
          `CYCLE_WARMUP_SECONDS` 还没数据 → 退回原周期 + 提示 ✓）；
        * 成功 → 回 `{ok, cycle, label, bars}`，前端照旧收 `kline` 补丁 ✓
        """
        raw = cycle
        value = self.normalize_cycle(cycle)
        if not value:
            return {'ok': False, 'error': f'不支持的周期：{raw!r}',
                    'supported': list(self.CYCLES_SUPPORTED),
                    'hint': '周期单位是**秒**：5 分钟 = 300；也可以写 "5m" / '
                            '"5分钟" / "1h"'}
        symbol = self._resolve_tab_symbol(
            str(symbol or '')) or str(symbol or '')
        try:
            cell = max(0, int(cell or 0))
        except (TypeError, ValueError):
            cell = 0
        self._cycle_error = ''
        applied = self._on_set_cycle({'symbol': symbol, 'cycle': value,
                                      'cell': cell})
        if applied is False:
            reason = str(getattr(self, '_cycle_error', '') or '')
            if reason:
                result = {'ok': False, 'symbol': symbol, 'cycle': value,
                          'error': reason}
                if '不支持的周期' in reason:
                    result['supported'] = list(self.CYCLES_SUPPORTED)
                    result['hint'] = (
                        '周期单位是**秒**：5 分钟 = 300；天勤日线以内支持任意秒 '
                        '（如 17 / 3400）；也可以写 "5m" / "5分钟" / "1h"')
                return result
            return {'ok': False, 'symbol': symbol, 'cycle': value,
                    'error': f'{self.cycle_label(value)} 这个周期暂时切不过去'
                             '（行情未就绪 / 该周期没有数据），原周期保持不变',
                    'hint': '确认行情已连接；本地图表的数据集周期是固定的，'
                            '换周期请用实时图表'}
        label = self.cycle_label(value)
        return {'ok': True, 'symbol': symbol, 'cycle': value,
                'label': label, 'cell': cell,
                'hint': f'已切到 {label}（周期单位是秒，5 分钟 = 300 ✓）'}

    def _push_cell_bars(self, symbol: str, info: dict,
                        frame_cache: dict | None = None,
                        page: str = '') -> None:
        """多格：给第 2..N 格推各自的 K 线 + **持仓线 / 挂单线** ✓

        以前只推 K 线 → 多布局里只有第 1 格有持仓线 / 挂单线（用户实测 ✗）。
        持仓 / 挂单每次都查 tqsdk（本地缓存，很便宜），但**节流到 1 秒**，
        避免每 0.5 秒把两三格的账户数据全推一遍。

        ``frame_cache``：同一拍内多格共享 frame（9 格同合约时不重复取数 /
        转换；key = `(id(feed), symbol, cycle)`）✓

        ``page``：第 55 轮，页签 id（`chart:X` / `chart:X~2`）；每页补齐补丁的
        `page` 标签，避免第 2 页多格数据被前端当成规范页广播 / 丢弃 ✓
        """
        page_key = str(page or f'chart:{symbol}')
        layout_all = info.get('layout') or {}
        symbols = layout_all.get('symbols') or []
        cycle = int(info.get('cycle') or 60)
        # ★ 每格自己的周期（没有就回退到页面周期 ✓）
        cycles = [int(item or 0) for item in (layout_all.get('cycles') or [])]
        now = time.monotonic()
        push_trade = (now - float(getattr(self, '_cell_trade_at', 0.0))) >= 1.0
        if push_trade:
            self._cell_trade_at = now
        # ★ 每格「K 线有没有变」的指纹 + 指标节流（收盘后数据不变 → 什么都不做 ✓）
        state = info.setdefault('_cell_state', {})
        ind_at = info.setdefault('_cell_ind_at', {})
        ind_dirty = info.setdefault('_cell_ind_dirty', {})
        ind_interval = self._chart_update_interval_ms() / 1000.0
        layout_cells = (info.get('layout') or {}).get('cells') or []
        cell_versions = info.setdefault('_cell_feed_ver', {})
        cell_cheap = info.setdefault('_cell_cheap_state', {})
        cell_checked = info.setdefault('_cell_checked_at', {})
        frames = frame_cache if isinstance(frame_cache, dict) else {}
        length = self.tab_length(info)
        cheap_cache: dict = {}
        sig_cache: dict = {}
        indicator_cache: dict = {}
        bars_cache: dict = {}
        tail_cache: dict = {}
        cell_ind_keys = info.setdefault('_cell_ind_key', {})
        info.pop('_cell_prefetch_memo', None)
        pushed_indices: set = set()
        expected_indices = {
            index for index in range(1, len(symbols))
            if index < len(layout_cells)
            and ((layout_cells[index] or {}).get('indicators') or [])}
        # ★ 两阶段：先把格 2..N 的 K 线全部推出去（不等 worker），
        #   再批量预取指标并补推指标补丁 → 首屏蜡烛更早出现、主线程少卡 ✓
        jobs: list[dict] = []
        add_busy = info.get('_ind_add_busy')
        add_busy = add_busy if isinstance(add_busy, dict) else {}
        for index, cell_symbol in enumerate(symbols[1:], start=1):
            if add_busy.get(index):
                continue
            cell_cycle = (cycles[index] if index < len(cycles)
                          and cycles[index] else cycle)
            feed = pick_feed(self.feeds, cell_symbol) or self.current_feed()
            wait = info.get('_cycle_wait')
            wait_this_cell = (isinstance(wait, dict)
                              and int(wait.get('cell') or 0) == index)
            version_getter = getattr(feed, 'symbol_version', None)
            feed_version = (version_getter(cell_symbol)
                            if callable(version_getter)
                            else getattr(feed, 'update_version', None))
            ver_sig = ((str(cell_symbol), int(cell_cycle),
                        int(feed_version))
                       if feed_version is not None else None)
            checked_at = float(cell_checked.get(index) or 0.0)
            if (ver_sig is not None
                    and cell_versions.get(index) == ver_sig
                    and (index in state or index in cell_cheap)
                    and now - checked_at < 2.0
                    and not wait_this_cell
                    and not ind_dirty.get(index)):
                self._push_cell_trade(symbol, index, cell_symbol, feed,
                                      push_trade, page=page_key)
                continue
            cell_checked[index] = now
            cache_key = (id(feed), str(cell_symbol), int(cell_cycle))
            if cache_key in frames:
                frame = frames[cache_key]
            else:
                try:
                    frame = feed.klines(cell_symbol, cell_cycle,
                                        length) if feed is not None else None
                except Exception:                            # noqa: BLE001
                    frame = None
                if frame is not None:
                    frames[cache_key] = frame
            # ★ 便宜尾部指纹：格 2..N 同一根 K 线内不重复全列扫描签名 ✓
            cheap = None
            cheap_key = (id(feed), str(cell_symbol), int(cell_cycle))
            if cheap_key in cheap_cache:
                cheap = cheap_cache[cheap_key]
            else:
                try:
                    if frame is not None and len(frame):
                        stamps = frame['datetime']
                        last_stamp = int(stamps.iloc[-1])
                        last_close = float(frame['close'].iloc[-1])
                        # ★ 占位表（时间 0 / NaN）不算有效尾巴，不能拿它跳过取数
                        if last_stamp > 0 and last_close == last_close:
                            cheap = (
                                len(frame), int(stamps.iloc[0]),
                                last_stamp,
                                round(float(frame['open'].iloc[-1]), 6),
                                round(float(frame['high'].iloc[-1]), 6),
                                round(float(frame['low'].iloc[-1]), 6),
                                round(last_close, 6),
                                round(float(frame['volume'].iloc[-1]), 6),
                                str(cell_symbol), int(cell_cycle),
                            )
                except Exception:                                    # noqa: BLE001
                    cheap = None
                if cheap is not None:
                    cheap_cache[cheap_key] = cheap
            if (cheap is not None and cell_cheap.get(index) == cheap
                    and not wait_this_cell and not ind_dirty.get(index)):
                if ver_sig is not None:
                    cell_versions[index] = ver_sig
                self._push_cell_trade(symbol, index, cell_symbol, feed,
                                      push_trade, page=page_key)
                continue
            sig_key = id(frame)
            if sig_key not in sig_cache:
                sig_cache[sig_key] = _kline_signature(frame)
            count, first_time, last_time = sig_cache[sig_key]
            using_fallback = False
            if (not count and wait_this_cell):
                previous_cycle = int(wait.get('previous') or 0)
                if previous_cycle > 0 and previous_cycle != cell_cycle:
                    fallback_key = (id(feed), str(cell_symbol),
                                    int(previous_cycle))
                    if fallback_key in frames:
                        fallback = frames[fallback_key]
                    else:
                        try:
                            fallback = feed.klines(
                                cell_symbol, previous_cycle,
                                length) if feed is not None else None
                        except Exception:                    # noqa: BLE001
                            fallback = None
                        if fallback is not None:
                            frames[fallback_key] = fallback
                    fb_key = id(fallback)
                    if fb_key not in sig_cache:
                        sig_cache[fb_key] = _kline_signature(fallback)
                    f_count, f_first, f_last = sig_cache[fb_key]
                    if f_count:
                        frame = fallback
                        count, first_time, last_time = f_count, f_first, f_last
                        cell_cycle = previous_cycle
                        using_fallback = True
                        cheap = None
            if count and not using_fallback:
                # ★ 第 2..N 格的新周期数据到了 → 结束“等数据”状态 ✓
                self._watch_cycle_warmup(symbol, info, index, page=page_key)
            if frame is not None and not count:
                continue                    # 占位表（刚订阅 / 开盘前）→ 不推不转 ✓
            # ★ 占位表只有尾部 2 根有效 K 线（其余 NaN）→ 先等历史下完再推，
            #   避免格 2..N 切换合约后图瞬间变成 2 根 K 线 ✓
            if (count and _frame_looks_incomplete(frame, count)
                    and self._frame_incomplete_hold(info, index, frame)):
                continue
            # ★ v1.3.7-114：以前只看 close —— 影线（high/low）变化 / 只有成交量
            #   变化的那几拍**不推**，右格就比左格"慢半拍"（用户实测 ✗）。
            #   和格 1 的判定口径对齐（time + close + high + low ✓）
            key = self._cell_kline_key(
                frame, count, first_time, last_time)
            before = state.get(index)
            changed = before != key
            if ind_dirty.get(index):
                changed = True          # 后台指标结果回来了 → 补推该格指标
            full = False
            if changed:
                full = (before is None
                        or count != int(before[0])
                        or first_time != int(before[1]))
            record = (layout_cells[index]
                      if index < len(layout_cells) else {})
            selected = list((record or {}).get('indicators') or [])
            jobs.append({
                'index': index,
                'cell_symbol': cell_symbol,
                'cell_cycle': cell_cycle,
                'feed': feed,
                'frame': frame,
                'changed': changed,
                'full': full,
                'key': key,
                'before': before,
                'count': count,
                'first_time': first_time,
                'last_time': last_time,
                'using_fallback': using_fallback,
                'cheap': cheap,
                'ver_sig': ver_sig,
                'selected': selected,
                'force_ind': bool(ind_dirty.get(index)),
            })
        # ★ 先把所有 K 线补丁推出去，再同步预取指标（不阻塞 K 线首显）✓
        payload_bars_cache: dict = {}
        for job in jobs:
            if not job['changed']:
                continue
            index = job['index']
            cell_cycle = job['cell_cycle']
            frame = job['frame']
            full = bool(job['full'])
            # ★ 增量只转最后 2 根；同源多格共享同一帧只转一次 ✓
            if frame is not None:
                bars_key = (id(frame), bool(full))
                patch_bars = payload_bars_cache.get(bars_key)
                if patch_bars is None:
                    bars = bars_cache.get(bars_key)
                    if bars is None:
                        bars = _protocol.bars_from_frame(
                            frame, 0 if full else 2)
                        bars_cache[bars_key] = bars
                    patch_bars = bars if full else bars[-2:]
                    payload_bars_cache[bars_key] = patch_bars
            else:
                patch_bars = []
            if patch_bars:
                # ★ `symbol` 用**主 tab**（否则前端找不到 page）；`cell` 定格子 ✓
                # ★ 带 `cell` 的补丁属于**拥有这份布局的页**（规范页）
                #   不打标会被前端按合约广播 → 只有 1 格的第二页把
                #   `cell=1` 的数据画进自己的图上（"2 根游离 K 线" ✗）
                patch = _protocol.patch_kline(symbol, patch_bars, full)
                # ★ 共享只读 bars 引用：同款多格的 kline 补丁才能在 WS 层
                #   按 `cells=[...]` 合并（避免 9 格各塞一份完整 bars ✓）
                patch['bars'] = patch_bars
                self.push({**self._page_tag(page_key), **patch,
                           'cell': index, 'cycle': cell_cycle})
        prefetch = None
        try:
            prefetch = self._prefetch_cell_builtins(symbol, info, frames)
        except Exception:                                        # noqa: BLE001
            prefetch = None
        self._builtin_prefetch = prefetch
        try:
            from . import indicators as _ind_mod
            builtin_keys = _ind_mod.known_keys()
        except Exception:                                        # noqa: BLE001
            builtin_keys = set()
        try:
            for job in jobs:
                index = job['index']
                cell_symbol = job['cell_symbol']
                cell_cycle = job['cell_cycle']
                frame = job['frame']
                count = job['count']
                first_time = job['first_time']
                last_time = job['last_time']
                before = job['before']
                using_fallback = job['using_fallback']
                if job['changed']:
                    state[index] = job['key']
                    if count and frame is not None:
                        self._cache_kline_frame(
                            info, cell_symbol, cell_cycle, frame, cell=index)
                    selected = job['selected']
                    force_ind = job['force_ind']
                    if (selected and (force_ind
                            or now - float(ind_at.get(index) or 0.0)
                            >= ind_interval)):
                        ind_at[index] = now
                        ind_key = None
                        try:
                            ind_key = (
                                str(cell_symbol), int(cell_cycle),
                                json.dumps(selected, sort_keys=True,
                                           ensure_ascii=False, default=str))
                        except Exception:                    # noqa: BLE001
                            ind_key = None
                        tail_patch = None
                        if (ind_key is not None and not using_fallback
                                and not force_ind
                                and cell_ind_keys.get(index) == ind_key
                                # ★ 第 58 轮：按**这一格**是否有策略线判断，
                                #   不再用页面级 strategy / strategy_groups 一刀切；
                                #   第 2 页策略只在 cell0 时 cell1 仍可 tail 增量 ✓
                                and not self._cell_has_strategy(
                                    info, index, cell_symbol, symbol)
                                and not bool((info.get('_cell_pending')
                                              or {}).get(index))
                                and selected and all(
                                    str(item.get('key') or '').upper()
                                    in builtin_keys for item in selected)):
                            tail_rows = self._cell_indicator_tail_rows(
                                info, index, count, first_time, before)
                            if tail_rows:
                                tail_patch = self._cell_indicator_tail(
                                    symbol, info, index, cell_symbol, selected,
                                    frame, cell_cycle, tail_rows, tail_cache,
                                    page=page_key)
                        if tail_patch is not None:
                            if not using_fallback:
                                ind_dirty.pop(index, None)
                            self.push(tail_patch)
                        else:
                            cached_ind = (indicator_cache.get(ind_key)
                                          if ind_key is not None else None)
                            if cached_ind is not None:
                                cell_payload = dict(cached_ind)
                                cell_payload['cell'] = index
                                info.setdefault('_cell_items', {})[index] = list(
                                    cell_payload.get('items') or [])
                                info.setdefault('_cell_pending', {})[index] = bool(
                                    cell_payload.get('pending'))
                            else:
                                cell_payload = self._cell_indicator_payload(
                                    symbol, info, index, cell_symbol, selected,
                                    frame=frame, thrift=True, page=page_key)
                                if (ind_key is not None
                                        and not cell_payload.get('pending')
                                        and not str(cell_payload.get('strategy')
                                                    or '')):
                                    indicator_cache[ind_key] = dict(
                                        cell_payload)
                            # ★ 完整库指标后台还在算 → **不推缺项的 pending 快照**；
                            #   否则每拍都「删掉旧 MACD 副图 → 后台算完再加回来」→
                            #   一闪一闪（用户 2026-12-16 实测 PP2701 格 2 MACD ✓）
                            if not cell_payload.get('pending'):
                                # 切换到新周期的真实帧后才清 dirty；fallback 旧周期
                                # 仍保留，等新周期数据到达必须强制重算指标 ✓
                                if not using_fallback:
                                    ind_dirty.pop(index, None)
                                self._push_cell_indicator(info, index,
                                                          cell_payload)
                                pushed_indices.add(index)
                                if ind_key is not None:
                                    cell_ind_keys[index] = ind_key
                cheap = job['cheap']
                if cheap is not None and not using_fallback:
                    cell_cheap[index] = cheap
                ver_sig = job['ver_sig']
                if (ver_sig is not None and count and frame is not None
                        and not using_fallback):
                    cell_versions[index] = ver_sig
                self._push_cell_trade(symbol, index, cell_symbol,
                                      job['feed'], push_trade, page=page_key)
        finally:
            self._builtin_prefetch = None
        if expected_indices <= pushed_indices:
            # ★ 交接给紧随其后的 `_push_cell_indicators`：复用预取结果 /
            #   帧，同页时跳过一次重复的 1MB 指标补丁 ✓
            try:
                info['_cell_prefetch_memo'] = {
                    'info_id': id(info),
                    'layout_id': id(info.get('layout')),
                    'layout_sig': self._cell_layout_sig(info),
                    'time': time.monotonic(),
                    'state': dict(info.get('_cell_state') or {}),
                    'indices': tuple(sorted(pushed_indices)),
                    'prefetch': prefetch,
                    'frames': dict(frames),
                }
            except Exception:                                        # noqa: BLE001
                info.pop('_cell_prefetch_memo', None)


    def _replay_indicator_items(self, symbol: str, frame, info=None,
                                page: str = '', cycle=None) -> list:
        """回放用的指标线（**全部同步算好** ✓）

        顺序：策略的线 → 内置 → 个人 → 完整库。完整库平时走后台线程，
        它的补丁带不回放需要的「整段」数据，所以这里直接同步算一次 ✓

        ★ 第 71 轮：同合约多页回放按**该页** info（策略线 / 指标 / 周期）
        计算，cell0 用实际格合约 `symbol`；以前只读规范页 → 第 2 页回放出
        规范页策略线、第 3 页单格回放拿页签主合约算指标 ✗
        """
        from . import indicator_catalog as _cat
        from . import indicators as _ind
        from .app import _attach_indicator_params

        info = info if isinstance(info, dict) else (self.tabs.get(symbol) or {})
        calc_cycle = int(cycle or info.get('cycle') or 60)
        owner = str(page or f'chart:{symbol}')
        items: list = list(info.get('strategy_items') or [])
        try:
            for record in self._realtime_overlay_records(symbol, owner):
                items.extend(self._overlay_lines_for(record, symbol, symbol))
        except Exception:                                    # noqa: BLE001
            ...
        selected = info.get('indicators') or []
        if frame is None or len(frame) == 0:
            return items
        limit = max(600, len(frame))
        known = _ind.known_keys()
        builtin = [item for item in selected
                   if str(item.get('key') or '').upper() in known]
        personal = [item for item in selected
                    if str(item.get('key') or '').startswith('pi:')]
        custom = [item for item in selected
                  if str(item.get('key') or '').upper() not in known
                  and not str(item.get('key') or '').startswith('pi:')]
        replay_frame_key = f'replay:{symbol}'
        try:
            payload = self._compute_builtin(
                symbol, frame, builtin, limit=limit,
                frame_key=replay_frame_key,
                owner=owner,
                cycle=calc_cycle)
            items.extend(payload.get('items') or [])
        except Exception as error:                               # noqa: BLE001
            print(f'[desk] 回放内置指标失败: {error!r}')
        items.extend(self._compute_personal(
            frame, personal, frame_key=replay_frame_key,
            symbol=symbol, cycle=calc_cycle))
        if custom:
            try:
                extra = self._catalog_compute_shared(
                    frame, custom, symbol=symbol,
                    cycle=calc_cycle,
                    owner=owner, limit=limit)
                holder = {'items': extra}
                _attach_indicator_params(holder, custom)
                items.extend(holder['items'])
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 回放完整库指标失败: {error!r}')
        _attach_indicator_params({'items': items}, selected)
        return items

    def _push_cell0_bars(self, symbol: str, info: dict,
                         replace: bool = True) -> bool:
        """立刻把**格 1**的 K 线推上去（全量替换）✓

        什么时候需要"立刻"：换合约 / 应用布局 / 切周期 —— 这些操作里
        第 1 格显示的合约变了，但 `_refresh_tabs` 的下一拍要 0.5 秒后，
        以前旧合约的蜡烛会**留在图上**（用户实测 2026-11-16 ✗）。
        返回是否真的推了。
        """
        layout_symbols = [str(item or '') for item in
                          ((info.get('layout') or {}).get('symbols') or [])]
        cell0 = layout_symbols[0] if layout_symbols else symbol
        feed = (pick_feed(self.feeds, cell0) or info.get('feed')
                or self.current_feed())
        if feed is None or not cell0:
            return False
        cycle = int(info.get('cycle') or 60)
        try:
            frame = feed.klines(cell0, cycle, self.tab_length(info))
        except Exception:                                    # noqa: BLE001
            return False
        bars = _protocol.bars_from_frame(frame)
        if not bars:
            return False
        self._note_kline_state(info, bars, len(frame) if frame is not None
                               else 0)
        if frame is not None:
            self._cache_kline_frame(info, cell0, cycle, frame)
        payload = _protocol.patch_kline(symbol, bars, replace=replace)
        if cell0 != symbol:
            payload['cell'] = 0
        self.push(payload)
        return True

    @classmethod
    def normalize_cycle(cls, value) -> int:
        """把用户/模型给的周期**统一成秒**（认不出来 → 0 ✓）

        用户 2026-11-08 实测：说「5 分钟」→ 模型传 `cycle: 5` →
        当成 **5 秒** 去订阅天勤 → 天勤不支持 → 返回空 K 线 →
        图表被 `reset` 清空，看起来就是"没能切换" ✗。
        现在认 `300` / `'300'` / `'300s'` / `'5m'` / `'5分'` / `'5分钟'` /
        `'1h'` / `'1d'` / `'1w'`，且**不在支持清单里的一律拒绝**（不改状态 ✓）。
        """
        text = str(value if value is not None else '').strip().lower()
        if not text:
            return 0
        text = text.replace('分钟', 'm').replace('分', 'm')
        text = text.replace('小时', 'h').replace('时', 'h')
        text = text.replace('秒', 's').replace('天', 'd').replace('日', 'd')
        text = text.replace('周', 'w')
        units = {'s': 1, 'm': 60, 'h': 3600, 'd': 86400, 'w': 604800}
        number = text
        scale = 1
        if text and text[-1] in units:
            number, scale = text[:-1], units[text[-1]]
        try:
            cycle = int(round(float(number) * scale))
        except (TypeError, ValueError):
            return 0
        # ★ 天勤日线以内支持任意整数秒（如 17 / 120 / 3400）；
        #   具体行情源是否支持由 `_on_set_cycle` 按 feed 再校验 ✓
        return max(0, cycle)

    def chart_lengths(self) -> tuple:
        """`(history, data_length)` —— 设置页「图表配置」的两个根数 ✓

        * ``history``：最多加载多少根（往左能翻多远）
        * ``data_length``：初始显示多少根（右侧偏移）
        """
        from . import user_prefs as _prefs
        values = _prefs.settings()

        def _num(key: str, default: int) -> int:
            try:
                return max(100, min(30000, int(values.get(key) or default)))
            except (TypeError, ValueError):
                return default

        # ★ 默认：首屏 1,000 根，历史可向左分段加载到 2,000 根 ✓
        #   （数据长度对内存 / 加载速度始终有影响，默认设短一点；
        #     用户仍可在「设置 → 图表配置」改到最高 30,000 根 ✓）
        history = _num('chart_history', 2000)
        data_length = _num('chart_data_length', 1000)
        return history, min(data_length, history)


    @classmethod
    def _tip_params(cls, params) -> str:
        """`{'length': 14, ...}` → `(14, 14, 100, rma, 1, 0)` ✓

        指标参数可能十几个（`tv:AdaptiveTrendTrail` 有 16 个）→ 最多列 6 个，
        后面用 `…` 收尾，卡片才不会被撑成一行代码。
        """
        if not isinstance(params, dict) or not params:
            return ''
        values: list[str] = []
        for value in params.values():
            text = cls._tip_value(value)
            if text == '':
                continue
            values.append(text)
        if not values:
            return ''
        extra = len(values) - 6
        head = values[:6]
        joined = ', '.join(head)
        return f'({joined}{f", …+{extra}" if extra > 0 else ""})'


    def _window_klines(self, feed, symbol: str, cycle: int, length: int,
                       *, owner: str, window: str = 'latest',
                       replace_name: str = '', ttl: float | None = None,
                       loader=None):
        """通过共享窗口取 K 线；同一 (symbol, cycle, window) 复用同一份 ✓

        ★ 实时 ``latest`` 窗口默认每 0.25s 刷新（节拍 0.5s → 下一拍重新取数）；
          旧实现把首帧永久缓存：空帧 / 需重建的 DataFrame 会让主图格永远空白。
          历史（hist）与本地在线静态（local-online）仍长期复用 ✓
        """
        if feed is None:
            return None
        key_window = f'{window}:{int(length)}'
        if ttl is None:
            ttl = 0.25 if window == 'latest' else None
        frame, _info = self.feed_windows().acquire(
            owner, symbol, int(cycle or 60), key_window,
            # ★ 调用方可以自带 loader（例如在线静态取数要**等占位表填好** ✓）
            loader if callable(loader) else (
                lambda: feed.klines(symbol, int(cycle or 60), int(length))),
            replace_name=replace_name, ttl=ttl)
        return frame

    def _pages_of(self, symbol: str = '') -> list:
        """这个合约当前有**哪些页**（规范页 `chart:X` + `~2`…）✓

        用途：行情补丁按合约广播，但**指标 / 策略**补丁要按页各推一份 ——
        否则同合约的两页会互相盖住策略（用户 2026-11-20 ✗）
        """
        symbol = str(symbol or '')
        if not symbol:
            return []
        canonical = f'chart:{symbol}'
        pages = [canonical]
        for page in (getattr(self, '_page_infos', {}) or {}):
            if str(page) == canonical:
                continue
            if self._page_symbol(str(page)) == symbol:
                pages.append(str(page))
        return pages


    def _page_symbol(self, page: str) -> str:
        """页签 id → 合约（`chart:SHFE.ag2612` / `…~2` → `SHFE.ag2612`）✓

        ★ `~N` 是**同一合约开多页**时前端加的序号（`chart:X~2`）——
        它属于"页"，不属于合约，所以这里必须剥掉 ✓
        """
        text = str(page or '')
        if text.startswith('chart:'):
            symbol = text[len('chart:'):]
            base, _, seq = symbol.rpartition('~')
            if base and seq.isdigit():
                return base
            return symbol
        if text.startswith('local:'):
            return text[len('local:'):]
        return text


    def _resolve_tab_symbol(self, symbol: str) -> str:
        """多布局格子合约 → 它所属的 tab key（前端多格删指标传的是格子合约）✓"""
        text = str(symbol or '')
        if not text or text in self.tabs:
            return text
        for tab, info in list(self.tabs.items()):
            layout = dict((info or {}).get('layout') or {})
            names = [str(item or '') for item in
                     (layout.get('symbols') or [])]
            for cell in (layout.get('cells') or []):
                if isinstance(cell, dict) and cell.get('symbol'):
                    names.append(str(cell.get('symbol')))
            if text in names:
                return str(tab)
        # ★ 第 57 轮：第 2 页（`_page_infos`）的布局里也可能有独有格合约
        #   （例如第 2 页 cell1 = 另一合约 + 恢复指标 / 删指标）→ 也要能归到
        #   规范页 tab，否则 `tabs.setdefault(格子合约)` 会建出幽灵 tab ✗
        pages = getattr(self, '_page_infos', None) or {}
        for page, info in list(pages.items()):
            if not isinstance(info, dict):
                continue
            layout = dict(info.get('layout') or {})
            names = [str(item or '') for item in
                     (layout.get('symbols') or [])]
            for cell in (layout.get('cells') or []):
                if isinstance(cell, dict) and cell.get('symbol'):
                    names.append(str(cell.get('symbol')))
            if text in names:
                owner = self._page_symbol(str(page))
                if owner and owner in self.tabs:
                    return owner
        return text

    def _page_of_symbol(self, symbol: str) -> str:
        """这个合约属于哪个页签（多布局的其它格 / 单图都要认 ✓）"""
        symbol = str(symbol or '')
        if not symbol:
            return str(next(iter(self.tabs), ''))
        if symbol in self.tabs:
            return symbol
        for tab, info in list(self.tabs.items()):
            symbols = [str(item or '')
                       for item in ((info.get('layout') or {}).get('symbols')
                                    or [])]
            if symbol in symbols:
                return tab
        return symbol

    def _page_exists(self, page: str, symbol: str = '') -> bool:
        """页签 id 是否已存在（⚠ 规范页 `chart:X` 存在 `tabs[symbol]`，不在
        `_page_infos` 里 —— 这是 `_page_info()` 的约定 ✓）"""
        page = str(page or '')
        if not page:
            return False
        if symbol and page == f'chart:{symbol}':
            return str(symbol) in (getattr(self, 'tabs', {}) or {})
        return page in (getattr(self, '_page_infos', {}) or {})


    def _forget_page(self, page: str = '') -> None:
        """关页 / 换合约时清掉页级状态（否则再开同 id 会继承旧策略 ✗）"""
        page = str(page or '')
        if not page:
            return
        store = getattr(self, '_page_infos', None)
        if isinstance(store, dict):
            store.pop(page, None)


    def _chart_visible(self) -> bool:
        """看盘图表是否可见（右侧自选 / 迷你走势也要跟着刷新 ✓）"""
        state = getattr(self, 'ui_state', None) or {}
        if not state:
            return False
        if state.get('chart'):
            return True
        page = str(state.get('page') or '')
        return page.startswith('chart:')

