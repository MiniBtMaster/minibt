# coding: utf-8
"""图表三期：本地 / 回放复权、预警二期、下单联动后端测试 ✓"""
from __future__ import annotations

import json
import time

import pandas as pd
import pytest

from minibt.desk import local_data, user_prefs
from minibt.desk.app import Desk
from minibt.desk.local_data import LocalStore


@pytest.fixture()
def desk(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    monkeypatch.setattr(user_prefs, 'ALERTS_FILE', str(tmp_path / 'a.json'))
    monkeypatch.delenv('MINIBT_DESK_SIM_DB', raising=False)
    instance = Desk(offline=True)
    instance.sent = []
    instance.push = instance.sent.append
    return instance


def _write_csv(path, rows, extra=None):
    frame = pd.DataFrame(rows)
    if extra:
        for key, values in extra.items():
            frame[key] = values
    frame.to_csv(path, index=False)


def test_local_adjust_factor_column_and_sidecar(tmp_path):
    csv = tmp_path / 'demo.csv'
    _write_csv(csv, [
        {'datetime': '2024-01-01', 'open': 10, 'high': 11, 'low': 9,
         'close': 10, 'volume': 100, 'adj_factor': 1.0},
        {'datetime': '2024-01-02', 'open': 10, 'high': 11, 'low': 9,
         'close': 10, 'volume': 100, 'adj_factor': 2.0},
        {'datetime': '2024-01-03', 'open': 10, 'high': 11, 'low': 9,
         'close': 10, 'volume': 100, 'adj_factor': 4.0},
    ])
    store = LocalStore()
    store.folders = [str(tmp_path)]
    assert store.adjust_available('demo') is True
    raw = store.frame('demo')
    qfq = store.frame('demo', adjust='qfq')
    hfq = store.frame('demo', adjust='hfq')
    assert list(raw['close']) == [10, 10, 10]
    assert list(qfq['close']) == pytest.approx([2.5, 5.0, 10.0])
    assert list(hfq['close']) == pytest.approx([10.0, 20.0, 40.0])
    # 不复权/缓存原帧不被污染
    assert list(store.frame('demo')['close']) == [10, 10, 10]
    assert store.bars('demo', adjust='qfq')[-1]['close'] == pytest.approx(10.0)

    # 旁路 .adjust.json（累计因子，日期向后生效）
    csv2 = tmp_path / 'side.csv'
    _write_csv(csv2, [
        {'datetime': '2024-01-01', 'open': 10, 'high': 10, 'low': 10,
         'close': 10, 'volume': 1},
        {'datetime': '2024-01-03', 'open': 10, 'high': 10, 'low': 10,
         'close': 10, 'volume': 1},
    ])
    (tmp_path / 'side.adjust.json').write_text(json.dumps({
        'factors': [{'date': '2024-01-03', 'factor': 2.0}],
    }), encoding='utf-8')
    store2 = LocalStore()
    store2.folders = [str(tmp_path)]
    assert store2.adjust_available('side') is True
    assert list(store2.frame('side', adjust='hfq')['close']) == pytest.approx(
        [10.0, 20.0])
    assert list(store2.frame('side', adjust='qfq')['close']) == pytest.approx(
        [5.0, 10.0])

    # 没有因子 → 不可复权
    csv3 = tmp_path / 'plain.csv'
    _write_csv(csv3, [
        {'datetime': '2024-01-01', 'open': 1, 'high': 1, 'low': 1,
         'close': 1, 'volume': 1},
    ])
    store3 = LocalStore()
    store3.folders = [str(tmp_path)]
    assert store3.adjust_available('plain') is False


def test_local_adjust_desk_reload_and_reject_without_factor(desk, tmp_path):
    csv = tmp_path / 'demo.csv'
    _write_csv(csv, [
        {'datetime': '2024-01-01', 'open': 10, 'high': 10, 'low': 10,
         'close': 10, 'volume': 100, 'adj_factor': 1.0},
        {'datetime': '2024-01-02', 'open': 10, 'high': 10, 'low': 10,
         'close': 10, 'volume': 100, 'adj_factor': 2.0},
        {'datetime': '2024-01-03', 'open': 10, 'high': 10, 'low': 10,
         'close': 10, 'volume': 100, 'adj_factor': 4.0},
    ])
    store = LocalStore()
    store.folders = [str(tmp_path)]
    desk.local_store = lambda: store  # type: ignore[method-assign]
    desk._on_local_load({'name': 'demo', 'page': 'local:1', 'cell': 0})
    patch = next(item for item in reversed(desk.sent)
                 if item.get('type') == 'local_kline')
    assert patch['adjust'] == 'none'
    assert patch['adjust_available'] is True
    assert patch['bars'][-1]['close'] == pytest.approx(10.0)

    desk._on_set_adjust({'mode': 'hfq', 'local': True, 'name': 'demo',
                         'page': 'local:1', 'cell': 0})
    patches = [item for item in desk.sent if item.get('type') == 'local_kline']
    assert patches[-1]['adjust'] == 'hfq'
    assert patches[-1]['bars'][-1]['close'] == pytest.approx(40.0)
    assert user_prefs.settings().get('chart_local_adjust') == 'hfq'
    adj = next(item for item in reversed(desk.sent)
               if item.get('type') == 'chart_adjust')
    assert adj['ok'] is True and adj['local'] is True

    # 没有除权因子 → 拒绝并保持原方式
    (tmp_path / 'plain.csv').write_text(
        'datetime,open,high,low,close,volume\n'
        '2024-01-01,1,1,1,1,1\n', encoding='utf-8')
    desk._on_local_load({'name': 'plain', 'page': 'local:2', 'cell': 0})
    before = len(desk.sent)
    desk._on_set_adjust({'mode': 'qfq', 'local': True, 'name': 'plain',
                         'page': 'local:2', 'cell': 0})
    failed = next(item for item in desk.sent[before:]
                  if item.get('type') == 'chart_adjust')
    assert failed['ok'] is False
    assert desk._local_adjust_mode('local:2') == 'hfq'


def test_replay_patch_carries_adjust_and_reloads_on_change(desk):
    desk._chart_adjust = 'qfq'
    desk._emit_replay_result('SSE.600000', [], 60, [], [], {'seek': 0.2})
    patch = next(item for item in reversed(desk.sent)
                 if item.get('type') == 'replay')
    assert patch['adjust'] == 'qfq'

    calls = []
    desk._reload_klines = lambda: calls.append('reload')
    replayed = []
    desk._on_replay = lambda payload: replayed.append(payload)
    desk.replay_symbols = {'SSE.600000'}
    desk.tabs['SSE.600000'] = {'_replay_request': {
        'symbol': 'SSE.600000', 'cycle': 60}}

    class FakeFeed:
        def set_adjust_type(self, mode):
            return mode

    desk.stocks = FakeFeed()
    desk._on_set_adjust({'mode': 'hfq'})
    assert calls == ['reload']
    assert replayed and replayed[0]['symbol'] == 'SSE.600000'


def test_alert_repeat_edit_and_order_link(desk):
    desk._on_add_alert({'symbol': 'SHFE.rb2610', 'price': 100,
                        'cross': '上穿', 'action': 'buy', 'qty': 2,
                        'repeat': True, 'repeat_interval': 60})
    alert = desk.alerts[-1]
    assert alert['repeat'] is True and alert['repeat_interval'] == 60
    aid = alert['id']
    values = iter([101, 101, 101, 101, 103])
    desk._alert_last_price = lambda _symbol, _alert: next(values, 103)
    alert['prev'] = 99
    desk.check_alerts()
    assert alert['fired'] is False
    assert alert['repeat_count'] == 1
    assert len([row for row in desk.alert_log
                if row.get('kind') == 'fired']) == 1
    # 冷却内再次交叉 → 不重复触发
    alert['prev'] = 99
    desk.check_alerts()
    assert alert['repeat_count'] == 1
    # 冷却结束后可再次触发
    alert['last_fired_at'] = time.time() - 120
    alert['prev'] = 99
    desk.check_alerts()
    assert alert['repeat_count'] == 2

    # 修改：同一 id 更新，不新增
    desk._on_add_alert({'id': aid, 'symbol': 'SHFE.rb2610', 'price': 110,
                        'cross': '下穿', 'action': 'sell', 'qty': 3,
                        'message': '改价', 'repeat': False})
    assert len(desk.alerts) == 1
    edited = desk.alerts[0]
    assert edited['id'] == aid and edited['price'] == 110
    assert edited['action'] == 'sell' and edited['qty'] == 3
    assert edited.get('message') == '改价' and edited.get('repeat') is False
    view = desk._alert_view(edited)
    assert view['repeat'] is False and view['repeat_interval'] == 0

    # 下单回执写进触发记录
    valid_log = next(row for row in reversed(desk.alert_log)
                     if row.get('kind') == 'fired')
    desk._record_alert_order(valid_log['id'], True, '已提交 buy 2 手',
                             side='buy', qty=2, price=101)
    updated = next(row for row in reversed(desk.alert_log)
                   if row.get('kind') == 'fired')
    assert updated['order']['ok'] is True
    assert '已提交' in updated['order']['text']


def test_alert_edit_clears_fired_and_resets_expiry(desk):
    desk._on_add_alert({'symbol': 'SHFE.rb2610', 'price': 100,
                        'cross': '穿过', 'action': 'none',
                        'expire': 3600, 'repeat': False})
    alert = desk.alerts[-1]
    alert['fired'] = True
    alert['triggered_at'] = 123
    desk._on_add_alert({'id': alert['id'], 'symbol': 'SHFE.rb2610',
                        'price': 105, 'cross': '穿过',
                        'action': 'none', 'expire': 0})
    assert desk.alerts[-1]['fired'] is False
    assert desk.alerts[-1]['expires_at'] is None
    assert desk.alerts[-1]['price'] == 105


def test_bracket_alerts_and_local_order_result(desk):
    desk._create_bracket_alerts({
        'page': 'chart:SHFE.rb2610', 'cell': 0,
        'stop_loss': 95, 'take_profit': 110,
    }, 'SHFE.rb2610', 'buy', 2, 100)
    assert len(desk.alerts) == 2
    stop, take = desk.alerts[-2], desk.alerts[-1]
    assert '止损' in stop['message'] and stop['cross'] == '下穿'
    assert stop['action'] == 'close' and stop['qty'] == 2
    assert '止盈' in take['message'] and take['cross'] == '上穿'

    # 空头：止损在上方（上穿）/ 止盈在下方（下穿）
    before = len(desk.alerts)
    desk._create_bracket_alerts({'stop_loss': 105, 'take_profit': 90},
                                'SHFE.rb2610', 'sell', 1, 100)
    assert len(desk.alerts) == before + 2
    assert desk.alerts[-2]['cross'] == '上穿'
    assert desk.alerts[-1]['cross'] == '下穿'

    # 本地模拟下单 → alert_order_result 回执
    class FakeSim:
        def order(self, name, side, qty, price, close, auto=False):
            return {'ok': True, 'order': {'qty': qty, 'price': price}}

    desk.local_sim = lambda: FakeSim()  # type: ignore[method-assign]
    desk.local_account_payload = lambda name='': {'type': 'local_account'}
    desk._push_sim_position = lambda *a, **k: None
    desk._push_orders = lambda *a, **k: None
    desk._push_sim_analysis = lambda *a, **k: None
    desk._on_local_order({'symbol': 'demo', 'side': 'buy', 'offset': 'open',
                          'volume': 1, 'qty': 1, 'price': 10,
                          'alert_id': 77})
    result = next(item for item in reversed(desk.sent)
                  if item.get('type') == 'alert_order_result')
    assert result['id'] == 77 and result['ok'] is True
    assert '本地下单' in result['text']


def test_alert_prefs_settings_roundtrip(desk):
    assert desk._alert_prefs_payload() == {
        'type': 'alert_prefs', 'alert_sound': True, 'alert_desktop': True}
    desk._on_set_setting({'key': 'alert_sound', 'value': False})
    assert user_prefs.settings().get('alert_sound') is False
    patch = next(item for item in reversed(desk.sent)
                 if item.get('type') == 'alert_prefs')
    assert patch['alert_sound'] is False
    desk._on_set_setting({'key': 'alert_desktop', 'value': False})
    assert desk._alert_pref_bool('alert_desktop', True) is False
