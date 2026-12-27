"""M5B / M6 端到端离线冒烟（走真实 Desk + handle 命令分发）✓"""
from __future__ import annotations

import hashlib
import json
import time
import zipfile

import pytest

from minibt.desk import personal
from minibt.desk import tools as desk_tools
from minibt.desk import user_prefs
from minibt.desk.app import Desk


@pytest.fixture()
def desk(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setenv('MINIBT_DESK_OPS_DIR', str(tmp_path / 'ops'))
    monkeypatch.setenv('MINIBT_DESK_DATAS', str(tmp_path / 'datas'))
    monkeypatch.setattr(desk_tools, 'AUDIT_FILE', str(tmp_path / 'audit.jsonl'))
    monkeypatch.setattr(personal, 'PERSONAL_ROOT', str(tmp_path / 'personal'))
    monkeypatch.setattr(personal, 'CONFIG_FILE',
                        str(tmp_path / 'personal' / 'config.json'))
    instance = Desk(offline=True)
    instance._booted = True
    instance.pushed = []
    instance.push = instance.pushed.append
    return instance


def _send(desk, cmd, payload=None):
    return desk.handle('desk_~_' + json.dumps(
        {'cmd': cmd, 'payload': payload or {}}))


def _patches(desk, kind):
    return [row for row in desk.pushed
            if isinstance(row, dict) and row.get('type') == kind]


def test_footprint_and_liquidity_smoke(desk):
    symbol = 'SHFE.rb2610'
    desk.tabs[symbol] = {'cycle': 60}
    base = int(time.time()) // 60 * 60
    ticks = [{
        'stamp': base + 1, 'price': 3500, 'volume': 5, 'direction': '买',
        'bid1': 3499, 'ask1': 3501,
        'bid_volume1': 12, 'ask_volume1': 9,
    }]
    desk._orderflow_ticks = lambda symbol, limit=800: ticks
    _send(desk, 'set_chart_type', {
        'symbol': symbol, 'kind': 'footprint', 'cell': 0, 'cycle': 60})
    assert _patches(desk, 'chart_type')[-1]['kind'] == 'footprint'
    footprint = _patches(desk, 'footprint')[-1]
    assert footprint['meta']['available'] is True
    assert footprint['bars']

    import pandas as pd
    from minibt.desk.protocol import frame_seconds
    frame = pd.DataFrame({
        'datetime': pd.date_range('2026-01-01 09:00', periods=1,
                                  freq='1min'),
        'open': [3499.0], 'high': [3502.0], 'low': [3498.0],
        'close': [3500.0], 'volume': [5.0],
    })
    frame_stamp = frame_seconds(frame['datetime'])[0]
    desk._orderflow_ticks = lambda symbol, limit=800: [
        {'stamp': frame_stamp + 1, 'price': 3500, 'volume': 5,
         'direction': '买', 'bid1': 3499, 'ask1': 3501,
         'bid_volume1': 12, 'ask_volume1': 9},
    ]
    payload = desk._compute_builtin(
        symbol, frame, [{'key': 'LIQUIDITY'}])
    item = payload['items'][0]
    assert item['kind'] == 'heatmap'
    assert item['heatLo'] == 3499.0
    assert item['heatHi'] == 3501.0
    assert item['heatMatrix']


def test_external_signal_command_smoke(desk):
    ops = desk.ops_view()
    ops.notifier.send = lambda *a, **k: {'results': []}
    _send(desk, 'external_signal', {
        'action': 'test', 'symbol': 'SHFE.rb2610', 'side': 'buy',
        'price': 3500, 'id': 'smoke-1'})
    patch = _patches(desk, 'external_signal')[-1]
    assert patch['item']['id'] == 'smoke-1'
    assert ops.alert_log.stats()['total'] == 1
    _send(desk, 'external_signal', {'action': 'list'})
    listed = _patches(desk, 'external_signal')[-1]
    assert listed['total'] == 1
    _send(desk, 'external_signal', {'action': 'clear'})
    assert ops.signals.store.stats()['total'] == 0


def test_personal_package_command_smoke(desk, tmp_path):
    source = 'def my_indicator(frame, length=20):\n    return frame["close"]\n'
    manifest = {
        'type': 'indicator', 'name': 'smoke-pack', 'version': '1.0.0',
        'entry': 'my_indicator.py',
        'files': {'my_indicator.py': hashlib.sha256(
            source.encode('utf-8')).hexdigest()},
    }
    zip_path = tmp_path / 'smoke.zip'
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('my_indicator.py', source)
        zf.writestr('manifest.json', json.dumps(manifest))
    _send(desk, 'personal_package', {
        'action': 'install', 'path': str(zip_path)})
    patch = _patches(desk, 'personal_package')[-1]
    assert patch['total'] == 1
    assert patch['items'][0]['name'] == 'smoke-pack'
    assert patch['items'][0]['enabled'] is True
    _send(desk, 'personal_package', {'action': 'disable',
                                     'name': 'smoke-pack'})
    assert _patches(desk, 'personal_package')[-1]['items'][0][
        'enabled'] is False
    _send(desk, 'personal_package', {'action': 'uninstall',
                                     'name': 'smoke-pack'})
    assert _patches(desk, 'personal_package')[-1]['total'] == 0
