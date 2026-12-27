# -*- coding: utf-8 -*-
"""local_order_modify 命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

from typing import Any

from . import protocol as _protocol

__all__ = ['LocalTradeCommands']


class LocalTradeCommands:
    COMMANDS = {
        'local_order_modify': '_on_local_order_modify',
        'local_strategy_trade': '_on_local_strategy_trade',
    }

    def _on_local_order_modify(self, payload=None) -> None:
        """本地模拟改单：撤旧挂单 + 按新方向 / 价格 / 手数重下 ✓"""
        payload = payload or {}
        name = str(payload.get('symbol') or '')
        order_id = str(payload.get('order_id') or '')
        side = str(payload.get('side') or '')
        close = bool(payload.get('close'))
        qty = payload.get('volume') or payload.get('qty') or 0
        price = payload.get('price') or 0
        try:
            price = float(price)
        except (TypeError, ValueError):
            price = 0.0
        result = self.local_sim().modify_order(
            order_id, name, side, qty, price, close)
        if not result.get('ok'):
            self.push(_protocol.patch_toast(
                f"改单失败：{result.get('error')}", 'warning'))
            return
        self.push(self.local_account_payload(name))
        self._push_sim_position(name, local=True)
        self._push_orders(name, local=True)
        self._push_sim_analysis()
        self.push_log(f'本地模拟改单：{name} {side} {qty} 手 @ {price}',
                      'success')

    def _on_local_strategy_trade(self, payload) -> None:
        # 本地图表回放：策略信号 -> 本地模拟账户（初始资金 / 手续费按设置）
        # 前端发来完整 marker 列表；reset=True 时清空已处理，之后按 id 去重。
        payload = payload or {}
        symbol = str(payload.get('symbol') or '')
        if not symbol:
            return
        raw = payload.get('signals') or []
        try:
            until = float(payload.get('until'))
        except (TypeError, ValueError):
            until = float('inf')
        done = self._local_strategy_done.setdefault(symbol, set())
        if bool(payload.get('reset')):
            done.clear()
        sim = self.local_sim()
        executed = 0
        for index, signal in enumerate(raw):
            if not isinstance(signal, dict):
                continue
            try:
                stamp = float(signal.get('time'))
            except (TypeError, ValueError):
                continue
            if stamp > until:
                continue
            side = str(signal.get('side') or '').lower()
            if side not in ('buy', 'sell'):
                continue
            key = str(signal.get('id') or f'{stamp}:{side}:{index}')
            if key in done:
                continue
            try:
                price = float(signal.get('price') or sim._price(symbol))
            except (TypeError, ValueError):
                price = sim._price(symbol)
            if price <= 0:
                continue
            close_only = bool(signal.get('close'))
            book = sim.book(symbol)
            long_qty = float(book.get('long') or 0.0)
            short_qty = float(book.get('short') or 0.0)
            did = False
            try:
                if side == 'buy':
                    if short_qty > 0:
                        sim.order(symbol, 'buy', short_qty, price, True,
                                  touch_price=False, force=True, auto=True)
                        did = True
                    if not close_only and long_qty <= 0:
                        sim.order(symbol, 'buy', 1, price, False,
                                  touch_price=False, force=True, auto=True)
                        did = True
                else:
                    if long_qty > 0:
                        sim.order(symbol, 'sell', long_qty, price, True,
                                  touch_price=False, force=True, auto=True)
                        did = True
                    if not close_only and short_qty <= 0:
                        sim.order(symbol, 'sell', 1, price, False,
                                  touch_price=False, force=True, auto=True)
                        did = True
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'策略信号下单失败：{error!r}', 'error')
            done.add(key)
            if did:
                executed += 1
        if not executed:
            return
        self.push(sim.payload(symbol))
        self._push_sim_position(symbol, local=True)
        self._push_orders(symbol, local=True)
        self._push_sim_analysis()
        self.push_log(
            f'本地策略信号自动交易：{symbol} 执行 {executed} 笔'
            '（本地模拟账户）', 'success')
