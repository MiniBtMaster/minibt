# -*- coding: utf-8 -*-
"""P2-4：回测 ``Broker`` → ``ExecutionVenue`` 适配器（新增契约，不改默认回测路径）。"""
from __future__ import annotations

from typing import Any

from .contracts import ExecutionVenue, OrderIntent

__all__ = ['BrokerVenue']


class BrokerVenue:
    """把 ``_parts.account.Broker`` 的 buy/sell/create_order 适配成 ExecutionVenue ✓"""

    def __init__(self, broker: Any, *, risk_policy: Any = None):
        self.broker = broker
        self.risk_policy = risk_policy

    def execute(self, intent: OrderIntent) -> Any:
        intent.validate()
        if self.risk_policy is not None:
            decision = self.risk_policy.evaluate(intent)
            if not decision.allowed:
                from .sim_venue import ExecutionError
                raise ExecutionError(decision.reason or '风控拒绝')
        kwargs: dict[str, Any] = {}
        if intent.order_type == 'limit' and intent.price is not None:
            try:
                from ..order import OrderType
                kwargs['exectype'] = OrderType.Limit
            except Exception:                                    # noqa: BLE001
                pass
            kwargs['price'] = float(intent.price)
        elif intent.price is not None:
            kwargs['price'] = float(intent.price)
        size = max(1, int(round(float(intent.volume))))
        if str(intent.side).lower() == 'buy':
            return self.broker.buy(size, **kwargs)
        return self.broker.sell(size, **kwargs)

    def cancel(self, order_id: Any) -> bool:
        order = order_id
        if not hasattr(order, 'ref'):
            getter = getattr(self.broker, 'get_order', None)
            order = getter(order_id) if callable(getter) else None
        if order is None:
            return False
        cancel = getattr(self.broker, 'cancel_order', None)
        if not callable(cancel):
            return False
        try:
            cancel(order)
            return True
        except Exception:                                        # noqa: BLE001
            return False
