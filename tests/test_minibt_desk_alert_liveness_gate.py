"""A8 后半：告警 live-only / 恢复期基线 / 同 bar 去重 ✓"""
from __future__ import annotations

import time

import pytest

from minibt.desk import alert_liveness as live
from minibt.desk import user_prefs
from minibt.desk.app import Desk


def test_gate_without_bar_context_keeps_legacy_behavior():
    gate = live.alert_live_gate({'symbol': 'SHFE.rb', 'price': 100}, None)
    assert gate['allow'] is True
    assert gate['bar_key'] == ''


def test_gate_blocks_replay_and_marks_recovery_baseline():
    info = {'_kline_time': 1_700_000_000, 'cycle': 60,
            '_last_closed_time': 1_699_999_940}
    alert = {'symbol': 'SHFE.rb', 'page': 'chart:SHFE.rb', 'price': 100}
    replay = live.alert_live_gate(alert, info, replay=True)
    assert replay['allow'] is False and replay['reason'] == 'replay'
    assert replay['primed'] is False

    recovery = live.alert_live_gate(alert, info, recovery=True)
    assert recovery['allow'] is False and recovery['reason'] == 'recovery'
    assert recovery['primed'] is True

    history = live.alert_live_gate(alert, info, history_loading=True)
    assert history['allow'] is False and history['reason'] == 'history'
    assert history['primed'] is True

    until = live.alert_live_gate(
        alert, {**info, '_alert_recovery_until': time.time() + 5})
    assert until['allow'] is False and until['reason'] == 'recovery'


def test_gate_waits_for_closed_bar_and_dedupes_same_bar():
    info = {'_kline_time': 1_700_000_000, 'cycle': 60}
    alert = {'symbol': 'SHFE.rb', 'page': 'chart:SHFE.rb', 'cell': 0,
             'price': 100}
    first = live.alert_live_gate(alert, info)
    assert first['allow'] is False
    assert first['reason'] == 'no_closed_bar'
    assert first['primed'] is True

    live_info = {**info, '_last_closed_time': 1_699_999_940}
    ok = live.alert_live_gate(alert, live_info)
    assert ok['allow'] is True
    assert '1699999940' in ok['bar_key']

    alert['triggered_bar'] = ok['bar_key']
    dup = live.alert_live_gate(alert, live_info)
    assert dup['allow'] is False and dup['reason'] == 'duplicate_bar'

    # repeat 告警仍按冷却时间控制，不被单 bar 去重挡住
    alert['repeat'] = True
    again = live.alert_live_gate(alert, live_info)
    assert again['allow'] is True


@pytest.fixture()
def desk(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(user_prefs, 'ALERTS_FILE',
                        str(tmp_path / 'alerts.json'))
    instance = Desk(offline=True)
    instance._booted = True
    instance.pushes = []
    instance.push = instance.pushes.append
    return instance


def _fired(desk):
    return [row for row in desk.pushes
            if isinstance(row, dict) and row.get('type') == 'alert_fired']


def _setup_alert(desk, monkeypatch):
    desk._on_add_alert({'symbol': 'SHFE.rb2610', 'price': 100,
                        'cross': '上穿', 'page': 'chart:SHFE.rb2610'})
    alert = desk.alerts[-1]
    alert['prev'] = 99
    desk.tabs['SHFE.rb2610'] = {
        'cycle': 60, '_kline_time': 1_700_000_000,
        '_last_closed_time': 1_699_999_940,
    }
    monkeypatch.setattr(desk, '_alert_last_price', lambda *a: 101.0)
    return alert


def test_initial_segment_only_primes_baseline(desk, monkeypatch):
    alert = _setup_alert(desk, monkeypatch)
    desk._alert_warmup = True
    desk.check_alerts()
    assert not _fired(desk)
    assert alert['fired'] is not True
    assert alert['prev'] == 101.0
    assert desk._alert_warmup is False

    # 初始段之后、live 闭合 bar 正常触发 ✓
    alert['prev'] = 99
    desk.check_alerts()
    fired = _fired(desk)
    assert len(fired) == 1
    assert alert['fired'] is True
    assert alert['triggered_bar']


def test_recovery_window_and_replay_do_not_fire(desk, monkeypatch):
    alert = _setup_alert(desk, monkeypatch)
    desk._alert_warmup = False
    desk.tabs['SHFE.rb2610']['_alert_recovery_until'] = time.time() + 5
    desk.check_alerts()
    assert not _fired(desk)

    desk.tabs['SHFE.rb2610'].pop('_alert_recovery_until', None)
    desk.replay_symbols.add('SHFE.rb2610')
    desk.check_alerts()
    assert not _fired(desk)
    assert alert['fired'] is not True


def test_same_bar_not_renotified_after_restart(desk, monkeypatch):
    alert = _setup_alert(desk, monkeypatch)
    desk._alert_warmup = False
    desk.check_alerts()
    assert len(_fired(desk)) == 1
    bar_key = alert['triggered_bar']
    assert bar_key

    # 模拟重启：告警从文件加载，同一 bar 仍未闭合完 / 再次评估
    alert['fired'] = False
    desk._save_alerts()
    again = Desk(offline=True)
    again._booted = True
    again._alert_warmup = False
    again.pushes = []
    again.push = again.pushes.append
    again.tabs['SHFE.rb2610'] = {
        'cycle': 60, '_kline_time': 1_700_000_000,
        '_last_closed_time': 1_699_999_940,
    }
    monkeypatch.setattr(again, '_alert_last_price', lambda *a: 101.0)
    assert again.alerts[-1]['triggered_bar'] == bar_key
    again.check_alerts()
    assert not _fired(again)
