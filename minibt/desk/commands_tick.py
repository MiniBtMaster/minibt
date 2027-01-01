# -*- coding: utf-8 -*-
"""行情刷新 / tick / 盘口队列命令（P2-1 从 app.py 拆出的内部域 mixin）。"""
from __future__ import annotations

import json
import os
import threading

import time
from typing import Any

from . import protocol as _protocol
from . import symbols as _symbols
from .app_helpers import (
    TICK_MS, TZ_HOURS, _PROCESS_START, _clock_of, _is_stock,
    _minibt_version, _num_local, _tick_side, _tick_side_by_pair,
    _watch_symbols, build_fingerprint)
from .feeds import pick_feed

__all__ = ['TickCommands']


class TickCommands:
    def tick(self) -> None:
        try:
            self._ensure_market_pump()
        except Exception:                                        # noqa: BLE001
            ...
        if getattr(self, '_closed', False):
            return
        now = time.monotonic()
        if now - self._tick_at < TICK_MS / 1000.0 * 0.9:
            return
        self._tick_at = now
        started = time.perf_counter()
        slowest = ['', 0.0]

        def step(name, fn):
            """跑一步并记耗时（>0.4s 记一笔，总耗时 >1.2s 报警 ✓）"""
            self._tick_step = name          # 出错时能说出是哪一步 ✓
            before = time.perf_counter()
            fn()
            span = time.perf_counter() - before
            try:
                self._perf.record(f'tick.{name}', span)
            except Exception:                                    # noqa: BLE001
                ...
            if span > slowest[1]:
                slowest[0], slowest[1] = name, span
            # 「走势 spark」本来就低频（5 秒节流 + 结果缓存）→ 不报性能警告 ✓
            if span > 0.4 and name not in ('走势 spark',):
                self.push_log(f'[性能] {name} 耗时 {span:.2f}s', 'warning')

        # ★ 策略看门狗：线程卡死时强制解除忙状态，行情 / 风控必须恢复 ✓
        self._watch_strategy_jobs()
        # ★ 有后台策略正在计算 → 主线程**不碰 tqsdk**（行情泵 / 报价 / K 线）：
        #   tqsdk 不是线程安全的，跨线程会和后台任务抢锁（会卡死 ✗）
        busy = int(getattr(self, '_heavy_jobs', 0)) > 0
        # ★ v1.3.8-1：策略后台计算期间（`busy`）主线程**不碰 tqsdk**（线程安全），
        #   于是 `_refresh_tabs` 整段被跳过 —— 多布局右格的 K 线也就停在那几秒
        #   （用户实测：左格有策略 / 指标时，右格明显"慢半拍"✗）。
        #   这里至少把**暂停了多久**写进日志，用户看得到原因；算完补一条恢复记录 ✓
        if busy:
            if not self._heavy_since:
                self._heavy_since = now
        elif self._heavy_since:
            span = now - self._heavy_since
            if span >= 2.0:
                self.push_log(
                    f'策略后台计算 {span:.1f}s 期间图表暂停刷新（已自动恢复）'
                    '；多布局其它格会在这段时间内停更 ✓', 'info')
            self._heavy_since = 0.0
        try:
            # ★ 每一步都计时：卡顿时日志会写「[性能] 哪一步 多少秒」✓
            step('下发补丁', self.flush_outbox)
            step('策略结果', lambda: self._drain_strategy_results(_defer=True))
            step('内置指标结果', self._drain_builtin_results)
            if not busy:
                step('登录连接', self._run_connect)
                step('登录后刷新', self._run_after_connect)
                step('行情源重试', self._process_feed_retries)
                step('股票连接状态', self._drain_stock_link_state)
            step('合约结果', self._drain_rows_result)
            step('空合约重试', self._retry_empty_rows)
            if not busy:
                step('行情泵', self.pump)
                step('行情恢复补偿', self._process_feed_compensation)
            step('外部界面动作', self._run_ui_queue)
            step('策略延迟重试', self._run_strategy_retries)

            def maybe_reload() -> None:
                if self._reload_pending:
                    self._reload_pending = False
                    self.reload_rows()

            step('加载合约清单', maybe_reload)
            if not busy:
                # ★ 期货主力合约集合（商品搜索 / 键盘精灵 / 图表 M 标记）✓
                if hasattr(self, '_refresh_main_symbols_step'):
                    step('主力标记', self._refresh_main_symbols_step)
                # ★ P1-5：窗口隐藏 / 最小化 → 跳过报价 / 指标 / overlay 等
                #   高频刷新；行情泵仍运行，风险 / 账户 / 心跳照常 ✓
                hidden_ui = self._ui_hidden()
                if not hidden_ui:
                    if self._quotes_visible():
                        step('报价快照落盘', self._save_quote_cache_step)
                        step('可见行报价', self._refresh_visible)
                    if self._quotes_visible():
                        step('补小数位', self._fill_decimals_step)
                    step('全市场索引', self._index_step)

                    if self._quotes_visible() or self._chart_visible():
                        step('走势 spark', self._refresh_sparks)
                    if self._quotes_visible() or self._chart_visible():
                        step('首页刷新', self._refresh_home)
                    step('看盘 tab', self._refresh_tabs)
                    step('买卖盘（每格）', self._push_book_watch)
                    step('比较商品重试', self._poll_compare_pending)
                    step('比较商品刷新', self._refresh_compare_watch)
                step('暂存指标补丁', self._flush_deferred_indicator_pushes)
                step('只读叠加补丁', self._flush_deferred_overlay_pushes)
                step('策略格补丁', self._flush_deferred_strategy_cells)
            step('下单回执', self._poll_order_receipts)
            step('账户面板', self._refresh_docks)
            if not busy and self._alerts_tick_ready():
                step('价格预警', self.check_alerts)
            if not busy:
                step('持仓风险评估', self._check_position_risk)
                step('交易连接', self._check_login_state)
                step('策略实盘状态', self._check_strategy_errors)
                step('策略回撤', self._check_strategy_drawdown)
                step('资讯告警', self._watch_alerts)
            step('净值采样', self._sample_equity)
            step('每日汇总', self.maybe_daily_digest)
            step('工作台 / 定时任务', self._suite_tick)
            step('数据平台结果', self._drain_datahub_results)
            step('数据平台进度', self._datahub_progress_step)
            step('筛选器结果', self._drain_screener_results)
            step('筛选器进度', self._screener_progress_step)
            step('会话快照', self._session_step)
            total = time.perf_counter() - started
            try:
                self._perf.record('tick.total', total)
            except Exception:                                    # noqa: BLE001
                ...
            try:
                marks = getattr(self, '_boot_marks', None)
                if isinstance(marks, dict) and marks.get('first_tick_ms') is None:
                    marks['first_tick_ms'] = round(
                        (time.perf_counter() - _PROCESS_START) * 1000.0, 2)
                    marks['first_tick_cost_ms'] = round(total * 1000.0, 2)
            except Exception:                                    # noqa: BLE001
                ...
            if total > 1.2:
                # 界面卡顿排查：把最慢的一步写进运行日志 ✓
                self.push_log(
                    f'[性能] 这一拍共 {total:.2f}s，最慢：{slowest[0] or "?"} '
                    f'{slowest[1]:.2f}s', 'warning')
        except Exception as error:                               # noqa: BLE001
            where = getattr(self, '_tick_step', '') or '?'
            self.push_log(f'刷新失败（{where}）：{error!r}', 'error')
            self.push(_protocol.patch_toast(
                f'刷新失败（{where}）: {error!r}', 'error'))
            try:
                self._flush_deferred_indicator_pushes()
                self._flush_deferred_overlay_pushes()
                self._flush_deferred_strategy_cells()
            except Exception:                                    # noqa: BLE001
                ...


    def _alerts_tick_ready(self) -> bool:
        """首屏界面打开后才允许 tick 检查价格预警（避免启动阻塞）✓"""
        if not getattr(self, '_booted', False):
            return False
        now = time.monotonic()
        defer_until = float(getattr(self, '_alerts_defer_until', 0.0) or 0.0)
        if defer_until and now < defer_until:
            return False
        ui_ready = float(getattr(self, '_ui_ready_at', 0.0) or 0.0)
        if ui_ready and now - ui_ready < 0.5:
            return False
        return True

    def flush(self) -> None:
        """JS 就绪（``ready``）→ 先推界面骨架，**取数推迟到 tick** ✓

        ⚠ 以前在这里直接 ``query_quotes``（网络 1~3 秒）→ 窗口还没画完就卡住，
        前端一直显示「正在加载合约…」（用户实测的坑）。
        """
        self._booted = True
        # ★ 启动有预警（本地 / 实时）时，价格预警推迟到首屏界面打开后再跑：
        #   首拍同步查预警（尤其带周期 / 画线 / 指标预警要拉历史）会卡 30~40s，
        #   窗口一直停在启动遮罩（用户实测 2026-12-27：39.88s ✗）。
        self._ui_ready_at = 0.0
        self._alerts_defer_until = 0.0
        try:
            if getattr(self, 'alerts', None):
                self._alerts_defer_until = time.monotonic() + 1.2
            else:
                from . import user_prefs as _prefs
                saved_alerts = _prefs.alerts() or {}
                has_local = any(
                    bool(block.get('items'))
                    for block in (saved_alerts.get('local') or [])
                    if isinstance(block, dict))
                if has_local:
                    self._alerts_defer_until = time.monotonic() + 1.2
        except Exception:                                        # noqa: BLE001
            ...
        flush_started = time.perf_counter()
        try:
            marks = getattr(self, '_boot_marks', None)
            if isinstance(marks, dict):
                marks['ready_ms'] = round(
                    (flush_started - _PROCESS_START) * 1000.0, 2)
        except Exception:                                        # noqa: BLE001
            ...
        # ★ 「改了没生效」排查用：这次跑的是哪份 minibt / 哪个前端 bundle ✓
        self.push_log_once('build', f'版本：{build_fingerprint()}')
        # ★ 指标目录完整性自查（各库 @tobtind 方法 vs 目录，缺了就报 ✓）
        #   放后台线程：首次会 import indicator_catalog / 各指标库（实测 ~1s），
        #   不能再挡在 boot 补丁之前（用户看到启动慢 ✗）
        try:
            sync_audit = str(os.environ.get('MINIBT_DESK_AUDIT_SYNC')
                             or '').lower() in ('1', 'true', 'yes', 'on')
            if sync_audit:
                self.audit_indicators()
            else:
                try:
                    audit_delay = max(0.0, float(
                        os.environ.get('MINIBT_DESK_AUDIT_DELAY') or 1.5))
                except (TypeError, ValueError):
                    audit_delay = 1.5

                def delayed_audit() -> None:
                    # 避开头几拍 / 首屏加载：首次 import indicator_catalog 较重 ✓
                    if audit_delay > 0:
                        time.sleep(audit_delay)
                    if getattr(self, '_closed', False):
                        return
                    try:
                        self.audit_indicators()
                    except Exception:                            # noqa: BLE001
                        ...

                threading.Thread(
                    target=delayed_audit,
                    name='desk-audit-indicators', daemon=True).start()
        except Exception:                                        # noqa: BLE001
            ...
        self.push(_protocol.patch_boot(self.theme, self.title,
                                       self.market_map(),
                                       home=bool(self.home_on_boot),
                                       version=_minibt_version()))
        self.mark_boot('boot_patch_ms')
        self.mark_boot('flush_ms', flush_started)
        from . import user_prefs as _prefs
        values = _prefs.settings()
        self.push({'type': 'settings', 'settings': values})
        # ★ 首次进入 3 步任务卡：示例数据 / 示例策略路径 / GitHub 地址 ✓
        try:
            from . import onboarding as _onboarding
            self.push(_onboarding.info_payload())
        except Exception:                                    # noqa: BLE001
            ...
        # ★ 账户目录（三个选项 + 可用状态）✓
        try:
            self.push(self.account_kind_payload())
        except Exception:                                        # noqa: BLE001
            ...
        self._apply_log_settings(values)
        # ★ 加密行情：登录框勾了「启动时自动登录」→ 先登记连接，
        #   这样下面的会话恢复可以把加密 tab 一起恢复 ✓
        try:
            self._auto_login_crypto_on_boot()
        except Exception as error:                            # noqa: BLE001
            self.push_log(f'自动登录加密行情失败：{error!r}', 'warning')
        # ★ 工作区（本地 / 实时图表）也要按行情源过滤：
        #   上次开着 `BINANCE.BTCUSDT`，这次没登录 / 没自动登录时不能建一个
        #   永远加载中的空页 ✗（用户 2026-12-13 反馈）
        try:
            saved_workspace = _prefs.workspace()
            workspace_tabs = []
            workspace_skipped = []
            for raw in saved_workspace.get('tabs') or []:
                item = dict(raw)
                if str(item.get('kind') or '') == 'local':
                    workspace_tabs.append(item)
                    continue
                symbol = str(item.get('symbol') or '')
                reason = self._session_tab_reason(symbol)
                if reason:
                    workspace_skipped.append((symbol, reason))
                    continue
                workspace_tabs.append(item)
            # ★ 即使全部被过滤也要推空列表：覆盖 `_on_loaded` 注入的旧快照，
            #   否则前端会绕过过滤把未登录的加密 / 股票页又建出来 ✗
            if workspace_tabs or saved_workspace.get('tabs') or os.path.exists(
                    _prefs.WORKSPACE_FILE):
                self.push({'type': 'workspace',
                           'tabs': workspace_tabs,
                           'at': str(saved_workspace.get('at') or '')})
            if workspace_skipped:
                detail = '\n'.join(
                    f'{symbol}：{reason}'
                    for symbol, reason in workspace_skipped[:4])
                self.push_log(
                    f'跳过 {len(workspace_skipped)} 个工作区图表（行情源未就绪）：'
                    f'{detail}', 'warning')
                self.push(_protocol.patch_toast(
                    f'已跳过 {len(workspace_skipped)} 个未登录行情源的图表',
                    'warning', detail=detail))
        except Exception as error:                           # noqa: BLE001
            self.push_log(f'恢复工作区过滤失败：{error!r}', 'warning')
        # ★ 恢复上次会话（打开的图表 tab）→ 前端在 boot 之后自己建页 ✓
        try:
            if self._session_enabled():
                saved = _prefs.session()
                if saved.get('tabs'):
                    tabs = []
                    skipped = []
                    for raw in saved['tabs']:
                        item = dict(raw)
                        symbol = str(item.get('symbol') or '')
                        # 旧 session 可能把切换前的名称存进来了（例如 v2701
                        # 存成 PP2701）→ 有权威索引名称时一律纠正 ✓
                        resolved = self._name_of(symbol)
                        if resolved:
                            item['name'] = resolved
                        # ★ 启动恢复只建**行情源已就绪**的页：
                        #   币安没登录 / 富途 OpenD 没开时，前端建页后后端
                        #   `_refresh_tabs` 每拍都拿不到 feed → 页面一直空白卡住 ✗
                        reason = self._session_tab_reason(symbol)
                        if reason:
                            skipped.append((symbol, reason))
                            continue
                        tabs.append(item)
                    if skipped:
                        detail = '\n'.join(
                            f'{symbol}：{reason}'
                            for symbol, reason in skipped[:4])
                        self.push_log(
                            f'跳过 {len(skipped)} 个未就绪行情源的图表：'
                            f'{detail}', 'warning')
                        self.push(_protocol.patch_toast(
                            f'已跳过 {len(skipped)} 个未登录行情源的图表',
                            'warning', detail=detail))
                    if tabs:
                        self.push({'type': 'session', 'tabs': tabs,
                                   'at': str(saved.get('at') or '')})
                        self.push_log(
                            f'恢复上次会话：{len(tabs)} 个图表', 'info')
        except Exception:                                        # noqa: BLE001
            ...
        watch = _prefs.watch()
        self.push({'type': 'watch', **watch})
        self._push_module_sdk()
        self._home_extra = self._online_symbols(
            _watch_symbols(watch), check_local=True)[:200]
        if self.no_service:
            # ★ 无行情源：**报价页照样能打开**（只摆本地缓存的合约，不联网 ✓）
            #   连上行情（新建 → 登录期货 / 连接股票）后自动换成实时数据 ✓
            self.push(_protocol.patch_categories(
                _symbols.chips(_symbols.CATEGORIES),
                self.filter.get('market') or ''))
            self.push(_protocol.patch_chips(
                _symbols.chips(_symbols.types_for(self.filter.get('market'))),
                self.filter['type']))
            exchanges = self._exchanges_for(self.filter['type'])
            self.filter['exchange'] = exchanges[0][0] if exchanges else ''
            self.push(_protocol.patch_chips(
                _symbols.chips(exchanges), self.filter['exchange'],
                exchanges=True))
            self.push(_protocol.patch_rows_loading())
            self.push(_protocol.patch_status('离线 · 本地数据（未连接行情）'))
            self._reload_pending = True       # tick 里按本地缓存加载 ✓
            self._flush_pending_patches()
            return
        # ★ 分类 chips（期货 / 股票 / 加密货币）→ 类型 chips 跟着它变 ✓
        self.push(_protocol.patch_categories(
            _symbols.chips(_symbols.CATEGORIES),
            self.filter.get('market') or ''))
        self.push(_protocol.patch_chips(
            _symbols.chips(_symbols.types_for(self.filter.get('market'))),
            self.filter['type']))
        exchanges = self._exchanges_for(self.filter['type'])
        self.filter['exchange'] = exchanges[0][0] if exchanges else ''
        self.push(_protocol.patch_chips(_symbols.chips(exchanges),
                                        self.filter['exchange'], exchanges=True))
        self.push(_protocol.patch_rows_loading())
        filter_label = ' · '.join(part for part in (
            str(self.filter.get('type') or ''),
            str(self.filter.get('exchange') or ''),
        ) if part)
        self.push(_protocol.patch_status(f'{filter_label} · 加载中…'))
        self._reload_pending = True          # 交给 tick() 去真正取数 ✓
        # 全市场合约索引：后台预热（过期才重建 ✓）
        try:
            self.symbol_index()
        except Exception:                                        # noqa: BLE001
            ...
        self._flush_pending_patches()


    def _refresh_visible(self) -> None:
        if self._quotes_blocked():
            return
        """只更新**可见行**（6496 行的表也扛得住 ✓）

        ⚠ 以前直接用前端上报的 `visible`（可能是**上一个筛选**留下的）→
        主力表里会混进别的交易所的合约 ✗。现在只认**当前清单里**的合约 ✓
        """
        feed = self.current_feed()
        # ★ 图表正在用的代码对所有源都要登记：加密的 WS / REST 订阅靠它，
        #   否则离开报价页（可见为空）后图表就停更 ✗
        self._sync_chart_subscriptions()
        known = self._last_rows
        keys = [key for key in (self.visible or [])
                if not known or key in known]
        # 诊断（**已注释**：排查订阅问题时再打开 ✓）
        # if len(keys) != getattr(self, '_pool_dbg_n', -1):
        #     self._pool_dbg_n = len(keys)
        #     print(f'[pool] 可见行 {len(keys)} 只 | 前几: {keys[:4]}',
        #           flush=True)
        if not keys:
            # ★ 股票：报价页不可见 → 清空富途 `visible` 订阅，避免占满额度 ✓
            # ★ 期货：前端可见集合偶尔为空（切表 / 首屏）时不能直接不刷新；
            #   miniqt 行情报价也是按当前表刷新，不受虚拟滚动影响。取前
            #   200 个缓存合约兜底，价格能继续更新 ✓
            if getattr(feed, 'kind', '') != 'futures':
                pool = getattr(self, '_stock_pool', None)
                if pool is not None:
                    pool.set_owner('visible', [])
                return
            limit = 500 if getattr(self, '_heatmap_active', False) else 200
            keys = list(known)[:limit]
            if not keys:
                return
        # ★ **按合约分别选源**：以前整页统一用 `current_feed()`，报价页停在
        #   期货时，首页 / 自选里残留的股票代码会被塞给天勤 →
        #   `您的账户不支持查看 SSE.601988 的行情数据`，行情泵被带死 ✗
        #   现在股票只走富途、期货只走天勤 / CTP ✓
        buckets: dict[object, list[str]] = {}
        for key in keys:
            target = pick_feed(self.feeds, key)
            if target is None:
                continue
            buckets.setdefault(target, []).append(key)
        if not buckets:
            return
        for target, group in buckets.items():
            kind = str(getattr(target, 'kind', ''))
            if kind == 'stocks':
                self._sync_stock_pool(target)
                try:
                    from .stocks import to_futu_code as _to_code
                    pool = getattr(self, '_stock_pool', None)
                    if pool is None or pool.api is not getattr(target, 'api', None):
                        from .stocks import SubscriptionPool as _Pool
                        pool = _Pool(getattr(target, 'api', None))
                        self._stock_pool = pool
                    pool.set_owner('visible', [
                        _to_code(key) for key in group if _is_stock(key)])
                    pool.set_charts([
                        _to_code(str(info.get('symbol') or symbol))
                        for symbol, info in (self.tabs or {}).items()
                        if _is_stock(str(info.get('symbol') or symbol))])
                except Exception as error:                       # noqa: BLE001
                    self.push_log_once('stock-pool',
                                       f'订阅池不可用：{error!r}', 'warning')
            setter = getattr(target, 'set_visible', None)
            if callable(setter) and kind in ('crypto', 'ctp', 'global',
                                              'fx', 'mt5'):
                try:
                    setter(group)
                except Exception as error:                       # noqa: BLE001
                    self.push_log_once('crypto-visible',
                                       f'加密订阅失败：{error!r}', 'warning')
        quotes = []
        futures_quotes = []
        for target, group in buckets.items():
            try:
                got = target.quotes(group) or []
            except Exception:                                    # noqa: BLE001
                got = []
            # ★ 行级元数据：哪个源、是否延迟（前端可给「延迟」徽标 ✓）
            caps = {}
            getter = getattr(target, 'capabilities', None)
            if callable(getter):
                try:
                    caps = dict(getter() or {})
                except Exception:                                # noqa: BLE001
                    caps = {}
            source = str(caps.get('source') or getattr(target, 'kind', ''))
            delay = str(caps.get('publish_delay') or '') \
                if caps.get('delayed') else ''
            for item in got:
                if not item.get('source'):
                    item['source'] = source
                if delay and not item.get('delay'):
                    item['delay'] = delay
            if str(getattr(target, 'kind', '')) == 'futures':
                futures_quotes.extend(got)
            quotes.extend(got)
        if not quotes:
            # ★ 连续取空 → 大概率是「连接断了 / 没有行情权限」
            self._empty_quotes = getattr(self, '_empty_quotes', 0) + 1
            if self._empty_quotes >= 20:
                # ★ 连续取空（实盘常见：没权限 / 连接慢）→ 暂停 10 秒再试，
                #   避免每 0.5 秒都去撞一次（每次可能卡 30 秒 ✗）
                self._quotes_block_until = time.monotonic() + 10.0
            if self._empty_quotes in (30, 100, 300):
                self.push_log(
                    f'行情取数为空（连续 {self._empty_quotes} 次）：'
                    '可能是实盘账户没有该合约的行情权限，或行情连接已断开；'
                    '可试「重新登录」', 'warning')
            return
        self._empty_quotes = 0
        # ★ 天勤的**盘前 / 休市 / 夜盘未开盘**：行情对象里 ``last_price`` 等
        #   动态字段就是 NaN（只有涨跌停 / 昨收 / 昨结有值），以前前端直接
        #   显示成「NaN」→ 看着像行情挂了（用户实测 ✗）。这里只给一条**提示**，
        #   不影响推真正的报价（开盘后自动就有价 ✓）。股票逻辑不动 ✗。
        if futures_quotes and self._quotes_all_empty(futures_quotes):
            label = '%s · %s' % (self.filter.get('type') or 'FUT',
                                 self.filter.get('exchange') or '')
            self.push_log_once(
                'empty-quotes-%s' % label,
                '%s：当前没有最新价（盘前 / 休市 / 夜盘未开盘），'
                '开盘后会自动恢复；昨收 / 昨结算 / 涨跌停价仍来自行情源 ✓'
                % label, 'info')
        # 报价行没有 spark → 带上已算好的走势，否则前端每 0.5 秒被清空 ✗
        for item in quotes:
            spark = self._spark.get(str(item.get('symbol') or ''))
            if spark:
                item['spark'] = spark
        # ★ 差分推送：只推真正变化的行（200+ 行全推每拍会造成前端整表 diff /
        #   WS 流量尖峰）；首次 / 字段变化 / spark 变化都会推 ✓
        pushed = getattr(self, '_visible_quote_sig', None)
        if not isinstance(pushed, dict):
            pushed = self._visible_quote_sig = {}
        changed_quotes = []
        for item in quotes:
            symbol = str(item.get('symbol') or '')
            if not symbol:
                continue
            try:
                sig = json.dumps(item, sort_keys=True, ensure_ascii=False,
                                 default=str)
            except Exception:                                # noqa: BLE001
                sig = None
            if sig is None or pushed.get(symbol) != sig:
                if sig is not None:
                    pushed[symbol] = sig
                changed_quotes.append(item)
        if len(pushed) > 1200:
            for stale in list(pushed)[:200]:
                pushed.pop(stale, None)
        if changed_quotes:
            self.push(_protocol.patch_rows_update(changed_quotes))
        self._remember_quotes(quotes)          # ★ 写快照（下次首屏用 ✓）
        for item in quotes:
            self._last_rows[str(item.get('symbol'))] = item
        try:
            self._heatmap_on_quotes()
        except Exception:                                        # noqa: BLE001
            ...
        # 播放条跟着报价走（价格 / 涨跌幅 ✓，1 秒最多一次）
        import time as _time
        now = _time.monotonic()
        if now - float(getattr(self, '_ticker_at', 0.0)) >= 1.0:
            self._ticker_at = now
            # ★ 用**报价页当前列表**作 ticker 源；不要每拍拿全部
            #   `_last_rows`（混入首页 / 其它页合约）→ 播放条集合反复变，
            #   前端只能重建 DOM，跑马灯就会走走停停 ✗
            ticker_rows = list(getattr(self, '_ticker_source', None) or [])
            if not ticker_rows:
                ticker_rows = list(self._last_rows.values())
            self._refresh_ticker(ticker_rows)


    def _book_ticks(self, feed, symbol: str, limit: int = 14,
                    with_stamp: bool = False) -> list[dict]:
        """分笔成交（**现手** = 相邻两笔累计成交量的差 ✓）

        ⚠ 天勤 `get_tick_serial` 的 `volume` 是**当日累计成交量**，
        直接显示会变成“每笔都在累加”（用户实测 ✗）。
        这里和 miniqt 一致：`现手 = volume[i] - volume[i-1]`，
        第一笔算不出差值 → 跳过；差值 <= 0 → 不是成交 → 跳过 ✓
        """
        api = getattr(feed, 'api', None)
        getter = getattr(api, 'get_tick_serial', None)
        if not callable(getter):
            return []
        # ★ 走 `_fast_call`：把内部的 `wait_update` 换成立即返回，
        #   否则服务器维护 / 未订阅时**卡 158 秒**（用户实测 2026-11-05 ✗）；
        #   分笔晚一拍出来没关系，界面不能卡 ✓
        fast = getattr(feed, '_fast_call', None)
        try:
            frame = fast(getter, symbol) if callable(fast) else getter(symbol)
        except Exception:                                        # noqa: BLE001
            return []
        if frame is None:
            return []
        if not hasattr(frame, 'to_dict'):
            # ⚠ 富途股票的 `get_tick_serial` 返回的是**单个 tick 对象**
            #   （`SimpleNamespace`）→ `len(frame)` 抛 TypeError，
            #   整个「看盘 tab」步骤每拍失败一次（用户实测 ✗）
            #   这里把它当成"一条分笔"处理 ✓
            price = _num_local(getattr(frame, 'last_price', None))
            if price is None:
                return []
            row = {
                'time': _clock_of(getattr(frame, 'datetime', '')),
                'price': price,
                'volume': int(_num_local(getattr(frame, 'volume', None)) or 0),
            }
            if with_stamp:
                row['stamp'] = _protocol.to_seconds(
                    getattr(frame, 'datetime', 0))
            return [row]
        if len(frame) == 0:
            return []
        # ★ 分笔指纹：最后一笔的 (时间, 累计量) 没变 → 直接复用上次
        #   结果，省掉整段 `to_dict('records')` + 逐行计算 ✓
        fingerprint = None
        try:
            last = frame.iloc[-1]
            stamp = last.get('datetime') if hasattr(last, 'get') else None
            volume = last.get('volume') if hasattr(last, 'get') else None
            fingerprint = (len(frame), str(stamp), _num_local(volume))
        except Exception:                                        # noqa: BLE001
            fingerprint = None
        if fingerprint is not None:
            cached = getattr(self, '_ticks_cache', {}).get(
                (id(feed), symbol, int(limit), bool(with_stamp)))
            if cached is not None and cached[0] == fingerprint:
                return [dict(row) for row in cached[1]]
        rows: list[dict] = []
        try:
            last_volume = None
            last_price = None
            for item in frame.tail(max(limit * 4, 40)).to_dict('records'):
                stamp = item.get('datetime')
                price = _num_local(item.get('last_price'))
                if price is None:
                    continue
                volume = _num_local(item.get('volume'))
                previous_price = last_price
                last_price = price
                if volume is None:
                    continue
                delta = None if last_volume is None else volume - last_volume
                last_volume = volume
                if delta is None or delta <= 0:      # 第一笔 / 无成交 → 跳过 ✓
                    continue
                row = {
                    'time': _clock_of(stamp, shift_hours=(
                        TZ_HOURS if getattr(feed, 'kind', '') == 'futures'
                        else 0)),
                    'price': price,
                    'volume': delta,
                    'direction': _tick_side(item, price)
                    or _tick_side_by_pair(price, previous_price),
                }
                if with_stamp:
                    row['stamp'] = _protocol.to_seconds(stamp)
                    # ★ M5B：Liquidity Heatmap 需要盘口档位（有就带上）✓
                    for _level in range(1, 6):
                        for _side in ('bid', 'ask'):
                            _price = _num_local(item.get(
                                f'{_side}_price{_level}'))
                            if _price is not None:
                                row[f'{_side}{_level}'] = _price
                                _vol = _num_local(item.get(
                                    f'{_side}_volume{_level}'))
                                if _vol is not None:
                                    row[f'{_side}_volume{_level}'] = _vol
                rows.append(row)
        except Exception:                                        # noqa: BLE001
            return []
        rows.reverse()                                # 最新的在最上面 ✓
        rows = rows[:limit]
        if fingerprint is not None:
            cache = getattr(self, '_ticks_cache', None)
            if cache is None:
                cache = self._ticks_cache = {}
            cache_key = (id(feed), symbol, int(limit), bool(with_stamp))
            cache[cache_key] = (fingerprint, rows)
            if len(cache) > 128:
                cache.pop(next(iter(cache)))
        try:
            self._capture_ticks(symbol, rows)
        except Exception:                                        # noqa: BLE001
            ...
        return rows

