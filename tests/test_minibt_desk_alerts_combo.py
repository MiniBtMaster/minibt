"""9.5 P2 高级告警：多条件组合 + 冷却 + 指标摘要 + 90 天历史。"""
from __future__ import annotations

import pathlib
import time

import pytest

from minibt.desk import tools as desk_tools
from minibt.desk import user_prefs
from minibt.desk.ops import AlertLog

ROOT = pathlib.Path(__file__).resolve().parents[1]
JSLIB = ROOT / 'jslib' / 'src'


@pytest.fixture()
def desk(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(user_prefs, 'ALERTS_FILE',
                        str(tmp_path / 'alerts.json'))
    monkeypatch.setenv('MINIBT_DESK_OPS_DIR', str(tmp_path / 'ops'))
    monkeypatch.setattr(desk_tools, 'AUDIT_FILE', str(tmp_path / 'a.jsonl'))
    user_prefs.set_setting('ai_desk_allow', True)
    from minibt.desk.app import Desk
    instance = Desk(offline=True)
    instance._booted = True
    instance.pushes = []
    instance.push = instance.pushes.append
    return instance


def _price_by_target(primary_hit: bool, extra_hit: bool):
    """按 probe 里的目标价返回最新价（主条件 100 / 附加条件 200）。"""
    def fake(symbol, alert):
        try:
            target = float(alert.get('price') or 0)
        except (TypeError, ValueError):
            target = 0.0
        if target >= 200:
            return 201.0 if extra_hit else 150.0
        return 101.0 if primary_hit else 90.0
    return fake


def _fired(desk):
    return [row for row in desk.pushes
            if isinstance(row, dict) and row.get('type') == 'alert_fired']


def test_conditions_normalized_and_view(desk):
    desk._on_add_alert({
        'symbol': 'SHFE.rb2610', 'price': 3600, 'cross': '上穿',
        'conditions': [
            {'kind': 'price', 'price': 3700, 'cross': '下穿'},
            {'kind': 'indicator_line', 'line_key': 'MA20',
             'indicator_label': 'MA', 'line_label': 'MA20',
             'price': 3650, 'cross': '上穿'},
            {'kind': 'signal', 'key': 'pta_rsi', 'op': 'buy'},
            {'kind': 'price', 'price': 0},          # 非法 → 忽略
            {'kind': 'indicator_line', 'price': 1},  # 缺 line_key → 忽略
        ],
        'cond_logic': 'or',
    })
    alert = desk.alerts[-1]
    assert alert['cond_logic'] == 'or'
    assert [c['kind'] for c in alert['conditions']] == [
        'price', 'indicator_line', 'signal']
    assert alert['conditions'][1]['symbol'] == 'SHFE.rb2610'
    assert alert['conditions'][2]['symbol'] == 'SHFE.rb2610'
    view = desk._alert_view(alert)
    assert view['cond_logic'] == 'or'
    assert len(view['conditions']) == 3
    assert all('prev' not in cond for cond in view['conditions'])
    assert '或' in view['condition_summary']
    assert 'MA20' in view['condition_summary']
    assert '信号' in view['condition_summary']


def test_combo_and_fires_only_when_all_hit(desk, monkeypatch):
    desk._on_add_alert({
        'symbol': 'SHFE.rb2610', 'price': 100, 'cross': '上穿',
        'conditions': [{'kind': 'price', 'price': 200, 'cross': '上穿'}],
        'cond_logic': 'and',
    })
    alert = desk.alerts[-1]
    alert['prev'] = 99
    alert['conditions'][0]['prev'] = 199
    monkeypatch.setattr(desk, '_alert_last_price',
                        _price_by_target(True, False))
    desk.check_alerts()
    assert not _fired(desk)                    # 附加条件没满足 → 不触发
    assert alert['fired'] is False
    assert alert['conditions'][0]['prev'] == 150.0

    alert['prev'] = 99
    alert['conditions'][0]['prev'] = 199
    monkeypatch.setattr(desk, '_alert_last_price',
                        _price_by_target(True, True))
    desk.check_alerts()
    fired = _fired(desk)
    assert len(fired) == 1
    assert alert['fired'] is True
    assert '且' in fired[0]['condition_summary']
    assert len(fired[0]['conditions']) == 1
    assert fired[0]['conditions'][0]['last'] == 201.0


def test_combo_or_fires_when_any_hit(desk, monkeypatch):
    desk._on_add_alert({
        'symbol': 'SHFE.rb2610', 'price': 100, 'cross': '上穿',
        'conditions': [{'kind': 'price', 'price': 200, 'cross': '上穿'}],
        'cond_logic': 'or',
    })
    alert = desk.alerts[-1]
    alert['prev'] = 99
    alert['conditions'][0]['prev'] = 199
    monkeypatch.setattr(desk, '_alert_last_price',
                        _price_by_target(False, True))
    desk.check_alerts()
    fired = _fired(desk)
    assert len(fired) == 1
    assert '或' in fired[0]['condition_summary']
    assert alert['fired'] is True


def test_combo_signal_secondary(desk, monkeypatch):
    desk._on_add_alert({
        'symbol': 'SHFE.rb2610', 'price': 100, 'cross': '上穿',
        'conditions': [{'kind': 'signal', 'key': 'pta_rsi', 'op': 'buy'}],
        'cond_logic': 'and',
    })
    alert = desk.alerts[-1]
    alert['prev'] = 99
    monkeypatch.setattr(desk, '_alert_last_price',
                        lambda symbol, probe: 101.0)
    calls = []

    def fake_signal(probe):
        calls.append(probe.get('key'))
        probe['_sig'] = 1
        probe['_sig_checked'] = time.time()
        return True, 1

    monkeypatch.setattr(desk, '_signal_alert_hit', fake_signal)
    desk.check_alerts()
    assert calls == ['pta_rsi']
    assert alert['fired'] is True
    assert alert['conditions'][0].get('_sig') == 1  # 信号缓存回写


def test_combo_indicator_summary_and_log(desk, monkeypatch):
    desk._on_add_alert({
        'symbol': 'SHFE.rb2610', 'price': 100, 'cross': '上穿',
        'conditions': [{'kind': 'indicator_line', 'line_key': 'MA20',
                        'line_label': 'MA20', 'price': 50,
                        'cross': '上穿'}],
        'cond_logic': 'and',
    })
    alert = desk.alerts[-1]
    alert['prev'] = 99
    alert['conditions'][0]['prev'] = 49
    monkeypatch.setattr(desk, '_alert_last_price',
                        lambda symbol, probe: 101.0)
    monkeypatch.setattr(desk, '_indicator_last_value',
                        lambda probe: 51.0)
    ops = desk.ops_view()
    notified = []

    def fake_notify(rule, title, text='', **kwargs):
        notified.append({'rule': rule, 'title': title, 'text': text})

    monkeypatch.setattr(ops, 'notify_rule', fake_notify)
    desk.check_alerts()
    fired = _fired(desk)
    assert len(fired) == 1
    assert 'MA20' in fired[0]['condition_summary']
    assert fired[0]['conditions'][0]['last'] == 51.0
    log_event = [row for row in desk.alert_log
                 if row.get('kind') == 'fired'][-1]
    assert log_event['condition_summary']
    assert log_event['conditions'] == 1
    assert log_event['cond_logic'] == 'and'
    assert notified and 'MA20' in notified[0]['text']
    assert any(isinstance(row, dict) and row.get('type') == 'log'
               and '组合条件' in str(row.get('text') or '')
               for row in desk.pushes)


def test_repeat_cooldown_and_min_interval_alias(desk, monkeypatch):
    desk._on_add_alert({
        'symbol': 'SHFE.rb2610', 'price': 100, 'cross': '上穿',
        'min_interval': 300,
        'conditions': [{'kind': 'price', 'price': 200, 'cross': '上穿'}],
    })
    alert = desk.alerts[-1]
    assert alert['repeat'] is True
    assert alert['repeat_interval'] == 300
    monkeypatch.setattr(desk, '_alert_last_price',
                        _price_by_target(True, True))
    alert['prev'] = 99
    alert['conditions'][0]['prev'] = 199
    desk.check_alerts()
    assert alert['repeat_count'] == 1
    alert['prev'] = 99
    alert['conditions'][0]['prev'] = 199
    desk.check_alerts()
    assert alert['repeat_count'] == 1          # 冷却内不重复触发
    alert['last_fired_at'] = time.time() - 400
    alert['prev'] = 99
    alert['conditions'][0]['prev'] = 199
    desk.check_alerts()
    assert alert['repeat_count'] == 2


def test_no_conditions_backward_compatible(desk, monkeypatch):
    desk._on_add_alert({'symbol': 'SHFE.rb2610', 'price': 100,
                        'cross': '上穿'})
    alert = desk.alerts[-1]
    assert alert['conditions'] == []
    assert alert['cond_logic'] == 'and'
    view = desk._alert_view(alert)
    assert view['conditions'] == []
    assert view['condition_summary'] == '价格 上穿 100'
    monkeypatch.setattr(desk, '_alert_last_price',
                        lambda symbol, probe: 101.0)
    alert['prev'] = 99
    desk.check_alerts()
    fired = _fired(desk)
    assert len(fired) == 1
    assert fired[0]['condition_summary'] == ''


def test_editing_conditions_replace_or_preserve(desk):
    desk._on_add_alert({
        'symbol': 'SHFE.rb2610', 'price': 100, 'cross': '上穿',
        'conditions': [{'kind': 'price', 'price': 200}],
    })
    alert = desk.alerts[-1]
    alert_id = alert['id']
    # 不传 conditions → 保留旧条件
    desk._on_add_alert({'id': alert_id, 'symbol': 'SHFE.rb2610',
                        'price': 101, 'cross': '上穿'})
    assert len(alert['conditions']) == 1
    # 传空列表 → 清空条件
    desk._on_add_alert({'id': alert_id, 'symbol': 'SHFE.rb2610',
                        'price': 101, 'cross': '上穿',
                        'conditions': []})
    assert alert['conditions'] == []


def test_alert_log_keep_days_and_days_filter(tmp_path):
    assert AlertLog.KEEP_DAYS >= 90
    store = AlertLog(str(tmp_path / 'alerts.db'))
    store.add('price_alert', 'info', '新告警', '最新值')
    store.add('price_alert', 'info', '旧告警', '历史')
    old = time.time() - 120 * 86400
    conn = store._connect()
    try:
        conn.execute("UPDATE alerts SET ts = ? WHERE title = '旧告警'",
                     (old,))
        conn.commit()
    finally:
        conn.close()
    recent = store.query(days=90)
    assert recent['total'] == 1
    assert recent['items'][0]['title'] == '新告警'
    assert recent['days'] == 90
    assert store.query()['total'] == 2


def test_frontend_alerts_combo_wiring():
    dialog = (JSLIB / 'panels' / 'alert-dialog.ts').read_text(encoding='utf-8')
    for token in ('条件关系', '同时满足（AND）', '任一满足（OR）', '添加条件',
                  'setExtraConditions', 'conditions', 'cond_logic',
                  'extraConditions', 'AlertCondition'):
        assert token in dialog, token
    shared = (JSLIB / 'desk' / 'chart-page-shared.ts').read_text(
        encoding='utf-8')
    assert 'cond_logic' in shared and 'conditions: Array.isArray(payload.conditions)' in shared
    rail = (JSLIB / 'desk' / 'chart-side-rail.ts').read_text(encoding='utf-8')
    assert 'comboLogic' in rail and 'formatCond' in rail
    local = (JSLIB / 'desk' / 'local-chart-page.ts').read_text(encoding='utf-8')
    assert '_localAlertConditionHit' in local
