# -*- coding: utf-8 -*-
"""P2-4 执行 / 风控统一契约（起步）：订单意图 + 风控决策 + 执行场所协议。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, runtime_checkable

__all__ = ['OrderIntent', 'RiskDecision', 'RiskPolicy', 'ExecutionVenue']


@dataclass(frozen=True)
class OrderIntent:
    symbol: str
    side: Literal['buy', 'sell']
    offset: Literal['open', 'close', 'closepair'] = 'open'
    volume: float = 1.0
    price: float | None = None
    order_type: str = 'market'
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_payload(cls, payload: dict) -> "OrderIntent":
        if not isinstance(payload, dict):
            raise ValueError('OrderIntent.from_payload 需要 dict')
        order = cls(
            symbol=str(payload.get('symbol') or payload.get('code') or ''),
            side=str(payload.get('side') or payload.get('direction')
                     or 'buy').lower(),
            offset=str(payload.get('offset') or payload.get('action')
                       or 'open').lower(),
            volume=float(payload.get('volume', payload.get('size', 1.0)) or 0),
            price=(float(payload['price']) if payload.get('price')
                   is not None else None),
            order_type=str(payload.get('order_type') or 'market'),
            metadata=dict(payload.get('metadata') or {}),
        )
        return order.validate()

    def to_payload(self) -> dict[str, Any]:
        return {
            'symbol': self.symbol,
            'side': self.side,
            'offset': self.offset,
            'volume': self.volume,
            'price': self.price,
            'order_type': self.order_type,
            'metadata': dict(self.metadata),
        }

    def validate(self) -> "OrderIntent":
        if not str(self.symbol or '').strip():
            raise ValueError('OrderIntent.symbol 不能为空')
        if self.side not in ('buy', 'sell'):
            raise ValueError(f'OrderIntent.side 不支持：{self.side!r}')
        if self.offset not in ('open', 'close', 'closepair'):
            raise ValueError(f'OrderIntent.offset 不支持：{self.offset!r}')
        try:
            volume = float(self.volume)
        except (TypeError, ValueError) as error:
            raise ValueError('OrderIntent.volume 必须是正数') from error
        if volume <= 0:
            raise ValueError('OrderIntent.volume 必须是正数')
        if self.price is not None:
            try:
                price = float(self.price)
            except (TypeError, ValueError) as error:
                raise ValueError('OrderIntent.price 必须是数字或 None') from error
            if price < 0:
                raise ValueError('OrderIntent.price 不能为负')
        return self


@dataclass(frozen=True)
class RiskDecision:
    allowed: bool
    reason: str = ''
    code: str = ''

    @classmethod
    def allow(cls) -> "RiskDecision":
        return cls(True, '', '')

    @classmethod
    def deny(cls, reason: str, *, code: str = '') -> "RiskDecision":
        return cls(False, str(reason or ''), str(code or ''))


@runtime_checkable
class RiskPolicy(Protocol):
    def evaluate(self, intent: OrderIntent, *, account: Any = None,
                 last_price: float | None = None) -> RiskDecision:
        ...


@runtime_checkable
class ExecutionVenue(Protocol):
    def execute(self, intent: OrderIntent) -> Any:
        ...

    def cancel(self, order_id: Any) -> bool:
        ...
