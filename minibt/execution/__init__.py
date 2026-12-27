# -*- coding: utf-8 -*-
"""执行契约（P2-4）：``OrderIntent`` / ``RiskDecision`` / ``RiskPolicy`` / ``ExecutionVenue``。"""
from .contracts import ExecutionVenue, OrderIntent, RiskDecision, RiskPolicy
from .sim_venue import ExecutionError, LocalSimVenue
from .broker_venue import BrokerVenue
from .risk_policy import AllowAllRiskPolicy, RiskManagerPolicy
from .audit import (AuditedVenue, OrderEvent, compare_order_events,
                    order_events_markdown)

__all__ = ['OrderIntent', 'RiskDecision', 'RiskPolicy', 'ExecutionVenue',
           'LocalSimVenue', 'ExecutionError', 'BrokerVenue',
           'AllowAllRiskPolicy', 'RiskManagerPolicy',
           'AuditedVenue', 'OrderEvent', 'compare_order_events',
           'order_events_markdown']
