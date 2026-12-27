# -*- coding: utf-8 -*-
"""P2-4：RiskManager / 无风控 的 RiskPolicy 适配器。"""
from __future__ import annotations

from typing import Any

from .contracts import OrderIntent, RiskDecision, RiskPolicy

__all__ = ['AllowAllRiskPolicy', 'RiskManagerPolicy']


class AllowAllRiskPolicy:
    """默认放行策略（回测 / 未启用风控时使用）✓"""

    def evaluate(self, intent: OrderIntent, *, account: Any = None,
                 last_price: float | None = None) -> RiskDecision:
        try:
            intent.validate()
        except Exception as error:                            # noqa: BLE001
            return RiskDecision.deny(str(error), code='invalid_order')
        return RiskDecision.allow()


class RiskManagerPolicy:
    """把 desk ``RiskManager`` 适配成统一 ``RiskPolicy`` 协议 ✓"""

    def __init__(self, manager: Any):
        self.manager = manager

    def evaluate(self, intent: OrderIntent, *, account: Any = None,
                 last_price: float | None = None) -> RiskDecision:
        evaluate = getattr(self.manager, 'evaluate', None)
        if callable(evaluate):
            return evaluate(intent, account=account, last_price=last_price)
        try:
            intent.validate()
        except Exception as error:                            # noqa: BLE001
            return RiskDecision.deny(str(error), code='invalid_order')
        reason = self.manager.check(
            intent.symbol, intent.side, intent.offset, int(intent.volume),
            intent.price, last_price=last_price, account=account)
        if reason:
            return RiskDecision.deny(reason, code='risk_rejected')
        return RiskDecision.allow()
