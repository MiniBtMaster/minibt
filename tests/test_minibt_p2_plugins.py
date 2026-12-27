# -*- coding: utf-8 -*-
"""P2-7 插件注册表持久化 / 启用状态测试。"""
from __future__ import annotations

import json

from minibt.plugins import PluginManifest, PluginRegistry


def test_plugin_registry_persists_disabled_state(tmp_path):
    state = tmp_path / 'plugins.json'
    reg = PluginRegistry(state_path=state)
    manifest = PluginManifest(id='demo.alpha', type='indicator',
                              entry='demo:alpha')
    reg.register(manifest, entry=object())
    assert reg.disable('demo.alpha') is True
    assert reg.is_enabled('demo.alpha') is False
    data = json.loads(state.read_text(encoding='utf-8'))
    assert data['disabled'] == ['demo.alpha']
    # 新实例恢复禁用状态；重新注册不覆盖持久化禁用 ✓
    reg2 = PluginRegistry(state_path=state)
    assert reg2.register(manifest, entry=object()) is None
    assert reg2.is_enabled('demo.alpha') is False
    assert reg2.list() == []
    assert len(reg2.list(include_disabled=True)) == 1
    assert reg2.enable('demo.alpha') is True
    assert PluginRegistry(state_path=state).disable('demo.alpha') is False


def test_plugin_registry_set_enabled_and_default_env(monkeypatch, tmp_path):
    state = tmp_path / 'default-plugins.json'
    monkeypatch.setenv('MINIBT_PLUGIN_STATE', str(state))
    import minibt.plugins as mod
    monkeypatch.setattr(mod, '_DEFAULT_REGISTRY', None)
    reg = mod.get_default_registry()
    assert reg.state_path == str(state)
    manifest = PluginManifest(id='demo.beta', entry='demo:beta')
    reg.register(manifest, entry=object())
    assert reg.set_enabled('demo.beta', False) is True
    assert state.exists()
    assert reg.set_enabled('demo.beta', True) is True
    assert json.loads(state.read_text(encoding='utf-8'))['disabled'] == []


def test_plugin_registry_info_and_available(tmp_path):
    reg = PluginRegistry(state_path=tmp_path / 'state.json')
    reg.register(PluginManifest(id='demo.gamma', type='data',
                                capabilities={'label': 'Gamma'}),
                 entry='demo:gamma')
    reg.disable('demo.gamma')
    info = reg.plugin_info('demo.gamma')
    assert info is not None
    assert info['id'] == 'demo.gamma'
    assert info['enabled'] is False and info['disabled'] is True
    assert info['has_entry'] is True
    assert info['capabilities'] == {'label': 'Gamma'}
    assert reg.plugin_info('missing') is None
    avail = reg.available(type='data')
    assert [item['id'] for item in avail] == ['demo.gamma']
    assert avail[0]['enabled'] is False


def test_plugin_discover_entry_points_records_errors(monkeypatch):
    class BadEP:
        name = 'broken'
        value = 'bad.module:plug'

        def load(self):
            raise RuntimeError('boom')

    class FakeEPs(list):
        def select(self, group=None):
            return self

    monkeypatch.setattr('importlib.metadata.entry_points', lambda: FakeEPs([BadEP()]))
    reg = PluginRegistry()
    assert reg.discover_entry_points() == []
    assert reg.discovery_errors == [{
        'name': 'broken', 'value': 'bad.module:plug', 'error': 'boom'}]


def test_cli_plugins_list_json(capsys):
    from minibt.cli import main
    assert main(['plugins', '--json', '--all']) == 0
    import json
    payload = json.loads(capsys.readouterr().out)
    assert payload['count'] >= 1
    assert any(item['id'].startswith('pack.') for item in payload['plugins'])
    assert all('enabled' in item for item in payload['plugins'])


def test_cli_plugins_single_id(capsys):
    from minibt.cli import main
    import json
    assert main(['plugins', '--id', 'pack.core', '--json']) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload['count'] == 1
    assert payload['plugins'][0]['id'] == 'pack.core'
    assert payload['plugins'][0]['enabled'] is True
    assert main(['plugins', '--id', 'missing.plugin', '--json']) == 0
    empty = json.loads(capsys.readouterr().out)
    assert empty['count'] == 0


def test_plugin_registry_upgrade_warnings():
    reg = PluginRegistry()
    first = PluginManifest(id='demo.delta', type='module', version='1.0.0',
                           api_version='1.0', permissions=('network',))
    reg.register(first, entry=object())
    same = reg.upgrade_warnings(first)
    assert same == []
    upgraded = PluginManifest(id='demo.delta', type='indicator',
                              version='1.1.0', api_version='1.0',
                              permissions=('network', 'file'))
    warnings = reg.upgrade_warnings(upgraded)
    codes = {item['code'] for item in warnings}
    assert {'version_changed', 'type_changed',
            'permissions_added'} <= codes
    assert any(item.get('permissions') == ['file'] for item in warnings)
    downgraded = PluginManifest(id='demo.delta', version='1.1.0',
                                permissions=())
    assert any(item['code'] == 'permissions_removed'
               for item in reg.upgrade_warnings(downgraded))


def test_plugin_register_records_last_warnings():
    reg = PluginRegistry()
    first = PluginManifest(id='demo.eps', version='1.0.0',
                           permissions=('network',))
    reg.register(first, entry=object())
    assert reg.last_warnings == []
    second = PluginManifest(id='demo.eps', version='1.2.0',
                            permissions=('network', 'file'))
    reg.register(second, entry=object())
    codes = {item['code'] for item in reg.last_warnings}
    assert 'version_changed' in codes and 'permissions_added' in codes
    assert reg.plugin_info('demo.eps')['version'] == '1.2.0'


def test_plugin_index_export_and_cli(tmp_path, capsys):
    import json
    from minibt.cli import main
    out = tmp_path / 'plugin-index.json'
    assert main(['plugins', '--all', '--json',
                 '--export-index', str(out)]) == 0
    payload = json.loads(out.read_text(encoding='utf-8'))
    assert payload['schema'] == 1
    assert payload['count'] >= 4
    assert {'enabled', 'disabled', 'plugins',
            'discovery_errors'} <= set(payload)
    assert any(item['type'] == 'module' for item in payload['plugins'])
    printed = json.loads(capsys.readouterr().out)
    assert printed['exported'] == str(out)
