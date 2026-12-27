# -*- coding: utf-8 -*-
"""P2-4 统一订单事件审计 / 影子风控执行场所。

包装任意 ``ExecutionVenue``：
* 记录每次 ``OrderIntent``、风控决策、是否实际执行与返回订单号；
* ``shadow=True`` 时风控拒绝只记录不拦截（用于回测 / 回放影子对照）；
* 默认 ``shadow=False`` 时拒绝直接抛 ``ExecutionError``，不改变旧行为。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from .contracts import ExecutionVenue, OrderIntent, RiskDecision
from .sim_venue import ExecutionError

__all__ = ['OrderEvent', 'AuditedVenue', 'compare_order_events',
           'order_events_markdown']


@dataclass(frozen=True)
class OrderEvent:
    intent: OrderIntent
    decision: RiskDecision
    executed: bool
    order_id: Any = None
    error: str = ''
    at: float = field(default_factory=time.time)

    def to_payload(self) -> dict[str, Any]:
        return {
            'intent': self.intent.to_payload(),
            'decision': {
                'allowed': self.decision.allowed,
                'reason': self.decision.reason,
                'code': self.decision.code,
            },
            'executed': self.executed,
            'order_id': self.order_id,
            'error': self.error,
            'at': self.at,
        }


class AuditedVenue:
    """带订单事件审计 / 影子风控的 ExecutionVenue 适配器 ✓"""

    def __init__(self, venue: ExecutionVenue, *,
                 risk_policy=None, shadow: bool = False):
        self.venue = venue
        self.risk_policy = risk_policy
        self.shadow = bool(shadow)
        self.events: list[OrderEvent] = []
        self.cancel_events: list[dict[str, Any]] = []

    def execute(self, intent: OrderIntent) -> Any:
        intent.validate()
        decision = (self.risk_policy.evaluate(intent)
                    if self.risk_policy is not None else RiskDecision.allow())
        if not decision.allowed and not self.shadow:
            event = OrderEvent(intent=intent, decision=decision,
                               executed=False, error=decision.reason)
            self.events.append(event)
            raise ExecutionError(decision.reason or '风控拒绝')
        try:
            result = self.venue.execute(intent)
        except Exception as error:
            self.events.append(OrderEvent(
                intent=intent, decision=decision, executed=False,
                error=str(error)))
            raise
        order_id = result
        if isinstance(result, dict):
            order_id = result.get('order_id', result.get('order'))
        elif hasattr(result, 'ref'):
            order_id = result.ref
        self.events.append(OrderEvent(
            intent=intent, decision=decision, executed=True,
            order_id=order_id))
        return result

    def cancel(self, order_id: Any) -> bool:
        try:
            ok = bool(self.venue.cancel(order_id))
        except Exception as error:                               # noqa: BLE001
            self.cancel_events.append({
                'order_id': order_id, 'ok': False, 'error': str(error)})
            raise
        self.cancel_events.append({'order_id': order_id, 'ok': ok})
        return ok


def _event_key(item: Any) -> tuple:
    if isinstance(item, OrderEvent):
        intent = item.intent
    elif isinstance(item, OrderIntent):
        intent = item
    elif isinstance(item, dict):
        data = item.get('intent') if isinstance(item.get('intent'), dict) else item
        try:
            intent = OrderIntent.from_payload(data)
        except Exception:                                        # noqa: BLE001
            return tuple()
    elif hasattr(getattr(item, 'intent', None), 'to_payload'):
        intent = item.intent
    else:
        return tuple()
    return (intent.symbol, intent.side, intent.offset,
            float(intent.volume), intent.price, intent.order_type)


def compare_order_events(expected, actual) -> dict[str, Any]:
    """比较两条订单事件 / 意图序列（统一契约对照测试用）✓"""
    left = [_event_key(item) for item in (expected or [])]
    right = [_event_key(item) for item in (actual or [])]
    mismatches = []
    total = max(len(left), len(right))
    for index in range(total):
        a = left[index] if index < len(left) else None
        b = right[index] if index < len(right) else None
        if a != b:
            mismatches.append({'index': index, 'expected': a, 'actual': b})
    return {'ok': not mismatches, 'count_expected': len(left),
            'count_actual': len(right), 'mismatches': mismatches}


def order_events_markdown(events, *, cancel_events=None) -> str:
    """订单 / 撤单事件序列 → Markdown 对照报告 ✓"""
    lines = ['# Order Event Report', '', '## Orders', '',
             '| # | symbol | side | offset | volume | allowed | executed | order_id |',
             '|---:|---|---|---|---:|---|---|---|']
    rows = list(events or [])
    for index, item in enumerate(rows, 1):
        if isinstance(item, OrderEvent):
            intent, decision = item.intent, item.decision
            executed, oid = item.executed, item.order_id
        elif isinstance(item, dict) and isinstance(item.get('intent'), dict):
            data = item['intent']
            intent = OrderIntent(
                symbol=str(data.get('symbol') or ''),
                side=str(data.get('side') or 'buy'),
                offset=str(data.get('offset') or 'open'),
                volume=float(data.get('volume') or 1.0),
                price=data.get('price'),
                order_type=str(data.get('order_type') or 'market'))
            dec = item.get('decision') or {}
            decision = RiskDecision(bool(dec.get('allowed', True)),
                                    str(dec.get('reason') or ''),
                                    str(dec.get('code') or ''))
            executed, oid = bool(item.get('executed')), item.get('order_id')
        elif isinstance(item, OrderIntent):
            intent, decision = item, RiskDecision.allow()
            executed, oid = False, None
        else:
            continue
        lines.append(
            f"| {index} | {intent.symbol} | {intent.side} | {intent.offset} | "
            f"{intent.volume:g} | {decision.allowed} | {executed} | "
            f"{oid if oid is not None else ''} |")
    cancel_rows = list(cancel_events or [])
    if cancel_rows:
        lines += ['', '## Cancels', '', '| # | order_id | symbol | ok | error |',
                  '|---:|---|---|---|---|']
        for index, row in enumerate(cancel_rows, 1):
            data = dict(row or {}) if isinstance(row, dict) else {}
            lines.append(
                f"| {index} | {data.get('order_id', '')} | "
                f"{data.get('symbol', '')} | {data.get('ok')} | "
                f"{data.get('error', '')} |")
    return '\n'.join(lines).rstrip() + '\n'
