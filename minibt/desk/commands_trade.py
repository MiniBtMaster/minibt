"""交易域命令（从 `app.py` 拆出的第四个域）。

包含：下单 / 票据 / 平仓 / 反手 / 撤单、交易状态、盘口（二级报价）与
焦点格切换；账户目录 / 切换仍留在 `app.py`（下一步再拆）。

字段仍在 `Desk.__init__`，命令表仍在 `app.py`。
"""
from __future__ import annotations

import re
import time
from typing import Any, ClassVar

from . import protocol as _protocol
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
        self.push(self.position_payload(symbol))
        self.push(self.book_payload(symbol))

    def _on_trading_state(self, payload) -> None:
        self.push(self.trading_state(next(iter(self.tabs), '')))

    def _on_place_order(self, payload) -> None:
        """下单（前端已做过二次确认；这里只负责执行 + 结果提示 ✓）"""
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
        if scope == 'local':                    # 本地模拟单走 local_order ✓
            self._on_local_order({**payload, 'symbol': symbol,
                                  'side': side, 'volume': volume})
            return
        if scope:
            with self._account_scope(trader, scope):
                return self._place_order_inner(trader, payload, symbol, side,
                                               volume, price)
        return self._place_order_inner(trader, payload, symbol, side, volume,
                                       price)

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
        'ticket_order': '_on_ticket_order',
        'focus_chart': '_on_focus_chart',
    }
