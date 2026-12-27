"""P2-2 命令总线起步契约。"""
from __future__ import annotations

from minibt.desk.command_bus import CommandBus


class _FakeDesk:
    def __init__(self):
        self.calls = []

    def on_demo(self, payload):
        self.calls.append(payload)
        return {'ok': True, 'payload': payload}

    def on_other(self, payload):
        return 'other'


def test_command_bus_bind_resolve_dispatch_and_contract():
    desk = _FakeDesk()
    bus = CommandBus(desk, specs={'demo': 'on_demo', 'other': 'on_other'})
    assert bus.resolve('missing') is None
    assert bus.dispatch('missing', {}) is None
    assert bus.dispatch('demo', {'x': 1}) == {'ok': True, 'payload': {'x': 1}}
    assert desk.calls == [{'x': 1}]
    contract = bus.contract()
    assert contract['count'] == 2
    assert contract['commands'] == ['demo', 'other']
    assert contract['specs']['demo'] == 'on_demo'
    first = bus.commands()
    assert bus.commands() is first
    bus.invalidate()
    assert bus.commands() is not first


def test_command_bus_domain_filter_and_contract():
    desk = _FakeDesk()
    bus = CommandBus(desk, specs={'demo': 'on_demo', 'other': 'on_other'})
    contract = bus.contract()
    assert contract['domain_counts']
    assert contract['domains']['app'] == ['demo', 'other']
    detail = contract['specs_detail']['demo']
    assert detail['handler'] == 'on_demo' and detail['domain'] == 'app'
    assert bus.spec('other').to_dict()['name'] == 'other'
    from minibt.desk.command_table import (COMMAND_DOMAIN, DOMAIN_SOURCES,
                                           SPECS, build_commands)
    assert set(COMMAND_DOMAIN) == set(SPECS)
    assert set(DOMAIN_SOURCES) >= {
        'app', 'datahub', 'quote', 'screener', 'chart',
        'trade', 'ops', 'account', 'info', 'login'}
    from minibt.desk.command_schema import COMMAND_SCHEMAS
    assert 'set_theme' in COMMAND_SCHEMAS
    full_bus = CommandBus(_FakeDesk())
    assert full_bus.validate('set_theme', {'theme': 'dark'})['ok'] is True
    assert full_bus.validate('set_theme', {'theme': 1})['ok'] is False
    assert full_bus.validate('unknown_cmd', {'x': 1})['ok'] is True
    class _Owner:
        def __getattr__(self, name):
            return lambda payload=None: name
    bound = build_commands(_Owner(), domains=('trade',))
    assert bound
    assert all(COMMAND_DOMAIN[cmd] == 'trade' for cmd in bound)
