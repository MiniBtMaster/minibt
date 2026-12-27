"""P2-4 执行 / 风控统一契约起步测试。"""
from __future__ import annotations

import pytest

from minibt import (ExecutionVenue, OrderIntent, RiskDecision, RiskPolicy)


def test_order_intent_validation_and_risk_decision():
    intent = OrderIntent(symbol='DCE.l2609', side='buy', volume=2)
    assert intent.validate() is intent
    assert RiskDecision.allow().allowed is True
    denied = RiskDecision.deny('too big', code='risk')
    assert denied.allowed is False and denied.reason == 'too big'
    with pytest.raises(ValueError):
        OrderIntent(symbol='', side='buy').validate()
    with pytest.raises(ValueError):
        OrderIntent(symbol='x', side='hold').validate()
    with pytest.raises(ValueError):
        OrderIntent(symbol='x', side='buy', volume=0).validate()
    with pytest.raises(ValueError):
        OrderIntent(symbol='x', side='buy', price=-1).validate()
    payload = intent.to_payload()
    assert OrderIntent.from_payload(payload) == intent
    with pytest.raises(ValueError):
        OrderIntent.from_payload({'symbol': '', 'side': 'buy'})


def test_risk_manager_implements_policy_and_rejects_bad_order():
    from minibt.desk.risk import RiskManager
    manager = RiskManager()
    manager.settings = lambda: {**__import__('minibt.desk.risk', fromlist=['DEFAULTS']).DEFAULTS,
                                'risk_enabled': True,
                                'risk_max_order_volume': 5.0}
    ok = manager.evaluate(OrderIntent(symbol='DCE.l2609', side='buy', volume=2))
    assert ok.allowed is True
    bad = manager.evaluate(OrderIntent(symbol='DCE.l2609', side='buy', volume=9))
    assert bad.allowed is False and '上限' in bad.reason
    assert isinstance(manager, RiskPolicy)


class _Venue:
    def __init__(self):
        self.orders = []

    def execute(self, intent):
        self.orders.append(intent)
        return len(self.orders)

    def cancel(self, order_id):
        return order_id in (1, 2)


def test_local_sim_venue_adapter():
    from minibt.execution import ExecutionError, LocalSimVenue
    class _Sim:
        def __init__(self):
            self.calls = []
        def order(self, symbol, side, qty, price, close=False):
            self.calls.append((symbol, side, qty, price, close))
            return {'ok': True, 'order': {'id': 7}}
        def cancel_order(self, order_id):
            return True
    sim = _Sim()
    venue = LocalSimVenue(sim)
    assert isinstance(venue, ExecutionVenue)
    result = venue.execute(OrderIntent(symbol='X', side='buy', volume=2,
                                       price=10))
    assert result['order_id'] == 7
    assert sim.calls == [('X', 'buy', 2.0, 10.0, False)]
    assert venue.cancel(7) is True and venue.cancel(7) is False
    class _Bad:
        def order(self, *args, **kwargs):
            return {'ok': False, 'error': 'no cash'}
    with pytest.raises(ExecutionError):
        LocalSimVenue(_Bad()).execute(OrderIntent(symbol='X', side='buy'))


def test_broker_venue_adapter():
    from types import SimpleNamespace
    from minibt.execution import BrokerVenue
    class _Broker:
        def __init__(self):
            self.orders = []
        def buy(self, size, **kwargs):
            order = SimpleNamespace(ref=1, side='buy', size=size, **kwargs)
            self.orders.append(order)
            return order
        def sell(self, size, **kwargs):
            order = SimpleNamespace(ref=2, side='sell', size=size, **kwargs)
            self.orders.append(order)
            return order
        def get_order(self, ref):
            return next((o for o in self.orders if o.ref == ref), None)
        def cancel_order(self, order):
            self.cancelled = order.ref
    broker = _Broker()
    venue = BrokerVenue(broker)
    assert isinstance(venue, ExecutionVenue)
    order = venue.execute(OrderIntent(symbol='X', side='sell', volume=3))
    assert order.ref == 2 and order.size == 3
    assert venue.cancel(2) is True
    assert broker.cancelled == 2 and venue.cancel(99) is False


def test_risk_policy_adapters():
    from minibt.execution import AllowAllRiskPolicy, RiskManagerPolicy
    allow = AllowAllRiskPolicy()
    decision = allow.evaluate(OrderIntent(symbol='X', side='buy'))
    assert decision.allowed is True
    class _Manager:
        def check(self, symbol, side, offset, volume, price, **kwargs):
            return 'too large' if volume > 5 else ''
    policy = RiskManagerPolicy(_Manager())
    assert isinstance(policy, RiskPolicy)
    assert policy.evaluate(OrderIntent(symbol='X', side='buy', volume=2)).allowed
    bad = policy.evaluate(OrderIntent(symbol='X', side='buy', volume=9))
    assert bad.allowed is False and bad.reason == 'too large'
    from minibt.execution import ExecutionError, LocalSimVenue
    class _Sim:
        def order(self, *args, **kwargs):
            return {'ok': True, 'order': {'id': 1}}
    venue = LocalSimVenue(_Sim(), risk_policy=policy)
    assert venue.execute(OrderIntent(symbol='X', side='buy', volume=2))['order_id'] == 1
    with pytest.raises(ExecutionError):
        venue.execute(OrderIntent(symbol='X', side='buy', volume=9))


def test_execution_venue_protocol():
    venue = _Venue()
    assert isinstance(venue, ExecutionVenue)
    intent = OrderIntent(symbol='DCE.l2609', side='sell')
    order_id = venue.execute(intent)
    assert order_id == 1 and venue.cancel(order_id) is True


def test_audited_venue_shadow_risk_and_event_compare():
    from minibt.execution import (AuditedVenue, ExecutionError,
                                  LocalSimVenue, compare_order_events)
    from minibt.execution.audit import OrderEvent
    class _Sim:
        def __init__(self):
            self.calls = []
        def order(self, symbol, side, qty, price, close=False):
            self.calls.append((symbol, side, qty, price, close))
            return {'ok': True, 'order': {'id': len(self.calls)}}
        def cancel_order(self, order_id):
            return True
    class _Deny:
        def evaluate(self, intent, **kwargs):
            from minibt import RiskDecision
            return RiskDecision.deny('shadow block', code='shadow')
    intent = OrderIntent(symbol='X', side='buy', volume=2, price=10)
    sim = _Sim()
    shadow = AuditedVenue(LocalSimVenue(sim), risk_policy=_Deny(), shadow=True)
    result = shadow.execute(intent)
    assert result['order_id'] == 1
    assert shadow.events[0].decision.allowed is False
    assert shadow.events[0].executed is True
    blocked = AuditedVenue(LocalSimVenue(_Sim()), risk_policy=_Deny())
    with pytest.raises(ExecutionError):
        blocked.execute(intent)
    assert blocked.events[0].executed is False
    assert blocked.events[0].error == 'shadow block'
    record = blocked.events[0]
    assert isinstance(record, OrderEvent)
    assert record.to_payload()['decision']['code'] == 'shadow'
    check = compare_order_events([intent], [shadow.events[0]])
    assert check == {'ok': True, 'count_expected': 1, 'count_actual': 1,
                     'mismatches': []}
    changed = OrderIntent(symbol='X', side='sell', volume=2, price=10)
    assert compare_order_events([intent], [changed])['ok'] is False
