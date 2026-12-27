# -*- coding: utf-8 -*-
"""P2-4：LocalSim / 本地回放模拟器的 ExecutionVenue 适配器。"""
from __future__ import annotations

from typing import Any

from .contracts import ExecutionVenue, OrderIntent

__all__ = ['LocalSimVenue', 'ExecutionError']


class ExecutionError(RuntimeError):
    pass


class LocalSimVenue:
    """把 ``LocalSim.order()`` 适配成统一 ``ExecutionVenue`` 契约 ✓"""

    def __init__(self, sim: Any, *, risk_policy: Any = None):
        self.sim = sim
        self.risk_policy = risk_policy
        self._orders: dict[Any, dict] = {}

    def execute(self, intent: OrderIntent) -> Any:
        intent.validate()
        if self.risk_policy is not None:
            decision = self.risk_policy.evaluate(intent)
            if not decision.allowed:
                raise ExecutionError(decision.reason or '风控拒绝')
        close = intent.offset != 'open'
        price = intent.price if intent.price is not None else 0.0
        try:
            result = self.sim.order(
                intent.symbol, intent.side, float(intent.volume), float(price),
                close=close)
        except Exception as error:                                # noqa: BLE001
            raise ExecutionError(str(error)) from error
        if not isinstance(result, dict) or not result.get('ok'):
            message = (result or {}).get('error') if isinstance(result, dict) else result
            raise ExecutionError(str(message or '本地模拟下单失败'))
        order = result.get('order') if isinstance(result.get('order'), dict) else {}
        order_id = order.get('id') if order else result.get('id')
        if order_id is not None:
            self._orders[order_id] = result
        return {'order_id': order_id, 'raw': result,
                'pending': bool(result.get('pending'))}

    def cancel(self, order_id: Any) -> bool:
        if order_id not in self._orders:
            return False
        cancel = getattr(self.sim, 'cancel_order', None) or getattr(
            self.sim, 'cancel', None)
        if callable(cancel):
            try:
                cancel(order_id)
            except Exception:                                    # noqa: BLE001
                return False
        self._orders.pop(order_id, None)
        return True

