# coding: utf-8
"""最后一轮后端：交易计划 OCO / 自动下单确认 / 同步冲突 / 备份轮转 ✓"""
from __future__ import annotations

from minibt.desk import drawings, user_prefs
from minibt.desk.app import Desk


def _desk(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    monkeypatch.setattr(user_prefs, 'ALERTS_FILE', str(tmp_path / 'a.json'))
    monkeypatch.setattr(drawings, 'drawings_file',
                        lambda: str(tmp_path / 'drawings.json'))
    monkeypatch.setattr(drawings, '_CACHE', {})
    monkeypatch.setattr(drawings, '_LOADED', False)
    monkeypatch.setattr(drawings, '_STAMP', None)
    monkeypatch.setattr(drawings, '_HISTORY', {})
    monkeypatch.setattr(drawings, '_SNAPSHOTS', {})
    monkeypatch.setattr(drawings, '_VERSIONS', {})
    monkeypatch.setattr(drawings, '_UPDATED', {})
    monkeypatch.delenv('MINIBT_DESK_SIM_DB', raising=False)
    desk = Desk(offline=True)
    desk.sent = []
    desk.push = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def test_trade_plan_creates_oco_alerts_and_pauses_siblings(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    payload = {
        'symbol': 'SHFE.ag2612', 'side': 'long', 'entry': 100,
        'stop': 95, 'quantity': 4,
        'targets': [
            {'price': 105, 'weight': 0.5, 'qty': 2},
            {'price': 110, 'weight': 0.5, 'qty': 2},
        ],
        'page': 'chart:SHFE.ag2612', 'cell': 0,
    }
    changed = desk._sync_position_brackets({
        **payload, 'oco': True, 'oco_group': 'plan:SHFE.ag2612',
        'auto_order': True,
        'trade_plan': {'summary': '盈亏比 2', 'auto_order': True},
    })
    assert changed >= 3
    alerts = [a for a in desk.alerts if a['symbol'] == 'SHFE.ag2612']
    assert len(alerts) == 3
    assert all(a.get('oco_group') == 'plan:SHFE.ag2612' for a in alerts)
    assert all(a.get('auto_order') is True for a in alerts)
    assert sorted(round(float(a['price'])) for a in alerts) == [95, 105, 110]
    # 拖动目标：同步更新目标价，不新建重复 alert ✓
    desk._sync_position_brackets({
        **payload, 'targets': [
            {'price': 106, 'weight': 0.5},
            {'price': 111, 'weight': 0.5},
        ], 'oco': True, 'oco_group': 'plan:SHFE.ag2612',
    })
    assert len(desk.alerts) == 3
    prices = sorted(round(float(a['price'])) for a in desk.alerts)
    assert prices == [95, 106, 111]
    # 触发目标 1 → 其它 OCO 腿自动暂停 ✓
    target_alert = next(a for a in desk.alerts
                        if str(a.get('message', '')).startswith('目标 1'))
    target_alert['prev'] = None
    current_price = {'value': 104.0}
    monkeypatch.setattr(desk, '_alert_last_price',
                        lambda symbol, item: current_price['value'])
    desk.check_alerts()
    current_price['value'] = 106.5
    desk.check_alerts()
    assert target_alert['fired'] is True
    siblings = [a for a in desk.alerts if a is not target_alert]
    assert all(a.get('paused') is True for a in siblings)
    assert all(a.get('oco_cancelled') is True for a in siblings)
    fired = [p for p in desk.sent
             if isinstance(p, dict) and p.get('type') == 'alert_fired']
    assert fired and fired[-1]['oco_cancelled'] is True
    assert fired[-1]['oco_group'] == 'plan:SHFE.ag2612'


def test_trade_plan_requires_confirmation_for_auto_order(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    called = []
    monkeypatch.setattr(desk, '_on_local_order',
                        lambda payload: called.append(payload))
    monkeypatch.setattr(desk, '_on_place_order',
                        lambda payload: called.append(payload))
    desk._on_alerts({
        'trade_plan_action': 'place_entry',
        'symbol': 'SHFE.ag2612', 'side': 'long',
        'entry': 100, 'stop': 95, 'quantity': 2,
        'targets': [{'price': 110, 'weight': 1}],
        'confirmed': False,
        'page': 'local:x', 'account': 'local',
    })
    assert called == []
    assert desk.alerts == []
    desk._on_alerts({
        'trade_plan_action': 'place_entry',
        'symbol': 'SHFE.ag2612', 'side': 'long',
        'entry': 100, 'stop': 95, 'quantity': 2,
        'targets': [{'price': 110, 'weight': 1}],
        'confirmed': True,
        'page': 'local:x', 'account': 'local',
    })
    assert len(called) == 1
    assert called[0]['side'] == 'buy'
    assert called[0]['offset'] == 'open'
    assert called[0]['volume'] == 2
    assert len(desk.alerts) == 2


def test_sync_import_key_filter_and_conflict_modes(tmp_path, monkeypatch):
    _desk(tmp_path, monkeypatch)
    saved = drawings.save('A|60', [{
        'type': 'TrendLine',
        'points': [{'time': 60, 'logical': 0, 'price': 100}],
        'options': {},
    }])
    drawings.save('B|60', [{
        'type': 'HorizontalLine',
        'points': [{'time': 60, 'logical': 0, 'price': 50}],
        'options': {},
    }])
    remote = {
        'documents': {
            'A|60': {
                'version': 2,
                'items': [{**saved[0], 'id': saved[0]['id'],
                           'points': [{'time': 60, 'logical': 0,
                                       'price': 120}],
                           'revision': 2}],
            },
            'B|60': {
                'version': 2,
                'items': [{**saved[0], 'id': 'dw-b2',
                           'type': 'RayLine',
                           'points': [{'time': 60, 'logical': 0,
                                       'price': 70}]}],
            },
        },
    }
    # keys 过滤：只导入 A ✓
    result = drawings.sync_import(remote, 'merge', ['A|60'], 'merge')
    assert [row['key'] for row in result['summary']] == ['A|60']
    assert drawings.get('A|60')[0]['points'][0]['price'] == 120
    assert drawings.get('B|60')[0]['type'] == 'HorizontalLine'
    # 同版本冲突 + 保留本地 ✓
    conflict_remote = {
        'documents': {
            'A|60': {
                'version': 2,
                'items': [{**saved[0], 'id': saved[0]['id'],
                           'points': [{'time': 60, 'logical': 0,
                                       'price': 999}]}],
            },
        },
    }
    result2 = drawings.sync_import(conflict_remote, 'merge',
                                   ['A|60'], 'local')
    assert result2['conflicts'] == ['A|60']
    assert result2['summary'][0]['action'] == 'kept-local'
    assert drawings.get('A|60')[0]['points'][0]['price'] == 120
    # 同版本冲突 + 采用远端 ✓
    result3 = drawings.sync_import(conflict_remote, 'merge',
                                   ['A|60'], 'remote')
    assert result3['summary'][0]['action'] == 'replaced'
    assert drawings.get('A|60')[0]['points'][0]['price'] == 999


def test_backup_rotation_and_recovery_notice(tmp_path, monkeypatch):
    store = drawings
    monkeypatch.setattr(store, 'drawings_file',
                        lambda: str(tmp_path / 'drawings.json'))
    monkeypatch.setattr(store, '_CACHE', {})
    monkeypatch.setattr(store, '_LOADED', False)
    monkeypatch.setattr(store, '_STAMP', None)
    monkeypatch.setattr(store, '_HISTORY', {})
    monkeypatch.setattr(store, '_SNAPSHOTS', {})
    monkeypatch.setattr(store, '_VERSIONS', {})
    monkeypatch.setattr(store, '_UPDATED', {})
    monkeypatch.setattr(store, '_RECOVERED_FROM_BACKUP', False)
    line = {'type': 'TrendLine',
            'points': [{'time': 60, 'logical': 0, 'price': 100}],
            'options': {}}
    for price in (100, 110, 120, 130):
        store.save('A|60', [
            {**line, 'points': [{'time': 60, 'logical': 0, 'price': price}]},
        ])
    target = tmp_path / 'drawings.json'
    assert (tmp_path / 'drawings.json.bak').is_file()
    assert (tmp_path / 'drawings.json.bak.1').is_file()
    assert (tmp_path / 'drawings.json.bak.2').is_file()
    # 损坏主文件 + .bak（回退更早的 .bak.1）✓
    target.write_text('{broken', encoding='utf-8')
    (tmp_path / 'drawings.json.bak').write_text('{broken', encoding='utf-8')
    monkeypatch.setattr(store, '_LOADED', False)
    monkeypatch.setattr(store, '_STAMP', None)
    monkeypatch.setattr(store, '_CACHE', {})
    recovered = store.all_drawings()
    assert 'A|60' in recovered
    assert store.consume_recovery_notice() is True
    assert store.consume_recovery_notice() is False
