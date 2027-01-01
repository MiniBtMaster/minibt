# -*- coding: utf-8 -*-
"""设置 / 订单详情 / 本地账户动作命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import json
import os
import time
from typing import Any

from . import protocol as _protocol

__all__ = ['MiscCommands']


class MiscCommands:
    COMMANDS = {
        'client_log': '_on_client_log',
        'set_setting': '_on_set_setting',
        'local_account_action': '_on_local_account_action',
        'strategy_reset_busy': 'strategy_reset_busy',
        'remove_strategy': '_on_remove_strategy',
        'order_detail': '_on_order_detail',
    }

    def _on_set_setting(self, payload) -> None:
        """偏好设置（`ticket_click_orders` 等）→ 落盘 + 回推 ✓"""
        from . import user_prefs as _prefs
        key = str(payload.get('key') or '').strip()
        if not key:
            return
        if key == 'chart_reset':
            values = _prefs.reset_chart_settings()
            self.push({'type': 'settings', 'settings': values})
            self._reload_klines()
            self.push_log('图表配置已恢复默认值', 'info')
            return
        values = _prefs.set_setting(key, payload.get('value'))
        if key == 'app_lang':
            # ★ 语言切换 → 全局默认图表样式时区跟随（中文东八区 / 英文 UTC）✓
            lang = str(payload.get('value') or '').strip().lower()
            default_tz = 'Asia/Shanghai' if lang != 'en' else 'UTC'
            defaults = dict(values.get('chart_defaults') or {})
            defaults['timezone'] = default_tz
            values = _prefs.set_setting('chart_defaults', defaults)
        # ★ PI 输入草稿是高频、纯前端自用状态：`savePiDraft` 在用户输入时发
        #   `set_setting`；以前这里把**整份 settings**（含 base64 草稿附件）推回
        #   前端 → 前端 `_applySettings` → `_applyZoom` → `_resizeAllPages` /
        #   `applyPiLayout` 反复强制布局；一边流式输出一边打字时 QtWebEngine
        #   内存暴涨甚至无 traceback 闪退 ✗
        #   草稿前端用共享缓存 / 关闭时 flush，后端只落盘、不回推整份 settings ✓
        # ★ `pi_layout`（分屏 + 标签 + 终端）同理：纯前端自用状态，只在
        #   布局真的变了才写一次 → 回推整份 settings 只会白白重排所有页面 ✗
        # ★ 2026-12-28：PI 布局（左栏宽度 / 输入框比例·高度 / 上次会话·文件）也
        #   是纯前端自用状态。切页时 `PiPage.hide()` 会 flush 一次布局 → 发两条
        #   `set_setting` → 后端回推整份 settings → 前端把所有图表页重画 2 次
        #   （10000 根 × 指标，实测 ~2.5s 鼠标失去控制）。和 `pi_layout` 一样只落盘、
        #   不回推 settings；前端已有状态 / 下次启动从 settings 读 ✓
        if key in ('pi_drafts', 'pi_input_history', 'pi_follow_sessions',
                   'pi_layout', 'pi_side_width', 'pi_input_ratio',
                   'pi_input_height', 'pi_last_session', 'pi_last_file',
                   'ticket_visible_on', 'quote_chart_config'):
            return
        if key in ('alert_sound', 'alert_desktop'):
            self.push(self._alert_prefs_payload())
            return
        if key == 'feed_auto_retry_paused':
            try:
                self._on_market_sources({})
            except Exception:                                # noqa: BLE001
                ...
        if key == 'chart_defaults' and isinstance(payload.get('value'), dict):
            # ★ 全局默认图表样式是统一来源；同步旧的分散键，保证旧设置页 /
            #   MCP / 脚本读取兼容 ✓
            snap = payload.get('value') or {}
            legacy: dict = {
                'chart_color_up': str(snap.get('bodyUp') or ''),
                'chart_color_down': str(snap.get('bodyDown') or ''),
                'watermark': snap.get('watermark') is not False,
                'position_line': snap.get('positionLine') is not False,
                'order_line': snap.get('orderLine') is not False,
                'chart_alert_lines': snap.get('alertLines') is not False,
                'chart_events_visible': snap.get('events') is not False,
                'ta_badge': snap.get('taBadge') is True,
                'chart_pane_ratio': snap.get('paneRatio') or 3,
            }
            extra = snap.get('extra')
            if isinstance(extra, dict):
                legacy['chart_extra_realtime'] = extra
                legacy['chart_extra_local'] = extra
            view = {
                'background': snap.get('background') or {},
                'crosshair': snap.get('crosshair') or 'normal',
                'tooltip': snap.get('tooltip') is True,
                'snapIndicator': snap.get('snapIndicator') is True,
                'compareCandle': snap.get('compareCandle') or {},
            }
            legacy['chart_view_realtime'] = view
            legacy['chart_view_local'] = view
            for lk, lv in legacy.items():
                try:
                    values = _prefs.set_setting(lk, lv)
                except Exception:                                # noqa: BLE001
                    ...
        # ★ 旧的分散全局键改了 → 同步写回 `chart_defaults`（统一来源），
        #   否则设置页颜色 / 持仓线等行改了会被旧 chart_defaults 覆盖 ✓
        legacy_to_defaults = {
            'chart_color_up': ('bodyUp', lambda v: str(v or '')),
            'chart_color_down': ('bodyDown', lambda v: str(v or '')),
            'position_line': ('positionLine', lambda v: v is not False),
            'order_line': ('orderLine', lambda v: v is not False),
            'chart_alert_lines': ('alertLines', lambda v: v is not False),
            'chart_events_visible': ('events', lambda v: v is not False),
            'ta_badge': ('taBadge', lambda v: v is True),
            'watermark': ('watermark', lambda v: v is not False),
            'chart_pane_ratio': ('paneRatio', lambda v: v or 3),
        }
        if key in legacy_to_defaults and isinstance(
                values.get('chart_defaults'), dict):
            field, convert = legacy_to_defaults[key]
            defaults = dict(values.get('chart_defaults') or {})
            defaults[field] = convert(payload.get('value'))
            values = _prefs.set_setting('chart_defaults', defaults)
        if key == 'chart_price_transform':
            try:
                from . import feeds as _feeds
                _feeds.set_price_transform(payload.get('value'))
            except Exception:                                    # noqa: BLE001
                pass
        self.push({'type': 'settings', 'settings': values})
        if key == 'chart_price_transform':
            # 切换实际对数 → 立刻用新的 frame 副本重推 K 线 / 指标（原始行情不动）
            try:
                self._reload_klines()
            except Exception:                                    # noqa: BLE001
                pass
            try:
                pages = getattr(self, '_local_pages', {}) or {}
                for page, cells in list(pages.items()):
                    for cell, name in list((cells or {}).items()):
                        if name:
                            self._on_local_load({
                                'name': str(name), 'cell': int(cell),
                                'page': str(page), 'keep_indicators': True,
                            })
            except Exception:                                    # noqa: BLE001
                pass
        # ★ 「应用主题」在设置页里改 → 立刻生效 + 广播（已落盘 ✓）
        if key == 'app_theme':
            theme = str(payload.get('value') or '')
            if theme in self.THEME_SETTINGS:
                self.theme = theme
                self.push({'type': 'theme', 'theme': theme})
        # 「模拟账户」设置 → 立刻作用到本地模拟账户 ✓
        if key in ('sim_initial_cash', 'sim_fee_mode', 'sim_fee_value'):
            self._apply_sim_setting(key, payload.get('value'))
        if key in ('log_terminal', 'log_ui'):
            self._apply_log_settings(values)
        # 「编辑器 minibt 路径」→ 立刻重建 LSP 的 sys.path（不用重启 desk ✓）
        if key == 'editor_minibt_path':
            # ★ 填了路径就**自动启用**（以前要另外勾选，用户以为没生效 ✗）
            from . import user_prefs as _prefs
            if str(payload.get('value') or '').strip():
                try:
                    _prefs.set_setting('editor_minibt_path_enabled', True)
                except Exception:                                # noqa: BLE001
                    pass
        if key in ('editor_minibt_path', 'editor_minibt_path_enabled'):
            self._apply_editor_minibt_path()
        # 「图表配置」里的根数变了 → 重新拉一次 K 线（否则要重开图才生效 ✓）
        if key in ('chart_history', 'chart_data_length'):
            self._reload_klines()
        # 期货行情源优先级改了 → 立刻重排 + 重拉（不用重启 / 重连 ✓）
        if key == 'feed_priority_futures':
            self._reorder_feeds()
            order = ' → '.join(self.feed_priority()[:2])
            self.push_log(f'期货行情优先级：{order}'
                          f'（当前行情源：{getattr(self.current_feed(), "label", "无")}）',
                          'info')
            self._reload_pending = True


    def _on_local_account_action(self, payload) -> None:
        """本地图表「交易账户」页的 平 / 反 / 全 / 撤 ✓

        持仓行右键菜单（`position_action` → 这里）也走这套：
        * 平 / 反手 / 全平 **都按市价**（现价）立即成交 ✓
        * 锁仓时按 `side`（多 / 空）只平那一侧 ✓
        """
        payload = payload or {}
        action = str(payload.get('action') or '')
        table = str(payload.get('table') or 'positions')
        symbol = str(payload.get('symbol') or '')
        side_row = str(payload.get('side') or '')
        try:
            lots = float(payload.get('volume') or 0)
        except (TypeError, ValueError):
            lots = 0.0
        if action in ('cancel', 'cancel_all') or table in ('orders', 'unfilled'):
            # ★ 本地模拟现在也有挂单了（限价单到价才成交 ✓）
            order_id = str(payload.get('order_id') or '')
            count = (self.local_sim().cancel_order(order_id, symbol)
                     if order_id else self.local_sim().cancel_pending(symbol))
            if count:
                self.push_log(f'本地模拟账户：已撤 {count} 笔挂单', 'info')
            else:
                self.push(_protocol.patch_toast('没有可撤的挂单', 'info'))
            self.push(self.local_sim().payload(''))
            self._push_orders(symbol, local=True)
            return
        sim = self.local_sim()
        market = self._local_market_price(symbol)
        if action in ('close', 'close_main'):
            # ★ **市价**平仓：右键菜单可指定方向（多 / 空）+ 手数 ✓
            if market <= 0:
                self.push(_protocol.patch_toast(
                    f'{symbol} 没有现价，稍后再试', 'warning'))
                return
            done = sim.close_side(symbol, side_row, lots, market)
            if not done:
                self.push(_protocol.patch_toast(f'{symbol} 没有持仓', 'info'))
                return
            detail = '、'.join(f'{side}{qty:g}手@{price:g}'
                              for side, qty, price in done)
            self.push_log(f'本地模拟账户：市价平仓 {symbol} {detail}', 'info')
        elif action == 'all':
            # ★ 全平 = 所有合约按**市价**立即成交 ✓
            closed = sim.close_all()
            self.push_log(
                f'本地模拟账户：市价平掉全部持仓'
                f'{"（" + "、".join(closed[:6]) + "）" if closed else ""}', 'info')
        elif action == 'reverse':
            # ★ 反手 = 市价平掉（可指定方向 / 手数）+ 同手数反向开仓 ✓
            if market <= 0:
                self.push(_protocol.patch_toast(
                    f'{symbol} 没有现价，稍后再试', 'warning'))
                return
            book = sim.book(symbol) or {}
            long_qty = float(book.get('long') or 0.0)
            short_qty = float(book.get('short') or 0.0)
            if long_qty <= 0 and short_qty <= 0:
                self.push(_protocol.patch_toast(f'{symbol} 没有持仓', 'info'))
                return
            done = sim.close_side(symbol, side_row, lots, market)
            for side, qty, price in done:
                # 平多 → 反手开空；平空 → 反手开多 ✓
                open_side = 'sell' if side == '多' else 'buy'
                sim.order(symbol, open_side, qty, price, False, force=True)
            if not done:
                self.push(_protocol.patch_toast(f'{symbol} 没有持仓', 'info'))
                return
            detail = '、'.join(f'{side}{qty:g}手↔' for side, qty, _p in done)
            self.push_log(f'本地模拟账户：市价反手 {symbol} {detail}', 'info')
        else:
            return
        self.push(sim.payload(''))
        self._push_orders(symbol, local=True)
        self._push_sim_position(symbol, local=True)


    def strategy_reset_busy(self, payload=None) -> None:
        """手动解除策略忙状态（命令 `strategy_reset_busy` / 排障用）✓"""
        del payload
        with self._strat_lock:
            count = len(self._strat_jobs)
            self._strat_jobs.clear()
            self._strat_blocked.clear()
        self._heavy_jobs = 0
        self._heavy_since = 0.0
        self.push_log(
            f'已手动解除策略忙状态（{count} 个任务；仍在运行的线程无法强杀，'
            '结果会被丢弃）', 'warning')


    def _on_remove_strategy(self, payload=None) -> None:
        """删掉图上的策略（指标保留 ✓）

        ``page``：同一合约开多页时**只删这一页**的策略（用户 2026-11-20）✓
        """
        payload = payload or {}
        symbol = str(payload.get('symbol') or '')
        page = str(payload.get('page') or '')
        if not self._remove_strategy_of(symbol, page=page):
            self.push(_protocol.patch_toast('图上没有策略', 'info'))
            return
        self.push(_protocol.patch_toast('已删除策略', 'success'))


    def _on_order_detail(self, payload) -> None:
        """改单窗口要的原始信息（合约 / 手数 / 价格 / 方向 / 开平）✓"""
        payload = payload or {}
        symbol = str(payload.get('symbol') or '')
        order_id = str(payload.get('order_id') or '')
        detail: dict[str, Any] = dict(payload)
        trader = self.trading_view()
        snapshot = {}
        if trader is not None:
            try:
                snapshot = trader.order_snapshot(order_id, symbol) or {}
            except Exception:                                    # noqa: BLE001
                snapshot = {}
        for key, value in (snapshot or {}).items():
            if value not in (None, '', 0):
                detail[key] = value
        detail['type'] = 'order_detail'
        if symbol:
            detail['symbol'] = symbol
        detail['decimals'] = self.decimals_of(str(detail.get('symbol') or ''))
        self.push(detail)

    def _on_client_log(self, payload=None) -> None:
        """前端主动写一行运行日志（排障用；不影响任何状态 ✓）

        用户 2026-11-26：画线“过一会消失”而落盘文件一直是好的 → 需要前端
        把「什么时候收了什么、什么时候画布空了又补回来」写进运行日志，
        下次复现就能直接看原因，而不是靠猜。
        """
        payload = payload or {}
        text = str(payload.get('text') or '').strip()
        if not text:
            return
        level = str(payload.get('level') or 'info')
        if level not in ('info', 'success', 'warning', 'error'):
            level = 'info'
        if text.startswith('[acctdbg]'):
            try:
                from .accounts import account_diag
                account_diag(text)
            except Exception:                                    # noqa: BLE001
                ...
            return
        self.push_log(f'[前端] {text}', level)
