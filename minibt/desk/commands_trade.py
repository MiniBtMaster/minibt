"""交易域命令（从 `app.py` 拆出的第四个域）。

包含：下单 / 票据 / 平仓 / 反手 / 撤单、交易状态、盘口（二级报价）与
焦点格切换；账户目录 / 切换仍留在 `app.py`（下一步再拆）。

字段仍在 `Desk.__init__`，命令表仍在 `app.py`。
"""
from __future__ import annotations

import os
import re
import time
from typing import Any, ClassVar

from . import protocol as _protocol
from . import symbols as _symbols
from .app_helpers import _position_side
from .feeds import pick_feed
from .values import _field_any_local, _num_local


class TradeCommands:
    """交易：下单 / 持仓 / 盘口 ✓"""

    def trading_state(self, symbol: str = '') -> dict[str, Any]:
        """前端要知道：能不能下单 / 是不是实盘（要二次确认）/ 打到哪个账户 ✓

        约定：**股票 → 本地模拟盘；期货 → 天勤账号**（用户明确要求分开 ✓）
        """
        symbol = symbol or next(iter(self.tabs), '')
        if self.is_replaying(symbol):
            return {'type': 'trading', 'symbol': symbol, 'enabled': True,
                    'real': False, 'kind': 'replay',
                    'account': '本地模拟（回放）'}
        trader = self.trading_view()
        feed = self.feed_of(symbol) if symbol else self.current_feed()
        enabled = bool(trader is not None and trader.ready(symbol))
        page_key = self.account_key_for(f'chart:{symbol}' if symbol else '')
        risk = {}
        try:
            risk = self.risk_manager().status()
        except Exception:                                        # noqa: BLE001
            ...
        return {'type': 'trading', 'symbol': symbol, 'enabled': enabled,
                'real': bool(trader is not None and trader.is_real(symbol)),
                'kind': 'stocks' if getattr(feed, 'kind', '') == 'stocks'
                        else 'futures',
                'key': page_key,
                'risk': {'halted': bool(risk.get('halted')),
                         'reason': str(risk.get('reason') or '')},
                'account': trader.account_label(symbol) if trader else ''}

    def _push_orders(self, symbol: str = '', local: bool = False,
                     cell: int | None = None) -> None:
        """推一次挂单线（没有挂单 → 空列表 = 前端删线 ✓）

        ``cell``：多布局的格号（多张图各自的挂单线 ✓）
        """
        if not symbol:
            return
        payload = self.orders_payload(symbol, local)
        if cell is not None:
            payload['cell'] = int(cell)
        self.push(payload)

    def _on_book_shown(self, payload=None) -> None:
        """前端回执：右侧二级报价面板终于**显示出来了**（PI 工具用 ✓）

        用户 2026-11-08：模型只能确认"盘口数据在刷新"、看不到面板是否真的显示
        —— 因为工具只订阅了数据，没人去点「二级报价」按钮 ✗。
        现在 `desk_book{action:"open"}` → `ui_action{action:"book"}` →
        前端 `toggleBook()` → 这里记一笔（运行日志 + 回执），模型能确认 ✓
        """
        payload = payload or {}
        page = str(payload.get('page') or '')
        on = bool(payload.get('on'))
        error = str(payload.get('error') or '')
        if error:
            self.push_log(f'二级报价面板：{error}', 'warning')
            return
        # ★ 记录右侧二级报价面板是否打开（按规范页）：只有打开时看盘
        #   推送才带同步阻塞的分笔 `get_tick_serial`（默认不带 ✓）
        visible = getattr(self, '_book_panel_visible', None)
        if not isinstance(visible, set):
            visible = self._book_panel_visible = set()
        targets = {page} if page else set()
        if page.startswith('chart:') and '~' in page:
            targets.add(page.split('~', 1)[0])
        if on:
            visible.update(targets)
        else:
            visible.difference_update(targets)
        if payload.get('silent'):
            return
        self.push_log(f'二级报价面板已{"显示" if on else "隐藏"}'
                      f'（{page or "当前页"}）', 'info')

    def _on_ticket_order(self, payload=None) -> None:
        """买卖盘一点下单（**市价 / 目标仓位**，复刻 minibt 实时图 ✓）

        * 多头（净仓 > 0）：左侧「买入」= 继续加多，右侧「平仓」= 全部平掉
        * 空头（净仓 < 0）：左侧「平仓」= 全部平掉，右侧「卖出」= 继续加空
        * 手数取**二级报价里的手数**（前端传 `qty` ✓）
        * 走 ``TargetPosTask.set_target_volume``（天勤），不是限价单 ✓
        """
        payload = payload or {}
        symbol = str(payload.get('symbol') or '')
        side = str(payload.get('side') or '').lower()
        if not symbol or side not in ('buy', 'sell'):
            return
        trader = self.trading_view()
        if not self.trading or trader is None or not trader.ready(symbol):
            self.push(_protocol.patch_toast('交易未启用（行情/交易接口没连上）',
                                            'warning'))
            return
        # ★ 2026-11-22：买卖盘下单以前**没有账户作用域** → 同合约多页 / 多格时
        #   会按 symbol 落到规范页的账户（看着实盘、单下到模拟 ✗）→ 显式钉住
        scope = self.trade_scope(payload)
        if scope and scope != 'local':
            with self._account_scope(trader, scope):
                self._ticket_order_inner(trader, payload, symbol, side)
            return
        self._ticket_order_inner(trader, payload, symbol, side)

    def _ticket_order_inner(self, trader, payload, symbol: str,
                            side: str) -> None:
        """买卖盘下单本体（账户作用域由 `_on_ticket_order` 负责 ✓）"""
        try:
            qty = max(1, int(payload.get('qty') or 1))
        except (TypeError, ValueError):
            qty = 1
        position = trader._position(symbol)
        # 天勤新老版本字段名不一样（pos_long / volume_long ✓）
        long_volume = _num_local(_field_any_local(
            position, ('pos_long', 'volume_long'))) or 0.0
        short_volume = _num_local(_field_any_local(
            position, ('pos_short', 'volume_short'))) or 0.0
        net = int(long_volume - short_volume)
        if side == 'buy':
            target = 0 if net < 0 else net + qty     # 空头 → 平仓；否则加多 ✓
        else:
            target = 0 if net > 0 else net - qty     # 多头 → 平仓；否则加空 ✓
        text = trader._set_target(symbol, target)
        from .trading import _trade_failed as _tf
        self._audit_action('order', text, symbol=symbol,
                           side=side, volume=qty,
                           status='PENDING' if not _tf(text) else 'REJECTED')
        from .trading import _trade_failed
        ok = not _trade_failed(text)
        self.push_log(f'[买卖盘] {text}', 'success' if ok else 'warning')
        self.push(_protocol.patch_toast(text,
                                        'success' if ok else 'warning'))
        self.invalidate_orders_cache(symbol)
        self.push(self.position_payload(symbol))
        self.push(self.book_payload(symbol))

    def _on_trading_state(self, payload) -> None:
        self.push(self.trading_state(next(iter(self.tabs), '')))

    def _on_place_order(self, payload) -> None:
        """下单（前端已做过二次确认；这里只负责执行 + 结果提示 ✓）"""
        payload = payload or {}
        trader = self.trading_view()
        if trader is None:
            self.push(_protocol.patch_toast('交易未启用', 'warning'))
            return
        symbol = str(payload.get('symbol') or '')
        side = str(payload.get('side') or 'buy')
        # ★ 前端交易面板发的是 `qty`，以前只读 `volume` → 永远下 1 股/手 ✗
        volume = int(payload.get('volume') or payload.get('qty') or 1)
        price = payload.get('price')
        # ★ 账户：`account`（预警钉住）→ 页 / 格（多页多格各用各的 ✓）→ symbol
        scope = self.trade_scope({**payload, 'symbol': symbol})
        text = ''
        if scope == 'local':                    # 本地模拟单走 local_order ✓
            self._on_local_order({**payload, 'symbol': symbol,
                                  'side': side, 'volume': volume})
            return
        if scope:
            with self._account_scope(trader, scope):
                text = self._place_order_inner(
                    trader, payload, symbol, side, volume, price) or ''
        else:
            text = self._place_order_inner(
                trader, payload, symbol, side, volume, price) or ''
        from .trading import _trade_failed
        ok = bool(text) and not _trade_failed(text)
        # ★ 预警触发记录联动：把下单回执写回触发记录 ✓
        self._record_alert_order(payload.get('alert_id'), ok, text,
                                 side=side, qty=volume, price=price)
        if ok:
            # ★ 自定义下单：止损 / 止盈自动挂成「触发平仓」预警 ✓
            try:
                self._create_bracket_alerts(payload, symbol, side,
                                            volume, price)
            except Exception as error:                       # noqa: BLE001
                self.push_log(f'[预警] 止损/止盈挂单失败：{error!r}',
                              'warning')

    def _place_order_inner(self, trader, payload, symbol: str, side: str,
                           volume: int, price) -> str:
        """真正的下单逻辑（`_on_place_order` 只管解包 + 账户作用域 ✓）

        ★ 返回**下单回执文本**（失败也是提示文本，空串 = 压根没提交）：
          MCP 工具要靠它判断"到底下了没有"，以前恒返回 None → 工具只能
          盲报「已提交」，实际可能只是「未登录 / 未连接」✗
        """
        # ★ 快期四按钮：前端直接给 `offset`（open / close）✓
        offset = str(payload.get('offset') or '').lower()
        if offset in ('open', 'close'):
            # 风控先过一道（工作台开了限制时）
            guard = self._risk_guard(symbol, side, volume,
                                     float(price) if price else None)
            if not guard.get('ok'):
                self.push(_protocol.patch_toast(str(guard.get('text')),
                                                'warning'))
                return
            text = trader.insert(symbol, side, offset, volume, price)
            self._after_order(text, symbol, side, offset, volume, price)
            return str(text or '')
        # ★ 老的「平仓」按钮带 `close=true`：转成平仓方向（不是反手开仓 ✗）
        if payload.get('close'):
            side = 'close'
        guard = self._risk_guard(symbol, side, volume,
                                 float(price) if price else None)
        if not guard.get('ok'):
            self.push(_protocol.patch_toast(str(guard.get('text')),
                                            'warning'))
            return ''
        text = trader.place(symbol, side, volume,
                            float(price) if price else None)
        self._after_order(text, symbol, side, 'open', volume, price)
        return str(text or '')

    def _on_focus_chart(self, payload=None) -> None:
        """记住**鼠标最后点击的那张图**的合约（平仓/反手/撤单作用在它上面 ✓）

        ★ 二级报价 / 买卖盘也要跟着它走（用户实测 2026-11-03 ✗）：
          以前只记 `last_symbol`，右侧二级报价面板的数据一直是**格 1 合约**的
          → 点第 2 格后面板只换了标题、数字还是格 1 的。
        """
        symbol = str((payload or {}).get('symbol') or '')
        if not symbol:
            return
        self.last_symbol = symbol
        page = str((payload or {}).get('page') or '')
        # ★ 本地图表传的是 CSV 名（`l2609_60`）→ 换成**当前看盘合约**再取盘口，
        #   否则 `get_quote('l2609_60')` 会订阅一个不存在的合约、卡上百秒 ✗
        target = self._book_watch_symbol(page, symbol) if page else symbol
        if not target:
            return
        if page:
            self._book_focus[page] = target
            self._focus_symbols[page] = symbol
        data = self.book_payload(
            target, pick_feed(self.feeds, target) or self.current_feed())
        data['symbol'] = target
        if page:
            data['page'] = page
        self.push(data)
        # ★ 多布局：交易账户面板 / 下拉框跟着**这一格**的账户 ✓
        self._push_cell_account(page, symbol)

    def _on_position_action(self, payload) -> None:
        """持仓行右键：平（市价平该合约）/ 反（市价平 + 反向开）/ 全（全平）✓"""
        payload = payload or {}
        action = str(payload.get('action') or '')
        symbol = str(payload.get('symbol') or '')
        try:
            volume = int(payload.get('volume') or 0)
        except (TypeError, ValueError):
            volume = 0
        trader = self.trading_view()
        if trader is None:
            self.push(_protocol.patch_toast('交易未启用', 'warning'))
            return
        # ★ 锁仓：持仓行右键要按行指定平多 / 平空（用户实测 2026-11-05 ✗）
        side_row = str(payload.get('side') or '')
        # ★ 实盘：平 / 反 也要过风控（和下单同一条链路 ✓）
        if action in ('close', 'reverse'):
            guard = self._risk_guard(
                symbol, 'close' if action == 'close' else (
                    side_row or 'close'),
                volume)
            if not guard.get('ok'):
                self.push(_protocol.patch_toast(str(guard.get('text')),
                                                'warning'))
                return
        # ★ 2026-11-22：平 / 反 / 全 也要按**这一页 / 这一格**的账户执行
        #   （同合约多页时 symbol 分不出页 → 会错用规范页的账户 ✗）
        if action == 'all' and not symbol:
            # ★ 没带合约（旧前端）→ 用**这一页**的合约，别用首页账户 ✗
            page = str(payload.get('page') or '')
            if page:
                symbol = self._page_symbol(page)
        scope = self.trade_scope({**payload, 'symbol': symbol})
        with self._account_scope(trader, scope):
            if action == 'close':
                text = trader.close_symbol(symbol, volume, side_row)
            elif action == 'reverse':
                text = trader.reverse_symbol(symbol, volume, side_row)
            elif action == 'all':
                text = trader.action('all', symbol)
            else:
                return
        self._audit_action('order', text, symbol=symbol, side=action,
                           volume=volume, status='PENDING')
        from .trading import _trade_failed
        ok = not _trade_failed(text)
        self.push(_protocol.patch_toast(text, 'success' if ok else 'warning'))
        self.push(self._account_patch(symbol))
        if symbol:
            self.invalidate_orders_cache(symbol)
            self.push(self.position_payload(symbol))
            self._push_orders(symbol)
            # 这一格的账户面板跟着刷（多布局每格独立 ✓）
            self._push_cell_account(
                f'chart:{self._page_of_symbol(symbol)}', symbol)

    def _on_order_action(self, payload) -> None:
        """委托行右键：撤（该笔）/ 全（全撤）✓"""
        payload = payload or {}
        action = str(payload.get('action') or '')
        symbol = str(payload.get('symbol') or '')
        order_id = str(payload.get('order_id') or '')
        trader = self.trading_view()
        if trader is None:
            self.push(_protocol.patch_toast('交易未启用', 'warning'))
            return
        # ★ 2026-11-22：撤单也按**这一页 / 这一格**的账户（同合约多页时
        #   以前按 symbol 会去规范页的账户里撤 → 撤不掉 / 撤错 ✗）
        scope = self.trade_scope({**payload, 'symbol': symbol})
        with self._account_scope(trader, scope):
            if action == 'cancel':
                text = trader.cancel_order(order_id, symbol)
            elif action == 'cancel_all':
                text = trader.action('cancel_all', symbol)
            else:
                return
        self._audit_action('cancel', text, symbol=symbol,
                           status='CANCELLED')
        from .trading import _trade_failed
        ok = not _trade_failed(text)
        self.push(_protocol.patch_toast(text, 'success' if ok else 'warning'))
        self.push(self._account_patch())
        if symbol:
            self.invalidate_orders_cache(symbol)
            self._push_orders(symbol)

    def _on_account_action(self, payload) -> None:
        """平 / 反 / 全 / 撤 / 全撤（作用在**鼠标最后点击的图表合约**上 ✓）"""
        trader = self.trading_view()
        if trader is None:
            self.push(_protocol.patch_toast('交易未启用', 'warning'))
            return
        payload = payload or {}
        action = str(payload.get('action') or '')
        symbol = str(payload.get('symbol') or '') or getattr(
            self, 'last_symbol', '')
        page = str(payload.get('page') or '')
        if not symbol and page:
            symbol = self._page_symbol(page)
        if not symbol and self.tabs:
            symbol = next(iter(self.tabs))
        scope = self.trade_scope({**payload, 'symbol': symbol})
        with self._account_scope(trader, scope):
            text = trader.action(action, symbol)
        self._audit_action('order', text, symbol=symbol, side=action,
                           status='PENDING')
        from .trading import _trade_failed
        ok = not _trade_failed(text)
        self.push(_protocol.patch_toast(text, 'success' if ok else 'warning'))
        self.push(self._account_patch())
        self.invalidate_orders_cache(symbol)
        self._push_tab_orders()              # 撤单 / 平仓后挂单线跟着变 ✓

    def _on_book(self, payload) -> None:
        """前端刚打开 tab / 切回页面 → 立刻推一次二级报价 ✓"""
        symbol = str(payload.get('symbol') or '')
        if not symbol:
            return
        page = str(payload.get('page') or '')
        target = self._book_watch_symbol(page, symbol) if page else symbol
        if not target:
            return
        data = self.book_payload(
            target, pick_feed(self.feeds, target) or self.current_feed())
        data['symbol'] = target
        if page:
            self._book_focus[page] = target
            data['page'] = page
        self.push(data)

    def _on_book_watch(self, payload) -> None:
        """某格买卖盘 👁 变化 → **按格订阅盘口**（关掉就退订，省订阅数 ✓）

        用户 2026-11-03：买卖盘改成每格常驻功能，只有打开眼睛的格子才需要
        盘口数据；以前是「整页一个买卖盘 + 只推格 1」→ 多布局看不到、
        本地图表只有格 1 能显示 ✗
        """
        page = str((payload or {}).get('page') or '')
        if not page:
            return
        if (payload or {}).get('clear'):
            # 页签关掉 → 整页退订 ✓
            if self._book_watch.pop(page, None) is not None:
                self._book_at = 0.0
            return
        try:
            cell = max(0, int((payload or {}).get('cell') or 0))
        except (TypeError, ValueError):
            return
        symbol = str((payload or {}).get('symbol') or '').strip()
        watched = dict(self._book_watch.get(page) or {})
        cells = (payload or {}).get('cells')
        if isinstance(cells, (list, tuple)):
            # ★ 工具栏「买卖盘」= **整页统一开关**：一次给全部格子 ✓
            if (payload or {}).get('visible'):
                watched = {str((item or {}).get('cell', index)):
                           str((item or {}).get('name') or '')
                           for index, item in enumerate(cells)
                           if str((item or {}).get('name') or '')}
            else:
                watched = {}
        elif (payload or {}).get('visible') and symbol:
            watched[str(cell)] = symbol
        else:
            watched.pop(str(cell), None)
        if watched:
            self._book_watch[page] = watched
        else:
            self._book_watch.pop(page, None)
        # ★ 只把"可以推了"的标记放开，**不要**在命令处理里同步算盘口
        #   （`book_payload` 会同步碰 tqsdk，多格 × 点击 → 界面直接卡死几分钟 ✗）
        self._book_at = 0.0

    def _book_watch_symbol(self, page: str, symbol: str) -> str:
        """本地图表 / 指标页没有真合约 → 用**当前看盘合约**的盘口 ✓"""
        if re.match(r'^chart:', page):
            return symbol
        for key in self.tabs:
            return str(key)
        return ''

    def _push_book_watch(self, force: bool = False) -> None:
        """每格买卖盘：**只推买一 / 卖一**（无分笔）+ 缓存 + 去重 + 限格 ✓

        2026-11-03 用户实测：本地图表多布局点 👁 → 界面卡死几分钟。
        根因：这里原来对**每个打开的格**同步调 `book_payload()`（含
        `get_tick_serial` 分笔），tqsdk 是同步阻塞的 → 2 格 × 每拍 = 卡死 ✗。
        现在：单次最多 2 格（轮转）、500ms 限流、同一合约 1 秒缓存、
        内容没变就不推 ✓。
        """
        if not self._book_watch:
            return
        now = time.monotonic()
        if not force and now - float(getattr(self, '_book_at', 0.0)) < 0.5:
            return
        self._book_at = now
        cache = getattr(self, '_book_cache', None)
        if cache is None:
            cache = self._book_cache = {}
        budget = 2                       # 每拍最多算 2 个合约（轮转 ✓）
        for page, watched in list(self._book_watch.items()):
            for cell, symbol in watched.items():
                if budget <= 0:
                    return
                target = self._book_watch_symbol(page, symbol)
                if not target:
                    continue
                cached = cache.get(target)
                if cached and now - cached[0] < 1.0:
                    payload = dict(cached[1])
                else:
                    # 没有行情源也推（`book_payload` 给空面板 → 前端显示 `--`
                    # 而不是"买卖盘一直不出现" ✗）
                    feed = pick_feed(self.feeds, target) or self.current_feed()
                    payload = self.book_payload(target, feed, ticks=False)
                    cache[target] = (now, dict(payload))
                    budget -= 1
                payload = dict(payload)
                payload['page'] = page
                payload['cell'] = int(cell)
                # 内容没变（买卖一相同）→ 不推，省一次 JS 执行 ✓
                key = (target, payload.get('bids', [{}])[0].get('price')
                       if payload.get('bids') else None,
                       payload.get('asks', [{}])[0].get('price')
                       if payload.get('asks') else None)
                seen = getattr(self, '_book_seen', None)
                if seen is None:
                    seen = self._book_seen = {}
                mark = (page, int(cell))
                if seen.get(mark) == key:
                    continue
                seen[mark] = key
                self.push(payload)

    COMMANDS: ClassVar[dict[str, str]] = {
        'book': '_on_book',
        'book_watch': '_on_book_watch',
        'trading_state': '_on_trading_state',
        'book_shown': '_on_book_shown',
        'place_order': '_on_place_order',
        'account_action': '_on_account_action',
        'position_action': '_on_position_action',
        'order_action': '_on_order_action',
        'order_modify': '_on_order_modify',
        'ticket_order': '_on_ticket_order',
        'focus_chart': '_on_focus_chart',
    }

    def _on_order_modify(self, payload) -> None:
        """未成委托右键「修改当前委托单」→ **撤旧单 + 按新价/新手数重下** ✓

        快期就是这么做的（交易所没有 modify 指令）。开平 / 方向沿用原委托 ✓
        """
        payload = payload or {}
        symbol = str(payload.get('symbol') or '')
        order_id = str(payload.get('order_id') or '')
        trader = self.trading_view()
        if trader is None:
            self.push(_protocol.patch_toast('交易未启用', 'warning'))
            return
        volume = payload.get('volume')
        price = payload.get('price')
        guard = self._risk_guard(
            symbol, 'modify', int(volume or 0),
            float(price) if price else None)
        if not guard.get('ok'):
            self.push(_protocol.patch_toast(str(guard.get('text')), 'warning'))
            return
        # ★ 按这一页 / 这一格的账户改单（同 _on_order_action；以前按 symbol
        #   反查会落到规范页的账户 → 同合约多页时撤错 / 下错 ✗）
        scope = self.trade_scope({**payload, 'symbol': symbol})
        with self._account_scope(trader, scope):
            text = trader.modify_order(symbol, order_id, volume, price,
                                       str(payload.get('direction') or ''),
                                       str(payload.get('offset') or ''))
        from .trading import _trade_failed
        ok = not _trade_failed(text)
        self.push(_protocol.patch_toast(text, 'success' if ok else 'warning'))
        self.push_log(f'[改单] {text}', 'success' if ok else 'warning')
        self.push(self._account_patch())
        if symbol:
            self.invalidate_orders_cache(symbol)
            self._push_orders(symbol)
        self._push_tab_orders(symbol)

    def _sync_position_brackets(self, payload: dict) -> int:
        """Item 13 + 最后一轮 Item 2：仓位画线 / 交易计划同步 OCO 括号预警 ✓"""
        symbol = str(payload.get('symbol') or '')
        if not symbol:
            return 0
        target = payload.get('target')
        stop = payload.get('stop')
        targets = payload.get('targets')
        if not isinstance(targets, list) or not targets:
            targets = ([{'price': target}] if target is not None else [])
        oco_group = str(payload.get('oco_group') or '')
        trade_plan = payload.get('trade_plan') if isinstance(
            payload.get('trade_plan'), dict) else {}
        create_missing = bool(payload.get('oco') or trade_plan or oco_group
                              or payload.get('create_brackets'))
        auto_order = bool(payload.get('auto_order')
                          or trade_plan.get('auto_order'))
        if create_missing and not oco_group:
            oco_group = f'plan:{symbol}'
        page = str(payload.get('page') or '')
        cell = payload.get('cell')
        account = str(payload.get('account') or '')
        qty_total = payload.get('quantity')
        try:
            qty_total = int(qty_total) if qty_total is not None else None
        except (TypeError, ValueError):
            qty_total = None
        changed = 0

        def find_alert(prefix_or_kind: str, index: int = 0):
            for alert in self.alerts:
                if str(alert.get('symbol') or '') != symbol:
                    continue
                if str(alert.get('action') or '').lower() != 'close':
                    continue
                msg = str(alert.get('message') or '')
                if prefix_or_kind == 'target':
                    prefix = f'目标 {index + 1}'
                    if index == 0:
                        if '目标' in msg and '目标 2' not in msg \
                                and '目标 3' not in msg \
                                and '目标 4' not in msg:
                            return alert
                    elif prefix in msg:
                        return alert
                elif prefix_or_kind == 'stop':
                    if '止损' in msg or 'stop' in msg.lower():
                        return alert
            return None

        def tag_alert(alert: dict, kind: str, price: float,
                      weight: float = 0.0, target_qty=None) -> bool:
            local_changed = False
            if float(alert.get('price') or 0) != price:
                alert['price'] = price
                alert['fired'] = False
                local_changed = True
            if oco_group and alert.get('oco_group') != oco_group:
                alert['oco_group'] = oco_group
                local_changed = True
            if auto_order != bool(alert.get('auto_order')):
                alert['auto_order'] = auto_order
                local_changed = True
            if trade_plan and alert.get('trade_plan') is not trade_plan:
                alert['trade_plan'] = trade_plan
                local_changed = True
            if kind == 'stop' and alert.get('paused') and alert.get('oco_cancelled'):
                alert['paused'] = False
                alert['oco_cancelled'] = False
                local_changed = True
            return local_changed

        for index, raw in enumerate(targets[:8]):
            if isinstance(raw, dict):
                price = raw.get('price')
                weight = float(raw.get('weight') or 0)
                tqty = raw.get('qty')
            else:
                price = raw
                weight = 0.0
                tqty = None
            try:
                value = float(price)
            except (TypeError, ValueError):
                continue
            if value <= 0:
                continue
            prefix = f'目标 {index + 1}'
            found = find_alert('target', index)
            if found is not None:
                if tag_alert(found, 'target', value, weight, tqty):
                    changed += 1
            elif create_missing or index > 0:
                self._alert_seq += 1
                alert = {
                    'id': self._alert_seq, 'symbol': symbol,
                    'price': value, 'action': 'close',
                    'qty': (int(tqty) if tqty not in (None, '')
                            else (max(1, round(qty_total * weight))
                                  if qty_total and weight else None)),
                    'message': f'{prefix}'
                    + (f' ({weight * 100:.0f}%)' if weight else ''),
                    'kind': 'price', 'paused': False, 'fired': False,
                    'expired': False, 'created_at': time.time(),
                    'prev': None, 'triggered_at': None,
                    'last_fired_at': None, 'repeat_count': 0,
                    'repeat': False, 'repeat_interval': 0,
                    'page': page, 'cell': cell, 'account': account,
                }
                if oco_group:
                    alert['oco_group'] = oco_group
                if auto_order:
                    alert['auto_order'] = True
                if trade_plan:
                    alert['trade_plan'] = trade_plan
                self.alerts.append(alert)
                changed += 1
        if stop is not None:
            try:
                stop_value = float(stop)
            except (TypeError, ValueError):
                stop_value = 0.0
            if stop_value > 0:
                found = find_alert('stop')
                if found is not None:
                    if tag_alert(found, 'stop', stop_value):
                        changed += 1
                elif create_missing:
                    self._alert_seq += 1
                    alert = {
                        'id': self._alert_seq, 'symbol': symbol,
                        'price': stop_value, 'action': 'close',
                        'qty': qty_total, 'message': '止损',
                        'kind': 'price', 'paused': False, 'fired': False,
                        'expired': False, 'created_at': time.time(),
                        'prev': None, 'triggered_at': None,
                        'last_fired_at': None, 'repeat_count': 0,
                        'repeat': False, 'repeat_interval': 0,
                        'page': page, 'cell': cell, 'account': account,
                    }
                    if oco_group:
                        alert['oco_group'] = oco_group
                    if auto_order:
                        alert['auto_order'] = True
                    if trade_plan:
                        alert['trade_plan'] = trade_plan
                    self.alerts.append(alert)
                    changed += 1
        try:
            trader = self.trading_view()
            if trader is not None and hasattr(trader, 'sync_brackets'):
                changed += int(trader.sync_brackets(
                    symbol, target, stop, targets=targets) or 0)
        except Exception:                                    # noqa: BLE001
            ...
        if changed:
            self._save_alerts()
            self._push_alerts(symbol)
            self.push_log(
                f'已同步仓位括号单：{symbol} 目标 {target} 止损 {stop}'
                + (f' · OCO {oco_group}' if oco_group else ''),
                'success')
        return changed


    @staticmethod
    def _push_cache_enabled() -> bool:
        """周期推送的短 TTL 缓存（生产默认开，测试默认关/可显式打开）✓"""
        raw = str(os.environ.get('MINIBT_DESK_PUSH_CACHE') or '').strip()
        if raw:
            return raw.lower() not in ('0', 'false', 'off', 'no')
        return not os.environ.get('PYTEST_CURRENT_TEST')

    def _cached_position_for_push(self, symbol: str, feed=None,
                                  ttl: float = 1.0) -> dict[str, Any]:
        """推送用持仓：同一合约 1s 内复用上次结果，避免每拍都查 get_position ✓

        直接调用 `position_payload()`（按钮 / 测试）仍实时查询；只有周期
        推送（看盘每拍、多格每秒）走这里，结果最多旧 1 秒。交易 / 切账户
        的 `invalidate_orders_cache()` 会顺带清掉它。
        """
        if not self._push_cache_enabled():
            return self.position_payload(symbol, feed)
        now = time.monotonic()
        cache = getattr(self, '_position_push_cache', None)
        if not isinstance(cache, dict):
            cache = self._position_push_cache = {}
        key = (str(symbol or ''), id(feed))
        hit = cache.get(key)
        if isinstance(hit, tuple) and now - hit[0] < max(0.0, float(ttl)):
            return dict(hit[1] or {})
        payload = self.position_payload(symbol, feed)
        cache[key] = (now, dict(payload or {}))
        if len(cache) > 96:
            cache.pop(next(iter(cache)), None)
        return payload

    def position_payload(self, symbol: str, feed=None) -> dict[str, Any]:
        """持仓线数据（多/空手数 + 均价 + 浮盈）✓"""
        # ★ 回放中始终用**本地模拟账户**的持仓，不能被快期模拟的 0 仓顶掉 ✗
        if self.is_replaying(symbol):
            payload = self.sim_position(symbol)
            payload['tradeable'] = True
            payload['replay'] = True
            return payload
        feed = feed or pick_feed(self.feeds, symbol)
        payload: dict[str, Any] = {'type': 'position', 'symbol': symbol,
                                   'long': None, 'short': None}
        tradeable = _symbols.is_tradeable(symbol)
        payload['tradeable'] = tradeable
        if not tradeable:
            # ★ 主连 / 指数：只有行情，**不要**去查持仓 / 委托（实盘会卡 ✗）
            return payload
        api = getattr(feed, 'api', None)
        getter = getattr(api, 'get_position', None)
        if not callable(getter):
            return payload
        row = None
        # ★ 多账户（TqMultiAccount）：账户面板显示的是**当前选中的账户**，
        #   这里也必须带 `account=`，否则查的是默认账户 → 有仓但无持仓线 ✗
        kwargs = {}
        view = self.account_view()
        if view is not None:
            # ★ 必须带**这一页 / 这一格**的账户 key：以前不带 → 永远查默认
            #   账户，切到实盘后持仓线还是模拟账户的（用户实测 2026-11-18 ✗）
            page = f'chart:{symbol}'
            cell = self._cell_index_of(page, symbol)
            key = self.account_key_for(f'{page}#{cell}')
            try:
                kwargs = view.account_kwargs(symbol, key)
            except TypeError:              # 旧签名（不带 key）✓
                try:
                    kwargs = view.account_kwargs(symbol)
                except TypeError:
                    kwargs = view.account_kwargs()
            except Exception:                                    # noqa: BLE001
                kwargs = {}
        # ★ 天勤的 get_position(symbol) 内部会调 `_ensure_symbol()`：
        #   网络断开 / 报价还没有 `price_tick` 时默认 `_stock=True` 分支会
        #   等 **30 秒**（`wait_update(deadline=time.time()+30)`）→ 卡死主线程 ✗
        #   走 feed._fast_call：临时把 wait_update / loop.is_running 拦掉，
        #   并且抢锁最多 0.4s；拿不到就当这一拍没有持仓 ✓
        fast = getattr(feed, '_fast_call', None)
        use_fast = bool(
            callable(fast)
            and getattr(feed, 'kind', '') == 'futures'
            and callable(getattr(api, 'wait_update', None)))
        try:
            try:
                if use_fast:
                    row = (fast(getter, symbol, **kwargs) if kwargs
                           else fast(getter, symbol))
                elif kwargs:
                    row = getter(symbol, **kwargs)
                else:
                    row = getter(symbol)
            except TypeError:
                row = fast(getter, symbol) if use_fast else getter(symbol)
        except Exception:                                        # noqa: BLE001
            return payload
        if row is None:
            return payload
        long_volume = _num_local(_field_any_local(
            row, ('pos_long', 'volume_long'))) or 0.0
        short_volume = _num_local(_field_any_local(
            row, ('pos_short', 'volume_short'))) or 0.0
        if long_volume <= 0 and short_volume <= 0:
            return payload
        # ★ 构建前缓存：同一账户持仓字段未变 → 直接复用上次 payload（浅拷）✓
        fingerprint = None
        try:
            fingerprint = tuple(str(item) for item in (
                long_volume, short_volume,
                _field_any_local(row, ('position_price_long',
                                       'open_price_long')),
                _field_any_local(row, ('float_profit_long',
                                       'position_profit_long')),
                _field_any_local(row, ('position_price_short',
                                       'open_price_short')),
                _field_any_local(row, ('float_profit_short',
                                       'position_profit_short')),
            ))
        except Exception:                                        # noqa: BLE001
            fingerprint = None
        cache_key = (str(symbol), repr(kwargs))
        cache = getattr(self, '_position_payload_cache', None)
        if cache is not None and fingerprint is not None:
            entry = cache.get(cache_key)
            if isinstance(entry, dict) and entry.get('fp') == fingerprint:
                cached = dict(entry.get('payload') or {})
                fallback_now = _num_local(
                    (self._last_rows.get(symbol) or {}).get('last'))
                for side_name in entry.get('fallback_sides') or ():
                    side = cached.get(side_name)
                    if isinstance(side, dict):
                        side = dict(side)
                        if fallback_now:
                            side['avg'] = fallback_now
                        cached[side_name] = side
                return cached
        # ★ 成本价用 `position_price_*`（真实持仓均价），不是 `open_price_*` ✗
        payload['long'] = _position_side(
            row, long_volume, ('position_price_long', 'open_price_long'),
            ('float_profit_long', 'position_profit_long'), '多')
        payload['short'] = _position_side(
            row, short_volume, ('position_price_short', 'open_price_short'),
            ('float_profit_short', 'position_profit_short'), '空')
        # ★ 某些账户/交易所的持仓成本字段会是 NaN / 0（尤其刚成交那拍）
        #   → 前端 `!!side.avg` 会把整条持仓线过滤掉。这里退回最新价，
        #   保证「有持仓就一定有持仓线」（标签仍显示多/空 + 手数）✓
        fallback = _num_local((self._last_rows.get(symbol) or {}).get('last'))
        fallback_sides: list[str] = []
        if fallback:
            for side_name in ('long', 'short'):
                side = payload.get(side_name)
                if side and not side.get('avg'):
                    side['avg'] = fallback
                    fallback_sides.append(side_name)
        if fingerprint is not None:
            if cache is None:
                cache = self._position_payload_cache = {}
            cache[cache_key] = {
                'fp': fingerprint, 'payload': payload,
                'fallback_sides': fallback_sides,
            }
            if len(cache) > 256:
                for stale in list(cache)[:-192]:
                    cache.pop(stale, None)
        return payload

    def trading_snapshot(self, symbol: str = '') -> dict[str, Any]:
        """交易连接 / 账户状态（只读，给 MCP 工具判断"能不能下单" ✓）

        用户 2026-11-08 实测：模型连下 5 单，审计全是 `PENDING` 且
        `account: ""` —— 实际是**没登录交易**，工具却回了「已提交」✗。
        这里把「登录没登录 / 打到哪个账户 / 有没有资金」一次说清，
        `desk_order` 会先看一眼，没就绪就返回 `need_login` 而不是假装成功。
        """
        symbol = str(symbol or '') or next(iter(self.tabs), '')
        trader = None
        try:
            trader = self.trading_view()
        except Exception:                                        # noqa: BLE001
            trader = None
        view = None
        try:
            view = self.account_view()
        except Exception:                                        # noqa: BLE001
            view = None
        key = ''
        try:
            key = str(self.account_key_for(f'chart:{symbol}' if symbol
                                           else '') or '')
        except Exception:                                        # noqa: BLE001
            key = ''
        ready = False
        try:
            ready = bool(trader is not None and trader.ready(symbol))
        except Exception:                                        # noqa: BLE001
            ready = False
        label = ''
        try:
            label = str(getattr(trader, 'account_label', lambda *_: '')(
                symbol) or '')
        except Exception:                                        # noqa: BLE001
            label = ''
        labels: list[str] = []
        identity = ''
        values: dict[str, Any] = {}
        if view is not None:
            try:
                labels = [str(item) for item in (view.labels(symbol) or [])]
            except Exception:                                    # noqa: BLE001
                labels = []
            try:
                identity = str(view.identity_of(
                    view.instance_for(key, symbol)) or '')
            except Exception:                                    # noqa: BLE001
                identity = ''
            try:
                summary = view.summary(symbol, key) or {}
                values = dict(summary.get('values') or {})
            except Exception:                                    # noqa: BLE001
                values = {}
        snapshot = {
            'type': 'trading_snapshot',
            'symbol': symbol,
            'enabled': bool(getattr(self, 'trading', False)),
            'ready': ready,
            'account': label,
            'key': key,
            'identity': identity,
            'labels': labels,
            'is_real': False,
            'balance': values,
            'replaying': bool(symbol and self.is_replaying(symbol)),
        }
        try:
            snapshot['is_real'] = bool(trader is not None
                                       and trader.is_real(symbol))
        except Exception:                                        # noqa: BLE001
            snapshot['is_real'] = False
        if not ready:
            snapshot['hint'] = (
                '还没连上交易：先 desk_login_futures 登录天勤（快期模拟 / 实盘），'
                '或打开本地图表用 local:true 在本地模拟账户下单。')
        return snapshot


    def _apply_trade_plan(self, payload: dict) -> None:
        """最后一轮 Item 2：交易计划 —— 同步 OCO / 挂开仓单 + 括号 / 取消 ✓"""
        payload = payload or {}
        action = str(payload.get('trade_plan_action') or 'sync').lower()
        symbol = str(payload.get('symbol') or '')
        if not symbol:
            return
        if action == 'cancel_oco':
            group = str(payload.get('oco_group') or f'plan:{symbol}')
            count = 0
            for alert in self.alerts:
                if str(alert.get('symbol') or '') != symbol:
                    continue
                if str(alert.get('oco_group') or '') != group:
                    continue
                if not alert.get('paused'):
                    alert['paused'] = True
                    count += 1
            if count:
                self._save_alerts()
                self._push_alerts(symbol)
                self.push_log(f'已暂停 {symbol} 交易计划 OCO 预警 {count} 条',
                              'info')
            return
        if action in ('place_entry', 'place'):
            if not payload.get('confirmed'):
                self.push(_protocol.patch_toast(
                    '自动下单需要二次确认：请确认交易计划后再提交', 'warning'))
                return
            side_key = str(payload.get('side')
                           or payload.get('trade_plan', {}).get('side')
                           or 'long').lower()
            open_side = 'buy' if side_key in ('long', 'buy', '多') else 'sell'
            qty = payload.get('quantity') or payload.get('volume') or 1
            try:
                qty = max(1, int(float(qty)))
            except (TypeError, ValueError):
                qty = 1
            entry = payload.get('entry')
            page = str(payload.get('page') or '')
            account = str(payload.get('account') or '')
            order_payload = {
                **payload, 'symbol': symbol, 'side': open_side,
                'offset': 'open', 'volume': qty, 'qty': qty,
                'price': entry, 'page': page,
                'cell': payload.get('cell'),
            }
            if account == 'local' or page.startswith('local'):
                self._on_local_order(order_payload)
            else:
                self._on_place_order(order_payload)
            self.push_log(
                f"交易计划：{symbol} {open_side} 开仓 {qty} 手 @ {entry}，"
                f"已提交 OCO 止损 {payload.get('stop')} / 目标 "
                f"{payload.get('targets')}", 'success')
        self._sync_position_brackets({
            **payload,
            'oco': True,
            'trade_plan': payload.get('trade_plan') or {
                'summary': payload.get('summary') or '交易计划',
                'auto_order': bool(payload.get('auto_order')),
            },
        })
        try:
            self._push_orders(symbol)
        except Exception:                                        # noqa: BLE001
            ...

    def _check_position_risk(self) -> None:
        """持仓浮亏超过阈值 → 按「告警规则」推手机 ✓ v1.3.7-93"""
        now = time.monotonic()
        if now - float(getattr(self, '_risk_at', 0.0)) < self.RISK_EVERY:
            return
        self._risk_at = now
        ops = self.ops_view()
        if ops is None:
            return
        rule = ops.alert_rules.get('position_risk')
        if not rule or not rule.get('enabled'):
            return
        try:
            view = self.account_view()
        except Exception:                                    # noqa: BLE001
            return
        if view is None:
            return
        symbol = next(iter(self.tabs), '')
        try:
            key = str(self.account_key_for(f'chart:{symbol}' if symbol
                                           else '') or '')
            tables = view.tables(limit=50, symbol=symbol, key=key) or {}
        except Exception:                                    # noqa: BLE001
            return
        rows = ((tables.get('positions') or {}).get('raw')) or []
        limit = float(rule.get('threshold') or 5.0)
        fired = getattr(self, '_risk_fired', None)
        if not isinstance(fired, dict):
            fired = self._risk_fired = {}
        for item in rows:
            profit = item.get('profit')
            value = item.get('value')
            volume = float(item.get('volume') or 0)
            avg = float(item.get('avg') or 0)
            try:
                base = float(value) if value else avg * volume
            except (TypeError, ValueError):
                base = 0.0
            if not base or profit is None:
                continue
            try:
                ratio = -float(profit) / base * 100.0
            except (TypeError, ValueError):
                continue
            # ★ v1.3.7-102：只在**这次刚超过阈值**时推（一直在阈值上不重复刷 ✓）
            if ratio < limit:
                fired.pop(str(item.get('symbol') or symbol), None)
                continue
            name = str(item.get('symbol') or symbol)
            if fired.get(name):
                continue
            fired[name] = True
            ops.notify_rule(
                'position_risk', f'持仓风险：{name}',
                (f"{item.get('side') or ''} {int(volume)} 手，浮亏 "
                 f"{float(profit):,.0f}（占 {ratio:.1f}%，阈值 {limit:g}%）"),
                key=name, symbol=name)

    def pending_orders(self, symbol: str = '',
                       local: bool = False) -> list[dict]:
        """挂单（未成交委托）→ 挂单线数据 ✓

        * ``local=True`` / 回放 / 没有行情源 → **本地模拟账户**；
        * 否则 → 天勤模拟（或实盘）账户的 ``ALIVE`` 委托 ✓
        """
        if symbol and not local and not _symbols.is_tradeable(symbol):
            return []                       # 主连 / 指数没有委托 ✓
        if local or not self.feeds or symbol in self.replay_symbols:
            try:
                return list(self.local_sim().pending_orders(symbol))
            except Exception:                                    # noqa: BLE001
                return []
        view = self.account_view()
        if view is None:
            return []
        try:
            page = f'chart:{symbol}'
            cell = self._cell_index_of(page, symbol)
            key = self.account_key_for(f'{page}#{cell}')
            # ★ 短 TTL 缓存：多个推送点（dock / 格持仓 / 看盘）同一拍会
            #   反复 `get_order`，而 `api_lock` 是同步阻塞的 ✓
            now = time.monotonic()
            cache = getattr(self, '_orders_cache', None)
            if cache is None:
                cache = self._orders_cache = {}
            cache_key = (id(view), symbol, key, page, cell)
            hit = cache.get(cache_key)
            if hit is not None and now - hit[0] < 1.0:
                return list(hit[1])
            try:
                items = list(view.pending_orders(symbol, key))
            except TypeError:          # 旧签名（不带 key）✓
                items = list(view.pending_orders(symbol))
            cache[cache_key] = (now, items)
            if len(cache) > 96:
                cache.pop(next(iter(cache)))
            return list(items)
        except Exception:                                        # noqa: BLE001
            return []


    def sim_position(self, symbol: str,
                     local: bool = False) -> dict[str, Any]:
        """本地模拟账户的持仓 → `position` 补丁（前端画持仓线 ✓）

        `local=True` → 给「本地图表」用（`app.ts` 路由到本地页）；
        否则给看盘窗口（回放时用 ✓）。没有持仓 → 只有 `symbol`，前端删线。
        """
        payload: dict[str, Any] = {'type': 'position', 'symbol': symbol}
        if local:
            payload['local'] = True
            # ★ 多布局：告诉前端是**哪一格**（否则只画在"当前格"上 ✗）
            for cell_index, cell_name in (
                    getattr(self, '_local_cell_names', {}) or {}).items():
                if str(cell_name) == str(symbol):
                    payload['cell'] = int(cell_index)
                    break
        try:
            sim = self.local_sim()
        except Exception:                                        # noqa: BLE001
            return payload
        book = sim.book(symbol)
        long_qty = float(book.get('long') or 0.0)
        short_qty = float(book.get('short') or 0.0)
        if long_qty <= 0 and short_qty <= 0:
            return payload                         # 空 → 前端移除持仓线 ✓
        last = sim._price(symbol)
        if long_qty > 0:
            avg = float(book.get('avg_long') or 0.0) or float(last or 0.0)
            payload['long'] = {
                'side': '多', 'volume': long_qty, 'avg': avg,
                'profit': (last - avg) * long_qty if last else 0.0,
            }
        if short_qty > 0:
            avg = float(book.get('avg_short') or 0.0) or float(last or 0.0)
            payload['short'] = {
                'side': '空', 'volume': short_qty, 'avg': avg,
                'profit': (avg - last) * short_qty if last else 0.0,
            }
        return payload

    def trade_scope(self, payload=None) -> str:
        """**这一笔下单用哪个账户**（`account` → 页/格 → symbol → 全局）✓

        为什么需要：账户是**按页 / 按格**切的（`_account_keys['chart:X#0']`），
        但老的下单链路只按 **symbol** 反查（`trading.py::_account_key(symbol)`）。
        同合约**多页**（`chart:X` / `chart:X~2`，各挂不同账户）时 symbol 分不出页 →
        会落到规范页的账户，即"看着 B 页的实盘、单下到了 A 页的模拟" ✗

        所以前端 / MCP 下单都带 `page`（+ `cell`），这里显式算出来再加
        `trader.account_scope(...)` 钉住（`_account_key()` 会优先用 scope ✓）
        """
        payload = payload or {}
        scope = str(payload.get('account') or '')
        if scope:
            return scope
        reader = getattr(self, 'account_key_for', None)
        if not callable(reader):
            return ''
        page = str(payload.get('page') or '')
        cell = payload.get('cell')
        targets = []
        if page:
            if cell not in (None, ''):
                try:
                    targets.append(f'{page}#{int(cell)}')
                except (TypeError, ValueError):
                    ...
            targets.append(page)
        symbol = str(payload.get('symbol') or '')
        if symbol:
            targets.append(symbol)
            cell_symbol = str(payload.get('cell_symbol') or '')
            if cell_symbol:
                targets.append(cell_symbol)
        for target in targets:
            try:
                key = str(reader(target) or '')
            except Exception:                                    # noqa: BLE001
                key = ''
            if key:
                return key
        return ''


    def _sample_equity(self) -> None:
        """每 60s 记一条账户净值（给回撤告警 / 曲线用 ✓）"""
        now = time.monotonic()
        if now - float(getattr(self, '_eq_at', 0.0)) < self.EQUITY_EVERY:
            return
        self._eq_at = now
        ops = self.ops_view()
        if ops is None:
            return
        try:
            view = self.account_view()
            symbol = next(iter(self.tabs), '')
            summary = view.summary(symbol) or {}
            values = dict(summary.get('values') or {})
        except Exception:                                    # noqa: BLE001
            return
        if not values:
            return
        equity = 0.0
        for key in ('balance', 'equity', 'dynamic_equity', '静态权益'):
            try:
                if values.get(key) not in (None, ''):
                    equity = float(values.get(key))
                    break
            except (TypeError, ValueError):
                continue
        if not equity:
            return
        label = str(summary.get('account') or summary.get('label')
                    or 'account')
        try:
            ops.equity.add(label, equity, equity,
                           float(values.get('float_profit') or 0.0))
            keys = getattr(ops, 'equity_keys', None)
            if not isinstance(keys, list):
                keys = ops.equity_keys = []
            if label not in keys:
                keys.insert(0, label)
                del keys[5:]
        except Exception:                                    # noqa: BLE001
            ...

    def _poll_order_receipts(self) -> None:
        """检查刚下的单有没有被**拒单**（保证金不足 / 超过可平手数 ✓）

        tqsdk 的 `insert_order` 是异步的：拒单原因在 `order.last_msg` 里
        （用户截图 `保证金不足.png`），这里每拍查一次并弹 toast ✓
        """
        trader = None
        try:
            trader = self.trading_view()
        except Exception:                                        # noqa: BLE001
            trader = None
        # ★ v1.3.7-92：trading 内部把拒单 / 成交交给这两个回调 ✓
        if trader is not None and not getattr(self, '_alert_hooks_ready', False):
            setter = getattr(trader, 'set_alert_hook', None)
            if callable(setter):
                try:
                    setter(self._on_trade_alert)
                    self._alert_hooks_ready = True
                except Exception:                            # noqa: BLE001
                    ...
        # ★ v1.3.7-93：把「挂单超时」规则里的分钟数注入 trading ✓
        if trader is not None:
            try:
                _ops = self.ops_view()
                _rule = _ops.alert_rules.get('order_stale') if _ops else None
                minutes = float((_rule or {}).get('threshold') or 0)
                trader.stale_seconds = (minutes * 60.0 if (
                    _rule or {}).get('enabled') and minutes > 0 else 0.0)
            except Exception:                                # noqa: BLE001
                ...
        poll = getattr(trader, 'poll_orders', None)
        if callable(poll):
            try:
                poll()
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'下单回执检查失败：{error!r}', 'warning')


    def _after_order(self, text: str, symbol: str, side: str,
                     offset: str, volume: int, price=None) -> None:
        """下单后的统一收尾：日志 / 账本 / 挂单线 / 限价提示 ✓"""
        from .trading import _trade_failed
        ok = not _trade_failed(text)
        # ★ 审计必须写清**哪个账户**：以前 `account` 恒为空串，模型/用户看到
        #   `account: ""` 就以为"没绑定账户"（用户 2026-11-08 实测 ✗）
        label = ''
        try:
            trader = self.trading_view()
            label = trader.account_label(symbol) if trader else ''
        except Exception:                                        # noqa: BLE001
            label = ''
        self._audit_action(
            'order', text, symbol=symbol, side=side, volume=volume,
            price=price, account=label,
            # PENDING / REJECTED 是**提交**状态（tqsdk 异步），不是成交状态 ✓
            status='PENDING' if ok else 'REJECTED')
        self.push(_protocol.patch_toast(text,
                                        'success' if ok else 'warning'))
        if ok and price:
            # ★ 限价单会**挂着等价格触发**（图上出现挂单 / 平仓线）✓
            self.push_log(
                f'限价单已挂：{symbol} {side} {offset} {volume} @ {price}'
                '（价格到才会成交，图上已画线）', 'info')
        self.push(self._account_patch())
        self.invalidate_orders_cache(symbol)
        self._push_tab_orders(symbol)        # 挂单 / 平仓线立刻出现 ✓
        try:
            pending = self.pending_orders(symbol)
        except Exception:                                        # noqa: BLE001
            pending = []
        if pending:
            self.push_log(f'{symbol} 当前挂单 {len(pending)} 笔'
                          '（图上会画挂单线）', 'info')


    def _risk_guard(self, symbol: str, side: str, volume: int,
                    price: float = None) -> dict[str, Any]:
        """给**旧的下单入口**加一道风控（工作台没打开 → 不拦，保持旧行为）"""
        bench = self._workbench
        if bench is None:
            # 上次在界面里启用过风控 → 重启后旧的交易入口也要受限制 ✓
            # （没配置过就不建 SQLite，保持 desk 旧行为）
            try:
                from .workbench import default_config_file
                if not os.path.isfile(default_config_file()):
                    return {'ok': True}
            except Exception:                                    # noqa: BLE001
                return {'ok': True}
            bench = self.workbench_view()
        if bench is None or not bench.limits.get('enabled'):
            return {'ok': True}
        try:
            from .workbench import OrderTicket
            ticket = OrderTicket(symbol=str(symbol),
                                 side=str(side).lower(),
                                 volume=max(1, int(volume or 1)),
                                 price=price,
                                 order_type='limit' if price else 'market')
            decision = bench.check(ticket)
        except Exception:                                        # noqa: BLE001
            return {'ok': True}
        if not decision.ok:
            bench.store.log('risk_reject', decision.reason, symbol=symbol,
                            side=side, volume=volume, price=price,
                            status='REJECTED', meta=decision.as_dict())
            return {'ok': False,
                    'text': f'风控拒绝：{decision.reason}',
                    'risk': decision.as_dict()}
        return {'ok': True}


    def _quote_book_levels(self, symbol: str):
        """从当前行情源取 5 档盘口（录制器定时补拍用；失败返回 None）"""
        try:
            feeds = list(getattr(self, 'feeds', None) or [])
        except Exception:                                        # noqa: BLE001
            feeds = []
        feed = pick_feed(feeds, symbol) if symbol else None
        if feed is None:
            getter = getattr(self, 'current_feed', None)
            if callable(getter):
                try:
                    feed = getter()
                except Exception:                                # noqa: BLE001
                    feed = None
        if feed is None or not symbol:
            return None
        spec = getattr(feed, 'spec', None)
        quote = spec(symbol) if callable(spec) else None
        if quote is None:
            return None
        asks = []
        bids = []
        for index in range(1, 6):
            for side, out in (('ask', asks), ('bid', bids)):
                price = _num_local(getattr(quote, f'{side}_price{index}',
                                           None))
                volume = _num_local(getattr(quote, f'{side}_volume{index}',
                                            None))
                if price is not None and price > 0:
                    out.append([float(price),
                                max(0.0, float(volume or 0.0))])
        if not asks and not bids:
            return None
        return asks, bids

    def _push_cell_trade(self, symbol: str, index: int, cell_symbol: str,
                         feed, push_trade: bool, page: str = '') -> None:
        """第 2..N 格的持仓线 / 挂单线（1 秒节流，数据未变也保持旧行为）✓"""
        if not push_trade or not cell_symbol:
            return
        if symbol in getattr(self, 'replay_symbols', set()):
            return
        page_key = str(page or f'chart:{symbol}')
        try:
            position = self._cached_position_for_push(cell_symbol, feed)
            position['cell_symbol'] = cell_symbol
            position['cell'] = index
            self.push({**position, **self._page_tag(page_key)})
        except Exception:                                    # noqa: BLE001
            ...
        try:
            orders = self.orders_payload(cell_symbol)
            orders['symbol'] = symbol       # 前端按主 tab 找 page ✓
            # ★ v1.3.8-2：`symbol` 是**路由用**的主 tab；这一格的挂单属于
            #   `cell_symbol`。前端拿前者做过期线的"归属校验" → 永远对不上
            #   → 成交 / 撤单后的空推送被丢掉，挂单线**留在图上** ✗
            orders['cell_symbol'] = cell_symbol
            orders['cell'] = index
            self.push({**orders, **self._page_tag(page_key)})
        except Exception:                                    # noqa: BLE001
            ...

    def _push_cell_indicator(self, info: dict, index: int,
                             payload: dict[str, Any]) -> None:
        """格 2..N 指标补丁：同一配置只变尾部时压缩成 `mode='last'` ✓

        前端 `setCellIndicators()` / `layer.applyLast()` 已支持任意格增量；
        策略格仍整推（策略线 / 策略名变化走完整补丁）✓
        """
        if 'overlays' in payload:
            # 本格完整补丁已包含最新只读叠加 → 清掉本拍延迟叠加载荷 ✓
            info.pop('_overlay_pending_push', None)
        if str(payload.get('strategy') or ''):
            # 本格完整补丁已带最新策略线 → 消费掉本拍暂存的策略格补丁 ✓
            pending_cells = info.get('_cell_strategy_pending')
            if isinstance(pending_cells, dict):
                pending_cells.pop(int(index), None)
            (info.get('_cell_full_items') or {}).pop(int(index), None)
            self.push(payload)
            return
        baselines = info.setdefault('_cell_full_items', {})
        prev = baselines.get(int(index)) or []
        patch = self._ind_last_patch(prev, payload)
        baselines[int(index)] = list(payload.get('items') or [])
        if patch is not None and patch.get('nochange'):
            return
        if patch is not None:
            patch['cell'] = int(index)
            for key in ('cycle', 'strategyContracts'):
                if key in payload:
                    patch[key] = payload.get(key)
            self.push(patch)
            return
        self.push(payload)

    def _fallback_trade_account(self):
        """多账户兜底：期货账户里优先**模拟**（TqKq / TqSim），再实盘，再第一个 ✓"""
        api = getattr(self.futures, 'api', None)
        account = getattr(api, '_account', None) if api is not None else None
        if account is None:
            return None
        items = list(getattr(account, '_account_list', None) or [])
        if not items:
            return account
        for item in items:
            name = type(item).__name__
            if 'Kq' in name or 'Sim' in name:
                return item
        from .accounts import account_is_real
        for item in items:
            if account_is_real(item):
                return item
        return items[0]

    def _reset_trade_caches(self) -> None:
        """换账户：清掉交易侧的所有缓存（TargetPosTask / 拒单回执 ✓）

        ⚠ 不清的话：`TargetPosTask` 还绑着**旧 api**，新账户下单会串到旧连接 ✗
        """
        trader = self.trading_view()
        clear = getattr(trader, 'clear_account_cache', None)
        if callable(clear):
            try:
                clear()
            except Exception:                                    # noqa: BLE001
                ...

    def orders_payload(self, symbol: str = '',
                       local: bool = False) -> dict[str, Any]:
        """`orders` 补丁（挂单线：价格 + 买/卖 + 手数 ✓）"""
        payload: dict[str, Any] = {'type': 'orders', 'symbol': symbol,
                                   'items': self.pending_orders(symbol, local)}
        if local:
            payload['local'] = True
            # ★ 多布局：告诉前端是**哪一格**（同 `sim_position` ✓）
            for cell_index, cell_name in (
                    getattr(self, '_local_cell_names', {}) or {}).items():
                if str(cell_name) == str(symbol):
                    payload['cell'] = int(cell_index)
                    break
        return payload


    def invalidate_orders_cache(self, symbol: str = '') -> None:
        """下单 / 撤单 / 切账户后清掉挂单缓存（立刻能读到新委托 ✓）"""
        pos_cache = getattr(self, '_position_push_cache', None)
        if isinstance(pos_cache, dict):
            if not symbol:
                pos_cache.clear()
            else:
                for key in list(pos_cache):
                    if key and key[0] == symbol:
                        pos_cache.pop(key, None)
        cache = getattr(self, '_orders_cache', None)
        if not cache:
            return
        if not symbol:
            cache.clear()
            return
        for key in list(cache):
            if len(key) > 1 and key[1] == symbol:
                cache.pop(key, None)


    def trader_for(self, symbol: str = ''):
        """独立交易通道（XTP 等）：股票代码 → `stock_trader` ✓

        行情继续用富途；下单 / 撤单 / 持仓走 XTP（见 `Trading.api`）✓
        """
        text = str(symbol or '')
        trader = getattr(self, 'stock_trader', None)
        if trader is None or not text:
            return None
        if _symbols.owner_of(text) != 'stocks':
            return None
        return trader if getattr(trader, 'connected', True) else None


    def _retry_pending_replays(self) -> None:
        """重试等待历史 K 线的回放（非阻塞；由 `_refresh_tabs` 每拍调用）✓"""
        for symbol, info in list(self.tabs.items()):
            if not isinstance(info, dict):
                continue
            pending = info.get('_replay_pending')
            if not isinstance(pending, dict):
                continue
            payload = dict(pending.get('payload') or {})
            payload.setdefault('symbol', symbol)
            self._on_replay(payload, _retry=True)


    def _push_strategy_live(self, error: str = '') -> None:
        """推一次「策略实盘」状态：`items` = 每个文件一条 ✓"""
        items = self.strategy_live_items()
        payload: dict[str, Any] = {
            'type': 'strategy_live',
            'running': any(bool(item.get('running')) for item in items),
            'items': items,
        }
        if error:
            payload['error'] = str(error)
        self.push(payload)


    def trading_view(self):
        """下单执行器（惰性；建不起来 → None ✓）"""
        if self.trader is None:
            try:
                from .trading import Trading
                self.trader = Trading(self)
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 交易执行器不可用: {error!r}')
                return None
        return self.trader

    def _block_manual_order(self) -> bool:
        """策略回放中 → 提示并返回 True（调用方直接 return ✓）"""
        if not self._local_strategy_replaying():
            return False
        self.push(_protocol.patch_toast(
            '策略回放中不可手动下单（指标 / K线 回放可以）', 'warning'))
        return True

